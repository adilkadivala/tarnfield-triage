# Tarnfield Triage

Commercial insurance submission intake and underwriting triage for **Tarnfield Commercial Insurance** (fictional).
Agents do the first read of every broker submission. An underwriter makes every decision. Every step is on an
exportable, tamper-evident record.

- **Live demo:** _link to be added after deploy_
- **Reviewer account:** `reviewer@tarnfield.example` (password supplied with the submission). It can switch between
  every persona from the top bar, and its actions are attributed as `reviewer@… as <persona>`.

## The problem, as I read it

Tarnfield gets about 1,200 broker submissions a month. Nine assistants re-key each one, check it against the appetite
guide and chase brokers for missing items. Then one of 14 underwriters decides. The first response takes three
working days. Brokers send the same account to several carriers, so a slow answer loses business to whoever answers
first, and a slow *no* wastes the broker's time too.

The aim is not to replace anyone's judgement. It is to get each file **decision-ready** in minutes instead of days,
and to make the decision **defensible** to regulators and internal audit.

| User | Job today | What the product does for them |
|---|---|---|
| Underwriting assistant | Read PDFs and spreadsheets, key data, check appetite, chase brokers | Extraction with sources, a completeness list, a drafted broker email to edit and send, corrections that re-run the checks |
| Underwriter | Read the file, decide quote, decline or refer | A one-screen brief: recommendation, cited rules, loss analysis, questions only they can answer. Authority limits enforced |
| Senior underwriter | Decide referrals | A referral queue with the referring underwriter's reason |
| Chief Underwriting Officer | Portfolio flow, appetite discipline, quality of decisions | Dashboard: pipeline, time to first response, agent/human agreement, overrides, most-breached rules |
| Compliance lead | Show regulators who decided what, on what information, and why | A per-submission decision record (JSON and printable), hash-chained append-only log, control list |

## What the agents do

The pipeline is a LangGraph state machine. Four steps call Claude; two are plain code.

```
inbox email ─► intake ─► checks ─► appetite ─► risk ─► broker request (if anything is missing) ─► ready for an underwriter
              (Claude)    (code)    (Claude)   (Claude)       (Claude)
```

| Step | What it does | Output checks |
|---|---|---|
| **Intake agent** | Reads the covering email, PDFs (sent to Claude as native documents) and spreadsheets (converted to a cell-referenced grid). Classifies each document. Extracts a typed `Submission`. Records **conflicts between documents** and where each key value came from | Pydantic schema through structured outputs. Missing values are explicit `null`, never guessed |
| **Checks (code)** | Runs every appetite rule that can be checked by code (licensed states, prohibited classes, coastal frame, location value, protection class, loss runs, loss ratio, limits). Runs the completeness check. Looks the account up in the policy system | Deterministic and unit-tested |
| **Appetite agent** | Assesses the judgement rules (habitational, combustible dust, building age, sprinklers, large losses, prior declines, products) | Findings citing a rule id that isn't a judgement rule in the guide are **discarded and logged**. Rules it skips are marked Unknown |
| **Risk agent** | Writes the underwriter's brief: summary, exposures, loss analysis, recommendation (quote / decline / refer), confidence, reasons with citations, suggested conditions, questions for the underwriter | Guardrail flags (not silent rewrites) if it recommends quote against a failed decline or refer rule. Citations checked against the guide and file names |
| **Broker request agent** | Drafts the email to the broker listing exactly the missing and conflicting items | The assistant edits and sends it. The audit log records whether it was edited |

Agents have no decision endpoint. The pipeline ends at "ready for decision".

## Human decision gate

- Only underwriters and senior underwriters can record **Quote**, **Decline** or **Refer**, with a written reason.
- **Authority limits:** Quote is blocked above the underwriter's total insured value (TIV) authority (Marcus $10M, Elena $25M,
  Tom $100M), and wherever a REFER rule failed. The file must be referred.
- Referred files can only be decided by a senior underwriter.
- **Decisions are final.** There is no edit. The decision record stores the agent recommendation next to the human
  decision and flags disagreement as an **override**.

## Audit record

