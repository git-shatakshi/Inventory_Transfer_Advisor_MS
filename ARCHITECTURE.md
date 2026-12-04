# Inventory Transfer Advisor architecture

The [Inventory Advisor OpenSpec](openspec/specs/inventory-advisor/spec.md) defines the behavior shown here. The diagram follows the current Streamlit implementation from inventory inputs to the planner's decision record.

```mermaid
flowchart TB
    source["Sample CSVs or configured Snowflake views"]
    settings["Plan date and planning thresholds"]
    loader["Data loaders<br/>Normalize input to a Network"]
    source --> loader
    settings -->|Plan date| loader

    subgraph core["Deterministic planning"]
        position["Stock position<br/>Days on hand, status, and donor spare"]
        evaluate["Individual recommendation<br/>Filter by arrival, then choose lowest cost<br/>If none qualify, flag at risk and show fastest"]
        optimise["Weekly transfer optimiser<br/>Allocate shared donor stock across shortages<br/>Check arrival and freight plus handling"]
        summary["Shortage counts and weekly plan totals"]
        position --> evaluate
        position -->|Donor capacity| optimise
        evaluate -->|Receiver needs and deadlines| optimise
        evaluate -->|Short and at-risk counts| summary
        optimise -->|Transfer and financial totals| summary
    end

    loader --> position
    settings -->|Safety and excess thresholds| position
    settings -->|Target coverage and handling cost| evaluate
    settings -->|Handling cost| optimise

    subgraph ai["AI assistance with offline fallbacks"]
        interpret["Rules interpreter<br/>Six supported types, validation, unmapped text"]
        explain["Recommendation explainer<br/>Number check with template fallback"]
        ask["Advisor chat<br/>Read-only tools and isolated what-if runs"]
    end

    subgraph ui["Streamlit planner workspace"]
        rules["Planner rules<br/>Enter text and confirm checked rules"]
        review["Review queue<br/>Review the recommendation and explanation<br/>Approve or override a feasible option"]
        escalate["Record escalation<br/>For at-risk shortages"]
        overview["Overview and Network"]
        weekly["Weekly plan<br/>Moves, totals, and greedy comparison"]
        chat["Ask the advisor"]
        log[("Session decision log<br/>Plan date, thresholds, rules, and facts<br/>identify the evaluation via a fingerprint")]
        activity["Activity and CSV export"]
    end

    rules -->|Planner instruction| interpret
    interpret -->|Validated proposals| rules
    rules -->|Confirmed stock rules| position
    rules -->|Confirmed lane rules| evaluate
    rules -->|Confirmed lane and priority rules| optimise

    evaluate -->|Recommendation and options| review
    evaluate -->|Facts| explain
    explain -->|Checked or template explanation| review
    position -->|Stock status| overview
    summary --> overview
    summary --> weekly
    optimise -->|Network allocation| weekly
    chat -->|Question| ask
    ask <-->|Engine queries and facts| evaluate
    ask <-->|Plan queries and totals| optimise
    ask -->|Answer and tool trace| chat

    review -->|At risk| escalate
    review -->|Planner approval or override| log
    escalate -->|Planner escalation| log
    log -->|Current evaluation only| review
    log -->|Session history| activity
```

## OpenSpec traceability

| Requirement | Where it is implemented | What a reviewer can check |
| --- | --- | --- |
| [Days on hand and status](openspec/specs/inventory-advisor/spec.md#requirement-days-on-hand-and-status) | `Engine.position` in [engine.py](ita/engine.py) | Network shows days on hand and status. Chennai has 5.9 days of LED driver 40W cover and needs 81 units to reach its target. |
| [Feasible first, then cheapest](openspec/specs/inventory-advisor/spec.md#requirement-feasible-first-then-cheapest) | `Engine.evaluate` in [engine.py](ita/engine.py) | The Review queue recommends Pune → Chennai for 81 units at €2,958 on the default sample data. Compare the other options against the stock-out date. |
| [Donors keep their own stock](openspec/specs/inventory-advisor/spec.md#requirement-donors-keep-their-own-stock) | `Engine.position` in [engine.py](ita/engine.py) | Transfer capacity comes from usable stock above the maximum coverage or a higher planner minimum. The weekly optimiser uses the same spare stock calculation. |
| [Network plan](openspec/specs/inventory-advisor/spec.md#requirement-network-plan) | [optimizer.py](ita/optimizer.py), [Weekly plan](app_pages/weekly_plan.py) | The sample plan uses Delhi for Goa and Mumbai for Bengaluru. The page explains why the shared allocation can differ from the individual recommendation. |
| [Deterministic summary metrics](openspec/specs/inventory-advisor/spec.md#requirement-deterministic-summary-metrics) | `Engine.summary`, `optimizer.summarize`, and `build_context` in [ui.py](ita/ui.py) | Overview and Weekly plan display the counts and totals calculated by the engine and optimiser. |
| [Planner rules from plain English](openspec/specs/inventory-advisor/spec.md#requirement-planner-rules-from-plain-english-ai) | [rules_agent.py](ita/ai/rules_agent.py), [rules.py](ita/rules.py), [Planner rules](app_pages/planner_rules.py) | Interpret a depot audit instruction, review the proposed restriction, and apply it through the confirmation control. |
| [Explanations](openspec/specs/inventory-advisor/spec.md#requirement-explanations-ai) | `Engine.facts` and [explainer.py](ita/ai/explainer.py) | Review displays an explanation and its source. The fake-model test exercises the template fallback when a number fails validation. |
| [Ask the advisor](openspec/specs/inventory-advisor/spec.md#requirement-ask-the-advisor-ai) | [assistant.py](ita/ai/assistant.py), [Ask the advisor](app_pages/advisor.py) | A weekly plan question shows engine lookups. The connected chat runs what-ifs on a separate engine instance with the proposed settings or constraints. |
| [Human approval](openspec/specs/inventory-advisor/spec.md#requirement-human-approval) | [Review queue](app_pages/review_queue.py), [ui.py](ita/ui.py), [Activity](app_pages/activity.py) | Review puts the recommendation, explanation, and decision controls above option details. At-risk lines expose escalation. Activity retains the decision when a changed evaluation clears its current status in Review. |

The current prototype records planner decisions in the Streamlit session and exports them as CSV. Order creation, outbound messaging, and durable decision storage are outside the current implementation.

## Spec and implementation differences

- The explanations requirement calls for template fallback on any unsupported number. The implementation permits the integers 0 through 3 even when absent from the supplied facts. [Number check](ita/ai/explainer.py)
- The advisor requirement calls for every number in an answer to come from engine tools. Connected chat instructs the model to use tool results and exposes the tool trace. The final reply has no independent numeric check. [Advisor tool loop](ita/ai/assistant.py)
