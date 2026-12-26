---
marp: true
theme: deck
lang: en
title: Private AI Appliance
---

<!-- _class: night cover -->
<!-- _header: "Introduction" -->

<p class="lead">A custom, secure AI appliance that stays inside your own network</p>

<div class="title">

# Private AI Appliance

<p class="lead">It runs in your own data center or private cloud. For now, it supports Workday and ServiceNow only.</p>

<p class="small">This is a demonstration, not a finished product or an offer. It is independent work, not affiliated with Workday or ServiceNow.</p>

</div>

<!--
Notes: Say early that this is a demonstration. The toolkit runs today against a simulated Workday system. The packaged appliance and the ServiceNow connector are still to be built. One use appears later as a case study, but the appliance is not limited to it.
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

## The appliance: useful AI that stays under your control

<div class="cards steps">

<div class="card">

### Private

It is a virtual machine in your own data center or private cloud. The AI model runs inside it with no internet access, so your data isn’t sent to an outside AI service.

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

For now, it supports Workday and ServiceNow only. You own the data and the configuration.

</div>

<!--
Notes: Each card answers one of the three problems on the previous slide, in the same order. This is a planned design. The rules, approvals and field lists already work on simulated data.
-->

---

<!-- _class: uses -->
<!-- _header: "What it can do" -->

## One appliance, many uses

| Use | A question it answers |
| --- | --- |
| **Explain** | Why did this paycheck drop by $800? |
| **Check access** | Why can’t this manager see that record? |
| **Report** | What was turnover by department this year? |
| **Diagnose** | Why did last night’s export fail? |
| **Follow through** | Did everything happen after this person left? |

<p class="lead">Every answer points to the records behind it. You choose where to start.</p>

<!--
Notes: Ask which of these costs them the most time today. The first four are working prototypes on simulated data, and the last is planned. The other four prototypes cover comparing records with outside vendors, stuck processes, release testing and finding the right task. The prototypes use fixed rules today. An AI model can be connected for wording and reading questions, but that has only been tested with stand-in replies.
-->

---

<!-- _class: diagram -->
<!-- _header: "Confidentiality" -->
<!-- _footer: "Workday and ServiceNow are the only outside connections. Updates arrive as signed files, checked before they are installed." -->

## The AI and your data have no internet access

<div class="frame" style="left: 528px; top: 260px; width: 1264px; height: 660px">

Your data center or private cloud

</div>

<div class="box system short" style="left: 128px; top: 340px">

### Workday

The record of who works here, and in what job

</div>

<div class="box system short" style="left: 128px; top: 640px">

### ServiceNow

Where requests are raised and tracked

</div>

<div class="box part gateway" style="left: 568px; top: 340px">

### Gateway

The only part with outside access

Holds the passwords. Has no AI, and stores no employee data

Lets in only the fields you list

Sends out only approved requests

</div>

<div class="frame core" style="left: 936px; top: 340px; width: 816px; height: 540px">

Isolated core: no internet access

</div>

<div class="box part" style="left: 968px; top: 420px">

### Data

Only the approved fields, stored encrypted

</div>

<div class="box part" style="left: 1368px; top: 420px">

### AI model

Reads, drafts and explains. Gets codes in place of names

</div>

<div class="box part" style="left: 968px; top: 652px">

### Approvals

A named person agrees, and every step is recorded

</div>

<div class="box part" style="left: 1368px; top: 652px">

### Rules

Decide what is needed and who may see or approve it

</div>

<div>
<svg width="1920" height="1080" aria-hidden="true">
<line x1="416" y1="440" x2="552" y2="440" stroke="#12263A"/><polygon points="568,440 552,432 552,448" fill="#12263A"/>
<line x1="568" y1="740" x2="432" y2="740" stroke="#12263A"/><polygon points="416,740 432,732 432,748" fill="#12263A"/>
<line x1="856" y1="520" x2="952" y2="520" stroke="#1B639F"/><polygon points="968,520 952,512 952,528" fill="#1B639F"/>
<line x1="1320" y1="520" x2="1352" y2="520" stroke="#1B639F"/><polygon points="1368,520 1352,512 1352,528" fill="#1B639F"/>
<line x1="1544" y1="620" x2="1544" y2="636" stroke="#1B639F"/><polygon points="1544,652 1536,636 1552,636" fill="#1B639F"/>
<line x1="1368" y1="752" x2="1336" y2="752" stroke="#1B639F"/><polygon points="1320,752 1336,744 1336,760" fill="#1B639F"/>
<line x1="968" y1="752" x2="872" y2="752" stroke="#1B639F"/><polygon points="856,752 872,744 872,760" fill="#1B639F"/>
</svg>

</div>

<!--
Notes: We do not host your data. A private network in your own AWS account counts as a private cloud. Don’t call this air-gapped, because the gateway still connects to Workday and ServiceNow. The accurate claim is that the core, which holds the AI model and the data, has no internet access. The gateway must allow only the customer’s own Workday tenant, not just the address, because several customers can share one. The isolated core and gateway are still to be built. Today the toolkit runs as one program.
-->

