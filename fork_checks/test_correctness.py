"""Identical public-API correctness cases for upstream and the fork.

No expected-failure marks: an unresolved defect must remain visible.
Run against separately installed, revision-pinned distributions.
"""
import builtins
import enum
import fractions
import importlib
import itertools
import sys
from typing import Literal
from unittest import mock

import pytest
from hypothesis import given, settings, strategies as st
from hypothesis.errors import Unsatisfiable
from hypothesis.extra import ghostwriter


settings.register_profile(
    "fork_comparison", derandomize=True, database=None, max_examples=50, deadline=None
)
settings.load_profile("fork_comparison")


def generated_test(source):
    namespace = {}
    exec(source, namespace)
    tests = [
        value for name, value in namespace.items()
        if name.startswith("test_") and callable(value)
    ]
    assert len(tests) == 1, source
    return tests[0]


def fuzz(target):
    generated_test(ghostwriter.fuzz(target))()


def test_GW_001_literals():
    # The original #4994 public API contract.
    takes_modes("text")
    takes_modes("binary")
    takes_modes("lists()")
    fuzz(takes_modes)


def takes_modes(mode: Literal["text", "binary", "lists()"]):
    assert mode in ("text", "binary", "lists()"), mode


def takes_factory(factory=st.text):
    assert factory is st.text


def test_GW_001_strategy_reference():
    # Control: actual strategy objects must still be qualified.
    takes_factory()
    fuzz(takes_factory)


def takes_callback(callback=lambda text=1: text):
    assert callback() == 1, callback()


def test_GW_002_local_binding():
    takes_callback()
    fuzz(takes_callback)


def select_fractions(fractions):
    return lambda flag: fractions if flag else None


def module_default(value: fractions.Fraction, callback=select_fractions(fractions)):
    return callback(True)


def strategy_default(
    value: fractions.Fraction, callback=select_fractions(st.fractions)
):
    return callback(True)


def test_GW_003_distinct_captures():
    # Both original defaults are meaningful, even though their repr is similar.
    assert module_default(fractions.Fraction(0)) is fractions
    assert strategy_default(fractions.Fraction(0)) is st.fractions
    test = generated_test(ghostwriter.equivalent(module_default, strategy_default))
    with mock.patch.object(
        sys.modules[__name__], "module_default", wraps=module_default
    ) as calls:
        test()
    observed = {call.kwargs["callback"](True) for call in calls.call_args_list}
    assert observed == {fractions, st.fractions}, observed


def takes_prefix(value: Literal["builtins.marker"]):
    assert value == "builtins.marker", value


def takes_main_prefix(value: Literal["__main__.marker"]):
    assert value == "__main__.marker", value


def takes_strategy_prefix(value: Literal["hypothesis.strategies.marker"]):
    assert value == "hypothesis.strategies.marker", value


def test_GW_004_module_prefixes():
    takes_prefix("builtins.marker")
    takes_main_prefix("__main__.marker")
    takes_strategy_prefix("hypothesis.strategies.marker")
    fuzz(takes_prefix)
    fuzz(takes_main_prefix)
    fuzz(takes_strategy_prefix)


class DebugDefault:
    def __repr__(self):
        return 'lambda xs: f"{builtins.len(xs)=}"'

    def __call__(self, xs):
        return f"{builtins.len(xs)=}"


def takes_debug(callback=DebugDefault()):
    assert callback([0]) == "builtins.len(xs)=1", callback([0])


def test_GW_005_debug_label():
    takes_debug()
    fuzz(takes_debug)


def test_GW_005_debug_label_lambda(tmp_path, monkeypatch):
    module = load_fixture(
        tmp_path, monkeypatch, "debug_lambda_example",
        'import builtins\n'
        'def target(callback=lambda xs: f"{builtins.len(xs)=}"):\n'
        '    assert callback([0]) == "builtins.len(xs)=1", callback([0])\n',
    )
    module.target()
    fuzz(module.target)


class NestedDebugDefault:
    def __repr__(self):
        return (
            'lambda obj: f"""{builtins.len([])=}|{obj:{(builtins.len([1])'
            ' # nested field\n) = }}|{builtins.len([1, 2])=}"""'
        )

    def __call__(self, obj):
        return eval(repr(self))(obj)


def takes_nested_debug(callback=NestedDebugDefault()):
    class EchoSpec:
        def __format__(self, spec):
            return spec

    obj = EchoSpec()
    assert callback(obj) == NestedDebugDefault()(obj)


def test_GW_005_nested_format():
    if sys.version_info < (3, 12):
        pytest.skip("requires PEP 701")
    takes_nested_debug()
    fuzz(takes_nested_debug)


def test_GW_005_nested_format_lambda(tmp_path, monkeypatch):
    if sys.version_info < (3, 12):
        pytest.skip("requires PEP 701")
    module = load_fixture(
        tmp_path, monkeypatch, "nested_debug_lambda_example",
        'import builtins\n'
        'SOURCE = (\n'
        '    \'lambda obj: f"""{builtins.len([])=}|{obj:{(builtins.len([1])\'\n'
        '    \' # nested field\\n) = }}|{builtins.len([1, 2])=}"""\'\n'
        ')\n'
        'class EchoSpec:\n'
        '    def __format__(self, spec):\n'
        '        return spec\n'
        'def target(callback=lambda obj: f"""{builtins.len([])=}|'
        '{obj:{(builtins.len([1]) # nested field\n'
        ') = }}|{builtins.len([1, 2])=}"""):\n'
        '    obj = EchoSpec()\n'
        '    assert callback(obj) == eval(SOURCE)(obj), callback(obj)\n',
    )
    module.target()
    fuzz(module.target)


def takes_cleanup(a=".filter(_can_hash)", b="lambda x: <unknown>)"):
    assert a == ".filter(_can_hash)", a
    assert b == "lambda x: <unknown>)", b


def test_GW_006_cleanup_literals():
    takes_cleanup()
    fuzz(takes_cleanup)


def load_fixture(tmp_path, monkeypatch, name, source):
    # Real source file so Ghostwriter's inspect-based representation works.
    (tmp_path / f"{name}.py").write_text(source, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, name, raising=False)
    importlib.invalidate_caches()
    return importlib.import_module(name)


def test_GW_007_template_expression(tmp_path, monkeypatch):
    if sys.version_info < (3, 14):
        pytest.skip("requires Python 3.14 template strings")
    module = load_fixture(
        tmp_path, monkeypatch, "template_example",
        'import builtins\n'
        'def target(callback=lambda xs: t"{builtins.len(xs)}"):\n'
        '    item, = callback([0]).interpolations\n'
        '    assert item.value == 1\n'
        '    assert item.expression == "builtins.len(xs)", item.expression\n',
    )
    module.target()
    fuzz(module.target)


def test_GW_008_callback_default(tmp_path, monkeypatch):
    module = load_fixture(
        tmp_path, monkeypatch, "default_example",
        'from hypothesis.strategies import text\n'
        'def target(callback=lambda text=text: text):\n'
        '    assert callback() is text\n',
    )
    module.target()
    fuzz(module.target)


def test_GW_009_user_filter(tmp_path, monkeypatch):
    module = load_fixture(
        tmp_path, monkeypatch, "filter_example",
        'def _can_hash(value):\n'
        '    return True\n'
        'class Result(str):\n'
        '    def __repr__(self):\n'
        '        return "filter_example.Result.filter(_can_hash)"\n'
        '    @staticmethod\n'
        '    def filter(predicate):\n'
        '        assert predicate("ok")\n'
        '        return Result("ok")\n'
        'def target(item=Result("ok"), items=[Result("ok")], predicate=_can_hash):\n'
        '    assert (item, items) == ("ok", ["ok"]), (item, items)\n',
    )
    module.target()
    fuzz(module.target)


def test_GW_009_user_filter_lambda(tmp_path, monkeypatch):
    module = load_fixture(
        tmp_path, monkeypatch, "filter_lambda_example",
        'def _can_hash(value):\n'
        '    return True\n'
        'class Result(str):\n'
        '    @staticmethod\n'
        '    def filter(predicate):\n'
        '        assert predicate("ok")\n'
        '        return Result("ok")\n'
        'def target(make=lambda kind: kind.filter(_can_hash), predicate=_can_hash):\n'
        '    made = make(Result)\n'
        '    assert made == "ok" and type(made) is Result, made\n'
        '    assert predicate is _can_hash\n',
    )
    module.target()
    fuzz(module.target)


def test_OTHER_001_callable_prototype():
    class Callback:
        def __call__(self, value: str, *, flag: bool = False) -> bytes:
            raise AssertionError("the prototype must not be called")

    @given(st.functions(like=Callback(), returns=st.just(b"generated")))
    def check(callback):
        assert callback("value", flag=True) == b"generated"

    check()


