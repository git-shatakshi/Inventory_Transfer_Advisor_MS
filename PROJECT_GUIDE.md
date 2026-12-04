# Inventory Transfer Advisor — Project Guide

> **Read this first** if you are a new developer, a reviewer, or an AI assistant asked to understand,
> change or extend this codebase. It explains what the application does, how data flows through each
> stage, where every rule lives in the code, how the AI layer works and what must never break.

---

## 1. One-paragraph summary

The company runs **23 depots**. Some depots hold months of a part while another depot is about to run out
and raises a new vendor order for the same part. The Inventory Transfer Advisor looks at stock, demand,
open purchase orders and transfer lanes across the whole network and, for every depot that is short,
recommends one of four actions: **transfer** stock from another depot, **buy** normally, **expedite** a new
order, or **wait** for an order already on its way. Once a week it also builds one **optimised transfer
plan** for the entire network. A deterministic Python engine computes every number; an **AI layer** turns
planners' plain-English constraints into rules, explains each recommendation in plain language, and answers
questions and what-if scenarios by calling the engine. A planner approves or overrides every action.

---

## 2. The problem and the time it saves

### 2.1 How planners do this today (manual)

| Step | Manual work | Typical tools |
|---|---|---|
| 1. Find shortages | Export stock and consumption per depot, compute days of cover | ERP reports, Excel |
| 2. Look for spare stock | Check the other 22 depots for the same part, one by one | Reports, phone, email |
| 3. Check timing | Work out transit time from each candidate depot and the stock-out date | Experience, lane sheets |
| 4. Compare costs | Freight vs normal purchase vs express purchase | Excel |
| 5. Apply unwritten constraints | Remember audits, reserved stock for projects, booked trucks | Emails, memory |
| 6. Decide and record | Raise the transfer or PO, tell the other depot, keep a note | ERP, email |

This is repeated for every short depot and part, every week. Steps 2–5 are where most of the time goes,
and step 5 is where mistakes happen, because the constraints are not in any system.

### 2.2 What the advisor does instead

| Step | Advisor | Who does it |
|---|---|---|
| 1–4 | Computes days on hand for all 23 × parts combinations, finds every donor, checks arrival vs stock-out, prices all four options, ranks them | Engine (seconds) |
| Network view | Builds one optimised weekly plan across all depots | Optimiser (seconds) |
| 5 | Planner types constraints in plain English; AI converts them into rules the engine respects | AI rules agent + planner check |
| Understanding | Plain-language explanation for each recommendation; chat for questions and what-ifs | AI explainer + assistant |
| 6 | One-click approve or override, logged | Planner |

**Time saved (to be measured in the pilot):** manual triage of [__] short lines per week takes about
[__] hours; with the advisor, review and approval takes about [__] minutes. Fill these in from a timed
comparison on the same data; do not quote invented figures.

---

## 3. Architecture at a glance

```mermaid
flowchart LR
    A[Data<br/>CSV demo or Snowflake views] --> B[Stage 1: Load<br/>ita/data.py]
    B --> C[Stage 2: Position<br/>days on hand, status, spare<br/>Engine.position]
    C --> D[Stage 3: Options and decision<br/>wait, transfer, buy, expedite<br/>Engine.evaluate]
    D --> E[Stage 4: Network plan<br/>min-cost flow<br/>optimizer.optimise]
    R[AI 1: Rules agent<br/>plain English to rules] -.constraints.-> C
    R -.constraints.-> D
    R -.constraints.-> E
    D --> X[AI 2: Explainer<br/>with number check]
    D --> Q[AI 3: Ask the advisor<br/>tool-calling agent]
    E --> Q
    X --> U[Stage 5: Streamlit app<br/>planner approves or overrides]
    Q --> U
    E --> U
    U --> L[Decision log]
```

**The single most important design rule:** *the engine decides, the AI explains, translates and answers.*
No number shown to a planner is produced by a language model.

---

## 4. Repository map

