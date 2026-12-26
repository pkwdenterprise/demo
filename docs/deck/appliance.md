---
marp: true
theme: deck
lang: en
title: A custom, secure AI appliance for your business systems
---

<!-- _class: night cover -->
<!-- _header: "Introduction" -->

<p class="lead">Private to you, and set up around your own systems</p>

<div class="title">

# A custom, secure AI appliance for your business systems

<p class="lead">It runs in your own cloud account, under your rules and your approval</p>

</div>

<!--
Notes: The appliance is what we are here to talk about. One use of it appears later as a case study, but the appliance is not limited to that use.
-->

---

<!-- _class: demo -->
<!-- _header: "Demonstration only" -->

## This is a demonstration only

<p class="lead">It shows what the appliance is and how it could work for you. It is not a finished product, and nothing here is an offer or a promise of results.</p>

<div class="cards">

<div class="card">

### What is real

The published findings, listed under Sources, and a working toolkit you can inspect.

</div>

<div class="card">

### What is simulated

The people, the company data and the Workday system used in our working parts.

</div>

<div class="card">

### What is planned

The packaged appliance, the ServiceNow connection and any use with live data.

</div>

</div>

<div class="band">

No real employee or customer data is used. This work is independent and is not affiliated with Workday or ServiceNow.

</div>

<!--
Notes: Say this early and plainly. The toolkit runs today against a simulated Workday system. The packaged appliance is still to be built.
-->

---

<!-- _class: problem -->
<!-- _header: "The problem" -->
<!-- _footer: "National Cybersecurity Alliance and CybSafe, 2026; IBM, 2026; our own comparison of versions 44.0 and 47.1; Google Threat Intelligence, 2025" -->

## Companies want AI on their data, without losing control of it

<div class="cards">

<div class="card">

### Data gets out

<p class="stat">32%</p>

of people using AI at work have shared sensitive company information with an AI tool without their employer knowing.

</div>

<div class="card">

### AI lacks controls

<p class="stat">92%</p>

of organizations that reported an AI-related breach lacked proper controls on who and what could access their AI.

</div>

<div class="card">

### Systems keep changing

<p class="stat">22</p>

breaking changes between two versions of Workday’s published worker contract. Your own setup differs again.

</div>

</div>

<div class="band">

Outside connections add risk too. In August 2025, attackers used access tokens from one third-party app to export data from many companies’ Salesforce systems.

</div>

<!--
Notes: The 32 percent is from a survey of 5,000 adults in five countries, and covers those who use AI at work. The 92 percent applies only to the roughly one in five organizations in IBM’s study that reported an AI-related breach. The 22 comes from running the toolkit’s comparison on Workday’s public files, and covers structure only. The Salesforce theft was reported by Google. It used a connected app called Salesloft Drift, and was not caused by a flaw in Salesforce itself.
-->

---

<!-- _header: "The solution" -->
<!-- _footer: "Planned design. The rules, approvals and field lists already work on simulated data." -->

## The appliance: useful AI that stays under your control

<div class="cards steps">

<div class="card">

### Private

It is a virtual machine in your own cloud account. The AI model runs inside it, so company data isn’t sent to an outside AI service.

</div>

<div class="card">

### Controlled

Fixed rules decide who may see and do what. The AI reads, drafts and explains. It can’t approve or change anything.

</div>

<div class="card">

### Custom

It is set up with your fields, your roles, your rules and your sign-in, using a toolkit made for that job.

</div>

</div>

<div class="band">

You own the account, the data and the configuration. We supply the appliance and the help to fit it.

</div>

<!--
Notes: Each card answers one of the three problems on the previous slide, in the same order. This is a planned design. The rules, approvals and field lists already work on simulated data.
-->

---

<!-- _class: uses -->
<!-- _header: "What it can do" -->
<!-- _footer: "The first four are among eight working prototypes, all on simulated data. The last is planned." -->

## One appliance, many uses

