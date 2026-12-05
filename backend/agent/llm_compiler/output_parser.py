import re
from collections.abc import Sequence

from langchain_core.output_parsers import BaseTransformOutputParser
from langchain_core.tools import BaseTool

from agent.llm_compiler.contracts import PlanTask

_ACTION = re.compile(r"^(\d+)\.\s*(\w+)\((.*)\)\s*$")
_REFERENCE = re.compile(r"\$(?:\{(\d+)\}|(\d+))")
END_OF_PLAN = "<END_OF_PLAN>"


class LLMCompilerPlanParser(BaseTransformOutputParser[list[PlanTask]]):
    """Parse and validate a numbered, dependency-ordered tool plan."""

    def __init__(self, tools: Sequence[BaseTool] = ()) -> None:
        super().__init__()
        self._tool_map = {tool.name: tool for tool in tools}
        if len(self._tool_map) != len(tools):
            raise ValueError("Tool names must be unique.")

    def parse(self, text: str) -> list[PlanTask]:
        tasks: list[PlanTask] = []
        seen: set[int] = set()
        thought: str | None = None
        joined = False
        ended = False
        last_id = 0
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            if ended:
                raise ValueError("Unexpected content after the end of the plan.")
            if line == END_OF_PLAN:
                if not joined:
                    raise ValueError("Plan must end with join() before the end marker.")
                ended = True
                continue
            if line.startswith("Thought:") and not joined:
                thought = line.removeprefix("Thought:").strip() or None
                continue
            match = _ACTION.fullmatch(line)
            if not match or joined:
                raise ValueError(f"Invalid plan line: {line!r}")
            idx, tool_name, args = match.groups()
            task_id = int(idx)
            if task_id <= last_id:
                raise ValueError("Task IDs must be unique and strictly increasing.")
            dependencies = list(dict.fromkeys(
                int(first or second) for first, second in _REFERENCE.findall(args)
            ))
            if any(dependency not in seen for dependency in dependencies):
                raise ValueError(f"Task {task_id} references an unknown or later task.")
            last_id = task_id
            if tool_name == "join":
                joined = True
                continue
            tool = self._tool_map.get(tool_name)
            if tool is None:
                raise ValueError(f"Unknown tool: {tool_name}")
            tasks.append(PlanTask(
                idx=task_id, tool=tool, args=args, dependencies=dependencies, thought=thought,
            ))
            seen.add(task_id)
            thought = None
        if not ended:
            raise ValueError("Plan is missing join() or <END_OF_PLAN>.")
        return tasks
