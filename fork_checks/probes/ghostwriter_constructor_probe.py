"""Observe generated regex, shared, recursive and permutation strategies."""
import hashlib
import inspect
import json
import re
import sys
import traceback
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
from hypothesis.strategies._internal.lazy import LazyStrategy, unwrap_strategies

CALLS = []


@dataclass(frozen=True)
class Payload:
    number: int


def record(value, valid):
    CALLS.append({"repr": repr(value)[:180], "matches": bool(valid)})
    assert valid, value


def uppercase(value):
    return value.upper()


def only_a(value):
    return value == "a"


def suffix_strategy(value):
    return st.just(value + "!")


def extend_list(values):
    return st.lists(values, min_size=1, max_size=2)


def tree_matches(value, leaf):
    if isinstance(value, list):
        return all(tree_matches(child, leaf) for child in value)
    return leaf(value)


RegexPlain = NewType("RegexPlain", str)
RegexCompiled = NewType("RegexCompiled", str)
RegexMap = NewType("RegexMap", str)
RegexFilter = NewType("RegexFilter", str)
RegexFlatmap = NewType("RegexFlatmap", str)
RegexAlphabetList = NewType("RegexAlphabetList", str)
RegexAlphabetTuple = NewType("RegexAlphabetTuple", str)
PermutationList = NewType("PermutationList", list)
PermutationTuple = NewType("PermutationTuple", list)
SharedPlain = NewType("SharedPlain", int)
SharedPayload = NewType("SharedPayload", Payload)
RecursiveBuiltin = NewType("RecursiveBuiltin", object)
RecursiveNamed = NewType("RecursiveNamed", object)
RecursivePayload = NewType("RecursivePayload", object)


def regex_plain(value: RegexPlain):
    record(value, type(value) is str and value in ("a", "b"))


def regex_compiled(value: RegexCompiled):
    record(value, type(value) is str and value in ("a", "b"))


def regex_map(value: RegexMap):
    record(value, type(value) is str and value in ("A", "B"))


def regex_filter(value: RegexFilter):
    record(value, value == "a")


def regex_flatmap(value: RegexFlatmap):
    record(value, type(value) is str and value in ("a!", "b!"))


def regex_alphabet_list(value: RegexAlphabetList):
    record(value, value in ("a", "b"))


def regex_alphabet_tuple(value: RegexAlphabetTuple):
    record(value, value in ("a", "b"))


def permutation_list(value: PermutationList):
    record(value, type(value) is list and sorted(value) == [1, 2, 3])


def permutation_tuple(value: PermutationTuple):
    record(value, type(value) is list and sorted(value) == [1, 2, 3])


def shared_plain(value: SharedPlain):
    record(value, type(value) is int and 0 <= value <= 2)


def shared_payload(value: SharedPayload):
    record(value, type(value) is Payload and type(value.number) is int)


def recursive_builtin(value: RecursiveBuiltin):
    record(value, tree_matches(value, lambda x: type(x) is int and 0 <= x <= 2))


def recursive_named(value: RecursiveNamed):
    record(value, tree_matches(value, lambda x: type(x) is int and 0 <= x <= 2))


def recursive_payload(value: RecursivePayload):
    record(value, tree_matches(value, lambda x: type(x) is Payload and type(x.number) is int))


def describe_imports(strategy):
    try:
        return {"imports": sorted(map(repr, ghostwriter._imports_for_strategy(strategy)))}
    except Exception as exc:
        return {"exception": type(exc).__name__, "message": str(exc),
                "traceback": traceback.format_exc()}


