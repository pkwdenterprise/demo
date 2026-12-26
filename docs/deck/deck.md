---
marp: true
theme: deck
lang: en
title: Joiners, movers and leavers across Workday and ServiceNow
---

<!-- _class: night cover -->
<!-- _header: "Introduction" -->

<p class="lead">Workday and ServiceNow, joined up inside your own cloud account</p>

<div class="title">

# When someone joins, moves or leaves, the rest should follow

<p class="lead">The problem, the evidence, our approach, and how your data stays protected</p>

</div>

<!--
Notes: This is about one everyday process: what happens after a person’s job changes. I’ll start with what public auditors have found, then show how we would close the gap and protect the data while doing it.
-->

---

<!-- _class: demo -->
<!-- _header: "Demonstration only" -->

## This is a demonstration only

<p class="lead">It shows an idea and how it could work. It is not a finished product, and nothing here is an offer or a promise of results.</p>

<div class="cards">

<div class="card">

### What is real

The published audit and security findings. Each one is listed under Sources.

</div>

<div class="card">

### What is simulated

The people, the company data and the Workday system used in our working parts.

</div>

<div class="card">

### What is planned

The ServiceNow connection, the cloud setup and any use with live data.

</div>

</div>

<div class="band">

No real employee or customer data is used. This work is independent and is not affiliated with Workday or ServiceNow.

</div>

<!--
Notes: Say this early and plainly. The problem is real and the sources are public. The solution is a demonstration, and the people in the examples are invented.
-->

---

<!-- _class: problem -->
<!-- _header: "The problem" -->

## One change in Workday sets off work in many places

<div class="cards">

<div class="card">

### A new hire

Laptop, accounts, building access and training, all ready for the first morning

</div>

<div class="card">

### A role change

New access added, and the old job’s access taken away

</div>

<div class="card">

### A departure

Every account closed on time, and the equipment returned

</div>

</div>

<div class="band">

Workday records the change. ServiceNow tickets carry much of the follow-up. When the link between them is late or partial, people chase the rest by hand.

</div>

<p class="lead">HR owns the first half and IT owns the second. Often nobody owns the handover.</p>

<!--
Notes: Ask the room: who here would notice first if a leaver still had an account? The answer usually shows where ownership is unclear.
-->

---

<!-- _class: problem -->
<!-- _header: "Evidence: leavers" -->
<!-- _footer: "Florida Auditor General, report 2021-075, audit of the university’s Workday system. Departures Sept 2019 to March 2020." -->

## Leavers: nearly half kept their access too long

<div class="split">

<div class="wide">

<p class="big">337</p>

<p class="lead">of 727 people who left Florida Atlantic University did not have their access removed on time.</p>

</div>

<div class="col">

### How late

284 of the 337 were temporary staff, mostly students. Their exits were processed 38 days after they left on average, and 164 at worst. For the other 53, the average was 8 days.

### Why

Exits for temporary staff were held back in case they were rehired. Among the others, staff reported departures late or misunderstood the process.

</div>

</div>

<!--
Notes: This was an audit of a Workday system, not a survey. The software did what it was told. The delay was in the process around it. Be upfront that most of the 337 were temporary staff, many of them students. The reasons for the other group come from 12 cases the auditors looked at closely.
-->

---

<!-- _class: problem tint -->
<!-- _header: "Evidence: leavers" -->
<!-- _footer: "Nebraska Auditor of Public Accounts, four letters issued between 2014 and 2019. Fiscal years shown; small test samples." -->

## Leavers: the same finding kept coming back

<div class="split">

<div class="wide chart">

<p class="small">Leavers tested whose finance-system access was not removed within three business days, Nebraska state government</p>

<div class="bar"><span>2012–13</span><div class="track"><div style="width: calc(100% * 20 / 24)"></div></div><b>20 of 24</b></div>
<div class="bar"><span>2013–14</span><div class="track"><div style="width: calc(100% * 20 / 25)"></div></div><b>20 of 25</b></div>
<div class="bar"><span>2015–16</span><div class="track"><div style="width: calc(100% * 24 / 25)"></div></div><b>24 of 25</b></div>
<div class="bar"><span>2017–18</span><div class="track"><div style="width: calc(100% * 22 / 25)"></div></div><b>22 of 25</b></div>

</div>

<div class="col">

### Not just a paperwork problem

Across the four tests, 17 of these accounts were used after the person had left. The longest delay was 290 business days.

### What we take from it

The auditors’ advice was to enter leaving dates in Workday as soon as they are known. Automation that only waits for Workday starts too late, so the missing date has to be chased.

</div>

</div>