| Path | What it contains | Change it when… |
|---|---|---|
| `app.py` | Streamlit navigation and shared sidebar settings | the screens or workflow change |
| `app_pages/` | Overview, review queue, weekly plan, and supporting tools | a page's content or workflow changes |
| `ita/ui.py` | Shared Streamlit state, data loading, and decision context | shared UI setup or approval context changes |
| `.streamlit/config.toml` | Accessible light/dark theme tokens | app-wide visual theme changes |
| `config/settings.toml` | Thresholds (safety, target, max days, handling fee), plan date, data source, Snowflake view names | business thresholds or data source change |
| `ita/engine.py` | Data classes, days on hand, status, options, decision rule, facts for the AI, template explanations | any business rule changes |
| `ita/optimizer.py` | Weekly network plan (min-cost flow) and greedy baseline | plan logic changes |
| `ita/rules.py` | Planner rule model, the six rule types, validation | adding or changing a rule type |
| `ita/data.py` | CSV and Snowflake loaders → `Network` | data source or columns change |
| `ita/sample_data.py` | Demo data: 23 depots, 12 parts, planted scenarios | adding a test scenario |
| `ita/ai/llm.py` | LLM connection (Azure OpenAI → OpenAI → offline) | changing the model provider |
| `ita/ai/rules_agent.py` | AI feature 1 + offline pattern parser | rule interpretation changes |
| `ita/ai/explainer.py` | AI feature 2 + `verify_numbers` guardrail | explanation style or checks change |
| `ita/ai/assistant.py` | AI feature 3: tools and the tool-calling loop | adding a question type or tool |
| `tests/test_advisor.py` | Planted scenarios, rules, number check, assistant tools | every behaviour change |
| `tests/test_ai_with_fake_llm.py` | AI code paths with a scripted fake LLM | AI layer changes |
| `tests/test_ui_flow.py` | Stale decision context and at-risk escalation guardrails | review workflow changes |
| `openspec/specs/inventory-advisor/spec.md` | Requirements and scenarios the code implements | **first**, before any behaviour change |
| `.github/` | Copilot instructions, `inventory-rules` skill, `advisor-reviewer` agent | team conventions change |
| `data/` | Generated sample CSVs | regenerate with `python -m ita.sample_data` |

---

## 5. Stage by stage

### Stage 0 — Configuration (`config/settings.toml`)

| Key | Default | Meaning |
|---|---|---|
| `plan.plan_date` | 2026-12-01 | "Today" for the engine. All arrival and stock-out days are offsets from this date. |
| `thresholds.safety_days` | 7 | Added to supplier lead time to get the minimum days a depot should hold. |
| `thresholds.target_days` | 45 | A refill should bring the depot back to this many days. |
| `thresholds.max_days` | 90 | Above this, the depot has excess it can give away. |
| `thresholds.handling_per_transfer` | 1500 | Fixed ₹ cost per transfer shipment, added to per-unit freight. |
| `data.source` | `csv` | `csv` for demo data, `snowflake` for production. |

The sidebar threshold form overrides the thresholds for the current session only. Submit the form
to apply the changed values; use **Refresh source data** after updating the configured CSV or
Snowflake views.

### Stage 1 — Load data (`ita/data.py`)

Both loaders return the same `Network` object (`ita/engine.py`), so nothing downstream knows the source.

| Dataset (CSV / Snowflake view) | Columns | Becomes |
|---|---|---|
| `depots` | depot, region (N/W/S/E) | `Depot` |
| `parts` | part, short_name, unit_price, lead_time_days, express_days, express_freight_per_unit, normal_freight_per_unit | `Part` |
| `stock` | depot, part, on_hand, reserved, avg_daily_demand | `Stock` keyed by (depot, part) |
| `open_pos` | depot, part, qty, arrival_date | `OpenPO` (arrival as day offset from plan date) |
| `lanes` | from_depot, to_depot, transit_days, cost_per_unit | dict (from, to) → (transit days, ₹ per unit) |

Snowflake: create read-only views with exactly these columns, name them in `[snowflake.tables]`, set
credentials in `.env`. Credentials are never read from the config file.

### Stage 2 — Position of every depot and part (`Engine.position`)

```
usable      = max(0, on_hand − reserved)
doh         = usable ÷ avg_daily_demand          (∞ if demand is 0)
min_days    = part.lead_time_days + safety_days
status      = "none"   if demand == 0
              "short"  if doh < min_days
              "excess" if doh > max_days
              "ok"     otherwise
raw_spare   = floor(usable − max_days × demand)  if excess else 0
spare       = same, but using max(max_days, any keep_min_days rule) and 0 if a no_donate rule applies
```

`raw_spare` ignores planner rules (used to report total excess value); `spare` is what may actually move.

### Stage 3 — Options and decision for one short depot (`Engine.evaluate`)

