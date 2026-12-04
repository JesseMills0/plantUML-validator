"""Command line entry point for validating PlantUML ER diagrams."""
import argparse
import sys
from pathlib import Path

import yaml

from validator.parser import ParseError, parse_file
from validator.validate import validate


"""Input Format: 'python -m validator [relative path to sample] --preset [strict/lenient]' """
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a PlantUML ER diagram.")
    parser.add_argument("diagram", type=Path, help="Path to a .puml file")
    parser.add_argument(
        "--preset", choices=("lenient", "strict"), default="strict"
    )
    args = parser.parse_args(argv)

    try:
        model = parse_file(args.diagram)
        violations = validate(model, args.preset)
    except (OSError, ParseError, ValueError, yaml.YAMLError) as error:
        print(f"Input/configuration error: {error}", file=sys.stderr)
        return 2

    if violations:
        for violation in violations:
            print(violation)
        print(f"FAIL ({len(violations)} violation(s))")
        return 1

    print("PASS")
    return 0