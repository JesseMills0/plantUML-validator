"""Integration tests for the ``python -m validator`` command."""

import subprocess
import sys
from pathlib import Path


def test_module_cli_reports_violations() -> None:
    repository_root = Path(__file__).resolve().parent.parent
    sample = repository_root / "data" / "mutated" / "sample_R1.puml"

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "validator",
            str(sample),
            "--preset",
            "strict",
        ],
        cwd=repository_root,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "R1" in result.stdout
    assert "FAIL (" in result.stdout
    assert result.stderr == ""