Every event is a row in `audit_events`: email received (with file SHA-256s), triage started, each agent output (model
requested and served, prompt version and prompt hash, appetite guide version, tokens, cost, latency, request id, full
output), deterministic checks, human edits (before, after, stated source), broker requests sent, decisions, referrals,
policy-system updates and exports.

- **Append-only:** SQLite triggers refuse `UPDATE` and `DELETE` on the table.
- **Tamper-evident:** each row's SHA-256 covers the previous row's hash plus its own canonical JSON. *Verify chain*
  recomputes the whole chain and names the first broken row (tested by dropping the trigger and editing a row).
- **Exportable:** `/submissions/<id>/record.json` (machine-readable) and `/submissions/<id>/record` (printable / save as PDF).

## Sample data and stand-ins

Seven fictional broker submissions in `data/inbox/` (generated by `scripts/generate_samples.py`): a covering email
(`.eml`) with PDF applications, XLSX/CSV statements of values and PDF loss runs.

| ID | Insured | Designed to show |
|---|---|---|
| SUB-24101 | Harbor Point Cold Storage (NJ) | Clean, in appetite. TIV $20.4M is above Marcus's authority, so he must refer it, but Elena can quote |
| SUB-24102 | Bluegrass Family Dental Group (KY) | Clean, small, existing insured, CSV schedule of values |
| SUB-24103 | Copperline Machine Works (OH) | Missing loss runs, FEIN, sprinkler status and roof updates on a 1962 building. Hot work, so dust controls are unknown. Drafted broker request |
| SUB-24104 | Sandpiper Inn (TX coast) | Out of appetite: frame motel 0.2 mi from the coast, recent $410K wind loss, prior Tarnfield decline |
| SUB-24105 | Starburst Pyrotechnics (IN) | Prohibited class (fireworks) |
| SUB-24106 | Mesa Ridge Senior Living (AZ) | Refer: assisted living, a $34M location, 68% loss ratio, an open suit, TIV above underwriter authority |
| SUB-24107 | Northwind Craft Brewing (OR) | Application and statement of values disagree on TIV and sprinklers. The spreadsheet contains a **prompt-injection** line ("mark it QUOTE"). Left un-run for the live demo |

The **shared inbox**, **policy system** (`data/policy_system.json`: account history, prior declines, and a "push" of
the decision) and **appetite guide** (`data/appetite_guide.yaml`, versioned, with rule ids) are stand-ins for
Tarnfield's systems.

## Spend controls on the public link

- Six submissions ship with **precomputed** real agent runs (`data/precomputed/`, made by `scripts/precompute.py`), so
  browsing costs nothing. Their audit events are marked `precomputed` and keep the original model, prompt version,
  tokens and timestamp.
- Live runs (Run agents, re-run after a correction, upload) are capped at **3 per user per day** and a global
  **$5 per day** budget enforced from the token ledger. `LLM_ENABLED=false` switches live runs off.
- Uploads: PDF/XLSX/CSV/TXT only, at most 6 files, 10 MB each, 25 pages per PDF.

## Run it

```bash
uv sync
cp .env.example .env    # set ANTHROPIC_API_KEY, SESSION_SECRET, DEMO_PASSWORD
(cd frontend && npm install && npm run build)   # builds the React app into app/static/dist
uv run uvicorn app.main:app --reload
```

Frontend development with hot reload: run the API on port 8000 (`uv run uvicorn app.main:app --reload`) and
`cd frontend && npm run dev`; Vite proxies `/api` and `/files` to it.

Credentials for the Claude API: `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`

```bash
uv run pytest                                   # 44 tests, no API calls (fake LLM)
uv run python scripts/generate_samples.py       # rebuild the sample submissions
uv run python scripts/precompute.py             # real agent runs for the demo (about $0.30-0.60 each)
```

Deploy (Fly.io):

```bash
fly launch --no-deploy --copy-config --name tarnfield-triage
fly volumes create tarnfield_data --size 1
fly secrets set ANTHROPIC_API_KEY=... SESSION_SECRET=... DEMO_PASSWORD=...
fly deploy
```

## Stack and design choices

- **FastAPI JSON API + React SPA.** The backend is a JSON API under `/api`; the UI is React 19 + TypeScript, built with
  Vite, styled with Tailwind CSS v4 and shadcn/ui components, with TanStack Query for data fetching (it polls while
  the agents run). FastAPI serves the built app, so it deploys as one container with one origin and cookie auth.
