"""Skill module — invoke a Claude Code skill."""

from order66.modules.base import RESULT_FORMAT, BaseModule


class SkillModule(BaseModule):
    name = "skill"
    default_target = "orchestrator"
    required_params = ("name",)

    def agent_instructions(self, step, params, resolver, resolved_vars):
        skill_name = resolver.resolve(params.get("name", ""))
        target = step.get("target", self.default_target)

        if target == "sub_agent":
            instr = f"Spawn an Agent to invoke skill /{skill_name}."
        else:
            instr = f"Invoke skill /{skill_name} directly."

        instr += self._format_vars(resolved_vars)
        instr += f" {RESULT_FORMAT}"
        return instr
