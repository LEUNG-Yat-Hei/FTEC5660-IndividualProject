import unittest
from unittest.mock import AsyncMock, patch

from langgraph.graph import END, START, StateGraph

from agent.llm_compiler.chain_compiler import plan_and_schedule
from agent.llm_compiler.contracts import State


class PlanAndScheduleTests(unittest.IsolatedAsyncioTestCase):
    async def test_graph_passes_query_and_saves_observations(self):
        observations = [{
            "idx": 1,
            "tool_name": "example",
            "args": "",
            "status": "succeeded",
            "value": "result",
            "error_type": None,
            "error_message": None,
        }]
        builder = StateGraph(State)
        builder.add_node("plan_and_schedule", plan_and_schedule)
        builder.add_edge(START, "plan_and_schedule")
        builder.add_edge("plan_and_schedule", END)

        with (
            patch.dict("os.environ", {"DEEPSEEK_API_KEY": "test-key"}),
            patch("agent.llm_compiler.chain_compiler.ChatDeepSeek"),
            patch("agent.llm_compiler.chain_compiler.LLMCompilerPlanner") as planner,
        ):
            planner.return_value.aplan = AsyncMock(return_value=observations)
            result = await builder.compile().ainvoke({"query": "Compare NVDA and AMD"})

        planner.return_value.aplan.assert_awaited_once_with(query="Compare NVDA and AMD")
        self.assertEqual(result["observations"], observations)


if __name__ == "__main__":
    unittest.main()
