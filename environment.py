"""
Code Review Assistant — OpenEnv Environment
Agent reviews code diffs and identifies bugs, style issues, and security problems.
"""

from __future__ import annotations
import copy
import time
from typing import Any

from pydantic import BaseModel, Field


# ─────────────────────────── Pydantic models ────────────────────────────────

class Observation(BaseModel):
    task_id: str
    diff: str
    language: str
    context: str
    step_number: int
    max_steps: int
    found_issues: list[str] = Field(default_factory=list)
    feedback: str = ""


class Action(BaseModel):
    issues: list[str] = Field(
        description="List of issue descriptions found in the diff. "
                    "Each string should describe one specific problem."
    )
    done: bool = Field(
        default=False,
        description="Set to True when you believe the review is complete."
    )


class Reward(BaseModel):
    value: float = Field(ge=0.0, le=1.0)
    breakdown: dict[str, float] = Field(default_factory=dict)
    message: str = ""


# ─────────────────────────── Task definitions ───────────────────────────────

TASKS: list[dict[str, Any]] = [
    {
        "id": "task_easy",
        "difficulty": "easy",
        "language": "python",
        "context": "A utility function that divides two numbers.",
        "diff": """\
--- a/utils.py
+++ b/utils.py
@@ -1,6 +1,6 @@
 def divide(a, b):
-    if b == 0:
-        raise ValueError("Cannot divide by zero")
-    return a / b
+    return a / b
+
+result = divide(10, 0)
+print(result)
""",
        "required_issues": [
            "division by zero",
            "zero check removed",
            "no error handling",
        ],
        "issue_keywords": [
            ["zero", "division", "divide"],
            ["zero", "check", "guard", "removed", "missing"],
            ["error", "exception", "handling", "raises"],
        ],
        "max_steps": 3,
    },
    {
        "id": "task_medium",
        "difficulty": "medium",
        "language": "python",
        "context": "User authentication module for a web application.",
        "diff": """\
--- a/auth.py
+++ b/auth.py
@@ -1,18 +1,18 @@
 import hashlib
+import os

 def hash_password(password: str) -> str:
-    salt = os.urandom(16)
-    key = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 100000)
-    return salt.hex() + ':' + key.hex()
+    return hashlib.md5(password.encode()).hexdigest()

 def check_login(username: str, password: str, db) -> bool:
-    user = db.get_user(username)
-    if user is None:
-        return False
-    stored_hash = user['password_hash']
-    return verify_password(password, stored_hash)
+    query = f"SELECT * FROM users WHERE username='{username}' AND password='{hash_password(password)}'"
+    result = db.execute(query)
+    return len(result) > 0

 def get_user_data(user_id: int, db) -> dict:
-    return db.get_by_id(user_id)
+    query = f"SELECT * FROM users WHERE id={user_id}"
+    return db.execute(query)[0]
""",
        "required_issues": [
            "sql injection",
            "weak hashing md5",
            "no salt",
            "timing attack",
        ],
        "issue_keywords": [
            ["sql", "injection", "f-string", "query", "format"],
            ["md5", "weak", "hash", "insecure", "broken"],
            ["salt", "unsalted", "pbkdf2", "removed"],
            ["timing", "constant.time", "compare", "side.channel"],
        ],
        "max_steps": 5,
    },
    {
        "id": "task_hard",
        "difficulty": "hard",
        "language": "python",
        "context": "Rate limiter middleware for a public API.",
        "diff": """\
--- a/rate_limiter.py
+++ b/rate_limiter.py
@@ -1,40 +1,35 @@
 import time
-import threading
-from collections import defaultdict
+import redis

-_lock = threading.Lock()
-_requests: dict[str, list[float]] = defaultdict(list)
-WINDOW = 60  # seconds
-MAX_REQUESTS = 100

 class RateLimiter:
-    def __init__(self, max_requests: int = MAX_REQUESTS, window: int = WINDOW):
+    def __init__(self, redis_client, max_requests: int = 100, window: int = 60):
+        self.redis = redis_client
         self.max_requests = max_requests
         self.window = window

     def is_allowed(self, client_id: str) -> bool:
-        now = time.time()
-        with _lock:
-            timestamps = _requests[client_id]
-            timestamps[:] = [t for t in timestamps if now - t < self.window]
-            if len(timestamps) >= self.max_requests:
-                return False
-            timestamps.append(now)
-            return True
-
-    def reset(self, client_id: str) -> None:
-        with _lock:
-            _requests.pop(client_id, None)
+        key = f"rl:{client_id}"
+        count = self.redis.get(key)
+        if count is None:
+            self.redis.set(key, 1, ex=self.window)
+            return True
+        if int(count) >= self.max_requests:
+            return False
+        self.redis.incr(key)
+        return True

 def get_client_id(request) -> str:
-    forwarded = request.headers.get('X-Forwarded-For')
-    if forwarded:
-        return forwarded.split(',')[0].strip()
-    return request.remote_addr
+    return request.headers.get('X-Forwarded-For', request.remote_addr)
""",
        "required_issues": [
            "race condition redis",
            "ip spoofing x-forwarded-for",
            "no expiry reset on increment",
            "missing atomic operation",
        ],
        "issue_keywords": [
            ["race", "atomic", "incr", "set", "toctou", "check.then.act"],
            ["spoofing", "x-forwarded", "trusted", "proxy", "forge", "ip"],
            ["expiry", "ttl", "reset", "window", "sliding", "expire"],
            ["atomic", "pipeline", "transaction", "lua", "incr"],
        ],
        "max_steps": 7,
    },
]


