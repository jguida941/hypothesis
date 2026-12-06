"""Observe finite-strategy reconstruction at intermediate generator boundaries."""
import ast
import cmath
import enum
import http
import inspect
import json
import math
import sys
import types
import traceback
from pathlib import Path
from typing import NewType

import hypothesis
from hypothesis import settings, strategies as st
from hypothesis.extra import ghostwriter as gw
from hypothesis.strategies._internal.lazy import unwrap_strategies
from hypothesis.strategies._internal.strategies import OneOfStrategy, SampledFromStrategy
import ghostwriter_finite_probe as fixture

CALLS = []
External = NewType("External", http.HTTPStatus)


class Local(enum.Enum):
    A = 1
    B = 2


def external_enum(value: External):
    assert type(value) is http.HTTPStatus
    CALLS.append(value)


def local_enum(value: Local):
    assert type(value) is Local
    CALLS.append(value)


def default_math(value=math.sqrt):
    assert value in (math.sqrt, cmath.sqrt, math.floor)
    CALLS.append(value)
    return 0


def default_complex(value=cmath.sqrt):
    return default_math(value)


def default_floor(value=math.floor):
    return default_math(value)


def default_same(value=math.sqrt):
    return default_math(value)


def label(v):
    if isinstance(v, enum.Enum):
        return [type(v).__module__, type(v).__qualname__, v.name]
    return fixture.label(v)


def inventory(strategy):
    raw = unwrap_strategies(strategy)
    if isinstance(raw, OneOfStrategy):
        values = []
        for item in raw.element_strategies:
            values.extend(inventory(item))
        return values
    if isinstance(raw, SampledFromStrategy) and not raw._transformations:
        return list(raw.elements)
    raise AssertionError(("not an untransformed finite strategy", type(raw).__name__, repr(raw)))


def signatures(values):
    return [json.dumps(label(v), sort_keys=True) for v in values]


def describe(values, expected):
    actual = signatures(values)
    wanted = signatures(expected)
    return {
        "count": len(actual),
        "domain_equal": set(actual) == set(wanted),
        "ordered_equal": actual == wanted,
        "missing": sorted(set(wanted) - set(actual)),
        "extra": sorted(set(actual) - set(wanted)),
        "sequence": actual,
    }


def imports_json(imports):
    return sorted([list(i) if isinstance(i, tuple) else i for i in imports], key=repr)


def render(strategy):
    if "qualified" in inspect.signature(gw._valid_syntax_repr).parameters:
        return gw._valid_syntax_repr(strategy, qualified=True)
    imports, source = gw._valid_syntax_repr(strategy)
    return imports, gw._st_strategy_names(source)


def stage_result(call):
    try:
        return {"status": "OK", **call()}
    except Exception as exc:
        return {"status": "EXCEPTION", "exception": type(exc).__name__,
                "message": str(exc), "traceback": traceback.format_exc()}


def find_argument(tree):
    args = [
        kw for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and node.func.id == "given" for kw in node.keywords if kw.arg == "value"
    ]
    assert len(args) == 1, len(args)
    return args[0]


def run_generated(source, expected, expression=None, extra_imports=()):
    tree = ast.parse(source)
    argument = find_argument(tree)
    if expression is not None:
        argument.value = ast.parse(expression, mode="eval").body
    if extra_imports:
        tree.body[:0] = ast.parse("\n".join(extra_imports)).body
    ast.fix_missing_locations(tree)
    module = types.ModuleType("ghostwriter_boundary_generated")
    sys.modules[module.__name__] = module
    CALLS.clear()
    fixture.CALLS.clear()
    out = {"expression": ast.unparse(argument.value), "extra_imports": list(extra_imports),
           "stage": "collect"}
    try:
        exec(compile(tree, "<generated>", "exec"), vars(module))
        out["stage"] = "domain"
        expr = ast.Expression(argument.value)
        ast.fix_missing_locations(expr)
        strategy = eval(compile(expr, "<generated-strategy>", "eval"), vars(module))
        out["domain"] = describe(inventory(strategy), expected)
        out["stage"] = "execute"
        fixture.select_test(module)()
        out["status"] = "PASS"
    except (Exception, BaseExceptionGroup) as exc:
        out.update(status="EXCEPTION", exception=type(exc).__name__, message=str(exc),
                   traceback=traceback.format_exc())
    finally:
        out["target_calls"] = len(CALLS) + len(fixture.CALLS)
        sys.modules.pop(module.__name__, None)
    return out


def literal_expression(values):
    parts = ["..." if v is Ellipsis else repr(v) for v in values]
    return "st.sampled_from((" + ", ".join(parts) + ",))"


def callback_expression(values):
    names = {math.sqrt: "math.sqrt", cmath.sqrt: "cmath.sqrt", math.floor: "math.floor"}
    return "st.sampled_from((" + ", ".join(names[v] for v in values) + ",))"


