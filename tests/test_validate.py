"""Tests for preset loading and rule execution."""

import pytest

from validator.model import (
    Attribute,
    Cardinality,
    DiagramModel,
    Entity,
    Relationship,
)
from validator.validate import load_preset, validate


def test_presets_enable_expected_rules() -> None:
    assert load_preset("lenient") == ["R1", "R2", "R3", "R4"]
    assert load_preset("strict") == [
        "R1",
        "R2",
        "R3",
        "R4",
        "R5",
        "R6",
        "R7",
        "R8",
        "R9",
        "R10",
        "R11",
    ]


def test_lenient_skips_strict_rules_and_strict_runs_them() -> None:
    model = DiagramModel(
        entities=[
            Entity("A", [Attribute("a_id", "int", is_pk=True, mandatory=True)]),
            Entity("B", [Attribute("b_id", "int", is_pk=True, mandatory=True)]),
        ],
        relationships=[
            Relationship(
                "A",
                "B",
                Cardinality.ZERO_OR_MORE,
                Cardinality.ZERO_OR_MORE,
            )
        ],
    )

    assert validate(model, "lenient") == []
    assert [violation.rule_id for violation in validate(model, "strict")] == ["R5"]


def test_validate_defaults_to_strict() -> None:
    model = DiagramModel(
        entities=[
            Entity("A", [Attribute("a_id", "int", is_pk=True, mandatory=True)]),
            Entity("B", [Attribute("b_id", "int", is_pk=True, mandatory=True)]),
        ],
        relationships=[
            Relationship(
                "A",
                "B",
                Cardinality.ZERO_OR_MORE,
                Cardinality.ZERO_OR_MORE,
            )
        ],
    )

    assert [violation.rule_id for violation in validate(model)] == ["R5"]


def test_strict_runs_duplicate_relationship_rule() -> None:
    relationship = Relationship(
        "A",
        "B",
        Cardinality.EXACTLY_ONE,
        Cardinality.ZERO_OR_ONE,
    )
    model = DiagramModel(
        entities=[
            Entity("A", [Attribute("a_id", "int", is_pk=True, mandatory=True)]),
            Entity(
                "B",
                [
                    Attribute("b_id", "int", is_pk=True, mandatory=True),
                    Attribute(
                        "a_id",
                        "int",
                        is_fk=True,
                        mandatory=True,
                        references="A.a_id",
                    ),
                ],
            ),
        ],
        relationships=[relationship, relationship],
    )

    assert validate(model, "lenient") == []
    violations = validate(model, "strict")
    assert [violation.rule_id for violation in violations] == ["R8"]
    assert violations[0].severity == "WARN"


def test_unknown_preset_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown preset"):
        load_preset("balanced")
