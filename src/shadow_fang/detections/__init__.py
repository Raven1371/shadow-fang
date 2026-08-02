"""Minimal versioned native detection rule evaluator."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any


@dataclass(frozen=True)
class Rule:
    id: str
    version: str
    severity: str
    provenance: str
    kind: str
    field: str
    operator: str
    value: Any
    group_by: str | None = None
    threshold: int = 1
    window_seconds: int = 300
    sequence: tuple[Mapping[str, Any], ...] = ()
    example: bool = False


def _field(event: Mapping[str, Any], dotted: str) -> Any:
    value: Any = event
    for part in dotted.split("."):
        if not isinstance(value, Mapping):
            return None
        value = value.get(part)
    return value


def _match(value: Any, operator: str, expected: Any) -> bool:
    if operator == "eq":
        return bool(value == expected)
    if operator == "gt":
        return bool(value is not None and value > expected)
    if operator == "gte":
        return bool(value is not None and value >= expected)
    if operator == "lt":
        return bool(value is not None and value < expected)
    if operator == "lte":
        return bool(value is not None and value <= expected)
    raise ValueError(f"unsupported operator: {operator}")


def evaluate(rule: Rule, events: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    records = list(events)
    if rule.kind == "match":
        return [dict(event) for event in records if _match(_field(event, rule.field), rule.operator, rule.value)]
    if rule.kind == "threshold":
        groups: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
        for event in records:
            if _match(_field(event, rule.field), rule.operator, rule.value):
                groups[str(_field(event, rule.group_by or "id"))].append(event)
        matches: list[dict[str, Any]] = []
        for group, candidates in groups.items():
            candidates.sort(key=lambda event: str(event.get("time", "")))
            for start, first in enumerate(candidates):
                first_time = datetime.fromisoformat(str(first["time"]).replace("Z", "+00:00"))
                window_end = first_time + timedelta(seconds=rule.window_seconds)
                window = [event for event in candidates[start:] if datetime.fromisoformat(str(event["time"]).replace("Z", "+00:00")) <= window_end]
                if len(window) >= rule.threshold:
                    matches.append({"group": group, "event_ids": [event["id"] for event in window]})
                    break
        return matches
    if rule.kind == "sequence":
        cursor = 0
        matched: list[Mapping[str, Any]] = []
        for event in records:
            expected = rule.sequence[cursor]
            if all(_field(event, key) == value for key, value in expected.items()):
                matched.append(event)
                cursor += 1
                if cursor == len(rule.sequence):
                    return [{"event_ids": [event["id"] for event in matched]}]
        return []
    raise ValueError(f"unsupported rule kind: {rule.kind}")


EXAMPLE_RULES = (
    Rule("example-auth-failures", "1", "Medium", "development fixture example", "threshold", "category", "eq", "authentication_activity", "data.user", 5, 300, example=True),
    Rule("example-critical-finding", "1", "High", "development fixture example", "match", "severity", "gte", 4, example=True),
)