def test_SHARED_001_already_upstream():
    @given(st.shared(st.integers(), key=0), st.shared(st.integers(), key=0))
    def check(a, b):
        assert a == b, (a, b)

    check()


# Educational controls: the same tests must pass on upstream AND the fork.
def educational_placeholder(opaque_argument):
    assert opaque_argument == 7


def test_EDU_001_explicit_placeholder():
    source = ghostwriter.fuzz(educational_placeholder)
    assert "# TODO: replace st.nothing()" in source
    assert "st.nothing()" in source
    with pytest.raises(Unsatisfiable):
        generated_test(source)()
    completed = source.replace("st.nothing()", "st.just(7)")
    generated_test(completed)()


def educational_increment(number: int) -> int:
    assert isinstance(number, int)
    return number + 1


def test_EDU_002_known_inference():
    source = ghostwriter.fuzz(educational_increment)
    assert "st.nothing()" not in source
    assert "# TODO:" not in source
    assert source == ghostwriter.fuzz(educational_increment)
    generated_test(source)()


def test_EDU_003_property_choice():
    # A no-error property is weaker than idempotence; the user chooses.
    fuzz(educational_increment)
    source = ghostwriter.idempotent(educational_increment)
    with pytest.raises(AssertionError):
        generated_test(source)()


# Generated tests for both supported styles must exercise the intended callable.
def run_registered_generated(source, expected_annotation=None):
    import inspect
    import types
    import typing
    import unittest

    module = types.ModuleType("fork_registered_generated")
    with mock.patch.dict(sys.modules, {module.__name__: module}):
        exec(compile(source, "<generated>", "exec"), vars(module))
        tests = []
        for name, value in vars(module).items():
            if name.startswith("test_") and inspect.isfunction(value):
                tests.append(value)
            elif (isinstance(value, type) and value.__module__ == module.__name__
                  and issubclass(value, unittest.TestCase)):
                for method in unittest.defaultTestLoader.getTestCaseNames(value):
                    tests.append(getattr(value(method), method))
        assert len(tests) == 1, source
        if expected_annotation is not None:
            hints = typing.get_type_hints(tests[0].hypothesis.inner_test, include_extras=True)
            assert hints.get("value") == expected_annotation, hints
        tests[0]()


def check_forms(check, cases):
    problems = []
    for style in ("pytest", "unittest"):
        for label, args in cases:
            try:
                check(style, *args)
            except (Exception, pytest.fail.Exception) as exc:
                problems.append(f"{style}/{label}: {type(exc).__name__}: {exc}")
    assert not problems, "\n".join(problems)


@pytest.fixture
def binding_cases(tmp_path, monkeypatch):
    return load_fixture(tmp_path, monkeypatch, "ghostwriter_seed_probe", '''\
from typing import Literal

CALLS = []

def encode_value0(value0: Literal[2]):
    CALLS.append(("encode", value0))
    return str(value0)

def encode_number(number: Literal[2]):
    CALLS.append(("encode", number))
    return str(number)

def decode_number(encoded: str):
    CALLS.append(("decode", encoded))
    return int(encoded)

def bad_value1(value1: Literal[2]):
    CALLS.append(("bad", value1))
    return value1 + 1

def bad_number(number: Literal[2]):
    CALLS.append(("bad", number))
    return number + 1

def identity_int(number: int):
    CALLS.append(("identity", number))
    return number

def stable_result(x: Literal[2], result: Literal[7] = 7):
    CALLS.append(("config", result))
    assert result == 7, ("configuration changed", result)
    return x

def stable_config(x: Literal[2], config: Literal[7] = 7):
    CALLS.append(("config", config))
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
''')


@pytest.fixture
def dependency_cases(tmp_path, monkeypatch):
    return load_fixture(tmp_path, monkeypatch, "ghostwriter_dependency_probe", '''\
import cmath
import math
import re
import typing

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
''')


@pytest.fixture
def exception_cases(tmp_path, monkeypatch):
    return load_fixture(tmp_path, monkeypatch, "ghostwriter_exception_probe", '''\
from typing import Literal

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
''')


def check_roundtrip(style, module, first, second, valid):
    first, second = getattr(module, first), getattr(module, second)
    assert (second(first(2)) == 2) == valid
    module.CALLS.clear()
    source = ghostwriter.roundtrip(first, second, style=style)
    if valid:
        run_registered_generated(source)
    else:
        with pytest.raises(AssertionError):
            run_registered_generated(source)
    if valid:
        assert ("encode", 2) in module.CALLS
        assert ("decode", "2") in module.CALLS
    else:
        assert module.CALLS and len(module.CALLS) % 2 == 0
        for (first_name, original), (second_name, received) in zip(
            module.CALLS[::2], module.CALLS[1::2], strict=True
        ):
            assert first_name == "bad" and second_name == "identity"
            assert received == original + 1


def test_GW_011_roundtrip_binding(binding_cases):
    check_forms(check_roundtrip, [
        ("valid", (binding_cases, "encode_value0", "decode_number", True)),
        ("invalid", (binding_cases, "bad_value1", "identity_int", False)),
    ])


def test_GW_011_roundtrip_controls(binding_cases):
    check_forms(check_roundtrip, [
        ("valid", (binding_cases, "encode_number", "decode_number", True)),
        ("invalid", (binding_cases, "bad_number", "identity_int", False)),
    ])


def check_idempotence(style, module, name):
    func = getattr(module, name)
    assert func(2) == 2
    module.CALLS.clear()
    run_registered_generated(ghostwriter.idempotent(func, style=style))
    assert len(module.CALLS) >= 2
    assert set(module.CALLS) == {("config", 7)}


def test_GW_011_idempotent_binding(binding_cases):
    check_forms(check_idempotence, [("result", (binding_cases, "stable_result"))])


def test_GW_011_idempotent_control(binding_cases):
    check_forms(check_idempotence, [("config", (binding_cases, "stable_config"))])


def check_common_input(style, module, names):
    funcs = tuple(getattr(module, name) for name in names)
    assert funcs[0](2) == funcs[1](2) == 3
    module.CALLS.clear()
    run_registered_generated(ghostwriter.equivalent(*funcs, style=style))
    assert set(module.CALLS) == {("first", 2), ("second", 2)}, module.CALLS


def test_GW_011_equivalent_binding(binding_cases):
    check_forms(check_common_input, [
        ("result", (binding_cases, ("equiv_first", "equiv_second"))),
    ])


def test_GW_011_equivalent_control(binding_cases):
    check_forms(check_common_input, [
        ("number", (binding_cases, ("equiv_first_control", "equiv_second_control"))),
    ])


def check_error_equivalence(style, module, names, expected, relaxed=True):
    funcs = tuple(getattr(module, name) for name in names)
    module.CALLS.clear()
    direct = []
    for func in funcs:
        try:
            result = func(7)
        except RuntimeError as exc:
            direct.append(("error", type(exc)))
        else:
            direct.append(("return", result))
    assert len(module.CALLS) == len(funcs)
    assert all(row["argument_matches"] for row in module.CALLS)
    assert all(outcome == direct[0] for outcome in direct) == expected
    expected_calls = {
        row["function"]: (row.get("raises"), row.get("returns"))
        for row in module.CALLS
    }
    module.CALLS.clear()
    source = ghostwriter.equivalent(
        *funcs, allow_same_errors=relaxed, style=style, annotate=False
    )
    failure = None
    try:
        run_registered_generated(source)
    except (RuntimeError, AssertionError, pytest.fail.Exception) as exc:
        failure = exc
    assert {row["function"] for row in module.CALLS} == set(expected_calls), module.CALLS
    assert all(row["argument_matches"] for row in module.CALLS), module.CALLS
    assert all(
        (row.get("raises"), row.get("returns")) == expected_calls[row["function"]]
        for row in module.CALLS
    ), module.CALLS
    if expected:
        assert failure is None, f"Equivalent functions rejected: {failure}"
    else:
        assert failure is not None, "Different outcomes accepted"
        if isinstance(failure, RuntimeError):
            assert type(failure) in {value for kind, value in direct if kind == "error"}


def binding_error_cases(module, parameters, kind, relaxed=True):
    return [
        (parameter, (
            module, (f"first_{parameter}_{kind}", f"second_{parameter}_{kind}"),
            True, relaxed,
        ))
        for parameter in parameters
    ]


def test_GW_011_exception_locals(exception_cases):
    check_forms(check_error_equivalence,
        binding_error_cases(exception_cases, ("exc_type",), "return")
        + binding_error_cases(exception_cases, ("exc_type", "exc"), "error")
    )


def test_GW_011_exception_local_controls(exception_cases):
    check_forms(check_error_equivalence,
        binding_error_cases(exception_cases, ("config", "exc"), "return")
        + binding_error_cases(exception_cases, ("config",), "error")
        + binding_error_cases(exception_cases, ("exc_type", "exc"), "return", False)
    )


