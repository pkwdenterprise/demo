"""Reads workers from Workday. It never asks for pay, and it can't write."""
from datetime import date

from lxml import etree
from wdkit.workday import NS, VERSION, WD, IncompleteData, WorkdayClient, el
from wdkit.workday import _id as reference_id


class Workday:
    def __init__(self, client: WorkdayClient):
        self.client = client

    def workers(self, on: date, page_size: int = 100) -> list[dict]:
        rows, page = [], 1
        while True:
            reply = self.client._soap("Human_Resources", request(on, page, page_size))
            rows += [parse(w) for w in reply.iterfind("wd:Response_Data/wd:Worker", NS)]
            if page >= int(reply.findtext("wd:Response_Results/wd:Total_Pages", "1", NS)):
                return rows
            page += 1

    def worker(self, worker_id: str, contingent: bool, on: date) -> dict:
        reply = self.client._soap("Human_Resources", request(on, 1, 1, worker_id, "Contingent_Worker_ID" if contingent else "Employee_ID"))
        found = [parse(w) for w in reply.iterfind("wd:Response_Data/wd:Worker", NS)]
        if [w["worker_id"] for w in found] != [worker_id]:
            raise IncompleteData(f"Workday didn't return worker {worker_id}.")
        return found[0]


def request(on: date, page: int, count: int, worker_id: str | None = None, id_type: str = "Employee_ID"):
    root = etree.Element(f"{{{WD}}}Get_Workers_Request", {f"{{{WD}}}version": VERSION}, nsmap={"wd": WD})
    if worker_id:
        el(el(el(root, "Request_References"), "Worker_Reference"), "ID", worker_id, type=id_type)
    else:
        el(el(root, "Request_Criteria"), "Exclude_Inactive_Workers", "false")
    only = el(root, "Response_Filter")
    el(only, "As_Of_Effective_Date", on.isoformat())
    el(only, "Page", str(page))
    el(only, "Count", str(count))
    group = el(root, "Response_Group")
    for section in ("Reference", "Personal_Information", "Employment_Information", "Organizations"):
        el(group, f"Include_{section}", "true")
    return root


def parse(node) -> dict:
    """Stops if something essential is missing. A gap must never look like someone leaving."""
    data = node.find("wd:Worker_Data", NS)
    text = lambda path: data.findtext(path, None, NS) if data is not None else None  # noqa: E731
    position, status = "wd:Employment_Data/wd:Worker_Job_Data/wd:Position_Data/wd:", "wd:Employment_Data/wd:Worker_Status_Data/wd:"
    name = data.find("wd:Personal_Data/wd:Name_Data/wd:Legal_Name_Data/wd:Name_Detail_Data", NS) if data is not None else None
    org = (None, None)
    if data is not None:
        for o in data.iterfind("wd:Organization_Data/wd:Worker_Organization_Data/wd:Organization_Data", NS):
            if reference_id(o.find("wd:Organization_Type_Reference", NS), "Organization_Type_ID", "WID") == "SUPERVISORY":
                org = (o.findtext("wd:Organization_Reference_ID", None, NS), o.findtext("wd:Organization_Name", None, NS))
    active = text(status + "Active")
    row = {
        "worker_id": text("wd:Worker_ID"),
        "worker_type": "contingent" if reference_id(node.find("wd:Worker_Reference", NS), "Contingent_Worker_ID") else "employee",
        "name": name.get(f"{{{WD}}}Formatted_Name") if name is not None else None,
        "title": text(position + "Business_Title"),
        "department_id": org[0],
        "department": org[1],
        "location": text(position + "Business_Site_Summary_Data/wd:Name"),
        "manager_id": reference_id(data.find(position + "Manager_as_of_last_detected_manager_change_Reference", NS), "Employee_ID", "Contingent_Worker_ID") if data is not None else None,
        "hire_date": (text(status + "Hire_Date") or "")[:10],
        "contract_end_date": (text(position + "End_Employment_Date") or "")[:10] or None,
        "termination_date": (text(status + "Termination_Date") or "")[:10] or None,
        "status": {"true": "Active", "1": "Active", "false": "Terminated", "0": "Terminated"}.get(active),
    }
    if missing := [k for k in ("worker_id", "name", "department_id", "hire_date", "status") if not row[k]]:
        raise IncompleteData(f"Workday left out {', '.join(missing)} for worker {row['worker_id'] or 'unknown'}. Check what the integration account may see. Nothing was loaded.")
    return row
