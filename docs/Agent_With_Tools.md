# 深度解析大语言模型工具交互范式：原生函数调用、MCP 协议与 Anthropic Skills 的架构演进与实现机理

## 1. 执行摘要
随着大语言模型（LLM）从被动的文本生成器向具备自主行动能力的智能体（Agent）演进，模型与外部世界的交互机制已成为系统架构设计的核心命题。当前，这一领域呈现出三种主流的实现范式：作为基础底座的原生函数调用（Native Function Calling）、旨在解决互操作性危机的模型上下文协议（Model Context Protocol, MCP），以及代表高阶知识封装的 Anthropic Skills。本报告对这三种技术架构进行了详尽的对比研究。原生 Function Call 确立了“以结构化数据驱动外部代码”的基本交互逻辑，但在异构系统的连接与维护上主要依赖客户端的硬编码，面临着紧耦合与上下文膨胀的挑战。MCP 协议通过引入标准化的“客户端-主机-服务器”（Client-Host-Server）架构和基于 JSON-RPC 的传输层，成功将工具的定义与实现从宿主应用中解耦，实现了工具生态的去中心化与复用性。Anthropic Skills 则进一步抽象了“能力”的概念，通过基于文件系统的 SKILL.md 规范和渐进式披露（Progressive Disclosure）机制，将领域知识与执行逻辑绑定，并利用沙箱容器环境解决了复杂工作流中的状态管理与安全性问题。本报告深入剖析了三种方案的技术原理、执行流程、通信协议及适用场景，旨在为构建下一代企业级 AI 系统提供深度的架构选型依据。

## 2. 引言：从文本生成到行为执行的范式转移

### 2.1 静态推理与动态交互的鸿沟
早期的 LLM 应用主要局限于封闭环境下的文本处理，其能力边界受限于预训练数据集的截止时间（Knowledge Cutoff）和无法访问私有数据的先天缺陷。为了跨越这一鸿沟，Prompt Engineering 时代引入了 ReAct（Reasoning + Acting）模式，试图通过自然语言提示诱导模型生成特定格式的命令字符串（如 Action: Search）。然而，这种非结构化的交互方式本质上是不稳定的，模型输出的格式漂移（Hallucination in format）导致解析失败率居高不下，难以满足企业级应用对确定性的苛刻要求。

### 2.2 结构化输出的工程化重构
为了解决上述问题，模型厂商开始在训练阶段强化模型对特定令牌（Token）的敏感度，使其能够稳定地输出机器可读的结构化数据（主要是 JSON）。这一转变标志着 LLM 正式具备了“API 路由”的能力——即模型不再仅仅是对话者，而是成为了连接用户意图与后端服务的智能调度器。OpenAI 率先推出的 Function Calling 功能，以及随后 Anthropic 的跟进，确立了这一领域的基础标准。

### 2.3 协议化与封装化的必然趋势
尽管原生 Function Call 解决了基本的调用问题，但随着 Agent 需要连接的工具数量呈指数级增长（从简单的计算器到复杂的企业 ERP 系统），“如何在有限的上下文窗口中高效描述成千上万个工具”以及“如何实现工具跨平台的互操作性”成为了新的瓶颈。Model Context Protocol (MCP) 和 Anthropic Skills 正是在此背景下诞生的两种不同维度的解决方案：前者侧重于底层连接协议的标准化，后者侧重于高层业务逻辑的封装与上下文管理。

## 3. 范式一：原生函数调用 (Native Function Calling)
原生函数调用是当前所有 Agent 架构的基石。其核心在于模型厂商在 API 层面提供了专门的参数（如 tools 或 functions），允许开发者定义工具的签名（Schema），并强制模型在需要时输出符合该签名的 JSON 对象。

### 3.1 架构设计与实现原理
在原生模式下，LLM 并不直接执行代码。它扮演的是一个“意图解析器”和“参数生成器”的角色。整个执行过程是一个同步的、客户端驱动的循环（Execution Loop）。

#### 3.1.1 接口定义语言（Interface Definition）
开发者需要在 API 请求中显式包含工具定义。这些定义严格遵循 JSON Schema 标准，描述了函数名、功能描述以及参数类型。

