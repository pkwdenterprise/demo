# Private AI Appliance and Workday portfolio

| Folder | What it holds |
| --- | --- |
| [appliance](appliance) | A working demo of the Private AI Appliance with the case study examples |
| [workday-portfolio](workday-portfolio) | Eight working prototypes for HR, payroll and HRIS teams, ten simulated Workday Extend apps, and the toolkit they are built on |
| [docs](docs) | Two decks on the Private AI Appliance, as PDFs and as [Markdown](docs/deck) |
| [scripts](scripts) | `build_decks.sh`, which builds the PDFs |

## Private AI Appliance

A custom, secure AI appliance that would run in a customer's own data center or private cloud, set up with the toolkit in `workday-portfolio`. For now, it covers Workday and ServiceNow only. The [demo](appliance) runs the core design from the decks on invented data: an isolated core, a gateway, and the joiner, mover and leaver examples. The packaged product is planned, not built.

- [The appliance](docs/appliance-deck.pdf): the problem, the solution, ground rules, testing, the toolkit and next steps
- [Case study](docs/case-study-joiners-movers-leavers.pdf): one use of it, for joiners, movers and leavers across Workday and ServiceNow

## Workday portfolio

Run its commands from inside its folder:

```bash
cd workday-portfolio
docker compose up --build
```

Then open http://127.0.0.1:8080. Its [README](workday-portfolio/README.md) covers the rest.

Everything here uses invented people and simulated systems. The project is not affiliated with Workday or ServiceNow.
