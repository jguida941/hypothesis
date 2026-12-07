# This file is part of Hypothesis, which may be found at
# https://github.com/HypothesisWorks/hypothesis/
#
# Copyright the Hypothesis Authors.
# Individual contributors are listed in AUTHORS.rst and the git log.
#
# This Source Code Form is subject to the terms of the Mozilla Public License,
# v. 2.0. If a copy of the MPL was not distributed with this file, You can
# obtain one at https://mozilla.org/MPL/2.0/.

import ast
import builtins
import cmath
import dataclasses
import datetime
import enum
import fractions
import functools
import importlib
import inspect
import json
import math
import re
import socket
import subprocess
import sys
import time
import unittest
import unittest.mock
from collections.abc import Generator, Hashable, KeysView, Sequence, Sized, ValuesView
from decimal import Decimal
from pathlib import Path
from textwrap import dedent
from types import FunctionType, ModuleType
from typing import (
    Annotated,
    Any,
    ForwardRef,
    Generic,
    Literal,
    TypeVar,
    get_args,
    get_type_hints,
)

import attr
import click
import pytest
from example_code import hypothesis as named_callable

import hypothesis
from hypothesis import HealthCheck, assume, settings, strategies as st
from hypothesis.errors import InvalidArgument, Unsatisfiable
from hypothesis.extra import cli, ghostwriter
from hypothesis.strategies import builds, from_type, just, lists, text
from hypothesis.strategies._internal.core import from_regex
from hypothesis.strategies._internal.lazy import LazyStrategy

from tests.common.debug import check_can_generate_examples
from tests.common.utils import temp_registered

varied_excepts = pytest.mark.parametrize("ex", [(), ValueError, (TypeError, re.error)])


pytestmark = pytest.mark.skipif(
    settings.get_current_profile_name() == "threading",
    reason="ghostwriter is not thread safe",
)


def get_test_function(source_code, settings_decorator=lambda fn: fn):
    # A helper function to get the dynamically-defined test function.
    # Note that this also tests that the module is syntatically-valid,
    # AND free from undefined names, import problems, and so on.
    namespace = {}
    try:
        exec(source_code, namespace)
    except Exception:
        print(f"************\n{source_code}\n************")
        raise
    tests = [
        v
        for k, v in namespace.items()
        if k.startswith(("test_", "Test")) and not isinstance(v, ModuleType)
    ]
    assert len(tests) == 1, tests
    return settings_decorator(tests[0])


@pytest.mark.parametrize(
    "badness", ["not an exception", BaseException, [ValueError], (Exception, "bad")]
)
def test_invalid_exceptions(badness):
    with pytest.raises(InvalidArgument):
        ghostwriter._check_except(badness)


def test_style_validation():
    ghostwriter._check_style("pytest")
    ghostwriter._check_style("unittest")
    with pytest.raises(InvalidArgument):
        ghostwriter._check_style("not a valid style")


@pytest.mark.parametrize(
    "msg", ["$$ this repr is not Python syntax $$", "$$.filter(_can_hash)"]
)
def test_strategies_with_invalid_syntax_repr_as_nothing(msg):

    class NoRepr:
        def __repr__(self):
            return msg

    s = just(NoRepr())
    assert repr(s) == f"just({msg})"
    assert ghostwriter._valid_syntax_repr(s)[1] == "nothing()"
    assert ghostwriter._valid_syntax_repr(s | just(1))[1] == "nothing()"


def takes_prefixes(
    a: Literal["builtins.marker"],
    b: Literal["__main__.marker"],
    c: Literal["hypothesis.strategies.marker"],
):
    assert (a, b, c) == (
        "builtins.marker",
        "__main__.marker",
        "hypothesis.strategies.marker",
    )


def test_preserves_module_prefixes_in_literals():
    get_test_function(ghostwriter.fuzz(takes_prefixes))()


class FormattedDefault:
    def __repr__(self):
        return '''lambda xs: f"{builtins.len(xs)=} {builtins.dict(𝚒𝚏=1)} {'\xa0'}"'''

    def __call__(self, xs):
        return f"builtins.len(xs)={len(xs)} {{'if': 1}} {chr(160)}"


def takes_debug_label(callback=lambda xs: f"{builtins.len(xs)=}"):
    assert callback([0]) == "builtins.len(xs)=1"


def test_preserves_debug_labels():
    get_test_function(ghostwriter.fuzz(takes_debug_label))()


def test_spelling_a_reference_keeps_the_text_around_it():
    references = {}
    name = ghostwriter._reference(cmath.sqrt, references)
    source = f"""dict(𝚒𝚏={name}, text=f"{{builtins.len(xs)=}} {{'\xa0'}}")"""
    written = ghostwriter._spell(references, set(), source)[1]
    assert written == source.replace(name, "sqrt")


NESTED_DEBUG_MODULE = '''\
import builtins

SOURCE = (
    'lambda obj: f"""{builtins.len([])=}|{obj:{(builtins.len([1])'
    ' # nested field\\n) = }}|{builtins.len([1, 2])=}"""'
)


class EchoSpec:
    def __format__(self, spec):
        return spec


def target(callback=lambda obj: f"""{builtins.len([])=}|{obj:{(builtins.len([1]) # nested field
) = }}|{builtins.len([1, 2])=}"""):
    obj = EchoSpec()
    assert callback(obj) == eval(SOURCE)(obj)
'''


@pytest.mark.skipif(sys.version_info < (3, 12), reason="requires PEP 701")
def test_nested_debug_field_preserves_the_format_spec(tmp_path, monkeypatch):
    (tmp_path / "nested_debug.py").write_text(NESTED_DEBUG_MODULE, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, "nested_debug", raising=False)
    target = importlib.import_module("nested_debug").target
    get_test_function(ghostwriter.fuzz(target))()


@pytest.mark.skipif(sys.version_info < (3, 12), reason="requires PEP 701")
def test_equals_in_fstring_comment():
    source = 'f"""{builtins.len([0])  # expected = 1\n}"""'
    namespace = {}
    exec(ghostwriter._make_test(set(), "result = " + source, {}), namespace)
    assert namespace["result"] == "1"


@pytest.mark.parametrize(
    "source",
    [
        r'''rf"\{ (builtins.len({'x'})) =}"''',
        'f"{ (builtins.len([0])) =:02}"',
        pytest.param(
            'f"""{builtins.len([0])  # a comment\n = }"""',
            marks=pytest.mark.skipif(
                sys.version_info < (3, 12), reason="requires PEP 701"
            ),
        ),
    ],
)
def test_debug_field_keeps_its_display_text(source):
    namespace = {}
    exec(ghostwriter._make_test(set(), "result = " + source, {}), namespace)
    assert namespace["result"] == eval(source, {"builtins": builtins})


def test_debug_field_with_python_311_ast_locations():
    source = 'f"{ (builtins.len([])) = }"'
    tree = ast.parse(source, mode="eval")
    # Python 3.11 gives the field the span of the entire f-string.
    ast.copy_location(tree.body.values[-1], tree.body)
    edits = ghostwriter._SourceEdits(source)
    edits.replace(source.index("builtins."), source.index("len"), "")
    assert eval(edits.render(tree), {}) == " (builtins.len([])) = 0"


@pytest.mark.skipif(sys.version_info < (3, 12), reason="requires PEP 701")
@pytest.mark.parametrize("prefix", ["f", "rf"])
@pytest.mark.parametrize("parameters", ["", "len=0, builtins=0"])
def test_debug_line_continuation_preserves_original_quoting(prefix, parameters):
    source = prefix + '"""literal { (\\\n builtins.len([0])) = }"""'
    body = f"def run({parameters}):\n    return {source}\nresult = run()"
    namespace = {}
    exec(ghostwriter._make_test(set(), body, {}), namespace)
    assert namespace["result"] == eval(source, {"builtins": builtins})


@pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"])
def test_unicode_line_separator_in_literal(newline):
    body = 'x = "a\u2028abcdefghijklmnop"\ny = "builtins.marker"\nz = builtins.len(x)\n'
    namespace = {}
    exec(ghostwriter._make_test(set(), body.replace("\n", newline), {}), namespace)
    assert (namespace["y"], namespace["z"]) == ("builtins.marker", 18)


def takes_qualified_defaults(
    other=named_callable,
    by_name=lambda text=1: hypothesis.strategies.text,
    by_alias=lambda st=1: hypothesis.strategies.text,
    by_builtin=lambda len: builtins.len(len),
):
    assert other is named_callable
    assert by_name() is text
    assert by_alias() is text
    assert by_builtin([0]) == 1


def test_qualified_callbacks_keep_their_bindings():
    get_test_function(ghostwriter.fuzz(takes_qualified_defaults))()


def length_of(obj: list[int], len: int = 0) -> int:
    return builtins.len(obj)


def length_with_shadowed_module(obj: list[int], len: int, builtins: int) -> int:
    return length_of(obj, len)


@pytest.mark.parametrize("target", [length_of, length_with_shadowed_module])
def test_parameter_shadows_builtin_call(target):
    get_test_function(ghostwriter.equivalent(len, target))()


def takes_quote_fill(callback=lambda xs: f"{builtins.len(xs):'>3}"):
    assert callback([0]) == "''1"


def test_quote_fill_in_callback():
    get_test_function(ghostwriter.fuzz(takes_quote_fill))()


def test_strategy_cleanup_preserves_user_filter_in_formatted_value():
    obj = unittest.mock.Mock()
    obj.filter.return_value = "filtered"
    source = 'f"{obj.filter(_can_hash)=}"'
    result = eval(
        ghostwriter._clean_strategy_repr(source), {"obj": obj, "_can_hash": hash}
    )
    assert result == "obj.filter(_can_hash)='filtered'"
    obj.filter.assert_called_once_with(hash)


def takes_cleanup_strings(a=".filter(_can_hash)", b="lambda x: <unknown>)"):
    assert a == ".filter(_can_hash)"
    assert b == "lambda x: <unknown>)"


def test_strategy_repr_cleanup_preserves_literal_values():
    get_test_function(ghostwriter.fuzz(takes_cleanup_strings))()


@pytest.mark.parametrize(
    "source, expected",
    [
        (
            'tuples(integers().filter(_can_hash), integers().filter(bool), just(".filter(_can_hash)"))',
            'tuples(integers(), integers().filter(bool), just(".filter(_can_hash)"))',
        ),
        (
            'tuples(just(lambda x: <unknown>), just(lambda x: x), just("<unknown>"))',
            'tuples(just(lambda x: ...), just(lambda x: x), just("<unknown>"))',
        ),
    ],
)
def test_cleanup_only_changes_internal_strategy_expressions(source, expected):
    assert ghostwriter._clean_strategy_repr(source) == expected


class AnEnum(enum.Enum):
    a = "value of AnEnum.a"
    b = "value of AnEnum.b"


def takes_enum(foo=AnEnum.a):
    # This can only fail if we use the default argument to guess
    # that any instance of that enum type should be allowed.
    assert foo != AnEnum.b


def test_ghostwriter_exploits_arguments_with_enum_defaults():
    source_code = ghostwriter.fuzz(takes_enum)
    test = get_test_function(source_code)
    with pytest.raises(AssertionError):
        test()


StringModes = Literal["text", "binary", "lists()", "it's binary", 'say "don\'t text"']


def takes_string_literal(mode: StringModes):
    assert mode in get_args(StringModes)


def test_ghostwriter_preserves_string_literals():
    get_test_function(ghostwriter.fuzz(takes_string_literal))()


def takes_strategy_factory(factory=text):
    assert factory is text


def test_ghostwriter_qualifies_strategy_values():
    get_test_function(ghostwriter.fuzz(takes_strategy_factory))()


def takes_default_binding(callback=lambda text=1: text + 1):
    assert callback() == 2


def takes_comprehension_binding(
    callback=lambda values: [text + "!" for text in values],
):
    assert callback(["a"]) == ["a!"]


@pytest.mark.parametrize("func", [takes_default_binding, takes_comprehension_binding])
def test_ghostwriter_preserves_lambda_bindings(func):
    get_test_function(ghostwriter.fuzz(func))()


def takes_parameter_reference(callback=lambda text=1: text):
    assert callback() == 1, "lambda parameter reference changed"


def test_ghostwriter_preserves_lambda_parameter_reference():
    get_test_function(ghostwriter.fuzz(takes_parameter_reference))()


def takes_comprehension_callback(callback=lambda fs: [text() for text in fs]):
    assert callback([lambda: "ok"]) == ["ok"]


def takes_nested_comprehension(
    callback=lambda fs: [f for text in fs for f in (text, just)],
):
    assert callback([1]) == [1, just]


def takes_subscript_target(callback=lambda box: [None for box[text] in [1]]):
    box = {}
    callback(box)
    assert box == {text: 1}


def takes_assignment_callback(callback=lambda: ((text := 1), text)[1]):
    assert callback() == 1


@pytest.mark.parametrize(
    "target",
    [
        takes_comprehension_callback,
        takes_nested_comprehension,
        takes_subscript_target,
        takes_assignment_callback,
    ],
)
def test_preserves_callback_local_names(target):
    get_test_function(ghostwriter.fuzz(target))()


def takes_global_lambda_reference(callback=lambda: text):
    assert callback() is text


def takes_nested_strategy(
    callback=lambda: (lambda: text if text is not None else None)(),
):
    assert callback() is text


def takes_generator_strategy(callback=lambda: next(text if i else None for i in [1])):
    assert callback() is text


def takes_strategy_comparison(callback=lambda value: text if value is text else None):
    assert callback(text) is text
    assert callback(None) is None


def takes_local_comparison(callback=lambda text=1: text if text == 1 else None):
    assert callback() == 1


def takes_module_reference(
    value: fractions.Fraction, callback=lambda x: (fractions if x else None, fractions)
):
    assert callback(True) == (fractions, fractions)


@pytest.mark.parametrize(
    "target",
    [
        takes_global_lambda_reference,
        takes_nested_strategy,
        takes_generator_strategy,
        takes_strategy_comparison,
        takes_local_comparison,
        takes_module_reference,
    ],
)
def test_ghostwriter_qualifies_global_lambda_reference(target):
    get_test_function(ghostwriter.fuzz(target))()


def select_fractions(fractions):
    return lambda flag: fractions if flag else None


def module_default(value: fractions.Fraction, callback=select_fractions(fractions)):
    return callback(True)


def strategy_default(
    value: fractions.Fraction, callback=select_fractions(st.fractions)
):
    return callback(True)


def test_equivalent_keeps_distinct_callback_bindings():
    test = get_test_function(
        ghostwriter.equivalent(module_default, strategy_default),
        settings(derandomize=True, max_examples=30),
    )
    with unittest.mock.patch(
        f"{__name__}.module_default", wraps=module_default
    ) as calls:
        test()
    assert {call.kwargs["callback"](True) for call in calls.call_args_list} == {
        fractions,
        st.fractions,
    }


def evaluate_strategy_source(strategy):
    # Evaluate the source written for a strategy, using only the imports it asks for.
    imports, source = ghostwriter._valid_syntax_repr(strategy, qualified=True)
    namespace = {"st": st}
    for imp in imports:
        if isinstance(imp, str):
            importlib.import_module(imp)
            root = imp.partition(".")[0]
            namespace[root] = importlib.import_module(root)
        elif imp[0] != "builtins":
            namespace[imp[1]] = getattr(importlib.import_module(imp[0]), imp[1])
    return eval(source, namespace)


@pytest.mark.parametrize(
    "first, second", [(math.sqrt, cmath.sqrt), (cmath.sqrt, math.sqrt)]
)
def test_union_of_distinct_callbacks_sharing_a_name_keeps_both(first, second):
    imports, source = ghostwriter._valid_syntax_repr(
        just(first) | just(second) | just(first), qualified=True
    )
    names = [f"{f.__module__}.sqrt" for f in (first, second)]
    assert source == f"st.one_of(st.just({names[0]}), st.just({names[1]}))"
    assert imports == {"math", "cmath"}


