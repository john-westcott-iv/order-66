"""Order 66 pipeline modules.

Each module handles its own instruction building and internal execution.
Add new modules by subclassing BaseModule and calling register_module().
"""

from order66.modules.allow_restart import AllowRestartModule
from order66.modules.base import BaseModule
from order66.modules.bash import BashModule
from order66.modules.evaluate import EvaluateModule
from order66.modules.mcp_tool import McpToolModule
from order66.modules.message import MessageModule
from order66.modules.negotiations import NegotiationsModule
from order66.modules.prompt_user import PromptUserModule
from order66.modules.skill import SkillModule

MODULE_REGISTRY: dict[str, BaseModule] = {}


def register_module(module: BaseModule) -> None:
    """Register a module instance in the global registry."""
    MODULE_REGISTRY[module.name] = module


def _register_defaults():
    for cls in [SkillModule, BashModule, EvaluateModule, PromptUserModule, MessageModule, AllowRestartModule, McpToolModule, NegotiationsModule]:
        register_module(cls())


_register_defaults()

MODULE_KEYS = set(MODULE_REGISTRY.keys())

__all__ = [
    "BaseModule",
    "MODULE_KEYS",
    "MODULE_REGISTRY",
    "register_module",
]
