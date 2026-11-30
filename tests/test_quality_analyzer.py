from business.quality import analyzer


def test_model_attribute_coverage_prefers_child_field_code(monkeypatch):
    models = [
        {"id": "M_ROOT", "name": "根模型", "ontol_parent_id": "", "ontol_data_type": "M0", "is_system": "1"},
        {"id": "M_CHILD", "name": "子模型", "ontol_parent_id": "M_ROOT", "ontol_data_type": "M1", "is_system": "1"},
    ]
    attrs = [
        {"id": "ROOT_SHARED", "ontol_model_id": "M_ROOT", "code": "shared", "attr_is_system": "1"},
        {"id": "ROOT_BASE", "ontol_model_id": "M_ROOT", "code": "base", "attr_is_system": "1"},
        {"id": "CHILD_SHARED", "ontol_model_id": "M_CHILD", "code": "shared", "attr_is_system": "0"},
    ]

    def fake_query(sql, params=()):
        if "FROM ontol_model WHERE" in sql:
            return models
        if "FROM ontol_model_attr" in sql:
            return attrs
        raise AssertionError(sql)

    monkeypatch.setattr(analyzer, "_q", fake_query)

    child = next(row for row in analyzer._model_attribute_coverage() if row["id"] == "M_CHILD")

    assert child["direct_attr_count"] == 1
    assert child["inherited_attr_count"] == 1
    assert child["effective_attr_count"] == 2


def test_coverage_handles_an_empty_model_table(monkeypatch):
    monkeypatch.setattr(
        analyzer,
        "_q1",
        lambda sql, params=(): {"entity_count": None, "relation_count": None, "system_count": None, "total": 0},
    )
    monkeypatch.setattr(analyzer, "_model_attribute_coverage", lambda: [])

    score = analyzer._coverage()

    assert score.score == 0
    assert score.status == "bad"
    assert score.issue_count == 4
