import json
from pathlib import Path

import pytest

from tools.inject_errors import (
    generate_mutations,
    inject_file,
    main as inject_main,
)
from tools.evaluate import evaluate, main as evaluate_main
from validator.parser import parse_puml
from validator.rules import RULES
from validator.validate import validate_rules
from validator.writer import write_puml


# We keep the junction here on purpose; R5 needs something to replace.
VALID_DIAGRAM = """\
@startuml
entity Customer {
  * customer_id : int <<PK>>
  name : varchar(80)
}
entity Order {
  * order_id : int <<PK>>
  * customer_id : int <<FK>>
  description : varchar(120)
}
entity Product {
  * product_id : int <<PK>>
  name : varchar(80)
}
entity OrderProduct {
  * order_id : int <<PK>> <<FK>>
  * product_id : int <<PK>> <<FK>>
}
Customer ||--o{ Order
Order ||--o{ OrderProduct
Product ||--o{ OrderProduct
@enduml
"""


def _write_presets(config_dir: Path) -> None:
    config_dir.mkdir()
    (config_dir / "lenient.yaml").write_text(
        "enabled: [R1, R2, R3, R4]\n",
        encoding="utf-8",
    )
    (config_dir / "strict.yaml").write_text(
        "enabled: [R1, R2, R3, R4, R5, R6, R7, R8, R9, R10, R11]\n",
        encoding="utf-8",
    )


def test_generates_each_rule_as_an_isolated_mutation() -> None:
    model = parse_puml(VALID_DIAGRAM)

    variants = generate_mutations(model)

    assert set(variants) == set(RULES)
    for rule_id, variant in variants.items():
        assert [
            violation.rule_id
            for violation in validate_rules(variant, RULES)
        ] == [rule_id]
        # The written diagram must be readable again, not only the model correct.
        assert parse_puml(write_puml(variant)) == variant


def test_mutator_output_passes_both_preset_evaluations(tmp_path: Path) -> None:
    valid_dir = tmp_path / "valid"
    mutated_dir = tmp_path / "mutated"
    config_dir = tmp_path / "config"
    valid_dir.mkdir()
    source = valid_dir / "base.puml"
    source.write_text(VALID_DIAGRAM, encoding="utf-8")
    _write_presets(config_dir)

    records = inject_file(source, mutated_dir)
    (mutated_dir / "ground_truth.json").write_text(
        json.dumps({"variants": records}),
        encoding="utf-8",
    )

    results = evaluate(valid_dir, mutated_dir, config_dir)

    assert len(results) == 24
    assert all(result.passed for result in results)


def test_command_line_pipeline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Check the whole path by commands too, not only by calling helpers.
    valid_dir = tmp_path / "valid"
    mutated_dir = tmp_path / "mutated"
    config_dir = tmp_path / "config"
    valid_dir.mkdir()
    (valid_dir / "base.puml").write_text(VALID_DIAGRAM, encoding="utf-8")
    _write_presets(config_dir)

    monkeypatch.setattr(
        "sys.argv",
        [
            "inject_errors",
            str(valid_dir),
            "--output-dir",
            str(mutated_dir),
        ],
    )
    assert inject_main() == 0
    assert "generated 11 variant(s)" in capsys.readouterr().out

    monkeypatch.setattr(
        "sys.argv",
        [
            "evaluate",
            "--valid-dir",
            str(valid_dir),
            "--mutated-dir",
            str(mutated_dir),
            "--config-dir",
            str(config_dir),
        ],
    )
    assert evaluate_main() == 0
    assert "24/24 evaluations passed" in capsys.readouterr().out


def test_error_injector_rejects_an_invalid_baseline() -> None:
    invalid = parse_puml(
        VALID_DIAGRAM.replace("* customer_id : int <<PK>>", "customer_id : int")
    )

    with pytest.raises(ValueError, match="input diagram is not valid"):
        generate_mutations(invalid)
