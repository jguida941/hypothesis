"""Observe generated defaults and their runtime values."""
import ast
import base64
import datetime
import decimal
import fractions
import functools
import hashlib
import inspect
import json
import operator
import pathlib
import sys
import types
import typing
import unittest
from pathlib import Path
from typing import Literal

import hypothesis
import pytest
from hypothesis import settings
from hypothesis.extra import ghostwriter

CALLS = []


def record(value, valid):
    CALLS.append({"type": type(value).__module__ + "." + type(value).__qualname__,
                  "repr": repr(value)[:180], "matches": bool(valid)})
    assert valid, ("unexpected default", type(value), value)


def convert(value):
    return value + 1


class Operations:
    @staticmethod
    def convert(value):
        return value + 1

    @classmethod
    def class_convert(cls, value):
        return value + 1

    class Inner:
        @staticmethod
        def convert(value):
            return value + 1


class Payload:
    pass


class Sentinel:
    def __repr__(self):
        return "['NOT SPECIFIED']"


SENTINEL = Sentinel()


def named_callback(value=convert):
    record(value, value is convert and value(2) == 3)


def static_callback(value=Operations.convert):
    record(value, value is Operations.convert and value(2) == 3)


def nested_static_callback(value=Operations.Inner.convert):
    record(value, value is Operations.Inner.convert and value(2) == 3)


def class_callback(value=Operations.class_convert):
    record(value, getattr(value, "__self__", None) is Operations
           and getattr(value, "__func__", None) is Operations.class_convert.__func__
           and value(2) == 3)


def named_builtin(value=operator.neg):
    record(value, value is operator.neg and value(2) == -2)


def partial_callback(value=functools.partial(operator.add, 1)):
    record(value, type(value) is functools.partial and value.func is operator.add
           and value.args == (1,) and value(2) == 3)


def generic_builtin(value=list[Payload]):
    record(value, value == list[Payload])


def generic_typing(value=typing.List[Payload]):
    record(value, value == typing.List[Payload])


def pipe_union(value=Payload | int):
    record(value, value == (Payload | int))


def typing_union(value=typing.Union[Payload, int]):
    record(value, value == typing.Union[Payload, int])


def decimal_value(value=decimal.Decimal("1.25")):
    record(value, type(value) is decimal.Decimal and value == decimal.Decimal("1.25"))


def fraction_value(value=fractions.Fraction(1, 3)):
    record(value, type(value) is fractions.Fraction and value == fractions.Fraction(1, 3))


def date_value(value=datetime.date(2020, 1, 2)):
    record(value, type(value) is datetime.date and value == datetime.date(2020, 1, 2))


def path_value(value=pathlib.PurePosixPath("a")):
    record(value, type(value) is pathlib.PurePosixPath and value == pathlib.PurePosixPath("a"))


def sentinel_value(value=SENTINEL):
    record(value, value is SENTINEL)


def ordinary_list(value=["NOT SPECIFIED"]):
    record(value, type(value) is list and value == ["NOT SPECIFIED"])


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


def observe(func, style):
    CALLS.clear()
    func()
    assert len(CALLS) == 1 and CALLS[0]["matches"]
    CALLS.clear()
    row = {"name": func.__name__, "style": style, "stage": "generate"}
    mod = types.ModuleType("ghostwriter_value_generated")
    sys.modules[mod.__name__] = mod
    try:
        source = ghostwriter.fuzz(func, style=style, annotate=False)
        row["source"] = source
        row["explicit_placeholder"] = "st.nothing()" in source and "TODO:" in source
        row["stage"] = "compile"
        code = compile(source, "<generated>", "exec")
        row["stage"] = "collect"
        exec(code, vars(mod))
        row["stage"] = "execute"
        select_test(mod)()
        row["status"] = "PASS"
    except (Exception, pytest.fail.Exception, BaseExceptionGroup) as exc:
        row.update(status="EXCEPTION", exception=type(exc).__name__, message=str(exc))
    finally:
        row["calls"] = CALLS.copy()
        row["call_count"] = len(CALLS)
        sys.modules.pop(mod.__name__, None)
    print(func.__name__, style, row["status"], row.get("exception", ""))
    return row