<!--
Notes: These are small samples the auditor chose for testing, so they are not a rate for the whole state. The point is that the finding was repeated over several years. The 17 is the sum of 5, 4, 2 and 6 accounts. The 2014 letter for 2013–14 says those users posted nothing to the finance system after leaving.
-->

---

<!-- _class: problem night -->
<!-- _header: "Evidence: security" -->
<!-- _footer: "CISA and MS-ISAC, joint advisory AA24-046A, 15 February 2024" -->

## One leftover account was enough for a break-in

<p class="lead">In 2024 the US cyber security agency CISA described an attack on a state government organization that began with a former employee’s administrator account.</p>

<div class="cards">

<div class="card">

### Never closed

The account was not disabled when the person left.

</div>

<div class="card">

### Easy to use

The password had probably leaked in a separate breach, and no second sign-in check was switched on.

</div>

<div class="card">

### A way in

It opened the internal network, where the attacker probably found a second administrator’s password.

</div>

</div>

Documents with host and user information turned up on a dark web marketplace.

<!--
Notes: CISA did not name the organization. The advisory does not mention Workday or ServiceNow. It shows what a missed departure can lead to in any organization.
-->

---

<!-- _class: problem -->
<!-- _header: "Evidence: joiners" -->
<!-- _footer: "Treasury Inspector General for Tax Administration, report 2026-108-005, Feb 2026; ServiceNow Community developer forum" -->

## Joiners: ready to work, waiting for a laptop

<div class="split">

<div class="wide">

<p class="big">40%</p>

<p class="lead">of new IRS staff hired in fiscal 2024 waited more than five working days for a laptop, auditors estimate.</p>

</div>

<div class="col">

### Two teams, two deadlines

IT said to request laptops four weeks ahead. HR’s checklist told managers ten working days.

### The same details, typed twice

On ServiceNow’s own forum, one customer describes managers finishing onboarding in Workday, then retyping the name, location, start date and laptop model into a ServiceNow form.

</div>

</div>

<!--
Notes: The 40 percent is the auditors’ estimate from a random sample: 27 of the 68 people who needed a laptop. They said delays could stop people doing their jobs or training. The IRS is not presented here as a Workday or ServiceNow customer. The forum post is one customer’s account, but it describes this exact handover.
-->

---

<!-- _class: problem tint -->
<!-- _header: "Evidence: role changes" -->
<!-- _footer: "Denver Auditor’s Office, Workday User Access Controls, April 2019" -->

## Movers: new job, old access

<div class="split">

<div class="col">

<p class="lead">Denver’s auditor reviewed who could do what in the city’s Workday system in 2019.</p>

Access given to a person, rather than to their position, stayed with them when they changed jobs unless an administrator removed it.

Apart from one group of test users, the auditor found no regular review of who had access.

</div>

<div class="col">

<div class="card">

### Why movers are the hard case

A missing laptop gets a complaint. Extra access does not. The person can do their new job, so nothing prompts anyone to look.

</div>

</div>

</div>

<div class="band">

Comparing each mover’s access with their new role is routine work for software, and easy for busy people to skip.

</div>

<!--
Notes: This is the oldest and thinnest of the evidence, one city in 2019. The auditor described a risk and a missing control, and did not count how many movers kept old access. A pilot should measure this directly in your own systems.
-->

---

<!-- _header: "Our approach" -->

## Our approach: follow every change through to the end

<div class="cards steps">

<div class="card">

### 1. Notice

Pick up each change in Workday, and look for signs of one not yet entered.

</div>

<div class="card">

### 2. Plan

Use your rules to prepare the right ServiceNow requests.

</div>

<div class="card">

### 3. Approve

A named person agrees to anything sensitive, never the requester.

</div>

<div class="card">

### 4. Prove

Check the work was done, chase what wasn’t, and keep the record.

</div>

</div>

<div class="band">

Fixed rules decide who may see and do what. The AI model reads, drafts and explains. It cannot approve or change anything.

</div>

<p class="lead">It arrives as a virtual appliance in your cloud account, set up around your own Workday and ServiceNow configuration.</p>

<!--
Notes: Step four matters most. A closed ticket is not proof that an account was closed, so we check the result as well as the request.
-->

---

<!-- _class: people -->
<!-- _header: "Example workflow" -->
<!-- _footer: "Invented people. The left-hand problems follow the audit findings and forum post on the earlier slides." -->

## Three people, before and after

| Example | What tends to happen | With the appliance |
| --- | --- | --- |
| **Maya** starts in finance on Monday | Her manager finishes in Workday, then retypes the details into ServiceNow. The laptop request goes in late. | The requests are raised from her Workday record when the hire is confirmed. Her manager gets one message, and only if something is at risk. |
| **Tom** moves from payroll to sales | Sales access is added. His payroll access stays, and nobody notices. | His old and new access are compared. Payroll access is listed for removal, with the reason, for the payroll owner to approve. |
| **Priya**, a contractor, finishes on Friday | The leaving date is entered weeks later. Her accounts stay open until then. | Her contract end date has passed with no leaving date in Workday, so her manager is asked. Once confirmed, closures are raised, then checked. |

