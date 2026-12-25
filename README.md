# Workday AI portfolio

Eight working prototypes that answer questions HR, payroll and HRIS teams ask every week, built on one privacy-first consulting toolkit.

![Payroll Detective explaining an $800 drop in net pay, with each sentence linked to its records](docs/images/payroll.png)

| Prototype | Question it answers |
| --- | --- |
| Reconciliation | Which records disagree between HR, payroll and benefits? |
| Payroll Detective | Why did this paycheck drop by $800? |
| Report Builder | What was turnover by department this year? |
| Process Detective | Why is this onboarding stuck? |
| Integration Detective | Why did last night's export fail? |
| Regression Testing | What will this release break? |
| Security Detective | Why can't this manager see that record? |
| Navigation Assistant | Where do I request leave? |

These are portfolio demonstrations. The company, its 134 workers and its tenant are invented. Nothing here has been run against a live Workday tenant, and the project is not affiliated with Workday.

## Run it

With Docker:

```bash
docker compose up --build
```

Or with [uv](https://docs.astral.sh/uv/):

```bash
uv run python -m portfolio
```

Then open http://127.0.0.1:8080. The [demo script](docs/demo-script.md) is a ten-minute walkthrough.

## How it works

```
Browser → API → permission check → domain rules → evidence check → answer
                                        ↑
         encrypted store ← privacy policy ← Workday client ← mock tenant (SOAP, reports)
                                                           ← vendor files (CSV)
```

**Rules find the answer. A model may only reword it.** Domain code works out each result and drafts it as sentences tied to record IDs. If a model is connected, it can reorder and rephrase that draft. Its sentences are then checked: each must cite a record that exists, and every figure must appear in the records it cites. Sentences that fail are dropped. If the model hides an unresolved item or goes down, the rules-based answer is shown.

**A model never writes SQL and never sees a name.** In the Report Builder it can only fill in a small query plan, which is validated before it becomes SQL. In explanations, names and worker IDs are replaced with tokens before the text leaves the process.

**Nothing changes without a second person.** Corrections, reminders, replays and access changes go to an approval queue. Nobody can approve their own request, and each decision goes into a tamper-evident audit trail.

**Unknown stays unknown.** Amounts that can't be explained are reported as unresolved. The Payroll Detective doesn't guess at tax.

## Connect a model (optional)

Everything works without one. Any OpenAI-compatible endpoint will do, such as Ollama or a LiteLLM proxy:

```bash
WDKIT_LLM_BASE_URL=http://localhost:11434/v1 WDKIT_LLM_MODEL=your-model uv run python -m portfolio
```

The model path is tested with stand-in replies, including bad ones. It hasn't been evaluated against a particular model.

## Tests

```bash
uv run wdkit contracts-fetch
```

```bash
uv run pytest
```

The first command downloads Workday's public contract so the mock's messages can be validated against it. Without it, those tests are skipped. The rest cover every acceptance criterion in [reqs-docs](reqs-docs), who is refused what, and the toolkit itself.

## Where things are

| Path | Contents |
| --- | --- |
| `src/wdkit` | The consulting toolkit. See [docs/toolkit.md](docs/toolkit.md) |
| `src/portfolio` | The eight prototypes, API and browser interface |
| `src/mock_workday` | The simulated tenant and payroll vendor |
| `config` | Privacy, access, mapping, report and task rules, all editable without code |
| `docs/contracts.md` | What is a real Workday contract and what is simulated |

## Limits

- The persona menu is a demo, not a login. Don't expose this app with real data.
- Moving to a real tenant means changing the connection settings and building tenant reports. Permissions, behavior and performance would all need a pilot.
- The evidence check catches invented figures and sources. It can't catch every misleading choice of words, so a person still reviews.
