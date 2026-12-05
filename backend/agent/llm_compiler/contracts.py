from typing import Any, Literal, NotRequired, TypedDict
from langchain_core.tools import BaseTool


class PlanTask(TypedDict):
    idx: int
    tool: BaseTool
    args: str
    dependencies: list[int]
    thought: str | None


class TaskResult(TypedDict):
    idx: int
    tool_name: str
    args: str
    status: Literal["succeeded", "failed", "skipped"]
    value: Any | None
    error_type: str | None
    error_message: str | None
    plan_round: NotRequired[int]

class State(TypedDict, total=False):
    query: str
    observations: list[TaskResult]
    thought: str | None
    action: Literal['final', 'replan']
    feedback: str | None
    history: list[dict[str, str]]
    iterations: int