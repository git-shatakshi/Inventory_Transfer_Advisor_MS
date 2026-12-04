# Inventory Transfer Advisor

## Purpose
Prevent buying stock that already exists elsewhere in the depot network. For every short depot and
part, recommend transfer, buy, expedite or wait; weekly, propose one network transfer plan. Planners
approve every action. All numbers are computed by deterministic code; the AI layer explains,
translates planner rules and answers questions.

## Requirements

### Requirement: Days on hand and status
The system SHALL compute days on hand as (on hand − reserved) ÷ average daily demand, and SHALL
classify each depot and part as short (below supplier lead time + safety days), healthy, excess
(above maximum days) or no demand.

#### Scenario: Short depot
- GIVEN Chennai holds 12 usable LED driver 40W with demand 2.05 per day and lead time 14 days
- WHEN safety days are 7
- THEN Chennai is short (5.9 days < 21) and needs 81 units to reach 45 days

### Requirement: Feasible first, then cheapest
The system SHALL drop any option that arrives after the stock-out date and SHALL recommend the
cheapest remaining option. If none arrives in time it SHALL mark the need at risk and show the fastest.

#### Scenario: Transfer beats expediting
- GIVEN Pune has 119 spare LED driver 40W, 3 days from Chennai
- WHEN Chennai needs 81 by day 5 and buying takes 14 days
- THEN the advisor recommends transferring 81 from Pune and the interface displays the cost as €2,958

#### Scenario: Wait for an open PO
- GIVEN Lucknow has an open PO of 200 Batten 20W arriving on day 3
- WHEN Lucknow runs out on day 5
- THEN the advisor recommends waiting

#### Scenario: Small quantity
- GIVEN Indore needs 16 Driver 12W and a transfer costs more than buying
- THEN the advisor recommends buying

### Requirement: Donors keep their own stock
A donor SHALL give only units above its maximum days (or above a planner's keep-minimum rule).

### Requirement: Network plan
The weekly plan SHALL maximise purchases avoided minus freight across all depots, SHALL include only
moves that arrive before the receiver's stock-out, and SHALL drop moves whose freight and handling
exceed the purchase they avoid.

The interface SHALL explain that individual recommendations evaluate shortages separately, while
the weekly plan allocates shared stock across the network, so sources or quantities can differ.

#### Scenario: Competing receivers
- GIVEN Goa (runs out day 3) and Bengaluru (day 4) both need Batten 20W, Mumbai can reach both and Delhi only Goa
- THEN the plan serves Goa from Delhi and Bengaluru from Mumbai

### Requirement: Deterministic summary metrics
Shortage and at-risk counts SHALL be computed by the inventory engine, and transfer totals SHALL be
computed by the optimiser. The Streamlit UI SHALL display these results without recomputing quantities
or monetary totals.

### Requirement: Planner rules from plain English (AI)
The system SHALL convert planner text into rules of six types only (no_donate, keep_min_days,
same_region_only, max_transit_days, no_transfer, priority), SHALL reject unknown depots or parts,
SHALL list text it cannot map, and SHALL apply a rule only after the planner confirms it.

### Requirement: Explanations (AI)
Explanations SHALL use only the engine's facts. Any explanation containing a number not present in
those facts SHALL be replaced by the template explanation.

### Requirement: Ask the advisor (AI)
The assistant SHALL obtain every number from engine tools, SHALL run what-ifs by re-running the
engine, and SHALL NOT approve or execute any action.

### Requirement: Human approval
No transfer, purchase or message SHALL happen without a planner's approval, and every approval or
override SHALL be logged.

Needs with no feasible option SHALL be presented as at risk and SHALL require escalation rather
than being recorded as a normal approval.

Recorded decisions SHALL be associated with the evaluation basis that produced them. A decision
from an earlier evaluation SHALL NOT be shown as the current decision after its thresholds, planner
rules, or recommendation facts change.

The review queue SHALL identify decisions recorded for the current evaluation and present the
recommended action, its explanation, and the applicable decision controls before detailed option
comparisons. An at-risk need SHALL instead present its escalation candidate and escalation control.

#### Scenario: At-risk need is escalated
- GIVEN every option for a short depot arrives after its stock-out date
- WHEN the planner reviews the need
- THEN the fastest option is shown as an escalation candidate and is not presented as a normal approval

#### Scenario: Evaluation changes after a decision
- GIVEN a planner records a decision for a depot and part
- WHEN the thresholds, planner rules, or recommendation facts change
- THEN the earlier decision remains in the activity log but is not shown as the current decision
