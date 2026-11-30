from pathlib import Path


SOURCE = (
    Path(__file__).resolve().parents[1]
    / "webAPP"
    / "templates"
    / "js"
    / "domain_model.js"
)
GRAPH_SOURCE = (
    Path(__file__).resolve().parents[1]
    / "webAPP"
    / "templates"
    / "js"
    / "domain_model_graph.js"
)
PAGE_ROUTE_SOURCE = (
    Path(__file__).resolve().parents[1]
    / "gateway"
    / "routes"
    / "page_routes.py"
)


def _function_source(name: str, next_name: str) -> str:
    source = SOURCE.read_text(encoding="utf-8")
    return source[source.index(name):source.index(next_name)]


def test_feature_ontology_stays_out_of_the_left_asset_tree():
    section = _function_source("function buildAssetTree", "async function apiGet")

    assert "return JSON.parse(JSON.stringify(domainTree || []));" in section
    assert "featureItems" not in section.split("{")[1]


def test_canvas_feature_node_opens_inspector_detail_without_changing_tree_url_state():
    section = _function_source("function focusFeatureAsset", "function updateSelectedAssetEditButton")

    assert "window.openDomainInspector" in section
    assert "_loadFeatureDetail(featureId, { allowUnselected: true })" in section
    assert "writeDomainModelUrlState" not in section


def test_feature_detail_uses_delegated_edit_action_not_inline_javascript():
    detail = _function_source("function renderFeatureDetail", "function loadFeatureOntos")

    assert "data-feature-edit-id" in detail
    assert "onclick=\"openFeatureFields" not in detail
    assert "event.target.closest('[data-feature-edit-id]')" in detail


def test_feature_detail_can_delete_and_refresh_after_cascade():
    detail = _function_source("function renderFeatureDetail", "function loadFeatureOntos")
    deletion = _function_source("async function deleteFeature", "function showCreateFeatureAttrForm")

    assert 'data-delete-feature-id=' in detail
    assert "event.target.closest('[data-delete-feature-id]')" in SOURCE.read_text(encoding="utf-8")
    assert "全部下游本体及各级字段" in deletion
    assert "await refreshAfterChange()" in deletion
    assert "refreshPublishedGraph()" in deletion


def test_feature_save_is_batched_and_delete_buttons_do_not_embed_field_names_in_js():
    source = SOURCE.read_text(encoding="utf-8")

    assert "encodeURIComponent(featureId) + '/save'" in source
    assert "body.custom_fields = customFields" in source
    assert 'data-popup-delete-field=' in source
    assert 'data-delete-feature-attr=' in source
    assert 'onclick="removeFeatureFieldPopup' not in source
    assert 'onclick="deleteFeatureAttr' not in source


def test_entity_parent_relation_type_is_persisted_and_rendered():
    domain_source = SOURCE.read_text(encoding="utf-8")
    graph_source = GRAPH_SOURCE.read_text(encoding="utf-8")

    assert "domain_parent_relation_type:$('#f-parent-relation-type').val()" in domain_source
    assert "data.domain_parent_relation_type = $('#f-parent-relation-type').val()" in domain_source
    assert "record.domain_parent_relation_type || 'R_SUBCLASS_OF'" not in graph_source
    assert "缺少或包含非法的父级关系类型" in graph_source
    assert "isContainment ? '包含' : '继承'" in graph_source
    assert "isContainment ? 'entity:' + record.domain_parent_id : id" in graph_source
    assert "isContainment ? id : 'entity:' + record.domain_parent_id" in graph_source


def test_move_entity_requires_an_explicit_parent_relation_type():
    section = _function_source("async function moveModel", "function showToast")

    assert 'id="moveModelRelationType"' in section
    assert "请选择父级关系" in section
    assert "domain_parent_relation_type:relationType" in section
    assert "domain_parent_relation_type:'R_CONTAINS'" not in section


def test_domain_model_page_initial_tree_includes_parent_relation_type():
    source = PAGE_ROUTE_SOURCE.read_text(encoding="utf-8")
    start = source.index("async def domain_model_page")
    end = source.index("\n@router", start)
    page_route = source[start:end]

    assert "domain_parent_relation_type" in page_route


def test_preset_field_editor_is_selected_from_template_metadata():
    source = SOURCE.read_text(encoding="utf-8")

    assert "var PRESET_FIELD_EDITORS" in source
    assert "PRESET_FIELD_EDITORS[field.attr_format]" in source
    assert "dynamic_source: openJsonObjectPresetEditor" in source
    assert "db_dynamic_source" not in source