- OpenAI 实现细节：OpenAI 引入了 strict: true 参数，启用了结构化输出（Structured Outputs）功能。这不仅仅是提示词层面的约束，而是通过约束解码（Constrained Decoding）技术，在底层概率分布上强制模型生成的 Token 必须符合预定义的 Schema，从而在理论上消除了格式错误的幻觉 1。
- Anthropic 实现细节：Anthropic 的 API 同样通过 tools 参数接收定义，但在处理机制上有所不同。Anthropic 目前并不强制执行 strict 模式，意味着输出的 JSON 可能偶尔不符合 Schema，尽管其最新模型（如 Claude 3.5 Sonnet）在这方面表现极佳。此外，Anthropic 的 API 不支持音频输入作为工具参数，且在 SDK 层面会将系统消息（System Messages）进行特殊的拼接处理（Hoisting），将多条系统消息合并为一条发送给模型，这是因为 Anthropic 模型仅支持单一的初始系统消息 2。

#### 3.1.2 执行环路（The Execution Loop）
原生调用的执行流程高度依赖客户端的编排代码：

- 定义注入（Definition Injection）：客户端将所有可用工具的 JSON Schema 放入 API 请求的 tools 字段。
  - 技术洞察：这意味着工具的元数据占据了宝贵的 Context Window。如果工具描述冗长，会挤占用户输入的空间，且增加 Token 成本 4。
- 决策与生成（Decision & Generation）：模型分析用户 Prompt。若判断无需调用工具，直接返回文本。若判断需要调用，模型停止生成文本，返回特定的 stop_reason（Anthropic 为 tool_use，OpenAI 为 tool_calls）。同时，模型在响应体中生成一个或多个 tool_use 块，包含唯一的 id、name 以及参数 input（JSON 对象）1。
- 本地执行（Local Execution）：客户端代码捕获到 stop_reason。客户端解析 JSON 参数。
  - 关键步骤：客户端在其运行环境（本地服务器或浏览器）中，根据函数名查找对应的实际 Python/JavaScript 函数并执行。注意，这一步完全在模型之外发生，模型处于“等待”状态。
- 结果回传（Result Feedback）：客户端获取函数执行结果（如 API 响应文本、数据库查询结果）。客户端构建一个新的消息块，类型为 tool_result，必须包含对应的 tool_use_id 以便模型将结果与请求对齐。客户端将包含历史对话、工具调用请求、工具执行结果的完整消息链再次发送给 LLM。
- 最终响应（Final Response）：LLM 读取工具结果，结合上下文，生成最终的自然语言回复 2。

### 3.2 厂商实现差异对比

| 特性 | OpenAI Function Calling | Anthropic Tool Use |
| --- | --- | --- |
| 参数字段 | tools (旧版为 functions) | tools |
| Schema 强制性 | 支持 strict: true (Schema 严格匹配) | 遵循 Schema 但无底层强制锁 (Ignored strict param) 2 |
| 并行调用 | 支持 (Parallel Function Calling) | 支持 (Parallel Tool Use) |
| 思考过程 | 倾向于直接输出 JSON | 倾向于先输出 <thinking> 链再输出工具调用 1 |
| 系统消息处理 | 支持多条 System 消息 | SDK 自动合并为单条 System 消息 2 |
| 停止原因标识 | tool_calls | tool_use 3 |

### 3.3 局限性分析
尽管原生调用非常灵活，但随着系统复杂度的提升，其弊端逐渐显现：

- 生态碎片化：每个 AI 应用都需要单独编写代码来连接 Google Drive、Slack 等服务。如果开发者更换 LLM 提供商（例如从 OpenAI 迁移到 Anthropic），由于 API 参数结构的细微差异（如 tool_calls vs tool_use），往往需要重写大量的胶水代码 1。
- 上下文膨胀（Context Bloat）：为了让模型知道有哪些工具可用，必须将所有工具的 Schema 发送给模型。当工具数量达到数百个时，光是工具定义就可能消耗数万 Token，导致延迟增加和成本激增。这迫使开发者不得不自行实现复杂的 RAG 机制来动态筛选工具 4。
- 安全边界模糊：代码在客户端本地执行。如果模型被恶意 Prompt 攻击（Prompt Injection），生成了类似 os.system("rm -rf /") 的参数，而客户端未做严格过滤，直接执行将导致灾难性后果。

