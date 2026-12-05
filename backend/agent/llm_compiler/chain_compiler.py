import os
from collections.abc import AsyncIterator, Sequence
from typing import Any

from dotenv import load_dotenv
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from langchain_deepseek import ChatDeepSeek
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph

from agent.general_agent import create_general_tools
from agent.llm_compiler.contracts import State
from agent.llm_compiler.final_response import FinalResponse
from agent.llm_compiler.joiner import Joiner
from agent.llm_compiler.planner import LLMCompilerPlanner

load_dotenv()


def _create_model() -> BaseChatModel:
    return ChatDeepSeek(
        model="deepseek-chat",
        api_key=os.environ["DEEPSEEK_API_KEY"],
        stream_chunk_timeout=300,
    )


async def plan_and_schedule(state: State) -> State:
    planner = LLMCompilerPlanner(llm=_create_model(), tools=create_general_tools())
    return {"observations": await planner.aplan(query=state["query"])}


class LLMCompiler:
    def __init__(
        self,
        llm: BaseChatModel,
        tools: Sequence[BaseTool],
        max_replans: int = 2,
    ):
        if max_replans < 0:
            raise ValueError("max_replans must be non-negative.")
        self.planner = LLMCompilerPlanner(llm=llm, tools=tools)
        self.joiner = Joiner(llm)
        self.final_response = FinalResponse(llm)
        self.max_replans = max_replans

        builder = StateGraph(State)
        builder.add_node("plan_and_schedule", self._plan_and_schedule)
        builder.add_node("joiner", self.joiner.join)
        builder.add_edge(START, "plan_and_schedule")
        builder.add_edge("plan_and_schedule", "joiner")
        builder.add_conditional_edges("joiner", self._next_node, {
            "replan": "plan_and_schedule",
            "final": END,
        })
        self.graph = builder.compile()

    @classmethod
    def from_environment(cls) -> "LLMCompiler":
        return cls(llm=_create_model(), tools=create_general_tools())

    async def _plan_and_schedule(self, state: State) -> State:
        iteration = state.get("iterations", 0) + 1
        observations = await self.planner.aplan(
            query=state["query"],
            history=state.get("history", []),
            observations=state.get("observations", []),
            feedback=state.get("feedback"),
            on_event=get_stream_writer(),
        )
        return {
            "observations": [
                *state.get("observations", []),
                *[{**observation, "plan_round": iteration} for observation in observations],
            ],
            "iterations": iteration,
        }

    def _next_node(self, state: State) -> str:
        if state.get("action") == "replan" and state.get("iterations", 0) <= self.max_replans:
            return "replan"
        return "final"

    async def arun(
        self, user_query: str, history: list[dict[str, str]] | None = None
    ) -> AsyncIterator[dict[str, Any]]:
        state: State = {
            "query": user_query,
            "history": history or [],
            "observations": [],
            "iterations": 0,
        }
        async for mode, data in self.graph.astream(state, stream_mode=["custom", "updates"]):
            if mode == "custom":
                yield data
            elif mode == "updates":
                for update in data.values():
                    if isinstance(update, dict):
                        state.update(update)
        async for event in self.final_response.arun(state):
            yield event
