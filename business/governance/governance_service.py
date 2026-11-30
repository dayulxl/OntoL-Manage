"""本体发布、质量门禁、受控规则和推理证据的业务服务。

发布快照只包含可安全展示的配置。规则不是可执行脚本，而是有限白名单中
的声明式质量检查；发布必须持有与不可变快照绑定的通过证书。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import sqlite3
from typing import Any

from business.tool.dateUtils import DateUtils
from business.tool.uuid_gen import new_id
from common.exceptions.base import AppException
from config.settings import get_db_path

_GATE_ENGINE_VERSION = "governance-gate-v2"
_RULE_DEFINITION_KEYS = {"subject", "rationale", "severity", "checks", "tags"}
_RULE_CHECKS = {"model_codes_unique", "attribute_codes_unique", "every_model_has_attributes"}
_SECRET_KEY_PARTS = ("apikey", "api_key", "token", "secret", "password", "authorization", "credential", "cookie", "privatekey")
_SECRET_VALUE_RE = re.compile(
    r"(?i)("
    r"bearer\s+\S+|"
    r"basic\s+[a-z0-9+/=_-]+|"
    r"(?:api[_-]?key|access[_-]?token|client[_-]?secret|password|token)\s*[=:]\s*[^\s,&;]+|"
    r"://[^\s/@]*:[^\s@]+@|"
    r"[?&](?:api[_-]?key|access[_-]?token|client[_-]?secret|password|token)=[^\s&#]+"
    r")"
)
_SNAPSHOT_TABLES = (
    ("models", "ontol_model", "delete_flag='0'", "id"),
    ("attributes", "ontol_model_attr", "delete_flag='0'", "ontol_model_id, id"),
    ("domain_models", "ontol_domain_model", "delete_flag='0'", "id"),
    ("domain_attributes", "ontol_domain_attr", "delete_flag='0'", "domain_model_id, id"),
    ("feature_models", "ontol_feature_model", "delete_flag='0'", "id"),
    ("feature_attributes", "ontol_feature_attr", "delete_flag='0'", "feature_model_id, id"),
    ("semantic_mapping_types", "ontol_semantic_mapping_type", "delete_flag='0'", "id"),
    ("semantic_mappings", "ontol_semantic_mapping", "delete_flag='0'", "id"),
    ("scene_semantic_relations", "ontol_scene_semantic_relation", "delete_flag='0'", "id"),
    ("dictionary_types", "ontol_dictionary_type", "delete_flag='0'", "id"),
    ("scene_dictionaries", "ontol_scene_dictionary", "delete_flag='0'", "id"),
    ("scene_dictionary_relations", "ontol_scene_dictionary_relation", "delete_flag='0'", "id"),
    ("scenes", "ontol_model_scene", "delete_flag='0'", "id"),
    ("scene_nodes", "ontol_scene_node", "delete_flag='0'", "scene_id, node_id"),
    ("scene_reasoning_rules", "ontol_scene_reasoning_rule", "delete_flag='0'", "scene_id, rule_name"),
    ("pipeline_tasks", "ontol_task", "delete_flag='0'", "id"),
    # status=0 is the normal persisted state for a new flow, not a deletion flag.
    ("pipeline_flows", "ontol_task_flow", "1=1", "id"),
    ("pipeline_nodes", "ontol_task_nodes", "is_active=1", "id"),
    ("pipeline_edges", "ontol_task_edges", "1=1", "id"),
    ("pipeline_node_configs", "ontol_task_node_config", "delete_flag='0'", "id"),
)
_REFERENCE_KEYS = {
    "model_id", "ontol_model_id", "domain_model_id", "ontol_domain_model_id",
    "feature_model_id", "field_id", "attribute_id", "attr_id", "source_model_id", "target_model_id",
}
_REFERENCE_CODE_KEYS = {
    "model_code", "ontol_model_code", "domain_model_code", "feature_model_code",
    "attribute_code", "attr_code", "field_code", "source_model_code", "target_model_code",
}


class GovernanceError(AppException):
    """治理操作的可预期业务错误（门禁不通过、状态不允许、规则不合法等）。"""

    status_code = 409
    error_code = "GOVERNANCE_ERROR"


class GovernanceNotFoundError(GovernanceError):
    """治理目标不存在；路由据此转换为 404。"""

    status_code = 404
    error_code = "GOVERNANCE_NOT_FOUND"


def _connect() -> sqlite3.Connection:
    """治理表的事务连接。

    SQLiteDriver 的同步调用逐次打开连接，不能承载版本和证据序号的原子分配；
    此处维持短生命周期专属事务连接，直到驱动提供绑定会话接口。
    """
    conn = sqlite3.connect(str(get_db_path()), timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def _checksum(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _rows(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> list[dict]:
    return [dict(row) for row in conn.execute(sql, params).fetchall()]


def _is_secret_key(key: str) -> bool:
    compact = re.sub(r"[^a-z0-9]", "", key.lower())
    return any(part.replace("_", "") in compact for part in _SECRET_KEY_PARTS)


def _safe_text(value: str, limit: int = 2000) -> str:
    return _SECRET_VALUE_RE.sub("[redacted]", value)[:limit]


def _safe_evidence(value: Any, *, depth: int = 0) -> Any:
    if depth > 6:
        return "[truncated-depth]"
    if isinstance(value, dict):
        return {str(key): "[redacted]" if _is_secret_key(str(key)) else _safe_evidence(item, depth=depth + 1)
                for key, item in list(value.items())[:100]}
    if isinstance(value, (list, tuple)):
        return [_safe_evidence(item, depth=depth + 1) for item in value[:100]]
    if isinstance(value, str):
        return _safe_text(value)
    if value is None or isinstance(value, (int, float, bool)):
        return value
    return _safe_text(str(value))


# 结构化 JSON 文本列：必须按对象递归脱敏后再序列化。
# 若按普通文本走 _safe_text 截断，超长 JSON 会被截成非法内容，规则门禁解析时直接报错。
_JSON_TEXT_KEYS = {"config_data", "node_data", "edge_data", "config_extra",
                   "definition_json", "test_cases_json", "test_report_json"}


def _safe_snapshot_value(key: str, value: Any) -> Any:
    """脱敏单个快照列值：机密字段只留摘要，结构化 JSON 列保持可解析。"""
    if _is_secret_key(key) or key in {"db_dynamic_source", "llm_key", "password"}:
        return {"redacted": True, "sha256": _checksum(str(value))}
    if key in _JSON_TEXT_KEYS and isinstance(value, str):
        try:
            return _canonical_json(_safe_evidence(json.loads(value)))
        except json.JSONDecodeError:
            return {"redacted": True, "sha256": _checksum(value), "reason": "unparseable_json"}
    return _safe_evidence(value)


def _snapshot(conn: sqlite3.Connection) -> dict[str, Any]:
    snapshot: dict[str, Any] = {"scope_version": 2, "scope": "ontology, semantic, scene and active pipeline semantic configuration"}
    for name, table, predicate, order in _SNAPSHOT_TABLES:
        snapshot[name] = [{key: _safe_snapshot_value(key, value) for key, value in row.items()}
                          for row in _rows(conn, f"SELECT * FROM {table} WHERE {predicate} ORDER BY {order}")]
    snapshot["governance_rules"] = [{key: _safe_snapshot_value(key, value) for key, value in row.items()}
                                    for row in _rows(conn, "SELECT * FROM ontol_governance_rule WHERE status='PUBLISHED' ORDER BY rule_key, version")]
    return snapshot


def _release_summary(row: dict, *, include_snapshot: bool = False) -> dict:
    result = dict(row)
    if include_snapshot:
        result["snapshot"] = _verified_snapshot(row)
    result.pop("snapshot_json", None)
    result.pop("gate_report_json", None)
    return result


def _verified_snapshot(row: sqlite3.Row | dict) -> dict[str, Any]:
    snapshot = json.loads(row["snapshot_json"])
    if _checksum(snapshot) != row["snapshot_sha256"]:
        raise GovernanceError("发布快照校验失败，已拒绝使用该基线")
    return snapshot


def create_release(name: str, description: str, actor: str) -> dict:
    now = DateUtils.now()
    conn = _connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        version = conn.execute("SELECT COALESCE(MAX(version), 0) + 1 AS version FROM ontol_ontology_release").fetchone()["version"]
        snapshot = _snapshot(conn)
        row = {"id": new_id(), "version": version, "name": name.strip(), "description": description.strip(), "status": "DRAFT",
               "snapshot_json": _canonical_json(snapshot), "snapshot_sha256": _checksum(snapshot), "created_at": now, "created_by": actor}
        conn.execute("""INSERT INTO ontol_ontology_release
            (id,version,name,description,status,snapshot_json,snapshot_sha256,created_at,created_by)
            VALUES (:id,:version,:name,:description,:status,:snapshot_json,:snapshot_sha256,:created_at,:created_by)""", row)
        conn.commit()
        return _release_summary(row)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def list_releases(limit: int = 100) -> list[dict]:
    conn = _connect()
    try:
        return [_release_summary(row) for row in _rows(conn, "SELECT * FROM ontol_ontology_release ORDER BY version DESC LIMIT ?", (limit,))]
    finally:
        conn.close()


def get_release(release_id: str) -> dict:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM ontol_ontology_release WHERE id=?", (release_id,)).fetchone()
        if not row:
            raise GovernanceNotFoundError("发布版本不存在")
        return _release_summary(dict(row), include_snapshot=True)
    finally:
        conn.close()


def transition_release(release_id: str, target: str, actor: str) -> dict:
    if target.upper() == "PUBLISHED":
        raise GovernanceError("发布必须经质量门禁，请使用 publish_release")
    transitions = {"APPROVED": "DRAFT", "DEPRECATED": "PUBLISHED"}
    target = target.upper()
    if target not in transitions:
        raise GovernanceError("不支持的发布状态")
    now = DateUtils.now()
    conn = _connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM ontol_ontology_release WHERE id=?", (release_id,)).fetchone()
        if not row:
            raise GovernanceNotFoundError("发布版本不存在")
        if row["status"] != transitions[target]:
            raise GovernanceError(f"当前状态 {row['status']} 不能转换为 {target}")
        if target == "APPROVED":
            conn.execute("UPDATE ontol_ontology_release SET status='APPROVED', approved_at=?, approved_by=? WHERE id=?", (now, actor, release_id))
        else:
            conn.execute("UPDATE ontol_ontology_release SET status='DEPRECATED', deprecated_at=?, deprecated_by=? WHERE id=?", (now, actor, release_id))
        conn.commit()
        return _release_summary(dict(conn.execute("SELECT * FROM ontol_ontology_release WHERE id=?", (release_id,)).fetchone()))
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _metadata_gate(snapshot: dict) -> dict:
    models, attrs = snapshot.get("models", []), snapshot.get("attributes", [])
    errors: list[dict] = []
    warnings: list[dict] = []
    model_codes: dict[str, int] = {}
    attrs_by_model: dict[str, int] = {}
    seen_attrs: set[tuple[str, str]] = set()
    for model in models:
        code = str(model.get("code", ""))
        model_codes[code] = model_codes.get(code, 0) + 1
    for code, count in model_codes.items():
        if not code or count > 1:
            errors.append({"code": "duplicate_model_code", "message": f"模型编码 {code or '(空)'} 重复 {count} 次"})
    for attr in attrs:
        key = (str(attr.get("ontol_model_id", "")), str(attr.get("code", "")))
        if not key[1] or key in seen_attrs:
            errors.append({"code": "duplicate_attribute_code", "model_id": key[0], "message": f"模型内字段编码 {key[1] or '(空)'} 重复"})
        seen_attrs.add(key)
        attrs_by_model[key[0]] = attrs_by_model.get(key[0], 0) + 1
    for model in models:
        if not attrs_by_model.get(str(model.get("id", ""))):
            warnings.append({"code": "model_without_attributes", "model_id": model.get("id", ""), "message": f"模型 {model.get('code', '')} 尚未定义字段"})
    return {"status": "passed" if not errors else "blocked", "errors": errors, "warnings": warnings, "scope": "release snapshot metadata"}


def model_quality_gate() -> dict:
    conn = _connect()
    try:
        return _metadata_gate(_snapshot(conn))
    finally:
        conn.close()


async def _graph_quality_gate(snapshot: dict, batch_size: int = 500, max_nodes: int = 10000) -> dict:
    """分页扫描全部原始图节点，校验本体映射与必填字段。

    图访问走 infrastructure 图能力，业务层不直接持有驱动；分页键是业务主键
    snowflake_id，不使用 Memgraph 原生 id(n)。
    """
    from infrastructure.graph.ontology_graph_repo import scan_raw_nodes_batch

    models, attrs = snapshot.get("models", []), snapshot.get("attributes", [])
    model_by_key = {str(model.get(key, "")): model for model in models for key in ("id", "code", "ontol_model_type") if model.get(key)}
    attrs_by_model: dict[str, list[dict]] = {}
    for attr in attrs:
        attrs_by_model.setdefault(str(attr.get("ontol_model_id", "")), []).append(attr)
    errors: list[dict] = []
    checked, last_id = 0, -1
    digest = hashlib.sha256()
    while True:
        # 每批按 snowflake_id 升序取，上一批最大 ID 作为下一批游标
        rows = await scan_raw_nodes_batch(last_id, batch_size)
        if not rows:
            break
        for row in rows:
            checked += 1
            if checked > max_nodes:
                errors.append({"code": "graph_scope_exceeds_limit", "message": f"原始图节点超过完整校验上限 {max_nodes}"})
                return {"status": "blocked", "scope": "all raw graph nodes", "checked": checked - 1, "errors": errors, "warnings": [], "fingerprint": digest.hexdigest()}
            node_id, props = row["snowflake_id"], row.get("props") or {}
            digest.update(_canonical_json({"id": node_id, "props": props}).encode("utf-8"))
            last_id = node_id
            model = model_by_key.get(str(props.get("ont_type", "")))
            if not model:
                errors.append({"code": "unmapped_ont_type", "node_id": node_id, "message": f"节点 ont_type={props.get('ont_type', '')!r} 未映射到发布本体模型"})
                continue
            for attr in attrs_by_model.get(str(model["id"]), []):
                if attr.get("attr_required") == "1":
                    value = props.get(attr.get("code", ""))
                    if value is None or (isinstance(value, str) and not value.strip()):
                        errors.append({"code": "missing_required_property", "node_id": node_id, "model_id": model["id"], "field": attr.get("code", ""), "message": f"节点缺少必填字段 {attr.get('code', '')}"})
        if len(rows) < batch_size:
            break
    return {"status": "passed" if not errors else "blocked", "scope": "all raw graph nodes", "checked": checked, "errors": errors[:500], "warnings": [], "fingerprint": digest.hexdigest()}


async def graph_quality_gate_for_snapshot(snapshot: dict) -> dict:
    try:
        return await asyncio.wait_for(_graph_quality_gate(snapshot), timeout=30)
    except Exception as exc:
        return {"status": "blocked", "scope": "all raw graph nodes", "checked": None, "errors": [{"code": "graph_unavailable", "message": "图数据库不可用，不能认证发布质量"}], "warnings": [], "detail": type(exc).__name__, "fingerprint": ""}


async def graph_quality_gate() -> dict:
    conn = _connect()
    try:
        snapshot = _snapshot(conn)
    finally:
        conn.close()
    return await graph_quality_gate_for_snapshot(snapshot)


def _validate_rule_payload(definition: dict, test_cases: list) -> None:
    if not isinstance(definition, dict) or not definition or not set(definition).issubset(_RULE_DEFINITION_KEYS):
        raise GovernanceError("规则定义只能包含 subject、rationale、severity、checks、tags")
    checks = definition.get("checks")
    if not isinstance(checks, list) or not checks or len(checks) > len(_RULE_CHECKS) or any(not isinstance(check, str) or check not in _RULE_CHECKS for check in checks):
        raise GovernanceError(f"checks 只能使用 {sorted(_RULE_CHECKS)}")
    if not isinstance(test_cases, list) or not test_cases or len(test_cases) > 50:
        raise GovernanceError("测试夹具必须是 1-50 条列表")
    for item in test_cases:
        if not isinstance(item, dict) or set(item) != {"name", "input", "expected"} or not isinstance(item["name"], str) or not isinstance(item["input"], dict) or set(item["input"]) - {"snapshot"} or item["expected"] not in {"pass", "fail"}:
            raise GovernanceError("测试夹具仅允许 name、input.snapshot、expected(pass/fail)")
        fixture = item["input"].get("snapshot")
        if fixture is not None:
            if not isinstance(fixture, dict) or set(fixture) - {name for name, *_ in _SNAPSHOT_TABLES}:
                raise GovernanceError("测试快照只能包含已登记的治理快照范围")
            if any(not isinstance(rows, list) or len(rows) > 1000 for rows in fixture.values()):
                raise GovernanceError("测试快照中的每类记录必须是最多 1000 条的列表")
            if any(not isinstance(row, dict) for rows in fixture.values() for row in rows):
                raise GovernanceError("测试快照记录必须是对象")
    if len(_canonical_json({"definition": definition, "test_cases": test_cases}).encode("utf-8")) > 30000:
        raise GovernanceError("规则元数据不能超过 30KB")


def _evaluate_rule(definition: dict, snapshot: dict) -> list[dict]:
    metadata = _metadata_gate(snapshot)
    issues: list[dict] = []
    for check in definition["checks"]:
        if check == "model_codes_unique":
            issues.extend(item for item in metadata["errors"] if item["code"] == "duplicate_model_code")
        elif check == "attribute_codes_unique":
            issues.extend(item for item in metadata["errors"] if item["code"] == "duplicate_attribute_code")
        elif check == "every_model_has_attributes":
            issues.extend({**item, "code": "model_without_attributes"} for item in metadata["warnings"] if item["code"] == "model_without_attributes")
    return issues


def create_rule(rule_key: str, name: str, description: str, definition: dict, test_cases: list, actor: str) -> dict:
    _validate_rule_payload(definition, test_cases)
    key = rule_key.strip()
    if not key or len(key) > 80:
        raise GovernanceError("rule_key 长度必须为 1-80")
    now = DateUtils.now()
    conn = _connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        version = conn.execute("SELECT COALESCE(MAX(version),0)+1 FROM ontol_governance_rule WHERE rule_key=?", (key,)).fetchone()[0]
        payload = {"definition": definition, "test_cases": test_cases}
        row = {"id": new_id(), "rule_key": key, "version": version, "name": name.strip(), "description": description.strip(), "category": "DECLARATIVE", "status": "DRAFT", "definition_json": _canonical_json(definition), "test_cases_json": _canonical_json(test_cases), "checksum": _checksum(payload), "created_at": now, "created_by": actor}
        conn.execute("""INSERT INTO ontol_governance_rule
            (id,rule_key,version,name,description,category,status,definition_json,test_cases_json,checksum,created_at,created_by)
            VALUES (:id,:rule_key,:version,:name,:description,:category,:status,:definition_json,:test_cases_json,:checksum,:created_at,:created_by)""", row)
        conn.commit()
        return _rule_view(row)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _rule_view(row: dict) -> dict:
    result = dict(row)
    result["definition"] = json.loads(result.pop("definition_json"))
    result["test_cases"] = json.loads(result.pop("test_cases_json"))
    result.pop("test_report_json", None)
    return result


def list_rules(limit: int = 100) -> list[dict]:
    conn = _connect()
    try:
        return [_rule_view(row) for row in _rows(conn, "SELECT * FROM ontol_governance_rule ORDER BY rule_key, version DESC LIMIT ?", (limit,))]
    finally:
        conn.close()


def test_rule(rule_id: str) -> dict:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM ontol_governance_rule WHERE id=?", (rule_id,)).fetchone()
        if not row:
            raise GovernanceNotFoundError("规则版本不存在")
        rule = _rule_view(dict(row))
        _validate_rule_payload(rule["definition"], rule["test_cases"])
        current = _snapshot(conn)
        cases = []
        for item in rule["test_cases"]:
            # 夹具写 snapshot: null 表示"用当前快照"，必须判空后再取，
            # 否则 None 会一路传到 _metadata_gate 抛 AttributeError。
            fixture = item["input"].get("snapshot")
            snapshot = fixture if isinstance(fixture, dict) else current
            actual = "pass" if not _evaluate_rule(rule["definition"], snapshot) else "fail"
            cases.append({"name": item["name"], "expected": item["expected"], "actual": actual, "status": "passed" if actual == item["expected"] else "failed"})
        passed = all(case["status"] == "passed" for case in cases)
        report = {"engine": _GATE_ENGINE_VERSION, "cases": cases}
        conn.execute("UPDATE ontol_governance_rule SET test_status=?, test_checksum=?, tested_at=?, test_engine_version=?, test_report_json=? WHERE id=?", ("PASSED" if passed else "FAILED", rule["checksum"], DateUtils.now(), _GATE_ENGINE_VERSION, _canonical_json(report), rule_id))
        return {"rule_id": rule_id, "status": "passed" if passed else "blocked", "executed": True, "message": "已执行声明式测试夹具", "cases": cases}
    finally:
        conn.close()


def transition_rule(rule_id: str, target: str, actor: str) -> dict:
    transitions = {"APPROVED": "DRAFT", "PUBLISHED": "APPROVED"}
    target = target.upper()
    if target not in transitions:
        raise GovernanceError("不支持的规则状态")
    now = DateUtils.now()
    conn = _connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM ontol_governance_rule WHERE id=?", (rule_id,)).fetchone()
        if not row:
            raise GovernanceNotFoundError("规则版本不存在")
        row = dict(row)
        if row["status"] != transitions[target]:
            raise GovernanceError(f"当前状态 {row['status']} 不能转换为 {target}")
        if target == "PUBLISHED":
            if row.get("test_status") != "PASSED" or row.get("test_checksum") != row["checksum"] or row.get("test_engine_version") != _GATE_ENGINE_VERSION:
                raise GovernanceError("规则必须在当前内容下通过测试后才能发布")
            conn.execute("UPDATE ontol_governance_rule SET status='DEPRECATED' WHERE rule_key=? AND status='PUBLISHED'", (row["rule_key"],))
            conn.execute("UPDATE ontol_governance_rule SET status='PUBLISHED', published_at=?, published_by=? WHERE id=?", (now, actor, rule_id))
        else:
            conn.execute("UPDATE ontol_governance_rule SET status='APPROVED', approved_at=?, approved_by=? WHERE id=?", (now, actor, rule_id))
        conn.commit()
        return _rule_view(dict(conn.execute("SELECT * FROM ontol_governance_rule WHERE id=?", (rule_id,)).fetchone()))
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _read_snapshot_rule_definition(row: dict) -> dict | None:
    """读取快照内已发布规则的定义；不可解析时返回 None，由门禁判定为阻断。"""
    raw = row.get("definition_json")
    if not isinstance(raw, str):
        return None
    try:
        definition = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return definition if isinstance(definition, dict) else None


def _rule_quality_gate(snapshot: dict) -> dict:
    """在发布快照上执行全部已发布的声明式规则。"""
    errors: list[dict] = []
    for row in snapshot.get("governance_rules", []):
        definition = _read_snapshot_rule_definition(row)
        if definition is None:
            errors.append({"code": "governance_rule_unreadable", "rule_key": row.get("rule_key", ""),
                           "message": "已发布规则定义在快照中不可解析，不能认证发布质量"})
            continue
        for issue in _evaluate_rule(definition, snapshot):
            errors.append({"code": "governance_rule_failed", "rule_key": row.get("rule_key", ""), "message": issue["message"]})
    return {"status": "passed" if not errors else "blocked", "errors": errors[:500], "warnings": [], "scope": "published declarative governance rules"}


async def evaluate_release_quality(release_id: str | None = None) -> dict:
    conn = _connect()
    try:
        if release_id:
            row = conn.execute("SELECT * FROM ontol_ontology_release WHERE id=?", (release_id,)).fetchone()
            if not row:
                raise GovernanceNotFoundError("发布版本不存在")
            snapshot, snapshot_sha256 = _verified_snapshot(row), row["snapshot_sha256"]
        else:
            snapshot = _snapshot(conn)
            snapshot_sha256 = _checksum(snapshot)
    finally:
        conn.close()
    metadata, rules = _metadata_gate(snapshot), _rule_quality_gate(snapshot)
    graph = await graph_quality_gate_for_snapshot(snapshot)
    errors = metadata["errors"] + rules["errors"] + graph["errors"]
    return {"status": "passed" if not errors else "blocked", "snapshot_sha256": snapshot_sha256, "rules_sha256": _checksum(snapshot.get("governance_rules", [])), "metadata": metadata, "rules": rules, "graph": graph, "engine_version": _GATE_ENGINE_VERSION}


async def publish_release(release_id: str, actor: str) -> dict:
    gate = await evaluate_release_quality(release_id)
    report = {key: gate[key] for key in ("status", "metadata", "rules", "graph", "engine_version")}
    conn = _connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM ontol_ontology_release WHERE id=?", (release_id,)).fetchone()
        if not row:
            raise GovernanceNotFoundError("发布版本不存在")
        if row["status"] != "APPROVED":
            raise GovernanceError(f"当前状态 {row['status']} 不能发布")
        conn.execute("UPDATE ontol_ontology_release SET gate_status=?, gate_snapshot_sha256=?, gate_rules_sha256=?, gate_graph_fingerprint=?, gate_checked_at=?, gate_engine_version=?, gate_report_json=? WHERE id=?", ("PASSED" if gate["status"] == "passed" else "BLOCKED", gate["snapshot_sha256"], gate["rules_sha256"], gate["graph"].get("fingerprint", ""), DateUtils.now(), _GATE_ENGINE_VERSION, _canonical_json(_safe_evidence(report)), release_id))
        if gate["status"] != "passed":
            conn.commit()
            raise GovernanceError("质量门禁未通过，不能发布")
        # The graph database cannot provide a lockable native revision. Re-scan at
        # the publication boundary and reject any changed or newly-invalid state.
        current_graph = await graph_quality_gate_for_snapshot(_verified_snapshot(row))
        if current_graph["status"] != "passed" or current_graph.get("fingerprint") != gate["graph"].get("fingerprint"):
            report["publication_boundary_graph"] = current_graph
            conn.execute("UPDATE ontol_ontology_release SET gate_status='BLOCKED', gate_checked_at=?, gate_report_json=? WHERE id=?", (DateUtils.now(), _canonical_json(_safe_evidence(report)), release_id))
            conn.commit()
            raise GovernanceError("图数据在发布边界发生变化或当前校验失败，请重新执行门禁")
        row = dict(conn.execute("SELECT * FROM ontol_ontology_release WHERE id=?", (release_id,)).fetchone())
        if row["gate_snapshot_sha256"] != row["snapshot_sha256"] or row["gate_rules_sha256"] != gate["rules_sha256"]:
            raise GovernanceError("质量门禁证书与发布快照不一致")
        now = DateUtils.now()
        conn.execute("UPDATE ontol_ontology_release SET status='DEPRECATED', deprecated_at=?, deprecated_by=? WHERE status='PUBLISHED'", (now, actor))
        conn.execute("UPDATE ontol_ontology_release SET status='PUBLISHED', published_at=?, published_by=? WHERE id=?", (now, actor, release_id))
        conn.commit()
        return _release_summary(dict(conn.execute("SELECT * FROM ontol_ontology_release WHERE id=?", (release_id,)).fetchone()))
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _diff_rows(baseline: list[dict], current: list[dict], label: str) -> list[dict]:
    before = {str(row["id"]): row for row in baseline if row.get("id") is not None}
    after = {str(row["id"]): row for row in current if row.get("id") is not None}
    ignored = {"create_time", "update_time", "create_user", "update_user", "create_id", "update_id"}
    changes: list[dict] = []
    for row_id in sorted(after.keys() - before.keys()):
        changes.append({"kind": "added", "entity": label, "id": row_id, "code": after[row_id].get("code", "")})
    for row_id in sorted(before.keys() - after.keys()):
        changes.append({"kind": "removed", "entity": label, "id": row_id, "code": before[row_id].get("code", "")})
    for row_id in sorted(before.keys() & after.keys()):
        fields = [key for key in sorted(set(before[row_id]) | set(after[row_id])) if key not in ignored and before[row_id].get(key) != after[row_id].get(key)]
        if fields:
            change = {"kind": "modified", "entity": label, "id": row_id, "code": after[row_id].get("code", ""), "changed_fields": fields}
            # References can temporarily retain a renamed code; report both values.
            if "code" in fields and before[row_id].get("code"):
                change["previous_code"] = before[row_id]["code"]
            changes.append(change)
    return changes


def _known_references(value: Any, tokens: set[str], path: str = "$") -> list[dict]:
    hits: list[dict] = []
    if isinstance(value, dict):
        for key, item in value.items():
            child = f"{path}.{key}"
            if key in (_REFERENCE_KEYS | _REFERENCE_CODE_KEYS) and str(item) in tokens:
                hits.append({"path": child, "value": str(item)})
            if isinstance(item, (dict, list)):
                hits.extend(_known_references(item, tokens, child))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            hits.extend(_known_references(item, tokens, f"{path}[{index}]"))
    return hits


def get_impact_report(limit: int = 100, cursor: int = 0) -> dict:
    conn = _connect()
    try:
        baseline = conn.execute("SELECT * FROM ontol_ontology_release WHERE status='PUBLISHED' ORDER BY version DESC LIMIT 1").fetchone()
        if not baseline:
            return {"status": "baseline_unavailable", "warning": "尚无已发布本体版本，无法判断变更影响", "changes": [], "affected_assets": [], "next_cursor": None}
        source, current = _verified_snapshot(baseline), _snapshot(conn)
        changes: list[dict] = []
        for key in ("models", "attributes", "domain_models", "domain_attributes", "feature_models", "feature_attributes"):
            changes.extend(_diff_rows(source.get(key, []), current.get(key, []), key.rstrip("s")))
        changes.sort(key=lambda item: (item["entity"], item["id"], item["kind"]))
        tokens = {str(item.get(field, "")) for item in changes for field in ("id", "code", "previous_code") if item.get(field)}
        affected: list[dict] = []
        scanned = {"semantic_mappings": 0, "pipeline_nodes": 0, "pipeline_node_configs": 0}
        for table, payload_col, asset_type in (("ontol_semantic_mapping", None, "semantic_mapping"), ("ontol_task_nodes", "node_data", "pipeline_node"), ("ontol_task_node_config", "config_data", "pipeline_node_config")):
            predicate = "delete_flag='0'" if table != "ontol_task_nodes" else "is_active=1"
            for row in _rows(conn, f"SELECT * FROM {table} WHERE {predicate} ORDER BY id"):
                bucket = "semantic_mappings" if asset_type == "semantic_mapping" else ("pipeline_nodes" if asset_type == "pipeline_node" else "pipeline_node_configs")
                scanned[bucket] += 1
                payload: Any = row if payload_col is None else row.get(payload_col, "{}")
                if isinstance(payload, str):
                    try:
                        payload = json.loads(payload)
                    except json.JSONDecodeError:
                        continue
                for hit in _known_references(payload, tokens):
                    affected.append({"asset_type": asset_type, "asset_id": str(row["id"]), **hit})
        affected.sort(key=lambda item: (item["asset_type"], item["asset_id"], item["path"]))
        start = max(cursor, 0)
        return {"status": "ready", "baseline": {"id": baseline["id"], "version": baseline["version"], "checksum": baseline["snapshot_sha256"]}, "changes": changes[start:start + limit], "affected_assets": affected[start:start + limit], "summary": {"total_changes": len(changes), "affected_assets": len(affected)}, "coverage": {"scanned": scanned, "supported_reference_fields": sorted(_REFERENCE_KEYS), "excluded": ["free-text translation, DSL strings and unregistered JSON keys are not claimed as analysed"]}, "next_cursor": start + limit if start + limit < max(len(changes), len(affected)) else None}
    finally:
        conn.close()


def start_inference_run(engine: str, request: dict, scene_id: str = "", copy_version: str = "") -> str:
    conn = _connect()
    try:
        release = conn.execute("SELECT id FROM ontol_ontology_release WHERE status='PUBLISHED' LIMIT 1").fetchone()
        run_id = new_id()
        conn.execute("INSERT INTO ontol_inference_run(id,engine,scene_id,copy_version,release_id,request_json,status,started_at) VALUES(?,?,?,?,?,?,?,?)", (run_id, engine, scene_id, copy_version, release["id"] if release else "", _canonical_json(_safe_evidence(request)), "RUNNING", DateUtils.now()))
        return run_id
    finally:
        conn.close()


def append_inference_proof(run_id: str, step: int, event_type: str, message: str, evidence: Any) -> None:
    conn = _connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT event_count FROM ontol_inference_run WHERE id=? AND status='RUNNING'", (run_id,)).fetchone()
        if not row:
            conn.rollback()
            return
        sequence = int(row["event_count"]) + 1
        payload = _canonical_json(_safe_evidence(evidence))
        if len(payload.encode("utf-8")) > 24000:
            payload = _canonical_json({"notice": "evidence payload exceeded 24KB and was omitted"})
        conn.execute("INSERT INTO ontol_inference_proof(id,run_id,sequence_no,step,event_type,message,evidence_json,created_at) VALUES(?,?,?,?,?,?,?,?)", (new_id(), run_id, sequence, step, event_type[:64], _safe_text(message), payload, DateUtils.now()))
        conn.execute("UPDATE ontol_inference_run SET event_count=? WHERE id=?", (sequence, run_id))
        conn.commit()
    except Exception:
        # 证据链是发布审计的一部分，写入失败必须让调用方感知，不能静默丢弃。
        conn.rollback()
        raise
    finally:
        conn.close()


def finish_inference_run(run_id: str, status: str, error_message: str = "") -> None:
    if status not in {"SUCCEEDED", "FAILED", "CANCELLED"}:
        status = "FAILED"
    conn = _connect()
    try:
        conn.execute("UPDATE ontol_inference_run SET status=?, finished_at=?, error_message=? WHERE id=? AND status='RUNNING'", (status, DateUtils.now(), _safe_text(error_message), run_id))
    finally:
        conn.close()


def _safe_run(row: dict) -> dict:
    result = dict(row)
    try:
        result["request"] = _safe_evidence(json.loads(result.pop("request_json", "{}")))
    except json.JSONDecodeError:
        result.pop("request_json", None)
    result["error_message"] = _safe_text(str(result.get("error_message", "")))
    return result


def list_inference_runs(limit: int = 50) -> list[dict]:
    conn = _connect()
    try:
        return [_safe_run(row) for row in _rows(conn, "SELECT * FROM ontol_inference_run ORDER BY started_at DESC, id DESC LIMIT ?", (limit,))]
    finally:
        conn.close()


def get_inference_proof(run_id: str, after_sequence: int = 0, limit: int = 100) -> dict:
    conn = _connect()
    try:
        run = conn.execute("SELECT * FROM ontol_inference_run WHERE id=?", (run_id,)).fetchone()
        if not run:
            raise GovernanceNotFoundError("推理运行不存在")
        proofs = _rows(conn, "SELECT * FROM ontol_inference_proof WHERE run_id=? AND sequence_no>? ORDER BY sequence_no LIMIT ?", (run_id, max(after_sequence, 0), limit + 1))
        has_more = len(proofs) > limit
        proofs = proofs[:limit]
        for proof in proofs:
            proof["message"] = _safe_text(str(proof["message"]))
            proof["evidence"] = _safe_evidence(json.loads(proof.pop("evidence_json")))
        return {"run": _safe_run(dict(run)), "proofs": proofs, "next_cursor": proofs[-1]["sequence_no"] if has_more and proofs else None}
    finally:
        conn.close()
