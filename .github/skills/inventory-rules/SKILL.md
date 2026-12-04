---
name: inventory-rules
description: Terms and rules of the Inventory Transfer Advisor (days on hand, short/excess, transfer/buy/expedite/wait). Load when changing engine logic, tests or the spec.
---

# Inventory rules

## Terms
- **Usable stock** = on hand − reserved.
- **Days on hand (DOH)** = usable ÷ average daily demand. No demand → status "none".
- **Minimum days** = supplier lead time + safety days. Below it → short.
- **Maximum days** (default 90). Above it → excess; spare = usable − maximum days × demand.
- **Need** = target days × demand − usable (rounded up). **Need-by** = day the stock runs out.

## Decision order
1. Drop options arriving after need-by.
2. Cheapest remaining option wins: wait (₹0) < transfer (freight + handling) < buy < expedite, usually.
3. None in time → at risk; show the fastest and escalate.

## Checklist for any change
- Does a donor still keep at least its maximum days (or keep-minimum rule)?
- Are freight and the ₹ handling fee both counted?
- Do all planted scenarios in `tests/test_advisor.py` still pass?
- Is the change written in the spec?
