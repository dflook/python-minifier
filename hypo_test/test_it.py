import python_minifier.ast_compat as ast

from datetime import timedelta

from hypothesis import HealthCheck, Verbosity, assume, example, given, note, settings

from python_minifier.ast_annotation import add_parent as add_parent_refs
from python_minifier.ast_compare import compare_ast
from python_minifier.ast_printer import print_ast
from python_minifier.expression_printer import ExpressionPrinter
from python_minifier.ministring import MiniBytes, MiniString
from python_minifier.module_printer import ModulePrinter
from python_minifier.rename.mapper import add_parent
from python_minifier.transforms.constant_folding import FoldConstants

from .expressions import Expression
from .folding import FoldableExpression
from .module import Module, TypeAlias
from .patterns import Pattern
from .literals import QUOTES, every_byte, every_character, hostile_bytes, hostile_text, quote
from .strings import StringExpression


@given(node=Expression())
@settings(report_multiple_bugs=True, deadline=timedelta(seconds=1), max_examples=100, suppress_health_check=[HealthCheck.too_slow])  # verbosity=Verbosity.verbose
def test_expression(node):
    assert isinstance(node, ast.AST)

    note(ast.dump(node))
    printer = ExpressionPrinter()
    code = printer(node)
    note(code)
    compare_ast(node, ast.parse(code, 'test_expression', 'eval'))


@example(node=ast.Module(body=[ast.Pass()], type_ignores=[]))  # Simple passing example
@given(node=Module())
@settings(report_multiple_bugs=True, deadline=timedelta(seconds=1), max_examples=100, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large], verbosity=Verbosity.verbose)
def test_module(node):
    assert isinstance(node, ast.Module)

    note(ast.dump(node))
    printer = ModulePrinter()
    code = printer(node)
    note(code)
    compare_ast(node, ast.parse(code, 'test_module'))


@given(node=Pattern())
@settings(report_multiple_bugs=True, deadline=timedelta(seconds=2), max_examples=100, verbosity=Verbosity.verbose)
def test_pattern(node):

    module = ast.Module(
        body=[ast.Match(
            subject=ast.Constant(value=None),
            cases=[
                ast.match_case(
                    pattern=node,
                    guard=None,
                    body=[ast.Pass()]
                )
            ]
        )],
        type_ignores=[]
    )

    printer = ModulePrinter()
    code = printer(module)
    note(code)
    compare_ast(module, ast.parse(code, 'test_pattern'))


@given(node=FoldableExpression())
@settings(report_multiple_bugs=True, deadline=timedelta(seconds=1), max_examples=100, suppress_health_check=[HealthCheck.too_slow])  # verbosity=Verbosity.verbose
def test_folding(node):
    assert isinstance(node, ast.AST)
    note(print_ast(node))

    add_parent_refs(node)
    add_parent(node)

    constant_folder = FoldConstants()

    # The constant folder asserts the value is correct
    constant_folder(node)


@given(node=TypeAlias())
@settings(report_multiple_bugs=True, deadline=timedelta(seconds=2), max_examples=100, verbosity=Verbosity.verbose)
def test_type_alias(node):

    module = ast.Module(
        body=[node],
        type_ignores=[]
    )

    printer = ModulePrinter()
    code = printer(module)
    note(code)
    compare_ast(module, ast.parse(code, 'test_type_alias'))


@given(node=TypeAlias())
@settings(report_multiple_bugs=True, deadline=timedelta(seconds=2), max_examples=100, verbosity=Verbosity.verbose)
def test_function_type_param(node):

    module = ast.Module(
        body=[ast.FunctionDef(
            name='test',
            args=ast.arguments(
                posonlyargs=[],
                args=[],
                vararg=None,
                kwonlyargs=[],
                kw_defaults=[],
                kwarg=None,
                defaults=[],
            ),
            body=[ast.Pass()],
            type_params=node.type_params,
            decorator_list=[],
            returns=None
        )],
        type_ignores=[]
    )

    printer = ModulePrinter()
    code = printer(module)
    note(code)
    compare_ast(module, ast.parse(code, 'test_function_type_param'))


@given(node=StringExpression())
@settings(report_multiple_bugs=True, deadline=None, max_examples=100, suppress_health_check=[HealthCheck.too_slow])  # verbosity=Verbosity.verbose
def test_string_expression(node):
    assert isinstance(node, ast.Expression)

    note(ast.dump(node))
    printer = ExpressionPrinter()
    code = printer(node)
    note(code)
    compare_ast(node, ast.parse(code, 'test_string_expression', 'eval'))


def ministring_literal(value, quote):
    """The literal MiniString produces for this quote, or None if it cannot represent it"""

    try:
        return quote + str(MiniString(value, quote)) + quote
    except Exception:
        return None


def literal_round_trip(value, quoted):
    """
    A literal must evaluate back to the value it was made from

    MiniString/MiniBytes produce the *body* of a literal for a chosen quote
    style; the caller supplies the quotes. Evaluating the assembled literal is
    the only property that matters - if it does not hold, the minifier has
    produced source that means something different from the input.
    """

    return eval(quoted) == value


@given(value=hostile_text(), q=quote())
@settings(report_multiple_bugs=True, deadline=None, max_examples=500, suppress_health_check=[HealthCheck.too_slow])
def test_ministring(value, q):
    note(repr(value))
    body = str(MiniString(value, q))
    note(repr(body))
    assert literal_round_trip(value, q + body + q)


@given(value=every_character(), q=quote())
@settings(report_multiple_bugs=True, deadline=None, max_examples=500, suppress_health_check=[HealthCheck.too_slow])
def test_ministring_single_character(value, q):
    """Every codepoint on its own, including lone surrogates"""

    note(repr(value))
    body = str(MiniString(value, q))
    assert literal_round_trip(value, q + body + q)


@given(value=hostile_text())
@settings(report_multiple_bugs=True, deadline=None, max_examples=200, suppress_health_check=[HealthCheck.too_slow])
def test_ministring_is_never_worse_than_repr(value):
    """
    The best MiniString over all quote styles must not be longer than repr

    This is what makes MiniString worth using at all, and guards against a change
    that improves one case while regressing the common one.

    Restricted to text that can be encoded. MiniString falls back to safe mode for
    anything that cannot be, deliberately escaping every non-ASCII character so the
    output is pure ASCII - that is longer than repr, which leaves printable
    characters raw, and the trade is the point of safe mode rather than a defect.
    """

    try:
        value.encode('utf-8')
    except UnicodeEncodeError:
        assume(False)

    best = None
    for candidate in QUOTES:
        literal = ministring_literal(value, candidate)
        if literal is not None and eval(literal) == value and (best is None or len(literal) < len(best)):
            best = literal

    note('best=%r repr=%r' % (best, repr(value)))
    assert best is not None
    assert len(best) <= len(repr(value))


@given(value=hostile_bytes(), q=quote())
@settings(report_multiple_bugs=True, deadline=None, max_examples=500, suppress_health_check=[HealthCheck.too_slow])
def test_minibytes(value, q):
    note(repr(value))
    body = str(MiniBytes(value, q))
    note(repr(body))
    assert literal_round_trip(value, 'b' + q + body + q)


@given(value=every_byte(), q=quote())
@settings(report_multiple_bugs=True, deadline=None, max_examples=500, suppress_health_check=[HealthCheck.too_slow])
def test_minibytes_single_byte(value, q):
    """Every byte value on its own"""

    note(repr(value))
    body = str(MiniBytes(value, q))
    assert literal_round_trip(value, 'b' + q + body + q)
