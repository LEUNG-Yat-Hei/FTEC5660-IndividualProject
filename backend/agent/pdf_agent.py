from langchain_deepseek import ChatDeepSeek
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain.agents import create_agent
import yaml
import os
from agent.tools.read_pdf import ReadPDF
from agent.tools.read_image import ReadImage
from agent.tools.create_chart import CreateChart
from pathlib import Path
import tempfile
from agent.utils.html_utils import (extract_html, inline_charts)
import re
from langchain_openai import ChatOpenAI
import asyncio
import logging

PROJECT_ROOT = Path(__file__).resolve().parent

logger = logging.getLogger(__name__)

class PDFAgent:
    def __init__(self):
        prompts = yaml.safe_load((PROJECT_ROOT / "prompt.yaml").read_text(encoding="utf-8"))
        self.system_prompt = prompts['system_prompt'] + "\n" + prompts['chart_prompt']
        self.deepseek_model = ChatDeepSeek(model="deepseek-v4-pro", api_key=os.environ["DEEPSEEK_API_KEY"], temperature=0.1)
        self.gemini = ChatGoogleGenerativeAI(model="gemini-3.8-flash", api_key=os.environ["GOOGLE_API_KEY"], temperature=0.1)
        self.model = ChatOpenAI(model="qwen3.8-max",
                                base_url="https://api.henjiu.com/v1",
                                api_key=os.environ["HENJIU_LLM_ROUTER_API_KEY"],
                                verbose=True)
        
    async def arun(self, pdf_path: Path):
        with tempfile.TemporaryDirectory() as image_dir:
            agent = create_agent(
                model=self.model,
                tools=[ReadPDF(image_dir=image_dir), ReadImage(image_dir=image_dir), CreateChart()],
                system_prompt=self.system_prompt,
            )
            astream = agent.astream_events(
                {"messages": [{"role": "user", "content": f"Read {pdf_path.as_posix()}"}]},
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
                elif event['event'] == "on_chat_model_stream":
                    chunk = event["data"]["chunk"]
                    metadata = getattr(chunk, "response_metadata", {})
                    is_thinking = "reasoning_content" in metadata or hasattr(chunk, "reasoning_content")
                    if not is_thinking and hasattr(chunk, "content") and chunk.content:
                        final_text += chunk.content
                    continue
                    text = getattr(chunk, "content", "")
                    if isinstance(text, str):
                        final_text += text
            html = inline_charts(extract_html(final_text))
            output_path = PROJECT_ROOT / f"{pdf_path.stem}.html"
            output_path.write_text(html, encoding="utf-8")
            logger.info(f"Research pdf summary saved to {output_path}")
            yield {
                "type": "complete",
                "html": html,
                "output_path": str(output_path),
            }
        return