def check_module_binding(style, module, name):
    func = getattr(module, name)
    func(1)
    module.CALLS.clear()
    run_registered_generated(ghostwriter.fuzz(func, style=style, annotate=False))
    assert set(module.CALLS) == {("target", 1)}


def test_GW_012_module_shadow(binding_cases):
    check_forms(check_module_binding, [("module", (binding_cases, "module_collision"))])


def test_GW_012_module_control(binding_cases):
    check_forms(check_module_binding, [("number", (binding_cases, "module_control"))])


def test_GW_012_global_shadow(exception_cases):
    check_forms(check_error_equivalence,
        binding_error_cases(exception_cases, ("target",), "return")
        + binding_error_cases(exception_cases, ("type", "Exception", "pytest"), "error")
    )


def test_GW_012_global_controls(exception_cases):
    check_forms(check_error_equivalence,
        binding_error_cases(exception_cases, ("target", "type", "Exception", "pytest"), "return", False)
        + binding_error_cases(exception_cases, ("type", "Exception", "pytest"), "return")
        + binding_error_cases(exception_cases, ("target",), "error")
    )
    check_error_equivalence(
        "unittest", exception_cases, ("first_pytest_error", "second_pytest_error"), True
    )


def test_GW_014_exact_exception_type(exception_cases):
    check_forms(check_error_equivalence, [
        ("base_child", (exception_cases, ("base_first", "child_second"), False)),
        ("base_child_base", (exception_cases, ("base_first", "child_second", "base_second"), False)),
        ("base_base_child", (exception_cases, ("base_first", "base_second", "child_second"), False)),
    ])


def test_GW_014_exception_controls(exception_cases):
    assert exception_cases.Left.Error.__name__ == exception_cases.Right.Error.__name__
    assert exception_cases.Left.Error is not exception_cases.Right.Error
    check_forms(check_error_equivalence, [
        ("same_base", (exception_cases, ("base_first", "base_second"), True)),
        ("same_child", (exception_cases, ("child_first", "child_second"), True)),
        ("child_base", (exception_cases, ("child_first", "base_second"), False)),
        ("siblings", (exception_cases, ("child_first", "sibling"), False)),
        ("distinct_same_name", (exception_cases, ("left_error", "right_error"), False)),
        ("equal_returns", (exception_cases, ("return_first", "return_second"), True)),
        ("unequal_returns", (exception_cases, ("return_first", "return_different"), False)),
        ("error_return", (exception_cases, ("base_first", "return_second"), False)),
        ("return_error", (exception_cases, ("return_first", "base_second"), False)),
    ])


def check_annotation(style, module, name, annotate):
    import inspect

    func = getattr(module, name)
    func(1.0)
    module.CALLS.clear()
    expected = inspect.signature(func).parameters["value"].annotation if annotate else None
    run_registered_generated(
        ghostwriter.fuzz(func, style=style, annotate=annotate),
        expected_annotation=expected,
    )
    assert set(module.CALLS) == {"number"}


def test_GW_015_fractional_metadata(dependency_cases):
    check_forms(check_annotation, [
        ("fractional", (dependency_cases, "fractional_metadata", True)),
    ])


def test_GW_015_annotation_controls(dependency_cases):
    check_forms(check_annotation, [
        (f"{name}/{annotate}", (dependency_cases, name, annotate))
        for name in ("plain_number", "integer_metadata")
        for annotate in (False, True)
    ] + [("fractional_no_annotation", (dependency_cases, "fractional_metadata", False))])


def check_default(style, module, name, label):
    func = getattr(module, name)
    func()
    module.CALLS.clear()
    run_registered_generated(ghostwriter.fuzz(func, style=style, annotate=False))
    assert set(module.CALLS) == {label}, module.CALLS


def test_GW_016_nested_imports(dependency_cases):
    check_forms(check_default, [
        (name, (dependency_cases, "regex_" + name, name))
        for name in ("list", "tuple", "dict", "key", "deep", "set", "frozenset")
    ])


def test_GW_016_import_controls(dependency_cases):
    check_forms(check_default, [
        ("direct", (dependency_cases, "regex_direct", "direct")),
        *[(name, (dependency_cases, name, name))
          for name in ("literal_list", "literal_tuple", "literal_dict")],
    ])


def check_named_callbacks(style, module, first, second, expected):
    funcs = (getattr(module, first), getattr(module, second))
    module.CALLS.clear()
    assert funcs[0]() == funcs[1]() == 0
    assert set(module.CALLS) == expected
    module.CALLS.clear()
    run_registered_generated(ghostwriter.equivalent(*funcs, style=style, annotate=False))
    assert set(module.CALLS) == expected, module.CALLS


def test_GW_017_same_name_callbacks(dependency_cases):
    check_forms(check_named_callbacks, [
        ("math_cmath", (dependency_cases, "callback_math", "callback_complex", {"math.sqrt", "cmath.sqrt"})),
        ("cmath_math", (dependency_cases, "callback_complex", "callback_math", {"math.sqrt", "cmath.sqrt"})),
    ])


def test_GW_017_callback_controls(dependency_cases):
    check_forms(check_named_callbacks, [
        ("same", (dependency_cases, "callback_math", "callback_same", {"math.sqrt"})),
        ("distinct", (dependency_cases, "callback_math", "callback_distinct", {"math.sqrt", "math.floor"})),
    ])


@pytest.fixture
def extended_annotation_cases(tmp_path, monkeypatch):
    return load_fixture(tmp_path, monkeypatch, "gw_extended_annotation_cases", '''\
from dataclasses import dataclass
from enum import Enum, IntEnum
import re
from typing import Annotated, Literal

CALLS = []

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

def nested_metadata(value: list[Annotated[float, 0.5]]):
    assert type(value) is list and all(type(x) is float for x in value)
    CALLS.append("nested_metadata")

def integer_metadata(value: list[Annotated[float, 1]]):
    assert type(value) is list and all(type(x) is float for x in value)
    CALLS.append("integer_metadata")

def top_class(value: Payload):
    assert type(value) is Payload and type(value.number) is int
    CALLS.append("top_class")

def nested_class(value: Container.Nested):
    assert type(value) is Container.Nested and type(value.number) is int
    CALLS.append("nested_class")

def ordinary_enum(value: Literal[Colour.RED]):
    assert value is Colour.RED
    CALLS.append("ordinary_enum")

def integer_enum(value: Literal[Code.ONE]):
    assert value is Code.ONE
    CALLS.append("integer_enum")

def regex_flag(value: Literal[re.IGNORECASE]):
    assert value is re.IGNORECASE
    CALLS.append("regex_flag")

def integer_literal(value: Literal[1]):
    assert type(value) is int and value == 1
    CALLS.append("integer_literal")
''')


def check_extended_annotation(style, module, name, direct, annotate):
    import inspect

    func = getattr(module, name)
    func(direct)
    module.CALLS.clear()
    expected = inspect.signature(func).parameters["value"].annotation if annotate else None
    source = ghostwriter.fuzz(func, style=style, annotate=annotate)
    run_registered_generated(source, expected_annotation=expected)
    assert module.CALLS and set(module.CALLS) == {name}


def check_enum_annotation(style, module, name, direct):
    import inspect
    import types
    import typing
    import unittest
    from enum import Enum

    func = getattr(module, name)
    func(direct)
    expected = inspect.signature(func).parameters["value"].annotation
    module.CALLS.clear()
    source = ghostwriter.fuzz(func, style=style, annotate=True)
    generated = types.ModuleType("gw_literal_annotation_generated")
    with mock.patch.dict(sys.modules, {generated.__name__: generated}):
        exec(compile(source, "<generated>", "exec"), vars(generated))
        tests = [
            value for name, value in vars(generated).items()
            if name.startswith("test_") and inspect.isfunction(value)
        ]
        for value in vars(generated).values():
            if (isinstance(value, type) and value.__module__ == generated.__name__
                    and issubclass(value, unittest.TestCase)):
                tests.extend(
                    getattr(value(method), method)
                    for method in unittest.defaultTestLoader.getTestCaseNames(value)
                )
        assert len(tests) == 1, source
        hints = typing.get_type_hints(tests[0].hypothesis.inner_test, include_extras=True)
        if "value" in hints:
            actual = hints["value"]
            assert typing.get_origin(actual) is typing.Literal, actual
            left, right = typing.get_args(actual), typing.get_args(expected)
            assert len(left) == len(right)
            assert all(
                type(a) is type(b) and (a is b if isinstance(b, Enum) else a == b)
                for a, b in zip(left, right, strict=True)
            ), (actual, expected)
        # An explicit unfinished strategy is not required to generate values here.
        # This check concerns only the annotation, not inference of enum strategies.


def test_GW_015_nested_metadata(extended_annotation_cases):
    module = extended_annotation_cases
    check_forms(check_extended_annotation, [
        ("nested_fractional", (module, "nested_metadata", [1.0], True)),
    ])


