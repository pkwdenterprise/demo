# Certification tracker: Extend design

> **Simulated.** This is a design proposal and a working simulation. It was not built with Workday Extend, has not been deployed to a Workday tenant, and uses invented people and data.

Records certificates and their expiry dates, reminds people in good time, and flags teams that will fall below the number of holders they need.

Generated from `design.yaml`, the file the simulator runs on. Edit that file, then run `python run.py --write-designs`.

## Data model

**Read from Workday, never copied into the app**

| Data | How |
| --- | --- |
| Workers, their managers and their organizations | Workday's worker data, through REST |

### Certification type

A kind of certificate, and how many people in a team need to hold it. Secured by **Certification Setup**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Name | TEXT | Yes |   |
| Issuer | TEXT | Yes |   |
| Valid for (months) | DECIMAL | Yes |   |
| Team that needs it | SINGLE_INSTANCE → Organization | Yes |   |
| Holders needed | DECIMAL | Yes |   |

### Worker certification

One certificate held by one person. A renewal is a new record, so the history is kept. Secured by **Worker Certifications**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Worker | SINGLE_INSTANCE → Worker | Yes |   |
| Certificate | SINGLE_INSTANCE → Certification type | Yes |   |
| Certificate number | TEXT | Yes |   |
| Issue date | DATE | Yes |   |
| Expires | DATE | Yes | Issue date plus the months the certificate is valid. Set by the app. Indexed. |
| Document | ATTACHMENT |   | The simulation stores a file name only. |
| Last reminded on | DATE |   | The app sets this when a reminder is sent. |
| Status | TEXT |   |   |
| Days left | Derived INTEGER |   | Expiry date minus today |

## Screens

| Screen | Who sees it | What it does |
| --- | --- | --- |
| Teams at risk | Manager, HR Partner | Compares valid certificates now, and in 30 days, with the number each team needs. Sends reminders |
| My certifications | Employee As Self | Shows expiry dates and lets the employee send a renewal |
| Renewals to check | HR Partner | Shows each renewal with its document for approval |

## Approvals

### Certification Renewal Event

Runs on **Worker certification**.

| Step | Type | What happens | Who | Condition |
| --- | --- | --- | --- | --- |
| a | Initiation | Send the renewal | Person who started it |   |
| b | Approval | Check the document | HR Partner |   |

## Security

| Domain | Protects |
| --- | --- |
| Certification Setup | Certificate types and team minimums |
| Worker Certifications | Each person's certificates and documents |

| Domain | Security group | Access | Which records |
| --- | --- | --- | --- |
| Certification Setup | Employee As Self | View | All records |
| Certification Setup | HR Partner | Modify | All records |
| Worker Certifications | Employee As Self | Modify | Where they are the worker |
| Worker Certifications | Manager | View | Where the worker reports to them |
| Worker Certifications | HR Partner | Modify | All records |

## Orchestrations

| Name | Starts | Does |
| --- | --- | --- |
| Expiry reminders | Daily | Reminds people 60, 30 and 7 days before a certificate expires, and tells their manager at 7 days |

## Checks

- Fields: 8 on the largest object, limit 50
- Derived fields: 1 on the largest object, limit 40
- Links to other objects: 2 on the largest object, limit 10
- Indexed fields: 1 on the largest object, limit 5
- Links to delivered Workday objects: 2 in the app, limit 25
- Every field has a supported type, and every link points to an object that exists
- Every object is secured by a domain, and every domain has a policy
- Every security group is defined
- Row security follows at most one link
- Each process starts at step a and uses one letter per step

## To confirm in a real tenant

- Workday already has a certifications section on worker profiles. Check whether it covers this, and add only the team minimums and reminders if so
- Which certificates are legally required, and what happens to someone's work when one expires
