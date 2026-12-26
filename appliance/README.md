# Appliance demo

A working demo of the Private AI Appliance, using the three examples in the [case study](../docs/case-study-joiners-movers-leavers.pdf). The people and the company are invented.

```mermaid
flowchart LR
  W[Mock Workday] -->|listed fields| G[Gateway]
  G -->|tickets from fixed templates| S[ServiceNow]
  S -->|access and ticket state| G
  G <--> C[Core<br>data, rules, approvals, log<br>no internet access]
  B[Browser] --> D[Door] --> C
```

| Part | What it does |
| --- | --- |
| `src/core` | Encrypted data, rules, approvals, the log and the web pages. It can reach only the gateway |
| `src/gateway` | Holds the Workday and ServiceNow logins. It has no AI and stores no employee data |
| `door.conf` | Lets browsers in, because the core publishes no port |
| `src/standins` | The mock Workday, and a simulated ServiceNow for tests |
| `config` | The fields let in, the tickets allowed out, and who may do what |

## Run it

You need Docker. To try it without a ServiceNow instance:

```bash
cd appliance
./demo.sh --standin
```

To type questions as well, add `--chat`. It downloads an AI model of 2.5 GB the first time, and needs about 8 GB of free memory and 20 GB of disk:

```bash
./demo.sh --standin --chat
```

Then open http://localhost:8080 (the appliance), http://localhost:8081 (mock Workday, playing HR) and http://localhost:8082 (simulated ServiceNow, playing IT). `./demo.sh --stop` stops it and deletes its data, but keeps the downloaded model.

### With a ServiceNow developer instance

1. Get a free instance at https://developer.servicenow.com.
2. In it, create a user for the appliance, such as `appliance.demo`, that can read users, groups and group members, and create and read catalog tasks (`sc_task`). The `itil` role is the usual start.
3. Run `./demo.sh` once to create `.env`. Add the instance address and that user's login to it. Git ignores the file.
4. Add the invented people and groups. This uses an administrator login, which the appliance never gets:

   ```bash
   export SERVICENOW_URL=https://devNNNNNN.service-now.com SERVICENOW_ADMIN_USERNAME=admin
   read -rs SERVICENOW_ADMIN_PASSWORD && export SERVICENOW_ADMIN_PASSWORD
   uv sync
   PYTHONPATH=src uv run python -m standins.instance setup
   ```

5. Run `./demo.sh` again.

To play the IT team, use `python -m standins.instance work SCTASK…` to do what a ticket says and close it, or `skip` to close it without doing the work. Developer instances go to sleep when unused. If that happens, the appliance says so and tries again at the next check.

## The three examples

Choose who you are at the top right. The appliance checks Workday every 15 seconds, or when Morgan or Riley selects **Check now**.

**Maya joins finance on Monday**
1. In the mock Workday, select **Hire Maya Flores into Finance**.
2. Her laptop and training are requested at once. Riley approves staff systems and building access, and Sam approves the finance ledger.
3. If anything is still open two days before she starts, the case is marked **At risk** for Sam, her manager.

**Tom moves from payroll to sales**
1. Select **Move Tom Becker from Payroll to Sales**.
2. The case lists only the difference: payroll access to remove, and sales access to add. Avery, who owns payroll access, approves the removal. Lena can't.
3. In ServiceNow, close that ticket without doing the work. The case shows **Not done**, because the appliance checks the access and not only the ticket.

**Priya's contract has ended**
1. This case is there from the start: the contract end date has passed, and Workday has no leaving date.
2. Lena, the manager, is asked whether Priya has left. If so, closing the accounts still needs a second person, Morgan or Riley.
3. When the ticket closes, the appliance checks that the account is off and has no access left.

To begin again, start it again: every start of `./demo.sh` clears the last run, including the log. With a real instance, run `setup` again first. If the demo has been asleep, for example in a stopped codespace, start it again too.

## Ask

The panel beside the cases answers questions from Workday or ServiceNow. Choose which at the top of the panel.

