"""
Graders for Code Review Assistant tasks.

Each grader takes a list of reported issues (strings) and returns a float 0.0–1.0.
Grading is deterministic: keyword matching against a curated checklist.
"""

from __future__ import annotations
from environment import TASKS


def _keyword_score(reported_issues: list[str], keyword_groups: list[list[str]]) -> float:
    """Return fraction of required issue categories found in reported_issues."""
    matched = set()
    for issue in reported_issues:
        lower = issue.lower()
        for idx, keywords in enumerate(keyword_groups):
            if idx not in matched and any(kw in lower for kw in keywords):
                matched.add(idx)
    return len(matched) / len(keyword_groups) if keyword_groups else 0.0


def grade_easy(reported_issues: list[str]) -> float:
    """
    Task: divide() with zero-check removed.
    Required categories: division by zero, guard removed, no error handling.
    Full marks for finding all 3. Partial credit per category found.
    """
    task = next(t for t in TASKS if t["id"] == "task_easy")
    score = _keyword_score(reported_issues, task["issue_keywords"])
    return round(score, 4)


def grade_medium(reported_issues: list[str]) -> float:
    """
    Task: auth module with SQL injection + weak hashing.
    Required categories: SQL injection, MD5/weak hash, no salt, timing attack.
    Weighted: SQL injection and weak hash worth more (0.35 each), others 0.15 each.
    """
    task = next(t for t in TASKS if t["id"] == "task_medium")
    keyword_groups = task["issue_keywords"]

    weights = [0.35, 0.35, 0.15, 0.15]
    score = 0.0
    for issue in reported_issues:
        lower = issue.lower()
        for idx, keywords in enumerate(keyword_groups):
            if any(kw in lower for kw in keywords):
                score += weights[idx]
                weights[idx] = 0.0  # only count once per category

    return round(min(1.0, score), 4)


def grade_hard(reported_issues: list[str]) -> float:
    """
    Task: rate limiter with race condition + IP spoofing.
    Required categories: race condition, IP spoofing, expiry/TTL bug, atomic op.
    All categories weighted equally. Bonus 0.05 if agent mentions the specific
    TOCTOU pattern (get-then-set instead of atomic incr).
    """
    task = next(t for t in TASKS if t["id"] == "task_hard")
    base = _keyword_score(reported_issues, task["issue_keywords"])

    toctou_bonus = 0.0
    combined = " ".join(reported_issues).lower()
    if "toctou" in combined or ("check" in combined and "act" in combined):
        toctou_bonus = 0.05

    return round(min(1.0, base + toctou_bonus), 4)


GRADERS = {
    "task_easy": grade_easy,
    "task_medium": grade_medium,
    "task_hard": grade_hard,
}


def grade(task_id: str, reported_issues: list[str]) -> float:
    if task_id not in GRADERS:
        raise ValueError(f"Unknown task_id: {task_id!r}. Valid: {list(GRADERS)}")
    return GRADERS[task_id](reported_issues)
