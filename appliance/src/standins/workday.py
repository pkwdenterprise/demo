"""A stand-in for a Workday tenant, built from Workday's published SOAP contract (v47.1).

Human_Resources  Get_Workers, with paging, worker references, an as-of date and response groups
Staffing         Get_Workers, Hire_Employee, Change_Job, End_Contingent_Worker_Contract, Terminate_Employee

The messages follow the public schema, and the tests check them against it. How a real tenant behaves
depends on its own setup, so this is no proof of that. Everyone in it is invented.
"""
import hashlib
import math
import re
import threading
from dataclasses import dataclass, field
from datetime import date
from html import escape

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from lxml import etree
from wdkit import xmlsafe
from wdkit.workday import ENV, NS, VERSION, WD, WSSE, el

from . import events
from .company import CONTRACTOR, HR, ORGS, READER, STAFF, TENANT, last_friday

STAFFING = {"Hire_Employee_Request", "Change_Job_Request", "End_Contingent_Worker_Contract_Request", "Terminate_Employee_Request"}


class Fault(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


@dataclass
class Worker:
    id: str
    name: str
    hired: date
    jobs: list[tuple[date, str, str]]  # from, title, organization
    contingent: bool = False
    contract_end: date | None = None
    left: date | None = None
    reference: str = field(init=False)

    def __post_init__(self):
        self.reference = "Contingent_Worker_ID" if self.contingent else "Employee_ID"

    def job(self, on: date) -> tuple[date, str, str]:
        return max((j for j in self.jobs if j[0] <= max(on, self.hired)), key=lambda j: j[0])


class Tenant:
    def __init__(self, today=date.today):
        self.today, self.lock = today, threading.RLock()
        self.reset()

    def reset(self) -> None:
        with self.lock:
            day = date.fromisoformat
            self.workers = {i: Worker(i, name, day(start), [(day(start), title, org)]) for i, name, title, org, start in STAFF}
            i, name, title, org, start = CONTRACTOR
            self.workers[i] = Worker(i, name, day(start), [(day(start), title, org)], True, last_friday(self.today()))

    # ---- reading ----
    def get_workers(self, body) -> etree._Element:
        text = lambda path, default: body.findtext(path, default, NS)  # noqa: E731
        try:
            page, count = int(text("wd:Response_Filter/wd:Page", "1")), int(text("wd:Response_Filter/wd:Count", "100"))
            on = date.fromisoformat(text("wd:Response_Filter/wd:As_Of_Effective_Date", self.today().isoformat())[:10])
        except ValueError:
            raise Fault("validationError", "Page, Count or As_Of_Effective_Date is not valid.") from None
        if page < 1 or not 1 <= count <= 999:
            raise Fault("validationError", "Page must be at least 1 and Count between 1 and 999.")
        flag = lambda path: text(path, "false") in ("true", "1")  # noqa: E731
        with self.lock:
            found = [w for w in self.workers.values() if w.hired <= on]
            if (wanted := body.find("wd:Request_References", NS)) is not None:
                ids = {i.text for i in wanted.iterfind("wd:Worker_Reference/wd:ID", NS)}
                if unknown := ids - set(self.workers):
                    raise Fault("validationError", f"Invalid ID value. {', '.join(sorted(map(str, unknown)))} is not a valid ID value.")
                found = [w for w in found if w.id in ids]
            criteria = "wd:Request_Criteria/wd:Exclude_"
            if flag(criteria + "Inactive_Workers"):
                found = [w for w in found if not (w.left and w.left < on)]
            if flag(criteria + "Employees"):
                found = [w for w in found if w.contingent]
            if flag(criteria + "Contingent_Workers"):
                found = [w for w in found if not w.contingent]
            found.sort(key=lambda w: w.id)
            root = etree.Element(f"{{{WD}}}Get_Workers_Response", {f"{{{WD}}}version": VERSION}, nsmap={"wd": WD})
            chunk = found[(page - 1) * count : page * count]
            results = el(root, "Response_Results")
            for name, value in (("Total_Results", len(found)), ("Total_Pages", math.ceil(len(found) / count)), ("Page_Results", len(chunk)), ("Page", page)):
                el(results, name, str(value))
            data = el(root, "Response_Data")
            groups = {n: flag(f"wd:Response_Group/wd:Include_{n}") for n in ("Personal_Information", "Employment_Information", "Organizations")}
            for w in chunk:
                self._worker(el(data, "Worker"), w, on, groups)
            return root

    def _worker(self, node, w: Worker, on: date, groups: dict) -> None:
        since, title, org = w.job(on)
        reference(node, "Worker_Reference", w.reference, w.id)
        el(node, "Worker_Descriptor", w.name)
        d = el(node, "Worker_Data")
        el(d, "Worker_ID", w.id)
        first, last = w.name.split(" ", 1)
        if groups["Personal_Information"]:
            legal = el(el(el(d, "Personal_Data"), "Name_Data"), "Legal_Name_Data")
            detail = el(legal, "Name_Detail_Data", Formatted_Name=w.name, Reporting_Name=f"{last}, {first}")
            reference(detail, "Country_Reference", "ISO_3166-1_Alpha-2_Code", "US")
            el(detail, "First_Name", first)
            el(detail, "Last_Name", last)
        if groups["Employment_Information"]:
            employment = el(d, "Employment_Data")
            position = el(el(employment, "Worker_Job_Data", Primary_Job="1"), "Position_Data", Effective_Date=since.isoformat())
            el(position, "Position_ID", "P-" + w.id)
            el(position, "Position_Title", title)
            el(position, "Business_Title", title)
            el(position, "Start_Date", since.isoformat())
            if w.contract_end:
                el(position, "End_Employment_Date", w.contract_end.isoformat())
            site = el(position, "Business_Site_Summary_Data")
            reference(site, "Location_Reference", "Location_ID", "AUSTIN")
            el(site, "Name", "Austin")
            manager = ORGS[org][1]
            if manager != w.id:
                reference(position, "Manager_as_of_last_detected_manager_change_Reference", "Employee_ID", manager)
            status, gone = el(employment, "Worker_Status_Data"), bool(w.left and w.left < on)
            el(status, "Active", "false" if gone else "true")
            el(status, "Hire_Date", w.hired.isoformat())
            el(status, "Terminated", "true" if gone else "false")
            if w.left:
                el(status, "Termination_Date", w.left.isoformat())
        if groups["Organizations"]:
            holder = el(el(d, "Organization_Data"), "Worker_Organization_Data")
            reference(holder, "Organization_Reference", "Organization_Reference_ID", org)
            data = el(holder, "Organization_Data")
            el(data, "Organization_Reference_ID", org)
            el(data, "Organization_Name", ORGS[org][0])
            reference(data, "Organization_Type_Reference", "Organization_Type_ID", "SUPERVISORY")

    # ---- changing ----
    def hire(self, body):
        d = "wd:Hire_Employee_Data/wd:"
        names = d + "Applicant_Data/wd:Personal_Data/wd:Name_Data/wd:Legal_Name_Data/wd:Name_Detail_Data/wd:"
        event = d + "Hire_Employee_Event_Data/wd:"
        first, last = need(body, names + "First_Name"), need(body, names + "Last_Name")
        org = self._org(body, d + "Organization_Reference")
        start, title = when(body, d + "Hire_Date"), need(body, event + "Position_Details/wd:Position_Title")
        with self.lock:
            worker_id = body.findtext(event + "Employee_ID", None, NS) or str(max(int(i) for i in self.workers if i.isdigit()) + 1)
            if not re.fullmatch(r"\d{1,10}", worker_id):
                raise Fault("validationError", "Employee_ID is not valid.")
            if worker_id in self.workers:
                raise Fault("validationError", f"Employee_ID {worker_id} is already in use.")
            self.workers[worker_id] = Worker(worker_id, f"{first} {last}", start, [(start, title, org)])
        root = done("Hire_Employee_Event_Response", worker_id)
        reference(root, "Employee_Reference", "Employee_ID", worker_id)
        return root

    def change_job(self, body):
        d = "wd:Change_Job_Data/wd:"
        detail = d + "Change_Job_Detail_Data/wd:"
        with self.lock:
            w = self._find(body, d + "Worker_Reference")
            on = when(body, d + "Effective_Date")
            _, title, org = w.job(on)
            if body.find(detail + "Supervisory_Organization_Reference", NS) is not None:
                org = self._org(body, detail + "Supervisory_Organization_Reference")
            title = body.findtext(detail + "Job_Details_Data/wd:Position_Title", title, NS)
            w.jobs = [j for j in w.jobs if j[0] != on] + [(on, title, org)]
        return done("Change_Job_Response", w.id)

    def end_contract(self, body):
        d = "wd:End_Contingent_Worker_Contract_Data/wd:"
        with self.lock:
            w = self._find(body, d + "Contingent_Worker_Reference")
            if not w.contingent:
                raise Fault("validationError", f"{w.id} is not a contingent worker.")
            w.left = w.contract_end = when(body, d + "Contract_End_Date")
        return done("End_Contingent_Worker_Contract_Response", w.id)

    def terminate(self, body):
        d = "wd:Terminate_Employee_Data/wd:"
        with self.lock:
            w = self._find(body, d + "Employee_Reference")
            if w.contingent:
                raise Fault("validationError", f"{w.id} is not an employee.")
            w.left = when(body, d + "Termination_Date")
        return done("Terminate_Employee_Event_Response", w.id)

    def _find(self, body, path: str) -> Worker:
        for node in body.iterfind(path + "/wd:ID", NS):
            if node.text in self.workers:
                return self.workers[node.text]
        raise Fault("validationError", "Invalid ID value for the worker.")

    @staticmethod
    def _org(body, path: str) -> str:
        for node in body.iterfind(path + "/wd:ID", NS):
            if node.text in ORGS:
                return node.text
        raise Fault("validationError", "Invalid ID value for the organization.")


def need(body, path: str) -> str:
    if not (value := body.findtext(path, None, NS)):
        raise Fault("validationError", f"{path.split(':')[-1]} is required.")
    return value


def when(body, path: str) -> date:
    try:
        return date.fromisoformat(need(body, path)[:10])
    except ValueError:
        raise Fault("validationError", f"{path.split(':')[-1]} is not a date.") from None


def wid(*parts: str) -> str:
    return hashlib.md5("/".join(parts).encode(), usedforsecurity=False).hexdigest()


def reference(parent, name: str, id_type: str, value: str):
    """Like a real tenant, lists the internal WID before the readable ID."""
    node = el(parent, name)
    el(node, "ID", wid(id_type, value), type="WID")
    el(node, "ID", value, type=id_type)
    return node


def done(name: str, worker_id: str):
    root = etree.Element(f"{{{WD}}}{name}", {f"{{{WD}}}version": VERSION}, nsmap={"wd": WD})
    el(el(root, "Event_Reference"), "ID", wid(name, worker_id), type="WID")
    return root


def envelope(node, status: int = 200) -> Response:
    root = etree.Element(f"{{{ENV}}}Envelope", nsmap={"env": ENV, "wd": WD})
    etree.SubElement(root, f"{{{ENV}}}Body").append(node)
    return Response(etree.tostring(root, xml_declaration=True, encoding="UTF-8"), status, media_type="text/xml")


def create_app(tenant: Tenant | None = None) -> FastAPI:
    app = FastAPI(title="Mock Workday tenant (simulated)", docs_url=None, redoc_url=None)
    app.state.tenant = t = tenant or Tenant()

    def answer(service: str, version: str, raw: bytes) -> Response:
        try:
            try:
                root = xmlsafe.parse(raw)
            except (etree.XMLSyntaxError, xmlsafe.UnsafeXML):
                raise Fault("validationError", "The request is not well-formed XML.") from None
            login = (root.findtext(f".//{{{WSSE}}}Username"), root.findtext(f".//{{{WSSE}}}Password"))
            people = {(f"{u}@{TENANT}", p): u for u, p in (READER, HR)}
            if login not in people:
                raise Fault("authenticationError", "invalid username or password")
            body = root.find("env:Body", NS)
            node = body[0] if body is not None and len(body) else None
            operation = etree.QName(node).localname if node is not None else ""
            if version != VERSION or not (operation == "Get_Workers_Request" or (service == "Staffing" and operation in STAFFING)):
                raise Fault("validationError", f"{operation or 'An empty request'} is not supported by this mock.")
            if operation in STAFFING and people[login] != HR[0]:
                raise Fault("processingFault", "The task submitted is not authorized.")
            return envelope({
                "Get_Workers_Request": t.get_workers, "Hire_Employee_Request": t.hire, "Change_Job_Request": t.change_job,
                "End_Contingent_Worker_Contract_Request": t.end_contract, "Terminate_Employee_Request": t.terminate,
            }[operation](node))
        except Fault as fault:
            node = etree.Element(f"{{{ENV}}}Fault")
            etree.SubElement(node, "faultcode").text = f"SOAP-ENV:Client.{fault.code}"
            etree.SubElement(node, "faultstring").text = fault.message
            return envelope(node, 500)

    @app.post("/ccx/service/{tenant}/{service}/{version}")
    async def soap(tenant: str, service: str, version: str, request: Request):
        if tenant != TENANT or service not in ("Human_Resources", "Staffing"):
            return Response(status_code=404)
        return answer(service, version, await request.body())

    @app.get("/health")
    def health():
        return {"ok": True}

    # ---- a small page that plays the HR team, using the same SOAP operations ----
    @app.get("/", response_class=HTMLResponse)
    def page(note: str = ""):
        today = t.today()
        rows = "".join(
            f"<tr><td>{escape(w.name)}<td>{escape(w.job(today)[1])}<td>{ORGS[w.job(today)[2]][0]}<td>{w.hired}<td>{w.contract_end or ''}<td>{w.left or ''}"
            for w in sorted(t.workers.values(), key=lambda w: w.id))
        buttons = "".join(f'<form method="post" action="/demo/{k}"><button>{escape(e.label)}</button></form>' for k, e in events.EVENTS.items())
        return PAGE.format(title="Mock Workday", intro="This plays the HR team. Each button sends one of Workday's published operations.", note=escape(note), buttons=buttons,
                           table=f"<table><tr><th>Name<th>Job<th>Organization<th>First day<th>Contract ends<th>Left</tr>{rows}</table>")

    @app.post("/demo/reset")
    def reset():
        t.reset()
        return RedirectResponse("/?note=Back+to+the+start", 303)

    @app.post("/demo/{name}")
    def demo(name: str):
        if name not in events.EVENTS:
            return Response(status_code=404)
        reply = answer("Staffing", VERSION, events.message(name, t.today()))
        fault = xmlsafe.parse(reply.body).findtext(".//faultstring")
        return RedirectResponse(f"/?note={'Refused:+' + fault.replace(' ', '+') if fault else 'Done'}", 303)

    return app


PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{title}</title>
<style>body{{font:15px/1.5 system-ui,sans-serif;margin:32px auto;max-width:960px;padding:0 16px;color:#13242e}}table{{border-collapse:collapse;width:100%;margin-top:16px}}
th,td{{text-align:left;padding:7px 10px;border-bottom:1px solid #d5dee2;vertical-align:top}}form{{display:inline-block;margin:0 8px 8px 0}}button{{font:inherit;padding:7px 12px;border:1px solid #0b5a7d;border-radius:6px;background:#fff;color:#0b5a7d;cursor:pointer}}
.note{{min-height:1.5em;font-weight:600}}.tag{{background:#fcefd4;padding:2px 8px;border-radius:4px;font-size:13px}}</style>
<h1>{title} <span class="tag">Simulated</span></h1><p>{intro}</p><p class="note">{note}</p>{buttons}{table}</html>"""

app = create_app()
