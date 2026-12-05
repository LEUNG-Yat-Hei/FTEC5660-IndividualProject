import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import BaseTool, tool
from pydantic import PrivateAttr

from agent.llm_compiler.chain_compiler import LLMCompiler
from agent.llm_compiler.joiner import JoinDecision
from agent.llm_compiler.output_parser import LLMCompilerPlanParser
from agent.llm_compiler.task_scheduler import TaskScheduler
from agent.tools.calculator import Calculator
from agent.tools.create_highcharts_chart import CreateHighchartsChart
from agent.tools.tool_logger import tool_logger
import main


@tool
def retrieve(symbol: str) -> str:
    """Return a test market observation."""
    return json.dumps({"symbol": symbol, "price": 42})


@tool
def retrieve_points() -> str:
    """Return test chart data."""
    return "[1, 2]"


@tool
def retrieve_statements() -> str:
    """Return test financial statements."""
    return json.dumps({
        "status": "success",
        "source": "Financial Modeling Prep",
        "data": [{"revenue": 1}, {"revenue": 2}],
    })


class ScriptedModel(FakeListChatModel):
    _decisions: list[JoinDecision] = PrivateAttr(default_factory=list)
    _planner_messages: list = PrivateAttr(default_factory=list)
    _join_messages: list = PrivateAttr(default_factory=list)

    def _call(self, messages, *args, **kwargs):
        self._planner_messages.append(messages)
        return super()._call(messages, *args, **kwargs)

    def with_structured_output(self, schema, **kwargs):
        def decide(prompt):
            self._join_messages.append(prompt.to_messages())
            return self._decisions.pop(0)
        return RunnableLambda(decide)


class PlanParserTests(unittest.TestCase):
    def setUp(self):
        self.parser = LLMCompilerPlanParser(tools=[retrieve])

    def test_valid_plan_extracts_dependencies_and_empty_plan(self):
        tasks = self.parser.parse(
            '1. retrieve(symbol="AAPL")\n'
            '2. retrieve(symbol="${1}")\n'
            '3. join(${1}, ${2})\n<END_OF_PLAN>'
        )
        self.assertEqual([task["dependencies"] for task in tasks], [[], [1]])
        self.assertEqual(self.parser.parse("1. join()\n<END_OF_PLAN>"), [])

    def test_invalid_plans_fail_instead_of_silently_executing_partial_plan(self):
        for plan in (
            '1. retrieve(symbol="x")\n',
            '1. retrieve(symbol="x")\n1. join(${1})\n<END_OF_PLAN>',
            '1. retrieve(symbol="${2}")\n2. join()\n<END_OF_PLAN>',
            '1. missing(value="x")\n2. join(${1})\n<END_OF_PLAN>',
            '1. join()\n2. retrieve(symbol="x")\n<END_OF_PLAN>',
        ):
            with self.subTest(plan=plan), self.assertRaises(ValueError):
                self.parser.parse(plan)


