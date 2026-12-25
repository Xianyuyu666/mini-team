# mini-team

多 Agent 命令行助手：在 [mini-agent](https://github.com/Xianyuyu666/mini-agent) 的单 Agent 工具循环基础上，把「Agent」抽成一个可复用的函数 `run_agent(...)`，再由一个**主管 Agent** 通过「**子 Agent 当工具**」的方式调度三个专家子 Agent（天气 / 计算 / 待办）。纯 Python + DeepSeek API，不依赖 LangChain 等框架。

## 核心思路

- **一个 Agent** = `system_prompt`（人设）+ `tools`（模型看得到的工具说明书）+ `handlers`（工具名 → 函数的执行表）+ `messages`（它自己的上下文）
- **`run_agent(system_prompt, tools, handlers, user_input, history=None)`** 就是「一个 Agent 的一轮」：思考 → 调工具 → 再思考，直到拿到最终回答
- **子 Agent 当工具**：把子 Agent 包成一个函数（如 `ask_weather_expert(question)`），在内部用专家自己的人设、工具和全新上下文再调一次 `run_agent`；再把这个函数注册进主管的 `HANDLERS`，主管的模型就会像调用普通工具一样调用它
- **主管不做具体的事**：主 Agent 的 `MAIN_TOOLS` / `HANDLERS` 里只有三个「问专家」的工具，原来的 `get_weather` / `calculator` / `todo` 全部下沉给各专家

## 角色分工

| 角色 | 提示词 | 能看到的工具 | 工具执行表 handlers | 上下文 |
|---|---|---|---|---|
| 主管 Agent | `SYSTEM_PROMPT` | `ask_weather_expert`、`ask_calc_expert`、`ask_todo_expert` | 三个 `ask_*` 函数 | 全局 `messages`，跨轮保留 |
| 天气专家 | `WEATHER_EXPERT_PROMPT` | `get_weather` | `WEATHER_HANDLERS` | 每次全新（`history=None`） |
| 计算专家 | `CALC_EXPERT_PROMPT` | `calculator` | `CALC_HANDLERS` | 每次全新（`history=None`） |
| 待办专家 | `TODO_EXPERT_PROMPT` | `todo` | `TODO_HANDLERS` | 每次全新（`history=None`） |

## 工作流程

```mermaid
sequenceDiagram
    participant U as 用户
    participant M as 主管 Agent（主 run_agent）
    participant E as 专家子 Agent（内层 run_agent）
    participant T as 专家自己的工具

    U->>M: 输入问题（例：厦门今天天气怎么样）
    M->>M: 模型只看到三个 ask_* 工具
    M->>E: tool_call: ask_weather_expert(question)
    Note over E: 全新 run_agent：<br/>天气专家人设 + WEATHER_TOOLS + 全新 messages
    E->>T: tool_call: get_weather(city)
    T-->>E: 厦门:晴，15℃，微风
    E-->>M: 专家最终回答（作为工具结果回填主管 messages）
    M-->>U: 主管组织最终答复并打印
```

几个关键点：

- **上下文隔离**：子 Agent 调 `run_agent` 时没有传 `history`，每次都是全新的 `messages`，看不到主管的聊天记录，也记不住上一次问过什么
- **每个 Agent 有自己的工具**：天气专家看不到 `calculator` / `todo`，主管也看不到 `get_weather`；`tools` 和 `handlers` 都是作为参数传进 `run_agent` 的
- **两层循环嵌套**：主管的 while 循环里执行 `ask_weather_expert`，这个函数内部又跑了一次完整的 while 循环，所以日志里能看到两层面的 `[调用工具]` / `[工具结果]`
- **`handlers` 的 key 必须等于工具说明书里的 `function.name`**，且只放模型能点名的工具入口；像 `_calc` 这种被 `calculator` 内部调用的辅助函数不需要注册

## 模块结构

代码按职责拆成 6 个文件，依赖单向、无循环：

```mermaid
flowchart LR
    main["main.py<br/>CLI 主循环"] --> experts["experts.py<br/>专家封装 · MAIN_TOOLS · HANDLERS"]
    main --> agent["agent.py<br/>client + run_agent"]
    main --> prompts["prompts.py<br/>提示词"]
    experts --> agent
    experts --> prompts
    experts --> tools["tools.py<br/>三个底层工具 · 三张 HANDLERS"]
    agent --> config["config.py<br/>MODEL · MAX_STEPS · TODO_FILE"]
    tools --> config
```

- `agent.py` 是通用引擎，只依赖 `config`，**不 import 任何 tools / experts**（工具通过参数传进来）——这是保证不循环 import 的关键
- `tools.py` 只有底层工具：三套 `XXX_TOOLS` 说明书 + 工具函数 + `WEATHER_HANDLERS` / `CALC_HANDLERS` / `TODO_HANDLERS`
- `experts.py` 是专家封装层：`ASK_*_TOOLS` + `ask_*_expert` + `MAIN_TOOLS` + 主管 `HANDLERS`
- `main.py` 是组装根：把 `experts` 的菜单/执行表、`prompts` 的提示词、`agent` 的 `run_agent` 拼起来，跑 CLI 主循环

## 功能特性

- **多 Agent 主管模式**：子 Agent 当工具挂在主管下，主管只负责判断该找哪位专家并汇总回答
- **三个专家 + 底层工具**：

  | 专家 | 主管看到的入口工具 | 专家自己的工具 | 作用 |
  |---|---|---|---|
  | 天气专家 | `ask_weather_expert` | `get_weather` | 查询指定城市天气（演示用假数据） |
  | 计算专家 | `ask_calc_expert` | `calculator` | 基于 `ast` 的安全数学表达式计算（+ - * / ** %、括号、负号） |
  | 待办专家 | `ask_todo_expert` | `todo` | 待办清单 add / list / done，持久化到 `todo.json` |

- **多轮对话**：主管的 `messages` 跨轮保留（`history=messages`），能记住之前聊过的内容
- **健壮性**（继承自 mini-agent）：
  - 工具执行出错 → `工具执行失败: …` 回填给模型，程序不崩溃
  - API 异常 → 统一捕获并回滚本轮 `messages`
  - `MAX_STEPS = 8` 最大步数保护，防止模型反复调工具停不下来

## 快速开始

环境：Python 3.10+（开发使用 3.13）；需要一个 DeepSeek API key（[platform.deepseek.com](https://platform.deepseek.com)）

```bash
git clone https://github.com/Xianyuyu666/mini-team.git
cd mini-team

python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
```

在项目根目录新建 `.env`：

```ini
DEEPSEEK_API_KEY=你的key
DEEPSEEK_BASE_URL=https://api.deepseek.com
```

运行：

```bash
python main.py
```

输入问题回车即可对话，输入 `exit` 或 `quit` 退出。

## 示例对话

```
你：计算 (12 + 8) * 3 等于多少
[调用工具] ask_calc_expert {'question': '(12 + 8) * 3 的计算结果是多少'}
[调用工具] calculator {'expression': '(12 + 8) * 3'}
[工具结果] 60
[工具结果] (12 + 8) * 3 = 60

助手: (12 + 8) × 3 = 60

你：厦门今天天气怎么样
[调用工具] ask_weather_expert {'question': '厦门今天天气怎么样'}
[调用工具] get_weather {'city': '厦门'}
[工具结果] 厦门:晴，15℃，微风
[工具结果] 厦门今天晴，气温15℃，微风。

助手: 厦门今天天气晴朗，气温在15℃左右，有微风，天气不错，出门记得带件外套。

你：查看当前待办清单
[调用工具] ask_todo_expert {'question': '查询当前待办清单'}
[调用工具] todo {'action': 'list'}
[工具结果] 1. [✓] 买牛奶
2. [ ] 周二去买文具
...
```

## 项目结构

```
mini-team/
├── main.py          # 入口：CLI 主循环（input → run_agent，维护主管多轮 messages）
├── agent.py         # OpenAI client + 通用 run_agent 引擎
├── experts.py       # 三位专家封装（ask_*_expert）、ASK_*_TOOLS、MAIN_TOOLS、主管 HANDLERS
├── tools.py         # 三个底层工具（get_weather / calculator / todo）的说明书与函数、三张 HANDLERS
├── prompts.py       # 主管与三位专家的提示词
├── config.py        # MODEL、MAX_STEPS、TODO_FILE（基于 __file__ 的绝对路径）
├── README.md        # 项目说明
├── requirements.txt # 依赖：openai、python-dotenv
├── .gitignore       # 忽略 .env / .venv / .idea / todo.json
├── .env             # 本地密钥（不入库，需自己创建）
└── todo.json        # 运行后生成的待办数据（不入库）
```

## 演进过程（mini-agent → mini-team）

| 提交 | 内容 |
|---|---|
| `73ad17e` | chore: 从 mini-agent 拷贝起点代码 |
| `359905b` | refactor: 把工具循环抽成 `run_agent` 函数 |
| `90875ab` | feat: 新增天气专家子 Agent，以工具形式挂在主 Agent 下 |
| `e8608a0` | feat: 新增计算专家与待办专家，主 Agent 变为纯主管 |
| `v1.0.0` | 修正 `ask_*` 工具 schema、补全 README |
| `v1.0.0` 后 | refactor: 拆分为 config / prompts / agent / tools / experts / main 六个模块 |