def test_equal_union_members_without_references_are_written_once():
    imports, source = ghostwriter._valid_syntax_repr(
        just([1, 2]) | just([1, 2]), qualified=True
    )
    assert source == "st.just([1, 2])"
    assert imports == set()


def test_union_of_mapped_callbacks_sharing_a_name_keeps_both():
    imports, source = ghostwriter._valid_syntax_repr(
        st.integers().map(math.sqrt) | st.integers().map(cmath.sqrt), qualified=True
    )
    assert source == (
        "st.one_of(st.integers().map(math.sqrt), st.integers().map(cmath.sqrt))"
    )
    assert imports == {"math", "cmath"}


def test_reference_which_is_not_written_supplies_no_import():
    # A strategy which cannot be written is replaced as a whole.  The callable it
    # mentioned must not be imported, nor make the written `sqrt` ambiguous.
    references = {}
    kept_imports, kept = ghostwriter._valid_syntax_repr(
        just(math.sqrt), qualified=True, references=references
    )
    dropped = ghostwriter._valid_syntax_repr(
        st.sampled_from([cmath.sqrt, object()]), qualified=True, references=references
    )
    assert dropped == (set(), "st.nothing()")
    assert len(references) == 2
    imports, source = ghostwriter._spell(references, kept_imports, kept)
    assert source == "st.just(sqrt)"
    assert imports == {("math", "sqrt")}


def test_repeated_union_member_supplies_one_branch_and_one_import():
    imports, source = ghostwriter._valid_syntax_repr(
        just(math.sqrt) | just(math.sqrt), qualified=True
    )
    assert source == "st.just(sqrt)"
    assert imports == {("math", "sqrt")}


@pytest.mark.parametrize(
    "values", [[math.sqrt, cmath.sqrt], [cmath.sqrt, math.sqrt], [math.sqrt, math.sqrt]]
)
def test_sampled_callbacks_sharing_a_name_keep_their_identity(values):
    rebuilt = evaluate_strategy_source(st.sampled_from(values))
    assert len(rebuilt.elements) == len(values)
    assert all(a is b for a, b in zip(rebuilt.elements, values, strict=True))


@pytest.mark.parametrize("values", [tuple(range(600)), (1, ..., 2)])
def test_sampled_values_are_written_in_full(values):
    assert evaluate_strategy_source(st.sampled_from(values)).elements == values


@pytest.mark.parametrize("value", [list[int], dict[str, list[int]], int | None])
def test_parametrised_type_value_keeps_its_arguments(value):
    assert evaluate_strategy_source(just(value)).value == value


def captures(held):
    return lambda flag: held if flag else None


@pytest.mark.parametrize(
    "strategy, source, imports",
    [
        (
            just(lambda value: fractions.Fraction(value)),
            "st.just(lambda value: fractions.Fraction(value))",
            {"fractions"},
        ),
        (
            just(captures(fractions)),
            "st.just(lambda flag: fractions if flag else None)",
            {"fractions"},
        ),
        (
            just(captures(st.fractions)),
            "st.just(lambda flag: st.fractions if flag else None)",
            set(),
        ),
        (
            st.integers().map(captures(math.sqrt)),
            "st.integers().map(lambda flag: sqrt if flag else None)",
            {("math", "sqrt")},
        ),
    ],
)
def test_names_inside_a_lambda_are_written_from_what_they_hold(
    strategy, source, imports
):
    assert ghostwriter._valid_syntax_repr(strategy, qualified=True) == (imports, source)


OPERANDS_SEEN = []


def records_operands(a=captures(fractions), b=captures(st.fractions)):
    OPERANDS_SEEN.append((a(True), b(True)))
    return 0


def test_binary_operands_which_only_print_alike_stay_distinct():
    OPERANDS_SEEN.clear()
    source = ghostwriter.binary_operation(
        records_operands, associative=False, commutative=True, identity=None
    )
    get_test_function(source)()
    assert {held for pair in OPERANDS_SEEN for held in pair} == {
        fractions,
        st.fractions,
    }


def test_transformation_on_a_given_representation_keeps_its_import():
    imports, source = ghostwriter._valid_syntax_repr(
        st.sampled_from(enum.Flag).map(math.sqrt), qualified=True
    )
    assert source.endswith(".map(sqrt)")
    assert ("math", "sqrt") in imports


def takes_same_named_callbacks(first=math.sqrt, second=cmath.sqrt):
    assert first is math.sqrt
    assert second is cmath.sqrt


def test_parameters_with_same_named_callbacks_stay_distinct():
    get_test_function(ghostwriter.fuzz(takes_same_named_callbacks))()


def test_nested_callbacks_sharing_a_name_stay_distinct():
    values = [math.sqrt, cmath.sqrt]
    rebuilt = evaluate_strategy_source(st.lists(st.sampled_from(values)))
    elements = rebuilt.wrapped_strategy.element_strategy.elements
    assert all(a is b for a, b in zip(elements, values, strict=True))


def test_chained_callbacks_sharing_a_name_stay_distinct():
    rebuilt = evaluate_strategy_source(st.integers().map(math.sqrt).map(cmath.sqrt))
    outer = rebuilt.wrapped_strategy
    assert outer.pack is cmath.sqrt
    assert outer.mapped_strategy.pack is math.sqrt


@pytest.mark.parametrize(
    "source",
    [
        "lambda text=1: text",
        "lambda text=1, /: text",
        "lambda *, text=1: text",
        "lambda *text: text",
        "lambda **text: text",
        "lambda integers=1: integers",
        "lambda text=1: (lambda: text)()",
        "lambda text=1: (lambda f=text: f)()",
        'lambda text=1: f"{text!r}"',
        "lambda text=1: [text for _ in range(1)]",
        "lambda 𝑡𝑒𝑥𝑡=1: text",
    ],
)
def test_ghostwriter_preserves_lambda_parameter_uses(source):
    assert ghostwriter._st_strategy_names(f"just({source})") == f"st.just({source})"


@pytest.mark.parametrize(
    "source, expected",
    [
        (
            "just(lambda: fractions if flag else None)",
            "st.just(lambda: fractions if flag else None)",
        ),
        (
            "just(lambda text=text: text)",
            "st.just(lambda text=st.text: text)",
        ),
        (
            "just(lambda f=(lambda text=1: text): text())",
            "st.just(lambda f=(lambda text=1: text): st.text())",
        ),
        (
            "tuples(just(lambda text=1: text), text())",
            "st.tuples(st.just(lambda text=1: text), st.text())",
        ),
    ],
)
def test_ghostwriter_distinguishes_local_and_global_names(source, expected):
    assert ghostwriter._st_strategy_names(source) == expected


def takes_formatter(formatter=lambda n: f"\t{{{just(n)!r}"):
    assert formatter(1) == "\t{just(1)"


def test_ghostwriter_preserves_escaped_braces_in_fstrings():
    get_test_function(ghostwriter.fuzz(takes_formatter))()


def test_ghostwriter_preserves_unicode_line_separators():
    source = 'tuples(just("\u2028"), text())'
    assert (
        ghostwriter._st_strategy_names(source)
        == 'st.tuples(st.just("\u2028"), st.text())'
    )


@pytest.mark.parametrize("source", ["just(lambda 𝑡𝑒𝑥𝑡: [𝑡𝑒𝑥𝑡])", "just(𝑡𝑒𝑥𝑡)"])
def test_ghostwriter_preserves_unicode_identifiers(source):
    assert ghostwriter._st_strategy_names(source) == f"st.{source}"


def test_ghostwriter_preserves_keyword_names():
    source = 'builds(dict, text=just("text"))'
    assert (
        ghostwriter._st_strategy_names(source)
        == 'st.builds(dict, text=st.just("text"))'
    )


