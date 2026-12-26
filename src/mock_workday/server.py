"""A stand-in for a Workday tenant and one external payroll vendor. Synthetic data only.

SOAP and RaaS URL shapes follow Workday's public conventions. The reports, and everything under
/external, are invented for this demo.
"""
import base64
import hashlib
import json
import math
import re
import threading

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from lxml import etree

from wdkit import xmlsafe
from wdkit.paths import CONTRACTS, FIXTURES
from wdkit.workday import ENV, NS, VERSION, WD, WSSE, el

TENANT, USER, PASSWORD = "larkfield_demo", "isu_portfolio", "demo-only"
VENDOR_TOKEN = "vendor-demo-token"
REPORTS = {"pay_results", "worker_events", "bp_definitions", "bp_instances", "security_config", "integration_runs"}
VENDOR_COST_CENTERS = {"CC-1100", "CC-1200", "CC-1300", "CC-2100", "CC-2200", "CC-2300", "CC-3100", "CC-4150"}


def _load(name: str):
    return json.loads((FIXTURES / f"{name}.json").read_text())


def create_app() -> FastAPI:
    app = FastAPI(title="Mock Workday tenant (simulated)")
    workers = _load("workers")
    schema = xmlsafe.load_schema(CONTRACTS / "simulated" / "worker_export_v1.xsd")
    vendor = {"imports": {}, "records": {}}
    lock = threading.Lock()

    def xml(node, status=200):
        envelope = etree.Element(f"{{{ENV}}}Envelope", nsmap={"env": ENV, "wd": WD})
        etree.SubElement(envelope, f"{{{ENV}}}Body").append(node)
        return Response(etree.tostring(envelope, xml_declaration=True, encoding="UTF-8"), status, media_type="text/xml")

    def fault(code, message):
        node = etree.Element(f"{{{ENV}}}Fault")
        etree.SubElement(node, "faultcode").text = f"SOAP-ENV:Client.{code}"
        etree.SubElement(node, "faultstring").text = message
        return xml(node, 500)

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.post("/ccx/service/{tenant}/Human_Resources/{version}")
    async def human_resources(tenant: str, version: str, request: Request):
        try:
            root = xmlsafe.parse(await request.body())
        except (etree.XMLSyntaxError, xmlsafe.UnsafeXML):
            return fault("validationError", "The request is not well-formed XML.")
        login = (root.findtext(f".//{{{WSSE}}}Username"), root.findtext(f".//{{{WSSE}}}Password"))
        if tenant != TENANT or login != (f"{USER}@{TENANT}", PASSWORD):
            return fault("authenticationError", "invalid username or password")
        body = root.find("env:Body", NS)
        operation = etree.QName(body[0]).localname if body is not None and len(body) else ""
        if operation != "Get_Workers_Request" or version != VERSION:
            return fault("validationError", f"{operation or 'Empty request'} is not supported by this mock.")
        try:
            page = int(body[0].findtext("wd:Response_Filter/wd:Page", "1", NS))
            count = int(body[0].findtext("wd:Response_Filter/wd:Count", "100", NS))
        except ValueError:
            page = 0
            count = 0
        if page < 1 or not 1 <= count <= 999:
            return fault("validationError", "Page must be at least 1 and Count between 1 and 999.")
        return xml(get_workers_response(workers, page, count))

    @app.get("/ccx/service/customreport2/{tenant}/{owner}/{report}")
    def custom_report(tenant: str, owner: str, report: str, request: Request):
        expected = "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()
        if tenant != TENANT or owner != USER or request.headers.get("authorization") != expected:
            return JSONResponse({"error": "invalid username or password"}, 401)
        if report not in REPORTS:
            return JSONResponse({"error": "report not found"}, 404)
        return {"Report_Entry": _load(report)}

    @app.post("/external/payroll-vendor/imports")
    async def vendor_import(request: Request, dry_run: bool = False):
        """Invented vendor endpoint. Safe to call twice with the same Idempotency-Key."""
        if request.headers.get("authorization") != f"Bearer {VENDOR_TOKEN}":
            return JSONResponse({"error": "token expired or invalid"}, 401)
        body = await request.body()
        try:
            root = xmlsafe.parse(body)
        except (etree.XMLSyntaxError, xmlsafe.UnsafeXML) as exc:
            return JSONResponse({"accepted": False, "errors": [str(exc)]}, 422)
        errors = [] if schema.validate(root) else [e.message for e in schema.error_log]
        ns = {"x": root.nsmap.get(None)}
        rows = [] if errors else root.findall("x:Worker", ns)
        for row in rows:
            code = row.findtext("x:CostCenter", namespaces=ns)
            if code not in VENDOR_COST_CENTERS:
                errors.append(f"Invalid reference: CostCenter {code} for EmployeeID {row.findtext('x:EmployeeID', namespaces=ns)}")
        if errors:
            return JSONResponse({"accepted": False, "errors": errors}, 422)
        if dry_run:
            return {"accepted": True, "dry_run": True, "would_import": len(rows), "total_records": len(vendor["records"])}
        key = request.headers.get("idempotency-key")
        if not key:
            return JSONResponse({"error": "Idempotency-Key is required"}, 400)
        digest = hashlib.sha256(body).hexdigest()
        with lock:
            if key in vendor["imports"]:
                if vendor["imports"][key] != digest:
                    return JSONResponse({"error": "Idempotency-Key was used for a different payload"}, 409)
                return {"accepted": True, "duplicate": True, "imported": 0, "total_records": len(vendor["records"])}
            vendor["imports"][key] = digest
            for row in rows:
                vendor["records"][row.findtext("x:EmployeeID", namespaces=ns)] = digest
        return {"accepted": True, "duplicate": False, "imported": len(rows), "total_records": len(vendor["records"])}

    return app


