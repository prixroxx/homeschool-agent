"""Tinker: a helper agent for homeschooling parents, built from scratch.

Each part of the series "Production agents from scratch" on prashantupadhyay.com adds one piece.
Part 1 is the loop (tinker.agent.run); part 2 is the tool registry (tinker.tools.Registry).
"""
from tinker.agent.loop import Result, Step, run
from tinker.llm.base import Model, Reply, ToolCall
from tinker.tools.base import Tool
from tinker.tools.registry import Registry

__all__ = ["Model", "Registry", "Reply", "Result", "Step", "Tool", "ToolCall", "run"]
