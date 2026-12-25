# mini-team

多 Agent 命令行助手：在 [mini-agent](https://github.com/Xianyuyu666/mini-agent) 的单 Agent 工具循环基础上，把「Agent」抽成一个可复用的函数 `run_agent(...)`，再由一个**主管 Agent** 通过「**子 Agent 当工具**」的方式调度三个专家子 Agent（天气 / 计算 / 待办）。待办专家还接了 **Skill（技能）** 机制，并能在需要计算时把问题**转交给计算专家**（专家间 handoff）。纯 Python + DeepSeek API，不依赖 LangChain 等框架。

## 核心思路

- **一个 Agent** = `system_prompt`（人设）+ `tools`（模型看得到的工具说明书）+ `handlers`（工具名 → 函数的执行表）+ `messages`（它自己的上下文）
- **`run_agent(system_prompt, tools, handlers, user_input, history=None)`** 就是「一个 Agent 的一轮」：思考 → 调工具 → 再思考，直到拿到最终回答
- **子 Agent 当工具**：把子 Agent 包成一个函数（如 `ask_weather_expert(question)`），在内部用专家自己的人设、工具和全新上下文再调一次 `run_agent`；再把这个函数注册进主管的 `HANDLERS`，主管的模型就会像调用普通工具一样调用它
- **主管不做具体的事**：主 Agent 的 `MAIN_TOOLS` / `HANDLERS` 里只有三个「问专家」的工具，原来的 `get_weather` / `calculator` / `todo` 全部下沉给各专家
- **Skill（技能）= 按需加载的操作手册**：技能写成 `skills/<名字>/SKILL.md`（`name` / `description` 的 front matter + 正文步骤）。启动时 `skills.py` 只把 `name : description` 拼成「技能目录」注入专家提示词；模型判断任务匹配时先调 `load_skill(name)` 取回完整正文，再照着执行——正文不常驻提示词，用到才加载
- **专家间 handoff**：专家也可以把别的专家当工具。待办专家除了 `todo`、`load_skill`，还挂着 `ask_calc_expert`——遇到算完成率这类计算时，把问题转交给计算专家，由计算专家的 `calculator` 算出来

## 角色分工

| 角色 | 提示词 | 能看到的工具 | 工具执行表 handlers | 上下文 |
|---|---|---|---|---|
| 主管 Agent | `SYSTEM_PROMPT` | `ask_weather_expert`、`ask_calc_expert`、`ask_todo_expert` | 三个 `ask_*` 函数 | 全局 `messages`，跨轮保留 |
| 天气专家 | `WEATHER_EXPERT_PROMPT` | `get_weather` | `WEATHER_HANDLERS` | 每次全新（`history=None`） |
| 计算专家 | `CALC_EXPERT_PROMPT` | `calculator` | `CALC_HANDLERS` | 每次全新（`history=None`） |
| 待办专家 | `TODO_EXPERT_PROMPT`（末尾带技能目录） | `todo`、`load_skill`、`ask_calc_expert` | `TODO_HANDLERS` + `ask_calc_expert` | 每次全新（`history=None`） |

## 工作流程

### 普通请求：主管 → 专家 → 工具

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

### 带技能的请求：周报（主管 → 待办专家 → 计算专家）

```mermaid
sequenceDiagram
    participant U as 用户
    participant M as 主管 Agent
    participant TD as 待办专家
    participant CA as 计算专家

    U->>M: 帮我整理一下这周的周报
    M->>TD: ask_todo_expert（question 保留原话）
    TD->>TD: 提示词里的技能目录命中 → load_skill(weekly-report)
    TD->>TD: todo(action=list) → 数出 N=6、M=5
    TD->>CA: ask_calc_expert("6/(6+5)*100 等于多少")
    CA->>CA: calculator("6/(6+5)*100") → 54.545…
    CA-->>TD: 54.5
    TD-->>M: 按 SKILL.md 模板输出周报
    M-->>U: 汇总回复
```

几个关键点：

- **上下文隔离**：子 Agent 调 `run_agent` 时没有传 `history`，每次都是全新的 `messages`，看不到主管的聊天记录，也记不住上一次问过什么
- **每个 Agent 有自己的工具**：天气专家看不到 `calculator` / `todo`，主管也看不到 `get_weather`；`tools` 和 `handlers` 都是作为参数传进 `run_agent` 的
- **两层循环嵌套**：主管的 while 循环里执行 `ask_weather_expert`，这个函数内部又跑了一次完整的 while 循环，所以日志里能看到两层面的 `[调用工具]` / `[工具结果]`
- **`handlers` 的 key 必须等于工具说明书里的 `function.name`**，且只放模型能点名的工具入口；像 `_calc` 这种被 `calculator` 内部调用的辅助函数不需要注册
- **转交时保留原话，别改写**：`ask_todo_expert` 的 `question` 描述里写了「尽量保留原话」。描述只举「查询待办清单」的例子时，主管会把「整理周报」改写成「查询待办清单」，待办专家就看不到技能触发点了
- **合并 handlers 用 `**` 不用 `+`**：`ask_calc_expert` 定义在 `experts.py`（它需要 `run_agent`），不能挪进 `tools.py`（否则循环 import），所以待办专家写的是 `{**TODO_HANDLERS, "ask_calc_expert": ask_calc_expert}`；`dict + dict` 会 `TypeError`

## Skill 机制

`skills/weekly-report/SKILL.md` 的格式：

```markdown
---
name: weekly-report
description: 把待办完成情况整理成周报。当用户要求写周报、总结本周工作、汇报待办进度时使用。
---

# 周报生成流程

1. 调用 todo 工具，action 填 "list"，获取当前所有待办。
2. 如果没有任何待办，直接回复"当前没有待办，无法生成周报"，结束。
3. 逐条计数 …
4. 计算完成率（N/(N+M)*100），四舍五入保留一位小数。
5. 只输出周报模板 …
```

- **启动时**：`skills.py` 的 `load_skills()` 扫描 `SKILLS_DIR = BASE_DIR / "skills"` 下所有 `*/SKILL.md`，解析 front matter 里的 `name` / `description` 和正文 `body`，存进全局 `SKILLS`；格式不对的文件打印警告并跳过
- **注入提示词**：`prompts.py` 用 `build_skill_catalog(SKILLS)` 把技能列表追加到 `TODO_EXPERT_PROMPT` 末尾（只放 `name : description`）
- **运行时**：模型在技能目录里认出匹配的技能 → 调 `load_skill(name)`（注册在 `TODO_HANDLERS` 里）→ 取回正文 → 照步骤执行
- **新增技能**：在 `skills/` 下新建 `<技能名>/SKILL.md`，写好 `name`、`description`（说清什么时候用）和步骤即可，不用改代码；步骤里只应引用当前专家手里真实存在的工具名

## 模块结构

代码按职责拆成 7 个文件（外加 `skills/` 技能目录），依赖单向、无循环：

```mermaid
flowchart LR
    main["main.py<br/>CLI 主循环"] --> experts["experts.py<br/>专家封装 · MAIN_TOOLS · HANDLERS"]
    main --> agent["agent.py<br/>client + run_agent"]
    main --> prompts["prompts.py<br/>提示词"]
    experts --> agent
    experts --> prompts
    experts --> tools["tools.py<br/>底层工具 · 三张 HANDLERS"]
    agent --> config["config.py<br/>MODEL · MAX_STEPS · TODO_FILE · SKILLS_DIR"]
    tools --> config
    tools --> skills["skills.py<br/>扫描 SKILL.md · 技能目录 · load_skill"]
    prompts --> skills
    skills --> config
```

- `agent.py` 是通用引擎，只依赖 `config`，**不 import 任何 tools / experts**（工具通过参数传进来）——这是保证不循环 import 的关键
- `tools.py` 只有底层工具：三套 `XXX_TOOLS` 说明书 + 工具函数 + `WEATHER_HANDLERS` / `CALC_HANDLERS` / `TODO_HANDLERS`（`todo` + `load_skill`）
- `experts.py` 是专家封装层：`ASK_*_TOOLS` + `ask_*_expert` + `MAIN_TOOLS` + 主管 `HANDLERS`；待办专家在这里叠加 `ASK_CALC_TOOLS` 和 `ask_calc_expert`，实现专家间 handoff
- `skills.py` 负责技能：解析 `SKILL.md`、扫描目录、生成技能目录、按名字加载正文
- `prompts.py` 定义四个提示词，待办专家提示词末尾拼上技能目录
- `main.py` 是组装根：把 `experts` 的菜单/执行表、`prompts` 的提示词、`agent` 的 `run_agent` 拼起来，跑 CLI 主循环

## 功能特性

- **多 Agent 主管模式**：子 Agent 当工具挂在主管下，主管只负责判断该找哪位专家并汇总回答
- **三个专家 + 底层工具**：

  | 专家 | 主管看到的入口工具 | 专家自己的工具 | 作用 |
  |---|---|---|---|
  | 天气专家 | `ask_weather_expert` | `get_weather` | 查询指定城市天气（演示用假数据） |
  | 计算专家 | `ask_calc_expert` | `calculator` | 基于 `ast` 的安全数学表达式计算（+ - * / ** %、括号、负号） |
  | 待办专家 | `ask_todo_expert` | `todo`、`load_skill`、`ask_calc_expert` | 待办清单 add / list / done，持久化到 `todo.json`；按 `weekly-report` 技能生成周报，计算转交计算专家 |

- **Skill 机制**：`skills/weekly-report/SKILL.md` 描述周报流程；待办专家先 `load_skill` 再照做；新增技能只需在 `skills/` 下加一个 `SKILL.md`
- **专家间 handoff**：待办专家 → 计算专家（`ask_calc_expert`），技能需要精确计算时不用自己猜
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
[调用工具] ask_todo_expert {'question': '查看当前待办清单'}
[调用工具] todo {'action': 'list'}
[工具结果] 1. [ ] 周五交实验报告
2. [ ] 买牛奶和鸡蛋
3. [✓] 给妈妈打电话
...

你：帮我整理一下这周的周报
[调用工具] ask_todo_expert {'question': '帮我整理一下这周的周报'}
[调用工具] load_skill {'name': 'weekly-report'}
[工具结果] # 周报生成流程
1. 调用 todo 工具，action 填 "list"，获取当前所有待办。
...
[调用工具] todo {'action': 'list'}
[工具结果] 1. [ ] 周五交实验报告
2. [ ] 买牛奶和鸡蛋
3. [✓] 给妈妈打电话
...
[调用工具] ask_calc_expert {'question': '6/(6+5)*100 的计算结果是多少？四舍五入保留一位小数'}
[调用工具] calculator {'expression': '6/(6+5)*100'}
[工具结果] 54.54545454545454
[工具结果] 6/(6+5)*100 = 54.54545454…，四舍五入保留一位小数为 54.5
[工具结果] ## 本周周报
- 已完成（6）：给妈妈打电话、预约牙医、整理书桌、更新简历、交水电费、备份手机照片
- 未完成（5）：周五交实验报告、买牛奶和鸡蛋、取快递、跑步 5 公里、看完《三体》第三章
- 完成率：54.5%

助手: 本周周报已经整理好了 👇
**已完成（6项）**：给妈妈打电话、预约牙医、整理书桌、更新简历、交水电费、备份手机照片
**未完成（5项）**：周五交实验报告、买牛奶和鸡蛋、取快递、跑步 5 公里、看完《三体》第三章
**完成率：54.5%**
```

## 项目结构

```
mini-team/
├── main.py          # 入口：CLI 主循环（input → run_agent，维护主管多轮 messages）
├── agent.py         # OpenAI client + 通用 run_agent 引擎
├── experts.py       # 三位专家封装（ask_*_expert）、ASK_*_TOOLS、MAIN_TOOLS、主管 HANDLERS
├── tools.py         # 底层工具（get_weather / calculator / todo / load_skill）的说明书与函数、三张 HANDLERS
├── prompts.py       # 主管与三位专家的提示词（待办专家末尾拼技能目录）
├── skills.py        # 技能解析与加载：扫描 skills/*/SKILL.md、生成技能目录、load_skill
├── config.py        # MODEL、MAX_STEPS、TODO_FILE、SKILLS_DIR（基于 __file__ 的绝对路径）
├── skills/
│   └── weekly-report/
│       └── SKILL.md # weekly-report 技能：把待办整理成周报的步骤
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
| `v1.0.0` 后 | refactor: 拆分为 config / prompts / agent / tools / experts / main 六个模块（`0ec6630`） |
| `v1.1`| feat: 新增 Skill 机制（`skills.py`、`skills/weekly-report/SKILL.md`、`load_skill` 工具）与待办专家 → 计算专家的 handoff |