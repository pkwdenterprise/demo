# Equipment tracking: Extend design

> **Simulated.** This is a design proposal and a working simulation. It was not built with Workday Extend, has not been deployed to a Workday tenant, and uses invented people and data.

The equipment team assigns laptops, badges and phones, employees confirm what they received, and everything a leaver holds is tracked until it's back.

Generated from `design.yaml`, the file the simulator runs on. Edit that file, then run `python run.py --write-designs`.

## Data model

**Read from Workday, never copied into the app**

| Data | How |
| --- | --- |
| Workers, managers, hire dates and termination dates | Workday's worker data, through REST. Never copied. |

### Asset

One physical item. Secured by **Equipment Inventory**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Asset tag | TEXT | Yes | Indexed. |
| Type | TEXT | Yes | One of: Laptop, Badge, Phone. |
| Model | TEXT | Yes |   |
| Cost | CURRENCY | Yes |   |
| Status | TEXT | Yes | One of: Available, Assigned, In repair, Write-off requested, Written off. |

### Asset assignment

Who had which item, and when. A new record for each handover, so history is never overwritten. Secured by **Equipment Assignments**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Asset | SINGLE_INSTANCE → Asset | Yes |   |
| Worker | SINGLE_INSTANCE → Worker | Yes |   |
| Assigned on | DATE | Yes |   |
| Receipt confirmed on | DATE |   | The app sets this when the employee confirms. |
| Collected by manager on | DATE |   | The app sets this when the manager confirms. |
| Returned on | DATE |   |   |
| Condition on return | TEXT |   | One of: Good, Damaged. |
| Due back | Derived DATE |   | Termination date plus 7 days |
| Days overdue | Derived INTEGER |   | Today minus due back, while nothing is returned |

### Asset write-off

A request to stop chasing an item and record its cost as lost. Secured by **Equipment Write-offs**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Asset | SINGLE_INSTANCE → Asset | Yes |   |
| Last held by | SINGLE_INSTANCE → Worker | Yes |   |
| Amount | CURRENCY | Yes |   |
| Reason | TEXT | Yes |   |
| Status | TEXT |   |   |

## Screens

| Screen | Who sees it | What it does |
| --- | --- | --- |
| Collect from leavers | Equipment Coordinator, Manager | Lists what each leaver still has and how late it is. Managers mark items collected, and coordinators check them in. |
| Assign | Equipment Coordinator | Shows people with no laptop and hands out available items |
| Inventory | Equipment Coordinator | Counts items by type and status, lists items that need attention, and shows one person's items |
| My equipment | Employee As Self | Shows the employee's items and lets them confirm receipt |
| Write-offs | Finance Partner, Equipment Coordinator | Shows loss requests and their approval |

## Approvals

### Asset Write-off Event

Runs on **Asset write-off**.

| Step | Type | What happens | Who | Condition |
| --- | --- | --- | --- | --- |
| a | Initiation | Request write-off | Equipment Coordinator |   |
| b | Approval | Approve the loss | Finance Partner |   |
| c | Service | Close the item | Workday |   |

## Security

| Domain | Protects |
| --- | --- |
| Equipment Inventory | The list of items, with cost and status |
| Equipment Assignments | Who holds or held each item |
| Equipment Write-offs | Loss requests and amounts |

| Domain | Security group | Access | Which records |
| --- | --- | --- | --- |
| Equipment Inventory | Equipment Coordinator | Modify | All records |
| Equipment Assignments | Equipment Coordinator | Modify | All records |
| Equipment Assignments | Employee As Self | View | Where they are the last held by |
| Equipment Assignments | Manager | View | Where the last held by reports to them |
| Equipment Write-offs | Equipment Coordinator | Modify | All records |
| Equipment Write-offs | Finance Partner | View | All records |

## Orchestrations

| Name | Starts | Does |
| --- | --- | --- |
| Start collection | When a termination is completed in Workday | Finds the worker's open assignments, sets the due date, and notifies the manager and coordinator |
| Overdue reminder | Daily | Reminds the manager about items past their due date |

## Checks

- Fields: 7 on the largest object, limit 50
- Derived fields: 2 on the largest object, limit 40
- Links to other objects: 2 on the largest object, limit 10
- Indexed fields: 1 on the largest object, limit 5
- Links to delivered Workday objects: 2 in the app, limit 25
- Every field has a supported type, and every link points to an object that exists
- Every object is secured by a domain, and every domain has a policy
- Every security group is defined
- Row security follows at most one link
- Each process starts at step a and uses one letter per step

## To confirm in a real tenant

- Whether the client already tracks laptops in an IT asset system. If so, this app should read from it
- Who may see that someone is leaving before their last day
- Local law and policy on deducting lost equipment from pay. This design doesn't do it
