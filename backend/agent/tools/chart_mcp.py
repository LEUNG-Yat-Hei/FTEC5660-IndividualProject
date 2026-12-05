import logging
import json
import os
from typing import Literal, Type

from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from langchain.tools import BaseTool
from pydantic import BaseModel, Field

from agent.tools.tool_logger import tool_logger

logger = logging.getLogger(__name__)

HIGHCHARTS_MCP_URL = "https://mcp.highcharts.ai/developers/mcp"


class SearchInput(BaseModel):
    query: str = Field(min_length=1, description="Highcharts feature, option, or use case to search for.")


class ValidateConfigInput(BaseModel):
    config: str = Field(
        min_length=1,
        description="A complete Highcharts configuration serialized as a JSON string.",
    )


class RecommendChartInput(BaseModel):
    objective: Literal[
        "comparison",
        "composition",
        "distribution",
        "financial",
        "flow",
        "hierarchy",
        "relationship",
        "trend",
    ] | None = Field(default=None, description="The visualization objective.")
    data_type: Literal["categorical", "continuous"] | None = Field(
        default=None,
        description="Whether the data is categorical or continuous.",
    )


class ChartTypeInfoInput(BaseModel):
    chart_type: str = Field(
        min_length=1,
        description="Highcharts chart type, for example line, column, pie, or candlestick.",
    )


class HighchartsMcpTool(BaseTool):
    """Base class for Highcharts documentation and configuration MCP tools."""

    def _run(self, *args, **kwargs):
        raise NotImplementedError("Highcharts MCP tools must be invoked asynchronously.")

    async def _call_highcharts(self, tool_name: str, arguments: dict[str, object]) -> str:
        transport = StreamableHttpTransport(HIGHCHARTS_MCP_URL)
        try:
            async with Client(transport) as client:
                result = await client.call_tool(tool_name, arguments)
        except Exception as error:
            logger.exception("Highcharts MCP tool %s failed.", tool_name)
            return json.dumps({"status": "error", "message": f"Highcharts MCP request failed: {type(error).__name__}: {error}"})

        text_parts = [
            content.text
            for content in result.content
            if hasattr(content, "text") and isinstance(content.text, str)
        ]
        if not text_parts:
            logger.error("Highcharts MCP tool %s returned no text content.", tool_name)
            return json.dumps({"status": "error", "message": "Highcharts MCP returned no readable result."})

        return "\n".join(text_parts)


class HighchartsSearchDocs(HighchartsMcpTool):
    name: str = "highcharts_search_docs"
    description: str = (
        "Search official Highcharts documentation for configuration and usage guidance. "
        "Use the returned source URLs as citations in the final answer."
    )
    args_schema: Type[SearchInput] = SearchInput

    @tool_logger
    async def _arun(self, query: str) -> str:
        return await self._call_highcharts("search_docs", {"query": query})


class HighchartsSearchSnippets(HighchartsMcpTool):
    name: str = "highcharts_search_snippets"
    description: str = (
        "Search official Highcharts runnable code snippets and examples. "
        "Cite the returned sample path in the final answer."
    )
    args_schema: Type[SearchInput] = SearchInput

    @tool_logger
    async def _arun(self, query: str) -> str:
        return await self._call_highcharts("search_snippets", {"query": query})


class HighchartsValidateConfig(HighchartsMcpTool):
    name: str = "highcharts_validate_config"
    description: str = (
        "Validate a Highcharts configuration JSON string against the official schema. "
        "Use before presenting generated Highcharts configuration."
    )
    args_schema: Type[ValidateConfigInput] = ValidateConfigInput

    @tool_logger
    async def _arun(self, config: str) -> str:
        return await self._call_highcharts("validate_config", {"config": config})


class HighchartsRecommendChart(HighchartsMcpTool):
    name: str = "highcharts_recommend_chart"
    description: str = (
        "Recommend a Highcharts chart type based on a visualization objective and data type. "
        "Use when choosing a chart type before writing configuration."
    )
    args_schema: Type[RecommendChartInput] = RecommendChartInput

    @tool_logger
    async def _arun(
        self,
        objective: Literal[
            "comparison",
            "composition",
            "distribution",
            "financial",
            "flow",
            "hierarchy",
            "relationship",
            "trend",
        ] | None = None,
        data_type: Literal["categorical", "continuous"] | None = None,
    ) -> str:
        return await self._call_highcharts(
            "recommend_chart",
            {"objective": objective, "data_type": data_type},
        )


class HighchartsGetChartTypeInfo(HighchartsMcpTool):
    name: str = "highcharts_get_chart_type_info"
    description: str = (
        "Get official Highcharts chart-type guidance, required modules, data format, and key options."
    )
    args_schema: Type[ChartTypeInfoInput] = ChartTypeInfoInput

    @tool_logger
    async def _arun(self, chart_type: str) -> str:
        return await self._call_highcharts("get_chart_type_info", {"chart_type": chart_type})