def test_GW_015_nested_metadata_controls(extended_annotation_cases):
    module = extended_annotation_cases
    check_forms(check_extended_annotation, [
        ("nested_fractional_no_annotation", (module, "nested_metadata", [1.0], False)),
        ("nested_integer", (module, "integer_metadata", [1.0], True)),
        ("nested_integer_no_annotation", (module, "integer_metadata", [1.0], False)),
    ])


def test_GW_015_enum_annotations(extended_annotation_cases):
    module = extended_annotation_cases
    check_forms(check_enum_annotation, [
        ("enum", (module, "ordinary_enum", module.Colour.RED)),
        ("intenum", (module, "integer_enum", module.Code.ONE)),
    ])


def test_GW_015_enum_annotation_controls(extended_annotation_cases):
    module = extended_annotation_cases
    check_forms(check_enum_annotation, [
        ("integer", (module, "integer_literal", 1)),
        ("regex_flag", (module, "regex_flag", module.re.IGNORECASE)),
    ])


def test_GW_018_nested_constructor(extended_annotation_cases):
    module = extended_annotation_cases
    check_forms(check_extended_annotation, [
        ("nested", (module, "nested_class", module.Container.Nested(1), False)),
    ])


def test_GW_018_constructor_controls(extended_annotation_cases):
    module = extended_annotation_cases
    check_forms(check_extended_annotation, [
        ("top_class", (module, "top_class", module.Payload(1), False)),
        ("top_class_annotated", (module, "top_class", module.Payload(1), True)),
    ])


def test_GW_019_flag_import(extended_annotation_cases):
    module = extended_annotation_cases
    check_forms(check_extended_annotation, [
        ("regex_flag", (module, "regex_flag", module.re.IGNORECASE, False)),
    ])


def test_GW_019_flag_import_controls(extended_annotation_cases):
    module = extended_annotation_cases
    check_forms(check_extended_annotation, [
        ("regex_flag_annotated", (module, "regex_flag", module.re.IGNORECASE, True)),
        ("integer", (module, "integer_literal", 1, False)),
    ])


@pytest.fixture
def binary_operand_cases(tmp_path, monkeypatch):
    return load_fixture(tmp_path, monkeypatch, "gw_binary_operand_cases", '''\
import fractions
import math
from typing import Literal
from hypothesis import strategies as st

CALLS = []

def select_fractions(fractions):
    return lambda flag: fractions if flag else None

def label(callback):
    value = callback(True)
    if value is fractions:
        return "module"
    if value is st.fractions:
        return "strategy"
    return "other:" + repr(value)

def binary_collision(
    a=select_fractions(fractions),
    b=select_fractions(st.fractions),
    marker: fractions.Fraction = fractions.Fraction(0),
):
    left, right = label(a), label(b)
    CALLS.append((left, right))
    return int(left == "strategy") + int(right == "strategy")

def binary_same(a=math.sqrt, b=math.sqrt):
    assert a is math.sqrt and b is math.sqrt
    CALLS.append(("sqrt", "sqrt"))
    return a(4) + b(4)

def binary_numbers(a: Literal[1, 2], b: Literal[1, 2]):
    CALLS.append((a, b))
    return a + b
''')


def check_binary_operands(style, module, name, operands, expected):
    func = getattr(module, name)
    module.CALLS.clear()
    for a in operands:
        for b in operands:
            assert func(a, b) == func(b, a)
    assert set(module.CALLS) == expected, module.CALLS
    module.CALLS.clear()
    source = ghostwriter.binary_operation(
        func, associative=False, commutative=True, identity=None,
        style=style, annotate=False,
    )
    run_registered_generated(source)
    assert set(module.CALLS) == expected, module.CALLS


def test_GW_013_binary_operand_identity(binary_operand_cases):
    module = binary_operand_cases
    callbacks = (module.select_fractions(module.fractions), module.select_fractions(st.fractions))
    labels = ("module", "strategy")
    check_forms(check_binary_operands, [
        ("distinct_captures", (module, "binary_collision", callbacks,
                               {(a, b) for a in labels for b in labels})),
    ])


def test_GW_013_binary_operand_controls(binary_operand_cases):
    module = binary_operand_cases
    check_forms(check_binary_operands, [
        ("same_object", (module, "binary_same", (module.math.sqrt,), {("sqrt", "sqrt")})),
        ("numbers", (module, "binary_numbers", (1, 2), {(1, 1), (1, 2), (2, 1), (2, 2)})),
    ])


@pytest.fixture
def default_value_cases(tmp_path, monkeypatch):
    return load_fixture(tmp_path, monkeypatch, "gw_default_value_cases", '''\
import datetime
import decimal
import fractions
import functools
import operator
import pathlib
import typing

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

def plain_type(value=list):
    record(value, value is list)

def payload_type(value=Payload):
    record(value, value is Payload)
''')


def check_value_default(style, module, name, allow_unfinished=False):
    import ast

    func = getattr(module, name)
    module.CALLS.clear()
    func()
    assert module.CALLS and all(row["matches"] for row in module.CALLS)
    module.CALLS.clear()
    source = ghostwriter.fuzz(func, style=style, annotate=False)
    if allow_unfinished:
        strategies = [
            keyword.value for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "given"
            for keyword in node.keywords if keyword.arg == "value"
        ]
        if len(strategies) == 1 and ast.unparse(strategies[0]) == "st.nothing()":
            assert "TODO:" in source
            with pytest.raises(Unsatisfiable):
                run_registered_generated(source)
            assert not module.CALLS
            return
    run_registered_generated(source)
    assert module.CALLS and all(row["matches"] for row in module.CALLS), module.CALLS


def value_default_cases(module, names):
    return [(name, (module, name)) for name in names]


def test_GW_010_default_identity(default_value_cases):
    check_forms(check_value_default, [
        ("sentinel", (default_value_cases, "sentinel_value", True)),
    ])


def test_GW_010_default_control(default_value_cases):
    check_forms(check_value_default,
                value_default_cases(default_value_cases, ("ordinary_list",)))


def test_GW_018_method_owners(default_value_cases):
    check_forms(check_value_default, value_default_cases(default_value_cases, (
        "static_callback", "nested_static_callback", "class_callback",
    )))


def test_GW_018_method_controls(default_value_cases):
    check_forms(check_value_default, value_default_cases(default_value_cases, (
        "named_callback", "named_builtin",
    )))


def test_GW_019_value_imports(default_value_cases):
    check_forms(check_value_default, value_default_cases(default_value_cases, (
        "decimal_value", "fraction_value", "date_value", "path_value",
    )))


def test_GW_020_generic_values(default_value_cases):
    check_forms(check_value_default, value_default_cases(default_value_cases, (
        "generic_builtin", "generic_typing", "typing_union",
    )))


def test_GW_020_pipe_union_value(default_value_cases):
    if sys.version_info < (3, 14):
        pytest.skip("the observed pipe-union failure requires Python 3.14 or later")
    check_forms(check_value_default,
                value_default_cases(default_value_cases, ("pipe_union",)))


def test_GW_020_type_value_controls(default_value_cases):
    names = ["plain_type", "payload_type"]
    if sys.version_info < (3, 14):
        names.append("pipe_union")
    check_forms(check_value_default, value_default_cases(default_value_cases, names))


def test_GW_021_partial_default(default_value_cases):
    check_forms(check_value_default,
                value_default_cases(default_value_cases, ("partial_callback",)))


@pytest.fixture
def container_strategy_cases(tmp_path, monkeypatch):
    from hypothesis.strategies._internal.types import _global_type_lookup

    module = load_fixture(tmp_path, monkeypatch, "gw_container_strategy_cases", '''\
import functools
import operator
from dataclasses import dataclass
from typing import NewType
from hypothesis import strategies as st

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

def register():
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
''')
    # Registrations belong only to this fixture; restore them after each test.
    with mock.patch.dict(_global_type_lookup):
        module.register()
        yield module
    st.from_type.__clear_cache()


def check_container_strategy(style, module, name, require_nonempty=True):
    import typing
    from hypothesis import find

    func = getattr(module, name)
    module.CALLS.clear()
    annotation = typing.get_type_hints(func)["value"]
    strategy = st.from_type(annotation)
    value = find(strategy, lambda x: True, settings=settings(
        database=None, derandomize=True, max_examples=100, deadline=None))
    func(value)
    assert module.CALLS and all(row["matches"] for row in module.CALLS)
    module.CALLS.clear()
    run_registered_generated(ghostwriter.fuzz(func, style=style, annotate=False))
    assert module.CALLS and all(row["matches"] for row in module.CALLS)
    if require_nonempty:
        assert any(row["nonempty"] for row in module.CALLS), name


def container_cases(module, names):
    return [(name, (module, name)) for name in names]


