# Agent Tool Call Demo

这是一个对比 MCP tool call、OpenAI function call、LangChain tool call 的最小示例项目，
使用“质数工具”统一对比调用流程与输出。

## 文档

- [docs/Agent_With_Tools.md](docs/Agent_With_Tools.md) 工具调用范式综述
- [docs/Function_Call.md](docs/Function_Call.md) Function Call 概念与本项目示例
- [docs/Model_Context_Protocol.md](docs/Model_Context_Protocol.md) MCP 概念与本项目示例
- [docs/Anthropics_Skills.md](docs/Anthropics_Skills.md) 占位（未实现）

## 代码结构

```
.
|-- README.md
|-- main.py
|-- pyproject.toml
|-- uv.lock
|-- docs
|   |-- Agent_With_Tools.md
|   |-- Function_Call.md
|   |-- Model_Context_Protocol.md
|   `-- Anthropics_Skills.md
|-- src
|   `-- agent_tool_call
|       |-- __init__.py
|       |-- math_tools.py
|       `-- mcp_server.py
`-- tests
    |-- test_langchain_mcp_tool_call.py
    |-- test_langchain_tool_call.py
    `-- test_openai_function_call.py
```

## 环境 (uv)

```
uv lock
uv sync
```

创建 `.env`（或复制 `.env.template`）：

```
LLM_MODEL_NAME=your-model
LLM_MODEL_BASE_URL=https://your-openai-compatible-endpoint
LLM_MODEL_API_KEY=your-key

cat .env.template > .env
```

## 启动与示例

启动 MCP Server：

```
python -m agent_tool_call.mcp_server --http --host 127.0.0.1 --port 7777
```

MCP tool call：

```
python tests/test_langchain_mcp_tool_call.py -u "http://127.0.0.1:7777/mcp/" \
  --tool-name getPrimeinNumN \
  --tool-arg "num=100"
```

OpenAI function call：

```
python tests/test_openai_function_call.py
python tests/test_openai_function_call.py --debug
```

LangChain tool call：

```
python tests/test_langchain_tool_call.py --query "1000以内的质数有哪些？"
```