## 4. 范式二：模型上下文协议 (Model Context Protocol, MCP)
为了解决原生调用中的“多对多”连接难题（即 N 个模型连接 M 个数据源需要 N*M 个适配器），Anthropic 联合多家厂商推出了 Model Context Protocol (MCP)。MCP 旨在建立一个类似于 USB-C 的通用硬件接口标准，实现 AI 应用与数据源的标准化解耦。

### 4.1 核心架构：Host-Client-Server 模型
MCP 引入了更为复杂的分布式架构，将传统的“客户端-模型”二元关系扩展为三元结构：

- MCP Host (宿主)：这是发起请求的 AI 应用程序（如 Claude Desktop, IDE, 或自定义的 Agent 系统）。Host 是用户交互的界面，它负责维持与 LLM 的会话上下文 7。
- MCP Client (客户端)：嵌入在 Host 内部的协议实现层。它负责与 MCP Server 建立连接，管理通信协议，并将 Server 暴露的能力转换为 LLM 可以理解的格式。
- MCP Server (服务端)：独立运行的进程或服务。它持有实际的数据访问权限或工具逻辑。Server 可以是一个本地运行的 Python 脚本，也可以是一个远程的 Web 服务。关键在于，Server 是无状态于 LLM 上下文的，它只负责提供能力，不关心谁在调用它 7。

### 4.2 传输层与通信协议 (The Transport Layer)
MCP 的底层通信基于 JSON-RPC 2.0 协议，支持多种传输方式，确保了极高的灵活性：

- Stdio (标准输入输出)：适用于本地进程间通信。Host 直接启动 Server 进程（如 python server.py），通过 stdin/stdout 交换 JSON 消息。这种方式延迟极低，且天然继承了 Host 的安全上下文 7。
- SSE (Server-Sent Events)：适用于远程连接。Host 通过 HTTP 连接到远程 Server，利用 SSE 实现双向的异步消息推送。这使得基于 Web 的 Agent 能够调用云端的工具服务 7。

### 4.3 核心原语：Tools, Resources 与 Prompts
MCP 不仅仅是函数调用，它定义了三种核心的能力原语（Primitives）：

- Tools (工具)：对应原生 Function Call。Server 暴露可执行的函数（如 query_database），Host 负责发现并调用。
  - 差异点：在 MCP 中，工具的 Schema 是由 Server 在运行时动态提供给 Host 的，而不是硬编码在 Host 代码中 9。
- Resources (资源)：这是 MCP 独有的概念。它允许 Server 暴露类似于文件的被动数据（如日志文件、数据库记录、API 文档）。
  - 机制：资源通过 URI（如 postgres://db/users）标识。LLM 可以像读取本地文本文件一样“读取”这些资源的内容，而无需通过函数调用去查询。这极大地简化了数据检索（RAG）的流程 10。
- Prompts (提示词)：Server 可以预定义一些常用的 Prompt 模板（如“代码审查标准”、“Bug 报告格式”）。Host 可以直接加载这些模板，确保与该 Server 交互时遵循最佳实践 10。

### 4.4 动态发现与执行流程 (Dynamic Discovery & Execution)
MCP 的执行流程体现了高度的动态性与解耦：

- 握手与能力协商 (Handshake)：Host 启动时，根据配置文件（如 claude_desktop_config.json）启动指定的 MCP Servers。双方互发 initialize 消息，协商协议版本和支持的能力集（Capabilities）11。
- 工具发现 (Discovery)：MCP Client 发送 tools/list 请求。所有连接的 Server 返回各自支持的工具列表及 Schema。
  - 技术洞察：这一步实现了“运行时注入”。Host 不需要预知 Server 有什么工具。如果 Server 更新了代码增加了新工具，Host 重启后自动获得新能力，无需修改 Host 代码 9。
- 调用路由 (Routing & Invocation)：当 LLM 决定调用某个工具（如 weather_current）时：
  - Host 识别出该工具属于哪个 MCP Server。
  - Host 向该 Server 发送 tools/call JSON-RPC 请求，包含 name 和 arguments。
  - Server 执行逻辑（如访问气象局 API），返回结果。
  - Host 将结果转发给 LLM 11。

