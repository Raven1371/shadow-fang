import pytest

from shadow_fang.isolation import WorkerLimits, run_parser_worker


def test_worker_limits_reject_unbounded_values() -> None:
    with pytest.raises(ValueError):
        WorkerLimits(timeout_seconds=0).validate()


def test_invalid_worker_output_fails_closed() -> None:
    result = run_parser_worker("this_module_does_not_exist", {}, limits=WorkerLimits(timeout_seconds=2))
    assert result.status == "failed"
    assert result.payload == {}
