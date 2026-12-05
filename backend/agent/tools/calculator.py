from pydantic import BaseModel
from typing import Type
import ast
import operator
import math
import json
from langchain.tools import BaseTool
from agent.tools.tool_logger import tool_logger

class CalculatorInput(BaseModel):
    expression: str

class Calculator(BaseTool):
    name: str = "calculator"
    description: str = "A tool to evaluate mathematical expressions"
    args_schema: Type[CalculatorInput] = CalculatorInput


    def eval_expr(self, node: ast.AST):
        allowed_operators = {
            ast.Add: operator.add,
            ast.Sub: operator.sub,
            ast.Mult: operator.mul,
            ast.Div: operator.truediv,
            ast.FloorDiv: operator.floordiv,
            ast.Mod: operator.mod,
            ast.Pow: operator.pow,
            ast.USub: operator.neg,
        }
        allowed_names = {
            k: getattr(math, k)
            for k in dir(math)
            if not k.startswith("__")
        }
        allowed_names.update({
            "pi": math.pi,
            "e": math.e,
        })
        if isinstance(node, ast.Constant):
            return node.value
        elif isinstance(node, ast.Name):
            if node.id in allowed_names:
                return allowed_names[node.id]
            raise ValueError(f"Unknown identifier: {node.id}")
        elif isinstance(node, ast.BinOp):
            left = self.eval_expr(node.left)
            right = self.eval_expr(node.right)
            if type(node.op) in allowed_operators:
                return allowed_operators[type(node.op)](left, right)
            raise ValueError(f"Unsupported operator: {ast.dump(node.op)}")
        elif isinstance(node, ast.UnaryOp):
            if type(node.op) in allowed_operators:
                return allowed_operators[type(node.op)](self.eval_expr(node.operand))
            raise ValueError(f"Unsupported operator: {ast.dump(node.op)}")
        elif isinstance(node, ast.Call):
            func = self.eval_expr(node.func)
            args = [self.eval_expr(arg) for arg in node.args]
            return func(*args)
        raise ValueError(f"Unsupported operation: {ast.dump(node)}")
    
    @tool_logger
    def _run(self, expression: str):
        try:
            expression = expression.replace('^', '**').replace('×', '*').replace('÷', '/')
            node = ast.parse(expression, mode='eval').body
            return self.eval_expr(node)
        except Exception as e:
            return json.dumps({"status": "error", "message": str(e)})