For a short depot and part:

```
need_by  = max(1, floor(doh))                          # day the stock runs out
need     = max(1, ceil(target_days × demand − usable)) # units to get back to target
```

Four kinds of option are built:

| Option key | Built how | Feasible when | Cost |
|---|---|---|---|
| `wait` | open PO for this depot and part | PO arrives by `need_by` and covers `need` | ₹0 |
| `transfer` | one donor covers the need | donor transit ≤ `need_by` | qty × lane ₹/unit + handling |
| `split` | 2–3 donors together cover the need | each transit ≤ `need_by` | sum of each shipment |
| `partial` | donors cover only part; rest bought or expedited | donor part + purchase both arrive in time | transfers + cheapest feasible purchase for the rest |
| `buy` | normal vendor order | lead time ≤ `need_by` | need × (unit price + normal freight) |
| `expedite` | express vendor order | express days ≤ `need_by` | need × (unit price + express freight) |

Donors are depots with `spare > 0` whose lane is allowed by planner rules, sorted by transit days, then
₹ per unit, then most spare. Up to three donors are used.

**Decision rule:** drop options that are not feasible; pick the lowest cost (ties: earliest arrival).
If nothing is feasible the need is **at risk** and the fastest timed option is shown for escalation.
`Need.saving` is the cost difference to the next-best feasible option.

`Engine.needs()` evaluates every depot × part and sorts by stock-out day.

### Stage 4 — Weekly network plan (`ita/optimizer.py`)

Per-need recommendations look at one depot at a time, so two short depots can both "want" the same donor.
The weekly plan solves the whole network per part:

- **Receivers:** short depots whose best option is not `wait`, with their `need` and `need_by`.
- **Donors:** depots with `spare > 0`.
- **Edges:** donor → receiver only if transit ≤ `need_by` and the lane is allowed by planner rules.
  Gain per unit = unit price − freight per unit (+25 % of unit price for `priority` depots, ranking only).
- **Solver:** `_min_cost_flow` (successive shortest paths) maximises total gain, limited by each donor's
  spare and each receiver's need.
- **Handling fee:** after solving, any move whose freight + handling exceeds the purchase it avoids is
  banned and the flow is re-solved (up to 8 passes), so every move in the plan saves money.
- `greedy()` is a nearest-donor-first baseline, shown in the app to prove the optimiser's value.

Planted example: Goa and Bengaluru both need Batten 20W. Greedy gives Mumbai's stock to Goa and Bengaluru
gets nothing; the optimiser sends Delhi's stock to Goa and Mumbai's to Bengaluru, serving both.

### Stage 5 — Planner workflow (`app.py`, `app_pages/`)

| Page | What the planner does |
|---|---|
| **Overview** | Sees shortages, at-risk lines, avoided purchases, net savings, and the most urgent needs |
| **Review queue** | Filters shortages, compares arrival timing and costs, reads the explanation, and approves or overrides feasible recommendations; at-risk lines can only be recorded as escalations |
| **Weekly plan** | Reviews the optimised moves and the optimiser vs greedy comparison |
| **Planner rules** | Types constraints in plain English, checks the proposed rules, applies them, and sees the effect |
| **Ask the advisor** | Asks questions and what-ifs in chat; sees which engine tools were used |
| **Network** | Days-on-hand grid for all depots × parts; slow-moving stock flagged |
| **Activity** | Planted scenarios scored live; decision log with CSV download |

Approvals, overrides, and escalations are stored in the Streamlit session and downloadable as CSV.
Each log entry includes an internal fingerprint of the evaluation facts; a past decision is not shown
as current after its basis changes. Writing decisions back to Snowflake or raising transfer orders in
the ERP is a production step (see section 10).

---

## 6. The AI layer

The AI layer is mandatory for the hackathon and deliberately placed where language is the real problem.
Each feature has a **guardrail** and a **deterministic fallback**, so the app works with no API key and an AI
mistake cannot change a number.

### 6.1 Connection (`ita/ai/llm.py`)

`get_llm()` returns, in order: Azure OpenAI (if `AZURE_OPENAI_ENDPOINT` and `AZURE_OPENAI_API_KEY` are set),
OpenAI (if `OPENAI_API_KEY` is set), or `None` (offline). `ITA_LLM=offline` forces offline. All calls use
temperature 0. To use another provider, change only this file; the rest calls `LLM.chat(messages, tools,
json_mode)` and reads an OpenAI-style message.

