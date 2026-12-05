import json
import logging
import os
from typing import Literal, Type
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from langchain.tools import BaseTool
from pydantic import BaseModel, Field
from agent.tools.tool_logger import tool_logger

logger = logging.getLogger(__name__)

FMP_MCP_URL = "https://financialmodelingprep.com/mcp"
MAX_RESULT_ROWS = 10


class FmpCompanySearchInput(BaseModel):
    query: str = Field(min_length=1, description="Company name to search for.")
    limit: int = Field(default=5, ge=1, le=10, description="Maximum matching companies to return.")


class FmpQuoteInput(BaseModel):
    symbol: str = Field(min_length=1, description="FMP ticker symbol, for example AAPL.")


class FmpCompanyProfileInput(BaseModel):
    symbol: str = Field(min_length=1, description="FMP ticker symbol, for example AAPL.")


class FmpFinancialStatementsInput(BaseModel):
    symbol: str = Field(min_length=1, description="FMP ticker symbol, for example AAPL.")
    statement: Literal["income", "balance_sheet", "cash_flow", "key_metrics", "ratios"] = Field(
        description="Financial data set to retrieve."
    )
    period: Literal["annual", "quarter"] = Field(
        default="annual",
        description="Reporting frequency for income, balance sheet, and cash flow statements.",
    )
    limit: int = Field(default=4, ge=1, le=10, description="Maximum reporting periods to return.")


class FmpAnalystDataInput(BaseModel):
    symbol: str = Field(min_length=1, description="FMP ticker symbol, for example AAPL.")
    data_type: Literal["price_target", "ratings_summary", "financial_estimates"] = Field(
        description="Analyst data set to retrieve."
    )
    period: Literal["annual", "quarter"] = Field(
        default="annual",
        description="Estimate frequency. Used only for financial estimates.",
    )
    limit: int = Field(default=4, ge=1, le=10, description="Maximum records to return.")


class FmpCalendarInput(BaseModel):
    event_type: Literal["earnings", "dividends"] = Field(description="Market event type.")
    from_date: str = Field(description="Start date in YYYY-MM-DD format.")
    to_date: str = Field(description="End date in YYYY-MM-DD format.")
    limit: int = Field(default=10, ge=1, le=25, description="Maximum events to return.")


class FmpMcpTool(BaseTool):
    """Base class for the intentionally small Financial Modeling Prep MCP surface."""

    def _run(self, *args, **kwargs):
        raise NotImplementedError("FMP MCP tools must be invoked asynchronously.")

    async def _call_fmp(self, tool_name: str, arguments: dict[str, object]) -> str:
        api_key = os.getenv("FMP_API_KEY")
        if not api_key:
            logger.error("FMP_API_KEY is not configured.")
            return _error_response("FMP_API_KEY is not configured on the backend.")

        transport = StreamableHttpTransport(
            FMP_MCP_URL,
            headers={"X-API-Key": api_key},
        )
        try:
            async with Client(transport) as client:
                result = await client.call_tool(tool_name, arguments)
        except Exception as error:
            logger.exception("FMP MCP tool %s failed.", tool_name)
            return _error_response(f"FMP MCP request failed: {type(error).__name__}: {error}")

        text_parts = [
            content.text
            for content in result.content
            if hasattr(content, "text") and isinstance(content.text, str)
        ]
        if not text_parts:
            logger.error("FMP MCP tool %s returned no text content.", tool_name)
            return _error_response("FMP MCP returned no readable result.")

        return _limit_result_rows("\n".join(text_parts))


class FmpCompanySearch(FmpMcpTool):
    name: str = "fmp_company_search"
    description: str = (
        "Resolve an ambiguous company name to FMP ticker symbols and exchanges. "
        "Use before quote, profile, statement, or analyst requests when the user has not supplied a ticker."
    )
    args_schema: Type[FmpCompanySearchInput] = FmpCompanySearchInput

    @tool_logger
    async def _arun(self, query: str, limit: int = 5) -> str:
        return await self._call_fmp(
            "search",
            {"endpoint": "search-name", "query": query, "limit": limit},
        )


