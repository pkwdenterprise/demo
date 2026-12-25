"""Workday client. The mock and a real tenant differ only in the settings passed here.

SOAP  Get_Workers on the Human_Resources service, paged.
RaaS  custom reports as JSON. Report names belong to a tenant, so every report used here is simulated.
"""
import os
from dataclasses import dataclass

import httpx
from lxml import etree

from . import xmlsafe
from .money import cents

WD = "urn:com.workday/bsvc"
ENV = "http://schemas.xmlsoap.org/soap/envelope/"
WSSE = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd"
PW_TEXT = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordText"
VERSION = "v47.1"
NS = {"wd": WD, "env": ENV}


class WorkdayFault(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code, self.message = code, message


@dataclass(frozen=True)
class Settings:
    base_url: str
    tenant: str
    username: str
    password: str
    report_owner: str

    @classmethod
    def from_env(cls) -> "Settings":
        e = os.environ.get
        return cls(
            e("WORKDAY_BASE_URL", "http://127.0.0.1:8081"),
            e("WORKDAY_TENANT", "larkfield_demo"),
            e("WORKDAY_USERNAME", "isu_portfolio"),
            e("WORKDAY_PASSWORD", "demo-only"),
            e("WORKDAY_REPORT_OWNER", "isu_portfolio"),
        )


def el(parent, name: str, text: str | None = None, **attrs):
    node = etree.SubElement(parent, f"{{{WD}}}{name}", {f"{{{WD}}}{k}": v for k, v in attrs.items()})
    node.text = text
    return node


def reference(parent, name: str, id_type: str, value: str):
    node = el(parent, name)
    el(node, "ID", value, type=id_type)
    return node


def get_workers_request(page: int, count: int) -> etree._Element:
    root = etree.Element(f"{{{WD}}}Get_Workers_Request", {f"{{{WD}}}version": VERSION}, nsmap={"wd": WD})
    el(el(root, "Request_Criteria"), "Exclude_Inactive_Workers", "false")
    flt = el(root, "Response_Filter")
    el(flt, "Page", str(page))
    el(flt, "Count", str(count))
    # Field selection starts here: ask only for the sections the toolkit needs.
    group = el(root, "Response_Group")
    for section in ("Reference", "Personal_Information", "Employment_Information", "Compensation", "Organizations"):
        el(group, f"Include_{section}", "true")
    return root


class WorkdayClient:
    def __init__(self, settings: Settings, http: httpx.Client | None = None):
        self.s = settings
        self.http = http or httpx.Client(base_url=settings.base_url, timeout=30)

    def _soap(self, service: str, body: etree._Element) -> etree._Element:
        envelope = etree.Element(f"{{{ENV}}}Envelope", nsmap={"env": ENV, "wd": WD, "wsse": WSSE})
        token = etree.SubElement(
            etree.SubElement(etree.SubElement(envelope, f"{{{ENV}}}Header"), f"{{{WSSE}}}Security"), f"{{{WSSE}}}UsernameToken"
        )
        etree.SubElement(token, f"{{{WSSE}}}Username").text = f"{self.s.username}@{self.s.tenant}"
        etree.SubElement(token, f"{{{WSSE}}}Password", Type=PW_TEXT).text = self.s.password
        etree.SubElement(envelope, f"{{{ENV}}}Body").append(body)
        reply = self.http.post(
            f"/ccx/service/{self.s.tenant}/{service}/{VERSION}",
            content=etree.tostring(envelope, xml_declaration=True, encoding="UTF-8"),
            headers={"Content-Type": "text/xml; charset=UTF-8"},
        )
        try:
            root = xmlsafe.parse(reply.content)
        except etree.XMLSyntaxError:
            reply.raise_for_status()
            raise
        fault = root.find(".//env:Fault", NS)
        if fault is not None:
            raise WorkdayFault(fault.findtext("faultcode", ""), fault.findtext("faultstring", ""))
        reply.raise_for_status()
        return root.find("env:Body", NS)[0]

    def workers(self, page_size: int = 50) -> list[dict]:
        rows, page = [], 1
        while True:
            response = self._soap("Human_Resources", get_workers_request(page, page_size))
            rows += [_worker(w) for w in response.iterfind("wd:Response_Data/wd:Worker", NS)]
            if page >= int(response.findtext("wd:Response_Results/wd:Total_Pages", "1", NS)):
                return rows
            page += 1

    def report(self, name: str) -> list[dict]:
        reply = self.http.get(
            f"/ccx/service/customreport2/{self.s.tenant}/{self.s.report_owner}/{name}",
            params={"format": "json"},
            auth=(self.s.username, self.s.password),
        )
        reply.raise_for_status()
        return reply.json()["Report_Entry"]


def _worker(node) -> dict:
    data = node.find("wd:Worker_Data", NS)
    text = lambda path, default=None: data.findtext(path, default, NS)  # noqa: E731
    name = data.find("wd:Personal_Data/wd:Name_Data/wd:Legal_Name_Data/wd:Name_Detail_Data", NS)
    status = "wd:Employment_Data/wd:Worker_Status_Data/wd:"
    position = "wd:Employment_Data/wd:Worker_Job_Data/wd:Position_Data/wd:"
    orgs = {}
    for org in data.iterfind("wd:Organization_Data/wd:Worker_Organization_Data/wd:Organization_Data", NS):
        orgs[org.findtext("wd:Organization_Type_Reference/wd:ID", "", NS)] = (
            org.findtext("wd:Organization_Reference_ID", "", NS), org.findtext("wd:Organization_Name", "", NS))
    manager = data.find(position + "Manager_as_of_last_detected_manager_change_Reference/wd:ID", NS)
    annual = text("wd:Compensation_Data/wd:Employee_Compensation_Summary_Data/wd:Annualized_Summary_Data/wd:Total_Base_Pay", "0")
    return {
        "worker_id": text("wd:Worker_ID"),
        "name": name.get(f"{{{WD}}}Formatted_Name"),
        "title": text(position + "Business_Title"),
        "department_id": orgs["SUPERVISORY"][0],
        "department": orgs["SUPERVISORY"][1],
        "cost_center": orgs["COST_CENTER"][0],
        "pay_group": orgs["PAY_GROUP"][0],
        "location": text(position + "Business_Site_Summary_Data/wd:Name"),
        "manager_id": manager.text if manager is not None else None,
        "hire_date": text(status + "Hire_Date"),
        "termination_date": text(status + "Termination_Date"),
        "status": "Active" if text(status + "Active") in ("true", "1") else "Terminated",
        "annual_salary": cents(annual),
    }