| Use | A question it answers | Status |
| --- | --- | --- |
| **Explain** | Why did this paycheck drop by $800? | Prototype |
| **Compare** | Which records disagree between HR, payroll and benefits? | Prototype |
| **Report** | What was turnover by department this year? | Prototype |
| **Diagnose** | Why did last night’s export fail? | Prototype |
| **Follow through** | Did everything happen after this person left? | Planned case study |

<p class="lead">Every answer points to the records behind it. You choose where to start.</p>

<!--
Notes: Ask which of these costs them the most time today. The other four prototypes cover stuck processes, release testing, security permissions and finding the right task. The prototypes use fixed rules today. An AI model can be connected for wording and reading questions, but that has only been tested with stand-in replies.
-->

---

<!-- _class: diagram -->
<!-- _header: "Confidentiality" -->
<!-- _footer: "Planned design. The only outside connections are to the systems you choose, shown here as Workday and ServiceNow." -->

## Your data stays inside your own cloud account

<div class="frame" style="left:528px; top:270px; width:864px; height:640px">

Your private network in AWS

</div>

<div class="box system" style="left: 128px; top: 360px">

### Workday

The first system it connects to

Read-only account, limited to the fields you list

</div>

<div class="box system" style="left: 1504px; top: 360px">

### ServiceNow

Planned as the second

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
<!-- _footer: "The network controls and customer-held keys are planned. The other four are built and tested on simulated data." -->

## Promises you can check for yourself

| What we commit to | How it works | How you check |
| --- | --- | --- |
| **Data stays in your account** | No route out except to the systems you choose | Read your own network logs |
| **We take only what’s needed** | A field that isn’t on your list is never stored | Review the list and look at what is stored |
| **The AI model can’t act** | It has no passwords and no way to make changes | Try to trick it, with your own security team |
| **No one acts alone** | Sensitive steps need a second person, never the requester | Try to approve your own request |
| **The record shows tampering** | Each log entry is locked to the one before it | Change an entry and run the check |
| **You hold the keys** | Stored data is encrypted with a key you control | Withdraw the key and see access stop |

<!--
Notes: Each promise comes with a test. We would like your security team to run these tests during the pilot rather than take our word for it. The status slide says which parts are built and which are planned.
-->

---

<!-- _class: toolkit compact -->
<!-- _header: "Toolkit" -->
<!-- _footer: "Built and tested on simulated data, except the ServiceNow connector, which is planned." -->

## It comes with a toolkit for fast integration

| In the toolkit | What you set for your installation |
| --- | --- |
| **Connectors** for Workday, with ServiceNow next | Your addresses, accounts and custom reports |
| **Field lists** | Which fields may come in. Everything else is dropped |
| **Access rules** | Who may see what, by role and reporting line |
| **Mappings** | How your codes and names match across systems |
| **Company sign-in** | Your own provider, through the OpenID Connect standard |
| **Change checks** | Which versions to compare before a system upgrade |

<p class="lead">Your settings live in plain text files, kept apart from the code.</p>

<!--
Notes: Much of the setup is configuration, not new code. A new system still needs its own connector, and a new use case still needs building. As an example of the change check, comparing two versions of Workday’s published worker contract, v44.0 and v47.1, found 22 breaking changes. Company sign-in has been tested with a stand-in provider only.
-->

---

<!-- _header: "Setting it up" -->

## Fitting it to your installation

<div class="cards steps">

<div class="card">

### 1. Agree

Choose the questions to answer, and list only the fields they need.

</div>

<div class="card">

### 2. Connect

Create an account limited to those fields, on a test system first.

</div>

<div class="card">

### 3. Configure

Set your roles, rules, mappings and company sign-in.

</div>

<div class="card">

### 4. Check

Review what was kept and dropped with your privacy lead.

</div>

</div>

<div class="band">

Your configuration is documented and yours to keep. Updates to the appliance leave it in place.

</div>

<p class="lead">How long this takes depends on your systems. We would measure it in the pilot rather than guess.</p>

