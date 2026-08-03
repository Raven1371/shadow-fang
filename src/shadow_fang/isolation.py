"""Portable parser-process isolation with stronger Linux resource controls."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class WorkerLimits:
    timeout_seconds: int = 300
    memory_bytes: int = 1024**3
    cpu_seconds: int = 300
    file_descriptors: int = 64
    processes: int = 1
    maximum_output_bytes: int = 16 * 1024**2

    def validate(self) -> None:
        for name, value in self.__dict__.items():
            if value <= 0:
                raise ValueError(f"{name} must be positive")


@dataclass(frozen=True)
class WorkerResult:
    status: str
    payload: dict[str, Any]
    diagnostic: str | None = None


def _linux_limits(limits: WorkerLimits) -> Any:
    if os.name != "posix":
        return None

    def apply() -> None:
        resource_module: Any = __import__("resource")
        resource_module.setrlimit(resource_module.RLIMIT_AS, (limits.memory_bytes, limits.memory_bytes))
        resource_module.setrlimit(resource_module.RLIMIT_CPU, (limits.cpu_seconds, limits.cpu_seconds))
        resource_module.setrlimit(resource_module.RLIMIT_NOFILE, (limits.file_descriptors, limits.file_descriptors))
        if hasattr(resource_module, "RLIMIT_NPROC"):
            resource_module.setrlimit(resource_module.RLIMIT_NPROC, (limits.processes, limits.processes))

    return apply


def run_parser_worker(module: str, request: dict[str, Any], *, limits: WorkerLimits = WorkerLimits()) -> WorkerResult:
    limits.validate()
    encoded = json.dumps(request, sort_keys=True, separators=(",", ":")).encode()
    if len(encoded) > limits.maximum_output_bytes:
        raise ValueError("worker request exceeds IPC limit")
    environment = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": os.environ.get("PYTHONPATH", ""),
        "PYTHONUTF8": "1",
        "SHADOW_FANG_PARSER_WORKER": "1",
    }
    with tempfile.TemporaryDirectory(prefix="shadow-fang-worker-") as temporary:
        try:
            completed = subprocess.run(
                [sys.executable, "-I", "-m", module], input=encoded, capture_output=True,
                cwd=temporary, env=environment, timeout=limits.timeout_seconds, check=False,
                preexec_fn=_linux_limits(limits), shell=False,
            )
        except subprocess.TimeoutExpired:
            return WorkerResult("timeout", {}, f"parser exceeded {limits.timeout_seconds}s timeout")
    if len(completed.stdout) > limits.maximum_output_bytes or len(completed.stderr) > limits.maximum_output_bytes:
        return WorkerResult("resource_limited", {}, "parser output exceeded IPC limit")
    if completed.returncode:
        return WorkerResult("failed", {}, f"parser exited with status {completed.returncode}")
    try:
        response = json.loads(completed.stdout)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return WorkerResult("failed", {}, "parser returned invalid structured output")
    if not isinstance(response, dict) or response.get("protocol_version") != "0.1.0":
        return WorkerResult("failed", {}, "parser protocol version mismatch")
    return WorkerResult("completed", response)


__all__ = ["WorkerLimits", "WorkerResult", "run_parser_worker"]