def test_GW_022_container_imports(container_strategy_cases):
    check_forms(check_container_strategy, container_cases(container_strategy_cases, (
        "tuple_fixed", "dict_values", "tuple_registered", "dict_registered",
    )))


def test_GW_022_container_controls(container_strategy_cases):
    check_forms(check_container_strategy, container_cases(container_strategy_cases, (
        "direct", "list_values", "tuple_variable", "dict_keys", "set_values",
        "frozenset_values", "tuple_plain", "dict_plain",
    )))


def test_GW_023_fixed_dictionary(container_strategy_cases):
    check_forms(check_container_strategy,
                container_cases(container_strategy_cases, ("fixed_registered",)))


def test_GW_024_named_filter(container_strategy_cases):
    check_forms(check_container_strategy,
                container_cases(container_strategy_cases, ("named_filter",)))


def test_GW_024_callback_controls(container_strategy_cases):
    check_forms(check_container_strategy,
                container_cases(container_strategy_cases, ("mapped", "flatmapped")))


def test_GW_021_partial_filter(container_strategy_cases):
    check_forms(check_container_strategy,
                container_cases(container_strategy_cases, ("partial_filter",)))


def check_bound_partial(style, module):
    module.CALLS.clear()
    module.bound_partial()
    assert module.CALLS and all(row["matches"] for row in module.CALLS)
    module.CALLS.clear()
    run_registered_generated(ghostwriter.fuzz(
        module.bound_partial, style=style, annotate=False))
    assert module.CALLS and all(row["matches"] for row in module.CALLS)


def test_GW_021_partial_keyword_value(container_strategy_cases):
    check_forms(check_bound_partial, [("bound_keyword", (container_strategy_cases,))])


@pytest.fixture
def strategy_import_cases(tmp_path, monkeypatch):
    from hypothesis.strategies._internal.types import _global_type_lookup

    module = load_fixture(tmp_path, monkeypatch, "gw_strategy_import_cases", '''\
from dataclasses import dataclass
from typing import NewType
from hypothesis import strategies as st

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

def register():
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
''')
    with mock.patch.dict(_global_type_lookup):
        module.register()
        yield module
    st.from_type.__clear_cache()


def import_strategy_cases(module, names):
    return [(name, (module, name, False)) for name in names]


def test_GW_023_plain_optional_fixed(strategy_import_cases):
    check_forms(check_container_strategy, import_strategy_cases(strategy_import_cases, (
        "plain_fixed", "optional_fixed",
    )))


def test_GW_023_dictionary_control(strategy_import_cases):
    check_forms(check_container_strategy,
                import_strategy_cases(strategy_import_cases, ("plain_dict",)))


def test_GW_024_combined_predicates(strategy_import_cases):
    check_forms(check_container_strategy,
                import_strategy_cases(strategy_import_cases, ("combined",)))


def test_GW_024_retained_predicate_control(strategy_import_cases):
    check_forms(check_container_strategy,
                import_strategy_cases(strategy_import_cases, ("retained", "named_map")))


def test_GW_025_retained_sampled_predicates(strategy_import_cases):
    check_forms(check_container_strategy,
                import_strategy_cases(strategy_import_cases, ("sampled", "just")))


@pytest.fixture
def constructor_strategy_cases(tmp_path, monkeypatch):
    from hypothesis.strategies._internal.types import _global_type_lookup

    module = load_fixture(tmp_path, monkeypatch, "gw_constructor_strategy_cases", '''\
import re
from dataclasses import dataclass
from typing import NewType
from hypothesis import strategies as st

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

def register():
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
''')
    try:
        with mock.patch.dict(_global_type_lookup):
            module.register()
            yield module
    finally:
        st.from_type.__clear_cache()


def test_GW_022_wrapper_imports(constructor_strategy_cases):
    check_forms(check_container_strategy, import_strategy_cases(constructor_strategy_cases, (
        "shared_payload", "recursive_named", "recursive_payload",
    )))


def test_GW_022_wrapper_controls(constructor_strategy_cases):
    check_forms(check_container_strategy, import_strategy_cases(constructor_strategy_cases, (
        "shared_plain", "recursive_builtin",
    )))


def test_GW_023_unhashable_constructor_args(constructor_strategy_cases):
    check_forms(check_container_strategy, import_strategy_cases(constructor_strategy_cases, (
        "permutation_list", "regex_alphabet_list",
    )))


def test_GW_023_hashable_constructor_controls(constructor_strategy_cases):
    check_forms(check_container_strategy, import_strategy_cases(constructor_strategy_cases, (
        "permutation_tuple", "regex_alphabet_tuple",
    )))


def test_GW_026_regex_transforms(constructor_strategy_cases):
    check_forms(check_container_strategy, import_strategy_cases(constructor_strategy_cases, (
        "regex_map", "regex_filter",
    )))


def test_GW_026_regex_controls(constructor_strategy_cases):
    check_forms(check_container_strategy, import_strategy_cases(constructor_strategy_cases, (
        "regex_plain", "regex_compiled", "regex_flatmap",
    )))


@pytest.fixture
def finite_strategy_cases(tmp_path, monkeypatch):
    from hypothesis.strategies._internal.types import _global_type_lookup

    module = load_fixture(tmp_path, monkeypatch, "gw_finite_strategy_cases", '''\
import cmath
import enum
import http
import math
from typing import NewType
from hypothesis import strategies as st

CALLS = []
Count512 = NewType("Count512", int)
Count513 = NewType("Count513", int)
Count514 = NewType("Count514", int)
Range513 = NewType("Range513", int)
ActualEllipsis = NewType("ActualEllipsis", object)
SameName = NewType("SameName", object)
SameObject = NewType("SameObject", object)
DistinctName = NewType("DistinctName", object)
External = NewType("External", http.HTTPStatus)

class Local(enum.Enum):
    A = 1
    B = 2

def value_key(value):
    if isinstance(value, enum.Enum):
        return ("enum", type(value), value.name)
    if type(value) is int:
        return ("int", value)
    if value is Ellipsis:
        return ("ellipsis",)
    if value is math.sqrt:
        return ("math.sqrt",)
    if value is cmath.sqrt:
        return ("cmath.sqrt",)
    if value is math.floor:
        return ("math.floor",)
    raise AssertionError(("unexpected sampled value", value))

def record(name, value):
    CALLS.append((name, value_key(value)))
    assert value_key(value) in {value_key(v) for v in DOMAINS[name]}, value

def sample_512(value: Count512):
    record("sample_512", value)

def sample_513(value: Count513):
    record("sample_513", value)

def sample_514(value: Count514):
    record("sample_514", value)

def sample_range(value: Range513):
    record("sample_range", value)

def actual_ellipsis(value: ActualEllipsis):
    record("actual_ellipsis", value)

def same_name(value: SameName):
    record("same_name", value)

def same_object(value: SameObject):
    record("same_object", value)

def distinct_name(value: DistinctName):
    record("distinct_name", value)

def external_enum(value: External):
    record("external_enum", value)

def local_enum(value: Local):
    record("local_enum", value)

DOMAINS = {
    "sample_512": tuple(range(512)),
    "sample_513": tuple(range(513)),
    "sample_514": list(range(514)),
    "sample_range": range(513),
    "actual_ellipsis": (0, Ellipsis),
    "same_name": (math.sqrt, cmath.sqrt),
    "same_object": (math.sqrt, math.sqrt),
    "distinct_name": (math.sqrt, math.floor),
    "external_enum": tuple(http.HTTPStatus),
    "local_enum": tuple(Local),
}

def register():
    for name, type_ in (
        ("sample_512", Count512),
        ("sample_513", Count513),
        ("sample_514", Count514),
        ("sample_range", Range513),
        ("actual_ellipsis", ActualEllipsis),
        ("same_name", SameName),
        ("same_object", SameObject),
        ("distinct_name", DistinctName),
    ):
        st.register_type_strategy(type_, st.sampled_from(DOMAINS[name]))
    st.register_type_strategy(External, st.sampled_from(http.HTTPStatus))
''')
    try:
        with mock.patch.dict(_global_type_lookup):
            module.register()
            yield module
    finally:
        st.from_type.__clear_cache()


