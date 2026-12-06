"""Compare generated expressions with the dependencies of the inferred strategies."""
import hashlib
import inspect
import json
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
from hypothesis.strategies._internal.strategies import FilteredStrategy

CALLS = []


@dataclass(frozen=True)
class Payload:
    number: int


def positive(value):
    return value > 0


def odd(value):
    return value % 2 == 1


def below_three(value):
    return value < 3


def record(name, value, valid):
    CALLS.append({"name": name, "repr": repr(value)[:100], "matches": bool(valid)})
    assert valid, (name, value)


PlainFixed = NewType("PlainFixed", dict)
PayloadFixed = NewType("PayloadFixed", dict)
OptionalFixed = NewType("OptionalFixed", dict)
PlainDict = NewType("PlainDict", dict)
Optimized = NewType("Optimized", int)
Retained = NewType("Retained", int)
Combined = NewType("Combined", int)
Sampled = NewType("Sampled", int)
Just = NewType("Just", int)
Mapped = NewType("Mapped", int)


def plain_fixed(value: PlainFixed):
    record("plain_fixed", value, type(value) is dict and set(value) == {"item"}
           and type(value["item"]) is int)


def payload_fixed(value: PayloadFixed):
    record("payload_fixed", value, type(value) is dict and set(value) == {"item"}
           and type(value["item"]) is Payload)


def optional_fixed(value: OptionalFixed):
    record("optional_fixed", value, type(value) is dict and "item" in value
           and set(value) <= {"item", "extra"} and all(type(v) is int for v in value.values()))


def plain_dict(value: PlainDict):
    record("plain_dict", value, type(value) is dict and set(value) == {"item"}
           and type(value["item"]) is int)


def optimized(value: Optimized):
    record("optimized", value, type(value) is int and positive(value))


def retained(value: Retained):
    record("retained", value, type(value) is int and odd(value))


def combined(value: Combined):
    record("combined", value, type(value) is int and positive(value) and odd(value))


def sampled(value: Sampled):
    record("sampled", value, type(value) is int and odd(value))


def just(value: Just):
    record("just", value, type(value) is int and odd(value))


def named_map(value: Mapped):
    record("named_map", value, type(value) is int and value in (0, 1))


def tuple_payload(value: tuple[Payload, int]):
    record("tuple_payload", value, type(value) is tuple and len(value) == 2
           and type(value[0]) is Payload and type(value[1]) is int)


def dict_payload_value(value: dict[str, Payload]):
    record("dict_payload_value", value, type(value) is dict
           and all(type(k) is str and type(v) is Payload for k, v in value.items()))


def dict_payload_key(value: dict[Payload, int]):
    record("dict_payload_key", value, type(value) is dict
           and all(type(k) is Payload and type(v) is int for k, v in value.items()))


def list_payload(value: list[Payload]):
    record("list_payload", value, type(value) is list and all(type(x) is Payload for x in value))


def describe_imports(strategy):
    try:
        return {"imports": sorted(map(repr, ghostwriter._imports_for_strategy(strategy)))}
    except Exception as exc:
        return {"exception": type(exc).__name__, "message": str(exc),
                "traceback": traceback.format_exc()}


def transform_names(strategy):
    return [str(method) + ":" + getattr(fn, "__qualname__", repr(fn))
            for method, fn, *_ in getattr(strategy, "_transformations", ())]


def describe(strategy):
    raw = unwrap_strategies(strategy)
    info = {
        "input_type": type(strategy).__name__,
        "input_repr": repr(strategy),
        "unwrapped_type": type(raw).__name__,
        "unwrapped_repr": repr(raw),
        "input_transforms": transform_names(strategy),
        "unwrapped_transforms": transform_names(raw),
        "input_imports": describe_imports(strategy),
        "unwrapped_imports": describe_imports(raw),
    }
    if isinstance(raw, FilteredStrategy):
        info["flat_conditions"] = [
            getattr(f, "__qualname__", repr(f)) for f in raw.flat_conditions
        ]
    if isinstance(strategy, LazyStrategy):
        info["lazy_arg_types"] = [type(a).__name__ for a in strategy._LazyStrategy__args]
        info["lazy_kwarg_types"] = {
            k: type(v).__name__ for k, v in strategy._LazyStrategy__kwargs.items()
        }
    children = []
    base = getattr(raw, "mapped_strategy", raw)
    for key in ("element_strategy", "tuple_suffixes"):
        child = getattr(base, key, None)
        if child is not None:
            children.append({"field": key, "type": type(unwrap_strategies(child)).__name__,
                             "repr": repr(child), "dependencies": describe_imports(child)})
    for index, child in enumerate(getattr(base, "element_strategies", ())):
        children.append({"field": f"element_strategies[{index}]", "repr": repr(child),
                         "dependencies": describe_imports(child)})
    info["children"] = children
    return info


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
    mod = types.ModuleType("ghostwriter_import_generated")
    sys.modules[mod.__name__] = mod
    try:
        annotation = typing.get_type_hints(func)["value"]
        strategy = st.from_type(annotation)
        value = find(strategy, lambda x: True, settings=settings(
            database=None, derandomize=True, max_examples=100, deadline=None))
        func(value)
        assert CALLS and all(x["matches"] for x in CALLS)
        row["direct_calls"] = CALLS.copy()
        CALLS.clear()
        row["stage"] = "inspect"
        row["strategy"] = describe(strategy)
        row["stage"] = "generate"
        source = ghostwriter.fuzz(func, style=style, annotate=False)
        row["source"] = source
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
    settings.register_profile("strategy_import_observation", derandomize=True, database=None,
                              max_examples=30, deadline=None, report_multiple_bugs=False)
    settings.load_profile("strategy_import_observation")
    for type_, strategy in (
        (PlainFixed, st.fixed_dictionaries({"item": st.integers()})),
        (PayloadFixed, st.fixed_dictionaries({"item": st.builds(Payload, number=st.integers())})),
        (OptionalFixed, st.fixed_dictionaries({"item": st.integers()}, optional={"extra": st.integers()})),
        (PlainDict, st.dictionaries(st.just("item"), st.integers(), min_size=1, max_size=1)),
        (Optimized, st.integers(-3, 3).filter(positive)),
        (Retained, st.integers(-3, 3).filter(odd)),
        (Combined, st.integers(-3, 3).filter(positive).filter(odd)),
        (Sampled, st.sampled_from([1, 2, 3]).filter(odd)),
        (Just, st.just(1).filter(odd)),
        (Mapped, st.integers(-3, 3).map(positive).map(int)),
    ):
        st.register_type_strategy(type_, strategy)
    funcs = (plain_fixed, payload_fixed, optional_fixed, plain_dict, optimized,
             retained, combined, sampled, just, named_map, tuple_payload,
             dict_payload_value, dict_payload_key, list_payload)
    rows = [observe(func, style) for style in ("pytest", "unittest") for func in funcs]
    report = {"python": sys.version, "hypothesis_version": hypothesis.__version__,
              "hypothesis_file": hypothesis.__file__, "ghostwriter_file": ghostwriter.__file__,
              "fixture_file": __file__, "rows": rows}
    payload = json.dumps(report, ensure_ascii=True, separators=(",", ":")) + "\n"
    Path(sys.argv[1]).write_bytes(payload.encode("utf-8"))
    print("OBSERVATIONS_SHA256=" + hashlib.sha256(payload.encode("utf-8")).hexdigest())
    print("OBSERVATIONS_JSON=" + payload.rstrip("\n"))
