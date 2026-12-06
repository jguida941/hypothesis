"""Exercise generated equivalence tests using the public Ghostwriter API."""
import hashlib
import inspect
import json
import sys
import traceback
import types
import unittest
from pathlib import Path
from typing import Literal

import hypothesis
import pytest
from hypothesis import settings
from hypothesis.extra import ghostwriter

CALLS = []

class Child(RuntimeError):
    pass

class Sibling(RuntimeError):
    pass

class Left:
    class Error(RuntimeError):
        pass

class Right:
    class Error(RuntimeError):
        pass

def class_name(cls):
    return cls.__module__ + "." + cls.__qualname__

def call(name, value, error, result):
    CALLS.append({
        "function": name,
        "argument_type": class_name(type(value)),
        "argument_repr": repr(value),
        "argument_matches": type(value) is int and value == 7,
    })
    assert type(value) is int and value == 7, "expected original argument 7"
    if error is not None:
        CALLS[-1]["raises"] = class_name(error)
        raise error(name)
    CALLS[-1]["returns"] = result
    return result

def base_first(value: Literal[7]):
    return call("base_first", value, RuntimeError, None)

def base_second(value: Literal[7]):
    return call("base_second", value, RuntimeError, None)

def child_first(value: Literal[7]):
    return call("child_first", value, Child, None)

def child_second(value: Literal[7]):
    return call("child_second", value, Child, None)

def sibling(value: Literal[7]):
    return call("sibling", value, Sibling, None)

def left_error(value: Literal[7]):
    return call("left_error", value, Left.Error, None)

def right_error(value: Literal[7]):
    return call("right_error", value, Right.Error, None)

def return_first(value: Literal[7]):
    return call("return_first", value, None, 7)

def return_second(value: Literal[7]):
    return call("return_second", value, None, 7)

def return_different(value: Literal[7]):
    return call("return_different", value, None, 8)

def first_config_return(config: Literal[7]):
    return call("first_config_return", config, None, 7)

def second_config_return(config: Literal[7]):
    return call("second_config_return", config, None, 7)

def first_config_error(config: Literal[7]):
    return call("first_config_error", config, RuntimeError, 7)

def second_config_error(config: Literal[7]):
    return call("second_config_error", config, RuntimeError, 7)

def first_exc_type_return(exc_type: Literal[7]):
    return call("first_exc_type_return", exc_type, None, 7)

def second_exc_type_return(exc_type: Literal[7]):
    return call("second_exc_type_return", exc_type, None, 7)

def first_exc_type_error(exc_type: Literal[7]):
    return call("first_exc_type_error", exc_type, RuntimeError, 7)

def second_exc_type_error(exc_type: Literal[7]):
    return call("second_exc_type_error", exc_type, RuntimeError, 7)

def first_exc_return(exc: Literal[7]):
    return call("first_exc_return", exc, None, 7)

def second_exc_return(exc: Literal[7]):
    return call("second_exc_return", exc, None, 7)

def first_exc_error(exc: Literal[7]):
    return call("first_exc_error", exc, RuntimeError, 7)

def second_exc_error(exc: Literal[7]):
    return call("second_exc_error", exc, RuntimeError, 7)

def first_target_return(target: Literal[7]):
    return call("first_target_return", target, None, 7)

def second_target_return(target: Literal[7]):
    return call("second_target_return", target, None, 7)

def first_target_error(target: Literal[7]):
    return call("first_target_error", target, RuntimeError, 7)

def second_target_error(target: Literal[7]):
    return call("second_target_error", target, RuntimeError, 7)

def first_type_return(type: Literal[7]):
    return call("first_type_return", type, None, 7)

def second_type_return(type: Literal[7]):
    return call("second_type_return", type, None, 7)

def first_type_error(type: Literal[7]):
    return call("first_type_error", type, RuntimeError, 7)

def second_type_error(type: Literal[7]):
    return call("second_type_error", type, RuntimeError, 7)

def first_pytest_return(pytest: Literal[7]):
    return call("first_pytest_return", pytest, None, 7)

def second_pytest_return(pytest: Literal[7]):
    return call("second_pytest_return", pytest, None, 7)

def first_pytest_error(pytest: Literal[7]):
    return call("first_pytest_error", pytest, RuntimeError, 7)

def second_pytest_error(pytest: Literal[7]):
    return call("second_pytest_error", pytest, RuntimeError, 7)

def first_Exception_return(Exception: Literal[7]):
    return call("first_Exception_return", Exception, None, 7)

def second_Exception_return(Exception: Literal[7]):
    return call("second_Exception_return", Exception, None, 7)

def first_Exception_error(Exception: Literal[7]):
    return call("first_Exception_error", Exception, RuntimeError, 7)