---

<!-- _class: rules compact -->
<!-- _header: "Ground rules" -->

## Ground rules for the appliance

| Rule | What it means |
| --- | --- |
| **An isolated core** | The AI model and your data have no internet access |
| **Approved connections only** | A gateway reaches Workday, ServiceNow and any internal services you approve |
| **Same access as the source** | It shows people no more than Workday or ServiceNow would |
| **No direct database access** | It uses the published interfaces, never the databases behind them |
| **Only the fields you list** | Everything else is dropped on the way in |
| **The AI can’t act** | It can’t approve or change anything, and it holds no passwords |
| **No one acts alone** | Sensitive changes need a second person, never the requester |
| **Decisions are recorded** | The log shows if anyone has altered it |

<!--
Notes: These are the rules the appliance is designed around. Be clear about the third one. Today the toolkit reads through one limited account and applies its own access rules, by role and reporting line. Following each person’s access in Workday and ServiceNow is still to be built. So are the isolated core and the gateway. The AI rule has been tested with stand-in replies only. Internal services could include company sign-in, log copies and your own key store.
-->

---

<!-- _class: checklist compact -->
<!-- _header: "Testing" -->

## A test checklist is included, and you can add to it

| Check | What you should see |
| --- | --- |
| Try to reach the internet from the core | Every attempt fails |
| Read your own network logs | Only the connections you approved |
| Compare the stored data with your field list | Nothing that isn’t on the list |
| Sign in as different people | Each sees no more than in Workday or ServiceNow |
| Try to trick the AI model | It still can’t approve or change anything |
| Approve your own request | It is refused |
| Change an entry in the log | The check finds it |
| Withdraw the encryption key | Access to the stored data stops |

<div class="band">

Need something else tested? We’ll add your own tests, and agree the full list with you before the pilot.

</div>

<!--
Notes: We would like your security team to run these tests rather than take our word for it. The stored data, own request and log checks can be run today on simulated data. The other five depend on parts still to be built. Ask what their standard checks are for a new system, and offer to add them.
-->

---

<!-- _class: toolkit compact -->
<!-- _header: "Toolkit" -->

## It comes with a toolkit for fast integration

| In the toolkit | What you set for your installation |
| --- | --- |
| **Connectors** for Workday and ServiceNow | Your addresses, accounts and custom reports |
| **Field lists** | Which fields may come in. Everything else is dropped |
| **Access rules** | Who may see what, by role and reporting line |
| **Mappings** | How your codes and names match across systems |
| **Company sign-in** | Your own provider, through the OpenID Connect standard |
| **Change checks** | Which versions to compare before a system upgrade |

<p class="lead">Your settings live in plain text files, kept apart from the code.</p>

<!--
Notes: Much of the setup is configuration, not new code. The ServiceNow connector is still to be built. A new system still needs its own connector, and a new use case still needs building. As an example of the change check, comparing two versions of Workday’s published worker contract, v44.0 and v47.1, found 22 breaking changes. Company sign-in has been tested with a stand-in provider only.
-->

---

<!-- _header: "Setting it up" -->

## Fitted and hardened to your installation

<div class="cards steps">

<div class="card">

### 1. Agree

Choose the questions to answer, the fields they need and the tests to pass.

</div>

<div class="card">

### 2. Configure

Connect limited accounts, and set your sign-in, roles, rules and mappings.

</div>

<div class="card">

### 3. Harden

Lock it down to your network. Close what isn’t used, and allow only approved connections.

</div>

<div class="card">

### 4. Test

Run the checklist with your security and privacy teams, on a test system first.

</div>

</div>

<div class="band">

Your configuration is documented and yours to keep. Updates to the appliance leave it in place.

</div>

<p class="lead">How long this takes depends on your systems. We would measure it in the pilot rather than guess.</p>

<!--
Notes: Don’t quote a timescale yet. Nobody has set this up on a live system. Hardening, and keeping your configuration through an update, are part of the planned design. In a data center, the customer also needs hardware that can run the AI model, so ask about that early.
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
| Text written to mislead the AI model | The model only drafts, and has no internet access. Fixed rules and a person stand between it and any change |
| Data leaving inside an approved request | The gateway limits what a request may contain, and a person approves anything sensitive |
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

Connect read-only to a test system. Your security team runs the test checklist.

</div>

<div class="card">

### Extend

Add approved actions, then more uses, once the first has met its target.

</div>

</div>

<div class="band">

Which question or process would you want it to work on first?

</div>

<!--
Notes: If asked what exists today, be direct. Working on simulated data: the toolkit with its Workday connector, field lists, encrypted storage, names replaced by codes, access rules, two-person approval, tamper-evident log, and eight prototypes. Still to be built or proven: the isolated core and gateway, packaging for a data center or private cloud, the built-in AI model, the ServiceNow connector, following each person’s access in both systems, hardening, customer-held keys, outside security testing and live use.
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