def outcome(func):
    try:
        return {"kind": "return", "value": repr(func())}
    except Exception as exc:
        return {"kind": "exception", "type": type(exc).__name__, "message": str(exc)}


def observe_base64():
    if sys.version_info[:2] != (3, 15):
        return {"applicable": False, "reason": "requires Python 3.15 Base64 signature"}
    params = inspect.signature(base64.b64decode).parameters
    assert {"ignorechars", "validate"} <= params.keys(), str(inspect.signature(base64.b64decode))
    source = ghostwriter.magic(base64.b64encode)
    tree = ast.parse(source)
    rows = []
    for name in ("ignorechars", "validate"):
        original = params[name].default
        # Capture the actual decorator strategy arguments, not a guessed literal.
        expressions = {
            ast.unparse(keyword.value)
            for node in ast.walk(tree) if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name) and node.func.id == "given"
            for keyword in node.keywords if keyword.arg == name
        }
        for expr in sorted(expressions):
            expr_ast = ast.parse(expr, mode="eval").body
            if not (isinstance(expr_ast, ast.Call)
                    and isinstance(expr_ast.func, ast.Attribute)
                    and expr_ast.func.attr == "just"
                    and len(expr_ast.args) == 1 and not expr_ast.keywords):
                rows.append({"argument": name, "expression": expr, "literal": False})
                continue
            try:
                value = ast.literal_eval(expr_ast.args[0])
            except (ValueError, SyntaxError):
                rows.append({"argument": name, "expression": expr, "literal": False})
                continue
            for sample in (b"YQ==", b"YQ==\n", b"YWI="):
                omitted = outcome(lambda: base64.b64decode(sample))
                default = outcome(lambda: base64.b64decode(sample, **{name: original}))
                generated = outcome(lambda: base64.b64decode(sample, **{name: value}))
                assert omitted == default, (sample, name, omitted, default)
                rows.append({"argument": name, "sample": repr(sample),
                             "expression": expr, "literal": True,
                             "original_type": type(original).__qualname__,
                             "generated_type": type(value).__qualname__,
                             "omitted": omitted, "real_default": default,
                             "generated_literal": generated, "difference": generated != default})
        if not expressions:
            rows.append({"argument": name, "expression": None, "literal": False})
    # Ordinary values used by this API remain supported.
    assert base64.b64decode(b"YQ==", validate=False) == b"a"
    assert base64.b64decode(b"YQ==", validate=True) == b"a"
    return {"applicable": True, "signature": str(inspect.signature(base64.b64decode)),
            "source": source, "rows": rows}


def main():
    settings.register_profile("value_observation", derandomize=True, database=None,
                              max_examples=20, deadline=None, report_multiple_bugs=False)
    settings.load_profile("value_observation")
    funcs = (named_callback, static_callback, nested_static_callback, class_callback,
             named_builtin, partial_callback, generic_builtin, generic_typing,
             pipe_union, typing_union, decimal_value, fraction_value, date_value,
             path_value, sentinel_value, ordinary_list)
    rows = [observe(func, style) for style in ("pytest", "unittest") for func in funcs]
    report = {"python": sys.version, "hypothesis_version": hypothesis.__version__,
              "hypothesis_file": hypothesis.__file__, "ghostwriter_file": ghostwriter.__file__,
              "fixture_file": __file__, "rows": rows, "base64": observe_base64()}
    payload = json.dumps(report, ensure_ascii=True, separators=(",", ":")) + "\n"
    Path(sys.argv[1]).write_bytes(payload.encode("utf-8"))
    print("OBSERVATIONS_SHA256=" + hashlib.sha256(payload.encode("utf-8")).hexdigest())
    print("OBSERVATIONS_JSON=" + payload.rstrip("\n"))