def reference(parent, name: str, id_type: str, value: str):
    """Like a real tenant, lists the internal WID before the readable ID."""
    node = el(parent, name)
    el(node, "ID", hashlib.md5(f"{id_type}/{value}".encode(), usedforsecurity=False).hexdigest(), type="WID")
    el(node, "ID", value, type=id_type)
    return node


def get_workers_response(workers: list[dict], page: int, count: int) -> etree._Element:
    root = etree.Element(f"{{{WD}}}Get_Workers_Response", {f"{{{WD}}}version": VERSION}, nsmap={"wd": WD})
    chunk = workers[(page - 1) * count : page * count]
    results = el(root, "Response_Results")
    el(results, "Total_Results", str(len(workers)))
    el(results, "Total_Pages", str(math.ceil(len(workers) / count)))
    el(results, "Page_Results", str(len(chunk)))
    el(results, "Page", str(page))
    data = el(root, "Response_Data")
    for w in chunk:
        _worker_xml(el(data, "Worker"), w)
    return root


def _worker_xml(node, w: dict) -> None:
    reference(node, "Worker_Reference", "Employee_ID", w["worker_id"])
    el(node, "Worker_Descriptor", w["name"])
    d = el(node, "Worker_Data")
    el(d, "Worker_ID", w["worker_id"])

    first, last = w["name"].split(" ", 1)
    legal = el(el(el(d, "Personal_Data"), "Name_Data"), "Legal_Name_Data")
    detail = el(legal, "Name_Detail_Data", Formatted_Name=w["name"], Reporting_Name=f"{last}, {first}")
    reference(detail, "Country_Reference", "ISO_3166-1_Alpha-2_Code", "US")
    el(detail, "First_Name", first)
    el(detail, "Last_Name", last)

    employment = el(d, "Employment_Data")
    job = el(employment, "Worker_Job_Data", Primary_Job="1")
    position = el(job, "Position_Data", Effective_Date=w["hire_date"])
    el(position, "Position_ID", "P-" + w["worker_id"])
    el(position, "Position_Title", w["title"])
    el(position, "Business_Title", w["title"])
    el(position, "Start_Date", w["hire_date"])
    site = el(position, "Business_Site_Summary_Data")
    reference(site, "Location_Reference", "Location_ID", re.sub(r"\W+", "_", w["location"]).upper())
    el(site, "Name", w["location"])
    if w["manager_id"]:
        reference(position, "Manager_as_of_last_detected_manager_change_Reference", "Employee_ID", w["manager_id"])
    status = el(employment, "Worker_Status_Data")
    active = w["termination_date"] is None
    el(status, "Active", "true" if active else "false")
    el(status, "Hire_Date", w["hire_date"])
    el(status, "Terminated", "false" if active else "true")
    if not active:
        el(status, "Termination_Date", w["termination_date"])

    summary = el(el(el(d, "Compensation_Data"), "Employee_Compensation_Summary_Data"), "Annualized_Summary_Data")
    el(summary, "Total_Base_Pay", w["annual_salary"])
    reference(summary, "Currency_Reference", "Currency_ID", "USD")

    orgs = el(d, "Organization_Data")
    for kind, id_type, code, name in (
        ("SUPERVISORY", "Organization_Reference_ID", w["department_id"], w["department"]),
        ("COST_CENTER", "Cost_Center_Reference_ID", w["cost_center"], w["cost_center"]),
        ("PAY_GROUP", "Organization_Reference_ID", w["pay_group"], w["pay_group"]),
    ):
        holder = el(orgs, "Worker_Organization_Data")
        reference(holder, "Organization_Reference", id_type, code)
        org = el(holder, "Organization_Data")
        el(org, "Organization_Reference_ID", code)
        el(org, "Organization_Name", name)
        reference(org, "Organization_Type_Reference", "Organization_Type_ID", kind)


app = create_app()
