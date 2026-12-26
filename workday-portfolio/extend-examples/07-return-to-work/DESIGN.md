# Return to work and accommodations: Extend design

> **Simulated.** This is a design proposal and a working simulation. It was not built with Workday Extend, has not been deployed to a Workday tenant, and uses invented people and data.

An employee asks for changes at work in a short guided form. Health details stay with one case specialist, and the manager sees only the adjustments they're asked to support.

Generated from `design.yaml`, the file the simulator runs on. Edit that file, then run `python run.py --write-designs`.

## Data model

**Read from Workday, never copied into the app**

| Data | How |
| --- | --- |
| Workers and their managers | Workday's worker data, through REST |

### Support case

One request for support. Health fields sit in their own security domain, apart from the rest of the case. Secured by **Support Cases**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Worker | SINGLE_INSTANCE → Worker | Yes |   |
| Kind | TEXT | Yes | Asked as "What do you need?". One of: Returning to work after leave, Adjustment to my current job. |
| Needed from | DATE | Yes | Asked as "From when?". |
| Difficulty | TEXT | Yes | Asked as "Which parts of your job are difficult right now?". |
| Health details | TEXT |   | Secured separately by Case Health Details. |
| Note from a health provider | ATTACHMENT |   | Secured separately by Case Health Details. |
| Status | TEXT |   |   |

### Work adjustment

One practical change to how someone works. It never says why. Secured by **Work Adjustments**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Case | SINGLE_INSTANCE → Support case | Yes |   |
| Adjustment | TEXT | Yes | Asked as "What will change?". |
| Starts | DATE | Yes |   |
| Review date | DATE | Yes |   |

### Health details opened

A line for every time someone else opens the health details. The employee can see it. Secured by **Case Access Log**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Case | SINGLE_INSTANCE → Support case | Yes |   |
| Opened by | SINGLE_INSTANCE → Worker | Yes |   |
| Opened on | DATE | Yes |   |
| Reason | TEXT | Yes | Asked as "Why do you need to open them?". |

## Screens

| Screen | Who sees it | What it does |
| --- | --- | --- |
| My support | Employee As Self | A guided request, then the plan, its progress and who has opened the health details |
| Cases | Case Specialist | Each case with its difficulties and plan. Health details stay closed until the specialist gives a reason |
| Team adjustments | Manager | Shows only the adjustments for the manager's own team, with no reason or case type |
| Totals | HR Partner | One count of open cases. Below five, it shows only that there are fewer than five |

## Approvals

### Support Case Event

Runs on **Support case**.

| Step | Type | What happens | Who | Condition |
| --- | --- | --- | --- | --- |
| a | Initiation | Ask for support | Person who started it |   |
| b | Action | Talk it through and propose adjustments | Case Specialist |   |
| c | Approval | Confirm the team can support this | Manager of the worker |   |
| d | Approval | Agree to the plan | Person who started it |   |

## Security

| Domain | Protects |
| --- | --- |
| Support Cases | The request, without health information |
| Case Health Details | Health details and provider notes |
| Work Adjustments | The practical changes that were agreed |
| Case Access Log | Who opened the health details and why |

| Domain | Security group | Access | Which records |
| --- | --- | --- | --- |
| Support Cases | Employee As Self | Modify | Where they are the worker |
| Support Cases | Case Specialist | Modify | All records |
| Case Health Details | Employee As Self | Modify | Where they are the worker |
| Case Health Details | Case Specialist | View | All records |
| Work Adjustments | Employee As Self | View | Where they are the case's worker |
| Work Adjustments | Case Specialist | Modify | All records |
| Work Adjustments | Manager | View | Where the case's worker reports to them |
| Case Access Log | Employee As Self | View | Where they are the case's worker |
| Case Access Log | Case Specialist | Modify | All records |

## Orchestrations

| Name | Starts | Does |
| --- | --- | --- |
| Review due | On each review date | Asks the case specialist to check in with the employee |

## Checks

- Fields: 7 on the largest object, limit 50
- Derived fields: 0 on the largest object, limit 40
- Links to other objects: 2 on the largest object, limit 10
- Indexed fields: 0 on the largest object, limit 5
- Links to delivered Workday objects: 2 in the app, limit 25
- Every field has a supported type, and every link points to an object that exists
- Every object is secured by a domain, and every domain has a policy
- Every security group is defined
- Row security follows at most one link
- Each process starts at step a and uses one letter per step

## To confirm in a real tenant

- The legal duties that apply, such as the ADA in the US, with the client's employment counsel. This is a design, not legal advice
- Whether health information may be stored in Workday at all. If not, keep only the adjustments here and link to the case system
- Who else can already reach this data, including reporting, integrations and administrators
- How long each part of a case has to be kept
