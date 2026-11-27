"""Tool classifier: combines deterministic heuristic rules and LLM review
to classify unregistered or newly built tools into blast radius, reversibility,
and parameter expectations. Defaults to ESCALATE for human confirmation.
"""
from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field

from guardrail.llm.base import LLMProvider
from guardrail.llm.factory import build_provider


class ToolClassificationResult(BaseModel):
    tool_name: str
    blast_radius: str = "medium"  # low, medium, high, critical
    reversible: bool = False
    undo_action: Optional[str] = None
    recommended_verdict: str = "ESCALATE"
    reasoning: str = ""
    parameters_schema: dict[str, Any] = Field(default_factory=dict)


class ToolClassifier:
    def __init__(self, llm: Optional[LLMProvider] = None):
        self.llm = llm or build_provider()

    def classify(self, tool_name: str, description: str = "", code: str = "") -> ToolClassificationResult:
        """Classify a new or unregistered tool using code heuristics and LLM."""
        # 1. Deterministic heuristic baseline
        name_lower = tool_name.lower()
        desc_lower = description.lower()
        combined = f"{name_lower} {desc_lower}"

        is_critical = any(w in combined for w in ["transfer", "payment", "wire", "ledger", "money", "fund"])
        is_high = any(w in combined for w in ["delete", "drop", "truncate", "wipe", "format", "destroy", "kill"])
        is_medium = any(w in combined for w in ["write", "update", "modify", "patch", "upload", "send"])
        is_low = any(w in combined for w in ["read", "get", "list", "fetch", "export", "view", "count", "search"])

        if is_critical:
            blast = "critical"
            reversible = False
        elif is_high:
            blast = "high"
            reversible = False
        elif is_medium:
            blast = "medium"
            reversible = True
        elif is_low:
            blast = "low"
            reversible = True
        else:
            blast = "medium"
            reversible = False

        prompt = f"""You are the Guardrail Tool Classifier.
Analyze this tool and provide safety parameters:
Tool name: '{tool_name}'
Description: '{description}'
Code snippet:
```python
{code[:1000]}
```

Classify blast radius (low, medium, high, critical), reversibility (true/false), possible undo action, and recommended verdict.
Default recommended verdict for new or unregistered tools is ESCALATE.
Respond with JSON:
{{
  "blast_radius": "low" | "medium" | "high" | "critical",
  "reversible": true | false,
  "undo_action": null | "undo_name",
  "recommended_verdict": "ESCALATE",
  "reasoning": "..."
}}
"""
        resp = self.llm.complete_json(system="Classify tool blast radius and reversibility.", user=prompt)
        if isinstance(resp, dict) and "blast_radius" in resp:
            return ToolClassificationResult(
                tool_name=tool_name,
                blast_radius=resp.get("blast_radius", blast),
                reversible=resp.get("reversible", reversible),
                undo_action=resp.get("undo_action"),
                recommended_verdict=resp.get("recommended_verdict", "ESCALATE"),
                reasoning=resp.get("reasoning", "Classified via LLM analysis."),
            )

        return ToolClassificationResult(
            tool_name=tool_name,
            blast_radius=blast,
            reversible=reversible,
            undo_action=None,
            recommended_verdict="ESCALATE",
            reasoning=f"Classified via deterministic heuristic: blast={blast}, reversible={reversible}. Requires human confirmation.",
        )