def check_finite_strategy(style, module, name):
    import ast
    import types
    import typing

    from hypothesis.strategies._internal.lazy import unwrap_strategies
    from hypothesis.strategies._internal.strategies import SampledFromStrategy

    def domain(strategy):
        raw = unwrap_strategies(strategy)
        assert isinstance(raw, SampledFromStrategy) and not raw._transformations, (
            "expected an untransformed sampled strategy", raw
        )
        return {module.value_key(value) for value in raw.elements}

    target = getattr(module, name)
    expected = {module.value_key(value) for value in module.DOMAINS[name]}
    annotation = typing.get_type_hints(target)["value"]
    assert domain(st.from_type(annotation)) == expected, "direct inference"
    module.CALLS.clear()
    for value in module.DOMAINS[name]:
        target(value)
    assert {value for _, value in module.CALLS} == expected, "direct target"

    source = ghostwriter.fuzz(target, style=style, annotate=False)
    expressions = [
        keyword.value
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "given"
        for keyword in node.keywords
        if keyword.arg == "value"
    ]
    assert len(expressions) == 1, "generated argument binding"
    generated = types.ModuleType("fork_finite_generated")
    with mock.patch.dict(sys.modules, {generated.__name__: generated}):
        exec(compile(source, "<generated>", "exec"), vars(generated))
        # Inspect the actual bound values, not the spelling of their repr.
        strategy = eval(
            compile(ast.Expression(expressions[0]), "<generated-strategy>", "eval"),
            vars(generated),
        )
        actual = domain(strategy)
        assert actual == expected, (
            "generated sampled domain changed",
            "missing", expected - actual,
            "extra", actual - expected,
        )

    module.CALLS.clear()
    run_registered_generated(source)
    assert module.CALLS and all(
        called == name and value in expected for called, value in module.CALLS
    ), "generated target execution"


def test_GW_027_sampled_domain(finite_strategy_cases):
    check_forms(check_finite_strategy, container_cases(finite_strategy_cases, (
        "sample_513", "sample_514", "sample_range",
    )))


def test_GW_027_sampled_domain_controls(finite_strategy_cases):
    check_forms(check_finite_strategy, container_cases(finite_strategy_cases, (
        "sample_512", "actual_ellipsis",
    )))


def test_GW_028_sampled_binding(finite_strategy_cases):
    check_forms(check_finite_strategy, container_cases(finite_strategy_cases, (
        "same_name",
    )))


def test_GW_028_sampled_binding_controls(finite_strategy_cases):
    check_forms(check_finite_strategy, container_cases(finite_strategy_cases, (
        "same_object", "distinct_name",
    )))


def test_GW_019_external_enum_import(finite_strategy_cases):
    check_forms(check_finite_strategy, container_cases(finite_strategy_cases, (
        "external_enum",
    )))


def test_GW_019_external_enum_control(finite_strategy_cases):
    check_forms(check_finite_strategy, container_cases(finite_strategy_cases, (
        "local_enum",
    )))


def run_all_generated(source):
    import inspect
    import types
    import unittest

    module = types.ModuleType("fork_registered_generated")
    with mock.patch.dict(sys.modules, {module.__name__: module}):
        exec(compile(source, "<generated>", "exec"), vars(module))
        tests = []
        for name, value in vars(module).items():
            if name.startswith("test_") and inspect.isfunction(value):
                tests.append(value)
            elif (isinstance(value, type) and value.__module__ == module.__name__
                  and issubclass(value, unittest.TestCase)):
                for method in unittest.defaultTestLoader.getTestCaseNames(value):
                    tests.append(getattr(value(method), method))
        assert tests, source
        for test in tests:
            test()
    return len(tests)


def written_annotation(source, argument):
    import ast

    (function,) = (
        node for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    )
    (found,) = (arg for arg in function.args.args if arg.arg == argument)
    return found.annotation


@pytest.fixture
def annotation_structure_cases(tmp_path, monkeypatch):
    return load_fixture(tmp_path, monkeypatch, "gw_annotation_structure_cases", '''\
import collections.abc
import typing

SEEN = []
T = typing.TypeVar("T")


class FixedHash(type):
    # A set of two classes with these hashes iterates Low first, however it is built.
    def __hash__(cls):
        return cls.fixed_hash


class Low(metaclass=FixedHash):
    fixed_hash = 1


class High(metaclass=FixedHash):
    fixed_hash = 2


def takes_low(value: Low):
    return value


def takes_high(value: High):
    return value


def also_takes_low(value: Low):
    return value


class Box(typing.Generic[T]):
    def __init__(self, item: T) -> None:
        self.item = item


def type_variable(value: T) -> None:
    SEEN.append("type_variable")


def list_of_type_variable(value: list[T]) -> None:
    SEEN.append("list_of_type_variable")


def generic_class(value: Box) -> None:
    SEEN.append("generic_class")


def none_class_default(value=type(None)) -> None:
    assert value is type(None), value
    SEEN.append("none_class_default")


def optional_integer(value: typing.Optional[int]) -> None:
    SEEN.append("optional_integer")


def plain_integer(value: int) -> None:
    SEEN.append("plain_integer")


def generic_alias(value: Box[T]) -> None:
    SEEN.append("generic_alias")


def generator_of_type_variables(value: collections.abc.Generator[T, T, T]) -> None:
    SEEN.append("generator_of_type_variables")
''')


def check_annotation_order(style, module, names, expected):
    import ast

    funcs = [getattr(module, name) for name in names]
    for writer in (ghostwriter.equivalent, ghostwriter.roundtrip):
        annotation = written_annotation(writer(*funcs, style=style), "value")
        if isinstance(annotation, ast.Subscript):
            assert ast.unparse(annotation.value) == "typing.Union", ast.unparse(annotation)
            members = [member.attr for member in annotation.slice.elts]
        else:
            members = [annotation.attr]
        assert members == expected, (writer.__name__, "given", names, "wrote", members)


def test_GW_031_annotation_order(annotation_structure_cases):
    # Given against the order a set would use, so no run can pass by coincidence.
    check_forms(check_annotation_order, [
        ("against set order", (annotation_structure_cases, ("takes_high", "takes_low"), ["High", "Low"])),
    ])


def test_GW_031_annotation_order_controls(annotation_structure_cases):
    module = annotation_structure_cases
    forward, backward = {module.Low, module.High}, {module.High, module.Low}
    assert list(forward) == [module.Low, module.High] == list(backward), "set order of the fixture"
    check_forms(check_annotation_order, [
        ("with set order", (module, ("takes_low", "takes_high"), ["Low", "High"])),
        ("shared annotation", (module, ("takes_low", "also_takes_low"), ["Low"])),
    ])


def check_generated_runs(style, module, name):
    source = ghostwriter.fuzz(getattr(module, name), style=style)
    module.SEEN.clear()
    run_registered_generated(source)
    assert name in module.SEEN, "generated target execution"


def test_GW_029_none_class(annotation_structure_cases):
    check_forms(check_generated_runs, container_cases(annotation_structure_cases, (
        "type_variable", "list_of_type_variable", "generic_class", "none_class_default",
    )))


def test_GW_029_none_class_controls(annotation_structure_cases):
    check_forms(check_generated_runs, container_cases(annotation_structure_cases, (
        "optional_integer", "plain_integer",
    )))


def test_GW_030_generic_alias(annotation_structure_cases):
    check_forms(check_generated_runs, container_cases(annotation_structure_cases, (
        "generic_alias",
    )))


def test_GW_030_generic_alias_controls(annotation_structure_cases):
    check_forms(check_generated_runs, container_cases(annotation_structure_cases, (
        "generator_of_type_variables",
    )))


@pytest.fixture
def module_composition_cases(tmp_path, monkeypatch):
    def load(label, second):
        return load_fixture(tmp_path, monkeypatch, f"gw_composition_{label}", f'''\
import cmath
import math

SEEN = {{"first": set(), "second": set()}}


def first(x: int, f=math.sqrt):
    SEEN["first"].add(f)


def second(x: int, f={second}):
    SEEN["second"].add(f)
''')

    return {
        "same_name": load("same_name", "cmath.sqrt"),
        "distinct_name": load("distinct_name", "math.floor"),
        "same_object": load("same_object", "math.sqrt"),
    }


def check_module_composition(style, module):
    import inspect

    expected = {
        name: {inspect.signature(getattr(module, name)).parameters["f"].default}
        for name in ("first", "second")
    }
    # Each function alone is written correctly; the question is the whole module.
    for name in expected:
        for seen in module.SEEN.values():
            seen.clear()
        run_registered_generated(ghostwriter.fuzz(getattr(module, name), style=style))
        assert module.SEEN[name] == expected[name], ("alone", name, module.SEEN)
    for seen in module.SEEN.values():
        seen.clear()
    assert run_all_generated(ghostwriter.magic(module, style=style)) == 2
    assert module.SEEN == expected, ("composed module", module.SEEN)


def test_GW_028_module_composition(module_composition_cases):
    check_forms(check_module_composition, [
        ("same name", (module_composition_cases["same_name"],)),
    ])


def test_GW_028_module_composition_controls(module_composition_cases):
    check_forms(check_module_composition, [
        ("distinct name", (module_composition_cases["distinct_name"],)),
        ("same object", (module_composition_cases["same_object"],)),
    ])


