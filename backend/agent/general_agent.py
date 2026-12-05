from pathlib import Path
from langchain_openai import ChatOpenAI
import yaml
import os
import re
import json
from langchain_deepseek import ChatDeepSeek
from langchain_openai import ChatOpenAI
from langchain.agents import create_agent
from agent.tools.market_data import MarketData
from agent.tools.create_highcharts_chart import CreateHighchartsChart
from agent.tools.web_search import WebSearch
from agent.tools.fmp_tools import (
    FmpAnalystData,
    FmpCalendar,
    FmpCompanyProfile,
    FmpCompanySearch,
    FmpFinancialStatements,
    FmpQuote,
)
from agent.tools.calculator import Calculator
from agent.tools.chart_mcp import (
    HighchartsGetChartTypeInfo,
    HighchartsRecommendChart,
    HighchartsSearchDocs,
    HighchartsSearchSnippets,
    HighchartsValidateConfig,
)

PROJECT_ROOT = Path(__file__).resolve().parent
_HIGHCHARTS_PRODUCTS = {"core", "stock", "maps", "gantt"}
_AGENT_RECURSION_LIMIT = 10_000


def _get_field(value, name, default=None):
    if isinstance(value, dict):
        return value.get(name, default)
    return getattr(value, name, default)


def _get_chat_message(output):
    generations = _get_field(output, "generations")
    if generations:
        generation = generations[0][0]
        output = _get_field(generation, "message", generation)
    return output


def _has_tool_calls(message):
    tool_calls = _get_field(message, "tool_calls", [])
    if tool_calls:
        return True

    additional_kwargs = _get_field(message, "additional_kwargs", {})
    return bool(_get_field(additional_kwargs, "tool_calls", []))


def _content_to_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            block if isinstance(block, str) else block.get("text", "")
            for block in content
            if isinstance(block, str)
            or (isinstance(block, dict) and block.get("type") == "text")
        )
    return ""


def _get_highcharts_artifact(tool_output):
    output = _content_to_text(_get_field(tool_output, "content", tool_output))
    try:
        artifact = json.loads(output)
    except (TypeError, json.JSONDecodeError):
        return None

    if not isinstance(artifact, dict) or artifact.get("type") != "highcharts_chart":
        return None

    title = artifact.get("title")
    product = artifact.get("product")
    config = artifact.get("config")
    if (
        not isinstance(title, str)
        or not title.strip()
        or product not in _HIGHCHARTS_PRODUCTS
        or not isinstance(config, dict)
    ):
        return None

    return {
        "type": "highcharts_chart_created",
        "chart_title": title,
        "chart_product": product,
        "chart_config": config,
    }


def create_general_tools():
    return [
        MarketData(),
        CreateHighchartsChart(),
        WebSearch(),
        FmpCompanySearch(),
        FmpQuote(),
        FmpCompanyProfile(),
        FmpFinancialStatements(),
        FmpAnalystData(),
        FmpCalendar(),
        Calculator(),
        HighchartsSearchDocs(),
        HighchartsSearchSnippets(),
        HighchartsValidateConfig(),
        HighchartsRecommendChart(),
        HighchartsGetChartTypeInfo(),
    ]


class GeneralAgent:
    def __init__(self):
        prompts = yaml.safe_load((PROJECT_ROOT / "prompt.yaml").read_text(encoding="utf-8"))
        self.system_prompt = prompts["general_agent_system_prompt"]
        self.deepseek_model = ChatDeepSeek(
            model="deepseek-v4-pro",
            api_key=os.environ["DEEPSEEK_API_KEY"],
            stream_chunk_timeout=300
        )
        self.model = ChatOpenAI(
                    model="kimi-k3.1-pro",
                    base_url="https://api.henjiu.com/v1",
                    api_key=os.environ["HENJIU_LLM_ROUTER_API_KEY"],
                    verbose=True)
        self.agent = create_agent(
            model=self.deepseek_model,
            tools=create_general_tools(),
            system_prompt=self.system_prompt
        ).with_config({"recursion_limit": _AGENT_RECURSION_LIMIT})

    async def arun(self, user_query: str, history: list[dict[str, str]] | None = None):
        astream = self.agent.astream_events(
            {"messages": [*(history or []), {"role": "user", "content": user_query}]},
            config={"recursion_limit": _AGENT_RECURSION_LIMIT},
            version="v2",
        )
        final_text = ""
        async for event in astream:
            if event['event'] == "on_tool_start":
                yield {
                    "type": "tool_call",
                    "tool_name": event["name"],
                    "status": "started",
                }
            elif event['event'] == "on_tool_end":
                yield {
                    "type": "tool_call",
                    "tool_name": event["name"],
                    "status": "completed",
                }
                if event["name"] == "create_highcharts_chart":
                    chart_artifact = _get_highcharts_artifact(event.get("data", {}).get("output"))
                    if chart_artifact:
                        yield chart_artifact
            elif event["event"] == "on_chat_model_stream":
                chunk = event["data"]["chunk"]
                metadata = getattr(chunk, "response_metadata", {})
                is_thinking = "reasoning_content" in metadata or hasattr(chunk, "reasoning_content")
                if not is_thinking and hasattr(chunk, "content") and chunk.content:
                    yield {
                        "type": "chat_model_stream",
                        "content": chunk.content
                    }
                    final_text += chunk.content

        if not final_text.strip():
            raise RuntimeError("General agent completed without a final text response.")

        yield {
            "type": "complete",
            "response": final_text,
        }
        return 