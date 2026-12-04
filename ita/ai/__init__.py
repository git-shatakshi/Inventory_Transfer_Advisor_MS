"""AI layer: three features, each with a deterministic fallback.

1. rules_agent  - plain-English planner rules -> validated structured rules (human confirms)
2. explainer    - recommendation explanations, every number checked against the engine
3. assistant    - "Ask the advisor": a tool-calling agent; numbers come only from engine tools
"""
from .llm import LLM, get_llm

__all__ = ["LLM", "get_llm"]
