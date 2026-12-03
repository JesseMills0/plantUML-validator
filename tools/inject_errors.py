"""Generate single-rule-invalid PlantUML variants from valid diagrams."""

from __future__ import annotations

import argparse
import copy
import json
from collections.abc import Iterator
from pathlib import Path

from validator.model import Attribute, Cardinality, DiagramModel, Entity, Relationship
from validator.parser import parse_file
from validator.rules import RULES
from validator.rules._common import parent_and_child, referenced_entity
from validator.validate import validate_rules
from validator.writer import write_puml


def _rule_ids(model: DiagramModel) -> list[str]:
    return [violation.rule_id for violation in validate_rules(model, RULES)]


def _mutation_candidates(
    model: DiagramModel,
    rule_id: str,
) -> Iterator[DiagramModel]:
    """Yield candidate models for one rule; the caller checks each for isolation."""
    if rule_id == "R1":
        parent_names: set[str] = set()
        for relationship in model.relationships:
            pair = parent_and_child(relationship)
            if pair is not None:
                parent_names.add(pair[0])
        referenced_names = {
            referenced_entity(fk.references)
            for entity in model.entities
            for fk in entity.foreign_keys
        }
        for entity in model.entities:
            if (
                entity.name in parent_names
                or entity.name in referenced_names
                or not entity.primary_keys
            ):
                continue
            mutated = copy.deepcopy(model)
            target = mutated.get_entity(entity.name)
            if target is not None:
                for attribute in target.primary_keys:
                    attribute.is_pk = False
                yield mutated

    elif rule_id == "R2":
        for index, relationship in enumerate(model.relationships):
            if parent_and_child(relationship) is None:
                continue
            mutated = copy.deepcopy(model)
            mutated.relationships[index].left_card, mutated.relationships[
                index
            ].right_card = (
                relationship.right_card,
                relationship.left_card,
            )
            yield mutated

    elif rule_id == "R3":
        for entity in model.entities:
            for attribute in entity.foreign_keys:
                if attribute.is_pk or attribute.references is None:
                    continue
                mutated = copy.deepcopy(model)
                target = mutated.get_entity(entity.name)
                if target is not None:
                    target_attribute = target.get_attribute(attribute.name)
                    if target_attribute is not None:
                        target.attributes.remove(target_attribute)
                        yield mutated

    elif rule_id == "R4":
        replacements = ("int", "varchar(255)", "decimal(10,2)", "boolean")
        for entity in model.entities:
            for attribute in entity.foreign_keys:
                if attribute.references is None:
                    continue
                target_name, _, pk_name = attribute.references.partition(".")
                target_entity = model.get_entity(target_name)
                target_pk = (
                    target_entity.get_attribute(pk_name)
                    if target_entity is not None
                    else None
                )
                if target_pk is None:
                    continue
                replacement = next(
                    (
                        value
                        for value in replacements
                        if "".join(value.split()).lower()
                        != "".join(target_pk.type.split()).lower()
                    ),
                    None,
                )
                if replacement is None:
                    continue
                mutated = copy.deepcopy(model)
                target = mutated.get_entity(entity.name)
                target_attribute = (
                    target.get_attribute(attribute.name) if target is not None else None
                )
                if target_attribute is not None:
                    target_attribute.type = replacement
                    yield mutated

    elif rule_id == "R5":
        for entity in model.entities:
            relationships = model.relationships_of(entity.name)
            if (
                len(relationships) != 2
                or len(entity.primary_keys) != 2
                or len(entity.foreign_keys) != 2
                or any(not attribute.is_fk for attribute in entity.primary_keys)
            ):
                continue
            parents: list[str] = []
            is_junction = True
            for relationship in relationships:
                pair = parent_and_child(relationship)
                if pair is None or pair[1] != entity.name:
                    is_junction = False
                    break
                parents.append(pair[0])
            if not is_junction or len(set(parents)) != 2:
                continue
            fk_targets = {
                referenced_entity(attribute.references)
                for attribute in entity.foreign_keys
            }
            if fk_targets != set(parents):
                continue

            mutated = copy.deepcopy(model)
            mutated.entities = [
                candidate
                for candidate in mutated.entities
                if candidate.name != entity.name
            ]
            mutated.relationships = [
                relationship
                for relationship in mutated.relationships
                if entity.name not in (relationship.left, relationship.right)
            ]
            mutated.relationships.append(
                Relationship(
                    left=parents[0],
                    right=parents[1],
                    left_card=Cardinality.ZERO_OR_MORE,
                    right_card=Cardinality.ZERO_OR_MORE,
                )
            )
            yield mutated

    elif rule_id == "R6":
        for index, relationship in enumerate(model.relationships):
            if relationship.left_card == Cardinality.EXACTLY_ONE:
                many_side = "right"
                many_card = relationship.right_card
            elif relationship.right_card == Cardinality.EXACTLY_ONE:
                many_side = "left"
                many_card = relationship.left_card
            else:
                continue
            if many_card != Cardinality.ZERO_OR_MORE:
                continue
            mutated = copy.deepcopy(model)
            if many_side == "right":
                mutated.relationships[index].right_card = Cardinality.ONE_OR_MORE
            else:
                mutated.relationships[index].left_card = Cardinality.ONE_OR_MORE
            yield mutated

    elif rule_id == "R7":
        for relationship in model.relationships:
            pair = parent_and_child(relationship)
            if pair is None:
                continue
            parent_name, child_name = pair
            parent_card = (
                relationship.left_card
                if relationship.left == parent_name
                else relationship.right_card
            )
            if parent_card not in (
                Cardinality.EXACTLY_ONE,
                Cardinality.ZERO_OR_ONE,
            ):
                continue
            child = model.get_entity(child_name)
            if child is None:
                continue
            for attribute in child.foreign_keys:
                if (
                    attribute.is_pk
                    or referenced_entity(attribute.references) != parent_name
                ):
                    continue
                mutated = copy.deepcopy(model)
                target = mutated.get_entity(child_name)
                target_attribute = (
                    target.get_attribute(attribute.name) if target is not None else None
                )
                if target_attribute is not None:
                    target_attribute.mandatory = not target_attribute.mandatory
                    yield mutated

    elif rule_id == "R8":
        for relationship in model.relationships:
            if relationship.is_many_to_many:
                continue
            mutated = copy.deepcopy(model)
            mutated.relationships.append(copy.deepcopy(relationship))
            yield mutated

    elif rule_id == "R9":
        name = "Orphan"
        suffix = 2
        while model.get_entity(name) is not None:
            name = f"Orphan{suffix}"
            suffix += 1
        mutated = copy.deepcopy(model)
        mutated.entities.append(
            Entity(
                name=name,
                attributes=[
                    Attribute(name="id", type="int", is_pk=True, mandatory=True)
                ],
            )
        )
        yield mutated

    elif rule_id == "R10":
        for entity in model.entities:
            for attribute in entity.primary_keys:
                if attribute.is_fk or not attribute.mandatory:
                    continue
                mutated = copy.deepcopy(model)
                target = mutated.get_entity(entity.name)
                target_attribute = (
                    target.get_attribute(attribute.name) if target is not None else None
                )
                if target_attribute is not None:
                    target_attribute.mandatory = False
                    yield mutated

    elif rule_id == "R11":
        for entity in model.entities:
            for attribute in entity.attributes:
                if attribute.is_pk or attribute.is_fk:
                    continue
                mutated = copy.deepcopy(model)
                target = mutated.get_entity(entity.name)
                target_attribute = (
                    target.get_attribute(attribute.name) if target is not None else None
                )
                if target is not None and target_attribute is not None:
                    target.attributes.append(copy.deepcopy(target_attribute))
                    yield mutated


