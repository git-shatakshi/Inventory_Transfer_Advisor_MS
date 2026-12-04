# Hackathon submission and demo

## Before presenting

- Create a fresh virtual environment, install `requirements.txt`, run `pytest -q`, then start `streamlit run app.py`.
- Confirm the overview shows the CSV source and the intended fixed plan date in `config/settings.toml` (currently 1 December 2026). The supplied CSVs contain generated sample data, not live inventory.
- Confirm the AI status in the sidebar. For a dependable offline demonstration, set `ITA_LLM=offline` before starting the app. Connected AI requires a configured provider and network access; check it separately before presenting.
- Use default thresholds and no planner rules for the planted examples. Keep credentials out of the submission.

## Suggested walkthrough

1. On **Overview**, explain that the advisor identifies shortages and compares transfer, buy, expedite and wait. Point out the planning date, at-risk count and sample-data source.
2. Open **Review queue**, filter to Chennai and select LED driver 40W. Explain the suggested action and timing; compare the other options. An at-risk line must be escalated. Recording a decision is optional for the demonstration.
3. Open **Weekly plan**. Explain that individual recommendations consider shortages separately, whereas the weekly plan shares stock across the network. Show the transfer table and nearest-first comparison.
4. Open **Ask the advisor**. In offline mode ask `Chennai LED driver 40W` or `weekly plan`. With connected AI, try `What if safety stock is 10 days?`; show the engine lookups. In **Planner rules**, show a proposed constraint and that the planner must confirm it before it applies.
5. Open **Activity** to show the session decision log and CSV download. Explain that this prototype does not send messages, raise orders, or persist decisions beyond the session.

Numbers may change when data, thresholds, rules, or planning date change. The sample examples are illustrative; do not present estimated time savings as measured results.

## First-time review

Ask a planner or new reviewer to find the most urgent shortage, explain the recommended action, identify an escalation, compare it with the weekly plan, and locate the decision export. Record where they hesitate and test the layout at a narrow mobile viewport and with keyboard navigation. This review has not yet been performed.

## Measuring impact

Use the same representative set of shortages and the same data snapshot for the existing manual workflow and the advisor. Record participant, date, number of lines, start and end times, exclusions, errors or rework, and how decisions were verified. Have planners perform both methods with a counterbalanced order where practical. Report observed times and sample size, and distinguish triage time from execution or approval time. Do not infer operational savings from demo data alone.

| Participant / date | Lines | Manual minutes | Advisor minutes | Rework / notes |
|---|---:|---:|---:|---|
| Pending pilot | — | — | — | — |

## Production readiness review

Discuss and record an owner, evidence and acceptance criteria for each item with the relevant teams:

| Area | Questions to resolve |
|---|---|
| Data quality | Are stock, reservations, demand, purchase orders, lanes and prices complete, current and reconciled? How are missing and stale values handled? |
| Access | Who may view data, change rules and approve decisions? How will identity, least privilege and secrets be managed? |
| Persistence | Where will decisions and rules be stored, and how will concurrent planners and recovery be handled? |
| Audit | Can each decision be reconstructed from input data, plan date, settings, rules, user identity and engine version? What retention is required? |
| ERP integration | Who owns order creation, approval, retries, duplicate prevention, reconciliation and failure handling? |
| Operations | Who monitors data freshness, model availability, cost and failed runs? What is the rollback and support process? |
| Pilot | Which region, planners and success criteria will validate recommendations against actual decisions? |

These are planning questions, not completed production controls. The current prototype uses session-only decisions and does not integrate with an ERP.
