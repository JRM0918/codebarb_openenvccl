from __future__ import annotations

import os
import json
import sys

from openai import OpenAI

from environment import make_env, list_tasks, Action
from graders import grade

API_BASE_URL = os.environ.get("API_BASE_URL", "https://api.openai.com/v1")
MODEL_NAME = os.environ.get("MODEL_NAME", "gpt-4o-mini")

HF_TOKEN = os.environ.get("HF_TOKEN")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")

if not HF_TOKEN and not OPENAI_API_KEY:
    print("[ERROR] Set HF_TOKEN or OPENAI_API_KEY")
    sys.exit(1)

client = OpenAI(api_key=OPENAI_API_KEY or HF_TOKEN, base_url=API_BASE_URL)

SYSTEM_PROMPT = "You are an expert code reviewer. Return JSON with issues."

def run_task(task_id):
    env = make_env(task_id)
    obs = env.reset()
    steps = 0

    print(f"START task_id={task_id}")

    while True:
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": obs.diff}
            ],
            temperature=0.2
        )

        raw = response.choices[0].message.content.strip()

        try:
            parsed = json.loads(raw)
            issues = parsed.get("issues", [])
            done = parsed.get("done", False)
        except:
            issues = []
            done = True

        action = Action(issues=issues, done=done)
        obs, reward, episode_done, _ = env.step(action)
        steps += 1

        print(f"STEP step={steps} reward={reward.value}")

        if episode_done:
            break

    final_score = grade(task_id, obs.found_issues)
    print(f"END task_id={task_id} final_score={final_score}")

def main():
    for t in list_tasks():
        run_task(t["id"])

if __name__ == "__main__":
    main()
