# Function Call 通用概念与实现流程

本文档先介绍 Function Call 是什么、如何产生、模型如何生成调用信息，以及
框架如何使用这些信息，最后结合本项目的最小示例说明。

## 一、Function Call 是什么

Function Call 是模型的一种结构化输出能力：

- 输入：用户问题 + 工具/函数定义（schema）
- 输出：模型返回一个“我要调用的函数”以及参数（而不是直接给答案）
- 执行：本地代码收到调用信息后执行函数，再将结果回填或直接输出

它的本质是让模型“决定要用哪个工具”，而“真正执行”仍由代码完成。

## 二、Function Call 如何产生

产生过程由三部分构成：

1) 客户端提供函数规范（schema）
- 包含 `name`、`description`、`parameters(JSON Schema)`
- 让模型理解函数用途与参数结构

2) 模型基于上下文决定调用
- 当问题适合用函数解决时，模型会输出调用意图
- 输出字段可能是 `function_call` 或 `tool_calls`

3) 客户端解析并执行
- 解析函数名与参数
- 调用本地函数得到结果

## 三、模型如何生成 function call

模型会在对话中生成结构化字段，例如：

- `message.function_call`
- `message.tool_calls`

这些字段包含：

- `name`: 函数名
- `arguments`: JSON 字符串（参数）

模型并不会执行函数，它只负责“提出调用请求”。

## 四、OpenAI SDK 的处理流程

OpenAI SDK 只负责“请求与响应”，不会自动执行函数。本地代码必须完成：

1. 请求中携带 `functions` / `tools`。
2. 模型返回 `message.function_call` 或 `message.tool_calls`。
3. 解析 `name` 与 `arguments`。
4. 执行本地函数并得到结果。
5. 将工具结果作为 `function` 或 `tool` 消息回传模型，得到最终回答。

本项目在 `tests/test_openai_function_call.py` 中实现了完整回环。

## 五、LangChain 的处理流程

LangChain 通过 Agent 把上述步骤自动化：

1. `create_agent(model, tools)` 构建 Agent。
2. Agent 调用模型，得到 `AIMessage`，其中可能包含 `tool_calls`。
3. Agent 自动执行工具，生成 `ToolMessage`。
4. Agent 再次调用模型，直到不再有 `tool_calls`。
5. 返回完整消息链，最终答案位于最后一个 `AIMessage`。

本项目在 `tests/test_langchain_tool_call.py` 打印了关键链路。

## 六、本项目示例

入口文件：

- `tests/test_openai_function_call.py`
- `tests/test_langchain_tool_call.py`

### 1) 定义函数规范

```
{
  "name": "getPrimeinNumN",
  "description": "获取小于等于给定数字的所有质数",
  "parameters": {
    "type": "object",
    "properties": {
      "num": {"type": "integer", "description": "要查询的上限数字"}
    },
    "required": ["num"]
  }
}
```

### 2) 发起请求

调用 `OpenAI.chat.completions.create` 并传入：

- `functions=FUNCTIONS`
- `function_call="auto"`

### 3) 解析并执行

代码通过 `_extract_function_call(message)` 解析调用信息，然后：

```
result = getPrimeinNumN(arguments["num"])
```

### 4) 调试输出

```
python tests/test_openai_function_call.py --debug
```

会输出：

- 解析后的 function call 信息
- 模型返回的完整消息结构

示例（节选）：

```
{
  "call_type": "function_call",
  "name": "getPrimeinNumN",
  "arguments_raw": "{\"num\": 1000}",
  "arguments_parsed": {"num": 1000}
}
```

### 5) 示例输出（OpenAI SDK）

```
成功调用函数,工具结果是： {"num": 1000, "primes": [2, 3, 5, ...]}
模型的最终回答： 以下是1000以内的所有质数：...
模型返回的函数调用信息：
{
  "call_type": "function_call",
  "name": "getPrimeinNumN",
  "arguments_raw": "{\"num\": 1000}",
  "tool_call_id": null,
  "arguments_parsed": {"num": 1000}
}
```

### 6) 示例输出（LangChain）

```
消息链路:
- HumanMessage: 1000以内的质数有哪些？
- AIMessage:
  tool_calls: [{'name': 'getPrimeinNumN_tool', 'args': {'num': '1000'}, ...}]
- ToolMessage: 小于等于 1000 的质数有: [2, 3, 5, ...]
- AIMessage: 小于等于 1000 的质数有: ...
```

## 七、关键文件

- `tests/test_openai_function_call.py`：OpenAI SDK Function Call 示例
- `tests/test_langchain_tool_call.py`：LangChain Tool Call 示例
- `src/agent_tool_call/math_tools.py`：工具函数实现
