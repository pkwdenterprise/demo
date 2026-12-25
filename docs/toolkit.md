# The consulting toolkit

`wdkit` is a Python package a client can run on their own infrastructure. The prototypes are examples of what can be built on it.

| Need | Module | How it works |
| --- | --- | --- |
| Get data out of Workday | `workday.py` | `Get_Workers` over SOAP with paging, and custom reports as JSON |
| Limit what comes in | `privacy.py` | A list of allowed fields per dataset. Anything not listed is dropped |
| Store it safely | `store.py` | One SQLCipher file, encrypted with AES-256 |
| Control who reads it | `authz.py` | Deny by default, with scope by role and reporting line |
| Hide people from outside services | `privacy.py` | Names and IDs become tokens, and secrets are removed |
| Check a dataset before sharing | `privacy.py` | k-anonymity: how small the smallest identifiable group is |
| Keep answers honest | `explain.py` | Citations and figures are checked against the evidence |
| Control changes | `approvals.py`, `audit.py` | Second-person approval and a hash-linked audit trail |
| Spot breaking changes | `contracts.py` | Compares two WSDL or XSD versions |

## From the command line

```bash
uv run wdkit --help
```

`extract` pulls workers or a report into an encrypted file. `risk` measures re-identification risk in a CSV. `redact` cleans text. `contracts-fetch` and `contracts-diff` handle Workday contracts. `audit-verify` checks an audit trail.

## Choices made

The starting point was a list of open-source components. Fewer pieces means less for a client's security team to review, so most were replaced by small modules.

| Considered | Decision |
| --- | --- |
| Meltano and its Workday connector | Not used. A direct client covers one source with no scheduling. Worth adding when a client needs several sources on a schedule |
| Presidio | Not used. HR data is mostly structured, and known names can be replaced exactly. Add it if free text such as case notes comes into scope |
| ARX | Replaced by a k-anonymity check. Use ARX when a dataset has to be formally anonymized |
| Open Policy Agent | Replaced by a short YAML policy. Use it if the client already runs it |
| DuckDB | Not used. In the version tested, writing an encrypted file needed an extension downloaded at run time. SQLCipher doesn't |
| LiteLLM and Ollama | Optional and off by default. A language model can be connected for wording and reading questions, through any OpenAI-compatible endpoint: set `WDKIT_LLM_BASE_URL` and `WDKIT_LLM_MODEL`. Names and IDs in explanations are replaced first, and the output has to pass the evidence check. Tested with stand-in replies only |

## For a new client

1. Agree on the questions to answer, then list only the fields those need in `config/privacy.yaml`.
2. Ask for an integration user with access to those fields and nothing more.
3. Set `WORKDAY_BASE_URL`, `WORKDAY_TENANT`, `WORKDAY_USERNAME`, `WORKDAY_PASSWORD`, `WORKDAY_REPORT_OWNER` and `WDKIT_DB_KEY`. Point them at a non-production tenant first.
4. Run `wdkit extract worker` and review the summary of kept and dropped fields with the client's privacy lead.
5. Replace the persona menu with the client's single sign-on before anyone else uses it.
