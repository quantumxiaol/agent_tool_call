"""
LangChain tool call example with a local tool.

Usage:
python tests/test_langchain_tool_call.py
python tests/test_langchain_tool_call.py --query "100以内的质数有哪些？"
"""

from __future__ import annotations

import argparse
import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.messages import AIMessage, ToolMessage
from langchain_openai import ChatOpenAI

from agent_tool_call.math_tools import getPrimeinNumN_tool

load_dotenv()


def get_llm_config() -> tuple[str, str, str]:
    model = os.getenv("LLM_MODEL_NAME")
    api_key = os.getenv("LLM_MODEL_API_KEY")
    base_url = os.getenv("LLM_MODEL_BASE_URL")
    if not model or not api_key or not base_url:
        raise SystemExit(
            "Missing LLM_MODEL_NAME/LLM_MODEL_API_KEY/LLM_MODEL_BASE_URL in env."
        )
    return model, api_key, base_url


def _print_messages(messages: list) -> None:
    print("\n消息链路:")
    for msg in messages:
        msg_type = msg.__class__.__name__
        content = getattr(msg, "content", None)
        print(f"- {msg_type}: {content}")
        if isinstance(msg, AIMessage) and msg.tool_calls:
            print(f"  tool_calls: {msg.tool_calls}")
        if isinstance(msg, ToolMessage):
            print(f"  tool_call_id: {msg.tool_call_id}")


def main(query: str) -> None:
    model, api_key, base_url = get_llm_config()
    tools = [getPrimeinNumN_tool]

    print("可用工具:")
    for tool in tools:
        print(f"- name: {tool.name}")
        print(f"  description: {tool.description}")
        print(f"  args: {tool.args}\n")

    llm = ChatOpenAI(
        model_name=model,
        temperature=0,
        api_key=api_key,
        base_url=base_url,
        timeout=120,
    )
    agent = create_agent(llm, tools)

    print(f"问题: {query}")
    response = agent.invoke(
        {"messages": [{"role": "user", "content": query}]}
    )

    messages = response.get("messages", [])
    if messages:
        _print_messages(messages)

    final_answer = ""
    for msg in reversed(messages):
        if isinstance(msg, AIMessage):
            final_answer = msg.content or ""
            break

    print("\n最终回答：")
    print(final_answer)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="LangChain tool call demo")
    parser.add_argument(
        "--query",
        type=str,
        default="100以内的质数有哪些？",
        help="用户问题文本",
    )
    args = parser.parse_args()

    main(args.query)