<!--
Notes: These are illustrations of how it would work, not customer results. This is also the shape of the live demonstration: one joiner, one mover, one leaver.
-->

---

<!-- _class: diagram -->
<!-- _header: "Confidentiality" -->
<!-- _footer: "Planned design. The only outside connections are to your own Workday and ServiceNow." -->

## Your data stays inside your own cloud account

<div class="frame" style="left:528px; top:270px; width:864px; height:640px">

Your private network in AWS

</div>

<div class="box system" style="left: 128px; top: 360px">

### Workday

The record of who works here, and in what job

Read-only account, limited to the fields you list

</div>

<div class="box system" style="left: 1504px; top: 360px">

### ServiceNow

Where requests are raised and tracked

Limited account that can raise requests and read their status

</div>

<div class="box part" style="left: 568px; top: 360px">

### Reader

Takes only the approved fields and stores them encrypted

</div>

<div class="box part" style="left: 984px; top: 360px">

### Rules

Decide what is needed and who may see or approve it

</div>

<div class="box part" style="left: 568px; top: 640px">

### AI model

Runs here. Gets codes in place of names, and holds no passwords

</div>

<div class="box part" style="left: 984px; top: 640px">

### Approvals

A named person agrees, and every step is recorded

</div>

<div>
<svg width="1920" height="1080" aria-hidden="true">
<line x1="416" y1="470" x2="552" y2="470" stroke="#12263A"/><polygon points="568,470 552,462 552,478" fill="#12263A"/>
<line x1="936" y1="470" x2="968" y2="470" stroke="#1B639F"/><polygon points="984,470 968,462 968,478" fill="#1B639F"/>
<line x1="752" y1="580" x2="752" y2="624" stroke="#1B639F"/><polygon points="752,640 744,624 760,624" fill="#1B639F"/>
<line x1="1168" y1="580" x2="1168" y2="624" stroke="#1B639F"/><polygon points="1168,640 1160,624 1176,624" fill="#1B639F"/>
<line x1="936" y1="750" x2="968" y2="750" stroke="#1B639F"/><polygon points="984,750 968,742 968,758" fill="#1B639F"/>
<line x1="1352" y1="750" x2="1488" y2="750" stroke="#12263A"/><polygon points="1504,750 1488,742 1488,758" fill="#12263A"/>
</svg>

</div>

<!--
Notes: We do not host your data. The appliance runs in an account you own, under your network controls. The AI model runs there too, so employee data is not sent to an outside AI service.
-->

---

<!-- _class: promises compact -->
<!-- _header: "Security" -->
<!-- _footer: "The network controls and customer-held keys are planned. The other four work today on simulated data." -->

## Promises you can check for yourself

| What we commit to | How it works | How you check |
| --- | --- | --- |
| **Data stays in your account** | No route out except to your Workday and ServiceNow | Read your own network logs |
| **We take only what’s needed** | A field that isn’t on your list is never stored | Review the list and look at what is stored |
| **The AI model can’t act** | It has no passwords and no way to make changes | Try to trick it, with your own security team |
| **No one acts alone** | Sensitive steps need a second person, never the requester | Try to approve your own request |
| **The record shows tampering** | Each log entry is locked to the one before it | Change an entry and run the check |
| **You hold the keys** | Stored data is encrypted with a key you control | Withdraw the key and see access stop |

<!--
Notes: Each promise comes with a test. We would like your security team to run these tests during the pilot rather than take our word for it. The status slide says which parts are built and which are planned.
-->

---

<!-- _class: night risks -->
<!-- _header: "Remaining risks" -->
<!-- _footer: "In 2025 ServiceNow fixed a flaw (CVE-2025-12420) that let outsiders pose as users and run its AI agents. ServiceNow said it knew of no misuse." -->

## Nobody can honestly guarantee zero risk

<p class="lead">What we can do is keep the damage small, make problems visible and let you switch it off.</p>

| What could still go wrong | What limits the damage |
| --- | --- |
| A flaw in our software | Narrow accounts, independent security testing before live data, and updates you approve |
| A misused administrator account | Your own sign-in with a second check, two-person approval, and a copy of the log kept elsewhere |
| Text written to mislead the AI model | The model only drafts. Fixed rules and a person stand between it and any change |
| A weakness in Workday or ServiceNow | We hold a small copy of the data, and you can cut either connection at once |

<!--
Notes: If a supplier promises that data can never be compromised, ask them how. Our promise is narrower: limited data, limited powers, and evidence you can check.
-->