def observe(name, funcs, expected, kind, style, intervention, extra_imports):
    row = {"name": name, "style": style, "kind": kind,
           "expected": signatures(expected)}
    # The direct target and inference controls are independent of generated source.
    for f in funcs:
        for value in expected:
            f(value)
    inferred = gw._get_strategies(*funcs)["value"]
    row["inferred"] = describe(inventory(inferred), expected)
    row["display"] = repr(inferred)
    raw = unwrap_strategies(inferred)
    branches = raw.element_strategies if isinstance(raw, OneOfStrategy) else [raw]
    row["branches"] = [
        {"domain": signatures(inventory(b)), "display": repr(b),
         "rendered": stage_result(lambda b=b: {
             "imports": imports_json(render(b)[0]), "expression": render(b)[1]})}
        for b in branches
    ]
    row["discovered_imports"] = stage_result(
        lambda: {"imports": imports_json(gw._imports_for_strategy(inferred))})
    row["rendered"] = stage_result(lambda: {
        "imports": imports_json(render(inferred)[0]), "expression": render(inferred)[1]})
    source = (gw.equivalent(*funcs, annotate=False, style=style) if kind == "union"
              else gw.fuzz(funcs[0], annotate=False, style=style))
    row["source"] = source
    row["original"] = run_generated(source, expected)
    row["imports_only"] = run_generated(source, expected, extra_imports=extra_imports)
    row["expression_only"] = run_generated(source, expected, expression=intervention)
    row["expression_and_imports"] = run_generated(
        source, expected, expression=intervention, extra_imports=extra_imports)
    print(name, style, row["inferred"]["domain_equal"],
          *(str(row[k].get("domain", {}).get("domain_equal", row[k]["status"]))
            for k in ("original", "imports_only", "expression_only", "expression_and_imports")))
    return row


def main():
    settings.register_profile("boundary_observation", derandomize=True, database=None,
                              max_examples=60, deadline=None, report_multiple_bugs=False)
    settings.load_profile("boundary_observation")
    st.register_type_strategy(fixture.Count512, st.sampled_from(tuple(range(512))))
    st.register_type_strategy(fixture.Count513, st.sampled_from(tuple(range(513))))
    st.register_type_strategy(fixture.ActualEllipsis, st.sampled_from((0, Ellipsis)))
    st.register_type_strategy(fixture.SameName, st.sampled_from((math.sqrt, cmath.sqrt)))
    st.register_type_strategy(fixture.SameObject, st.sampled_from((math.sqrt, math.sqrt)))
    st.register_type_strategy(fixture.DistinctName, st.sampled_from((math.sqrt, math.floor)))
    st.register_type_strategy(External, st.sampled_from(http.HTTPStatus))
    literals = [
        ("cutoff_control", fixture.sample_512, tuple(range(512))),
        ("cutoff", fixture.sample_513, tuple(range(513))),
        ("actual_ellipsis", fixture.actual_ellipsis, (0, Ellipsis)),
    ]
    cases = [(name, (func,), values, "sample", literal_expression(values), ())
             for name, func, values in literals]
    callbacks = [
        ("sample_collision", (fixture.same_name,), (math.sqrt, cmath.sqrt), "sample"),
        ("sample_same", (fixture.same_object,), (math.sqrt, math.sqrt), "sample"),
        ("sample_distinct", (fixture.distinct_name,), (math.sqrt, math.floor), "sample"),
        ("union_collision", (default_math, default_complex), (math.sqrt, cmath.sqrt), "union"),
        ("union_reverse", (default_complex, default_math), (cmath.sqrt, math.sqrt), "union"),
        ("union_same", (default_math, default_same), (math.sqrt,), "union"),
        ("union_distinct", (default_math, default_floor), (math.sqrt, math.floor), "union"),
    ]
    cases += [(name, funcs, values, kind, callback_expression(values),
               ("import math", "import cmath")) for name, funcs, values, kind in callbacks]
    cases += [
        ("external_enum", (external_enum,), tuple(http.HTTPStatus), "sample",
         "st.sampled_from(http.HTTPStatus)", ("import http",)),
        ("local_enum_control", (local_enum,), tuple(Local), "sample",
         "st.sampled_from(ghostwriter_boundary_probe.Local)", ()),
    ]
    rows = [observe(*case[:4], style, *case[4:]) for style in ("pytest", "unittest")
            for case in cases]
    report = {"python": sys.version, "hypothesis_version": hypothesis.__version__,
              "hypothesis_file": hypothesis.__file__, "ghostwriter_file": gw.__file__,
              "rows": rows}
    Path(sys.argv[1]).write_text(json.dumps(report, ensure_ascii=True, indent=2) + "\n",
                                 encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit("Import this fixture as ghostwriter_boundary_probe before calling main.")