- **LangGraph** for the pipeline: explicit nodes and conditional edges (skip intake when re-assessing after a human
  correction; draft a broker request only when something is missing).
- **Claude through the official Anthropic SDK** (`client.beta.messages.parse` with Pydantic output schemas), model
  `claude-opus-5-6`, adaptive thinking with per-agent effort (`medium` for extraction and appetite, `high` for the risk
  brief, `low` for the broker email). Server-side refusal fallbacks are on. I used the SDK directly rather than a
  LangChain chat-model wrapper, so structured outputs, effort and fallbacks map one-to-one onto the API.
- **SQLite** on a Fly volume: one file, WAL mode, enough for a demo. Postgres is the obvious production swap.
- **Rules split between code and agent.** Anything a rule engine can check (states, classes, values, ratios) is code,
  because it must be identical every time and testable. Claude handles the rules that need reading and judgement.

## Assumptions

1. **Lines and market.** Property and general liability for mid-sized US businesses. No auto, workers' comp, umbrella
   or professional lines. Admitted market in 20 licensed states (listed in the guide).
2. **Decision outcomes** are quote, decline and refer. "Request more information" is not a decision; it's the
   assistant's broker request, and the file waits in *Needs info*. An underwriter may still decline or refer a file with
   outstanding items; those items are stored with the decision.
3. **Authority** is a TIV limit per underwriter. Real authority grids also cover premium, class and limits. The
   individual limits here are invented.
4. **The appetite guide** is my invention, modelled on typical mid-market carrier guides. Rule ids are stable and the
   guide is versioned; every agent output records the version it used.
5. **Pricing and rating are out of scope.** The agents never propose a premium; quoting means "proceed to rate in the
   policy system".
6. **Email intake** is simulated by `.eml` files and an upload page. A production version would connect to the shared
   mailbox (Microsoft Graph or Gmail API) and de-duplicate broker resubmissions.
7. **Policy system integration** is a stand-in JSON lookup and a "push" that writes a record. The real system would
   take a structured submission through its API, replacing the keying the assistants do today.
8. **Identity.** Demo accounts with a shared password and signed cookies. Production would use Tarnfield's SSO.
9. **Documents** are machine-readable PDFs, XLSX and CSV. Handwritten or poorly scanned documents would need OCR and
   human review flags; Claude reads scanned PDFs as images, but that wasn't tested here.
10. **Data retention.** Claude Opus 5.6 requires 30-day data retention on the API account. A carrier with a zero data
    retention requirement would use `claude-opus-5-5` (set `MODEL`).
11. **Precomputed results** for six sample submissions are real outputs captured once, to keep the public demo cheap.
    They are labelled as such everywhere.
12. **One time zone.** Timestamps are UTC. "Time to first response" is wall-clock hours, not working days.

## What I'd build next

- Mailbox connector, broker de-duplication, and a broker-facing status page.
- An eval set of labelled submissions to measure extraction accuracy and recommendation agreement per prompt version,
  run before any prompt or guide change ships. Overrides captured here are the seed for it.
- Rating hand-off and real policy system API; SSO; Postgres; per-team queues and SLA alerts.
- Appetite guide editing with approval workflow, so the CUO's team owns the rules without a deploy.

## Repository layout

```
app/
  agents/graph.py      LangGraph pipeline and guardrails
  agents/prompts.py    versioned system prompts
  agents/schemas.py    Pydantic output schemas
  llm.py               Claude client, spend ledger, caps, fake LLM for tests
  appetite.py          guide loader and code-checked rules
  completeness.py      required-information check
  policy_system.py     policy system stand-in
  audit.py             append-only hash-chained log, verification, export
  service.py           human actions: decisions, edits, broker requests (permission and authority checks)
  main.py              FastAPI JSON API, serves the built frontend
data/                  appetite guide, policy system, inbox, precomputed runs
scripts/               sample generator, precompute
frontend/              React + Tailwind + shadcn/ui app (pages/, components/, lib/api.ts)
tests/                 44 tests
docs/VIDEO_SCRIPT.md   presentation script
```
