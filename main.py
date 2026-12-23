import ast
import os
import json

import openai
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(
    api_key=os.getenv("DEEPSEEK_API_KEY"),
    base_url=os.getenv("DEEPSEEK_BASE_URL"),
)

# 工具列表
WEATHER_TOOLS = [
    {
        "type":"function",
        "function":{
            "name":"get_weather",
            "description":"查询指定城市的天气",
            "parameters":{
                "type":"object",
                "properties":{
                    "city":{
                        "type":"string",
                        "description":"城市名，例如：厦门"
                    }
                },
                "required":["city"]
            },
        },
    },
]

CALC_TOOLS = [
    {
        "type": "function",
        "function": {
            "name":"calculator",
            "description":"计算数学表达式，使用 Python 语法：支持 + - * / **（乘方）% （取余）和括号",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression":{
                        "type": "string",
                        "description":"数学表达式，例如:(12+8)*3、2**10、100%7",
                    }
                },
            },
            "required":["expression"]
        },
    },
]

TODO_TOOLS = [
    {
        "type": "function",
        "function": {
            "name":"todo",
            "description":"管理待办清单：添加待办、查看待办列表、把某条待办标记为已完成",
            "parameters":{
                "type":"object",
                "properties":{
                    "action":{
                        "type":"string",
                        "enum":["add","list","done"],
                        "description":"操作类型：add 添加 / list 列出全部 / done 标记完成",
                    },
                    "task":{
                        "type":"string",
                        "description":"待办内容,仅action=add的时候填写",
                    },
                    "index":{
                        "type":"integer",
                        "description": "待办序号，从 1 开始，仅 action=done 时填写，先 list 看序号",
                    }
                },
                "required":["action"],
            },
        },
    },
]

# 提示词
SYSTEM_PROMPT = "你是一个简洁、友好的中文助手。天气、数学计算、待办相关的问题分别交给对应的专家工具处理。"
WEATHER_EXPERT_PROMPT = (
    "你是天气专家。只回答天气相关的问题；回答前必须调用 get_weather 工具查询，"
    "不要编造天气数据，回答简洁。"
)
CALC_EXPERT_PROMPT = (
    "你是计算专家，只回答python语法的数学表达式计算相关问题，回答前必须调用 calculator 工具查询。"
    "不要自己猜测计算，只能用工具算出结果，回答简洁"
)
TODO_EXPERT_PROMPT = (
    "你是管理待办的专家，只回答管理待办相关的问题，回答前必须调用todo 工具进行操作。"
)

# 给主agent使用的工具说明
ASK_WEATHER_TOOLS = [
    {
        "type":"function",
        "function":{
            "name":"ask_weather_expert",
            "description":"向天气专家提问，任何和天气有关的问题都交给它处理",
            "parameters":{
                "type":"object",
                "properties":{
                    "question":{
                        "type":"string",
                        "description":"要转交给天气专家的完整问题，例如：厦门今天天气怎么样"
                    },
                },
                "required":["question"],
            },
        },
    },
]

ASK_CALC_TOOLS = [
    {
        "type": "function",
        "function": {
            "name":"ask_calc_expert",
            "description":"向计算专家提问，任何有关Python语法的数学表达式计算问题都交给他处理",
            "parameters": {
                "type": "object",
                "properties": {
                    "question":{
                        "type": "string",
                        "description":"数学表达式问题，例如:(12+8)*3、2**10、100%7 的计算结果是什么",
                    }
                },
                "required":["question"],
            },
        },
    },
]

ASK_TODO_TOOLS = [
    {
        "type": "function",
        "function": {
            "name":"ask_todo_expert",
            "description":"询问待办专家，让他执行一些待办相关操作",
            "parameters":{
                "type":"object",
                "properties":{
                    "question":{
                        "type":"string",
                        "description":"一些需要让待办专家执行的事情，例如: 添加待办:下午买牛奶、已完成待办:下午买牛奶、查询当前待办清单"
                    }
                },
                "required":["question"],
            },
        },
    },
]

MAIN_TOOLS = ASK_WEATHER_TOOLS + ASK_CALC_TOOLS + ASK_TODO_TOOLS

# 主agent询问天气专家的工具
def ask_weather_expert(question):
    answer = run_agent(WEATHER_EXPERT_PROMPT,WEATHER_TOOLS,{"get_weather":get_weather},question,)
    return answer if answer is not None else "天气专家暂时无法回答"