def describe(strategy):
    raw = unwrap_strategies(strategy)
    result = {"input_type": type(strategy).__name__, "input_repr": repr(strategy),
              "unwrapped_type": type(raw).__name__, "unwrapped_repr": repr(raw),
              "input_imports": describe_imports(strategy),
              "unwrapped_imports": describe_imports(raw),
              "transforms": [str(method) + ":" + getattr(fn, "__qualname__", repr(fn))
                             for method, fn, *_ in getattr(strategy, "_transformations", ())]}
    if isinstance(strategy, LazyStrategy):
        result["lazy_arg_types"] = [type(v).__name__ for v in strategy._LazyStrategy__args]
        result["lazy_kwarg_types"] = {
            k: type(v).__name__ for k, v in strategy._LazyStrategy__kwargs.items()
        }
    if isinstance(getattr(raw, "base", None), st.SearchStrategy):
        result["base_imports"] = describe_imports(raw.base)
        result["base_repr"] = repr(raw.base)
    extend = getattr(raw, "extend", None)
    if callable(extend):
        result["extend_imports"] = sorted(map(repr, ghostwriter._imports_for_object(extend)))
    return result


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
    row = {"name": func.__name__, "style": style, "stage": "direct_inference"}
    mod = types.ModuleType("ghostwriter_constructor_generated")
    sys.modules[mod.__name__] = mod
    try:
        annotation = typing.get_type_hints(func)["value"]
        strategy = st.from_type(annotation)
        func(find(strategy, lambda x: True, settings=settings(
            database=None, derandomize=True, max_examples=100, deadline=None)))
        assert CALLS and all(c["matches"] for c in CALLS)
        row["direct_calls"] = CALLS.copy()
        CALLS.clear()
        row["stage"] = "inspect"
        row["strategy"] = describe(strategy)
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
        row.update(status="EXCEPTION", exception=type(exc).__name__, message=str(exc),
                   traceback=traceback.format_exc())
    finally:
        row["call_count"] = len(CALLS)
        row["argument_matches"] = bool(CALLS) and all(c["matches"] for c in CALLS)
        row["examples"] = CALLS[:3]
        sys.modules.pop(mod.__name__, None)
    print(func.__name__, style, row["status"], row["stage"], row.get("exception", ""))
    return row


def main():
    settings.register_profile("constructor_observation", derandomize=True, database=None,
                              max_examples=30, deadline=None, report_multiple_bugs=False)
    settings.load_profile("constructor_observation")
    for type_, strategy in (
        (RegexPlain, st.from_regex("[ab]", fullmatch=True)),
        (RegexCompiled, st.from_regex(re.compile("[ab]"), fullmatch=True)),
        (RegexMap, st.from_regex("[ab]", fullmatch=True).map(uppercase)),
        (RegexFilter, st.from_regex("[ab]", fullmatch=True).filter(only_a)),
        (RegexFlatmap, st.from_regex("[ab]", fullmatch=True).flatmap(suffix_strategy)),
        (RegexAlphabetList, st.from_regex("[ab]", fullmatch=True, alphabet=["a", "b"])),
        (RegexAlphabetTuple, st.from_regex("[ab]", fullmatch=True, alphabet=("a", "b"))),
        (PermutationList, st.permutations([1, 2, 3])),
        (PermutationTuple, st.permutations((1, 2, 3))),
        (SharedPlain, st.shared(st.integers(0, 2), key="plain")),
        (SharedPayload, st.shared(st.builds(Payload, number=st.integers()), key="payload")),
        (RecursiveBuiltin, st.recursive(st.integers(0, 2), st.lists, max_leaves=3)),
        (RecursiveNamed, st.recursive(st.integers(0, 2), extend_list, max_leaves=3)),
        (RecursivePayload, st.recursive(st.builds(Payload, number=st.integers()), st.lists, max_leaves=3)),
    ):
        st.register_type_strategy(type_, strategy)
    funcs = (regex_plain, regex_compiled, regex_map, regex_filter, regex_flatmap,
             regex_alphabet_list, regex_alphabet_tuple, permutation_list, permutation_tuple,
             shared_plain, shared_payload, recursive_builtin, recursive_named, recursive_payload)
    rows = [observe(func, style) for style in ("pytest", "unittest") for func in funcs]
    report = {"python": sys.version, "hypothesis_version": hypothesis.__version__,
              "hypothesis_file": hypothesis.__file__, "ghostwriter_file": ghostwriter.__file__,
              "fixture_file": __file__, "rows": rows}
    payload = json.dumps(report, ensure_ascii=True, separators=(",", ":")) + "\n"
    Path(sys.argv[1]).write_bytes(payload.encode("utf-8"))
    print("OBSERVATIONS_SHA256=" + hashlib.sha256(payload.encode("utf-8")).hexdigest())
    print("OBSERVATIONS_JSON=" + payload.rstrip("\n"))
