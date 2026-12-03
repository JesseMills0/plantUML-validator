"""Validate parsed PlantUML ER diagrams with the configured design rules.

The ``lenient`` preset runs R1-R4; ``strict`` runs R1-R11. Presets and the
rule catalog are read from ``results/config`` relative to this module.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

import yaml

from validator.model import DiagramModel, Violation
from validator.rules import RULES

_CONFIG_DIRECTORY = Path(__file__).resolve().parent.parent / "results" / "config"
_PRESETS = {"lenient", "strict"}


def _read_yaml(path: Path) -> Any:
    """Read and parse a UTF-8 YAML file; I/O and YAML parsing errors propagate."""
    with path.open(encoding="utf-8") as config_file:
        return yaml.safe_load(config_file)


def load_preset(preset: str) -> list[str]:
    """Load and validate a preset, returning its enabled rule IDs in order.

    Each enabled ID must appear in both the rule catalog and the implemented
    rule registry. Duplicate IDs and malformed preset/catalog structures are
    rejected rather than ignored.

    Args:
        preset: Preset name; currently ``"lenient"`` or ``"strict"``.

    Returns:
        A new list of enabled rule IDs, preserving the order in the YAML file.

    Raises:
        ValueError: If the preset name is unknown or its configuration is
            malformed, duplicated, or references a missing/unimplemented rule.
        OSError: If a preset or the rule catalog cannot be read.
        yaml.YAMLError: If either file cannot be parsed.
    """
    if preset not in _PRESETS:
        choices = ", ".join(sorted(_PRESETS))
        raise ValueError(f"unknown preset {preset!r}; expected one of: {choices}")

    preset_path = _CONFIG_DIRECTORY / f"{preset}.yaml"
    catalog_path = _CONFIG_DIRECTORY / "rules.yaml"
    preset_config = _read_yaml(preset_path)
    catalog_config = _read_yaml(catalog_path)

    if not isinstance(preset_config, dict):
        raise ValueError(f"preset configuration {preset_path} must contain a mapping")
    enabled = preset_config.get("enabled")
    if not isinstance(enabled, list) or not all(
        isinstance(rule_id, str) for rule_id in enabled
    ):
        raise ValueError(
            f"preset configuration {preset_path} must define enabled as a list of rule IDs"
        )
    if len(enabled) != len(set(enabled)):
        raise ValueError(f"preset configuration {preset_path} contains duplicate rule IDs")

    if not isinstance(catalog_config, dict) or not isinstance(
        catalog_config.get("rules"), list
    ):
        raise ValueError(f"rule catalog {catalog_path} must contain a rules list")
    catalog_ids = {
        rule.get("id")
        for rule in catalog_config["rules"]
        if isinstance(rule, dict) and isinstance(rule.get("id"), str)
    }

    for rule_id in enabled:
        if rule_id not in catalog_ids:
            raise ValueError(
                f"preset {preset!r} enables {rule_id!r}, which is missing from "
                f"the rule catalog {catalog_path}"
            )
        if rule_id not in RULES:
            raise ValueError(
                f"preset {preset!r} enables {rule_id!r}, which is not implemented"
            )

    return enabled.copy()


def validate_rules(
    model: DiagramModel,
    enabled_rule_ids: Iterable[str],
) -> list[Violation]:
    """Run an explicit list of rules in order and return their violations."""
    violations: list[Violation] = []
    for rule_id in enabled_rule_ids:
        try:
            check = RULES[rule_id]
        except KeyError:
            known = ", ".join(RULES)
            raise ValueError(
                f"unknown rule {rule_id!r} (implemented rules: {known})"
            ) from None
        violations.extend(check(model))
    return violations


def validate(model: DiagramModel, preset: str = "strict") -> list[Violation]:
    """Run a preset's rules against a parsed diagram.

    Rules run in the order listed by the preset configuration, and their
    violations are concatenated in that same order. ``strict`` is the default.

    Args:
        model: Parsed ER diagram to check.
        preset: ``"lenient"`` (R1-R4) or ``"strict"`` (R1-R11).

    Returns:
        All violations found by the enabled rules; an empty list means no
        enabled rule reported a violation.

    Raises:
        ValueError: If the preset is unknown or its configuration is invalid.
        OSError: If a preset or the rule catalog cannot be read.
        yaml.YAMLError: If either file cannot be parsed.
    """
    return validate_rules(model, load_preset(preset))
