"""Disposable public-API observations; not an accepted regression suite."""
import fractions
import inspect
import json
import sys
import unittest
from pathlib import Path
from typing import Literal

import hypothesis
from hypothesis import settings, strategies as st
from hypothesis.extra import ghostwriter

CALLS = []

def encode_value0(value0: Literal[2]):
    return str(value0)

def encode_number(number: Literal[2]):
    return str(number)

def decode_number(encoded: str):
    return int(encoded)

def bad_value1(value1: Literal[2]):
    return value1 + 1

def bad_number(number: Literal[2]):
    return number + 1

def identity_int(number: int):
    return number

def stable_result(x: Literal[2], result: Literal[7] = 7):
    assert result == 7, ("configuration changed", result)
    return x

def stable_config(x: Literal[2], config: Literal[7] = 7):
    assert config == 7
    return x

def equiv_first(result_equiv_first: Literal[2]):
    CALLS.append(("first", result_equiv_first))
    return result_equiv_first + 1

def equiv_second(result_equiv_first: Literal[2]):
    CALLS.append(("second", result_equiv_first))
    return result_equiv_first + 1

def equiv_first_control(number: Literal[2]):
    CALLS.append(("first", number))
    return number + 1

def equiv_second_control(number: Literal[2]):
    CALLS.append(("second", number))
    return number + 1

def module_collision(ghostwriter_seed_probe: Literal[1]):
    CALLS.append(("target", ghostwriter_seed_probe))
    assert ghostwriter_seed_probe == 1

def module_control(number: Literal[1]):
    CALLS.append(("target", number))
    assert number == 1

def select_fractions(fractions):
    return lambda flag: fractions if flag else None

def select_distinct(fractions):
    return lambda flag: fractions if flag else False

def label(value):
    if value is fractions:
        return "module"
    if value is st.fractions:
        return "strategy"
    return "other:" + repr(value)

def observe_operands(a, b):
    left, right = label(a(True)), label(b(True))
    CALLS.append(("operands", left, right))
    return int(left == "strategy") + int(right == "strategy")

def binary_collision(
    a=select_fractions(fractions),
    b=select_fractions(st.fractions),
    marker: fractions.Fraction = fractions.Fraction(0),
):
    return observe_operands(a, b)

def binary_control(
    a=select_fractions(fractions),
    b=select_distinct(st.fractions),
    marker: fractions.Fraction = fractions.Fraction(0),
):
    return observe_operands(a, b)

def direct_callbacks(
    a=select_fractions(fractions),
    b=select_fractions(st.fractions),
    marker: fractions.Fraction = fractions.Fraction(0),
):
    seen = (label(a(True)), label(b(True)))
    CALLS.append(("direct", *seen))
    assert seen == ("module", "strategy"), seen

def nested_callbacks(
    callbacks=[select_fractions(fractions), select_fractions(st.fractions)],
    marker: fractions.Fraction = fractions.Fraction(0),
):
    seen = tuple(label(fn(True)) for fn in callbacks)
    CALLS.append(("nested", *seen))
    assert seen == ("module", "strategy"), seen

def literal_list(callbacks=[1, 2]):
    CALLS.append(("literal_list", *callbacks))
    assert callbacks == [1, 2]

def generated(source):
    ns = {"__name__": "ghostwriter_observation"}
    exec(compile(source, "<generated>", "exec"), ns)
    functions = [
        obj for key, obj in ns.items()
        if key.startswith("test_") and inspect.isfunction(obj)
    ]
    for obj in functions:
        obj()
    count = len(functions)
    for obj in ns.values():
        if isinstance(obj, type) and issubclass(obj, unittest.TestCase):
            for name in unittest.defaultTestLoader.getTestCaseNames(obj):
                getattr(obj(name), name)()
                count += 1
    assert count, "No generated test was invoked"
    return count

def observe(name, make_source):
    CALLS.clear()
    row = {"name": name, "stage": "generate"}
    try:
        source = make_source()
        row["source"] = source
        row["stage"] = "execute"
        row["test_count"] = generated(source)
        row["status"] = "PASS"
    except Exception as exc:
        row.update(status="EXCEPTION", exception=type(exc).__name__, message=str(exc))
    row["calls"] = sorted(set(tuple(call) for call in CALLS), key=repr)
    print(name, row["status"], row.get("exception", ""), row.get("message", "")[:250])
    return row

def main():
    settings.register_profile(
        "bounded_observation", derandomize=True, database=None,
        max_examples=40, deadline=None
    )
    settings.load_profile("bounded_observation")
    assert decode_number(encode_value0(2)) == decode_number(encode_number(2)) == 2
    assert identity_int(bad_value1(2)) == identity_int(bad_number(2)) == 3 != 2
    assert stable_result(stable_result(2, 7), 7) == stable_config(stable_config(2, 7), 7) == 2
    assert equiv_first(2) == equiv_second(2) == equiv_first_control(2) == equiv_second_control(2)
    module_collision(1)
    module_control(1)
    assert binary_collision() == binary_control() == 1
    for a in (select_fractions(fractions), select_fractions(st.fractions)):
        for b in (select_fractions(fractions), select_fractions(st.fractions)):
            assert binary_collision(a,b) == binary_collision(b,a)
    direct_callbacks()
    nested_callbacks()
    literal_list()
    cases = {}
    for style in ("pytest", "unittest"):
        for name, first, second in [
            ("roundtrip_valid_collision", encode_value0, decode_number),
            ("roundtrip_valid_control", encode_number, decode_number),
            ("roundtrip_invalid_collision", bad_value1, identity_int),
            ("roundtrip_invalid_control", bad_number, identity_int),
        ]:
            cases[name+"_"+style] = lambda first=first, second=second, style=style: ghostwriter.roundtrip(first,second,style=style)
    cases.update({
        "idempotent_collision": lambda: ghostwriter.idempotent(stable_result),
        "idempotent_control": lambda: ghostwriter.idempotent(stable_config),
        "equivalent_collision": lambda: ghostwriter.equivalent(equiv_first,equiv_second),
        "equivalent_control": lambda: ghostwriter.equivalent(equiv_first_control,equiv_second_control),
        "module_collision": lambda: ghostwriter.fuzz(module_collision),
        "module_control": lambda: ghostwriter.fuzz(module_control),
        "binary_collision": lambda: ghostwriter.binary_operation(binary_collision,associative=False,commutative=True,identity=None),
        "binary_control": lambda: ghostwriter.binary_operation(binary_control,associative=False,commutative=True,identity=None),
        "direct_callbacks": lambda: ghostwriter.fuzz(direct_callbacks),
        "nested_callbacks": lambda: ghostwriter.fuzz(nested_callbacks),
        "literal_list": lambda: ghostwriter.fuzz(literal_list),
    })
    report = {
        "python": sys.version,
        "hypothesis_file": hypothesis.__file__,
        "ghostwriter_file": ghostwriter.__file__,
        "hypothesis_version": hypothesis.__version__,
        "fixture_file": __file__,
        "operand_reprs": {
            fn.__name__: [repr(st.just(p.default)) for p in list(inspect.signature(fn).parameters.values())[:2]]
            for fn in (binary_collision,binary_control)
        },
        "rows": [observe(name, make_source) for name,make_source in cases.items()],
    }
    Path(sys.argv[1]).write_bytes((json.dumps(report, indent=2)+"\n").encode("utf-8"))
    # Outcome observations, not an all-green assertion or acceptance gate.
    print("OBSERVATIONS_JSON="+json.dumps(report,separators=(",",":")))
