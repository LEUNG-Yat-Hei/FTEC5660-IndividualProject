import json
import unittest

from langchain_core.language_models.fake_chat_models import FakeListChatModel
from pydantic import PrivateAttr

from agent.llm_compiler.final_response import FinalResponse


class RecordingChatModel(FakeListChatModel):
    _received: list = PrivateAttr(default_factory=list)

    async def _astream(self, messages, stop=None, run_manager=None, **kwargs):
        self._received.extend(messages)
        async for chunk in super()._astream(messages, stop, run_manager, **kwargs):
            yield chunk


def observation(tool_name, value, status="succeeded"):
    return {
        "idx": 1,
        "tool_name": tool_name,
        "args": "",
        "status": status,
        "value": value,
        "error_type": "ToolError" if status == "failed" else None,
        "error_message": "Chart failed" if status == "failed" else None,
    }


class FinalResponseTests(unittest.IsolatedAsyncioTestCase):
    async def test_streams_text_and_chart_in_frontend_format(self):
        chart = {
            "type": "highcharts_chart",
            "title": "Revenue",
            "product": "core",
            "config": {"series": [{"data": [1, 2]}]},
        }
        model = RecordingChatModel(responses=["Hello"])
        state = {
            "query": "Show revenue",
            "observations": [observation("create_highcharts_chart", json.dumps(chart))],
        }

        events = [event async for event in FinalResponse(model).arun(state)]

        self.assertEqual(events[0], {
            "type": "highcharts_chart_created",
            "chart_title": "Revenue",
            "chart_product": "core",
            "chart_config": chart["config"],
        })
        self.assertEqual(
            "".join(event["content"] for event in events if event["type"] == "chat_model_stream"),
            "Hello",
        )
        self.assertEqual(events[-1], {"type": "complete", "response": "Hello"})
        self.assertEqual(model._received[1].content, "Show revenue")
        self.assertEqual(
            json.loads(model._received[2].content.removeprefix("Tool observations:\n")),
            state["observations"],
        )

    async def test_failed_chart_is_in_observations_not_emitted(self):
        model = RecordingChatModel(responses=["No chart"])
        failed = observation("create_highcharts_chart", None, status="failed")
        events = [
            event async for event in FinalResponse(model).arun(
                {"query": "Chart", "observations": [failed]}
            )
        ]
        self.assertFalse(any(event["type"] == "highcharts_chart_created" for event in events))
        self.assertIn("Chart failed", model._received[2].content)

    async def test_invalid_successful_chart_raises(self):
        model = RecordingChatModel(responses=["unused"])
        with self.assertRaisesRegex(ValueError, "invalid Highcharts artifact"):
            _ = [
                event async for event in FinalResponse(model).arun(
                    {"query": "Chart", "observations": [
                        observation("create_highcharts_chart", "invalid")
                    ]}
                )
            ]

    async def test_empty_model_response_raises(self):
        model = RecordingChatModel(responses=[" "])
        with self.assertRaisesRegex(RuntimeError, "without a text response"):
            _ = [
                event async for event in FinalResponse(model).arun(
                    {"query": "Hello", "observations": []}
                )
            ]


if __name__ == "__main__":
    unittest.main()
