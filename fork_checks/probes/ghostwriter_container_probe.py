"""Observe generated container and filter strategies."""
import functools
import hashlib
import inspect
import json
import operator
import sys
import types
import typing
import unittest
from dataclasses import dataclass
from pathlib import Path
from typing import NewType

import hypothesis
import pytest
from hypothesis import find, settings, strategies as st
from hypothesis.extra import ghostwriter

CALLS = []


@dataclass(frozen=True)
class Payload:
    number: int


def record(name, value, valid, nonempty=True):
    CALLS.append({"name": name, "repr": repr(value)[:180],
                  "matches": bool(valid), "nonempty": bool(nonempty)})
    assert valid, ("unexpected value", name, value)


def direct(value: Payload):
    record("direct", value, type(value) is Payload)


def list_values(value: list[Payload]):
    record("list_values", value, type(value) is list
           and all(type(x) is Payload for x in value), value)


def tuple_fixed(value: tuple[Payload, int]):
    record("tuple_fixed", value, type(value) is tuple and len(value) == 2
           and type(value[0]) is Payload and type(value[1]) is int)


def tuple_variable(value: tuple[Payload, ...]):
    record("tuple_variable", value, type(value) is tuple
           and all(type(x) is Payload for x in value), value)


def dict_values(value: dict[str, Payload]):
    record("dict_values", value, type(value) is dict
           and all(type(k) is str and type(v) is Payload for k, v in value.items()), value)


def dict_keys(value: dict[Payload, int]):
    record("dict_keys", value, type(value) is dict
           and all(type(k) is Payload and type(v) is int for k, v in value.items()), value)


def set_values(value: set[Payload]):
    record("set_values", value, type(value) is set
           and all(type(x) is Payload for x in value), value)


def frozenset_values(value: frozenset[Payload]):
    record("frozenset_values", value, type(value) is frozenset
           and all(type(x) is Payload for x in value), value)


def tuple_plain(value: tuple[int, str]):
    record("tuple_plain", value, type(value) is tuple and len(value) == 2
           and type(value[0]) is int and type(value[1]) is str)


def dict_plain(value: dict[str, int]):
    record("dict_plain", value, type(value) is dict
           and all(type(k) is str and type(v) is int for k, v in value.items()), value)


TupleAlias = NewType("TupleAlias", tuple)
DictAlias = NewType("DictAlias", dict)
FixedAlias = NewType("FixedAlias", dict)
NamedFilter = NewType("NamedFilter", int)
PartialFilter = NewType("PartialFilter", int)
MappedAlias = NewType("MappedAlias", Payload)
FlatMappedAlias = NewType("FlatMappedAlias", Payload)


def tuple_registered(value: TupleAlias):
    record("tuple_registered", value, type(value) is tuple and len(value) == 1
           and type(value[0]) is Payload)


def dict_registered(value: DictAlias):
    record("dict_registered", value, type(value) is dict and len(value) == 1
           and all(type(k) is str and type(v) is Payload for k, v in value.items()))


def fixed_registered(value: FixedAlias):
    record("fixed_registered", value, type(value) is dict and set(value) == {"item"}
           and type(value["item"]) is Payload)


def positive(x):
    return x > 0


def named_filter(value: NamedFilter):
    record("named_filter", value, type(value) is int and value > 0)


def partial_filter(value: PartialFilter):
    record("partial_filter", value, type(value) is int and value > 0)


def make_payload(x):
    return Payload(x)


def flat_payload(x):
    return st.builds(Payload, number=st.just(x))


def mapped(value: MappedAlias):
    record("mapped", value, type(value) is Payload)


def flatmapped(value: FlatMappedAlias):
    record("flatmapped", value, type(value) is Payload)


def add_payload(value, *, item):
    return value + item.number


def bound_partial(value=functools.partial(add_payload, item=Payload(2))):
    record("bound_partial", value, type(value) is functools.partial
           and value.func is add_payload and type(value.keywords["item"]) is Payload
           and value.keywords["item"] == Payload(2) and value(3) == 5)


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


def observe(func, style, inferred):
    CALLS.clear()
    row = {"name": func.__name__, "style": style, "stage": "direct_inference"}
    mod = types.ModuleType("ghostwriter_container_generated")
    sys.modules[mod.__name__] = mod
    try:
        if inferred:
            annotation = typing.get_type_hints(func)["value"]
            strategy = st.from_type(annotation)
            row["inferred_repr"] = repr(strategy)
            value = find(strategy, lambda x: True, settings=settings(
                database=None, derandomize=True, max_examples=100, deadline=None))
            func(value)
        else:
            func()
        assert CALLS and all(x["matches"] for x in CALLS)
        row["direct_calls"] = CALLS.copy()
        CALLS.clear()
        row["stage"] = "generate"
        source = ghostwriter.fuzz(func, style=style, annotate=False)
        row["source"] = source
        row["explicit_placeholder"] = "st.nothing()" in source and "TODO:" in source
        row["stage"] = "collect"
        exec(compile(source, "<generated>", "exec"), vars(mod))
        row["stage"] = "execute"
        select_test(mod)()
        row["status"] = "PASS"
    except (Exception, pytest.fail.Exception, BaseExceptionGroup) as exc:
        row.update(status="EXCEPTION", exception=type(exc).__name__, message=str(exc))
    finally:
        row["call_count"] = len(CALLS)
        row["nonempty_calls"] = sum(c["nonempty"] for c in CALLS)
        row["argument_matches"] = bool(CALLS) and all(c["matches"] for c in CALLS)
        row["examples"] = CALLS[:3]
        sys.modules.pop(mod.__name__, None)
    print(func.__name__, style, row["status"], row["stage"], row.get("exception", ""))
    return row


def main():
    settings.register_profile("container_observation", derandomize=True, database=None,
                              max_examples=30, deadline=None, report_multiple_bugs=False)
    settings.load_profile("container_observation")
    for type_, strategy in (
        (TupleAlias, st.tuples(st.builds(Payload, number=st.integers()))),
        (DictAlias, st.dictionaries(st.just("item"), st.builds(Payload, number=st.integers()),
                                    min_size=1, max_size=1)),
        (FixedAlias, st.fixed_dictionaries({"item": st.builds(Payload, number=st.integers())})),
        (NamedFilter, st.integers(-3, 3).filter(positive)),
        (PartialFilter, st.integers(-3, 3).filter(functools.partial(operator.lt, 0))),
        (MappedAlias, st.integers().map(make_payload)),
        (FlatMappedAlias, st.integers().flatmap(flat_payload)),
    ):
        st.register_type_strategy(type_, strategy)
    funcs = (direct, list_values, tuple_fixed, tuple_variable, dict_values, dict_keys,
             set_values, frozenset_values, tuple_plain, dict_plain, tuple_registered,
             dict_registered, fixed_registered, named_filter, partial_filter, mapped,
             flatmapped, bound_partial)
    rows = [observe(func, style, func is not bound_partial)
            for style in ("pytest", "unittest") for func in funcs]
    report = {"python": sys.version, "hypothesis_version": hypothesis.__version__,
              "hypothesis_file": hypothesis.__file__, "ghostwriter_file": ghostwriter.__file__,
              "fixture_file": __file__, "rows": rows}
    payload = json.dumps(report, ensure_ascii=True, separators=(",", ":")) + "\n"
    Path(sys.argv[1]).write_bytes(payload.encode("utf-8"))
    print("OBSERVATIONS_SHA256=" + hashlib.sha256(payload.encode("utf-8")).hexdigest())
    print("OBSERVATIONS_JSON=" + payload.rstrip("\n"))
