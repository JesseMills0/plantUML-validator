# ER Diagram Validator

A command-line static analyzer for PlantUML entity-relationship (ER) diagrams. It parses a `.puml` file into an in-memory object model, checks it against a configurable set of design rules, and prints violations along with a `PASS` or `FAIL` result.

Two built-in presets control which rules run:
- `lenient`: core key and relationship checks (`R1`–`R4`)
- `strict`: all eleven rules (`R1`–`R11`), adding structural, cardinality, cycle, marker, duplicate, and orphan checks

```text
diagram.puml --> parser --> DiagramModel --> enabled rules --> violations --> CLI output + exit code
                                              ^
                                    results/config/*.yaml
```

## Input Format

The parser handles one PlantUML ER diagram per file using a subset of crow's-foot ER syntax. Anything outside this subset raises a `ParseError` with a 1-based line number.

- Wrapper: `@startuml` ... `@enduml` (one diagram per file)
- Ignored lines: blank lines, `'` comments, `--` attribute separators, and visual/layout lines (`title`, `skinparam`, `hide`, `show`, `left to right direction`, `top to bottom direction`)
- Entities: `entity Name { ... }` or `entity Name {}`
- Attributes: `[*] name : type [<<PK>>] [<<FK>>]`. A leading `*` marks a mandatory attribute. Stereotypes can be separate (`<<PK>> <<FK>>`) or comma-separated (`<<PK, FK>>`).
- Relationships: `Left <left_card>--<right_card> Right [: label]` (also supporting `..` instead of `--`) using crow's-foot markers:

| Cardinality  | Left end | Right end |
| ------------ | -------- | --------- |
| Exactly one  | `\|\|`   | `\|\|`    |
| Zero or one  | `\|o`    | `o\|`     |
| One or more  | `}\|`    | `\|{`     |
| Zero or more | `}o`     | `o{`      |

Example:

```plantuml
@startuml
entity Customer {
  * customer_id : int <<PK>>
  --
  name : varchar(50)
}
entity Order {
  * order_id : int <<PK>>
  * customer_id : int <<FK>>
}
Customer ||--o{ Order : places
@enduml
```

A few parser details to keep in mind:
- PlantUML crow's-foot syntax does not explicitly say which primary key a foreign key points to, so the parser fills in `Attribute.references` (`"TargetEntity.pk_name"`) by matching FK names to PK names across connected entities (skipping self-relationships). Unmatched FKs stay `None`.
- Duplicate entity names raise a `ParseError`, while duplicate attribute names inside an entity are allowed during parsing so rule `R11` can report them.

## Setup

Requires Python 3.10+ (tested on Python 3.12+).

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Usage

Run from the repo root:

```bash
python -m validator path/to/diagram.puml --preset strict
```

- `--preset`: `lenient` or `strict` (defaults to `strict`).
- Each violation prints as `[SEVERITY] RULE_ID  message`, followed by `FAIL (<n> violation(s))`, or `PASS` if no violations are found.
- Exit codes:
  - `0`: `PASS`
  - `1`: `FAIL` (one or more violations)
  - `2`: input, file, syntax (`ParseError`), or config error (written to `stderr`)

## Rules

A relationship is **one-to-many** when one side is "many" (`}|` or `}o` on the left; `|{` or `o{` on the right) and the other side is "one" (`||` or `|o` on the left; `||` or `o|` on the right). The "many" side is the child and the "one" side is the parent.

| ID  | Rule                                                                                                                       | Severity | Preset               |
| --- | -------------------------------------------------------------------------------------------------------------------------- | -------- | -------------------- |
| R1  | Missing primary key: entity has no `<<PK>>` attribute.                                                                     | ERROR    | `lenient` + `strict` |
| R2  | FK on wrong side: parent ("one" side) of a 1:N relationship holds an FK referencing the child's PK.                        | ERROR    | `lenient` + `strict` |
| R3  | FK/relationship mismatch: non-M:N relationship has no matching FK referencing across it, or an FK has `references = None`. | ERROR    | `lenient` + `strict` |
| R4  | FK type mismatch: FK type differs from the referenced PK's type (ignoring case and whitespace).                            | ERROR    | `lenient` + `strict` |
| R5  | Many-to-many without junction: direct relationship with "many" on both ends.                                               | ERROR    | `strict` only        |
| R6  | Mandatory cycle: circular chain of mandatory relationship requirements (including mandatory self-relationships).           | ERROR    | `strict` only        |
| R7  | FK mandatory-marker mismatch: child FK in a 1:N relationship is missing `*` for `\|\|` parent or has `*` for `\|o` parent. | ERROR    | `strict` only        |
| R8  | Duplicate relationship: two relationships between the same entities with identical cardinalities (in either direction).    | WARN     | `strict` only        |
| R9  | Orphan entity: entity with no relationships (when the diagram has 2+ entities).                                            | WARN     | `strict` only        |
| R10 | Non-mandatory primary key: `<<PK>>` attribute missing the leading `*` marker.                                              | ERROR    | `strict` only        |
| R11 | Duplicate attribute name: two or more attributes with the same name in one entity.                                         | ERROR    | `strict` only        |

Rule definitions and presets live in `results/config/rules.yaml`, `results/config/lenient.yaml`, and `results/config/strict.yaml`.

## Generating Mutated Test Diagrams

To generate single-rule mutated `.puml` files and a `ground_truth.json` manifest from valid diagrams:

```bash
python -m tools.inject_errors data/benchmark/valid --output-dir data/benchmark/mutated
```

Each candidate variant is run against all 11 rules and kept only if it triggers exclusively the intended rule ID, then written back to `.puml` through `validator/writer.py`.

## Tests

```bash
pytest
```

## Project Layout

| Path                                        | Description                                                                                                |
| ------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| `validator/`                                | Core package (`__init__.py`, `__main__.py`, `cli.py`, `model.py`, `parser.py`, `validate.py`, `writer.py`) |
| `validator/rules/`                          | Rule registry (`__init__.py`), helpers (`_common.py`), and rules (`r1_*.py`–`r11_*.py`)                    |
| `results/config/`                           | Rule catalog (`rules.yaml`) and preset configs (`lenient.yaml`, `strict.yaml`)                             |
| `tools/`                                    | Error-injection script (`inject_errors.py`)                                                                |
| `data/valid/` & `data/benchmark/valid/`     | Valid baseline `.puml` diagrams                                                                            |
| `data/mutated/` & `data/benchmark/mutated/` | Mutated `.puml` diagrams and `ground_truth.json` manifests                                                 |
| `tests/`                                    | `pytest` tests (`test_cli.py`, `test_inject_errors.py`, `test_validate.py`)                                |