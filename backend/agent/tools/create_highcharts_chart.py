import json
from typing import Literal, Type

from langchain.tools import BaseTool
from pydantic import BaseModel, Field

from agent.tools.tool_logger import tool_logger


class CreateHighchartsChartInput(BaseModel):
    config: str = Field(
        min_length=2,
        description=(
            "A complete Highcharts options object serialized as JSON. "
            "Use highcharts_validate_config before calling this tool. "
            "Each series.data must be an array of chart points, not a raw tool response."
        ),
    )
    title: str = Field(
        min_length=1,
        description="Accessible chart title that identifies the metric, unit, and period.",
    )
    product: Literal["core", "stock", "maps", "gantt"] = Field(
        default="core",
        description="Highcharts product required by the supplied configuration.",
    )


class CreateHighchartsChart(BaseTool):
    name: str = "create_highcharts_chart"
    description: str = (
        "Create an interactive Highcharts chart from validated JSON configuration. "
        "The frontend renders the returned configuration directly; do not generate HTML or scripts."
    )
    args_schema: Type[CreateHighchartsChartInput] = CreateHighchartsChartInput

    @tool_logger
    def _run(
        self,
        config: str,
        title: str,
        product: Literal["core", "stock", "maps", "gantt"] = "core",
    ) -> str:
        try:
            options = json.loads(config)
        except json.JSONDecodeError as error:
            return Exception(
                "Chart failed. The Highcharts configuration must be valid JSON "
                f"({error.msg} at line {error.lineno}, column {error.colno}). "
                "Pass the complete serialized options object, not a validation result or raw data."
            )

        if not isinstance(options, dict):
            return Exception("Chart failed. The Highcharts configuration must be a JSON object.")

        if _contains_unsafe_html(options):
            return Exception("Chart failed. Highcharts configurations with useHTML enabled are not supported.")

        series_options = options.get("series")
        if isinstance(series_options, list):
            for index, series in enumerate(series_options):
                if not isinstance(series, dict) or "data" not in series:
                    continue
                data = series["data"]
                if not isinstance(data, list) or any(
                    isinstance(point, dict) and "status" in point and "data" in point
                    for point in data
                ):
                    return Exception(
                        f"Chart failed. series.data for series {index + 1} must be an array of chart points, "
                        "not a raw tool response. Extract the requested numeric values from the observations, "
                        "align them with the chart categories, and use null for missing values."
                    )

        normalized_title = title.strip()
        if not normalized_title:
            return Exception("Chart failed. The chart title cannot be blank.")

        return json.dumps(
            {
                "type": "highcharts_chart",
                "title": normalized_title,
                "product": product,
                "config": options,
            },
            ensure_ascii=False,
        )


def _contains_unsafe_html(value: object) -> bool:
    if isinstance(value, dict):
        if value.get("useHTML") is True:
            return True
        return any(_contains_unsafe_html(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_unsafe_html(item) for item in value)
    return False
