from pydantic import BaseModel
from langchain.tools import BaseTool
from typing import Type
from agent.tools.tool_logger import tool_logger
import yfinance as yf 
import json

class MarketDataInput(BaseModel):
    symbol: str
    period: str
    interval: str

class MarketData(BaseTool):
    name: str = "market_data"
    description: str = (
        "Retrieve historical OHLCV market data from Yahoo Finance for one ticker. "
        "Use it for price, return, volume, high/low, and time-series questions. "
        "Provide a Yahoo Finance symbol (for example 0700.HK, AAPL, ^HSI), a yfinance "
        "period (for example 5d, 1mo, 1y, max), and an interval compatible with that period "
        "(for example 1d, 1wk, 1mo). The result includes the observation date and OHLCV values."
    )
    args_schema: Type[MarketDataInput] = MarketDataInput

    @tool_logger
    def _run(self, symbol: str, period: str, interval: str) -> dict:
        try:
            df = yf.download(symbol, period=period, interval=interval)
        except Exception as error:
            root_error = getattr(error, "orig", error)
            return json.dumps({"status": "error", "error": str(root_error)})

        if df.empty:
            return json.dumps(
                {"status": "error", "error": f"No data return for {symbol}"}
            )

        metrics = ["Close", "High", "Low", "Open", "Volume"]
        records = []
        for date, row in df.iterrows():
            record = {"date": date.strftime("%Y-%m-%d")}
            for metric in metrics:
                record[metric.lower()] = row[(metric, symbol)].item()
            records.append(record)
        return json.dumps({"status": "success", "source": "yfinance", "data": records})