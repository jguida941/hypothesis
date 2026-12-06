"""Observe generated annotations, imports and actual arguments."""
import hashlib
import inspect
import json
import re
import sys
import types
import typing
import unittest
from dataclasses import dataclass
from enum import Enum, IntEnum
from pathlib import Path
from typing import Annotated, Literal

import hypothesis
import pytest
from annotated_types import Gt
from hypothesis import settings
from hypothesis.extra import ghostwriter

CALLS = []
PATTERN = re.compile("a+", re.IGNORECASE)


@dataclass
class Payload:
    number: int


class Container:
    @dataclass
    class Nested:
        number: int


class Colour(Enum):
    RED = 1


class Code(IntEnum):
    ONE = 1


def record(value, valid):
    CALLS.append({
        "type": type(value).__module__ + "." + type(value).__qualname__,
        "repr": repr(value)[:180],
        "matches": bool(valid),
    })
    assert valid, ("unexpected argument", type(value), value)


def plain(value: float):
    record(value, type(value) is float)


def integer_metadata(value: Annotated[float, 1]):
    plain(value)


def fractional_metadata(value: Annotated[float, 0.5]):
    plain(value)


def string_metadata(value: Annotated[float, "units"]):
    plain(value)


def bound_integer(value: Annotated[float, Gt(0)]):
    record(value, type(value) is float and value > 0)


def bound_fractional(value: Annotated[float, Gt(0.5)]):
    record(value, type(value) is float and value > 0.5)


def nested_metadata(value: list[Annotated[float, 0.5]]):
    record(value, type(value) is list and all(type(x) is float for x in value))


def top_class(value: Payload):
    record(value, type(value) is Payload and type(value.number) is int)


def nested_class(value: Container.Nested):
    record(value, type(value) is Container.Nested and type(value.number) is int)


def generic_list(value: list[Payload]):
    record(value, type(value) is list and all(type(x) is Payload for x in value))


def ordinary_enum(value: Literal[Colour.RED]):
    record(value, value is Colour.RED)


def integer_enum(value: Literal[Code.ONE]):
    record(value, value is Code.ONE)


def regex_flag(value: Literal[re.IGNORECASE]):
    record(value, value is re.IGNORECASE)


def integer_literal(value: Literal[1]):
    record(value, type(value) is int and value == 1)


def string_literal(value: Literal["text"]):
    record(value, type(value) is str and value == "text")


def pipe_union(value: Payload | int):
    record(value, type(value) in (Payload, int))


def typing_union(value: typing.Union[Payload, int]):
    record(value, type(value) in (Payload, int))


def joint_control(value: Annotated[float, 1], pattern=PATTERN):
    record(value, type(value) is float and type(pattern) is re.Pattern and pattern == PATTERN)


def joint_annotation(value: Annotated[float, 0.5], pattern=PATTERN):
    record(value, type(value) is float and type(pattern) is re.Pattern and pattern == PATTERN)


def joint_dependency(value: Annotated[float, 1], pattern=[PATTERN]):
    record(value, type(value) is float and type(pattern) is list and pattern == [PATTERN])


def joint_both(value: Annotated[float, 0.5], pattern=[PATTERN]):
    record(value, type(value) is float and type(pattern) is list and pattern == [PATTERN])


def select_test(module):
    tests = []
    for name, obj in vars(module).items():
        if name.startswith("test_") and inspect.isfunction(obj):
            tests.append(obj)
        if isinstance(obj, type) and obj.__module__ == module.__name__ and issubclass(obj, unittest.TestCase):
            for method in unittest.defaultTestLoader.getTestCaseNames(obj):
                tests.append(getattr(obj(method), method))
    assert len(tests) == 1, len(tests)
    return tests[0]


def matches_annotation(actual, expected):
    if typing.get_origin(expected) is Literal:
        left, right = typing.get_args(actual), typing.get_args(expected)
        return typing.get_origin(actual) is Literal and len(left) == len(right) and all(
            type(a) is type(b) and (a is b if isinstance(b, Enum) else a == b)
            for a, b in zip(left, right, strict=True)
        )
    if isinstance(expected, type):
        return actual is expected
    return actual == expected


