# Data correction queue: Extend design

> **Simulated.** This is a design proposal and a working simulation. It was not built with Workday Extend, has not been deployed to a Workday tenant, and uses invented people and data.

Mismatches with the payroll and benefits vendors arrive in one queue, each with its evidence. Payroll prepares a fix, HR approves it, and only then does it go to the vendor.

Generated from `design.yaml`, the file the simulator runs on. Edit that file, then run `python run.py --write-designs`.

## Data model

**Read from Workday, never copied into the app**

| Data | How |
| --- | --- |
| Workers, salaries, hire dates and pay groups | Workday's worker data, through a report |
| Vendor records | Files from the payroll and benefits vendors, compared by an orchestration each night |

### Data correction

One mismatch between Workday and a vendor, and the fix for it. Secured by **Data Corrections**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Finding | TEXT | Yes | Stops the same mismatch from being added twice. Indexed. |
| Worker | SINGLE_INSTANCE → Worker |   | Empty when the vendor has a record Workday doesn't know. |
| Person | TEXT | Yes |   |
| System | TEXT | Yes | One of: Payroll vendor, Benefits vendor. |
| Issue | TEXT | Yes |   |
| Effect on annual pay | CURRENCY | Yes |   |
| Fix | TEXT | Yes |   |
| Change from | TEXT |   |   |
| Change to | TEXT |   |   |
| Note | TEXT |   | Asked as "What did you check?". |
| Status | TEXT |   |   |

## Screens

| Screen | Who sees it | What it does |
| --- | --- | --- |
| Queue | Payroll Specialist, HR Partner | Lists mismatches, largest first. Opening one shows why the records differ and the proposed fix |
| Sent to vendors | Payroll Specialist, HR Partner | Lists approved fixes with who prepared and who approved each one |

## Approvals

### Data Correction Event

Runs on **Data correction**.

| Step | Type | What happens | Who | Condition |
| --- | --- | --- | --- | --- |
| a | Initiation | Prepare the fix | Payroll Specialist |   |
| b | Approval | Approve the fix | HR Partner |   |
| c | Service | Send it to the vendor | Workday |   |

## Security

| Domain | Protects |
| --- | --- |
| Data Corrections | Mismatches, including salaries, and the fixes for them |

| Domain | Security group | Access | Which records |
| --- | --- | --- | --- |
| Data Corrections | Payroll Specialist | Modify | All records |
| Data Corrections | HR Partner | View | All records |

## Orchestrations

| Name | Starts | Does |
| --- | --- | --- |
| Nightly comparison | When both vendor files arrive | Compares them with Workday and adds new mismatches to the queue |
| Send correction | After approval | Adds the fix to the next correction file for the vendor |

## Checks

- Fields: 11 on the largest object, limit 50
- Derived fields: 0 on the largest object, limit 40
- Links to other objects: 1 on the largest object, limit 10
- Indexed fields: 1 on the largest object, limit 5
- Links to delivered Workday objects: 1 in the app, limit 25
- Every field has a supported type, and every link points to an object that exists
- Every object is secured by a domain, and every domain has a policy
- Every security group is defined
- Row security follows at most one link
- Each process starts at step a and uses one letter per step

## To confirm in a real tenant

- How each vendor accepts corrections. Some take files, some need a person to use their website
- Volume. A first comparison at a large client can find thousands of mismatches and needs grouping