# ─────────────────────────── Environment class ──────────────────────────────

class CodeReviewEnv:
    """
    OpenEnv-compliant Code Review Assistant environment.

    The agent receives a code diff and must identify real bugs,
    security vulnerabilities, and code quality issues.
    """

    metadata = {
        "name": "code-review-assistant",
        "version": "1.0.0",
        "description": "Agent reviews code diffs and finds bugs/security issues.",
        "author": "hackathon-submission",
        "tags": ["openenv", "code-review", "security", "developer-tools"],
    }

    def __init__(self, task_id: str | None = None):
        self._task_id = task_id
        self._task: dict[str, Any] = {}
        self._step_number = 0
        self._found_issues: list[str] = []
        self._done = False
        self._start_time: float = 0.0

    # ── OpenEnv interface ──────────────────────────────────────────────────

    def reset(self) -> Observation:
        if self._task_id is None:
            task = TASKS[0]
        else:
            task = next((t for t in TASKS if t["id"] == self._task_id), TASKS[0])

        self._task = copy.deepcopy(task)
        self._step_number = 0
        self._found_issues = []
        self._done = False
        self._start_time = time.time()

        return Observation(
            task_id=self._task["id"],
            diff=self._task["diff"],
            language=self._task["language"],
            context=self._task["context"],
            step_number=0,
            max_steps=self._task["max_steps"],
            found_issues=[],
            feedback="Review the diff carefully and report all issues you find.",
        )

    def step(self, action: Action) -> tuple[Observation, Reward, bool, dict]:
        if self._done:
            raise RuntimeError("Episode is done. Call reset() to start a new one.")

        self._step_number += 1

        # Accumulate newly reported issues
        for issue in action.issues:
            if issue not in self._found_issues:
                self._found_issues.append(issue)

        reward = self._compute_reward(action)
        done = action.done or self._step_number >= self._task["max_steps"]
        self._done = done

        obs = Observation(
            task_id=self._task["id"],
            diff=self._task["diff"],
            language=self._task["language"],
            context=self._task["context"],
            step_number=self._step_number,
            max_steps=self._task["max_steps"],
            found_issues=list(self._found_issues),
            feedback=reward.message,
        )

        info = {
            "reward_breakdown": reward.breakdown,
            "elapsed_seconds": round(time.time() - self._start_time, 2),
        }

        return obs, reward, done, info

    def state(self) -> dict[str, Any]:
        return {
            "task_id": self._task.get("id"),
            "difficulty": self._task.get("difficulty"),
            "step_number": self._step_number,
            "max_steps": self._task.get("max_steps"),
            "found_issues": list(self._found_issues),
            "done": self._done,
        }

    # ── Reward logic ───────────────────────────────────────────────────────

    def _compute_reward(self, action: Action) -> Reward:
        keyword_groups = self._task["issue_keywords"]
        n_required = len(keyword_groups)

        # Which required issue categories have been matched?
        matched = set()
        for issue_text in self._found_issues:
            text_lower = issue_text.lower()
            for idx, keywords in enumerate(keyword_groups):
                if idx not in matched and any(kw in text_lower for kw in keywords):
                    matched.add(idx)

        coverage = len(matched) / n_required if n_required > 0 else 0.0

        # Step efficiency bonus: fewer steps = better
        steps_used = self._step_number
        max_steps = self._task["max_steps"]
        efficiency = max(0.0, (max_steps - steps_used) / max_steps)

        # Noise penalty: penalise excessive irrelevant issues
        n_reported = len(self._found_issues)
        noise_penalty = max(0.0, (n_reported - n_required * 2) * 0.05)

        # Infinite-loop guard: penalise re-reporting same issues repeatedly
        repeat_penalty = 0.0
        if n_reported > n_required * 3:
            repeat_penalty = 0.15

        raw = coverage * 0.75 + efficiency * 0.15 - noise_penalty - repeat_penalty
        value = round(max(0.0, min(1.0, raw)), 4)

        remaining = [
            self._task["required_issues"][i]
            for i in range(n_required)
            if i not in matched
        ]
        feedback = (
            f"Found {len(matched)}/{n_required} required issue categories. "
            + (f"Still missing: {', '.join(remaining)}." if remaining else "All issues found!")
        )

        return Reward(
            value=value,
            breakdown={
                "coverage": round(coverage * 0.75, 4),
                "efficiency_bonus": round(efficiency * 0.15, 4),
                "noise_penalty": round(-noise_penalty, 4),
                "repeat_penalty": round(-repeat_penalty, 4),
            },
            message=feedback,
        )


# ─────────────────────────── Task registry ──────────────────────────────────

def list_tasks() -> list[dict[str, str]]:
    return [
        {"id": t["id"], "difficulty": t["difficulty"], "language": t["language"]}
        for t in TASKS
    ]


def make_env(task_id: str | None = None) -> CodeReviewEnv:
    return CodeReviewEnv(task_id=task_id)
