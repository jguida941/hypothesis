# This file is part of Hypothesis, which may be found at
# https://github.com/HypothesisWorks/hypothesis/
#
# Copyright the Hypothesis Authors.
# Individual contributors are listed in AUTHORS.rst and the git log.
#
# This Source Code Form is subject to the terms of the Mozilla Public License,
# v. 2.0. If a copy of the MPL was not distributed with this file, You can
# obtain one at https://mozilla.org/MPL/2.0/.

import enum
import hashlib
import itertools
import re

import pytest

from hypothesis import Phase, given, settings, strategies as st
from hypothesis.strategies._internal.lazy import unwrap_strategies


def _get_output(test_fn):
    with pytest.raises(AssertionError) as err:
        test_fn()
    return "\n".join(err.value.__notes__).strip()


def test_includes_non_default_args_in_repr():
    assert repr(st.integers()) == "integers()"
    assert repr(st.integers(min_value=1)) == "integers(min_value=1)"


def test_sampled_repr_leaves_range_as_range():
    huge = 10**100
    assert repr(st.sampled_from(range(huge))) == f"sampled_from(range(0, {huge}))"


def hi(there, stuff):
    return there


def test_supports_positional_and_keyword_args_in_builds():
    assert (
        repr(st.builds(hi, st.integers(), there=st.booleans()))
        == "builds(hi, integers(), there=booleans())"
    )


def test_preserves_sequence_type_of_argument():
    assert repr(st.sampled_from([0, 1])) == "sampled_from([0, 1])"
    assert repr(st.sampled_from((0, 1))) == "sampled_from((0, 1))"


class IHaveABadRepr:
    def __repr__(self):
        raise ValueError("Oh no!")


def test_errors_are_deferred_until_repr_is_calculated():
    s = (
        st.builds(
            lambda x, y: 1,
            st.just(IHaveABadRepr()),
            y=st.one_of(st.sampled_from((IHaveABadRepr(),)), st.just(IHaveABadRepr())),
        )
        .map(lambda t: t)
        .filter(lambda t: True)
        .flatmap(lambda t: st.just(IHaveABadRepr()))
    )

    with pytest.raises(ValueError):
        repr(s)


class CountsReprs:
    def __init__(self):
        self.reprs = 0

    def __call__(self, value):
        return (value,)

    def __repr__(self):
        self.reprs += 1
        return "f"


class IHaveABadReprAndCanBeCalled(IHaveABadRepr):
    def __call__(self, value):
        return (value,)


class AFlag(enum.Flag):
    a = 1
    b = 2


class CannotBeBuilt:
    def __init__(self, value):
        pass


fresh_bounds = itertools.count(10**30)


def unprinted():
    # st.integers() is cached by its arguments, and so are its repr and whether
    # that has been calculated. A new bound gives a strategy nobody has printed.
    return st.integers(min_value=next(fresh_bounds))


def printed(strategy):
    repr(strategy)
    return strategy


LAZY_STRATEGIES = {
    "unprinted": unprinted,
    "printed": lambda: printed(unprinted()),
    "mapped then printed": lambda: printed(unprinted().map(CountsReprs())),
    "flag": lambda: st.sampled_from(AFlag),
    "unresolvable type": lambda: st.from_type(CannotBeBuilt),
}


@pytest.mark.parametrize("method", ["map", "filter"])
@pytest.mark.parametrize("make", LAZY_STRATEGIES.values(), ids=LAZY_STRATEGIES)
def test_callback_reprs_are_deferred_until_repr_is_calculated(make, method):
    strategy = make()
    f, g = CountsReprs(), CountsReprs()
    derived = getattr(getattr(strategy, method)(f), method)(g)
    assert (f.reprs, g.reprs) == (0, 0)
    assert repr(derived) == repr(derived) == f"{strategy!r}.{method}(f).{method}(f)"
    assert (f.reprs, g.reprs) == (1, 1)


