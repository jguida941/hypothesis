"""Identical public-API correctness cases for upstream and the fork.

No expected-failure marks: an unresolved defect must remain visible.
Run against separately installed, revision-pinned distributions.
"""
import builtins
import fractions
import importlib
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
