from experts import HANDLERS,MAIN_TOOLS
from agent import run_agent
from prompts import SYSTEM_PROMPT

def main():
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
    ]
    while True:
        user_input = input("\n你：").strip()

        if user_input in ("exit", "quit"):
            print("再见！")
            break

        if not user_input:
            continue

        answer = run_agent(SYSTEM_PROMPT, MAIN_TOOLS, HANDLERS, user_input, history=messages)
        if answer is not None:
            print(f"\n助手: {answer}")

if __name__ == "__main__":
    main()
