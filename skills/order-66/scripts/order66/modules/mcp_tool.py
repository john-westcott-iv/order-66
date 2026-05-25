"""MCP tool module — call MCP tools via the orchestrator."""

from order66.modules.base import RESULT_FORMAT, BaseModule


class McpToolModule(BaseModule):
    name = "mcp_tool"
    default_target = "orchestrator"
    required_params = ("server", "tool")

    def agent_instructions(self, step, params, resolver, resolved_vars):
        server = resolver.resolve(params["server"])
        tool = resolver.resolve(params["tool"])
        args = params.get("args", {})
        resolved_args = {k: resolver.resolve(str(v)) for k, v in args.items()} if args else {}
        tool_name = f"mcp__{server}__{tool}"
        args_str = ", ".join(f'{k}="{v}"' for k, v in resolved_args.items())
        instruction = f"Call MCP tool {tool_name}({args_str}). Return the tool's output as your result."
        instruction += " If the tool is not found or errors, return a failure status."
        response = params.get("response")
        if response:
            instruction += self._build_response_appendix(response)
        instruction += f"\n{RESULT_FORMAT}"
        return instruction
