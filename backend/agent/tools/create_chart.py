from langchain.tools import BaseTool
from pydantic import BaseModel, Field
from typing import Type
from pathlib import Path
from agent.tools.tool_logger import tool_logger
import plotly.graph_objects as go
import os
import re

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CHART_ROOT = PROJECT_ROOT / "charts"

def report_relative(path: Path, report_dir: Path = PROJECT_ROOT) -> str:
    """Path for <iframe src>: relative to the folder the HTML report is saved in."""
    return Path(os.path.relpath(Path(path).resolve(), Path(report_dir).resolve())).as_posix()

class CreateChartInput(BaseModel):
    code: str = Field(description=(
        "Python source that builds ONE plotly chart. `go` (plotly.graph_objects) and PALETTE are "
        "not already defined. Assign the figure to `fig` and the title string to `title`. "
        "Do not call fig.show() or fig.write_html(); the tool applies the layout and saves the chart."
    ))
    file_name: str = Field(description="chart_p<first data page>_<lowercase-hyphenated-name>, e.g. 'chart_p3_northbound-flows'.")

class CreateChart(BaseTool):
    name: str = "create_chart"
    description: str = (
        "Runs plotly code to draw a chart that supports a quantitative claim in the report, "
        "saves it as an HTML file and returns the path to embed in the report with <iframe>."
    )
    args_schema: Type[CreateChartInput] = CreateChartInput
    chart_dir: Path = CHART_ROOT

    @tool_logger
    def _run(self, code: str, file_name: str):
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", file_name):
            return "Chart failed. The file name must use lowercase letters, numbers, underscores, and hyphens only."

        self.chart_dir.mkdir(parents=True, exist_ok=True)
        output_path = (self.chart_dir / f"{file_name}.html").resolve()
        if output_path.parent != self.chart_dir.resolve():
            return "Chart failed. The file name must resolve inside the chart directory."

        namespace: dict[str, object] = {}
        try:
            exec(compile(code, filename = file_name, mode = 'exec'), namespace)
            fig = namespace.get("fig")
            if not isinstance(fig, go.Figure):
                raise ValueError(
                    "Generated code must assign its Plotly chart to a variable named 'fig'."
                )
            title = namespace.get("title")
            if not isinstance(title, str) or not title.strip():
                return "Chart failed. The code must assign the chart title (metric, unit, period) to `title`."
            fig.write_html(output_path, include_plotlyjs="cdn", full_html=True, default_width="100%", default_height="100%", config=dict(displayModeBar=False, responsive=True))
            src = report_relative(output_path.resolve())
            return (
                f"Chart saved: {src}\n"
                f"Chart title: {title}\n"
                f'Embed it with <iframe src="{src}"></iframe>\n'
            ).strip()
        except Exception as error:
            return f"Chart failed. Fix the code and retry. \n {error}"