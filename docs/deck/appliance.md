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
<!-- _footer: "Planned design, including the ServiceNow connector. The rules, approvals and field lists already work on simulated data." -->

## The appliance: useful AI that stays under your control

<div class="cards steps">

<div class="card">

### Private

It is a virtual machine in your own data center or private cloud. The AI model runs inside it, so company data isn’t sent to an outside AI service.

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
<!-- _footer: "The first four are among eight working prototypes, all on simulated data. The last is planned." -->

## One appliance, many uses

| Use | A question it answers | Status |
| --- | --- | --- |
| **Explain** | Why did this paycheck drop by $800? | Prototype |
| **Check access** | Why can’t this manager see that record? | Prototype |
| **Report** | What was turnover by department this year? | Prototype |
| **Diagnose** | Why did last night’s export fail? | Prototype |
| **Follow through** | Did everything happen after this person left? | Planned case study |

<p class="lead">Every answer points to the records behind it. For now, those records come from Workday, with ServiceNow next.</p>

<!--
Notes: Ask which of these costs them the most time today. The other four prototypes cover comparing records with outside vendors, stuck processes, release testing and finding the right task. The prototypes use fixed rules today. An AI model can be connected for wording and reading questions, but that has only been tested with stand-in replies.
-->

---

<!-- _class: diagram -->
<!-- _header: "Confidentiality" -->
<!-- _footer: "Planned design. The only outside connections are to Workday and ServiceNow. You approve any internal ones, such as sign-in." -->

## Your data stays inside your own network

<div class="frame" style="left:528px; top:270px; width:864px; height:640px">

Your data center or private cloud

</div>

<div class="box system" style="left: 128px; top: 360px">

### Workday

The first system it connects to

Read-only account, limited to the fields you list

</div>

<div class="box system" style="left: 1504px; top: 360px">

### ServiceNow

Connector planned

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
Notes: We do not host your data. The appliance runs in your own data center or private cloud, under your network controls. A private network in your own AWS account counts too. The AI model runs there too, so employee data is not sent to an outside AI service.
-->

---

<!-- _class: rules compact -->
<!-- _header: "Ground rules" -->
<!-- _footer: "Built means working on simulated data today. The AI rule has been tested with stand-in replies only." -->

## Ground rules for the appliance

| Rule | What it means | Status |
| --- | --- | --- |
| **Approved connections only** | Workday, ServiceNow and any internal services you approve, such as your sign-in | Planned |
| **Same access as the source** | It shows people no more than Workday or ServiceNow would | Planned |
| **No direct database access** | It uses the published interfaces, never the databases behind them | Built |
| **Only the fields you list** | Everything else is dropped on the way in | Built |
| **The AI can’t act** | It can’t approve or change anything, and it holds no passwords | Built |
| **No one acts alone** | Sensitive changes need a second person, never the requester | Built |
| **Decisions are recorded** | The log shows if anyone has altered it | Built |

<!--
Notes: These are the rules the appliance is designed around. Be clear about the second one. Today the toolkit reads through one limited account and applies its own access rules, by role and reporting line. Following each person’s access in Workday and ServiceNow is still to be built. Internal services could also include updates, log copies and your own key store.
-->

---

<!-- _class: checklist compact -->
<!-- _header: "Testing" -->
<!-- _footer: "Three can be run today on simulated data: stored data, own request and log. The others depend on parts still to be built." -->

## A test checklist is included, and you can add to it

| Check | What you should see |
| --- | --- |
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
Notes: We would like your security team to run these tests rather than take our word for it. Ask what their standard checks are for a new system, and offer to add them.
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
<!-- _footer: "Hardening is part of the planned appliance." -->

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

Connect read-only to a test system. Your security team runs the test checklist.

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

<p class="small">Packaging for your data center or private cloud, a built-in AI model, ServiceNow connector, following each person’s access in both systems, hardening, customer-held keys, outside security testing, live use</p>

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