# 主agent询问计算专家的工具
def ask_calc_expert(question):
    answer = run_agent(CALC_EXPERT_PROMPT,CALC_TOOLS,{"calculator":calculator},question,)
    return answer if answer is not None else "计算专家暂时无法回答"

# 主agent询问待办专家的工具
def ask_todo_expert(question):
    answer = run_agent(TODO_EXPERT_PROMPT,TODO_TOOLS,{"todo":todo},question)
    return answer if answer is not None else "待办专家暂时无法回答"

# 查询天气工具函数
def get_weather(city):
    return f"{city}:晴，15℃，微风"

# 计算器工具函数
def calculator(expression):
    tree = ast.parse(expression, mode="eval")
    return str(_calc(tree.body))

def _calc(node):
    if isinstance(node,ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node,ast.BinOp):
        left = _calc(node.left)
        right = _calc(node.right)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.Pow):
            return left ** right
        if isinstance(node.op, ast.Mod):
            return left % right
    if isinstance(node,ast.UnaryOp) and isinstance(node.op,ast.USub):
        return -_calc(node.operand)
    raise ValueError("不支持的表达式")

# 待办工具函数
TODO_FILE = "todo.json"

# 读取待办文件
def _load_todos():
    if not os.path.exists(TODO_FILE):
        return []
    with open(TODO_FILE,"r",encoding="utf-8") as f:
        return json.load(f)

# 保存待办文件
def _save_todos(todos):
    with open(TODO_FILE,"w",encoding="utf-8") as f:
        json.dump(todos,f,ensure_ascii=False,indent=2)

def todo(action,task = "",index = 0):
    todos =_load_todos()

    if action == "add":
        if not task:
            return "失败: task 不能为空"
        todos.append({"task":task,"done":False})
        _save_todos(todos)
        return f"已添加待办：{task}"

    if action == "list":
        if not todos:
            return "当前没有待办事项"
        lines = []
        for i,item in enumerate(todos,start = 1):
            mark = "✓" if item["done"] else " "
            lines.append(f"{i}. [{mark}] {item['task']}")
        return "\n".join(lines) # 列表内容用"\n"连起来

    if action == "done":
        if index < 1 or index > len(todos):
            return f"失败，没有第{index}条待办"
        todos[index - 1]["done"] = True
        _save_todos(todos)
        return f"已完成: {todos[index - 1]['task']}"

    return f"失败：未知的 action:{action}"

# 运行某个agent
def run_agent(system_prompt, tools, handlers, user_input, history=None):
    if history is None:
        messages = [{"role": "system", "content": system_prompt}]
    else:
        messages = history

    turn_start = len(messages)
    messages.append({"role": "user", "content": user_input})

    steps = 0
    try:
        while True:
            if steps >= MAX_STEPS:
                print(f"\n[已达到最大步数 {MAX_STEPS}，强制结束本轮]")
                del messages[turn_start:]
                return None

            steps += 1
            response = client.chat.completions.create(
                model="deepseek-flash",
                messages=messages,
                tools=tools,
            )

            msg = response.choices[0].message
            messages.append(msg)

            if not msg.tool_calls:
                return msg.content

            for tool_call in msg.tool_calls:
                name = tool_call.function.name
                args = json.loads(tool_call.function.arguments)
                print(f"[调用工具] {name} {args}")

                func = handlers.get(name)

                if func is None:
                    result = f"没有名为{name}的工具"
                else:
                    try:
                        result = func(**args)
                    except Exception as e:
                        result = f"工具执行失败: {e}"

                print(f"[工具结果] {result}")

                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": result,
                })
    except openai.AuthenticationError:
        print("\nAPI key 无效，请检查 .env 里的 DEEPSEEK_API_KEY。")
        raise SystemExit
    except openai.APIError as e:
        print(f"\n请求出错：{e}")
        del messages[turn_start:]
        return None

# 主agent
MAX_STEPS = 8
messages = [
    {"role": "system", "content": SYSTEM_PROMPT},
]
HANDLERS = {
    "ask_weather_expert":ask_weather_expert,
    "ask_calc_expert":ask_calc_expert,
    "ask_todo_expert":ask_todo_expert,
}

while True:
    user_input = input("\n你：").strip()

    if user_input in ("exit", "quit"):
        print("再见！")
        break

    if not user_input:
        continue

    answer = run_agent(SYSTEM_PROMPT, MAIN_TOOLS, HANDLERS, user_input,history=messages)
    if answer is not None:
        print(f"\n助手: {answer}")