@pytest.mark.parametrize("method", ["map", "filter"])
@pytest.mark.parametrize(
    "state", ["unprinted", "printed", "mapped then printed", "flag"]
)
def test_callback_with_bad_repr_can_be_mapped_and_filtered(state, method):
    s = getattr(LAZY_STRATEGIES[state](), method)(IHaveABadReprAndCanBeCalled())

    @given(s)
    @settings(max_examples=10, database=None)
    def inner(value):
        pass

    inner()
    with pytest.raises(ValueError):
        repr(s)


@given(st.iterables(st.integers()))
def test_iterables_repr_is_useful(it):
    # fairly hard-coded but useful; also ensures _values are inexhaustible
    assert repr(it) == f"iter({it._values!r})"


class Foo:
    def __init__(self, x: int) -> None:
        self.x = x


class Bar(Foo):
    pass


def test_reprs_as_created(snapshot):
    @given(foo=st.builds(Foo), bar=st.from_type(Bar), baz=st.none().map(Foo))
    @settings(print_blob=False, max_examples=10_000, derandomize=True)
    def inner(foo, bar, baz):
        assert baz.x is None
        assert foo.x <= 0 or bar.x >= 0

    assert _get_output(inner) == snapshot


def test_reprs_as_created_interactive(snapshot):
    @given(st.data())
    @settings(print_blob=False, max_examples=10_000)
    def inner(data):
        bar = data.draw(st.builds(Bar, st.just(10)))
        assert not bar.x

    assert _get_output(inner) == snapshot


CONSTANT_FOO = Foo(None)


def some_foo(*_):
    return CONSTANT_FOO


def test_as_created_reprs_fallback_for_distinct_calls_same_obj():
    # If we have *different* calls which return the *same* object, we skip our
    # nice repr because it's unclear which one we should use.
    @given(st.builds(some_foo), st.builds(some_foo, st.none()))
    @settings(print_blob=False, max_examples=10_000)
    def inner(a, b):
        assert a is not b

    with pytest.raises(AssertionError) as err:
        inner()
    expected_re = r"""
Failing test case: inner\(
    a=<.*Foo object at 0x[0-9A-Fa-f]+>,
    b=<.*Foo object at 0x[0-9A-Fa-f]+>,
\)
""".strip()
    got = "\n".join(err.value.__notes__).strip()
    assert re.fullmatch(expected_re, got), got


def test_reprs_as_created_consistent_calls_despite_indentation(snapshot):
    aas = "a" * 60
    strat = st.builds(some_foo, st.just(aas))

    # If we have multiple calls which return the same object, we can print their
    # nice repr even if varying indentation means that they'll come out different!
    @given(strat, st.builds(Bar, strat))
    @settings(print_blob=False, max_examples=10_000)
    def inner(a, b):
        assert a == b

    assert _get_output(inner) == snapshot


@pytest.mark.parametrize(
    "strategy, expected_repr",
    [
        (st.characters(), "characters()"),
        (st.characters(codec="utf-8"), "characters(codec='utf-8')"),
        (st.characters(min_codepoint=65), "characters(min_codepoint=65)"),
        (st.characters(max_codepoint=127), "characters(max_codepoint=127)"),
        (st.characters(categories=["Lu", "Ll"]), "characters(categories=('Lu', 'Ll'))"),
        (
            st.characters(exclude_characters="abc"),
            "characters(exclude_characters='abc')",
        ),
        (
            st.characters(min_codepoint=65, max_codepoint=90),
            "characters(min_codepoint=65, max_codepoint=90)",
        ),
        (
            st.characters(codec="ascii", min_codepoint=32, max_codepoint=126),
            "characters(min_codepoint=32, max_codepoint=126)",
        ),
        (
            st.characters(categories=["Lu"], exclude_characters="AZ"),
            "characters(categories=('Lu',), exclude_characters='AZ')",
        ),
    ],
)
def test_characters_repr(strategy, expected_repr):
    assert repr(unwrap_strategies(strategy)) == expected_repr


