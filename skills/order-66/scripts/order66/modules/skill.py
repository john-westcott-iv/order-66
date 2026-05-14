"""Skill module — invoke a Claude Code skill."""

from order66.modules.base import BaseModule


class SkillModule(BaseModule):
    name = "skill"
    default_target = "orchestrator"
    required_params = ("name",)

    def build_instruction(self, step, params, resolver, resolved_vars):
        instruction = {"skill": resolver.resolve(params.get("name", ""))}
        if resolved_vars:
            instruction["vars"] = resolved_vars
        return instruction
