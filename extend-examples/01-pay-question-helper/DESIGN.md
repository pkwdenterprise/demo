# Pay question helper: Extend design

> **Simulated.** This is a design proposal and a working simulation. It was not built with Workday Extend, has not been deployed to a Workday tenant, and uses invented people and data.

An employee sees what changed between their last two payslips. If something still looks wrong, they send it to payroll with the evidence attached.

Generated from `design.yaml`, the file the simulator runs on. Edit that file, then run `python run.py --write-designs`.

## Data model

**Read from Workday, never copied into the app**

| Data | How |
| --- | --- |
| The employee's own payroll results for two periods | Workday payroll results, through a report limited to the person signed in |
| The employee's leave, benefit and pay change events | Workday reports, limited the same way |

### Pay question

One question about one change in pay. Secured by **Pay Questions**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Worker | SINGLE_INSTANCE → Worker | Yes |   |
| Earlier period | TEXT | Yes |   |
| Later period | TEXT | Yes |   |
| Change in net pay | CURRENCY | Yes |   |
| Question | TEXT | Yes | Asked as "What looks wrong?". |
| Your reply | TEXT |   |   |
| Status | TEXT |   |   |

### Pay question evidence

One line the employee chose to attach. Payroll sees only these lines, so nothing is shared by accident. Secured by **Pay Questions Evidence**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Question | SINGLE_INSTANCE → Pay question | Yes |   |
| Kind | TEXT | Yes |   |
| Statement | TEXT | Yes |   |
| Records | TEXT |   | IDs of the payroll and HR records behind the line. |

## Screens

| Screen | Who sees it | What it does |
| --- | --- | --- |
| My pay | Employee As Self | Explains the change line by line, then lets the employee choose evidence and send a question |
| My questions | Employee As Self | Shows each question, its reply and its progress |
| Questions to answer | Payroll Specialist | Lists open questions with the attached evidence, and sends the reply |

## Approvals

### Pay Question Event

Runs on **Pay question**.

| Step | Type | What happens | Who | Condition |
| --- | --- | --- | --- | --- |
| a | Initiation | Send the question | Person who started it |   |
| b | Action | Answer it | Payroll Specialist |   |
| c | Action | Confirm it's answered | Person who started it |   |

## Security

| Domain | Protects |
| --- | --- |
| Pay Questions | The question and the reply |
| Pay Questions Evidence | The lines attached to a question |

| Domain | Security group | Access | Which records |
| --- | --- | --- | --- |
| Pay Questions | Employee As Self | Modify | Where they are the worker |
| Pay Questions | Payroll Specialist | Modify | All records |
| Pay Questions Evidence | Employee As Self | Modify | Where they are the question's worker |
| Pay Questions Evidence | Payroll Specialist | View | All records |

## Orchestrations

| Name | Starts | Does |
| --- | --- | --- |
| Notify | When a step is assigned | Tells payroll about a new question and the employee about a reply |

## Checks

- Fields: 7 on the largest object, limit 50
- Derived fields: 0 on the largest object, limit 40
- Links to other objects: 1 on the largest object, limit 10
- Indexed fields: 0 on the largest object, limit 5
- Links to delivered Workday objects: 1 in the app, limit 25
- Every field has a supported type, and every link points to an object that exists
- Every object is secured by a domain, and every domain has a policy
- Every security group is defined
- Row security follows at most one link
- Each process starts at step a and uses one letter per step

## To confirm in a real tenant

- Which payroll provider holds the results. If it isn't Workday, the results have to be loaded or read from that provider
- Managers have no access here, by design. Confirm that suits the client
- Workday Help, if the client has it, may be a better home for the questions themselves
