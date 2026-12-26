# Extend examples

Ten apps a company could build with Workday Extend. Each one is a working simulation with the design behind it: data model, screens, approvals and security.

> **Simulated.** These were not built with Workday Extend and have not been deployed to a Workday tenant. The people and data are invented, and the project is not affiliated with Workday.

## Run them

```bash
uv run python extend-examples/run.py
```

Then open http://127.0.0.1:8090. Pick a person to step into, and follow the number beside a name to see who has the next step. **Start over** puts everything back.

## The apps

| | App | Question it answers | Built on |
| --- | --- | --- | --- |
| 1 | [Pay question helper](01-pay-question-helper/DESIGN.md) | Why is my pay different this time? | Payroll Detective |
| 2 | [Stuck request tracker](02-stuck-request-tracker/DESIGN.md) | Where are my hires and transfers, and who has them? | Process Detective |
| 3 | [Access request with impact preview](03-access-request-preview/DESIGN.md) | What would this access change open up? | Security Detective |
| 4 | [Data correction queue](04-data-correction-queue/DESIGN.md) | Which vendor records are wrong, and who approved the fix? | Reconciliation |
| 5 | [Equipment tracking](05-equipment-tracking/DESIGN.md) | Who has our laptops and badges, and did leavers return them? | New |
| 6 | [Certification tracker](06-certification-tracker/DESIGN.md) | Whose certifications are about to expire, and which teams are exposed? | New |
| 7 | [Return to work and accommodations](07-return-to-work/DESIGN.md) | How do I ask for support without everyone knowing why? | New |
| 8 | [Internal gig board](08-gig-board/DESIGN.md) | Who could help with this short project? | New |
| 9 | [Relocation request](09-relocation-request/DESIGN.md) | What would this move cost, and who needs to approve it? | New |
| 10 | [Employee recognition](10-recognition/DESIGN.md) | How do we thank people without overspending? | New |

## How the design and the simulation stay together

Each folder has a `design.yaml`. The simulator reads it and enforces it: field types and required fields, who can see or change each record, which fields are secured separately, and who has each approval step. `app.py` holds only the rules that are special to that app. `DESIGN.md` is generated from the same file:

```bash
uv run python extend-examples/run.py --write-designs
```

The simulator won't start if a design breaks one of the published Extend limits it checks, such as 50 fields or 10 links on one business object. Those limits come from Workday's course manuals on [business objects](https://doc.workday.com/workday-education/en-us/course-manuals/workday-extend-for-developers/model-component-business-objects-and-security-doma.html) and [data modeling](https://doc.workday.com/workday-education/en-us/course-manuals/workday-extend-model-components-and-orchestrations/data-modeling.html). Check them again before a real build.

## What this doesn't show

- The designs describe Extend components. They aren't component files, and can't be uploaded to Workday.
- Each design ends with what to confirm in a real tenant. Several name a Workday product that may already do the job.
- Choosing a person from a menu isn't a login. Don't use real data.