class PipelineTests(unittest.IsolatedAsyncioTestCase):
    async def test_chart_accepts_normal_numeric_and_object_points(self):
        config = {"series": [
            {"data": [1, None, [2, 3], {"name": "a", "y": 4}]},
        ]}
        result = await CreateHighchartsChart().ainvoke({
            "config": json.dumps(config), "title": "Chart",
        })
        self.assertEqual(json.loads(result)["config"], config)

    async def test_raw_tool_responses_in_chart_data_replan_with_points(self):
        for data in ("${1}", "[${1}]"):
            with self.subTest(data=data):
                invalid_config = json.dumps('{"series":[{"data":' + data + '}]}')
                corrected_config = json.dumps('{"series":[{"data":[1,2]}]}')
                model = ScriptedModel(responses=[
                    '1. retrieve_statements()\n'
                    f'2. create_highcharts_chart(config={invalid_config}, title="chart")\n'
                    '3. join(${2})\n<END_OF_PLAN>',
                    f'1. create_highcharts_chart(config={corrected_config}, title="chart")\n'
                    '2. join(${1})\n<END_OF_PLAN>',
                    "Chart created.",
                ])
                model._decisions = [
                    JoinDecision(thought="Chart failed", action="replan", feedback="Extract the revenue values."),
                    JoinDecision(thought="Chart is ready", action="final"),
                ]
                compiler = LLMCompiler(model, [retrieve_statements, CreateHighchartsChart()])
                events = [event async for event in compiler.arun("Create a chart")]
                charts = [event for event in events if event["type"] == "highcharts_chart_created"]
                self.assertEqual(len(charts), 1)
                self.assertEqual(charts[0]["chart_config"]["series"][0]["data"], [1, 2])
                self.assertIn("series.data", str(model._join_messages[0]))
                self.assertIn("series.data", str(model._planner_messages[1]))
                self.assertEqual(events[-1], {"type": "complete", "response": "Chart created."})

    async def test_failed_chart_replans_with_valid_referenced_config(self):
        config = json.dumps('{"series":[{"data":${1}}]}')
        model = ScriptedModel(responses=[
            '1. create_highcharts_chart(config="not json", title="chart")\n'
            '2. join(${1})\n<END_OF_PLAN>',
            '1. retrieve_points()\n'
            f'2. create_highcharts_chart(config={config}, title="chart")\n'
            '3. join(${2})\n<END_OF_PLAN>',
            "Chart created.",
        ])
        model._decisions = [
            JoinDecision(thought="Chart failed", action="replan", feedback="Fix the JSON."),
            JoinDecision(thought="Chart is ready", action="final"),
        ]
        compiler = LLMCompiler(model, [retrieve_points, CreateHighchartsChart()])
        events = [event async for event in compiler.arun("Create a chart")]
        chart = next(event for event in events if event["type"] == "highcharts_chart_created")
        self.assertEqual(chart["chart_config"], {"series": [{"data": [1, 2]}]})
        self.assertIn("must be valid JSON", str(model._planner_messages[1]))
        self.assertEqual(events[-1], {"type": "complete", "response": "Chart created."})

    async def test_invalid_replan_is_retried_without_executing_partial_plan(self):
        model = ScriptedModel(responses=[
            '1. create_highcharts_chart(config="not json", title="chart")\n'
            '2. join(${1})\n<END_OF_PLAN>',
            '1. retrieve(symbol="partial")',
            '1. retrieve(symbol="recovered")\n2. join(${1})\n<END_OF_PLAN>',
            "Recovery completed.",
        ])
        model._decisions = [
            JoinDecision(thought="Chart failed", action="replan", feedback="Try again."),
            JoinDecision(thought="Done", action="final"),
        ]
        compiler = LLMCompiler(model, [retrieve, CreateHighchartsChart()])
        events = [event async for event in compiler.arun("Create a chart")]
        self.assertEqual(events[-1], {"type": "complete", "response": "Recovery completed."})
        started = [event["tool_name"] for event in events
                   if event["type"] == "tool_call" and event["status"] == "started"]
        self.assertEqual(started, ["create_highcharts_chart", "retrieve"])
        self.assertIn("Plan is missing join() or <END_OF_PLAN>.", str(model._planner_messages[2]))
        self.assertIn("recovered", str(model._join_messages[-1]))
        self.assertNotIn("partial", str(model._join_messages[-1]))

    async def test_exhausted_invalid_plans_are_reported_to_joiner(self):
        model = ScriptedModel(responses=[
            '1. retrieve(symbol="partial")',
            '1. retrieve(symbol="partial")',
            '1. retrieve(symbol="partial")',
            "I could not complete the request.",
        ])
        model._decisions = [JoinDecision(thought="Planning failed", action="final")]
        compiler = LLMCompiler(model, [retrieve], max_replans=0)
        events = [event async for event in compiler.arun("Question")]
        self.assertEqual(events[-1]["type"], "complete")
        self.assertFalse(any(event["type"] == "tool_call" for event in events))
        self.assertIn("Plan is missing join() or <END_OF_PLAN>.", str(model._join_messages[0]))

    async def test_chat_agent_selection_is_configurable(self):
        app = SimpleNamespace(state=SimpleNamespace())
        general = object()
        compiler = object()
        with (
            patch("db.database_manager.sessionmanager.initialize", new_callable=AsyncMock),
            patch("db.database_manager.sessionmanager.close", new_callable=AsyncMock),
            patch.object(main, "create_tables", new_callable=AsyncMock),
            patch("agent.pdf_agent.PDFAgent"),
            patch("agent.general_agent.GeneralAgent", return_value=general),
            patch("agent.llm_compiler.chain_compiler.LLMCompiler.from_environment", return_value=compiler),
        ):
            with patch.dict("os.environ", {"CHAT_AGENT": "general"}):
                async with main.lifespan(app):
                    self.assertIs(app.state.chat_agents["general"], general)
                    self.assertEqual(app.state.default_chat_method, "general")
            with patch.dict("os.environ", {"CHAT_AGENT": "llm_compiler"}):
                async with main.lifespan(app):
                    self.assertIs(app.state.chat_agents["llm_compiler"], compiler)
                    self.assertEqual(app.state.default_chat_method, "llm_compiler")
            with patch.dict("os.environ", {"CHAT_AGENT": "invalid"}):
                with self.assertRaisesRegex(ValueError, "Unsupported CHAT_AGENT"):
                    async with main.lifespan(app):
                        pass

    async def test_replans_with_feedback_and_streams_result(self):
        model = ScriptedModel(responses=[
            '1. retrieve(symbol="AAPL")\n2. join(${1})\n<END_OF_PLAN>',
            '1. retrieve(symbol="MSFT")\n2. join(${1})\n<END_OF_PLAN>',
            "The comparison is complete.",
        ])
        model._decisions = [
            JoinDecision(thought="Need the other company", action="replan", feedback="Retrieve MSFT."),
            JoinDecision(thought="Both observations are available", action="final"),
        ]
        compiler = LLMCompiler(model, [retrieve])
        history = [{"role": "user", "content": "Compare these companies."}]
        events = [event async for event in compiler.arun("What are their prices?", history)]

        self.assertEqual(sum(event["type"] == "tool_call" and event["status"] == "started" for event in events), 2)
        self.assertEqual(events[-1], {"type": "complete", "response": "The comparison is complete."})
        self.assertIn("Compare these companies.", str(model._planner_messages[0]))
        self.assertIn("Retrieve MSFT.", str(model._planner_messages[1]))
        self.assertIn("AAPL", str(model._planner_messages[1]))
        self.assertIn("AAPL", str(model._join_messages[-1]))
        self.assertIn("MSFT", str(model._join_messages[-1]))

    async def test_replan_limit_finishes_with_available_observations(self):
        model = ScriptedModel(responses=[
            '1. join()\n<END_OF_PLAN>',
            '1. join()\n<END_OF_PLAN>',
            "I could not find the requested information.",
        ])
        model._decisions = [
            JoinDecision(thought="Missing information", action="replan", feedback="Try again."),
            JoinDecision(thought="Still missing", action="replan", feedback="Try again."),
        ]
        compiler = LLMCompiler(model, [], max_replans=1)
        events = [event async for event in compiler.arun("Question")]
        self.assertEqual(events[-1]["type"], "complete")
        self.assertEqual(len(model._join_messages), 2)

    async def test_scheduler_bounds_parallelism_and_propagates_failures(self):
        active = 0
        peak = 0

        class FakeTool:
            name = "fake"

            async def ainvoke(self, args):
                nonlocal active, peak
                active += 1
                peak = max(active, peak)
                await asyncio.sleep(0.02)
                active -= 1
                return '{"status":"error","message":"unavailable"}' if args["fail"] else "ok"

        fake = FakeTool()
        tasks = [
            {"idx": idx, "tool": fake, "args": f"fail={idx == 1}", "dependencies": [], "thought": None}
            for idx in range(1, 4)
        ]
        tasks.append({"idx": 4, "tool": fake, "args": "fail=False", "dependencies": [1], "thought": None})
        results = await TaskScheduler(max_concurrency=2).schedule_tasks(tasks)
        self.assertEqual(peak, 2)
        self.assertEqual(results[1]["status"], "failed")
        self.assertEqual(results[4]["status"], "skipped")
        self.assertEqual(results[2]["status"], "succeeded")

    async def test_scheduler_reports_cycles_and_missing_dependencies(self):
        tasks = [
            {"idx": 1, "tool": retrieve, "args": 'symbol="a"', "dependencies": [2], "thought": None},
            {"idx": 2, "tool": retrieve, "args": 'symbol="b"', "dependencies": [1], "thought": None},
            {"idx": 3, "tool": retrieve, "args": 'symbol="c"', "dependencies": [9], "thought": None},
        ]
        results = await TaskScheduler().ainvoke(tasks)
        self.assertEqual([result["status"] for result in results], ["skipped"] * 3)
        self.assertEqual(results[0]["error_type"], "InvalidDependency")
        self.assertIn("missing", results[2]["error_message"])

    async def test_ready_dependent_runs_before_unrelated_slow_task_finishes(self):
        release_slow = asyncio.Event()

        class FakeTool:
            name = "fake"

            async def ainvoke(self, args):
                if args["name"] == "slow":
                    await release_slow.wait()
                if args["name"] == "dependent":
                    release_slow.set()
                return args["name"]

        fake = FakeTool()
        tasks = [
            {"idx": 1, "tool": fake, "args": 'name="slow"', "dependencies": [], "thought": None},
            {"idx": 2, "tool": fake, "args": 'name="fast"', "dependencies": [], "thought": None},
            {"idx": 3, "tool": fake, "args": 'name="dependent"', "dependencies": [2], "thought": None},
        ]
        results = await asyncio.wait_for(TaskScheduler(max_concurrency=2).ainvoke(tasks), timeout=1)
        self.assertEqual([result["status"] for result in results], ["succeeded"] * 3)

    async def test_actual_tools_report_errors_as_failed_tasks(self):
        class FailingTool(BaseTool):
            name: str = "failing_tool"
            description: str = "Test error propagation."

            @tool_logger
            def _run(self, value: str):
                raise RuntimeError("original tool failure")

        tasks = [
            {"idx": 1, "tool": Calculator(), "args": 'expression="1/0"', "dependencies": [], "thought": None},
            {"idx": 2, "tool": CreateHighchartsChart(), "args": 'config="not json", title="chart"', "dependencies": [], "thought": None},
            {"idx": 3, "tool": FailingTool(), "args": 'value="x"', "dependencies": [], "thought": None},
        ]
        results = await TaskScheduler().ainvoke(tasks)
        self.assertEqual([result["status"] for result in results], ["failed", "failed", "failed"])
        self.assertTrue(all(result["error_message"] for result in results))
        self.assertIn("line 1, column 1", results[1]["error_message"])
        self.assertIn("not a validation result or raw data", results[1]["error_message"])
        self.assertIn("original tool failure", results[2]["error_message"])


