import json
from pathlib import Path
from typing import Literal

import yaml
from langchain_core.language_models import BaseChatModel
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from agent.llm_compiler.contracts import State

_PROMPTS_PATH = Path(__file__).with_name("prompts.yaml")


class JoinDecision(BaseModel):
    thought: str = Field(description="Brief assessment of the observations")
    action: Literal["final", "replan"]
    feedback: str | None = Field(default=None, description="What to do differently when replanning")


class Joiner:
    def __init__(self, llm: BaseChatModel):
        prompts = yaml.safe_load(_PROMPTS_PATH.read_text(encoding="utf-8"))
        prompt = ChatPromptTemplate.from_messages([
            ("system", prompts["joiner_prompt"]),
            ("human", "Question: {query}\nPrevious conversation: {history}\nTool observations: {observations}"),
        ])
        self.chain = prompt | llm.with_structured_output(JoinDecision)

    async def join(self, state: State) -> dict:
        decision = await self.chain.ainvoke({
            "query": state["query"],
            "history": json.dumps(state.get("history", []), ensure_ascii=False),
            "observations": json.dumps(state.get("observations", []), ensure_ascii=False),
        })
        if not isinstance(decision, JoinDecision):
            raise TypeError("Joiner did not return a valid decision.")
        if decision.action == "replan" and not (decision.feedback and decision.feedback.strip()):
            raise ValueError("Joiner requested replanning without feedback.")
        return {"thought": decision.thought, "action": decision.action, "feedback": decision.feedback}