def test_ghostwriter_qualifies_fstring_expressions():
    source = 'rf"π text {{x}} {just(1)!r}"'
    assert ghostwriter._st_strategy_names(source) == 'rf"π text {{x}} {st.just(1)!r}"'


def timsort(seq: Sequence[int]) -> list[int]:
    return sorted(seq)


def non_type_annotation(x: 3):  # type: ignore
    pass


def annotated_any(x: Any):
    pass


space_in_name = type("a name", (type,), {"__init__": lambda self, x: None})


class NotResolvable:
    def __init__(self, unannotated_required):
        pass


def non_resolvable_arg(x: NotResolvable):
    pass


def test_flattens_one_of_repr():
    strat = from_type(int | Sequence[int])
    assert repr(strat).count("one_of(") == 2
    assert ghostwriter._valid_syntax_repr(strat)[1].count("one_of(") == 1


def takes_keys(x: KeysView[int]) -> None:
    pass


def takes_values(x: ValuesView[int]) -> None:
    pass


def takes_match(x: re.Match[bytes]) -> None:
    pass


def takes_pattern(x: re.Pattern[str]) -> None:
    pass


def takes_sized(x: Sized) -> None:
    pass


def takes_frozensets(a: frozenset[int], b: frozenset[int]) -> None:
    pass


@attr.s()
class Foo:
    foo: str = attr.ib()


def takes_attrs_class(x: Foo) -> None:
    pass


@varied_excepts
@pytest.mark.parametrize(
    "func",
    [
        re.compile,
        json.loads,
        json.dump,
        timsort,
        ast.literal_eval,
        non_type_annotation,
        annotated_any,
        space_in_name,
        non_resolvable_arg,
        takes_keys,
        takes_values,
        takes_match,
        takes_pattern,
        takes_sized,
        takes_frozensets,
        takes_attrs_class,
    ],
)
def test_ghostwriter_fuzz(func, ex):
    source_code = ghostwriter.fuzz(func, except_=ex)
    get_test_function(source_code)


def test_socket_module():
    source_code = ghostwriter.magic(socket)
    exec(source_code, {})


def test_binary_op_also_handles_frozensets():
    # Using str.replace in a loop would convert `frozensets()` into
    # `st.frozenst.sets()` instead of `st.frozensets()`; fixed with re.sub.
    source_code = ghostwriter.binary_operation(takes_frozensets)
    exec(source_code, {})


@dataclasses.dataclass(slots=True, frozen=True)
class Bound:
    gt: float


def annotated_with_instance(x: Annotated[float, Bound(gt=0)]) -> float:
    return x


def test_fuzz_annotated_metadata_instance_includes_imports():
    # Regression test for issue #4943: the metadata of an Annotated parameter is
    # written with its module, and imported, as annotated-types bounds need
    source_code = ghostwriter.fuzz(annotated_with_instance)
    assert "test_ghostwriter.Bound(gt=0)" in source_code
    get_test_function(source_code)