### 6.2 AI feature 1 — Planner rules in plain English (`ita/ai/rules_agent.py`)

**Why AI:** constraints such as "Mumbai has a stock audit this week" or "keep Pune stock for the January
project" exist only in emails and people's heads. Turning free text into precise constraints is a language task.

**Flow:**
1. Planner text + the exact depot and part lists + the rule schema go to the LLM in JSON mode.
2. The LLM returns `{"rules": [...], "unmapped": [...]}`.
3. `rules.validate()` checks each rule: known type, real depot, real part, days 1–365.
4. The UI shows valid rules as checkboxes, invalid ones as "not usable", unmapped text as "not turned into a rule".
5. Only ticked rules are applied; the app shows how the plan and recommendations changed.

**The six rule types** (`ita/rules.py`):

| Type | Effect in the engine |
|---|---|
| `no_donate(depot, part?)` | depot's spare becomes 0 |
| `keep_min_days(depot, part?, days)` | depot gives only stock above `days` |
| `same_region_only(part?)` | lanes across regions are blocked |
| `max_transit_days(part?, days)` | lanes longer than `days` are blocked |
| `no_transfer(part)` | the part is never transferred |
| `priority(depot, part?)` | depot is served first in the weekly plan |

**Fallback:** `offline_parse()` recognises common phrasings with patterns (audit / keep … days / within N
days / same region / first / no transfers of). Anything else is reported as unmapped, never guessed.

### 6.3 AI feature 2 — Explanations with a number check (`ita/ai/explainer.py`)

**Why AI:** planners and approvers need a short, readable reason, written for the specific situation.

**Flow:**
1. `Engine.facts(need)` builds a JSON of every value the explanation may mention. The app supplies
   the euro formatter for monetary values. Dates appear as "6 Dec".
2. The LLM writes 2–3 sentences from those facts only.
3. `verify_numbers()` extracts every number from the text and checks it exists in the facts
   (small counts 0–3 are allowed).
4. Pass → show the AI text. Fail, error or no key → show `Engine.explain()` (template) with a note.

Explanations are cached per depot, part, thresholds and rules in the Streamlit session.

### 6.4 AI feature 3 — Ask the advisor (`ita/ai/assistant.py`)

**Why AI:** planners ask questions in their own words: "Which depots are short of battens?", "What if
safety stock is 10 days?", "What happens if Pune can't give LED drivers?"

**Tools** (all read or re-run the engine; none change data or approve anything):

| Tool | Returns |
|---|---|
| `list_needs(depot?, part?, limit?)` | short lines with recommendation, cost, saving |
| `get_recommendation(depot, part)` | the full facts for one need, or its status if not short |
| `weekly_plan(limit?)` | plan totals and top moves |
| `network_status(part)` | days on hand, status and spare per depot for one part |
| `what_if(safety_days?, target_days?, max_days?, handling_per_transfer?, extra_rules?)` | before/after short lines, plan moves, net saving, changed recommendations |

```mermaid
sequenceDiagram
    participant P as Planner
    participant A as Assistant (LLM)
    participant E as Engine tools
    P->>A: "What if Pune can't give LED drivers?"
    A->>E: what_if(extra_rules=[no_donate Pune, LED driver 40W])
    E-->>A: before/after numbers, changed recommendations
    A-->>P: answer quoting only those numbers
```

The loop allows up to 6 rounds of tool calls and keeps the last 8 chat messages as history. The UI shows
which tools were used for every answer. **Fallback:** without an LLM, `_offline()` answers depot + part
questions and "weekly plan" questions directly from the engine.

### 6.5 Why the core is not AI

Feasibility and cost are arithmetic; the network plan is an optimisation problem. A language model would
be slower, non-repeatable and hard to audit for these. Keeping them deterministic is what lets the AI layer
be trusted: it can only translate, explain and ask the engine.

---

## 7. Invariants (must never break)

1. Every number shown to a user comes from `ita/engine.py` or `ita/optimizer.py`.
2. A donor never gives below its maximum days or a `keep_min_days` rule.
3. A recommended option always arrives by the stock-out day, unless the need is marked at risk.
4. Every move in the weekly plan has positive net saving (purchase avoided − freight − handling).
5. Planner rules are validated against real depot and part names and applied only after the planner confirms them.
6. AI explanations that contain numbers not in the engine's facts are never shown.
7. The assistant cannot approve, execute or write anything.
8. Every approval or override is logged.
9. Only sample data is committed; credentials live in `.env`, never in code or config.

