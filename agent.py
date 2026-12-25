import json
import openai
import os

from dotenv import load_dotenv
from openai import OpenAI
from config import MODEL,MAX_STEPS

load_dotenv()

client = OpenAI(
    api_key=os.getenv("DEEPSEEK_API_KEY"),
    base_url=os.getenv("DEEPSEEK_BASE_URL"),
)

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
                model=MODEL,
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