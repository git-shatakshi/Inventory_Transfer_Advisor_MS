# Copilot instructions: Inventory Transfer Advisor

- The spec is `openspec/specs/inventory-advisor/spec.md`. Change the spec first, then the code, then the tests.
- Numbers are computed only in `ita/engine.py` and `ita/optimizer.py`. Never let the AI layer calculate,
  round or invent a number; it reads `Engine.facts()` or calls engine tools.
- Every AI feature must keep a deterministic fallback and a guardrail (validation, number check, tools only).
- Thresholds live in `config/settings.toml`; do not hard-code them.
- Use only sample data in `data/`. Never commit real company data or credentials.
- Run `pytest -q` after every change; all planted scenarios must still pass.
