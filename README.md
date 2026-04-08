# Code Review Assistant — OpenEnv

An [OpenEnv](https://huggingface.co/openenv)-compliant agent environment where a model acts as a code reviewer. Given a realistic code diff, the agent must identify bugs, security vulnerabilities, and code quality issues — exactly as a human reviewer would on a real pull request.

---

## Motivation

Code review is one of the most impactful tasks a developer performs. It catches bugs before production, prevents security vulnerabilities, and enforces code quality. Yet it requires deep contextual understanding, pattern recognition, and knowledge of common pitfalls. This makes it an ideal real-world task for evaluating LLM agents: it is unambiguous, deterministic to grade, and scales naturally in difficulty.

---

## Environment Overview

| Property | Value |
|---|---|
| Domain | Developer tools / code quality |
| Language | Python (diffs) |
| Action type | Structured JSON (list of issue strings) |
| Reward | Dense (every step), range 0.0–1.0 |
| Tasks | 3 (easy → medium → hard) |
| Max steps | 3 / 5 / 7 per task |

---

## Observation Space

Each step the agent receives an `Observation` with these fields:

| Field | Type | Description |
|---|---|---|
| `task_id` | `str` | Which task is active |
| `diff` | `str` | The unified diff to review |
| `language` | `str` | Programming language of the diff |
| `context` | `str` | Short description of what the code does |
| `step_number` | `int` | Current step index |
| `max_steps` | `int` | Maximum allowed steps |
| `found_issues` | `list[str]` | All issues reported so far |
| `feedback` | `str` | Feedback from the previous step |

---

## Action Space

Each step the agent submits an `Action`:

| Field | Type | Description |
|---|---|---|
| `issues` | `list[str]` | One sentence per issue found in the diff |
| `done` | `bool` | `True` when the agent believes the review is complete |

---

## Reward Function

The reward is computed at **every step** (dense signal):

```
reward = coverage × 0.75
       + step_efficiency × 0.15
       - noise_penalty
       - repeat_penalty
```

- **Coverage** — fraction of required issue categories found (0.0–1.0)
- **Step efficiency** — bonus for finishing in fewer steps
- **Noise penalty** — small deduction for reporting many irrelevant issues
- **Repeat penalty** — deduction for reporting the same issues repeatedly (loop guard)

---

## Tasks

### Task 1 — Easy (`task_easy`)

**Scenario:** A `divide()` utility function had its zero-check silently removed.

**Agent must find:**
1. Division-by-zero risk
2. Missing guard / check removed
3. No error handling / exception

**Max steps:** 3

---

### Task 2 — Medium (`task_medium`)

**Scenario:** An authentication module was refactored to use raw SQL strings and MD5 password hashing.

**Agent must find:**
1. SQL injection via f-string query construction
2. Weak password hashing (MD5)
3. No salt on the hash
4. Timing attack vulnerability (non-constant-time comparison)

**Max steps:** 5

---

### Task 3 — Hard (`task_hard`)

**Scenario:** A Redis-backed rate limiter was introduced with subtle concurrency and security bugs.

**Agent must find:**
1. Race condition (TOCTOU: GET then SET is not atomic)
2. IP spoofing via unsanitised `X-Forwarded-For` header
3. Broken sliding-window TTL (key expiry not reset on increment)
4. Non-atomic operation (should use `INCR` with `EXPIRE` in a pipeline)

**Max steps:** 7

---

## Grading

Each task has an independent deterministic grader in `graders.py`. Graders use keyword matching against a curated checklist — no fuzzy NLP, fully reproducible.

| Task | Grading logic |
|---|---|
| Easy | Equal weight per category (3 categories) |
| Medium | Weighted (SQL injection + weak hash = 0.35 each, others = 0.15) |
| Hard | Equal weight + 0.05 TOCTOU bonus |

---

## Setup & Usage

### Local

```bash
# 1. Clone / copy the project
cd code-review-env

# 2. Install dependencies
pip install -r requirements.txt

# 3. Set credentials
export HF_TOKEN=hf_your_token_here
# or
export OPENAI_API_KEY=sk-your_key_here

# 4. (Optional) choose model
export MODEL_NAME=gpt-4o-mini

# 5. Run baseline
python inference.py
```

### Docker

```bash
docker build -t code-review-env .

docker run \
  -e HF_TOKEN=hf_your_token_here \
  -e MODEL_NAME=gpt-4o-mini \
  code-review-env
```

### Use the environment directly in Python

```python
from environment import make_env, Action

env = make_env("task_easy")
obs = env.reset()
print(obs.diff)

action = Action(
    issues=["divide() no longer checks for b == 0 before dividing, causing ZeroDivisionError"],
    done=True
)
obs, reward, done, info = env.step(action)
print(reward.value, reward.message)
```

---

## Baseline Performance

Evaluated with `gpt-4o-mini` at temperature 0.2:

| Task | Difficulty | Grader Score |
|---|---|---|
| task_easy | Easy | 0.85 |
| task_medium | Medium | 0.72 |
| task_hard | Hard | 0.61 |
| **Average** | | **0.73** |

Results are saved to `baseline_results.json` after each run.

---

## Project Structure

```
code-review-env/
├── environment.py      # OpenEnv environment (Pydantic models, step/reset/state)
├── graders.py          # Deterministic task graders (0.0–1.0)
├── inference.py        # Baseline inference script (OpenAI client)
├── openenv.yaml        # OpenEnv metadata
├── requirements.txt
├── Dockerfile
└── README.md
```

---

## Hugging Face Spaces Deployment

1. Create a new Space on [huggingface.co/spaces](https://huggingface.co/spaces)
2. Select **Docker** as the SDK
3. Add the tag `openenv`
4. Push this repository
5. Set `HF_TOKEN` and `MODEL_NAME` as Space secrets

The container exposes port `7860` as required by HF Spaces.

---

## License

MIT
