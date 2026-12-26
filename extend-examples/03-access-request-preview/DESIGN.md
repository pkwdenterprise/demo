# Access request with impact preview: Extend design

> **Simulated.** This is a design proposal and a working simulation. It was not built with Workday Extend, has not been deployed to a Workday tenant, and uses invented people and data.

Someone who needs to see a record finds out how many records each possible change would open. They pick the smallest one, and it goes for approval with the count attached.

Generated from `design.yaml`, the file the simulator runs on. Edit that file, then run `python run.py --write-designs`.

## Data model

**Read from Workday, never copied into the app**

| Data | How |
| --- | --- |
| Security groups, their members, and domain policies | Workday security reports, run by an account the requester can't use |
| Which organization each worker belongs to | Workday's worker data, through REST |

### Access request

One person's request for one kind of access. The impact is measured by the app and can't be edited. Secured by **Access Requests**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Requester | SINGLE_INSTANCE → Worker | Yes |   |
| Action | TEXT | Yes | Asked as "What do you need to do?". One of: view, modify. |
| Kind of data | TEXT | Yes | One of: Compensation, Payroll results, Time off, Worker profile. |
| Record for | SINGLE_INSTANCE → Worker | Yes | Asked as "Whose record?". |
| Reason | TEXT | Yes | Asked as "Why do you need it?". |
| Needed until | DATE | Yes |   |
| Change requested | TEXT |   |   |
| Change key | TEXT |   |   |
| Records opened | DECIMAL |   | Extra worker records the change would open. |
| Also opens | TEXT |   | Other kinds of data the same change would open. |
| Status | TEXT |   |   |

## Screens

| Screen | Who sees it | What it does |
| --- | --- | --- |
| Request access | Employee As Self | Says whether the person already has access. If not, it shows each change that would work and how many records it opens |
| Requests | Security Administrator, Executive | Shows the reason, the measured impact and the approval history |

## Approvals

### Access Request Event

Runs on **Access request**.

| Step | Type | What happens | Who | Condition |
| --- | --- | --- | --- | --- |
| a | Initiation | Request access | Person who started it |   |
| b | Approval | Check the need | Security Administrator |   |
| c | Approval | Approve a high-impact change | Executive | Opens more than 20 records |
| d | Action | Make the change in Workday | Security Administrator |   |

## Security

| Domain | Protects |
| --- | --- |
| Access Requests | Who asked for what access, why, and what it would open |

| Domain | Security group | Access | Which records |
| --- | --- | --- | --- |
| Access Requests | Employee As Self | Modify | Where they are the requester |
| Access Requests | Security Administrator | View | All records |
| Access Requests | Executive | View | Records with a step assigned to them |

## Orchestrations

| Name | Starts | Does |
| --- | --- | --- |
| Measure impact | When a request is previewed | Reads the security setup, tests each change on a copy, and returns counts only |
| Access ends | On the 'needed until' date | Asks the security administrator to remove the access |

## Checks

- Fields: 11 on the largest object, limit 50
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

- The change itself is made by an administrator in Workday, not by this app. Confirm that suits the client's audit rules
- Real tenants have many more security group types than this model. The impact check has to be proven against known cases first
- The account that reads the security setup needs its own review
