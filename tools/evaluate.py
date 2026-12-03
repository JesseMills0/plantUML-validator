"""Evaluate valid and mutated diagrams under the lenient and strict presets."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from validator.parser import ParseError, parse_file
from validator.rules import RULES
from validator.validate import validate_rules


@dataclass(frozen=True)
class EvaluationResult:
    dataset: str
    filename: str
    preset: str
    expected_rule_ids: tuple[str, ...]
    actual_rule_ids: tuple[str, ...]
    error: str | None = None

    @property
    def passed(self) -> bool:
        return self.error is None and self.actual_rule_ids == self.expected_rule_ids


def _load_presets(config_dir: Path) -> dict[str, tuple[str, ...]]:
    presets: dict[str, tuple[str, ...]] = {}
    for preset_name in ("lenient", "strict"):
        path = config_dir / f"{preset_name}.yaml"
        with path.open(encoding="utf-8") as stream:
            data: Any = yaml.safe_load(stream)
        if not isinstance(data, dict):
            raise ValueError(f"{path} must contain a YAML mapping")
        enabled = data.get("enabled")
        if not isinstance(enabled, list) or not all(
            isinstance(rule_id, str) for rule_id in enabled
        ):
            raise ValueError(f"{path} must define 'enabled' as a list of rule IDs")
        if len(set(enabled)) != len(enabled):
            raise ValueError(f"{path} contains duplicate enabled rule IDs")
        unknown = [rule_id for rule_id in enabled if rule_id not in RULES]
        if unknown:
            raise ValueError(
                f"{path} enables unknown rule(s): " + ", ".join(unknown)
            )
        presets[preset_name] = tuple(enabled)
    return presets


def _load_manifest(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as stream:
        data: Any = json.load(stream)
    if not isinstance(data, dict) or not isinstance(data.get("variants"), list):
        raise ValueError(f"{path} must contain a 'variants' list")

    records: list[dict[str, str]] = []
    for index, record in enumerate(data["variants"]):
        if not isinstance(record, dict):
            raise ValueError(f"{path}: variant {index} must be an object")
        source = record.get("source")
        filename = record.get("file")
        rule_id = record.get("rule_id")
        if not all(isinstance(value, str) and value for value in (source, filename, rule_id)):
            raise ValueError(
                f"{path}: variant {index} needs non-empty source, file, and rule_id"
            )
        if Path(filename).name != filename or not filename.endswith(".puml"):
            raise ValueError(f"{path}: unsafe or invalid variant filename {filename!r}")
        if rule_id not in RULES:
            raise ValueError(f"{path}: unknown rule ID {rule_id!r}")
        records.append({"source": source, "file": filename, "rule_id": rule_id})
    return records


def evaluate(
    valid_dir: Path,
    mutated_dir: Path,
    config_dir: Path,
    manifest_path: Path | None = None,
) -> list[EvaluationResult]:
    """Compare actual rule IDs with expected results for every diagram/preset."""
    for directory in (valid_dir, mutated_dir, config_dir):
        if not directory.is_dir():
            raise FileNotFoundError(f"directory does not exist: {directory}")

    valid_files = sorted(valid_dir.glob("*.puml"))
    if not valid_files:
        raise ValueError(f"no valid .puml diagrams found in {valid_dir}")

    presets = _load_presets(config_dir)
    manifest = _load_manifest(
        manifest_path or mutated_dir / "ground_truth.json"
    )
    if not manifest:
        raise ValueError(f"no mutated variants recorded in {manifest_path or mutated_dir}")

    results: list[EvaluationResult] = []
    for path in valid_files:
        for preset_name, enabled in presets.items():
            try:
                actual = tuple(
                    violation.rule_id
                    for violation in validate_rules(parse_file(path), enabled)
                )
                error = None
            except (OSError, ParseError) as exception:
                actual = ("INVALID_INPUT",)
                error = str(exception)
            results.append(
                EvaluationResult(
                    dataset="valid",
                    filename=path.name,
                    preset=preset_name,
                    expected_rule_ids=(),
                    actual_rule_ids=actual,
                    error=error,
                )
            )

    for record in manifest:
        path = mutated_dir / record["file"]
        if not path.is_file():
            raise FileNotFoundError(f"mutated diagram does not exist: {path}")
        intended_rule = record["rule_id"]
        for preset_name, enabled in presets.items():
            expected = (intended_rule,) if intended_rule in enabled else ()
            try:
                actual = tuple(
                    violation.rule_id
                    for violation in validate_rules(parse_file(path), enabled)
                )
                error = None
            except (OSError, ParseError) as exception:
                actual = ("INVALID_INPUT",)
                error = str(exception)
            results.append(
                EvaluationResult(
                    dataset=f"mutated:{intended_rule}",
                    filename=path.name,
                    preset=preset_name,
                    expected_rule_ids=expected,
                    actual_rule_ids=actual,
                    error=error,
                )
            )
    return results


def _format_rules(rule_ids: tuple[str, ...]) -> str:
    return ",".join(rule_ids) if rule_ids else "none"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--valid-dir", type=Path, default=Path("data/valid"))
    parser.add_argument("--mutated-dir", type=Path, default=Path("data/mutated"))
    parser.add_argument("--config-dir", type=Path, default=Path("results/config"))
    parser.add_argument(
        "--manifest",
        type=Path,
        help="ground-truth JSON (default: <mutated-dir>/ground_truth.json)",
    )
    args = parser.parse_args()

    results = evaluate(
        args.valid_dir,
        args.mutated_dir,
        args.config_dir,
        args.manifest,
    )
    for result in results:
        status = "PASS" if result.passed else "FAIL"
        details = (
            f"expected={_format_rules(result.expected_rule_ids)} "
            f"actual={_format_rules(result.actual_rule_ids)}"
        )
        if result.error is not None:
            details += f" error={result.error}"
        print(
            f"{status} {result.dataset} {result.filename} "
            f"[{result.preset}] {details}"
        )
    passed = sum(result.passed for result in results)
    print(f"{passed}/{len(results)} evaluations passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