class CompilerChatTests(unittest.TestCase):
    def test_chat_streams_compiler_events_and_saves_final_answer(self):
        model = ScriptedModel(responses=[
            '1. retrieve(symbol="AAPL")\n2. join(${1})\n<END_OF_PLAN>',
            "The price is 42.",
        ])
        model._decisions = [JoinDecision(thought="Enough information", action="final")]
        conversation_id = uuid4()
        user = SimpleNamespace(id=uuid4(), email="demo@example.com")
        main.app.dependency_overrides[main.current_user] = lambda: user
        main.app.state.default_chat_method = "llm_compiler"
        main.app.state.chat_agents = {"llm_compiler": LLMCompiler(model, [retrieve])}
        main.app.state.chat_agents_lock = asyncio.Lock()
        self.addCleanup(main.app.dependency_overrides.clear)
        client = TestClient(main.app)
        self.addCleanup(client.close)
        with (
            patch.object(main, "create_conversation", new_callable=AsyncMock, return_value=SimpleNamespace(id=conversation_id)),
            patch.object(main, "create_message", new_callable=AsyncMock) as save,
        ):
            response = client.post("/api/messages", data={"query": "AAPL price?", "model": "demo"})
            self.assertEqual(response.status_code, 200)
            events = [
                json.loads(line.removeprefix("data: "))
                for line in response.text.splitlines() if line.startswith("data: ")
            ]
            self.assertEqual(events[0], {"type": "conversation", "conversation_id": str(conversation_id)})
            self.assertTrue(any(event["type"] == "tool_call" for event in events))
            self.assertEqual(events[-1], {"type": "complete", "response": "The price is 42."})
            save.assert_any_await(conversation_id=conversation_id, role="assistant", content="The price is 42.")


if __name__ == "__main__":
    unittest.main()
