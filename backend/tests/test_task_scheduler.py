import json
import unittest

from agent.llm_compiler.contracts import TaskResult
from agent.llm_compiler.task_scheduler import TaskScheduler


def succeeded(value):
    return TaskResult(
        idx=1, status="succeeded", value=value, error_type=None, error_message=None
    )


class ResolveArgsTests(unittest.TestCase):
    def setUp(self):
        self.scheduler = TaskScheduler()

    def test_exact_references_preserve_values(self):
        results = {1: succeeded({"data": [1, 2]})}
        self.assertEqual(
            self.scheduler._resolve_args('data=${1}, quoted="$1", limit=-2', results),
            {"data": {"data": [1, 2]}, "quoted": {"data": [1, 2]}, "limit": -2},
        )

    def test_embedded_json_results_are_inserted_after_parsing(self):
        results = {1: succeeded('[1, 2]'), 2: succeeded([3, 4])}
        config = '{"title":"quoted \\"text\\"","series":[{"data":${1}},{"data":${2}}]}'
        resolved = self.scheduler._resolve_args(f"config={config!r}", results)
        self.assertEqual(
            json.loads(resolved["config"]),
            {"title": 'quoted "text"', "series": [{"data": [1, 2]}, {"data": [3, 4]}]},
        )

    def test_reference_with_quotes_and_newlines_preserves_text(self):
        value = 'a "quoted" value\non another line'
        resolved = self.scheduler._resolve_args(
            'message="Result: ${1}"', {1: succeeded(value)}
        )
        self.assertEqual(resolved["message"], f"Result: {value}")

    def test_json_template_escapes_text_and_preserves_structured_data(self):
        config = '{"title":"${1}","series":[{"data":${2}}]}'
        resolved = self.scheduler._resolve_args(
            f"config={config!r}",
            {1: succeeded('A "quoted" title\nnext line'), 2: succeeded("[1, 2]")},
        )
        self.assertEqual(json.loads(resolved["config"]), {
            "title": 'A "quoted" title\nnext line',
            "series": [{"data": [1, 2]}],
        })

    def test_missing_or_failed_reference_raises(self):
        with self.assertRaisesRegex(ValueError, "has no result"):
            self.scheduler._resolve_args("data=${1}", {})
        result = succeeded(None)
        result["status"] = "failed"
        with self.assertRaisesRegex(ValueError, "did not succeed"):
            self.scheduler._resolve_args("data=${1}", {1: result})


class SchedulerFailureTests(unittest.IsolatedAsyncioTestCase):
    async def test_dependent_task_receives_resolved_result(self):
        class Producer:
            name = "producer"

            async def ainvoke(self, args):
                return '[1, 2]'

        class Consumer:
            name = "consumer"

            async def ainvoke(self, args):
                return json.loads(args["config"])

        config = '{"series":[{"data":${1}}]}'
        tasks = [
            {"idx": 1, "tool": Producer(), "args": "", "dependencies": [], "thought": None},
            {
                "idx": 2, "tool": Consumer(), "args": f"config={config!r}",
                "dependencies": [1], "thought": None,
            },
        ]
        results = await TaskScheduler().schedule_tasks(tasks)
        self.assertEqual(results[2]["status"], "succeeded")
        self.assertEqual(results[2]["value"], {"series": [{"data": [1, 2]}]})

    async def test_invalid_args_fail_task_and_skip_dependent(self):
        class Tool:
            name = "test_tool"

            async def ainvoke(self, args):
                raise AssertionError("Tool should not be called")

        tool = Tool()
        tasks = [
            {"idx": 1, "tool": tool, "args": "data=${99}", "dependencies": [], "thought": None},
            {"idx": 2, "tool": tool, "args": "data=${1}", "dependencies": [1], "thought": None},
        ]
        results = await TaskScheduler().schedule_tasks(tasks)
        self.assertEqual(results[1]["status"], "failed")
        self.assertEqual(results[1]["error_type"], "ValueError")
        self.assertEqual(results[2]["status"], "skipped")


if __name__ == "__main__":
    unittest.main()
