from agent import run_agent
from prompts import TODO_EXPERT_PROMPT,WEATHER_EXPERT_PROMPT,CALC_EXPERT_PROMPT
from tools import CALC_TOOLS,TODO_TOOLS,WEATHER_TOOLS,TODO_HANDLERS,CALC_HANDLERS,WEATHER_HANDLERS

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
            "name": "ask_todo_expert",
            "description": "把用户与待办相关的需求原样转交给待办专家：添加/查看/完成待办，以及整理周报（待办专家内置 weekly-report 技能）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {
                        "type": "string",
                        "description": "用户的原始需求，尽量保留原话，不要改写成“查询待办清单”。例如：帮我整理一下这周的周报 / 添加待办：下午买牛奶 / 查看当前待办清单"
                    }
                },
                "required": ["question"]
            },
        },
    },
]


MAIN_TOOLS = ASK_WEATHER_TOOLS + ASK_CALC_TOOLS + ASK_TODO_TOOLS

# 主agent询问天气专家的工具
def ask_weather_expert(question):
    answer = run_agent(WEATHER_EXPERT_PROMPT,WEATHER_TOOLS,WEATHER_HANDLERS,question)
    return answer if answer is not None else "天气专家暂时无法回答"

# 主agent询问计算专家的工具
def ask_calc_expert(question):
    answer = run_agent(CALC_EXPERT_PROMPT,CALC_TOOLS,CALC_HANDLERS,question)
    return answer if answer is not None else "计算专家暂时无法回答"

# 主agent询问待办专家的工具
def ask_todo_expert(question):
    answer = run_agent(TODO_EXPERT_PROMPT,TODO_TOOLS + ASK_CALC_TOOLS,{**TODO_HANDLERS, "ask_calc_expert": ask_calc_expert},question)
    return answer if answer is not None else "待办专家暂时无法回答"

HANDLERS = {
    "ask_weather_expert":ask_weather_expert,
    "ask_calc_expert":ask_calc_expert,
    "ask_todo_expert":ask_todo_expert,
}