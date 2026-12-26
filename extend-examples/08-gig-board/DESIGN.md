# Internal gig board: Extend design

> **Simulated.** This is a design proposal and a working simulation. It was not built with Workday Extend, has not been deployed to a Workday tenant, and uses invented people and data.

Managers post short projects, employees apply, and the employee's own manager agrees to the hours before anyone is chosen.

Generated from `design.yaml`, the file the simulator runs on. Edit that file, then run `python run.py --write-designs`.

## Data model

**Read from Workday, never copied into the app**

| Data | How |
| --- | --- |
| Workers, managers and departments | Workday's worker data, through REST |

### Gig

One short project. Secured by **Gigs**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Title | TEXT | Yes |   |
| Description | TEXT | Yes | Asked as "What needs doing?". |
| Helpful skills | TEXT | Yes |   |
| Hours a week | DECIMAL | Yes |   |
| Starts | DATE | Yes |   |
| Ends | DATE | Yes |   |
| Places | DECIMAL | Yes |   |
| Posted by | SINGLE_INSTANCE → Worker | Yes |   |
| Status | TEXT |   | One of: Open, Filled. |
| Places left | Derived INTEGER |   | Places minus accepted applications |

### Gig application

One person applying to one gig. Secured by **Gig Applications**.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| Gig | SINGLE_INSTANCE → Gig | Yes |   |
| Applicant | SINGLE_INSTANCE → Worker | Yes |   |
| Gig owner | SINGLE_INSTANCE → Worker | Yes | Copied from the gig so the last step can be routed. |
| Why | TEXT | Yes | Asked as "Why would you like to do this?". |
| Status | TEXT |   |   |

## Screens

| Screen | Who sees it | What it does |
| --- | --- | --- |
| Board | Employee As Self | Lists open gigs. Opening one shows the details and an application form |
| My applications | Employee As Self | Shows each application and where it is |
| Gigs I posted | Manager | Posts a gig, compares applicants and chooses |
| Team hours | Manager | Shows the hours the manager's team has given to gigs and asks for approval of more |

## Approvals

### Gig Application Event

Runs on **Gig application**.

| Step | Type | What happens | Who | Condition |
| --- | --- | --- | --- | --- |
| a | Initiation | Apply | Person who started it |   |
| b | Approval | Agree to the hours | Manager of the worker |   |
| c | Approval | Choose the applicant | Gig owner |   |

## Security

| Domain | Protects |
| --- | --- |
| Gigs | The board itself |
| Gig Applications | Who applied and what was decided |

| Domain | Security group | Access | Which records |
| --- | --- | --- | --- |
| Gigs | Employee As Self | View | All records |
| Gigs | Manager | Modify | Where they are the posted by |
| Gig Applications | Employee As Self | Modify | Where they are the applicant |
| Gig Applications | Manager | View | Where the applicant reports to them |
| Gig Applications | Manager | View | Where they are the gig owner |

## Orchestrations

| Name | Starts | Does |
| --- | --- | --- |
| Gig ending | One week before a gig ends | Reminds both managers and asks whether it needs extending |

## Checks

- Fields: 9 on the largest object, limit 50
- Derived fields: 1 on the largest object, limit 40
- Links to other objects: 3 on the largest object, limit 10
- Indexed fields: 0 on the largest object, limit 5
- Links to delivered Workday objects: 3 in the app, limit 25
- Every field has a supported type, and every link points to an object that exists
- Every object is secured by a domain, and every domain has a policy
- Every security group is defined
- Row security follows at most one link
- Each process starts at step a and uses one letter per step

## To confirm in a real tenant

- Workday sells a talent marketplace that includes gigs. This makes sense only for a client who doesn't have it
- Whether gig work changes pay, overtime or job classification, especially for hourly staff
