# What's real and what's simulated

## Validated against Workday's published contract

| Operation | Service and version | Used for |
| --- | --- | --- |
| `Get_Workers` | Human_Resources v47.1 (SOAP) | Workers, jobs, pay, organizations and status |

The test suite validates the request and every page of the mock's response against the public XSD, once `wdkit contracts-fetch` has downloaded it. Sources, dates and checksums are in [`contracts/provenance.json`](../contracts/provenance.json). The files belong to Workday and aren't committed.

A valid message isn't proof of matching behavior. Which fields a real tenant returns depends on its configuration and the integration user's permissions.

## Simulated

| Item | Why | What replaces it in a real tenant |
| --- | --- | --- |
| Six custom reports: pay results, worker events, process definitions, process instances, security configuration, integration runs | Report names and fields belong to each tenant | Custom reports built by the client and enabled as a web service |
| SOAP faults | Modeled on Workday's fault style, not validated | Real fault responses |
| `/external/payroll-vendor/imports` | An invented vendor | The client's vendor |
| `worker_export_v1.xsd` and `v2.xsd` | An invented file format with planted breaking changes | The client's agreed formats, or two versions of a Workday contract |
| Security groups, domains and policies | A small policy engine with simple precedence rules | The tenant's security configuration, which has more rules than this |
| Task paths and `sim://` links | Menus differ per tenant | The tenant's own task list |

No REST resources are called. No official endpoint has been invented: paths under `/external` are the mock's own.

## Comparing real versions

The same comparison used in Regression Testing works on Workday's own contracts:

```bash
uv run wdkit contracts-fetch --version v44.0
```

```bash
uv run wdkit contracts-diff contracts/official/Human_Resources_v44.0.xsd contracts/official/Human_Resources_v47.1.xsd
```

This reports 22 breaking changes and 715 additions. It compares structure only, so a change in behavior behind the same structure won't show.
