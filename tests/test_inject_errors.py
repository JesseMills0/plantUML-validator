import json
from pathlib import Path

import pytest

from tools.inject_errors import (
    generate_mutations,
    main as inject_main,
)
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


def test_command_line_injector_writes_variants_and_manifest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    valid_dir = tmp_path / "valid"
    mutated_dir = tmp_path / "mutated"
    valid_dir.mkdir()
    (valid_dir / "base.puml").write_text(VALID_DIAGRAM, encoding="utf-8")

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

    manifest = json.loads(
        (mutated_dir / "ground_truth.json").read_text(encoding="utf-8")
    )
    records = manifest["variants"]
    assert {record["rule_id"] for record in records} == set(RULES)
    for record in records:
        variant_path = mutated_dir / record["file"]
        assert variant_path.is_file()
        variant = parse_puml(variant_path.read_text(encoding="utf-8"))
        assert [
            violation.rule_id
            for violation in validate_rules(variant, RULES)
        ] == [record["rule_id"]]


def test_error_injector_rejects_an_invalid_baseline() -> None:
    invalid = parse_puml(
        VALID_DIAGRAM.replace("* customer_id : int <<PK>>", "customer_id : int")
    )

    with pytest.raises(ValueError, match="input diagram is not valid"):
        generate_mutations(invalid)
