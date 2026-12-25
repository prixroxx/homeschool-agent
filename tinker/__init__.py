"""Tinker: a helper agent for homeschooling parents, built from scratch.

Each part of the series "Production agents from scratch" on prashantupadhyay.com adds one piece.
Part 1 is the loop: tinker.agent.run.
"""
from tinker.agent.loop import Result, Step, run
from tinker.llm.base import Model, Reply, ToolCall
from tinker.tools.base import Tool

__all__ = ["Model", "Reply", "Result", "Step", "Tool", "ToolCall", "run"]
