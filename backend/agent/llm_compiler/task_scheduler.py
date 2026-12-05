from typing import Any, Callable, Literal, Optional
import ast
import re
from agent.llm_compiler.contracts import PlanTask, TaskResult
import logging
import asyncio
import json
from langchain_core.runnables import Runnable, RunnableConfig
from langchain_core.messages import ToolMessage

logger = logging.getLogger(__name__)

_TASK_REFERENCE_PATTERN = re.compile(r"\$\{?(\d+)\}?")
_TASK_REFERENCE_PREFIX = "__llm_compiler_task_"
_TASK_REFERENCE_TOKEN_PATTERN = re.compile(
    rf"{_TASK_REFERENCE_PREFIX}(\d+)__"
)
_JSON_REFERENCE_PREFIX = "__llm_compiler_json_task_"

def _parse_tool_kwargs(
    raw_args: str,
    results: dict[int, TaskResult],
) -> dict[str, Any]:
    """Convert LLM-Compiler ``name=value`` arguments into tool keyword arguments."""
    normalized_args = _TASK_REFERENCE_PATTERN.sub(
        lambda match: f"{_TASK_REFERENCE_PREFIX}{match.group(1)}__",
        raw_args,
    )
    try:
        expression = ast.parse(f"_tool({normalized_args})", mode="eval").body
    except SyntaxError as error:
        raise ValueError(f"Unable to parse tool arguments {raw_args!r}.") from error

    if not isinstance(expression, ast.Call):
        raise ValueError(f"Unable to parse tool arguments {raw_args!r}.")
    if expression.args:
        raise ValueError("Tool calls must use named arguments, not positional arguments.")
    if any(keyword.arg is None for keyword in expression.keywords):
        raise ValueError("Tool calls cannot use **kwargs expansion.")
    if len({keyword.arg for keyword in expression.keywords}) != len(expression.keywords):
        raise ValueError("Tool calls cannot repeat a named argument.")

    return {
        keyword.arg: _resolve_ast_value(keyword.value, results)
        for keyword in expression.keywords
    }

def _resolve_ast_value(node: ast.expr, results: dict[int, TaskResult]) -> Any:
    if isinstance(node, ast.Constant):
        return _resolve_embedded_references(node.value, results)
    if isinstance(node, ast.UnaryOp):
        try:
            return ast.literal_eval(node)
        except ValueError as error:
            raise ValueError(f"Tool argument value is not a supported literal: {ast.unparse(node)!r}.") from error
    if isinstance(node, ast.Name):
        if node.id == "true":
            return True
        if node.id == "false":
            return False
        if node.id == "null":
            return None
        return _resolve_reference_token(node.id, results)
    if isinstance(node, ast.List):
        return [_resolve_ast_value(item, results) for item in node.elts]
    if isinstance(node, ast.Tuple):
        return tuple(_resolve_ast_value(item, results) for item in node.elts)
    if isinstance(node, ast.Dict):
        if any(key is None for key in node.keys):
            raise ValueError("Tool argument dictionaries cannot use ** expansion.")
        return {
            _resolve_ast_value(key, results): _resolve_ast_value(value, results)
            for key, value in zip(node.keys, node.values, strict=True)
            if key is not None
        }
    raise ValueError(f"Tool argument value is not a supported literal: {ast.unparse(node)!r}.")

def _resolve_embedded_references(value: Any, results: dict[int, TaskResult]) -> Any:
    if not isinstance(value, str):
        return value

    match = _TASK_REFERENCE_TOKEN_PATTERN.fullmatch(value)
    if match:
        return _resolve_reference_token(value, results)

    if value.lstrip().startswith(("{", "[")) and _TASK_REFERENCE_TOKEN_PATTERN.search(value):
        resolved_json = _resolve_json_references(value, results)
        if resolved_json is not None:
            return resolved_json

    return _TASK_REFERENCE_TOKEN_PATTERN.sub(
        lambda reference: _serialize_reference(
            _resolve_reference_token(reference.group(0), results)
        ),
        value,
    )


def _resolve_json_references(value: str, results: dict[int, TaskResult]) -> str | None:
    parts: list[str] = []
    in_string = False
    escaped = False
    position = 0
    while position < len(value):
        char = value[position]
        if in_string:
            parts.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            position += 1
        elif char == '"':
            in_string = True
            parts.append(char)
            position += 1
        else:
            match = _TASK_REFERENCE_TOKEN_PATTERN.match(value, position)
            if match:
                parts.append(json.dumps(f"{_JSON_REFERENCE_PREFIX}{match.group(1)}__"))
                position = match.end()
            else:
                parts.append(char)
                position += 1
    try:
        template = json.loads("".join(parts))
    except json.JSONDecodeError:
        return None

    def resolve(item: Any) -> Any:
        if isinstance(item, str):
            if item.startswith(_JSON_REFERENCE_PREFIX) and item.endswith("__"):
                number = item[len(_JSON_REFERENCE_PREFIX):-2]
                if number.isdigit():
                    result = _resolve_reference_token(f"{_TASK_REFERENCE_PREFIX}{number}__", results)
                    if isinstance(result, str):
                        try:
                            return json.loads(result)
                        except json.JSONDecodeError:
                            pass
                    return result
            return _TASK_REFERENCE_TOKEN_PATTERN.sub(
                lambda ref: _serialize_reference(_resolve_reference_token(ref.group(0), results)), item
            )
        if isinstance(item, list):
            return [resolve(element) for element in item]
        if isinstance(item, dict):
            return {key: resolve(element) for key, element in item.items()}
        return item

    return json.dumps(resolve(template), ensure_ascii=False)

