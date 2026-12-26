# Stuck request tracker: Extend design

> **Simulated.** This is a design proposal and a working simulation. It was not built with Workday Extend, has not been deployed to a Workday tenant, and uses invented people and data.

Managers see their open hires and job changes, who has each one and for how long, and can send that person a reminder.

Generated from `design.yaml`, the file the simulator runs on. Edit that file, then run `python run.py --write-designs`.

## Data model

**Read from Workday, never copied into the app**

| Data | How |
| --- | --- |
| Hire and job change events | Workday's business process data, through a report or REST. Workday's own process security applies. |
| Workflow steps and target times | Workday's business process definitions |

### Request reminder

One reminder about one step. It records that someone was asked, and changes nothing else. Secured by **Request Reminders**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Request | TEXT | Yes | The Workday event ID. Indexed. |
| Subject | TEXT | Yes |   |
| Step | TEXT | Yes |   |
| Worker it's about | SINGLE_INSTANCE → Worker | Yes |   |
| Sender | SINGLE_INSTANCE → Worker | Yes |   |
| Recipient | SINGLE_INSTANCE → Worker | Yes |   |
| Sent on | DATE | Yes |   |
| Message | TEXT | Yes |   |

## Screens

| Screen | Who sees it | What it does |
| --- | --- | --- |
| Open requests | Manager, HR Partner | Lists open requests with who has each one. Opening one shows every step, what is late and what it holds up. |
| Reminders for me | Employee As Self | Shows reminders other people have sent this person |

## Approvals

None needed. A reminder can't approve, skip or reassign a step, so it doesn't need approval. To prevent nagging, the app allows one reminder per step per day.

## Security

| Domain | Protects |
| --- | --- |
| Request Reminders | Who was reminded about which step |

| Domain | Security group | Access | Which records |
| --- | --- | --- | --- |
| Request Reminders | Manager | Modify | Where the worker it's about reports to them |
| Request Reminders | Employee As Self | View | Where they are the recipient |
| Request Reminders | HR Partner | Modify | All records |

## Orchestrations

| Name | Starts | Does |
| --- | --- | --- |
| Send reminder | When a reminder is saved | Sends a Workday notification or an email to the person who has the step |

## Checks

- Fields: 8 on the largest object, limit 50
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

- Which process fields a manager can read through the tenant's process security policies
- Whether step target times are kept in the process definition or have to be stored in the app
- Workday can send its own reminders on a schedule. Check whether they already cover this need
