"""Evaluate module — ask the LLM to reason and return structured JSON."""

from order66.modules.base import BaseModule


class EvaluateModule(BaseModule):
    name = "evaluate"
    default_target = "orchestrator"
    required_params = ("prompt",)

    def build_instruction(self, step, params, resolver, resolved_vars):
        prompt = resolver.resolve(params.get("prompt", ""))
        response_schema = params.get("response")
        if response_schema:
            prompt += self._build_response_appendix(response_schema)
        return {"prompt": prompt}
