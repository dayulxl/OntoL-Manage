import asyncio

import pytest

from business.ontoL_languages_dsl.core.compiler import Compiler
from business.ontoL_languages_dsl.execute import (
    _dispatchCurrentMethodAsync,
    _apply_chain_methods,
    _parse_chain_tail,
    _parse_method_args,
    _parse_chain_head,
    _py_not,
)
from business.ontoL_languages_dsl.lang_classifier import execute
from business.ontoL_languages_dsl.syntax_validator import validate
from business.ontoL_languages_dsl.utils.parser import parse_conditions


def test_selector_accepts_bare_literals_and_rejects_trailing_text():
    assert parse_conditions("[name=Alice]", strict=True) == [
        {"prop": "name", "op": "=", "value": "Alice"},
    ]

    with pytest.raises(Exception):
        parse_conditions("[age>18] garbage", strict=True)

    assert not validate('$n([age>18] garbage)').ok


def test_selector_and_multi_id_compile_to_the_expected_query():
    selector_builder, _ = _parse_chain_head("$n([name=Alice])")
    assert "n1.name = 'Alice'" in Compiler().compile(selector_builder.ctx)

    id_builder, _ = _parse_chain_head("$n(#101,#102)")
    assert "snowflake_id IN [101, 102]" in Compiler().compile(id_builder.ctx)


def test_create_selector_accepts_documented_syntax():
    builder, _ = _parse_chain_head('$n(<Person>, {"name":"Alice"})')
    assert "CREATE (n1:Person" in Compiler().compile(builder.ctx)

    cypher, params = Compiler().compile_with_params(builder.ctx, copy_version="copy-1")
    assert "copy_version: $p1" in cypher
    assert params == {"p0": "Alice", "p1": "copy-1"}


def test_logic_words_inside_a_string_are_not_split():
    result = asyncio.run(execute('status = "ready and stable"', None, {"status": "ready and stable"}, ""))
    assert result.val is True
    assert validate('status = "ready and stable"').ok is True


def test_unknown_current_node_method_fails_closed():
    result = asyncio.run(execute('$.attr("x").bogus()', None, {"x": "OK"}, ""))
    assert result.val is False
    assert "不支持的方法" in result.msg


def test_not_without_arguments_is_valid_and_works():
    result = asyncio.run(execute('$.not_().has("missing")', None, {"x": "OK"}, ""))
    assert result.val is True
    assert validate('$.not_().has("missing")').ok is True


def test_complex_method_arguments_and_not_conditions_keep_their_semantics():
    assert _parse_method_args('"R_LINK", {"weight": 1, "name": "A"}') == [
        "R_LINK",
        {"weight": 1, "name": "A"},
    ]

    rows = [{"name": "A", "age": 17}, {"name": "B", "age": 21}]
    assert _py_not(rows, parse_conditions("[age>18]", strict=True)) == [rows[0]]


def test_copy_scoped_compilation_uses_clone_or_source_id():
    builder, _ = _parse_chain_head("$n(#101).next_n('R_LINK')")
    builder = _apply_chain_methods(builder, _parse_chain_tail("$n(#101).next_n('R_LINK')", "node"))
    cypher, params = Compiler().compile_with_params(builder.ctx, copy_version="copy-1")

    assert "n1.copy_version = $p0" in cypher
    assert "n2.copy_version = $p1" in cypher
    assert "n1.source_id" in cypher
    assert params == {"p0": "copy-1", "p1": "copy-1"}


def test_set_uses_selected_object_identity(monkeypatch):
    calls = []

    async def fake_update(node_sf, props):
        calls.append((node_sf, props))

    import business.reasoning.forward_reason.graph_ops as graph_ops

    monkeypatch.setattr(graph_ops, "update_node_props", fake_update)
    value, _ = asyncio.run(
        _dispatchCurrentMethodAsync(
            "set",
            ["status", "done"],
            {"_dsl_node_id": 123, "name": "target"},
            {},
        )
    )

    assert value["status"] == "done"
    assert calls == [(123, {"status": "done"})]