def test_map_to_str_prints_as_repr(snapshot):
    @given(s=st.integers().map(str))
    @settings(phases=[Phase.generate, Phase.shrink], print_blob=False)
    def inner(s):
        raise AssertionError

    assert _get_output(inner) == snapshot


def test_map_to_bytes_prints_as_repr(snapshot):
    @given(b=st.binary().map(lambda b: hashlib.sha256(b).digest()))
    @settings(phases=[Phase.generate, Phase.shrink], print_blob=False)
    def inner(b):
        raise AssertionError

    assert _get_output(inner) == snapshot


def test_invalid_call_syntax_falls_back_to_repr(snapshot):
    # When the call-style repr (e.g. "a b()") is invalid Python syntax but
    # repr(obj) is valid, we should fall back to using repr(obj).
    _BadName = type(
        "a b",
        (),
        {"__repr__": lambda self: "'hello world'"},
    )

    @given(x=st.builds(_BadName))
    @settings(phases=[Phase.generate, Phase.shrink], print_blob=False)
    def inner(x):
        raise AssertionError

    assert _get_output(inner) == snapshot


def named(value):
    return [value]


def show_named(part, default):
    if part is named:
        return "LEAF"
    if isinstance(part, st.SearchStrategy):
        return part._repr_with(show_named)
    return default(part)


@pytest.mark.parametrize(
    "make",
    [
        lambda: st.integers().map(named),
        lambda: (st.integers() | st.none()).map(named),
        lambda: (st.integers() | st.none()).filter(named),
        lambda: (st.integers() | st.none()).flatmap(named),
        lambda: st.recursive(st.integers(), named),
        lambda: st.sampled_from([named, 1]),
        lambda: st.sampled_from([1, 2]).map(named),
        lambda: st.just(named).map(named),
        lambda: st.builds(named, st.just(named), key=st.lists(st.just(named))),
        lambda: st.sampled_from(re.RegexFlag).map(named),
    ],
)
@pytest.mark.parametrize("printed_first", [True, False])
def test_parts_shown_by_the_caller_are_never_stored(make, printed_first):
    usual = repr(make())
    assert "named" in usual
    strategy = make()
    if printed_first:
        assert repr(strategy) == usual
    assert strategy._repr_with(show_named) == usual.replace("named", "LEAF")
    assert repr(strategy) == usual


@pytest.mark.parametrize(
    "parent",
    [
        lambda inner: inner.map(named),
        lambda inner: inner.flatmap(named),
        lambda inner: st.one_of(inner, st.text()),
        lambda inner: st.lists(inner),
        lambda inner: st.sets(inner),
        lambda inner: st.frozensets(inner),
        lambda inner: st.iterables(inner),
        lambda inner: st.tuples(inner, inner),
        lambda inner: st.dictionaries(inner, inner),
        lambda inner: st.builds(named, inner),
        lambda inner: st.builds(named, key=inner),
        lambda inner: st.shared(inner),
        lambda inner: st.shared(inner, key="key"),
        lambda inner: st.recursive(inner, named),
        lambda inner: st.text(alphabet=inner),
        lambda inner: st.functions(like=named, returns=inner),
    ],
)
def test_a_child_strategy_is_a_part(parent):
    # The caller decides whether to go into a child, so it must be offered whole.
    inner = st.integers() | st.none()
    strategy = parent(inner)
    usual = repr(strategy)
    assert "one_of(integers(), none())" in usual

    def show(part, default):
        return "INNER" if part is inner else default(part)

    shown = strategy._repr_with(show)
    assert shown == usual.replace("one_of(integers(), none())", "INNER")
    assert repr(strategy) == usual


class PrintsItself(st.SearchStrategy):
    def __repr__(self):
        return "prints_itself(named)"


def test_a_strategy_which_names_no_parts_is_printed_whole():
    assert PrintsItself()._repr_with(show_named) == "prints_itself(named)"
    shown = st.lists(PrintsItself())._repr_with(show_named)
    assert shown == "lists(prints_itself(named))"