def _serialize_reference(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)

def _resolve_reference_token(token: str, results: dict[int, TaskResult]) -> Any:
    match = _TASK_REFERENCE_TOKEN_PATTERN.fullmatch(token)
    if not match:
        raise ValueError(f"Invalid task reference token {token!r}.")

    task_id = int(match.group(1))
    try:
        result = results[task_id]
    except KeyError as error:
        raise ValueError(f"Task reference ${task_id} has no result.") from error
    if result["status"] != "succeeded":
        raise ValueError(f"Task reference ${task_id} did not succeed.")
    return result["value"]

class TaskScheduler(Runnable[list[PlanTask], list[TaskResult]]):
    def __init__(self, max_concurrency: int = 3) -> None:
        if max_concurrency < 1:
            raise ValueError("max_concurrency must be at least 1.")
        self.max_concurrency = max_concurrency
    
    def _resolve_args(self, raw_args: str, results: dict[int, TaskResult]) -> dict[str, Any]:
        return _parse_tool_kwargs(raw_args, results)

    def invoke(
        self, 
        input: list[PlanTask],
        config: Optional[RunnableConfig] = None,
        **kwargs,
        ) -> list[TaskResult]:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.ainvoke(input, config, **kwargs))
        raise RuntimeError("Use ainvoke when an event loop is already running.")

    async def schedule_tasks(
        self,
        tasks: list[PlanTask],
        on_event: Callable[[dict[str, Any]], None] | None = None,
        config: Optional[RunnableConfig] = None,
    ) -> dict[int, TaskResult]:
        if len({task["idx"] for task in tasks}) != len(tasks):
            raise ValueError("Plan contains duplicate task IDs.")
        remaining = {task["idx"]: task for task in tasks}
        results: dict[int, TaskResult] = {}

        def result_for(task: PlanTask, status: Literal["succeeded", "failed", "skipped"], value: Any = None,
                       error_type: str | None = None, error_message: str | None = None) -> TaskResult:
            return TaskResult(
                idx=task["idx"], tool_name=task["tool"].name, args=task["args"],
                status=status, value=value, error_type=error_type, error_message=error_message,
            )

        async def execute(task: PlanTask) -> TaskResult:
            if on_event:
                on_event({"type": "tool_call", "tool_name": task["tool"].name, "status": "started"})
            try:
                resolved_args = self._resolve_args(task["args"], results)
                if config is None:
                    value = await task["tool"].ainvoke(resolved_args)
                else:
                    value = await task["tool"].ainvoke(resolved_args, config=config)
                if isinstance(value, Exception):
                    raise value
                if value is None:
                    raise ValueError("Tool returned no result.")
                if isinstance(value, ToolMessage):
                    if value.status == "error":
                        raise ValueError(str(value.content))
                    value = value.content
                if isinstance(value, str):
                    try:
                        payload = json.loads(value)
                    except json.JSONDecodeError:
                        payload = None
                else:
                    payload = value
                if isinstance(payload, dict) and payload.get("status") == "error":
                    raise ValueError(str(payload.get("message") or payload.get("error") or "Tool returned an error."))
                return result_for(task, "succeeded", value=value)
            except Exception as error:
                logger.warning("Compiler tool %s failed: %s", task["tool"].name, error)
                return result_for(task, "failed", error_type=type(error).__name__, error_message=str(error))
            finally:
                if on_event:
                    on_event({"type": "tool_call", "tool_name": task["tool"].name, "status": "completed"})

        running: dict[asyncio.Task[TaskResult], PlanTask] = {}
        try:
            while remaining or running:
                running_ids = {task["idx"] for task in running.values()}
                for idx, task in list(remaining.items()):
                    failed = any(dep in results and results[dep]["status"] != "succeeded" for dep in task["dependencies"])
                    missing = any(
                        dep not in remaining and dep not in running_ids and dep not in results
                        for dep in task["dependencies"]
                    )
                    if failed or missing:
                        reason = "A dependency did not succeed." if failed else "A dependency is missing from the plan."
                        results[idx] = result_for(task, "skipped", error_type="DependencyFailed", error_message=reason)
                        del remaining[idx]

                for idx, task in list(remaining.items()):
                    if len(running) >= self.max_concurrency:
                        break
                    if all(dep in results and results[dep]["status"] == "succeeded" for dep in task["dependencies"]):
                        running[asyncio.create_task(execute(task))] = task
                        del remaining[idx]

                if not running:
                    for idx, task in remaining.items():
                        results[idx] = result_for(
                            task, "skipped", error_type="InvalidDependency",
                            error_message="Dependencies contain a cycle or cannot be resolved.",
                        )
                    remaining.clear()
                    break

                completed, _ = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
                for future in completed:
                    task = running.pop(future)
                    results[task["idx"]] = future.result()
        finally:
            for future in running:
                future.cancel()
            if running:
                await asyncio.gather(*running, return_exceptions=True)
        return results
    
    async def ainvoke(
        self, 
        input: list[PlanTask],
        config: Optional[RunnableConfig] = None,
        **kwargs,
    ) -> list[TaskResult]:
        results = await self.schedule_tasks(input, on_event=kwargs.get("on_event"), config=config)
        return [results[task["idx"]] for task in input]

