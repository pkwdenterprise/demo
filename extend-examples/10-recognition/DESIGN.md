# Employee recognition: Extend design

> **Simulated.** This is a design proposal and a working simulation. It was not built with Workday Extend, has not been deployed to a Workday tenant, and uses invented people and data.

Anyone can recognize a colleague with a small award. The recipient's manager approves it, and the team's budget is held from the moment it's sent.

Generated from `design.yaml`, the file the simulator runs on. Edit that file, then run `python run.py --write-designs`.

## Data model

**Read from Workday, never copied into the app**

| Data | How |
| --- | --- |
| Workers, managers and organizations | Workday's worker data, through REST |

### Recognition budget

What one team can spend on awards in one quarter. Secured by **Recognition Budgets**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Team | SINGLE_INSTANCE → Organization | Yes |   |
| Manager | SINGLE_INSTANCE → Worker | Yes |   |
| Quarter | TEXT | Yes | Indexed. |
| Amount | CURRENCY | Yes |   |
| Spent | Derived DECIMAL |   | Sum of approved awards |
| Held | Derived DECIMAL |   | Sum of awards waiting for approval |
| Left | Derived DECIMAL |   | Amount minus spent, minus held |

### Award

One award from one person to another. Secured by **Awards**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Giver | SINGLE_INSTANCE → Worker | Yes |   |
| Recipient | SINGLE_INSTANCE → Worker | Yes | Asked as "Who are you thanking?". |
| Company value | TEXT | Yes | One of: Customer first, Teamwork, Craft, Ownership. |
| Message | TEXT | Yes | Asked as "What did they do?". |
| Amount in dollars | CURRENCY | Yes |   |
| Budget | SINGLE_INSTANCE → Recognition budget | Yes |   |
| Given on | DATE | Yes |   |
| Status | TEXT |   |   |

### Recognition post

What everyone sees once an award is approved. It never shows the amount. Secured by **Recognition Feed**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Giver | SINGLE_INSTANCE → Worker | Yes |   |
| Recipient | SINGLE_INSTANCE → Worker | Yes |   |
| Value | TEXT | Yes |   |
| Message | TEXT | Yes |   |
| Posted on | DATE | Yes |   |

## Screens

| Screen | Who sees it | What it does |
| --- | --- | --- |
| Give an award | Employee As Self | Sends an award and shows the giver's limit and history |
| Recognition | Employee As Self | Shows approved awards to everyone, without amounts |
| To approve | Manager, Executive | Shows each award beside the budget, and points out awards two people gave each other |
| Budgets | Manager, Finance Partner | Shows what each team has spent, what's held and what's left |

## Approvals

### Award Event

Runs on **Award**.

| Step | Type | What happens | Who | Condition |
| --- | --- | --- | --- | --- |
| a | Initiation | Send the award | Person who started it |   |
| b | Approval | Approve the award | Manager of the recipient |   |
| c | Service | Pay it and post it | Workday |   |

## Security

| Domain | Protects |
| --- | --- |
| Recognition Budgets | Team budgets and what's left |
| Awards | Amounts, and awards that are waiting or declined |
| Recognition Feed | Approved awards, without amounts |

| Domain | Security group | Access | Which records |
| --- | --- | --- | --- |
| Recognition Budgets | Manager | View | Where they are the manager |
| Recognition Budgets | Finance Partner | Modify | All records |
| Awards | Employee As Self | Modify | Where they are the giver |
| Awards | Manager | View | Where the recipient reports to them |
| Awards | Executive | View | Records with a step assigned to them |
| Awards | Finance Partner | View | All records |
| Recognition Feed | Employee As Self | View | All records |

## Orchestrations

| Name | Starts | Does |
| --- | --- | --- |
| Pay it and post it | After approval | Sends a one-time payment request to Workday, then adds the award to the feed |
| New quarter | On the first day of each quarter | Creates budgets from the amounts finance entered |

## Checks

- Fields: 8 on the largest object, limit 50
- Derived fields: 3 on the largest object, limit 40
- Links to other objects: 3 on the largest object, limit 10
- Indexed fields: 1 on the largest object, limit 5
- Links to delivered Workday objects: 6 in the app, limit 25
- Every field has a supported type, and every link points to an object that exists
- Every object is secured by a domain, and every domain has a policy
- Every security group is defined
- Row security follows at most one link
- Each process starts at step a and uses one letter per step

## To confirm in a real tenant

- Awards paid in money or gift cards are usually taxable. Payroll has to decide how to handle them
- Workday sells recognition and one-time payment features. Check what the client already has
- Whether contractors and hourly staff can take part
