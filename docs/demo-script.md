# Ten-minute demo

Start on the home page. If someone has used the demo already, open **Privacy toolkit** and choose **Reset the demo**.

**1. Payroll Detective (2 min).** The $800 question is already answered.
- Point to the table: the lines add up to exactly −$800.00.
- Select a record tag such as `EVT-5149` to open the evidence behind a sentence.
- Point to "Not resolved": it won't claim the tax is right, because it has no tax rules.
- Ask about Taylor Brandt. $150 isn't on any pay line, and it says so.

**2. Reconciliation (2 min).**
- The difference between HR and payroll is fully explained, with $0.00 left over.
- Priyanka Desrosiers has a stale salary, and the raise that never reached payroll is cited.
- Tick two corrections and send them for approval.

**3. Integration Detective (2 min).**
- An outdated mapping table sent a retired cost center. The bad lines are highlighted.
- Run the dry run, then request the replay.

**4. Security Detective (1 min).**
- Dana can't see Taylor's pay because Dana's role only covers Engineering.
- Each possible fix shows how many records it would expose. The administrator role is marked too broad.

**5. Approvals (1 min).** Switch to Morgan Reyes.
- Approve the replay: three records are imported, once.
- Nobody can approve their own request. Open **Audit trail** as Riley Novak to see it all recorded.

**6. Privacy toolkit (2 min).**
- Show what was dropped on the way in, and what a model would see.
- Tick and untick fields to show how quickly "anonymous" data points to one person.

## Questions to expect

**Is this connected to Workday?** No. The worker messages are valid against Workday's published v47.1 contract, but no live tenant was used.

**Where is the AI?** It's optional and kept on a short leash. Rules do the math, a model can improve the wording or read a question, and its output is checked before anyone sees it.

**What would production take?** Single sign-on, tenant reports, a security review and a pilot with the client's data.
