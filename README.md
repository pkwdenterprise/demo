# Workday Demo Portfolio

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

Then open http://127.0.0.1:8080. The [demo script](docs/demo-script.md) is a ten-minute walkthrough. To read about it without running it, see the [13-page PDF](docs/workday-demo-portfolio.pdf).

## How it works

```
Browser → API → permission check → domain rules → evidence check → answer
                                        ↑
         encrypted store ← privacy policy ← Workday client ← mock tenant (SOAP, reports)
                                                           ← vendor files (CSV)
```

**Every answer is tied to records.** Domain rules work out each result and write it as sentences that cite record IDs. A check then confirms that each cited record exists and that every figure appears in it.

**Questions never become raw SQL.** In the Report Builder, a question fills in a small query plan. The plan is checked against the approved fields and the person's permissions before it becomes SQL.

**Nothing changes without a second person.** Corrections, reminders, replays and access changes go to an approval queue. Nobody can approve their own request or a change that affects them. An approved replay sends exactly the file that was approved. Every decision goes into a tamper-evident audit trail.

**Unknown stays unknown.** Amounts that can't be explained are reported as unresolved. The Payroll Detective doesn't guess at tax.

## Extend examples

[extend-examples](extend-examples) holds ten simulated apps that could be built with Workday Extend, each with its data model, screens, approvals and security. There is a separate [PDF of all ten](docs/extend-examples.pdf).

```bash
uv run python extend-examples/run.py
```

Then open http://127.0.0.1:8090. With Docker, they start alongside the prototypes.

## Private AI Appliance

Two decks describe a custom, secure AI appliance that would run in a customer's own data center or private cloud, set up with the toolkit in this repository. For now, it covers Workday and ServiceNow only. Both are demonstrations: the packaged appliance and the ServiceNow side are planned, not built.

- [The appliance](docs/appliance-deck.pdf): the problem, the solution, ground rules, testing, the toolkit and next steps
- [Case study](docs/case-study-joiners-movers-leavers.pdf): one use of it, for joiners, movers and leavers across Workday and ServiceNow

The decks are written in [Markdown](docs/deck), and the PDFs are built from it.

## Tests

```bash
uv run wdkit contracts-fetch
```

```bash
uv run pytest
```

The first command downloads Workday's public contract so the mock's messages can be validated against it. Without it, those tests are skipped. The rest cover every acceptance criterion, who is refused what, and the toolkit itself.

## Where things are

| Path | Contents |
| --- | --- |
| `src/wdkit` | The consulting toolkit. See [docs/toolkit.md](docs/toolkit.md) |
| `src/portfolio` | The eight prototypes, API and browser interface |
| `src/mock_workday` | The simulated tenant and payroll vendor |
| `extend-examples` | Ten simulated Extend apps and their designs |
| `config` | Privacy, access, mapping, report and task rules, all editable without code |
| `docs/contracts.md` | What is a real Workday contract and what is simulated |

## Limits

- The persona menu is a demo, not a login. It only works with the demo tenant, on your own computer. For anything else, [turn on company sign-in](docs/toolkit.md#company-sign-in).
- Moving to a real tenant means changing the connection settings and building tenant reports. Permissions, behavior and performance would all need a pilot.
- The evidence check catches unsupported figures and sources. It can't judge every choice of words, so a person still reviews.