# Mostly behaviour that upstream and the fork already get right, and that a change
# to how strategies are written must keep.
@pytest.fixture
def preservation_cases(tmp_path, monkeypatch):
    from hypothesis.strategies._internal.types import _global_type_lookup

    module = load_fixture(tmp_path, monkeypatch, "gw_preservation_cases", '''\
import collections.abc
import copy
import enum
import math
import numbers
import typing

from hypothesis import provisional, strategies as st

SEEN = []
REGISTERED = []


def register(name, strategy):
    marker = typing.NewType(name, object)
    st.register_type_strategy(marker, strategy)
    REGISTERED.append(marker)
    return marker


class Color(enum.Enum):
    RED = 1
    BLUE = 2


class Mode(enum.Flag):
    READ = 1
    WRITE = 2


class HeldPlainly(st.SearchStrategy):
    """Prints the object it holds with plain repr(), as a third-party strategy may."""

    def __init__(self, held):
        super().__init__()
        self.held = held

    def do_draw(self, data):
        return self.held

    def __repr__(self):
        return f"held_plainly({self.held!r})"


class HoldsMore(st.SearchStrategy):
    """Holds a strategy that its representation never prints."""

    def __init__(self, shown, unprinted):
        super().__init__()
        self.shown = shown
        self.unprinted = unprinted

    def do_draw(self, data):
        return data.draw(self.shown)

    def __repr__(self):
        return f"gw_preservation_cases.holds_more({self.shown!r})"


def holds_more(shown):
    return HoldsMore(shown, provisional.domains())


CopiedColor = register("CopiedColor", st.sampled_from(Color).map(copy.copy))
CopiedMode = register("CopiedMode", st.sampled_from(Mode).map(copy.copy))
SharedDomain = register("SharedDomain", st.shared(provisional.domains(), key="gw"))
Held = register("Held", HeldPlainly(math.sqrt))
Shown = register("Shown", holds_more(st.integers()))


def placeholder_like_literal(label="_ghostwriter_reference_0_", f=math.sqrt):
    assert label == "_ghostwriter_reference_0_" and f is math.sqrt, (label, f)
    SEEN.append("placeholder_like_literal")


def any_object(value: object):
    SEEN.append("any_object")


def hashable(value: collections.abc.Hashable):
    # Not hash(value): Decimal("sNaN") is Hashable and cannot be hashed.
    assert isinstance(value, collections.abc.Hashable), value
    SEEN.append("hashable")


def sized(value: collections.abc.Sized):
    # Not len(value): a range longer than sys.maxsize is Sized and len() overflows.
    assert isinstance(value, collections.abc.Sized), value
    SEEN.append("sized")


def number(value: numbers.Number):
    SEEN.append("number")


def exception(value: Exception):
    assert isinstance(value, Exception), value
    SEEN.append("exception")


def copied_color(value: CopiedColor):
    assert isinstance(value, Color), value
    SEEN.append("copied_color")


def copied_mode(value: CopiedMode):
    assert isinstance(value, Mode), value
    SEEN.append("copied_mode")


def shared_domain(value: SharedDomain):
    assert isinstance(value, str), value
    SEEN.append("shared_domain")


def held_plainly(value: Held):
    assert value is math.sqrt, value
    SEEN.append("held_plainly")


def unprinted_part(value: Shown):
    assert isinstance(value, int), value
    SEEN.append("unprinted_part")
''')
    try:
        yield module
    finally:
        for marker in module.REGISTERED:
            _global_type_lookup.pop(marker, None)
        st.from_type.__clear_cache()


def test_QUAL_001_placeholder_like_literal(preservation_cases):
    check_forms(check_generated_runs, container_cases(preservation_cases, (
        "placeholder_like_literal",
    )))


def test_QUAL_001_unwritable_annotations(preservation_cases):
    check_forms(check_generated_runs, container_cases(preservation_cases, (
        "any_object", "hashable", "sized", "number", "exception",
    )))


def test_QUAL_001_plainly_printed_strategy(preservation_cases):
    check_forms(check_generated_runs, container_cases(preservation_cases, (
        "held_plainly",
    )))


def test_GW_025_sampled_enum_transform(preservation_cases):
    check_forms(check_generated_runs, container_cases(preservation_cases, (
        "copied_color",
    )))


def test_QUAL_001_sampled_flag_transform(preservation_cases):
    check_forms(check_generated_runs, container_cases(preservation_cases, (
        "copied_mode",
    )))


def test_GW_022_shared_strategy_function(preservation_cases):
    check_forms(check_generated_runs, container_cases(preservation_cases, (
        "shared_domain",
    )))


def check_no_unwritten_import(style, module, name):
    import ast

    source = ghostwriter.fuzz(getattr(module, name), style=style)
    imported = {
        alias.name if isinstance(node, ast.Import) else node.module
        for node in ast.walk(ast.parse(source))
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    }
    assert "hypothesis.provisional" not in imported, sorted(imported)
    check_generated_runs(style, module, name)


def test_QUAL_001_unprinted_part(preservation_cases):
    check_forms(check_no_unwritten_import, container_cases(preservation_cases, (
        "unprinted_part",
    )))


@pytest.fixture
def given_strategy_cases(tmp_path, monkeypatch):
    from hypothesis.strategies._internal.types import _global_type_lookup

    module = load_fixture(tmp_path, monkeypatch, "gw_given_strategy_cases", '''\
import collections.abc
import typing

from hypothesis import find, settings, strategies as st

T = typing.TypeVar("T")
RECEIVED = []
REGISTERED = []


class Box(typing.Generic[T]):
    pass


@st.composite
def from_type(draw, kind):
    """A strategy function of the user's own that shares a name with Hypothesis's."""
    RECEIVED.append(kind)
    return draw(st.just(kind))


def registered_pair(parameter):
    """A function whose argument resolves to a strategy of the user's, that
    strategy, and an identical one which Ghostwriter never sees."""
    class Owner:
        pass

    processed, untouched = from_type(parameter), from_type(parameter)
    st.register_type_strategy(Owner, processed)
    REGISTERED.append(Owner)

    def target(value: Owner):
        pass

    return target, processed, untouched


def received_by(strategy):
    RECEIVED.clear()
    find(strategy, lambda value: True, settings=settings(
        database=None, derandomize=True, max_examples=5, deadline=None))
    return list(dict.fromkeys(RECEIVED))


def observed(strategy):
    return {
        "printed": repr(strategy),
        "through map": received_by(strategy.map(lambda value: value)),
        "through filter": received_by(strategy.filter(lambda value: True)),
    }


def generator_of_type_variables(value: collections.abc.Generator[T, T, T]) -> None:
    pass


def plain_integer(value: int) -> None:
    pass
''')
    yield module
    for marker in module.REGISTERED:
        _global_type_lookup.pop(marker, None)
    st.from_type.__clear_cache()


def check_given_strategy_unchanged(style, module, parameter):
    target, processed, untouched = module.registered_pair(parameter)
    ghostwriter.fuzz(target, style=style)
    assert module.observed(processed) == module.observed(untouched)


def check_fallback_argument(style, module, writer, names, expected):
    source = writer(*(getattr(module, name) for name in names), style=style)
    given = " ".join(source[source.index("@given("):source.index("def test_")].split())
    assert expected in given, given
    assert "[T" not in given, given


def test_GW_032_given_strategy_rewritten(given_strategy_cases):
    module = given_strategy_cases
    check_forms(check_given_strategy_unchanged, [
        ("type variable", (module, module.Box[module.T])),
    ])


def test_GW_032_fallback_in_union(given_strategy_cases):
    module = given_strategy_cases
    check_forms(check_fallback_argument, [
        ("shared argument", (
            module, ghostwriter.equivalent,
            ("generator_of_type_variables", "plain_integer"),
            "st.one_of(st.from_type(Generator), st.integers())")),
    ])


def test_GW_032_given_strategy_controls(given_strategy_cases):
    module = given_strategy_cases
    check_forms(check_given_strategy_unchanged, [
        ("concrete parameter", (module, module.Box[int])),
        ("plain class", (module, module.Box)),
    ])
    check_forms(check_fallback_argument, [
        ("only argument", (module, ghostwriter.fuzz, ("generator_of_type_variables",),
                           "st.from_type(Generator)")),
    ])


@pytest.fixture
def shared_argument_cases(tmp_path, monkeypatch):
    return load_fixture(tmp_path, monkeypatch, "gw_shared_argument_cases", '''\
import collections.abc
import typing

T = typing.TypeVar("T")

def awaitable_of_type_variable(value: collections.abc.Awaitable[T]) -> None:
    pass

def plain_integer(value: int) -> None:
    pass

def plain_text(value: str) -> None:
    pass

def unannotated(value) -> None:
    pass
''')


def check_shared_argument(style, module, names, expected, exact):
    source = ghostwriter.equivalent(*(getattr(module, name) for name in names), style=style)
    given = " ".join(source[source.index("@given("):source.index("def test_")].split())
    assert given == expected if exact else expected in given, given