### 4.5 代码实现范式
在 Python 生态中，fastmcp 框架极大地简化了 MCP Server 的开发。开发者只需关注业务逻辑：

```python
# MCP Server 定义示例 [13]
from mcp.server.fastmcp import FastMCP

# 创建 Server 实例
mcp = FastMCP("MathTools")

# 通过装饰器注册工具
@mcp.tool(name="calculate", description="Perform basic math")
def calculate(expression: str) -> float:
    # 实际业务逻辑
    return eval(expression)

if __name__ == "__main__":
    mcp.run()
```

这种模式下，Schema 的生成、JSON-RPC 的处理、错误的捕获均由框架自动处理，开发者获得了类似编写本地函数的体验。

### 4.6 局限性与挑战
尽管架构先进，MCP 仍面临挑战：

- 上下文压力依旧：虽然 Host 与 Server 解耦了，但最终所有工具的 Schema 依然需要被注入到 LLM 的 Prompt 中。如果连接了 10 个 Server，每个暴露 50 个工具，Token 消耗依然巨大。为此，Anthropic 提出了“采样（Sampling）”和“工具搜索（Tool Search）”的未来规划，即让模型先搜索工具，再加载定义 4。
- 生态混乱：由于标准开放，GitHub 上出现了大量质量参差不齐的 MCP Server 实现，且存在功能重叠（如多个针对 GitHub 的 Server），给用户选择带来困扰 15。

## 5. 范式三：Anthropic Skills (智能体技能)
如果说 MCP 是“工具的集合”，那么 Anthropic Skills 就是“使用工具的专家指南”。它代表了一种更高层级的抽象，将“知识（Knowledge）”与“能力（Capabilities）”封装在了一起。

### 5.1 概念定义：知识驱动的执行单元
Skill 本质上是一个包含特定领域专业知识和操作指令的文件夹。它解决的核心痛点是：模型虽然有了工具（如 MCP），但往往缺乏特定领域的上下文或流程规范，导致工具使用不当。例如，一个“代码审查 Skill”不仅包含了读取代码的工具，还包含了一份详细的《公司代码风格指南》文档。当模型执行审查时，它会强制参考这份指南。

### 5.2 物理结构与 SKILL.md 规范
一个 Skill 的核心载体是 SKILL.md 文件，其结构设计体现了精妙的 Token 经济学：

- Frontmatter (YAML)：文件头部。包含 name 和 description。
  - 作用：这是 LLM 在初始阶段唯一能看到的部分。模型根据这两个字段判断是否需要激活该 Skill。
- Body (Markdown)：文件主体。包含详细的操作步骤、代码模板、注意事项等。
  - 作用：只有当 Skill 被激活后，这部分内容才会被加载到 Context 中 16。

这种结构实现了渐进式披露（Progressive Disclosure）：模型可以携带成千上万个 Skill 的“目录”（Frontmatter），而只在需要时“打开书页”（Body），从而极大地扩展了 Agent 的能力边界而不拖累性能 18。

### 5.3 API 实现机制与 Beta 特性

#### 5.3.1 API 请求结构
要使用 Skills，必须在请求头中启用 skills-2025-10-02 和 code_execution-2025-08-25。

```json
// API 请求载荷示例 [20]
{
  "model": "claude-3-5-sonnet-...",
  "betas": ["code-execution-2025-08-25", "skills-2025-10-02"], // 必须启用 Beta
  "tools":,
  "container": { // 核心差异：通过 container 注入 Skills
    "skills":
  }
}
```

#### 5.3.2 托管与自定义 (Managed vs Custom)
- Anthropic Managed Skills：官方维护的通用能力，如 pptx（生成演示文稿）、xlsx（处理表格）。这些 Skill 直接通过简短 ID 调用，无需上传 21。
- Custom Skills：用户自定义的 Skill。需要先通过单独的 Skills API 上传 SKILL.md 或 ZIP 包，获取 skill_id 后在对话中使用。这使得企业可以将私有的业务流程固化为 Skill 资产 20。

### 5.4 执行环境：沙箱容器 (The Sandboxed VM)
Skills 的执行高度依赖于代码执行环境（Code Execution Environment）。与 MCP Server 在本地或远程服务器运行不同，Skills 通常在 Anthropic 托管的、临时的安全沙箱（Container）中运行。