| Workday | ServiceNow |
| --- | --- |
| Who starts next week? | What access does Tom have? |
| Whose contract has ended? | Who has payroll access? |
| Who reports to Lena? | Is anything outstanding for Maya? |

- The model only turns a question into one of nine fixed lookups. The core checks the choice, runs it with your permissions and writes the answer from the records, so the model can't invent one. It can pick the wrong lookup, so each answer says what was looked up.
- It sees codes in place of names, and never sees a record.
- It can't change anything. Ask it to, and it points you to the cases.
- Each question stands alone. It doesn't remember the one before.
- The log keeps the lookup, but not the words you typed.
- The suggestions work without a model.

The model runs in Ollama on the core's private network, so it can't reach the internet either. A separate container downloads it first, then exits. `models.env` lists the models and holds each to one version. To use another, set `CHAT_MODEL` in `.env`, then score it on 30 sample questions with `tests/score_model.py`. The default, `qwen3:4b`, picks the right lookup for 29. On four processor cores it took 3 to 7 seconds a question, after about 13 for the first.

With an NVIDIA graphics card and its container toolkit, `./demo.sh --standin --gpu` uses a larger model. That hasn't been tested yet.

## Ground rules

The **Ground rules** page tests these live. `tests/isolation.sh` tests the first two from outside.

- The core has no route to the internet, Workday or ServiceNow.
- Only the gateway holds logins, and only the core may call it.
- Only the fields in `config/fields.yaml` come in. Pay is never requested.
- The gateway writes every ticket from `config/requests.yaml`. The core can send IDs, a date and a group from the list, but no text.
- Every change of access needs approval by a named person who neither asked for it nor is affected by it. Laptops, training and equipment follow a standing rule.
- Each person sees their own reporting line, and the cases they are asked to approve.
- Every decision, ticket and refusal is in a log that shows if it was changed.

Fixed rules make every decision. The case explanations are also written by rules. A model can reword them, separately from the chat: it sees codes in place of names, and an answer that doesn't match the evidence is thrown away. To turn that on, run any model with an OpenAI-compatible API on the `core` network and set `WDKIT_LLM_BASE_URL` and `WDKIT_LLM_MODEL` in `.env`.

## The mock Workday

It answers these operations from Workday's public SOAP contract, v47.1:

| Service | Operations |
| --- | --- |
| Human_Resources | `Get_Workers` |
| Staffing | `Get_Workers`, `Hire_Employee`, `Change_Job`, `End_Contingent_Worker_Contract`, `Terminate_Employee` |

The tests check its messages against Workday's published schemas. The schemas aren't copied here, so download them first with the commands in `tests/test_contract.py`.

## Tests

```bash
uv sync
uv run pytest
./demo.sh --standin && ./tests/isolation.sh   # add --chat to test the model's isolation too
```

## What this demo doesn't show

- The mock follows Workday's message formats. A real tenant's setup, security and business processes will differ.
- The menu of people is not a login. The appliance refuses any Workday tenant but the invented one, and answers only on this computer.
- Access rights are set in `config/access.yaml`. They are not read from Workday or ServiceNow.
- "Access" means membership of a ServiceNow group. The systems behind the groups aren't checked.
- The gateway connects only to its two configured addresses, but Docker doesn't block it from others. A deployment should do that at the network edge.
- Without `WDKIT_DB_KEY`, the encryption key is stored next to the data.

## On AWS

[terraform](terraform) creates one AWS machine with a graphics card for this demo, and stops it every night.

## Moving to a customer's VPC

Each part is a container set up through environment variables, so the layout carries over:

| Here | In a VPC |
| --- | --- |
| `core` network | A private subnet with no internet or NAT route |
| `outside` network | A subnet whose outbound traffic is limited to the Workday and ServiceNow addresses |
| Door | An internal load balancer with HTTPS |
| `.env` | A secrets manager |
| `data` volume | An encrypted disk. Run one copy of the core, because it uses a database file |

Real sign-in has to be added first. The toolkit supports single sign-on, but this demo doesn't use it yet, because the core would need a route to the sign-in service.
