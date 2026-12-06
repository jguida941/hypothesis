"""Public-API observations of Ghostwriter dependency and annotation handling."""
import cmath
import hashlib
import inspect
import json
import math
import re
import sys
import types
import typing
import unittest
from pathlib import Path

import hypothesis
from hypothesis import settings
from hypothesis.extra import ghostwriter

PATTERN = re.compile("a+", re.IGNORECASE)
CALLS = []

def plain_number(value: float):
    CALLS.append("number")
    assert isinstance(value, float)

def integer_metadata(value: typing.Annotated[float, 1]):
    plain_number(value)

def fractional_metadata(value: typing.Annotated[float, 0.5]):
    plain_number(value)

def regex_direct(value=PATTERN):
    CALLS.append("direct")
    assert isinstance(value, re.Pattern) and value == PATTERN

def regex_list(value=[PATTERN]):
    CALLS.append("list")
    assert isinstance(value, list) and value == [PATTERN]

def regex_tuple(value=(PATTERN,)):
    CALLS.append("tuple")
    assert isinstance(value, tuple) and value == (PATTERN,)

def regex_dict(value={"item": PATTERN}):
    CALLS.append("dict")
    assert isinstance(value, dict) and value == {"item": PATTERN}

def regex_key(value={PATTERN: "item"}):
    CALLS.append("key")
    assert value == {PATTERN: "item"}

def regex_deep(value={"items": [(PATTERN,)]}):
    CALLS.append("deep")
    assert value == {"items": [(PATTERN,)]}

def regex_set(value={PATTERN}):
    CALLS.append("set")
    assert isinstance(value, set) and value == {PATTERN}

def regex_frozenset(value=frozenset({PATTERN})):
    CALLS.append("frozenset")
    assert isinstance(value, frozenset) and value == frozenset({PATTERN})

def literal_list(value=[1]):
    CALLS.append("literal_list")
    assert value == [1]

def literal_tuple(value=(1,)):
    CALLS.append("literal_tuple")
    assert value == (1,)

def literal_dict(value={"item": 1}):
    CALLS.append("literal_dict")
    assert value == {"item": 1}

def callback_label(callback):
    if callback is math.sqrt:
        return "math.sqrt"
    if callback is cmath.sqrt:
        return "cmath.sqrt"
    if callback is math.floor:
        return "math.floor"
    return "other:" + repr(callback)

def callback_math(callback=math.sqrt):
    CALLS.append(callback_label(callback))
    return 0

def callback_complex(callback=cmath.sqrt):
    CALLS.append(callback_label(callback))
    return 0

def callback_same(callback=math.sqrt):
    CALLS.append(callback_label(callback))
    return 0

def callback_distinct(callback=math.floor):
    CALLS.append(callback_label(callback))
    return 0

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

def observe(name, build, annotation_expected=None, expected_callbacks=None):
    CALLS.clear()
    row = {"name": name, "stage": "generate"}
    module = types.ModuleType("ghostwriter_dependency_generated")
    sys.modules[module.__name__] = module
    try:
        source = build()
        row["source"] = source
        row["stage"] = "compile"
        code = compile(source, "<generated>", "exec")
        row["stage"] = "collect"
        exec(code, vars(module))
        row["stage"] = "select"
        test = select_test(module)
        if annotation_expected is not None:
            inner = test.hypothesis.inner_test
            try:
                hints = typing.get_type_hints(inner, include_extras=True)
                row["annotation"] = repr(hints.get("value"))
                row["annotation_matches"] = hints.get("value") == annotation_expected
            except Exception as exc:
                row["annotation_error"] = [type(exc).__name__, str(exc)]
        row["stage"] = "execute"
        test()
        row["status"] = "PASS"
    except Exception as exc:
        row.update(status="EXCEPTION", exception=type(exc).__name__, message=str(exc))
    finally:
        row["observed_calls"] = sorted(set(CALLS))
        row["call_count"] = len(CALLS)
        if expected_callbacks is not None:
            row["expected_callbacks"] = sorted(expected_callbacks)
            row["callback_domain_observed"] = set(CALLS) == set(expected_callbacks)
        sys.modules.pop(module.__name__, None)
    print(name, row["status"], row.get("exception", ""), row.get("message", "")[:160])
    return row

def main():
    settings.register_profile("dependency_observation", derandomize=True, database=None,
                              max_examples=40, deadline=None)
    settings.load_profile("dependency_observation")
    annotations = (plain_number, integer_metadata, fractional_metadata)
    defaults = (regex_direct, regex_list, regex_tuple, regex_dict, regex_key, regex_deep,
                regex_set, regex_frozenset, literal_list, literal_tuple, literal_dict)
    callbacks = (
        ("same_name", callback_math, callback_complex, {"math.sqrt", "cmath.sqrt"}),
        ("same_name_reversed", callback_complex, callback_math, {"math.sqrt", "cmath.sqrt"}),
        ("same_object", callback_math, callback_same, {"math.sqrt"}),
        ("distinct_name", callback_math, callback_distinct, {"math.sqrt", "math.floor"}),
    )
    # Direct fixture controls: no generated test or Hypothesis strategy involved.
    for func in annotations:
        func(1.0)
    for func in defaults:
        func()
    for _, a, b, expected in callbacks:
        CALLS.clear()
        assert a() == b() == 0
        assert set(CALLS) == expected
    rows = []
    for style in ("pytest", "unittest"):
        for func in annotations:
            for annotate in (False, True):
                expected = inspect.signature(func).parameters["value"].annotation if annotate else None
                rows.append(observe(
                    f"{func.__name__}_{style}_annotate_{annotate}",
                    lambda func=func, style=style, annotate=annotate:
                        ghostwriter.fuzz(func, style=style, annotate=annotate),
                    annotation_expected=expected))
        for func in defaults:
            rows.append(observe(
                f"{func.__name__}_{style}",
                lambda func=func, style=style: ghostwriter.fuzz(func, style=style, annotate=False)))
        for name, a, b, expected in callbacks:
            rows.append(observe(
                f"{name}_{style}",
                lambda a=a, b=b, style=style:
                    ghostwriter.equivalent(a, b, style=style, annotate=False),
                expected_callbacks=expected))
    report = {"python": sys.version, "hypothesis_version": hypothesis.__version__,
              "hypothesis_file": hypothesis.__file__, "ghostwriter_file": ghostwriter.__file__,
              "fixture_file": __file__, "rows": rows}
    payload = json.dumps(report, ensure_ascii=True, separators=(",", ":")) + "\n"
    Path(sys.argv[1]).write_bytes(payload.encode("utf-8"))
    print("OBSERVATIONS_SHA256=" + hashlib.sha256(payload.encode("utf-8")).hexdigest())
    print("OBSERVATIONS_JSON=" + payload.rstrip("\n"))