def test_binary_op_with_numpy_arrays_includes_imports():
    # Regression test for issue #4576: binary_operation should include imports
    # for numpy strategies like arrays(), scalar_dtypes(), and array_shapes()
    pytest.importorskip("numpy")
    import numpy as np

    def numpy_add(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        return a + b

    source_code = ghostwriter.binary_operation(
        numpy_add, associative=True, commutative=True, identity=None
    )
    # Check that the necessary imports are present
    assert "from hypothesis.extra.numpy import" in source_code
    assert "arrays" in source_code
    assert "scalar_dtypes" in source_code
    assert "array_shapes" in source_code
    # Most importantly: the code should execute without NameError
    exec(source_code, {})


@varied_excepts
@pytest.mark.parametrize(
    "func", [re.compile, json.loads, json.dump, timsort, ast.literal_eval]
)
def test_ghostwriter_unittest_style(func, ex):
    source_code = ghostwriter.fuzz(func, except_=ex, style="unittest")
    assert issubclass(get_test_function(source_code), unittest.TestCase)


def takes_no_arguments():
    pass


@pytest.mark.parametrize(
    "writer",
    [
        ghostwriter.fuzz,
        lambda f: ghostwriter.equivalent(f, f),
        lambda f: ghostwriter.equivalent(f, f, allow_same_errors=True),
    ],
    ids=["fuzz", "equivalent", "equivalent_errors"],
)
def test_ghostwriter_rejects_functions_without_arguments(writer):
    with pytest.raises(InvalidArgument, match="no arguments to generate"):
        writer(takes_no_arguments)


def no_annotations(foo=None, *, bar=False):
    pass


def test_inference_from_defaults_and_none_booleans_reprs_not_just_and_sampled_from():
    source_code = ghostwriter.fuzz(no_annotations)
    assert "@given(foo=st.none(), bar=st.booleans())" in source_code


def hopefully_hashable(foo: set[Decimal]):
    pass


def test_no_hashability_filter():
    # In from_type, we ordinarily protect users from really weird cases like
    # `Decimal('snan')` - a unhashable value of a hashable type - but in the
    # ghostwriter we instead want to present this to the user for an explicit
    # decision.  They can pass `allow_nan=False`, fix their custom type's
    # hashing logic, or whatever else; simply doing nothing will usually work.
    source_code = ghostwriter.fuzz(hopefully_hashable)
    assert "@given(foo=st.sets(st.decimals()))" in source_code
    assert "_can_hash" not in source_code


@pytest.mark.parametrize(
    "gw,args",
    [
        (ghostwriter.fuzz, ["not callable"]),
        (ghostwriter.idempotent, ["not callable"]),
        (ghostwriter.roundtrip, []),
        (ghostwriter.roundtrip, ["not callable"]),
        (ghostwriter.equivalent, [sorted]),
        (ghostwriter.equivalent, [sorted, "not callable"]),
        (ghostwriter.magic, []),
        (ghostwriter.magic, [42]),
        (ghostwriter.binary_operation, [42]),
    ],
)
def test_invalid_func_inputs(gw, args):
    with pytest.raises(InvalidArgument):
        gw(*args)


class A:
    @classmethod
    def to_json(cls, obj: dict | list) -> str:
        return json.dumps(obj)

    @classmethod
    def from_json(cls, obj: str) -> dict | list:
        return json.loads(obj)

    @staticmethod
    def static_sorter(seq: Sequence[int]) -> list[int]:
        return sorted(seq)


@pytest.mark.parametrize(
    "gw,args",
    [
        (ghostwriter.fuzz, [A.static_sorter]),
        (ghostwriter.idempotent, [A.static_sorter]),
        (ghostwriter.roundtrip, [A.to_json, A.from_json]),
        (ghostwriter.equivalent, [A.to_json, json.dumps]),
    ],
)
def test_class_methods_inputs(gw, args):
    source_code = gw(*args)
    get_test_function(source_code)()


def test_run_ghostwriter_fuzz():
    # Our strategy-guessing code works for all the arguments to sorted,
    # and we handle positional-only arguments in calls correctly too.
    source_code = ghostwriter.fuzz(sorted)
    assert "st.nothing()" not in source_code
    get_test_function(source_code)()


class MyError(UnicodeDecodeError):
    pass


@pytest.mark.parametrize(
    "exceptions,output",
    [
        # Discard subclasses of other exceptions to catch, including non-builtins,
        # and replace OSError aliases with OSError.
        ((Exception, UnicodeError), "Exception"),
        ((UnicodeError, MyError), "UnicodeError"),
        ((IOError,), "OSError"),
        ((IOError, UnicodeError), "(OSError, UnicodeError)"),
    ],
)
def test_exception_deduplication(exceptions, output):
    _, body = ghostwriter._make_test_body(
        lambda x: None,
        ghost="",
        test_body="pass",
        except_=exceptions,
        style="pytest",
        annotate=False,
        references={},
    )
    assert f"except {output}:" in body


def test_run_ghostwriter_roundtrip():
    # This test covers the whole lifecycle: first, we get the default code.
    # The first argument is unknown, so we fail to draw from st.nothing()
    source_code = ghostwriter.roundtrip(json.dumps, json.loads)
    with pytest.raises(Unsatisfiable):
        get_test_function(source_code)()

    # Replacing that nothing() with a strategy for JSON allows us to discover
    # two possible failures: `nan` is not equal to itself, and if dumps is
    # passed allow_nan=False it is a ValueError to pass a non-finite float.
    source_code = source_code.replace(
        "st.nothing()",
        "st.recursive(st.one_of(st.none(), st.booleans(), st.floats(), st.text()), "
        "lambda v: st.lists(v, max_size=2) | st.dictionaries(st.text(), v, max_size=2)"
        ", max_leaves=2)",
    )
    s = settings(deadline=None, suppress_health_check=[HealthCheck.too_slow])
    try:
        get_test_function(source_code, settings_decorator=s)()
    except (AssertionError, ValueError, BaseExceptionGroup):
        pass

    # Finally, restricting ourselves to finite floats makes the test pass!
    source_code = source_code.replace(
        "st.floats()", "st.floats(allow_nan=False, allow_infinity=False)"
    )
    get_test_function(source_code, settings_decorator=s)()


@varied_excepts
@pytest.mark.parametrize("func", [sorted, timsort])
def test_ghostwriter_idempotent(func, ex):
    source_code = ghostwriter.idempotent(func, except_=ex)
    test = get_test_function(source_code)
    if "=st.nothing()" in source_code:
        with pytest.raises(Unsatisfiable):
            test()
    else:
        test()


def test_overlapping_args_use_union_of_strategies():
    def f(arg: int) -> None:
        pass

    def g(arg: float) -> None:
        pass

    source_code = ghostwriter.equivalent(f, g)
    assert "arg=st.one_of(st.integers(), st.floats())" in source_code


def test_module_with_mock_does_not_break():
    # Before we added an explicit check for unspec'd mocks, they would pass
    # through the initial validation and then fail when used in more detailed
    # logic in the ghostwriter machinery.
    ghostwriter.magic(unittest.mock)


def compose_types(x: type, y: type):
    pass


def test_unrepr_identity_elem():
    # Works with inferred identity element
    source_code = ghostwriter.binary_operation(compose_types)
    exec(source_code, {})
    # and also works with explicit identity element
    source_code = ghostwriter.binary_operation(compose_types, identity=type)
    exec(source_code, {})


@pytest.mark.parametrize(
    "strategy, imports",
    # The specifics don't matter much here; we're just demonstrating that
    # we can walk the strategy and collect all the objects to import.
    [
        # Lazy from_type() is handled without being unwrapped
        (LazyStrategy(from_type, (enum.Enum,), {}), {("enum", "Enum")}),
        # Mapped, filtered, and flatmapped check both sides of the method
        (
            builds(enum.Enum).map(Decimal),
            {("enum", "Enum"), ("decimal", "Decimal")},
        ),
        (
            builds(enum.Enum).flatmap(Decimal),
            {("enum", "Enum"), ("decimal", "Decimal")},
        ),
        (
            builds(enum.Enum).filter(Decimal).filter(re.compile),
            {("enum", "Enum"), ("decimal", "Decimal"), ("re", "compile")},
        ),
        # one_of() strategies recurse into all the branches
        (
            builds(enum.Enum) | builds(Decimal) | builds(re.compile),
            {("enum", "Enum"), ("decimal", "Decimal"), ("re", "compile")},
        ),
        # and builds() checks the arguments as well as the target
        (
            builds(enum.Enum, builds(Decimal), kw=builds(re.compile)),
            {("enum", "Enum"), ("decimal", "Decimal"), ("re", "compile")},
        ),
        # lists recurse on imports
        (
            lists(builds(Decimal)),
            {("decimal", "Decimal")},
        ),
        # find the needed import for from_regex if needed
        (
            from_regex(re.compile(".+")),
            {"re"},
        ),
        # but don't add superfluous imports
        (
            from_regex(".+"),
            set(),
        ),
    ],
)
def test_get_imports_for_strategy(strategy, imports):
    assert ghostwriter._imports_for_strategy(strategy) == imports


@pytest.fixture
def temp_script_file():
    """Fixture to yield a Path to a temporary file in the local directory. File name will end
    in .py and will include an importable function.
    """
    p = Path("my_temp_script.py")
    if p.exists():
        raise FileExistsError(f"Did not expect {p} to exist during testing")
    p.write_text(
        dedent("""
            def say_hello():
                print("Hello world!")
            """),
        encoding="utf-8",
    )
    yield p
    p.unlink()


@pytest.fixture
def temp_script_file_with_py_function():
    """Fixture to yield a Path to a temporary file in the local directory. File name will end
    in .py and will include an importable function named "py"
    """
    p = Path("my_temp_script_with_py_function.py")
    if p.exists():
        raise FileExistsError(f"Did not expect {p} to exist during testing")
    p.write_text(
        dedent("""
            def py():
                print('A function named "py" has been called')
            """),
        encoding="utf-8",
    )
    yield p
    p.unlink()


def test_obj_name(temp_script_file, temp_script_file_with_py_function):
    # Module paths (strings including a "/") should raise a meaningful UsageError
    with pytest.raises(click.exceptions.UsageError) as e:
        cli.obj_name("mydirectory/myscript.py")
    assert e.match(
        "Remember that the ghostwriter should be passed the name of a module, not a path."
    )
    # Windows paths (strings including a "\") should also raise a meaningful UsageError
    with pytest.raises(click.exceptions.UsageError) as e:
        cli.obj_name(R"mydirectory\myscript.py")
    assert e.match(
        "Remember that the ghostwriter should be passed the name of a module, not a path."
    )
    # File names of modules (strings ending in ".py") should raise a meaningful UsageError
    with pytest.raises(click.exceptions.UsageError) as e:
        cli.obj_name("myscript.py")
    assert e.match(
        "Remember that the ghostwriter should be passed the name of a module, not a file."
    )
    # File names of modules (strings ending in ".py") that exist should get a suggestion
    with pytest.raises(click.exceptions.UsageError) as e:
        cli.obj_name(str(temp_script_file))
    assert e.match(
        "Remember that the ghostwriter should be passed the name of a module, not a file."
        f"\n\tTry: hypothesis write {temp_script_file.stem}"
    )
    # File names of modules (strings ending in ".py") that define a py function should succeed
    assert isinstance(
        cli.obj_name(str(temp_script_file_with_py_function)), FunctionType
    )
    # A dotted name whose leading module can't be imported, and which has no
    # further dots to split off a class name, gets a meaningful UsageError.
    with pytest.raises(click.exceptions.UsageError) as e:
        cli.obj_name("nonexistentmodulexyz123.foo")
    assert e.match(
        "Failed to import the nonexistentmodulexyz123 module for introspection."
    )


def test_gets_public_location_not_impl_location():
    assert ghostwriter._get_module(assume) == "hypothesis"  # not "hypothesis.control"


class ForwardRefA:
    pass


T = TypeVar("T")


def takes_object(x: object) -> None:
    pass


def takes_hashable(x: Hashable) -> None:
    pass


def takes_generator_of_type_variables(x: Generator[T, T, T]) -> None:
    pass


def takes_type_variable(x: T) -> T:
    return x


@pytest.mark.parametrize(
    "func, strategy",
    [
        (takes_object, "st.from_type(object)"),
        (takes_hashable, "st.from_type(Hashable)"),
        # type variables are not exploited, so they are left out
        (takes_generator_of_type_variables, "st.from_type(Generator)"),
    ],
)
def test_annotation_whose_strategy_cannot_be_written_uses_from_type(func, strategy):
    # The strategy these annotations resolve to has parts which cannot be
    # written from the objects they hold; from_type() means the same thing.
    source = ghostwriter.fuzz(func)
    assert f"@given(x={strategy})" in source
    get_test_function(source)


def test_type_variable_parameter_generates_an_importable_test():
    get_test_function(ghostwriter.fuzz(takes_type_variable))


@pytest.mark.parametrize(
    "parameter, type_name",
    [
        (ForwardRef("this_ref_does_not_exist"), None),
        # `Callable[[X], ...]` args are passed through as a list; if any member
        # is unresolvable the whole list annotation is dropped rather than
        # partially rendered.
        ([ForwardRef("NopeNopeNope")], None),
        # `get_origin(int | str)` is `types.UnionType` (== `typing.Union` as of
        # Python 3.14), which we render as `typing.Union[...]`.
        (type(int | str), ghostwriter._AnnotationData("typing.Union", {"typing"})),
        (
            int | str,
            ghostwriter._AnnotationData("typing.Union[int, str]", {"typing"}),
        ),
        # An unparametrized generic like `list[T]`, where `T` is an unbound
        # TypeVar, is treated the same as the bare `list` type.
        (list[T], ghostwriter._AnnotationData("list", set())),
        # ForwardRef.evaluate() logic is new in 3.14
        *(
            []
            if sys.version_info[:2] < (3, 14)
            else [
                (
                    ForwardRef("ForwardRefA", owner=A),
                    ghostwriter._AnnotationData(
                        "test_ghostwriter.ForwardRefA", {"test_ghostwriter"}
                    ),
                )
            ]
        ),
    ],
)
def test_parameter_to_annotation(parameter, type_name):
    assert ghostwriter._parameter_to_annotation(parameter) == type_name


@pytest.mark.parametrize(
    "origin_type_data, annotations, expected",
    [
        (None, [], None),
        (
            ("typing.Optional", {"typing"}),
            [
                ghostwriter._AnnotationData("int", set()),
                ghostwriter._AnnotationData("None", set()),
            ],
            ghostwriter._AnnotationData("typing.Optional[int]", {"typing"}),
        ),
    ],
)
def test_join_generics(origin_type_data, annotations, expected):
    assert ghostwriter._join_generics(origin_type_data, annotations) == expected


class FixedHash(type):
    # A set of classes with small, distinct hashes iterates in hash order,
    # so a test using these knows the order of such a set in advance.
    def __hash__(cls):
        return cls.fixed_hash


class HashesToOne(metaclass=FixedHash):
    fixed_hash = 1


class HashesToTwo(metaclass=FixedHash):
    fixed_hash = 2


def takes_hashes_to_one(value: HashesToOne):
    return value


def takes_hashes_to_two(value: HashesToTwo):
    return value


def also_takes_hashes_to_one(value: HashesToOne):
    return value


def annotation_of_value(source_code):
    # @given hides the arguments it supplies, so look at the function it wraps.
    test = get_test_function(source_code).hypothesis.inner_test
    return inspect.signature(test).parameters["value"].annotation


@pytest.mark.parametrize("writer", [ghostwriter.equivalent, ghostwriter.roundtrip])
@pytest.mark.parametrize(
    "funcs, expected",
    [
        ((takes_hashes_to_one, takes_hashes_to_two), (HashesToOne, HashesToTwo)),
        ((takes_hashes_to_two, takes_hashes_to_one), (HashesToTwo, HashesToOne)),
    ],
)
def test_annotations_of_a_shared_argument_follow_function_order(
    writer, funcs, expected
):
    # Collected in a set, these annotations would be written with HashesToOne
    # first in both cases.  For ordinary classes the order of such a set, and
    # so the generated source code, varies from one run to the next.
    assert get_args(annotation_of_value(writer(*funcs))) == expected


@pytest.mark.parametrize("writer", [ghostwriter.equivalent, ghostwriter.roundtrip])
def test_annotation_shared_by_every_function_is_written_once(writer):
    source_code = writer(takes_hashes_to_one, also_takes_hashes_to_one)
    assert annotation_of_value(source_code) is HashesToOne


class Parametrised(Generic[T]):
    pass


def takes_generator(value: Generator[T, T, T]):
    pass


def takes_int(value: int):
    pass


def test_registered_strategy_is_unchanged_by_ghostwriting():
    arguments = []

    # A strategy function of the user's own which shares its name with st.from_type
    @st.composite
    def from_type(draw, kind):
        arguments.append(kind)
        return draw(just(kind))

    class Owner:
        pass

    def takes_owner(value: Owner):
        pass

    read, unread = from_type(Parametrised[T]), from_type(Parametrised[T])
    with temp_registered(Owner, read):
        ghostwriter.fuzz(takes_owner)
    assert repr(read) == repr(unread)
    for derived in (read.map(lambda value: value), read.filter(lambda value: True)):
        check_can_generate_examples(derived)
    assert set(arguments) == {Parametrised[T]}


def test_strategy_made_without_the_public_function_keeps_its_imports():
    class Owner:
        pass

    def takes_owner(value: Owner):
        pass

    # What st.builds() wraps, which a strategy written by hand can hold directly
    direct = builds(cmath.sqrt, st.integers()).wrapped_strategy
    with temp_registered(Owner, direct):
        source_code = ghostwriter.fuzz(takes_owner)
    assert "value=st.builds(sqrt, st.integers())" in source_code
    assert "from cmath import sqrt" in source_code


def module_holding(monkeypatch, name, **members):
    # An importable module of objects which say that they were defined in it
    module = ModuleType(name)
    for as_, member in members.items():
        member.__module__, member.__qualname__ = name, as_
        setattr(module, as_, member)
    monkeypatch.setitem(sys.modules, name, module)
    return module


class Shade(enum.Enum):
    DARK = 1


class Level(enum.IntEnum):
    LOW = 1


class Outer:
    class Inner:
        pass


@pytest.mark.parametrize(
    "annotation",
    [
        Annotated[float, 0.5],
        Annotated[float, Bound(gt=0.5)],
        list[Annotated[float, 0.5]],
        Annotated[float, Shade.DARK],
        Literal[Shade.DARK],
        Literal[Level.LOW],
        Outer.Inner,
        type[Outer.Inner],
    ],
)
def test_annotation_is_written_from_the_objects_it_holds(monkeypatch, annotation):
    def identity(value):
        return value

    identity.__annotations__["value"] = annotation
    module_holding(monkeypatch, "annotated_objects", identity=identity)
    test = get_test_function(ghostwriter.fuzz(identity))
    written = get_type_hints(test.hypothesis.inner_test, include_extras=True)
    assert written["value"] == annotation


def test_annotation_which_cannot_be_written_is_left_out(monkeypatch):
    def identity(value: Annotated[float, object()]):
        return value

    module_holding(monkeypatch, "unwritable_annotation", identity=identity)
    source_code = ghostwriter.fuzz(identity)
    assert "def test_fuzz_identity(value) -> None:" in source_code
    get_test_function(source_code)


def test_lambdas_held_by_other_values_are_written(monkeypatch):
    results = set()

    def target(
        x: int,
        add=functools.partial(lambda a, b: a + b, 1),
        double=(lambda v: v * 2,),
    ):
        results.add((add(2), double[0](2)))

    module_holding(monkeypatch, "held_lambdas", target=target)
    get_test_function(ghostwriter.fuzz(target))()
    assert results == {(3, 4)}


def whole_number(value: int):
    pass


def marked_number(value: Annotated[float, object()]):
    pass


def test_annotation_of_which_one_part_cannot_be_written_is_left_out():
    source_code = ghostwriter.equivalent(whole_number, marked_number)
    assert "(value) -> None:" in source_code
    get_test_function(source_code)


@dataclasses.dataclass(frozen=True)
class Pair:
    low: object
    high: object


def received_by(monkeypatch, held):
    # What a function is given, where it holds `held`, by the test written for it
    received = []

    def target(x: int, value=held):
        received.append(value)

    module_holding(monkeypatch, "held_value", target=target)
    get_test_function(ghostwriter.fuzz(target))()
    return received


def test_dataclass_instance_is_written_from_its_fields(monkeypatch):
    held = Pair(low=Bound(gt=Decimal("1.5")), high=(Shade.DARK, math.sqrt))
    assert set(received_by(monkeypatch, held)) == {held}


def test_instance_of_a_class_named_like_its_module_is_written(monkeypatch):
    held = datetime.datetime(2020, 1, 2, tzinfo=datetime.UTC)
    assert set(received_by(monkeypatch, held)) == {held}


@dataclasses.dataclass
class Doubling:
    x: int

    def __post_init__(self):
        self.x *= 2


@dataclasses.dataclass
class OwnInit:
    a: int
    b: int

    def __init__(self, a, b):
        self.a, self.b = b, a


@dataclasses.dataclass(eq=False)
class ByIdentity:
    tag: int


class Word(str):
    pass


NOT_WHAT_THEY_DISPLAY = [
    Doubling(x=1),
    OwnInit(1, 2),
    ByIdentity(tag=1),
    Word("a"),
    FormattedDefault(),
    (Doubling(x=1),),
    Pair(low=Doubling(x=1), high=None),
    functools.partial(print, Doubling(x=1)),
    object(),
]


@pytest.mark.parametrize(
    "held", NOT_WHAT_THEY_DISPLAY, ids=lambda held: type(held).__name__
)
def test_default_which_cannot_be_written_is_the_one_the_function_holds(
    monkeypatch, held
):
    received = []

    # Naming its class binds the name which the value displays
    def target(x: int, value=held, kind=type(held)):
        received.append(value)

    module_holding(monkeypatch, "held_default", target=target)
    get_test_function(ghostwriter.fuzz(target))()
    assert received
    assert all(value is held for value in received)


def test_default_which_cannot_be_written_is_passed_in_any_position(monkeypatch):
    held = Doubling(x=1)
    received = {"only": [], "by_position": [], "by_keyword": []}

    def only(value=held):
        received["only"].append(value)

    def by_position(x: int, value=held, /):
        received["by_position"].append(value)

    def by_keyword(x: int, *, value=held):
        received["by_keyword"].append(value)

    functions = {"only": only, "by_position": by_position, "by_keyword": by_keyword}
    module_holding(monkeypatch, "held_default", **functions)
    for function in functions.values():
        get_test_function(ghostwriter.fuzz(function))()
    for values in received.values():
        assert values
        assert all(value is held for value in values)


def test_defaults_of_an_argument_shared_by_two_functions_are_passed_to_both(
    monkeypatch,
):
    held = Doubling(x=1), Doubling(x=2)
    received = [], []

    def one(value=held[0]):
        received[0].append(value)

    def other(value=held[1]):
        received[1].append(value)

    module_holding(monkeypatch, "held_default", one=one, other=other)
    get_test_function(ghostwriter.equivalent(one, other))()
    assert all(a is b for a, b in zip(*received, strict=True))
    assert {id(value) for value in received[0]} == {id(held[0]), id(held[1])}


@pytest.mark.parametrize(
    "held", NOT_WHAT_THEY_DISPLAY[:-1], ids=lambda held: type(held).__name__
)
def test_value_which_no_function_holds_is_not_written_as_what_it_displays(held):
    assert ghostwriter._valid_syntax_repr(st.just(held)) == (set(), "nothing()")


OFFSET = 10


def takes_lambda_using_a_value_of_its_module(callback=lambda v: v + OFFSET):
    assert callback(1) == 11


def test_lambda_reads_a_value_of_its_module_where_the_module_holds_it():
    get_test_function(ghostwriter.fuzz(takes_lambda_using_a_value_of_its_module))()


def adding(n):
    return lambda v: v + n


def takes_lambda_closing_over_a_value(callback=adding(5)):
    assert callback(1) == 6


def test_lambda_closing_over_a_value_is_the_one_the_function_holds():
    assert ghostwriter._lambda_source(adding(5), {}) is None
    get_test_function(ghostwriter.fuzz(takes_lambda_closing_over_a_value))()


def test_default_which_holds_one_list_twice_is_the_one_the_function_holds(monkeypatch):
    part = [1]
    received = received_by(monkeypatch, [part, part])
    assert received
    assert all(value[0] is value[1] for value in received)


def test_default_which_holds_two_equal_lists_is_written(monkeypatch):
    held = [[1], [1]]

    def target(x: int, value=held):
        pass

    module_holding(monkeypatch, "held_default", target=target)
    assert "value=st.just([[1], [1]])" in ghostwriter.fuzz(target)


def test_text_equal_to_a_name_used_while_writing_is_kept():
    class Owner:
        pass

    def takes_owner(value: Owner):
        pass

    # What the ghostwriter calls the first object which it has yet to spell
    name = ghostwriter._reference(cmath.sqrt, {})
    with temp_registered(Owner, st.tuples(just(cmath.sqrt), just(name))):
        source_code = ghostwriter.fuzz(takes_owner)
    assert f'value=st.tuples(st.just(sqrt), st.just("{name}"))' in source_code


@pytest.mark.parametrize("name", ["given", "st", "reject", "collisions"])
def test_object_is_still_given_when_the_module_binds_its_name(name, monkeypatch):
    received = []

    class Owner:
        pass

    def target(value: Owner):
        received.append(value)

    def held():
        pass

    held.__name__ = name
    # Imported before Hypothesis, whose own names would otherwise replace these
    module_holding(
        monkeypatch, "collisions", Owner=Owner, target=target, **{name: held}
    )
    with temp_registered(Owner, just(held)):
        source_code = ghostwriter.fuzz(target, except_=ValueError)
    get_test_function(source_code)()
    assert received
    assert all(value is held for value in received)


def test_objects_with_one_name_in_two_tests_of_a_module_are_told_apart(monkeypatch):
    received = {math.sqrt: [], cmath.sqrt: []}

    class Real:
        pass

    class Complex:
        pass

    def real(value: Real):
        received[math.sqrt].append(value)

    def complex_(value: Complex):
        received[cmath.sqrt].append(value)

    module_holding(
        monkeypatch,
        "composed",
        Real=Real,
        Complex=Complex,
        real=real,
        complex_=complex_,
    )
    with (
        temp_registered(Real, just(math.sqrt)),
        temp_registered(Complex, just(cmath.sqrt)),
    ):
        source_code = ghostwriter.magic(real, complex_)
    namespace = {}
    exec(source_code, namespace)
    namespace["test_fuzz_real"]()
    namespace["test_fuzz_complex_"]()
    for function, values in received.items():
        assert values
        assert all(value is function for value in values)


def test_from_type_fallback_is_written_without_type_variables():
    assert "value=st.from_type(Generator))" in ghostwriter.fuzz(takes_generator)
    assert (
        "value=st.one_of(st.from_type(Generator), st.integers()))"
        in ghostwriter.equivalent(takes_generator, takes_int)
    )


def takes_parametrised(value: Parametrised[T]):
    pass


@pytest.mark.parametrize("for_plain_class", ["raises", "is empty"])
def test_from_type_fallback_does_not_resolve_the_class_without_type_variables(
    for_plain_class,
):
    def resolve(thing):
        if get_args(thing):
            # Not written from its repr, so the fallback is used
            return just(object())
        if for_plain_class == "raises":
            raise RuntimeError
        return st.nothing()

    with temp_registered(Parametrised, resolve):
        source_code = ghostwriter.equivalent(takes_parametrised, takes_int)
    assert "value=st.one_of(st.from_type(Parametrised), st.integers())" in source_code


def test_strategy_from_a_function_named_from_type_keeps_its_type_variables(
    monkeypatch,
):
    arguments = []

    @st.composite
    def from_type(draw, kind):
        arguments.append(kind)
        return draw(just(kind))

    class Box(Generic[T]):
        pass

    class Owner:
        pass

    def target(value: Owner):
        pass

    module_holding(
        monkeypatch,
        "own_from_type",
        from_type=from_type,
        Box=Box,
        Owner=Owner,
        target=target,
    )
    with temp_registered(Owner, from_type(Box[T])):
        get_test_function(ghostwriter.fuzz(target))()
    assert set(arguments) == {Box[T]}


@pytest.mark.parametrize(
    "docstring, expected",
    [
        # An unrecognised exception name is skipped rather than included.
        (":raises FooBarBazNotAnException: never happens", ()),
        # A builtin name which isn't an Exception subclass is also skipped.
        (":raises object: not really an exception", ()),
        (
            ":raises FooBarBazNotAnException: never happens\n:raises ValueError: bad",
            (ValueError,),
        ),
    ],
)
def test_exceptions_from_docstring_skips_unrecognised_names(docstring, expected):
    assert ghostwriter._exceptions_from_docstring(docstring) == expected


@pytest.mark.parametrize(
    "token, expected",
    [
        # "list of str": since `str` resolves directly, we never try the
        # singular-of-plural fallback.
        ("list of str", list[str]),
        # "tuple of int": elements resolve fine, but "tuple" isn't one of the
        # special-cased collection names, so we fall back to the bare "tuple".
        ("tuple of int", tuple),
        # Dotted names fall back to a module lookup.
        ("re.Pattern", re.Pattern),
    ],
)
def test_type_from_doc_fragment(token, expected):
    assert ghostwriter._type_from_doc_fragment(token) == expected


@pytest.mark.parametrize(
    "param, docstring, expected_repr",
    [
        # A trailing comma produces an empty token (skipped), and "quux" is not
        # a recognised type name (also skipped) - leaving just the `int` token.
        (
            inspect.Parameter("b", inspect.Parameter.POSITIONAL_OR_KEYWORD),
            "b (int, quux, ): a param",
            "one_of(nothing(), integers())",
        ),
        # The default isn't one of the doc-derived elements/types, so it's
        # added as an extra sampled element.
        (
            inspect.Parameter("b", inspect.Parameter.POSITIONAL_OR_KEYWORD, default=5),
            "b (str): a string param",
            "one_of(just(5), text())",
        ),
        # The RST-style pattern matches, but "quux" resolves to nothing useful,
        # so we fall through the (empty) Google- and Numpy-style attempts and
        # end up guessing from the argument name instead.
        (
            inspect.Parameter("x", inspect.Parameter.POSITIONAL_OR_KEYWORD),
            ":type x: quux",
            "nothing()",
        ),
    ],
)
def test_strategy_for(param, docstring, expected_repr):
    assert repr(ghostwriter._strategy_for(param, docstring)) == expected_repr


@pytest.mark.parametrize(
    "name, expected_repr",
    [
        ("func", "functions()"),
        ("predicate", "functions(returns=booleans(), pure=True)"),
        ("lst", "lists(nothing())"),
        ("my_uuid", "uuids().map(str)"),
        ("is_active", "booleans()"),
        ("amount", "one_of(integers(), floats())"),
        ("offset", "integers()"),
        ("dropout", "floats(min_value=0, max_value=1)"),
        ("lat", "floats(min_value=-90, max_value=90)"),
        ("lon", "floats(min_value=-180, max_value=180)"),
        ("tolerance", "floats(min_value=0)"),
        ("alpha", "floats()"),
        ("email", "emails()"),
        ("slug", "from_regex('\\\\w+', fullmatch=True)"),
        ("char", "characters()"),
        ("path", "nothing()"),
        # plural fallback: no direct rule for "amounts", but "amount" resolves
        # to something non-empty, so we wrap it in a list.
        ("amounts", "lists(one_of(integers(), floats()))"),
    ],
)
def test_guess_strategy_by_argname(name, expected_repr):
    assert repr(ghostwriter._guess_strategy_by_argname(name)) == expected_repr


@pytest.mark.parametrize(
    "func, expected_names",
    [
        # `divmod`'s docstring doesn't start with "divmod(...)", so we can't
        # recover a signature from it at all.
        (divmod, []),
        # __build_class__'s docstring is "__build_class__(func, name, /,
        # *bases, [metaclass], **kwds)", exercising the "/" and "*" (and "**")
        # markers.
        (builtins.__build_class__, ["func", "name", "metaclass"]),
        # time.get_clock_info's docstring argument is "name: str", which is not
        # a valid Python identifier - so we stop parsing immediately.
        (time.get_clock_info, []),
    ],
)
def test_get_params_builtin_fn(func, expected_names):
    params = ghostwriter._get_params_builtin_fn(func)
    assert [p.name for p in params] == expected_names


def test_get_testable_functions_skips_callable_without_a_name():
    # A callable instance with no `__name__`/`__qualname__` can't be looked up
    # by qualified name, so it's silently dropped rather than raising.
    class Nameless:
        def __call__(self, x: int):
            pass

    assert ghostwriter._get_testable_functions(Nameless()) == {}


def test_magic_prefers_functions_defined_directly_in_a_package(tmp_path):
    pkg = tmp_path / "mypkg_for_magic_test"
    pkg.mkdir()
    (pkg / "__init__.py").write_text(
        "from mypkg_for_magic_test.sub import sub_func\n\n"
        "def pkg_func(x: int) -> int:\n    return x\n",
        encoding="utf-8",
    )
    (pkg / "sub.py").write_text(
        "def sub_func(x: int) -> int:\n    return x\n", encoding="utf-8"
    )
    source_code = subprocess.check_output(
        [
            sys.executable,
            "-c",
            (
                "import mypkg_for_magic_test\n"
                "from hypothesis.extra import ghostwriter\n"
                "print(ghostwriter.magic(mypkg_for_magic_test))"
            ),
        ],
        cwd=tmp_path,
        encoding="utf-8",
    )
    assert "pkg_func" in source_code
    assert "sub_func" not in source_code


def test_magic_module_without_spec():
    # __spec__ is None for __main__ in scripts and the REPL, and for
    # dynamically created modules
    mod = ModuleType("my_script")
    mod.timsort = timsort
    assert "timsort" in ghostwriter.magic(mod)


def test_magic_does_not_merge_equivalent_functions_with_different_returns():
    # Two functions with the same (unqualified) name and parameters, but
    # different return-type annotations, aren't treated as equivalent - so we
    # get two separate fuzz tests rather than one equivalence test.
    ns_a: dict = {}
    exec("def foo(x: int) -> int:\n    return x\n", ns_a)
    foo_a = ns_a["foo"]
    foo_a.__module__ = "ghostwriter_test_mod_a"

    ns_b: dict = {}
    exec("def foo(x: int) -> str:\n    return str(x)\n", ns_b)
    foo_b = ns_b["foo"]
    foo_b.__module__ = "ghostwriter_test_mod_b"

    source_code = ghostwriter.magic(foo_a, foo_b)
    assert source_code.count("def test_fuzz_foo(") == 2
    assert "def test_equivalent_" not in source_code


@pytest.mark.parametrize("annotate", [True, False])
def test_idempotent_explicit_annotate(annotate):
    source_code = ghostwriter.idempotent(sorted, annotate=annotate)
    assert (" -> None" in source_code) == annotate


@pytest.mark.parametrize(
    "kwargs, match",
    [
        ({"distributes_over": 42}, "must be an operation which"),
        (
            {
                "associative": False,
                "commutative": False,
                "identity": None,
                "distributes_over": None,
            },
            "at least one property",
        ),
    ],
)
def test_binary_operation_invalid_arguments(kwargs, match):
    with pytest.raises(InvalidArgument, match=match):
        ghostwriter.binary_operation(compose_types, **kwargs)


def test_binary_operation_merges_different_operand_strategies():
    def different_types_op(amount, text):
        return (amount, text)

    source_code = ghostwriter.binary_operation(different_types_op, identity=None)
    assert "one_of(" in source_code
    exec(source_code, {})


def test_ufunc_ghostwriter_function():
    numpy = pytest.importorskip("numpy")
    # numpy.isnan is a plain (non-generalized) ufunc none of whose type
    # signatures involve the object dtype.
    source_code = ghostwriter.ufunc(numpy.isnan)
    exec(source_code, {})
    # Also cover passing an explicit `annotate`, rather than the default None.
    source_code = ghostwriter.ufunc(numpy.isnan, annotate=True)
    exec(source_code, {})


def test_ufunc_ghostwriter_rejects_non_ufunc():
    with pytest.raises(InvalidArgument, match="does not seem to be a ufunc"):
        ghostwriter.ufunc(len)
