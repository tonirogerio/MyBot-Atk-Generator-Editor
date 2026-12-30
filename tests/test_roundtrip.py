"""Check the real production script and the built in templates."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from attackgen.emitter import render, write
from attackgen.geometry import drop_points, nearest_drop
from attackgen.model import Script, Wait
from attackgen.parser import parse, parse_file
from attackgen.templates import TEMPLATES
from attackgen.validate import validate

REAL_SCRIPT = Path(__file__).resolve().parents[2] / "CSV" / "Attack" / "PHMOD-MeteorMayhem.csv"


needs_real = pytest.mark.skipif(not REAL_SCRIPT.exists(), reason="production CSV not in repo")


@needs_real
def test_real_script_is_caught_bugs() -> None:
    """The production script has four unit names the bot silently ignores.

    This guards the validator: it must keep flagging them until they are fixed.
    """
    script = parse_file(str(REAL_SCRIPT))
    errors = [p for p in validate(script) if p.severity == "error"]
    ignored = {p.message.split("'")[1] for p in errors if "known short name" in p.message}
    assert ignored == {"FireC", "BDrill", "FlamF", "WWreck", "BBlimp"}, ignored
    assert len(script.makes()) == 11


@needs_real
def test_round_trip_keeps_commands() -> None:
    original = parse_file(str(REAL_SCRIPT))
    again = parse(render(original), "roundtrip")
    kinds = lambda s: [type(c).__name__ for c in s.commands if type(c).__name__ != "Raw"]
    assert kinds(again) == kinds(original)
    assert [(d.unit, d.quantity) for d in again.drops()] == [
        (d.unit, d.quantity) for d in original.drops()
    ]


def test_templates_are_valid() -> None:
    for name, builder in TEMPLATES.items():
        problems = [p for p in validate(builder()) if p.severity == "error"]
        assert not problems, f"{name}:\n" + "\n".join(map(str, problems))


def test_case_insensitive_units() -> None:
    script = parse(
        "\n".join(
            [
                "MAKE  |A |FRONT-LEFT |10 |1 |INT-EXT |0 |0 |",
                "DROP  |A |1 |1 |king |128 |0 |16-32 |",
                "DROP  |A |1 |1 |QUEEN |128 |0 |16-32 |",
            ]
        )
    )
    assert not [p for p in validate(script) if p.severity == "error"]


def test_incomplete_and_empty_rows_are_errors() -> None:
    assert validate(parse("DROP|A|1|1|King|128|0"))
    assert validate(Script(commands=[Wait(duration="")]))


def test_ansi_file_keeps_encoding(tmp_path) -> None:
    path = tmp_path / "a.csv"
    path.write_bytes("NOTE  |ataque aéreo\r\n".encode("cp1252"))
    write(parse_file(str(path)), str(path))
    assert path.read_bytes() == "NOTE  |ataque aéreo\r\n".encode("cp1252")


def test_nearest_drop_matches_its_own_point() -> None:
    target = drop_points("FRONT-LEFT", 10, -12)[3]
    side, tiles, index, distance = nearest_drop(target)
    assert distance < 1
    point = drop_points(side, 10, tiles)[index - 1]
    assert abs(point.x - target.x) < 1 and abs(point.y - target.y) < 1


if __name__ == "__main__":
    test_real_script_is_caught_bugs()
    test_round_trip_keeps_commands()
    test_templates_are_valid()
    test_case_insensitive_units()
    script = parse_file(str(REAL_SCRIPT))
    print(f"PHMOD-MeteorMayhem: {len(script.makes())} vectors, {len(script.drops())} drops")
    for problem in validate(script):
        print(" ", problem)
    for name in TEMPLATES:
        print(f"template '{name}': valid")