- 激活：模型根据用户 Prompt 匹配到 Skill 描述，决定激活。
- 加载：系统将 SKILL.md 的 Body 内容注入上下文。
- 规划：模型阅读 Body 中的指南，规划出一段 Python 或 Bash 代码。
- 执行：模型调用 code_execution 工具。这段代码在沙箱容器中运行。
- 反馈：容器返回运行结果（或生成的文件 ID）。

安全性：由于是在隔离的容器中运行，Skills 非常适合处理不可信数据或执行可能破坏系统的操作（如文件系统操作），因为容器随用随销 23。

## 6. 三种架构的深度对比分析
本节将从数据流、上下文效率、开发维护及安全模型等关键维度，对三种技术进行横向剖析。

### 6.1 架构拓扑与控制流 (Comparison of Control Flow)

| 维度 | Native Function Call | MCP Tool Call | Anthropic Skills |
| --- | --- | --- | --- |
| 工具定义源 | Request-Time: 每次 API 请求通过 tools 字段发送完整的 Schema。 | Discovery-Time: Server 在启动时通过 JSON-RPC 告知 Host，Host 再按需注入。 | Hybrid: 初始仅加载 Frontmatter（目录），激活后加载 Body（详情）。 |
| 逻辑执行点 | Client-Side: 客户端本地代码执行，完全由 Client 控制。 | Server-Side: 独立的 Server 进程执行，Host 仅作为中继。 | Container-Side: 云端/隔离容器内的解释器执行，由模型编写代码驱动。 |
| 数据通信 | Strict API: 必须将结果转为 JSON 字符串回传 API。 | JSON-RPC: 标准化的请求/响应协议，支持二进制流（如图像）。 | Filesystem/Memory: 通过沙箱内的文件系统或变量传递中间状态。 |
| 主要角色 | Client (编排者), Model (决策者) | Host (连接者), Server (提供者) | Model (自主执行者), Container (环境) |

深度分析：原生模式是“指令-响应”的单步操作，控制权牢牢掌握在写 API 调用代码的程序员手中。MCP 模式是“委托-服务”的架构，控制权被下放到了独立的微服务（Server）中，实现了逻辑复用。Skills 模式是“自主工作流”，控制权更多地移交给了模型。模型在阅读了 Skill 文档后，像人类员工一样在沙箱中自主编写代码、调试错误、完成任务，减少了程序员的硬编码干预。

### 6.2 Token 经济学与上下文效率 (Token Economics)
- 原生 Function Call（低效）：必须预加载所有工具定义。如果有一个包含 500 个函数的 API 库，每次对话都要消耗大量 Input Token 来描述这些函数，即使通过 RAG 优化，也存在检索准确率的问题。
- MCP（中等 -> 高）：当前阶段，MCP Host 依然需要将所有连接的 Server 工具注入 Prompt，面临同样的上下文压力。但 MCP 协议设计了 sampling 机制，未来支持模型“主动询问有什么工具”，从而实现按需加载 14。
- Skills（极高）：通过文件系统的元数据索引（YAML Frontmatter），Skills 天然实现了极低开销的挂载。模型可以挂载 100 个 Skill 而几乎不增加上下文负担，只有在真正需要解决特定问题时，才会支付加载详细文档的 Token 成本。这是处理复杂、多领域任务的最佳方案 18。

### 6.3 安全模型与沙箱隔离 (Security & Sandboxing)
- 原生：风险自负。代码在 Client 本地运行，享有 Client 的所有权限。如果 Prompt Injection 成功，攻击者可能窃取本地文件。
- MCP：进程级隔离。MCP Server 运行在独立进程，可以通过容器技术限制其网络和文件访问权限。Host 与 Server 之间通过严格的 JSON 协议通信，难以通过协议实施代码注入攻击。
- Skills：环境级隔离。最安全。代码在一次性的、无状态的 Docker 容器或云端 VM 中运行。即使模型生成了恶意代码，破坏的也只是临时容器，不会影响宿主系统 23。