The tests in `tests/` cover these; run `pytest -q` after every change.

---

## 8. Tests and planted scenarios

| Scenario (sample data) | Expected | Test |
|---|---|---|
| Chennai · LED driver 40W; Pune holds 160 days | Transfer 81 from Pune, ₹2,958 | `test_planted_recommendations`, `test_chennai_numbers` |
| Hyderabad · Panel; donor spares only 120 | Part transfer + expedite | `test_planted_recommendations` |
| Guwahati · Downlight; spare only in Kochi (6 days) | Expedite | `test_planted_recommendations` |
| Lucknow · Batten; PO of 200 arrives day 3 | Wait | `test_planted_recommendations` |
| Indore · Driver 12W; 16 units, freight > saving | Buy | `test_planted_recommendations` |
| Jaipur · Floodlight; Delhi + Chandigarh | Split transfer | `test_planted_recommendations` |
| Street light 60W; no demand anywhere | Flag slow-moving | `test_slow_mover_flagged` |
| Goa and Bengaluru compete for Mumbai | Optimiser serves both; greedy fails | `test_optimiser_serves_competing_depots` |
| Planner rules change outcomes | Recommendation and plan change | `test_rule_changes_recommendation`, `test_no_donate_rule_removes_donor` |
| Invalid rules | Rejected | `test_validation_rejects_unknown_names` |
| Explanation with an invented number | Rejected | `test_number_check`, `test_explainer_keeps_good_text_and_rejects_invented_numbers` |
| Assistant tool calling | Calls `what_if`, answers from tool output | `test_assistant_calls_engine_tools` |

The planted scenarios are defined in `ita/sample_data.py` (`PLANTED`). Everything else in the sample data
is random background with a fixed seed.

---

## 9. How to extend (recipes)

**Add a rule type** (e.g. `max_units_per_transfer`)
1. Add a scenario to the spec. 2. Add the type to `RuleType`, `RULE_TYPES`, `RULES_SCHEMA_TEXT` and
`describe()` in `ita/rules.py`; extend `validate()`. 3. Apply it in `Engine.position` / `lane_allowed` and
`optimizer.py`. 4. Optionally add an offline pattern. 5. Add tests.

**Add an assistant tool**
1. Add a method on `Assistant` that only reads or re-runs the engine. 2. Describe it in `TOOLS`.
3. Register it in `Assistant.call`. 4. Add a fake-LLM test.

**Change a threshold or cost model** — change `config/settings.toml` or the formula in `Engine`, update the
spec scenario, run the tests (planted expectations may need re-checking).

**Switch to Snowflake** — section 5, stage 1.

**Change the LLM provider** — edit only `ita/ai/llm.py`.

---

## 10. Limitations and roadmap

| Today (hackathon) | Next |
|---|---|
| Average daily demand; fixed safety days | Demand variability (safety stock from demand spread), forecasts |
| Lanes from a region table in sample data | Real lane times and freight rates from logistics data |
| Decisions kept in the session and CSV | Write decisions to Snowflake; raise transfer orders in the ERP after approval |
| One plan date | Daily scheduled run; re-check open items until stock arrives |
| Sample data | Pilot on one region with read-only Snowflake views; compare with planners' real decisions |

---

## 11. Glossary

| Term | Meaning |
|---|---|
| DOH | Days on hand: usable stock ÷ average daily demand |
| Usable stock | On hand minus reserved |
| Short / excess | Below minimum days / above maximum days |
| Spare | Units a depot can give while staying at its maximum (or rule) days |
| Need, need-by | Units to reach target days; day the depot runs out |
| Donor / receiver | Depot giving / receiving stock in a transfer |
| Lane | A depot-to-depot route with transit days and ₹ per unit |
| Handling | Fixed ₹ per transfer shipment |
| At risk | No option arrives before stock-out |
| Planner rule | A structured constraint created from plain English and confirmed by a planner |

---

## 12. Quick start

```bash
python -m venv .venv && .venv\Scripts\activate      # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
pytest -q
streamlit run app.py
```

Copy `.env.example` to `.env` and add Azure OpenAI details to switch the AI layer from offline fallbacks to the LLM.
