import json
import logging
from pathlib import Path
from collections.abc import Sequence
from typing import Any, Callable
import yaml
from agent.llm_compiler.contracts import TaskResult
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.tools import BaseTool
from agent.llm_compiler.output_parser import LLMCompilerPlanParser
from agent.llm_compiler.task_scheduler import TaskScheduler

_PROMPTS_PATH = Path(__file__).with_name("prompts.yaml")
_MAX_PLAN_ATTEMPTS = 3
logger = logging.getLogger(__name__)

class LLMCompilerPlanner:
    def __init__(
        self,
        llm: BaseChatModel,
        tools: Sequence[BaseTool]
    ) -> None:
        self.llm = llm
        self.tools = tuple(tools)
        self.base_prompt = self._load_prompt()
        planner_prompt = self.base_prompt.partial(
            num_tools=len(self.tools) + 1,
            tool_descriptions=self._format_tool_descriptions(),
        )
        self.chain = planner_prompt | self.llm
        self.parser = LLMCompilerPlanParser(tools=self.tools)
        self.scheduler = TaskScheduler()

    async def aplan(
        self,
        query: str,
        history: list[dict[str, str]] | None = None,
        observations: list[TaskResult] | None = None,
        feedback: str | None = None,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> list[TaskResult]:
        messages: list[BaseMessage] = []
        for item in history or []:
            if item["role"] == "user":
                messages.append(HumanMessage(content=item["content"]))
            elif item["role"] == "assistant":
                messages.append(AIMessage(content=item["content"]))
            else:
                raise ValueError(f"Unsupported conversation role: {item['role']!r}")
        messages.append(HumanMessage(content=query))
        if feedback:
            messages.append(HumanMessage(
                content="Replanning feedback: " + feedback
                + "\nPrevious observations:\n" + json.dumps(observations or [], ensure_ascii=False)
            ))
        for attempt in range(_MAX_PLAN_ATTEMPTS):
            response = await self.chain.ainvoke({"messages": messages})
            try:
                tasks = self.parser.invoke(response)
            except ValueError as error:
                logger.warning("Compiler generated an invalid plan (attempt %d/%d).", attempt + 1, _MAX_PLAN_ATTEMPTS)
                if attempt == _MAX_PLAN_ATTEMPTS - 1:
                    return [TaskResult(
                        idx=0, tool_name="planner", args="", status="failed", value=None,
                        error_type="InvalidPlan", error_message=str(error),
                    )]
                messages.extend([
                    response,
                    HumanMessage(
                        content=f"The plan was invalid: {error}\n"
                        "Produce a complete corrected plan. End with a numbered join() "
                        "followed by <END_OF_PLAN>; do not include prose or Markdown."
                    ),
                ])
                continue
            return await self.scheduler.ainvoke(tasks, on_event=on_event)
        raise RuntimeError("Planner retry loop exited unexpectedly.")

    def _load_prompt(self) -> ChatPromptTemplate:
        prompts = yaml.safe_load(_PROMPTS_PATH.read_text(encoding="utf-8"))
        try:
            system_prompt = prompts["planner_system_prompt"]
            output_instruction = prompts["planner_output_instruction"]
        except KeyError as error:
            raise RuntimeError(
                f"Missing required planner prompt {error.args[0]!r} in {_PROMPTS_PATH}."
            ) from error

        return ChatPromptTemplate.from_messages(
            [
                ("system", system_prompt),
                MessagesPlaceholder("messages"),
                ("system", output_instruction),
            ]
        )

    def _format_tool_descriptions(self) -> str:
        return "\n".join(
            f"{index}. {tool.name}\n"
            f"Description: {tool.description}\n"
            f"Input schema: {json.dumps(tool.get_input_schema().model_json_schema(), ensure_ascii=False)}"
            for index, tool in enumerate(self.tools, start=1)
        )