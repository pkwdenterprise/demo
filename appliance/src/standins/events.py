"""The three case study events, as the Workday messages an HR system would send.

    python -m standins.events hire | move | end-contract
"""
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

import httpx
from lxml import etree
from wdkit import xmlsafe
from wdkit.workday import ENV, NS, PW_TEXT, VERSION, WD, WSSE, el

from .company import CONTRACTOR, HR, TENANT, last_friday, next_monday


def _request(name: str):
    root = etree.Element(f"{{{WD}}}{name}", {f"{{{WD}}}version": VERSION}, nsmap={"wd": WD})
    el(el(root, "Business_Process_Parameters"), "Auto_Complete", "true")
    return root


def _ref(parent, name: str, id_type: str, value: str):
    el(el(parent, name), "ID", value, type=id_type)


def hire(today: date):
    root = _request("Hire_Employee_Request")
    d = el(root, "Hire_Employee_Data")
    names = el(el(el(el(el(d, "Applicant_Data"), "Personal_Data"), "Name_Data"), "Legal_Name_Data"), "Name_Detail_Data")
    _ref(names, "Country_Reference", "ISO_3166-1_Alpha-2_Code", "US")
    el(names, "First_Name", "Maya")
    el(names, "Last_Name", "Flores")
    _ref(d, "Organization_Reference", "Organization_Reference_ID", "ORG-FIN")
    start = next_monday(today).isoformat()
    el(d, "Hire_Date", start)
    event = el(d, "Hire_Employee_Event_Data")
    el(event, "Employee_ID", "30010")
    el(event, "First_Day_of_Work", start)
    el(el(event, "Position_Details"), "Position_Title", "Financial Analyst")
    return root


def move(today: date):
    root = _request("Change_Job_Request")
    d = el(root, "Change_Job_Data")
    _ref(d, "Worker_Reference", "Employee_ID", "30006")
    el(d, "Effective_Date", today.isoformat())
    detail = el(d, "Change_Job_Detail_Data")
    _ref(detail, "Reason_Reference", "Change_Job_Subcategory_ID", "Transfer_Move_to_another_Manager")
    _ref(detail, "Supervisory_Organization_Reference", "Organization_Reference_ID", "ORG-SAL")
    el(el(detail, "Job_Details_Data"), "Position_Title", "Account Executive")
    return root


def end_contract(today: date):
    root = _request("End_Contingent_Worker_Contract_Request")
    d = el(root, "End_Contingent_Worker_Contract_Data")
    _ref(d, "Contingent_Worker_Reference", "Contingent_Worker_ID", CONTRACTOR[0])
    el(d, "Contract_End_Date", last_friday(today).isoformat())
    _ref(el(d, "End_Contract_Event_Data"), "Primary_Reason_Reference", "Termination_Subcategory_ID", "End_of_Contract")
    return root


@dataclass(frozen=True)
class Event:
    label: str
    build: Callable


EVENTS = {
    "hire": Event("Hire Maya Flores into Finance", hire),
    "move": Event("Move Tom Becker from Payroll to Sales", move),
    "end-contract": Event("Enter Priya Nair's leaving date", end_contract),
}


def message(name: str, today: date) -> bytes:
    """The whole envelope, signed in as the HR team."""
    root = etree.Element(f"{{{ENV}}}Envelope", nsmap={"env": ENV, "wd": WD, "wsse": WSSE})
    security = etree.SubElement(etree.SubElement(root, f"{{{ENV}}}Header"), f"{{{WSSE}}}Security")
    token = etree.SubElement(security, f"{{{WSSE}}}UsernameToken")
    etree.SubElement(token, f"{{{WSSE}}}Username").text = f"{HR[0]}@{TENANT}"
    etree.SubElement(token, f"{{{WSSE}}}Password", Type=PW_TEXT).text = HR[1]
    etree.SubElement(root, f"{{{ENV}}}Body").append(EVENTS[name].build(today))
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8")


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in EVENTS:
        print(f"Usage: python -m standins.events {' | '.join(EVENTS)}", file=sys.stderr)
        return 2
    base = os.environ.get("MOCK_WORKDAY_URL", "http://127.0.0.1:8081")
    reply = httpx.post(f"{base}/ccx/service/{TENANT}/Staffing/{VERSION}", content=message(sys.argv[1], date.today()), headers={"Content-Type": "text/xml"})
    fault = xmlsafe.parse(reply.content).findtext("env:Body/env:Fault/faultstring", None, NS)
    print(f"Refused: {fault}" if fault else f"Done: {EVENTS[sys.argv[1]].label}")
    return 1 if fault else 0


if __name__ == "__main__":
    sys.exit(main())