def test_GW_033_shared_argument_collapse(shared_argument_cases):
    module = shared_argument_cases
    check_forms(check_shared_argument, [
        ("unresolved first", (module, ("awaitable_of_type_variable", "plain_integer"),
                              "st.integers()", False)),
        ("unresolved second", (module, ("plain_integer", "awaitable_of_type_variable"),
                               "st.integers()", False)),
    ])


def test_GW_033_shared_argument_controls(shared_argument_cases):
    module = shared_argument_cases
    check_forms(check_shared_argument, [
        ("no strategy for one function", (module, ("unannotated", "plain_integer"),
                                          "@given(value=st.integers())", True)),
        ("both written", (module, ("plain_text", "plain_integer"),
                          "@given(value=st.one_of(st.text(), st.integers()))", True)),
    ])


class Shade(enum.Flag):
    LIGHT = 1
    DARK = 2


class Unresolved:
    def __init__(self, value):
        pass


class CountedCallback:
    def __init__(self):
        self.described = 0

    def __call__(self, value):
        return (value,)

    def __repr__(self):
        self.described += 1
        return "callback"


class UnprintableCallback:
    def __call__(self, value):
        return (value,)

    def __repr__(self):
        raise RuntimeError("this callback cannot be printed")


NEW_BOUNDS = itertools.count(86_000_000)


def new_integers(printed):
    # A strategy call is cached by its arguments, so only a bound which is new
    # to the process gives a strategy that nothing has printed.
    bound = next(NEW_BOUNDS)
    strategy = st.integers(min_value=bound)
    if printed:
        repr(strategy)
    return strategy, f"integers(min_value={bound})"


def derived_and_printed():
    strategy, _ = new_integers(printed=False)
    derived = strategy.map(CountedCallback())
    return derived, repr(derived)


NOT_PRINTED = ("not printed", lambda: new_integers(printed=False))
PRINTED_EARLIER = ("printed earlier", lambda: new_integers(printed=True))
DERIVED_AND_PRINTED = ("derived and printed", derived_and_printed)
FLAG_MEMBERS = ("flag members", lambda: (
    st.sampled_from(Shade), f"sampled_from({Shade.__module__}.Shade)"))
# Hypothesis cannot build this class, so from_type() gives a strategy which
# prints as the call and fails only when a value is drawn.
UNRESOLVED_TYPE = ("unresolved type", lambda: (
    st.from_type(Unresolved), f"from_type({Unresolved.__module__}.Unresolved)"))


def check_derivations(check, parents):
    problems = []
    for method in ("map", "filter"):
        for label, make in parents:
            try:
                check(method, *make())
            except (Exception, pytest.fail.Exception) as exc:
                problems.append(f"{method}/{label}: {type(exc).__name__}: {exc}")
    assert not problems, "\n".join(problems)


def not_described_while_deriving(method, parent, text):
    callback = CountedCallback()
    getattr(parent, method)(callback)
    described = callback.described
    assert described == 0, described


def draws_with(callback_type):
    def check(method, parent, text):
        drawn = []

        @given(getattr(parent, method)(callback_type()))
        def run(value):
            drawn.append(value)

        run()
        assert drawn

    return check


def test_OTHER_002_callback_described_while_deriving():
    check_derivations(
        not_described_while_deriving,
        [PRINTED_EARLIER, DERIVED_AND_PRINTED, FLAG_MEMBERS, UNRESOLVED_TYPE],
    )


def test_OTHER_002_unprintable_callback():
    check_derivations(
        draws_with(UnprintableCallback),
        [PRINTED_EARLIER, DERIVED_AND_PRINTED, FLAG_MEMBERS],
    )


def test_OTHER_002_callback_description_controls():
    def printed_once(method, parent, text):
        first, second = CountedCallback(), CountedCallback()
        derived = getattr(getattr(parent, method)(first), method)(second)
        expected = f"{text}.{method}(callback).{method}(callback)"
        assert repr(derived) == expected, repr(derived)
        assert repr(derived) == expected, repr(derived)
        described = (first.described, second.described)
        assert described == (1, 1), described
        assert repr(parent) == text, repr(parent)

    generating = [NOT_PRINTED, PRINTED_EARLIER, DERIVED_AND_PRINTED, FLAG_MEMBERS]
    check_derivations(not_described_while_deriving, [NOT_PRINTED])
    check_derivations(printed_once, [*generating, UNRESOLVED_TYPE])
    check_derivations(draws_with(CountedCallback), generating)
    check_derivations(draws_with(UnprintableCallback), [NOT_PRINTED])


# A test for one function must not be lost because an argument shared by two
# other functions in the same call cannot be evaluated. Upstream fails both
# cases for another reason: the module it writes names an unbound type variable.
@pytest.fixture
def unrelated_test_cases(tmp_path, monkeypatch):
    from hypothesis.strategies._internal.types import _global_type_lookup

    def load(kind):
        first = load_fixture(tmp_path, monkeypatch, f"gw_unrelated_{kind}_a", f'''\
import typing

from hypothesis import strategies as st

T = typing.TypeVar("T")
RAN = []


class Crate(typing.Generic[T]):
    def __init__(self, item):
        self.item = item


class Opaque(st.SearchStrategy):
    def do_draw(self, data):
        return Crate(1)

    def __repr__(self):
        return "<opaque strategy>"


def resolve(thing):
    if "{kind}" == "raises" and not typing.get_args(thing):
        raise RuntimeError("needs a parameter")
    return Opaque()


st.register_type_strategy(Crate, resolve)


def convert(value: Crate[T]) -> None:
    pass


def unrelated(count: int) -> None:
    RAN.append(count)
''')
        second = load_fixture(tmp_path, monkeypatch, f"gw_unrelated_{kind}_b", '''\
def convert(value: int) -> None:
    pass
''')
        return first, second

    modules = {kind: load(kind) for kind in ("raises", "resolves")}
    yield modules
    for first, _ in modules.values():
        _global_type_lookup.pop(first.Crate, None)
    st.from_type.__clear_cache()


def check_unrelated_test_written(style, first, second):
    import inspect
    import types
    import unittest

    first.RAN.clear()
    source = ghostwriter.magic(first, second, style=style)
    module = types.ModuleType("fork_registered_generated")
    with mock.patch.dict(sys.modules, {module.__name__: module}):
        exec(compile(source, "<generated>", "exec"), vars(module))
        tests = []
        for name, value in vars(module).items():
            if name.startswith("test_") and inspect.isfunction(value):
                tests.append(value)
            elif (isinstance(value, type) and value.__module__ == module.__name__
                  and issubclass(value, unittest.TestCase)):
                for method in unittest.defaultTestLoader.getTestCaseNames(value):
                    tests.append(getattr(value(method), method))
        unrelated = [test for test in tests if "unrelated" in test.__name__]
        assert len(unrelated) == 1, source
        unrelated[0]()
    assert first.RAN, source


def test_GW_032_unrelated_test_resolver_raises(unrelated_test_cases):
    check_forms(check_unrelated_test_written, [
        ("resolver raises for the plain class", unrelated_test_cases["raises"]),
    ])


def test_GW_032_unrelated_test_resolver_answers(unrelated_test_cases):
    check_forms(check_unrelated_test_written, [
        ("resolver answers for both", unrelated_test_cases["resolves"]),
    ])


@pytest.fixture
def module_name_cases(tmp_path, monkeypatch):
    # A function held as a default, named like something else the generated
    # module binds. "aa_" modules are imported before Hypothesis and "zz_" after.
    def load(module, name):
        name = module if name is None else name
        return name, load_fixture(tmp_path, monkeypatch, module, f'''\
SEEN = []


def {name}(*args, **kwargs):
    raise AssertionError("the function held by the strategy was called")


def target(x: int, f={name}):
    SEEN.append(f)
''')

    return {
        "given_before": load("aa_gw_names_given", "given"),
        "given_after": load("zz_gw_names_given", "given"),
        "st_before": load("aa_gw_names_st", "st"),
        "reject_before": load("aa_gw_names_reject", "reject"),
        "module_name": load("aa_gw_names_itself", None),
        "name_of_its_own": load("aa_gw_names_plain", "only_here"),
    }


def check_module_name_binding(style, case):
    name, module = case
    del module.SEEN[:]
    held = getattr(module, name)
    source = ghostwriter.fuzz(module.target, except_=ValueError, style=style)
    run_registered_generated(source)
    assert module.SEEN, "the generated test never called the function"
    assert all(f is held for f in module.SEEN), (name, module.SEEN[0])


def test_GW_028_module_name_binding(module_name_cases):
    check_forms(check_module_name_binding, [
        (label, (module_name_cases[label],))
        for label in (
            "given_before", "given_after", "st_before", "reject_before", "module_name",
        )
    ])


def test_GW_028_module_name_binding_controls(module_name_cases):
    check_forms(check_module_name_binding, [
        ("name of its own", (module_name_cases["name_of_its_own"],)),
    ])
