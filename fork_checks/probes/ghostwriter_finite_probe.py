"""Observe finite sampled domains in generated Ghostwriter tests."""
import ast
import cmath
import hashlib
import inspect
import json
import math
import sys
import traceback
import types
import typing
import unittest
from pathlib import Path
from typing import NewType

import hypothesis
import pytest
from hypothesis import find, settings, strategies as st
from hypothesis.errors import NoSuchExample
from hypothesis.extra import ghostwriter
from hypothesis.strategies._internal.lazy import unwrap_strategies
from hypothesis.strategies._internal.strategies import SampledFromStrategy

CALLS = []


def label(value):
    if value is math.sqrt:
        return "math.sqrt"
    if value is cmath.sqrt:
        return "cmath.sqrt"
    if value is math.floor:
        return "math.floor"
    if value is Ellipsis:
        return "ellipsis"
    if type(value) is int:
        return f"int:{value}"
    return type(value).__qualname__ + ":" + repr(value)


def record(value, valid):
    CALLS.append({"value": label(value), "matches": bool(valid)})
    assert valid, value


Count512 = NewType("Count512", int)
Count513 = NewType("Count513", int)
Count514 = NewType("Count514", int)
Range513 = NewType("Range513", int)
ActualEllipsis = NewType("ActualEllipsis", object)
SameName = NewType("SameName", object)
SameObject = NewType("SameObject", object)
DistinctName = NewType("DistinctName", object)


def sample_512(value: Count512):
    record(value, type(value) is int and 0 <= value < 512)


def sample_513(value: Count513):
    record(value, type(value) is int and 0 <= value < 513)


def sample_514(value: Count514):
    record(value, type(value) is int and 0 <= value < 514)


def sample_range(value: Range513):
    record(value, type(value) is int and 0 <= value < 513)


def actual_ellipsis(value: ActualEllipsis):
    record(value, value is Ellipsis or (type(value) is int and value == 0))


def same_name(value: SameName):
    record(value, value is math.sqrt or value is cmath.sqrt)


def same_object(value: SameObject):
    record(value, value is math.sqrt)


def distinct_name(value: DistinctName):
    record(value, value is math.sqrt or value is math.floor)


def select_test(module):
    tests = [value for name, value in vars(module).items()
             if name.startswith("test_") and inspect.isfunction(value)]
    for value in vars(module).values():
        if (isinstance(value, type) and value.__module__ == module.__name__
                and issubclass(value, unittest.TestCase)):
            tests.extend(getattr(value(method), method)
                         for method in unittest.defaultTestLoader.getTestCaseNames(value))
    assert len(tests) == 1, len(tests)
    return tests[0]


def finite_elements(strategy):
    raw = unwrap_strategies(strategy)
    if not isinstance(raw, SampledFromStrategy) or raw._transformations:
        return None
    return [label(v) for v in raw.elements]


def given_strategy(source, module):
    exprs = [
        keyword.value for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and node.func.id == "given"
        for keyword in node.keywords if keyword.arg == "value"
    ]
    assert len(exprs) == 1, len(exprs)
    # The expression is generated from the importable fixture in this process.
    return eval(compile(ast.Expression(exprs[0]), "<generated-strategy>", "eval"),
                vars(module))


def observe(func, style, expected):
    CALLS.clear()
    row = {"name": func.__name__, "style": style, "stage": "direct_inference"}
    module = types.ModuleType("ghostwriter_finite_generated")
    sys.modules[module.__name__] = module
    try:
        direct = st.from_type(typing.get_type_hints(func)["value"])
        original = finite_elements(direct)
        expected_labels = [label(v) for v in expected]
        assert original == expected_labels, (original, expected_labels)
        func(expected[-1])
        assert CALLS[-1]["matches"]
        row["original_count"] = len(original)
        row["original_repr"] = repr(direct)
        row["original_elements"] = original
        CALLS.clear()
        row["stage"] = "generate"
        source = ghostwriter.fuzz(func, style=style, annotate=False)
        row["source"] = source
        row["explicit_placeholder"] = "st.nothing()" in source and "TODO:" in source
        row["stage"] = "collect"
        exec(compile(source, "<generated>", "exec"), vars(module))
        row["stage"] = "inspect_domain"
        generated = given_strategy(source, module)
        elements = finite_elements(generated)
        row["generated_elements"] = elements
        if elements is not None:
            row["generated_count"] = len(elements)
            row["missing"] = sorted(set(original) - set(elements))
            row["extra"] = sorted(set(elements) - set(original))
            row["same_domain"] = set(elements) == set(original)
            if row["extra"]:
                try:
                    witness = find(generated, lambda value: label(value) in row["extra"],
                                   settings=settings(database=None, derandomize=True,
                                                     max_examples=3000, deadline=None))
                    row["extra_witness"] = label(witness)
                except NoSuchExample:
                    row["extra_witness"] = None
        row["stage"] = "execute"
        select_test(module)()
        row["status"] = "PASS"
    except (Exception, pytest.fail.Exception, BaseExceptionGroup) as exc:
        row.update(status="EXCEPTION", exception=type(exc).__name__, message=str(exc),
                   traceback=traceback.format_exc())
    finally:
        row["calls"] = CALLS[:8]
        row["call_count"] = len(CALLS)
        row["argument_matches"] = bool(CALLS) and all(c["matches"] for c in CALLS)
        sys.modules.pop(module.__name__, None)
    print(func.__name__, style, row["status"], row["stage"],
          row.get("same_domain"), row.get("missing"), row.get("extra"))
    return row


def main():
    settings.register_profile("finite_observation", derandomize=True, database=None,
                              max_examples=60, deadline=None, report_multiple_bugs=False)
    settings.load_profile("finite_observation")
    cases = [
        (sample_512, Count512, tuple(range(512))),
        (sample_513, Count513, tuple(range(513))),
        (sample_514, Count514, list(range(514))),
        (sample_range, Range513, range(513)),
        (actual_ellipsis, ActualEllipsis, (0, Ellipsis)),
        (same_name, SameName, (math.sqrt, cmath.sqrt)),
        (same_object, SameObject, (math.sqrt, math.sqrt)),
        (distinct_name, DistinctName, (math.sqrt, math.floor)),
    ]
    for _, type_, values in cases:
        st.register_type_strategy(type_, st.sampled_from(values))
    rows = [observe(func, style, values)
            for style in ("pytest", "unittest") for func, _, values in cases]
    report = {"python": sys.version, "hypothesis_version": hypothesis.__version__,
              "hypothesis_file": hypothesis.__file__, "ghostwriter_file": ghostwriter.__file__,
              "fixture_file": __file__, "rows": rows}
    payload = json.dumps(report, ensure_ascii=True, separators=(",", ":")) + "\n"
    Path(sys.argv[1]).write_bytes(payload.encode("utf-8"))
    print("OBSERVATIONS_SHA256=" + hashlib.sha256(payload.encode("utf-8")).hexdigest())
    print("OBSERVATIONS_JSON=" + payload.rstrip("\n"))