def second_Exception_error(Exception: Literal[7]):
    return call("second_Exception_error", Exception, RuntimeError, 7)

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

def direct_outcomes(funcs):
    CALLS.clear()
    outcomes = []
    for func in funcs:
        try:
            result = func(7)
        except RuntimeError as error:
            outcomes.append(("error", type(error)))
        else:
            outcomes.append(("return", result))
    assert len(CALLS) == len(funcs)
    assert all(row["argument_matches"] for row in CALLS)
    expected = all(item == outcomes[0] for item in outcomes)
    serial = [
        [kind, class_name(value) if kind == "error" else value]
        for kind, value in outcomes
    ]
    return expected, serial

def observe(name, funcs, style, allow_same_errors, expected):
    direct_pass, direct = direct_outcomes(funcs)
    assert direct_pass == expected, (name, direct)
    CALLS.clear()
    row = {
        "name": name,
        "style": style,
        "allow_same_errors": allow_same_errors,
        "direct_outcomes": direct,
        "expected_pass": expected,
        "stage": "generate",
    }
    mod = types.ModuleType("ghostwriter_exception_generated")
    sys.modules[mod.__name__] = mod
    try:
        source = ghostwriter.equivalent(*funcs, allow_same_errors=allow_same_errors,
                                        style=style, annotate=False)
        row["source"] = source
        row["stage"] = "compile"
        code = compile(source, "<generated>", "exec")
        row["stage"] = "collect"
        exec(code, vars(mod))
        row["stage"] = "select"
        test = select_test(mod)
        row["stage"] = "execute"
        test()
        row["status"] = "PASS"
    except (Exception, pytest.fail.Exception, BaseExceptionGroup) as error:
        row.update(status="EXCEPTION", exception=class_name(type(error)),
                   message=str(error),
                   frames=[{"function": frame.name, "file": frame.filename, "line": frame.lineno}
                           for frame in traceback.extract_tb(error.__traceback__)])
    finally:
        row["calls"] = CALLS.copy()
        row["call_count"] = len(CALLS)
        row["all_functions_called"] = set(x["function"] for x in CALLS) == {f.__name__ for f in funcs}
        row["all_arguments_preserved"] = bool(CALLS) and all(x["argument_matches"] for x in CALLS)
        row["outcome_matches"] = (row.get("status") == "PASS") == expected
        sys.modules.pop(mod.__name__, None)
    print(name, style, allow_same_errors, row["status"], row.get("exception", ""), row.get("message", "")[:160])
    return row

def main():
    settings.register_profile("exception_observation", derandomize=True, database=None,
                              max_examples=20, deadline=None, report_multiple_bugs=False)
    settings.load_profile("exception_observation")
    assert Left.Error.__name__ == Right.Error.__name__ and Left.Error is not Right.Error
    cases = [
        ("same_base", (base_first, base_second), True),
        ("base_child", (base_first, child_second), False),
        ("child_base", (child_first, base_second), False),
        ("same_child", (child_first, child_second), True),
        ("siblings", (child_first, sibling), False),
        ("same_named_distinct", (left_error, right_error), False),
        ("equal_returns", (return_first, return_second), True),
        ("unequal_returns", (return_first, return_different), False),
        ("error_then_return", (base_first, return_second), False),
        ("return_then_error", (return_first, base_second), False),
        ("three_base_child_base", (base_first, child_second, base_second), False),
        ("three_base_base_child", (base_first, base_second, child_second), False),
        ("three_equal", (base_first, base_second, base_first), True),
    ]
    rows = []
    for style in ("pytest", "unittest"):
        for name, funcs, expected in cases:
            rows.append(observe(name, funcs, style, True, expected))
        for parameter in ["config","exc_type","exc","target","type","pytest","Exception"]:
            for kind, relaxed in (("return", False), ("return", True), ("error", True)):
                funcs = tuple(globals()[f"{side}_{parameter}_{kind}"] for side in ("first", "second"))
                rows.append(observe(f"binding_{parameter}_{kind}", funcs, style, relaxed, True))
    report = {"python": sys.version, "hypothesis_version": hypothesis.__version__,
              "hypothesis_file": hypothesis.__file__, "ghostwriter_file": ghostwriter.__file__,
              "fixture_file": __file__, "rows": rows}
    payload = json.dumps(report, ensure_ascii=True, separators=(",", ":")) + "\n"
    Path(sys.argv[1]).write_bytes(payload.encode("utf-8"))
    print("OBSERVATIONS_SHA256=" + hashlib.sha256(payload.encode("utf-8")).hexdigest())
    print("OBSERVATIONS_JSON=" + payload.rstrip("\n"))

