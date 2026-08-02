from shadow_fang.detections import Rule, evaluate


EVENTS = [
    {"id": "1", "time": "2026-08-02T00:00:00Z", "category": "authentication_activity", "severity": 2, "data": {"user": "alice"}},
    {"id": "2", "time": "2026-08-02T00:00:10Z", "category": "authentication_activity", "severity": 5, "data": {"user": "alice"}},
]


def test_exact_and_numeric_rules() -> None:
    exact = Rule("r1", "1", "Low", "test", "match", "category", "eq", "authentication_activity")
    numeric = Rule("r2", "1", "High", "test", "match", "severity", "gte", 4)
    assert len(evaluate(exact, EVENTS)) == 2
    assert [event["id"] for event in evaluate(numeric, EVENTS)] == ["2"]


def test_threshold_grouping() -> None:
    rule = Rule("r", "1", "Medium", "test", "threshold", "category", "eq", "authentication_activity", "data.user", 2, 60)
    assert evaluate(rule, EVENTS)[0]["event_ids"] == ["1", "2"]


def test_simple_sequence() -> None:
    rule = Rule("r", "1", "High", "test", "sequence", "", "eq", None, sequence=({"severity": 2}, {"severity": 5}))
    assert evaluate(rule, EVENTS)[0]["event_ids"] == ["1", "2"]