<!--
Notes: Don’t quote a timescale yet. Nobody has set this up on a live system. Keeping your configuration through an update is part of the planned design.
-->

---

<!-- _class: tint -->
<!-- _header: "Case study" -->
<!-- _footer: "Florida Auditor General, report 2021-075. CISA and MS-ISAC, advisory AA24-046A. The full evidence is in the case study deck." -->

## Case study: when someone joins, moves or leaves

<div class="split">

<div class="col">

### Why we chose it

It crosses HR and IT, involves sensitive data, and often has no single owner.

### What goes wrong

At one university, 337 of 727 leavers did not have their access removed on time. A US government advisory describes a break-in that began with a former employee’s account.

</div>

<div class="col">

<div class="card">

### What the appliance would do

- Notice the change in Workday
- Draft the right ServiceNow requests
- Get a named person’s approval
- Check that the work was really done

</div>

</div>

</div>

<div class="band">

This is one example. The same appliance and toolkit can be set up for a different problem.

</div>

<!--
Notes: There is a separate deck with the full evidence and three worked examples. Most of the 337 were temporary staff, many of them students. Use this slide to show the appliance at work, then ask which process they would pick.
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
| A weakness in a connected system | We hold a small copy of the data, and you can cut any connection at once |

<!--
Notes: If a supplier promises that data can never be compromised, ask them how. Our promise is narrower: limited data, limited powers, and evidence you can check.
-->

---

<!-- _header: "Next steps" -->

## Start small, and prove it on your own systems

<div class="cards steps">

<div class="card">

### Choose

Pick one costly question or process, and agree what success looks like.

</div>

<div class="card">

### Pilot

Connect read-only to a test system. Your security team runs the checks in this deck.

</div>

<div class="card">

### Extend

Add approved actions, then more uses, once the first has met its target.

</div>

</div>

<div class="split status">

<div class="col">

### Working today, on simulated data

<p class="small">Toolkit with Workday connector, field lists, encrypted storage, names replaced by codes, access rules, two-person approval and tamper-evident log. Eight prototypes built on it</p>

</div>

<div class="col">

### To be built or proven

<p class="small">Packaging for your cloud account, an AI model running inside it, ServiceNow connector, customer-held keys, outside security testing, use with a live system</p>

</div>

</div>

<!--
Notes: Be direct about status. The protective parts exist and run against a simulated Workday system. The packaging and the built-in AI model come next. The question to leave them with: which process would you want this to work on first?
-->

---

<!-- _class: sources compact -->
<!-- _header: "Sources" -->

## Sources

| Source | Used for |
| --- | --- |
| [National Cybersecurity Alliance and CybSafe, 2026](https://www.staysafeonline.org/articles/oh-behave-the-annual-cybersecurity-attitudes-and-behaviors-report-2026) | Staff sharing sensitive information with AI tools |
| [IBM, Cost of a Data Breach 2026](https://www.ibm.com/think/x-force/2026-cost-of-a-data-breach-ai-adversaries-enterprise-risk) | Missing access controls in AI-related breaches |
| [Google Threat Intelligence, August 2025](https://cloud.google.com/blog/topics/threat-intelligence/data-theft-salesforce-instances-via-salesloft-drift) | Data theft through a third-party app’s access tokens |
| [Florida Auditor General, 2021-075](https://flauditor.gov/pages/pdf_files/2021-075.pdf) | 337 of 727 leavers with late access removal |
| [CISA and MS-ISAC, AA24-046A](https://www.cisa.gov/news-events/cybersecurity-advisories/aa24-046a) | Break-in through a former employee’s account |
| [AppOmni on CVE-2025-12420](https://appomni.com/ao-labs/bodysnatcher-agentic-ai-security-vulnerability-in-servicenow/) | The ServiceNow flaw fixed in October 2025 |

<p class="small">IBM’s and AppOmni’s figures come from companies that sell security products. The comparison of Workday versions is our own.</p>

<!--
Notes: These are public reports. None of them tested this appliance.
-->
