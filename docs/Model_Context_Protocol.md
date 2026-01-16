# MCP 与 LangChain 工具调用流程说明

本文档先给出 MCP 的通用概念与调用链路，再说明 LangChain 的工具调用处理，
最后落到本项目的最小示例。

## 一、MCP 基本概念

MCP (Model Context Protocol) 是一种协议，用于在模型与外部工具/资源之间建立
结构化的交互通道。

核心要素：

- MCP Tool: 可被模型/Agent 调用的工具，包含名称、描述、参数 schema。
- MCP Server: 承载工具注册与调用的服务端，实现工具发现与调用接口。
- MCP Client: 连接 MCP Server，读取工具列表并发起调用请求。

## 二、MCP Tool 与 MCP Server 的通用流程

1. MCP Server 注册工具（定义 schema + 实现函数）。
2. MCP Client 发起连接，并请求工具列表（ListTools）。
3. 客户端选择工具并构造参数，发起调用（CallTool）。
4. Server 执行工具实现，返回结构化结果。

## 三、LangChain 中的工具调用处理

LangChain 在工具调用上有两类常见路径：

### 1) create_agent 的流程

`create_agent(model, tools)` 会创建一个 Agent：

- 输入用户问题，Agent 根据模型输出决定是否调用工具。
- 当模型输出工具调用意图时，LangChain 会解析工具名与参数。
- Agent 执行对应工具的 `ainvoke`，拿到结果并继续生成最终回答。

### 2) create_react_agent 的流程

`create_react_agent` 基于 ReAct 思维链路：

- 模型输出 Thought/Action/Action Input。
- Action 对应工具名，Action Input 对应参数。
- LangChain 执行工具并把 Observation 回填给模型。
- 循环直到模型输出 Final Answer。

这两种模式本质都是：模型产生调用意图 -> 工具执行 -> 结果回填 -> 最终答复。

## 四、本项目的 MCP 示例

### 1) MCP Server 启动

入口：`src/agent_tool_call/mcp_server.py`

启动方式（StreamableHTTP + SSE）：

```
python -m agent_tool_call.mcp_server --http --host 127.0.0.1 --port 8888
```

### 2) 工具构建

使用 `FastMCP` 注册工具：

- `mcp = FastMCP("Prime Tool MCP")`
- `@mcp.tool(...)` 定义工具 schema
- 工具实现调用本地函数：`getPrimeinNumN`

示例工具：

- 工具名：`getPrimeinNumN`
- 参数：`num: int`
- 返回：`{"num": int, "primes": list[int]}`

### 3) LangChain MCP 调用

入口：`tests/test_langchain_mcp_tool_call.py`

核心流程：

1. `streamable_http_client(server_url)` 建立连接。
2. `ClientSession.initialize()` 初始化会话。
3. `load_mcp_tools(session)` 获取工具列表。
4. `tool.ainvoke(tool_args)` 调用工具。

调用示例：

```
python tests/test_langchain_mcp_tool_call.py -u "http://127.0.0.1:8888/mcp/" \
  --tool-name getPrimeinNumN \
  --tool-arg "num=100"
```

输出示例（节选）：

```
可用工具: ['getPrimeinNumN']
Args Schema: {'num': {'title': 'Num', 'type': 'integer'}}
Description: Return all prime numbers less than or equal to the given num.

正在调用工具: getPrimeinNumN，参数: {'num': 100}
✅ 工具调用成功！返回结果:
[
  {
    "type": "text",
    "text": "{ \"num\": 100, \"primes\": [2, 3, 5, ...] }",
    "id": "lc_..."
  }
]
```

## 五、返回结果结构说明

MCP 工具返回通常是一个 list，元素包含：

- `type`: 内容类型（常见为 `text`）
- `text`: 具体内容（可能是 JSON 字符串）
- `id`: LangChain 侧生成的内容标识

如需进一步结构化，可对 `text` 做 `json.loads` 解析。
