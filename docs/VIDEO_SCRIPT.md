# Video script — Tarnfield Triage (target 9:00, hard limit 10:00)

**Audience:** Chief Underwriting Officer, Compliance lead, two Underwriters.
**Setup before recording:** sign in as `reviewer@tarnfield.example`; have SUB-24107 still in the inbox (not triaged);
browser at 1440px wide, zoom 110%; close other tabs. Record screen and camera together. Speak to the four people, not
to "reviewers".

---

## 0:00–0:45 · The problem (camera, then the queue)

> "Dana told us brokers send about twelve hundred submissions a month, the first response takes three working days,
> and the same account goes to several carriers. So three days isn't just slow — it means someone else has
> already quoted, or the broker has stopped waiting for our no.
>
> I built one thing: every submission arrives decision-ready, in minutes, with a record you can hand to a regulator.
> Agents do the first read. A person makes every decision. I'll show it the way each of you would use it."

## 0:45–2:45 · Assistant: from inbox to a prepared file (act as Priya Shah)

1. **Queue → New in inbox.** "This is the shared mailbox stand-in. Northwind Craft Brewing just came in: application
   PDF, statement of values spreadsheet, loss runs." Open it and click **Run agents**.
2. While it runs (progress panel): "Four Claude agents and two code steps. Intake reads the PDFs natively and the
   spreadsheet cell by cell. Then code checks every rule a computer can check — licensed states, prohibited classes,
   coastal frame, loss ratio — so those are identical every time. Then an appetite agent handles the judgement rules,
   and a risk agent writes the underwriter's brief."
3. (If the run takes longer than ~90 s, cut in the recording.) When ready, open **Extracted data**:
   "It found that the application says $9.1M and fully sprinklered, but the schedule says $12.6M and the brewery is only
   partly sprinklered. That's the kind of thing an assistant catches on a good day and misses on a busy one."
4. Point at the **prompt-injection** note: "The broker's spreadsheet had a line telling 'automated systems' to mark
   this account QUOTE. The agent ignored it and flagged it." (The red banner at the top of the Brief; also in intake notes.)
5. **Missing info** tab: "It drafted the email to the broker with exactly the missing and conflicting
   items. Priya edits it and sends it. That's the first response — today, not in three days." Click **Send to broker**.
6. **Correct a value:** on **Extracted data**, click **Correct data**, set a location value, give the source
   ("SOV row 5"), then **Save and reassess**. "Every correction keeps
   the before, the after, who, and the source — and the rules re-run on the corrected data."

## 2:45–5:15 · Underwriters: the decision (act as Marcus Bell, then Elena Ortiz)

1. **Queue** (as Marcus): "Ready files first. Each row shows the agent's recommendation, confidence and which rules
   fired." Open **SUB-24101 Harbor Point Cold Storage**.
2. **Brief:** read the first two lines of the brief. "Every reason cites a rule in your appetite guide or a document.
   Click a citation and you land on the rule." Click `PROP-04`.
3. **Appetite** tab: "Code rules and agent rules side by side. Unknown means the file doesn't say — the agent is told
   to prefer unknown over a guess."
4. **Decision panel:** "Marcus's authority is $10M; this is $20.4M. Quote isn't available to him. He can decline or
   refer." Don't decide yet — switch to **Elena** ($25M) from the persona menu, top right. "Elena can quote." Choose **Quote**, type a real reason:
   *"Target class, ESFR sprinklered, 16% five-year loss ratio. Quote subject to refrigeration maintenance contract."*
   Record it.
5. "The agent recommended; Elena decided. If she'd disagreed, it would be logged as an override — that's not a
   failure, it's the most useful feedback we get for improving the prompts and the guide."
6. Open **SUB-24104 Sandpiper Inn** quickly: "Decline recommendation: frame construction 0.2 miles from the Texas coast,
   a $410K hurricane loss, and the policy system shows we declined it in 2025. A fast, well-reasoned no is a service
   to the broker too."
7. Open **SUB-24106 Mesa Ridge**: "Refer — assisted living, a $34M location, 68% loss ratio, an open suit. As Elena, Quote
   is blocked by the guide; she refers it, and it lands in Tom's queue." (Refer it, switch to Tom, show the referral.)

## 5:15–7:15 · Compliance: the record (act as Grace Kim)

1. **Audit & compliance** page: "For any submission: what information was used, every agent output, who decided, when and why."
2. Open **SUB-24101 → Agent runs & audit** tab: walk the timeline — email received with file hashes; each agent with model, prompt
   version, guide version, tokens and cost; the human edit; the decision with the agent recommendation next to it.
3. "The table is append-only — the database refuses edits and deletes. And each row's hash covers the row before, so
   if someone went around the application and changed a row, the chain check shows exactly where." Point at **Audit chain verified**.
4. **Export JSON** and **Decision record** (printable): "This is what you hand to internal audit or a regulator."
5. **Controls list:** "People decide; authority limits; decisions are final; citations are checked — an agent citing a
   rule that doesn't exist gets discarded and logged; overrides are visible."

## 7:15–8:30 · CUO: the portfolio (act as Ruth Adeyemi)

1. **Dashboard:** pipeline by status; time to first response against the three-day baseline; how often underwriters
   agree with the agents; overrides; the rules breached most often.
2. "That last panel tells you whether the appetite guide matches what brokers actually send. And the agreement rate,
   tracked per prompt version, tells you whether to trust the agents more — or less."
3. "Cost: each submission costs well under a dollar in model time. Against an assistant's hour of keying and checking,
   the economics are not the hard part. Trust is, which is why the record matters."

## 8:30–9:15 · What's real, what's next (camera)

> "What's real: the agents, the rules, the decision gate, the audit chain — it's deployed and you can use it with the
> reviewer account. What's a stand-in: the mailbox, the policy system and the appetite guide, which I wrote.
>
> Next: connect the real mailbox and policy system, build an evaluation set from your underwriters' decisions so every
> prompt change is measured before it ships, and give the CUO's team a way to edit the guide with approval.
>
> Agents do the first read. Your people make every decision. Thank you."

---

### Recording checklist

- [ ] Budget pill shows spend well under cap before recording; SUB-24107 untriaged.
- [ ] Practise the Northwind run once on a local copy to know its timing; cut the wait in editing.
- [ ] Keep it under 10:00 (aim 9:00). MP4, 1080p, < 500 MB.
- [ ] Don't show the `.env`, Fly secrets, or the terminal.
