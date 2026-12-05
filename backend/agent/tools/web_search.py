from pydantic import BaseModel
from langchain.tools import BaseTool
from agent.tools.tool_logger import tool_logger
from typing import Type
import re
from ddgs import DDGS
import json

_CJK_RE = re.compile(r"[一-鿿]")

class WebSearchInput(BaseModel):
    query: str
    max_results: int

class WebSearch(BaseTool):
    name: str = "web_search"
    description: str = "Search the web for information"
    args_schema: Type[WebSearchInput] = WebSearchInput

    @tool_logger
    def _run(self, query: str, max_results: int):
        is_chinese = bool(_CJK_RE.search(query))
        params = {
            "region": "cn-zh" if is_chinese else "us-en"
        }
        try:
            response = DDGS(timeout=12).text(
                query,
                max_results=max_results,
                **params
            )

            results = [{
                "title": item.get("title"),
                "link": item.get("link"),
                "snippet": item.get("body"),
            } for item in response]

            if results: 
                return json.dumps({"status": "success", "results": results})
            
        except Exception as error:
            root_error = getattr(error, "orig", error)
            return json.dumps({"status": "error", "message": str(root_error)})