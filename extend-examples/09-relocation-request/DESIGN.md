# Relocation request: Extend design

> **Simulated.** This is a design proposal and a working simulation. It was not built with Workday Extend, has not been deployed to a Workday tenant, and uses invented people and data.

An employee enters a few details and sees an itemized estimate straight away. Approvals depend on the amount, so small moves stay quick.

Generated from `design.yaml`, the file the simulator runs on. Edit that file, then run `python run.py --write-designs`.

## Data model

**Read from Workday, never copied into the app**

| Data | How |
| --- | --- |
| The worker's current location, manager and job | Workday's worker data, through REST |
| Distance between offices | A small table in the app. A mapping service could replace it |

### Relocation rate

One allowance from the relocation policy. HR can change the amount without changing the app. Secured by **Relocation Rates**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Code | TEXT | Yes | Indexed. |
| Item | TEXT | Yes |   |
| Amount | CURRENCY | Yes |   |
| Basis | TEXT | Yes |   |

### Relocation request

One proposed move. Secured by **Relocation Requests**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Worker | SINGLE_INSTANCE → Worker | Yes |   |
| From location | SINGLE_INSTANCE → Location | Yes |   |
| Moving to | SINGLE_INSTANCE → Location | Yes |   |
| Move date | DATE | Yes |   |
| People moving, including you | DECIMAL | Yes |   |
| Current home | TEXT | Yes | One of: Renting, Own a home, Neither. |
| Days of temporary housing | DECIMAL | Yes |   |
| Reason | TEXT | Yes | Asked as "Why are you moving?". |
| Estimate | CURRENCY |   | The sum of the cost lines. Set by the app. |
| Status | TEXT |   |   |

### Relocation cost line

One line of the estimate, with how it was worked out. Rates are copied, so later changes don't alter an approved request. Secured by **Relocation Costs**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Request | SINGLE_INSTANCE → Relocation request | Yes |   |
| Item | TEXT | Yes |   |
| Basis | TEXT | Yes |   |
| Amount | CURRENCY | Yes |   |

## Screens

| Screen | Who sees it | What it does |
| --- | --- | --- |
| Plan a move | Employee As Self | Collects the details, shows the itemized estimate and who will approve it, then sends it |
| Requests | Manager, HR Partner, Finance Partner | Shows the move, each cost line and the approval history |
| Rates | HR Partner | Lets HR change the policy amounts |

## Approvals

### Relocation Request Event

Runs on **Relocation request**.

| Step | Type | What happens | Who | Condition |
| --- | --- | --- | --- | --- |
| a | Initiation | Request the move | Person who started it |   |
| b | Approval | Approve the move | Manager of the worker |   |
| c | Approval | Check it against policy | HR Partner |   |
| d | Approval | Approve the cost | Finance Partner | The estimate is over $10,000 |
| e | Service | Start the move | Workday |   |

## Security

| Domain | Protects |
| --- | --- |
| Relocation Rates | The policy amounts |
| Relocation Requests | Who is moving, where and why |
| Relocation Costs | The itemized estimate |

| Domain | Security group | Access | Which records |
| --- | --- | --- | --- |
| Relocation Rates | Employee As Self | View | All records |
| Relocation Rates | HR Partner | Modify | All records |
| Relocation Requests | Employee As Self | Modify | Where they are the worker |
| Relocation Requests | Manager | View | Records with a step assigned to them |
| Relocation Requests | HR Partner | View | All records |
| Relocation Requests | Finance Partner | View | Records with a step assigned to them |
| Relocation Costs | Employee As Self | Modify | Where they are the request's worker |
| Relocation Costs | Manager | View | Where the request's worker reports to them |
| Relocation Costs | HR Partner | View | All records |
| Relocation Costs | Finance Partner | View | All records |

## Orchestrations

| Name | Starts | Does |
| --- | --- | --- |
| Start the move | After the last approval | Sends the move to the relocation vendor and asks HR to start the location change in Workday |

## Checks

- Fields: 10 on the largest object, limit 50
- Derived fields: 0 on the largest object, limit 40
- Links to other objects: 3 on the largest object, limit 10
- Indexed fields: 1 on the largest object, limit 5
- Links to delivered Workday objects: 3 in the app, limit 25
- Every field has a supported type, and every link points to an object that exists
- Every object is secured by a domain, and every domain has a policy
- Every security group is defined
- Row security follows at most one link
- Each process starts at step a and uses one letter per step

## To confirm in a real tenant

- All amounts here are invented. Load the client's own policy
- Relocation money is usually taxable income in the US. The estimate leaves tax out, so finance has to say how it's handled
- Which delivered Workday process should make the actual location change