class FmpQuote(FmpMcpTool):
    name: str = "fmp_quote"
    description: str = (
        "Retrieve the latest FMP stock quote for one confirmed ticker, including price, session change, "
        "volume, market capitalization, and 52-week range where available."
    )
    args_schema: Type[FmpQuoteInput] = FmpQuoteInput

    @tool_logger
    async def _arun(self, symbol: str) -> str:
        return await self._call_fmp(
            "quote",
            {"endpoint": "quote", "symbol": symbol.upper()},
        )


class FmpCompanyProfile(FmpMcpTool):
    name: str = "fmp_company_profile"
    description: str = (
        "Retrieve a company profile for one confirmed FMP ticker, including exchange, industry, sector, "
        "market capitalization, and company description where available."
    )
    args_schema: Type[FmpCompanyProfileInput] = FmpCompanyProfileInput

    @tool_logger    
    async def _arun(self, symbol: str) -> str:
        return await self._call_fmp(
            "company",
            {"endpoint": "profile-symbol", "symbol": symbol.upper()},
        )


class FmpFinancialStatements(FmpMcpTool):
    name: str = "fmp_financial_statements"
    description: str = (
        "Retrieve selected financial statements or key metrics for one confirmed FMP ticker. "
        "Use for reported income, balance sheet, cash flow, key metrics, or financial ratios."
    )
    args_schema: Type[FmpFinancialStatementsInput] = FmpFinancialStatementsInput

    @tool_logger
    async def _arun(
        self,
        symbol: str,
        statement: Literal["income", "balance_sheet", "cash_flow", "key_metrics", "ratios"],
        period: Literal["annual", "quarter"] = "annual",
        limit: int = 4,
    ) -> str:
        endpoints = {
            "income": "income-statement",
            "balance_sheet": "balance-sheet-statement",
            "cash_flow": "cashflow-statement",
            "key_metrics": "key-metrics",
            "ratios": "metrics-ratios",
        }
        arguments: dict[str, object] = {
            "endpoint": endpoints[statement],
            "symbol": symbol.upper(),
            "limit": limit,
        }
        if statement in {"income", "balance_sheet", "cash_flow"}:
            arguments["period"] = period
        return await self._call_fmp("statements", arguments)


class FmpAnalystData(FmpMcpTool):
    name: str = "fmp_analyst_data"
    description: str = (
        "Retrieve analyst consensus price targets, ratings summaries, or financial estimates for one confirmed "
        "FMP ticker. This is market consensus data, not a recommendation."
    )
    args_schema: Type[FmpAnalystDataInput] = FmpAnalystDataInput

    @tool_logger
    async def _arun(
        self,
        symbol: str,
        data_type: Literal["price_target", "ratings_summary", "financial_estimates"],
        period: Literal["annual", "quarter"] = "annual",
        limit: int = 4,
    ) -> str:
        endpoints = {
            "price_target": "price-target-consensus",
            "ratings_summary": "grades-summary",
            "financial_estimates": "financial-estimates",
        }
        arguments: dict[str, object] = {
            "endpoint": endpoints[data_type],
            "symbol": symbol.upper(),
            "limit": limit,
        }
        if data_type == "financial_estimates":
            arguments["period"] = period
        return await self._call_fmp("analyst", arguments)


class FmpCalendar(FmpMcpTool):
    name: str = "fmp_calendar"
    description: str = (
        "Retrieve upcoming earnings or dividend events in a requested date range. "
        "Use YYYY-MM-DD dates and state the date range in the answer."
    )
    args_schema: Type[FmpCalendarInput] = FmpCalendarInput

    @tool_logger
    async def _arun(
        self,
        event_type: Literal["earnings", "dividends"],
        from_date: str,
        to_date: str,
        limit: int = 10,
    ) -> str:
        return await self._call_fmp(
            "calendar",
            {
                "endpoint": f"{event_type}-calendar",
                "from_date": from_date,
                "to_date": to_date,
                "limit": limit,
            },
        )


def _error_response(message: str) -> str:
    return json.dumps({"status": "error", "source": "Financial Modeling Prep", "message": message})


def _limit_result_rows(text: str) -> str:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return text[:20_000]

    if isinstance(payload, list) and len(payload) > MAX_RESULT_ROWS:
        return json.dumps(
            {
                "status": "success",
                "source": "Financial Modeling Prep",
                "truncated": True,
                "total_records": len(payload),
                "data": payload[:MAX_RESULT_ROWS],
            }
        )
    return json.dumps({"status": "success", "source": "Financial Modeling Prep", "data": payload})
