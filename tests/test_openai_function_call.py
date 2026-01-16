"""
OpenAI-compatible function call example.

Usage:
python tests/test_openai_function_call.py
python tests/test_openai_function_call.py --debug
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

# sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from agent_tool_call.math_tools import getPrimeinNumN

load_dotenv()

FUNCTIONS = [
    {
        "name": "getPrimeinNumN",
        "description": "获取小于等于给定数字的所有质数",
        "parameters": {
            "type": "object",
            "properties": {
                "num": {
                    "type": "integer",
                    "description": "要查询的上限数字",
                }
            },
            "required": ["num"],
        },
    }
]


def get_llm_config() -> tuple[str, str, str]:
    model = os.getenv("LLM_MODEL_NAME")
    api_key = os.getenv("LLM_MODEL_API_KEY")
    base_url = os.getenv("LLM_MODEL_BASE_URL")
    if not model or not api_key or not base_url:
        raise SystemExit(
            "Missing LLM_MODEL_NAME/LLM_MODEL_API_KEY/LLM_MODEL_BASE_URL in env."
        )
    return model, api_key, base_url


def _extract_function_call(message) -> tuple[str | None, dict | None, dict | None]:
    if getattr(message, "function_call", None):
        func = message.function_call
        return (
            func.name,
            json.loads(func.arguments),
            {
                "call_type": "function_call",
                "name": func.name,
                "arguments_raw": func.arguments,
                "tool_call_id": None,
            },
        )

    tool_calls = getattr(message, "tool_calls", None) or []
    if tool_calls:
        call = tool_calls[0]
        func = call.function
        return (
            func.name,
            json.loads(func.arguments),
            {
                "call_type": "tool_calls",
                "name": func.name,
                "arguments_raw": func.arguments,
                "tool_call_id": call.id,
            },
        )

    return None, None, None


def _dump_message(message) -> dict:
    if hasattr(message, "model_dump"):
        return message.model_dump()
    if hasattr(message, "dict"):
        return message.dict()
    return {"repr": repr(message)}


def call_gpt_with_function(
    query: str, *, debug: bool = False
) -> tuple[bool, str, str, dict | None, dict | None, dict | None]:
    model, api_key, base_url = get_llm_config()
    client = OpenAI(api_key=api_key, base_url=base_url)

    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": query}],
        functions=FUNCTIONS,
        function_call="auto",
    )

    message = response.choices[0].message
    function_name, arguments, call_info = _extract_function_call(message)
    if call_info and arguments is not None:
        call_info["arguments_parsed"] = arguments

    raw_message = _dump_message(message) if debug else None

    if function_name == "getPrimeinNumN" and arguments:
        tool_result = {
            "num": int(arguments["num"]),
            "primes": getPrimeinNumN(arguments["num"]),
        }
        tool_result_content = json.dumps(tool_result, ensure_ascii=False)

        messages = [
            {"role": "user", "content": query},
        ]
        if call_info and call_info["call_type"] == "tool_calls":
            messages.append(
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": call_info["tool_call_id"],
                            "type": "function",
                            "function": {
                                "name": function_name,
                                "arguments": json.dumps(arguments),
                            },
                        }
                    ],
                }
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call_info["tool_call_id"],
                    "content": tool_result_content,
                }
            )
        else:
            messages.append(
                {
                    "role": "assistant",
                    "content": None,
                    "function_call": {
                        "name": function_name,
                        "arguments": json.dumps(arguments),
                    },
                }
            )
            messages.append(
                {
                    "role": "function",
                    "name": function_name,
                    "content": tool_result_content,
                }
            )

        final_response = client.chat.completions.create(
            model=model,
            messages=messages,
        )
        final_message = final_response.choices[0].message
        raw_final_message = _dump_message(final_message) if debug else None
        return (
            True,
            tool_result_content,
            final_message.content or "",
            call_info,
            raw_message,
            raw_final_message,
        )

    if function_name:
        return (
            True,
            "",
            f"未知函数 {function_name} 被调用",
            call_info,
            raw_message,
            None,
        )

    return False, "", message.content or "", call_info, raw_message, None


def call_gpt_with_no_tool(query: str) -> str:
    model, api_key, base_url = get_llm_config()
    client = OpenAI(api_key=api_key, base_url=base_url)

    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": query}],
    )
    return response.choices[0].message.content or ""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="OpenAI-compatible function call demo"
    )
    parser.add_argument(
        "--query",
        type=str,
        default="请告诉我1000内的所有质数。",
        help="用户问题文本",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="打印完整的模型消息结构",
    )
    args = parser.parse_args()

    called, tool_output, final_output, call_info, raw_message, raw_final_message = (
        call_gpt_with_function(args.query, debug=args.debug)
    )

    if called:
        print("成功调用函数,工具结果是：", tool_output)
        print("模型的最终回答：", final_output)
    else:
        print("调用函数失败，回答是：", final_output)
    if call_info:
        print("模型返回的函数调用信息：")
        print(json.dumps(call_info, ensure_ascii=False, indent=2))
    if args.debug and raw_message:
        print("模型返回的完整消息：")
        print(json.dumps(raw_message, ensure_ascii=False, indent=2))
    if args.debug and raw_final_message:
        print("模型返回的最终消息：")
        print(json.dumps(raw_final_message, ensure_ascii=False, indent=2))

    result_no_tool = call_gpt_with_no_tool(args.query)
    print("没有调用函数，回答是：", result_no_tool)