---

<!-- _class: tint -->
<!-- _header: "Fit with your systems" -->
<!-- _footer: "ServiceNow documentation, “Worker profile synchronization limitations”. Check it against your own release." -->

## It works alongside what you already own

<div class="split">

<div class="col">

### What ServiceNow already offers

Its HR product has a Workday integration that brings worker profiles across. If it covers your needs, use it.

### Where gaps can remain

ServiceNow’s documentation says a location, organization or job profile made inactive in Workday does not become inactive in ServiceNow.

</div>

<div class="col">

<div class="card">

### What we add

- Chasing changes that never reached Workday
- Comparing old and new access for movers
- Checking the work was done, not only that the ticket closed
- One record across both systems for HR, IT and audit

</div>

</div>

</div>

<!--
Notes: We are not replacing either product, and we would reuse an existing integration where there is one. The first step in any engagement is to see what you already have switched on.
-->

---

<!-- _header: "Next steps" -->

## Start by measuring, then fix one flow

<div class="cards steps">

<div class="card">

### Measure

Read-only. Compare recent joiners, movers and leavers in Workday with what happened in ServiceNow.

<p class="small">You get your own version of the audit figures in this deck.</p>

</div>

<div class="card">

### Fix one flow

Pick the most costly gap. Set the appliance up around your rules, with a person approving every step.

<p class="small">Success is agreed first, such as days to close a leaver’s access.</p>

</div>

<div class="card">

### Extend

Add the other flows once the first has met its target and your security team is satisfied.

<p class="small">What we set up for you is documented and yours to keep.</p>

</div>

</div>

<div class="split status">

<div class="col">

### Working today, on simulated data

<p class="small">Workday reader with a field list, encrypted storage, names replaced by codes, two-person approval, tamper-evident log</p>

</div>

<div class="col">

### To be built or proven

<p class="small">ServiceNow connection, packaging for your cloud account, customer-held keys, security testing, use with a live Workday system</p>

</div>

</div>

<!--
Notes: Be direct about status. The protective parts exist and run against a simulated Workday system. The ServiceNow side and the cloud packaging come next. The question to leave them with: could we measure your last three months of leavers?
-->

---

<!-- _class: sources compact -->
<!-- _header: "Sources" -->

## Sources

| Source | Used for |
| --- | --- |
| [Florida Auditor General, 2021-075](https://flauditor.gov/pages/pdf_files/2021-075.pdf) | 337 of 727 leavers with late access removal; reasons for delay |
| Nebraska Auditor, letters of [Feb 2014](https://auditors.nebraska.gov/APA_Reports/2014/SA300-02102014-July_1_2012_through_June_30_2013_CAFR_Managment_Letter.pdf), [Dec 2014](https://auditors.nebraska.gov/APA_Reports/2014/SA65-12192014-July_1_2013_through_June_30_2014_CAFR_Management_Letter.pdf), [2017](https://auditors.nebraska.gov/APA_Reports/2017/SA100-01242017-July_1_2015_through_June_30_2016_DAS_CAFR_Management_Letter.pdf), [2019](https://auditors.nebraska.gov/APA_Reports/2019/SA65-01302019-July_1_2017_through_June_30_2018_CAFR_Management_Letter.pdf) | Repeated late removal of finance-system access; use after leaving |
| [CISA and MS-ISAC, AA24-046A](https://cisa.gov/news-events/cybersecurity-advisories/aa24-046a) | Break-in through a former employee’s account |
| [Treasury Inspector General, 2026-108-005](https://www.tigta.gov/sites/default/files/reports/2026-02/2026108005fr.pdf) | Late laptops for new IRS staff |
| [Denver Auditor, April 2019](https://www.denvergov.org/files/assets/public/v/1/auditor/documents/audit-services/audit-reports/2019/workdayaccesscontrols_april2019_final.pdf) | Access kept after a change of position |
| ServiceNow [forum post](https://www.servicenow.com/community/developer-forum/workday-to-servicenow-itsm-integration-to-generate-ritm/m-p/3243176) and [documentation](https://www.servicenow.com/docs/r/SogDT~k7ktsbe1ZYegnaLg/q7M9iWd0TNnPPKalql~2Fg) | Retyping joiner details; limits of the Workday integration |
| [AppOmni on CVE-2025-12420](https://appomni.com/ao-labs/bodysnatcher-agentic-ai-security-vulnerability-in-servicenow/) | The ServiceNow flaw fixed in October 2025 |

<p class="small">The audits cover US public bodies, which publish their findings. None of them examined a combined Workday and ServiceNow setup.</p>

<!--
Notes: Private companies rarely publish findings like these. That is why the first step we propose is to measure your own figures.
-->