def observe(func, style, annotate):
    CALLS.clear()
    row = {"name": func.__name__, "style": style, "annotate": annotate, "stage": "generate"}
    expected = inspect.signature(func).parameters["value"].annotation
    row["expected_annotation"] = repr(expected)
    mod = types.ModuleType("ghostwriter_annotation_generated")
    sys.modules[mod.__name__] = mod
    try:
        source = ghostwriter.fuzz(func, style=style, annotate=annotate)
        row["source"] = source
        row["stage"] = "compile"
        code = compile(source, "<generated>", "exec")
        row["stage"] = "collect"
        exec(code, vars(mod))
        row["stage"] = "select"
        test = select_test(mod)
        try:
            hints = typing.get_type_hints(test.hypothesis.inner_test, include_extras=True)
            if "value" not in hints:
                row["annotation_status"] = "omitted"
            else:
                actual = hints["value"]
                row["annotation"] = repr(actual)
                row["annotation_status"] = "equal" if matches_annotation(actual, expected) else "changed"
        except Exception as exc:
            row["annotation_status"] = "unresolved"
            row["annotation_error"] = [type(exc).__name__, str(exc)]
        row["stage"] = "execute"
        test()
        row["status"] = "PASS"
    except (Exception, pytest.fail.Exception, BaseExceptionGroup) as exc:
        row.update(status="EXCEPTION", exception=type(exc).__name__, message=str(exc))
    finally:
        row["call_count"] = len(CALLS)
        row["observed_types"] = sorted({c["type"] for c in CALLS})
        row["argument_matches"] = bool(CALLS) and all(c["matches"] for c in CALLS)
        row["examples"] = CALLS[:3]
        row["invalid_calls"] = [c for c in CALLS if not c["matches"]]
        sys.modules.pop(mod.__name__, None)
    print(func.__name__, style, annotate, row["status"], row.get("annotation_status"), row.get("exception", ""), row.get("message", "")[:150])
    return row


def main():
    settings.register_profile("annotation_observation", derandomize=True, database=None,
                              max_examples=20, deadline=None, report_multiple_bugs=False)
    settings.load_profile("annotation_observation")
    cases = [
        (plain, 1.0), (integer_metadata, 1.0), (fractional_metadata, 1.0),
        (string_metadata, 1.0), (bound_integer, 1.0), (bound_fractional, 1.0),
        (nested_metadata, [1.0]), (top_class, Payload(1)), (nested_class, Container.Nested(1)),
        (generic_list, [Payload(1)]), (ordinary_enum, Colour.RED), (integer_enum, Code.ONE),
        (regex_flag, re.IGNORECASE), (integer_literal, 1), (string_literal, "text"),
        (pipe_union, Payload(1)), (typing_union, Payload(1)),
        (joint_control, 1.0), (joint_annotation, 1.0),
        (joint_dependency, 1.0), (joint_both, 1.0),
    ]
    for func, value in cases:
        CALLS.clear()
        func(value)
        assert len(CALLS) == 1 and CALLS[0]["matches"]
    rows = [
        observe(func, style, annotate)
        for style in ("pytest", "unittest")
        for func, _ in cases
        for annotate in (False, True)
    ]
    report = {"python": sys.version, "hypothesis_version": hypothesis.__version__,
              "hypothesis_file": hypothesis.__file__, "ghostwriter_file": ghostwriter.__file__,
              "fixture_file": __file__, "rows": rows}
    payload = json.dumps(report, ensure_ascii=True, separators=(",", ":")) + "\n"
    Path(sys.argv[1]).write_bytes(payload.encode("utf-8"))
    print("OBSERVATIONS_SHA256=" + hashlib.sha256(payload.encode("utf-8")).hexdigest())
    print("OBSERVATIONS_JSON=" + payload.rstrip("\n"))