### 6.4 开发者体验与生态 (Developer Experience)
- 原生：高摩擦。需要手动维护 JSON Schema，容易出错。工具逻辑与业务逻辑耦合。
- MCP：模块化。开发者可以专注于编写 Python/TS 函数，框架自动处理协议细节。生态正在爆炸式增长，已出现大量针对 GitHub, Postgres, Google Drive 的现成 Server，实现了“开箱即用” 4。
- Skills：低代码/文档化。开发 Skill 更像是写技术文档（Markdown）而非写代码。这对非程序员（如业务分析师）非常友好，他们可以将业务流程直接转化为 AI 可执行的 Skill 16。

## 7. 执行过程深度仿真 (Execution Simulation)
为了直观展示三者差异，我们以“分析 GitHub 仓库 anthropics/skills 的提交活动并生成图表”这一任务为例，模拟其执行流。

### 7.1 场景一：原生 Function Call
- Setup: 开发者编写 Python 函数 get_commits(repo) 和 plot_chart(data)，并手动生成 JSON Schema 放入 API 请求。
- Round 1: 模型分析用户请求，返回 tool_use: get_commits。
- Client: 暂停模型，本地执行 requests.get 访问 GitHub API，获取 JSON 数据。
- Client: 将数据转为字符串（可能因为太长需要截断），作为 tool_result 发回模型。
- Round 2: 模型分析数据，返回 tool_use: plot_chart，传入数据点。
- Client: 本地调用 matplotlib 生成图片，保存到本地磁盘。
- Final: Client 告知模型图表已生成。

### 7.2 场景二：MCP Tool Call
- Setup: 用户安装 github-mcp-server 和 filesystem-mcp-server。
- Discovery: Host 启动时自动发现 get_commits 和 write_file 工具。
- Execution: 模型发出 tools/call 请求。Host 将请求通过 JSON-RPC 路由给 github-mcp-server 进程。
- Server Action: Server 进程（拥有预配置的 Token）访问 GitHub，返回结果。
- Data Flow: Host 将结果回传模型。模型再次调用 filesystem-mcp-server 的工具来保存分析结果。
- 差异：Host 代码完全不包含 GitHub 或绘图逻辑，全靠外部 Server 提供。

### 7.3 场景三：Anthropic Skills
- Setup: 启用 github-analyst Skill。
- Activation: 模型看到 Skill 描述，决定激活。系统加载 SKILL.md，其中包含：“步骤1：使用 gh 命令行获取数据。步骤2：使用 Python pandas 分析。步骤3：生成图表。”
- Self-Orchestration: 模型生成 Bash 代码 gh repo view...，发送给 code_execution 工具。沙箱容器运行 Bash，返回 JSON。
- 模型生成 Python 代码（import pandas, matplotlib...），在容器内直接读取刚才 Bash 生成的文件或输出。
- 容器运行 Python，生成图表文件。
- Result: 模型返回文件 ID，用户下载图表。
- 差异：整个过程模型在沙箱内自主闭环，数据不需要在 Client 和 Model 之间反复序列化传输，且利用了 Skill 文档中的专家知识（如“使用 pandas 而不是列表解析”）25。

## 8. 战略启示与结论

### 8.1 融合的趋势
我们观察到，这三种范式并非孤立存在，而是呈现出融合的趋势。例如，未来的 Skill 定义中可能会包含对 MCP 工具的引用，即模型通过阅读 Skill 文档（获取流程知识），去调用 MCP Server 提供的工具（获取原子能力），并在沙箱中整合结果。Anthropic 的 computer-use 其实就是一种标准化的、内置的 MCP Server。

### 8.2 企业架构选型建议
- 对于底层系统集成（如连接内部数据库、SaaS 平台），应优先采用 MCP。它提供了标准化的接口和良好的隔离性，有利于构建可复用的企业级工具库。
- 对于复杂业务流程自动化（如财务报表生成、代码自动重构），应采用 Skills。它允许将企业的 SOP（标准作业程序）固化为 AI 可理解的资产，并利用沙箱环境确保执行的安全性。
- 对于简单、即时的交互（如简单的计算、特定 UI 组件控制），原生 Function Call 依然是延迟最低、最直接的选择。

综上所述，原生 Function Call 是 LLM 交互的“汇编语言”，MCP 是“驱动程序标准”，而 Anthropic Skills 则是“应用程序包”。三者共同构成了从底层连接到高层智能的完整技术栈。