def generate_mutations(model: DiagramModel) -> dict[str, DiagramModel]:
    """Return safe variants, each of which triggers exactly one registered rule."""
    baseline = _rule_ids(model)
    if baseline:
        raise ValueError(
            "input diagram is not valid under the full rule set: "
            + ", ".join(baseline)
        )

    variants: dict[str, DiagramModel] = {}
    for rule_id in RULES:
        for candidate in _mutation_candidates(model, rule_id):
            if _rule_ids(candidate) == [rule_id]:
                variants[rule_id] = candidate
                break
    return variants


def inject_file(source: Path, output_dir: Path) -> list[dict[str, str]]:
    """Write all safely generated variants for one valid PlantUML file."""
    variants = generate_mutations(parse_file(source))
    output_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, str]] = []
    for rule_id, model in variants.items():
        filename = f"{source.stem}_{rule_id}.puml"
        (output_dir / filename).write_text(write_puml(model), encoding="utf-8")
        records.append(
            {"source": source.name, "file": filename, "rule_id": rule_id}
        )
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source",
        type=Path,
        help="a valid .puml file or a directory of valid .puml files",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/mutated"),
        help="directory for generated variants (default: data/mutated)",
    )
    args = parser.parse_args()

    if args.source.is_file():
        sources = [args.source]
    elif args.source.is_dir():
        sources = sorted(args.source.glob("*.puml"))
    else:
        parser.error(f"source does not exist: {args.source}")
    if not sources:
        parser.error(f"no .puml files found in {args.source}")

    records: list[dict[str, str]] = []
    for source in sources:
        generated = inject_file(source, args.output_dir)
        records.extend(generated)
        generated_rules = {record["rule_id"] for record in generated}
        skipped = [rule_id for rule_id in RULES if rule_id not in generated_rules]
        print(f"{source.name}: generated {len(generated)} variant(s)")
        if skipped:
            print("  no safe mutation available for: " + ", ".join(skipped))

    manifest = {"variants": records}
    (args.output_dir / "ground_truth.json").write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
