"""
数据质量分析服务
--------------
对 SQLite (本体模型) 和 Memgraph (知识图谱) 执行多维数据质量评估。
输出结构化指标供前端报表使用。
"""
from __future__ import annotations

import json
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta  # strptime 解析 DB 时间字符串，非获取当前时间
from typing import Any

from common.utils.logger import get_logger
from infrastructure.db.base_repo import BaseRepository
from infrastructure.db.db_driver import get_driver
from business.tool.dateUtils import DateUtils

logger = get_logger(__name__)

# 分析查询统一走 BaseRepository，不直接调 get_driver()
_analyzer_repo = BaseRepository(get_driver(), "ontol_model", pk="id", soft_delete=False)


def _q(sql: str, params: tuple = ()) -> list[dict]:
    return _analyzer_repo.execute_raw_sync(sql, *params)


def _q1(sql: str, params: tuple = ()) -> dict | None:
    rows = _analyzer_repo.execute_raw_sync(sql, *params)
    return rows[0] if rows else None

# ── 质量维度 ──

@dataclass
class DimensionScore:
    name: str; label: str; score: float; status: str; detail: str
    issues: list[dict] = field(default_factory=list)
    issue_count: int = 0
    blocking_count: int = 0


@dataclass
class QualityReport:
    overall_score: float; dimensions: list[DimensionScore]; summary: str
    table_counts: dict[str, int]; chart_data: dict[str, Any]
    detail_tables: dict[str, list[dict]]; generated_at: str; quality_gate: dict[str, Any]


# ═══════════════════════════════════════════════════════════════════════════
# 各维度独立分析
# ═══════════════════════════════════════════════════════════════════════════

def _model_attribute_coverage() -> list[dict]:
    """计算模型直属字段与沿本体树继承后的有效字段数。"""
    models = _q("""
        SELECT id, name, ontol_parent_id, ontol_data_type, is_system
        FROM ontol_model WHERE delete_flag='0'
    """)
    model_by_id = {model["id"]: model for model in models}
    direct_fields: dict[str, list[dict]] = defaultdict(list)
    for attr in _q("""
        SELECT id, ontol_model_id, code, attr_is_system
        FROM ontol_model_attr WHERE delete_flag='0'
    """):
        if attr["ontol_model_id"] in model_by_id:
            direct_fields[attr["ontol_model_id"]].append(attr)

    result = []
    for model in models:
        field_owners: list[str] = []
        current_id = model["id"]
        visited: set[str] = set()
        while current_id and current_id not in visited:
            visited.add(current_id)
            field_owners.append(current_id)
            current = model_by_id.get(current_id)
            current_id = current["ontol_parent_id"] if current else ""

        direct_model_fields = direct_fields[model["id"]]
        # 与 ontology.get_inherited_fields() 保持一致：子模型相同 code 覆盖父模型。
        effective_fields: dict[str, str] = {}
        for owner_id in field_owners:
            for attr in direct_fields[owner_id]:
                effective_fields.setdefault(attr["code"], owner_id)
        direct_count = len(direct_model_fields)
        effective_count = len(effective_fields)
        result.append({
            "id": model["id"], "name": model["name"], "type": model["ontol_data_type"],
            "is_system": "系统" if model["is_system"] == "1" else "自定义",
            "direct_attr_count": direct_count,
            "inherited_attr_count": sum(
                1 for owner_id in effective_fields.values() if owner_id != model["id"]
            ),
            "effective_attr_count": effective_count,
            # 保留历史详情字段，供既有调用方平滑升级。
            "attr_count": direct_count,
            "system_attrs": sum(1 for attr in direct_model_fields if attr["attr_is_system"] == "1"),
            "custom_attrs": sum(1 for attr in direct_model_fields if attr["attr_is_system"] != "1"),
        })
    return result

def _completeness() -> DimensionScore:
    """完整性: 模型是否拥有直属字段或从父模型继承到有效字段。"""
    model_fields = _model_attribute_coverage()
    total_models = len(model_fields)
    covered_models = [model for model in model_fields if model["effective_attr_count"] > 0]
    missing_models = [model for model in model_fields if model["effective_attr_count"] == 0]
    inherited_models = [
        model for model in model_fields
        if model["direct_attr_count"] == 0 and model["effective_attr_count"] > 0
    ]

    attr_rate = (len(covered_models) / total_models * 100) if total_models else 0
    score = round(attr_rate)

    if score >= 80: status = "good"
    elif score >= 50: status = "warning"
    else: status = "bad"

    issues = []
    if missing_models:
        issues.append({"level": "warning",
            "msg": f"{len(missing_models)} 个模型没有有效属性字段",
            "count": len(missing_models), "table": "ontol_model",
            "examples": [model["name"] for model in missing_models[:3]]})

    return DimensionScore(name="completeness", label="完整性",
        score=round(min(100, max(0, score))), status=status,
        detail=(f"有效属性覆盖 {len(covered_models)}/{total_models}；"
                f"{len(inherited_models)} 个模型使用继承字段"),
        issues=issues, issue_count=len(missing_models), blocking_count=0)


def _consistency() -> DimensionScore:
    """一致性: 外键引用有效性、孤儿记录"""
    orphan_scenes = _q("""
        SELECT s.id, s.name FROM ontol_model_scene s
        LEFT JOIN ontol_scene_prompt p ON s.id = p.scene_id AND p.delete_flag='0'
        WHERE p.id IS NULL AND s.delete_flag='0'
    """)
    orphan_attrs = _q("""
        SELECT a.id, a.code, a.ontol_model_id
        FROM ontol_model_attr a
        LEFT JOIN ontol_model m ON a.ontol_model_id = m.id AND m.delete_flag='0'
        WHERE m.id IS NULL AND a.delete_flag='0'
    """)
    orphan_prompts = _q("""
        SELECT p.id, p.name, p.scene_id
        FROM ontol_scene_prompt p
        LEFT JOIN ontol_model_scene s ON p.scene_id = s.id AND s.delete_flag='0'
        WHERE s.id IS NULL AND p.delete_flag='0'
    """)

    total_issues = len(orphan_scenes) + len(orphan_attrs) + len(orphan_prompts)
    if total_issues == 0: score, status = 100.0, "good"
    elif total_issues <= 3: score, status = 70.0, "warning"
    else: score, status = 40.0, "bad"

    issues = []
    for s in orphan_scenes:
        issues.append({"level": "warning", "msg": f"场景 '{s['name']}' 无关联提示词",
                        "count": 1, "table": "ontol_model_scene", "id": s["id"]})
    if orphan_attrs:
        missing_model_ids = sorted({attr["ontol_model_id"] for attr in orphan_attrs})
        issues.append({"level": "error",
            "msg": f"{len(orphan_attrs)} 个属性引用不存在的本体模型",
            "count": len(orphan_attrs), "table": "ontol_model_attr",
            "examples": missing_model_ids[:5]})
    if orphan_prompts:
        issues.append({"level": "error",
            "msg": f"{len(orphan_prompts)} 个提示词引用不存在的场景",
            "count": len(orphan_prompts), "table": "ontol_scene_prompt",
            "examples": [prompt["scene_id"] for prompt in orphan_prompts[:5]]})

    return DimensionScore(name="consistency", label="一致性", score=score, status=status,
        detail=f"{total_issues} 个孤立引用" if total_issues else "全部关联有效", issues=issues,
        issue_count=total_issues, blocking_count=len(orphan_attrs) + len(orphan_prompts))


def _freshness() -> DimensionScore:
    """时效性: 只评估实际数据变更，不将稳定配置表误判为过期。"""
    now = datetime.strptime(DateUtils.now(), "%Y-%m-%d %H:%M:%S")
    latest_change = _q1("""
        SELECT MAX(create_time) as last_ts FROM ontol_data_his
        WHERE delete_flag='0'
    """)
    last_ts = latest_change["last_ts"] if latest_change else None
    age_days = None
    if last_ts:
        try:
            age_days = max(0, (now - datetime.strptime(last_ts[:19], "%Y-%m-%d %H:%M:%S")).days)
        except ValueError:
            age_days = None

    if age_days is None:
        score, detail = 50, "暂无可用的业务数据变更记录"
    elif age_days <= 7:
        score, detail = 100, f"最近一次数据变更为 {age_days} 天前"
    elif age_days <= 30:
        score, detail = 75, f"最近一次数据变更为 {age_days} 天前"
    else:
        score, detail = 40, f"最近一次数据变更为 {age_days} 天前"
    if score >= 80: status = "good"
    elif score >= 50: status = "warning"
    else: status = "bad"

    issues = []
    if age_days is None:
        issues.append({"level": "info", "msg": "暂无业务变更记录，无法判断数据时效性", "count": 1})
    elif age_days > 30:
        issues.append({"level": "warning", "msg": f"业务数据已 {age_days} 天没有变更", "count": 1,
                        "table": "ontol_data_his"})

    return DimensionScore(name="freshness", label="时效性", score=round(score), status=status,
        detail=detail, issues=issues, issue_count=len(issues), blocking_count=0)


def _uniqueness() -> DimensionScore:
    """唯一性: 重复名称/编码检测"""
    dup_models = _q("SELECT name, COUNT(*) as cnt FROM ontol_model WHERE delete_flag='0' GROUP BY name HAVING cnt > 1")
    dup_scenes = _q("SELECT name, COUNT(*) as cnt FROM ontol_model_scene WHERE delete_flag='0' GROUP BY name HAVING cnt > 1")
    dup_attrs = _q("SELECT ontol_model_id, code, COUNT(*) as cnt FROM ontol_model_attr WHERE delete_flag='0' GROUP BY ontol_model_id, code HAVING cnt > 1")

    total_dups = len(dup_models) + len(dup_scenes) + len(dup_attrs)
    if total_dups == 0: score, status = 100.0, "good"
    elif total_dups <= 3: score, status = 75.0, "warning"
    else: score, status = 40.0, "bad"

    issues = []
    for m in dup_models: issues.append({"level": "warning", "msg": f"模型名称 '{m['name']}' 重复 {m['cnt']} 次", "table": "ontol_model"})
    for s in dup_scenes: issues.append({"level": "warning", "msg": f"场景名称 '{s['name']}' 重复 {s['cnt']} 次", "table": "ontol_model_scene"})
    for a in dup_attrs: issues.append({"level": "error", "msg": f"模型 {a['ontol_model_id']} 中 code '{a['code']}' 重复 {a['cnt']} 次", "table": "ontol_model_attr", "model_id": a["ontol_model_id"], "code": a["code"]})

    return DimensionScore(name="uniqueness", label="唯一性", score=score, status=status,
        detail="无重复记录" if total_dups == 0 else f"{total_dups} 处重复", issues=issues,
        issue_count=total_dups, blocking_count=0)


def _coverage() -> DimensionScore:
    """覆盖率: 本体定义是否同时覆盖模型、实体、关系与有效字段。"""
    metrics = {}
    model_stats = _q1("""
        SELECT
            SUM(CASE WHEN id LIKE 'M_%' THEN 1 ELSE 0 END) as entity_count,
            SUM(CASE WHEN id LIKE 'R_%' THEN 1 ELSE 0 END) as relation_count,
            SUM(CASE WHEN is_system='1' THEN 1 ELSE 0 END) as system_count,
            COUNT(*) as total
        FROM ontol_model WHERE delete_flag='0'
    """)
    metrics["models"] = {
        key: int((model_stats or {}).get(key) or 0)
        for key in ("entity_count", "relation_count", "system_count", "total")
    }

    model_fields = _model_attribute_coverage()
    metrics["models_with_effective_fields"] = sum(
        1 for model in model_fields if model["effective_attr_count"] > 0
    )

    checks = [
        (metrics["models"]["total"] > 0, "模型定义"),
        (metrics["models"]["entity_count"] > 0, "实体类本体"),
        (metrics["models"]["relation_count"] > 0, "关系类本体"),
        (metrics["models"]["total"] > 0 and
         metrics["models_with_effective_fields"] == metrics["models"]["total"], "有效属性字段"),
    ]
    passed = sum(1 for ok, _ in checks if ok)
    score = (passed / len(checks)) * 100

    if score >= 80: status = "good"
    elif score >= 50: status = "warning"
    else: status = "bad"

    issues = [{"level": "info", "msg": f"{label} 尚未配置"} for ok, label in checks if not ok]

    return DimensionScore(name="coverage", label="覆盖率", score=round(score), status=status,
        detail=f"{passed}/{len(checks)} 项本体基础能力已覆盖", issues=issues,
        issue_count=len(issues), blocking_count=0)


# ═══════════════════════════════════════════════════════════════════════════
# 综合分析
# ═══════════════════════════════════════════════════════════════════════════

def analyze_all() -> QualityReport:
    """执行全维度数据质量分析，返回结构化报告。"""
    t0 = time.time()

    dims = [_completeness(), _consistency(), _uniqueness(), _freshness(), _coverage()]

    raw_overall = sum(d.score for d in dims) / len(dims)
    blocking_count = sum(d.blocking_count for d in dims)
    # 存在孤儿引用时，本体不能通过质量门禁；避免平均分掩盖阻断风险。
    overall = min(raw_overall, 59.0) if blocking_count else raw_overall
    if overall >= 80: overall_status = "优秀"
    elif overall >= 60: overall_status = "良好"
    elif overall >= 40: overall_status = "需改进"
    else: overall_status = "较差"

    total_issues = sum(d.issue_count for d in dims)
    gate_status = "blocked" if blocking_count else "passed"
    summary = (
        f"本体质量预检{'未通过' if blocking_count else '通过'}，{len(dims)} 个维度评估完成，"
        f"发现 {total_issues} 项问题"
    )

    chart_data = _build_chart_data(dims)
    table_counts = _get_table_counts()
    detail_tables = _build_detail_tables()

    elapsed = time.time() - t0
    logger.info("Data quality analysis completed", extra={
        "overall_score": round(overall, 1), "dimensions": len(dims),
        "issues": total_issues, "elapsed_ms": round(elapsed * 1000),
    })

    return QualityReport(
        overall_score=round(overall, 1), dimensions=dims, summary=summary,
        table_counts=table_counts, chart_data=chart_data, detail_tables=detail_tables,
        generated_at=DateUtils.now(),
        quality_gate={"status": gate_status, "blocking_count": blocking_count,
                      "raw_score": round(raw_overall, 1), "scope": "dashboard_precheck"},
    )


def _get_table_counts() -> dict[str, int]:
    tables = [
        "ontol_model", "ontol_model_attr", "ontol_model_scene",
        "ontol_scene_prompt", "ontol_cope_config", "ontol_data_his",
        "ontol_llm_config", "ontol_llm_type_config",
        "ontol_datasource", "ontol_datasource_type",
        "ontol_char_scene_relation", "ontol_node_scene_relation",
        "ontol_scene_dictionary", "ontol_dictionary_type",
    ]
    counts = {}
    for tbl in tables:
        try:
            counts[tbl.replace("ontol_", "")] = _q1(
                f"SELECT COUNT(*) as c FROM \"{tbl}\" WHERE delete_flag='0'")["c"]
        except Exception:
            counts[tbl.replace("ontol_", "")] = 0
    return counts


def _build_chart_data(dims: list[DimensionScore]) -> dict[str, Any]:
    scores = {
        "labels": [d.label for d in dims],
        "datasets": [{"name": "数据质量评分", "values": [d.score for d in dims]}],
    }

    issue_distribution = {
        "labels": [d.label for d in dims],
        "datasets": [{"name": "问题数", "values": [d.issue_count for d in dims]}],
    }

    kind_dist = _q("""
        SELECT CASE
            WHEN id LIKE 'M_%' THEN '实体/概念本体'
            WHEN id LIKE 'R_%' THEN '关系本体'
            ELSE '其他本体'
        END AS kind, COUNT(*) AS cnt
        FROM ontol_model WHERE delete_flag='0'
        GROUP BY kind ORDER BY kind
    """)
    model_kind = {
        "labels": [r["kind"] for r in kind_dist],
        "datasets": [{"name": "模型数量", "values": [r["cnt"] for r in kind_dist]}],
    }

    start_date = (datetime.strptime(DateUtils.now(), "%Y-%m-%d %H:%M:%S") - timedelta(days=29)).strftime("%Y-%m-%d")
    trend = _q("""
        SELECT substr(create_time, 1, 10) as day, COUNT(*) as cnt
        FROM ontol_data_his
        WHERE delete_flag='0' AND substr(create_time, 1, 10) >= ?
        GROUP BY day ORDER BY day
    """, (start_date,))
    trend_data = {
        "labels": [r["day"] for r in trend],
        "datasets": [{"name": "变更次数", "values": [r["cnt"] for r in trend]}],
    }

    return {
        "scores": scores, "issues": issue_distribution,
        "model_kind": model_kind, "trend": trend_data,
        # 保留旧字段，避免已有非首页调用方立刻失效。
        "radar": scores, "bar": issue_distribution, "pie": model_kind,
    }


def _build_detail_tables() -> dict[str, list[dict]]:
    model_detail = sorted(
        _model_attribute_coverage(),
        key=lambda model: (model["effective_attr_count"], model["name"]),
    )
    missing_attr_models = [model for model in model_detail if model["effective_attr_count"] == 0]

    recent_changes = _q("SELECT id, node_id, context, create_time FROM ontol_data_his WHERE delete_flag='0' ORDER BY create_time DESC LIMIT 20")
    changes_detail = []
    for row in recent_changes:
        try:
            context = json.loads(row["context"] or "{}")
        except (TypeError, json.JSONDecodeError):
            context = {}
        if not isinstance(context, dict):
            context = {}
        changes_detail.append({
            "id": row["id"], "node_id": row["node_id"],
            "action": context.get("action") or "变更",
            "context": (row["context"] or "")[:80],
            "create_time": (row["create_time"] or "")[:19],
        })

    scene_prompts = _q("""
        SELECT s.id, s.name as scene_name, s.scene_is_system, COUNT(p.id) as prompt_count
        FROM ontol_model_scene s
        LEFT JOIN ontol_scene_prompt p ON s.id = p.scene_id AND p.delete_flag='0'
        WHERE s.delete_flag='0' GROUP BY s.id ORDER BY prompt_count ASC
    """)
    scene_detail = [{"id": r["id"], "name": r["scene_name"],
        "is_system": "系统" if r["scene_is_system"] == "1" else "自定义",
        "prompt_count": r["prompt_count"]} for r in scene_prompts]

    return {"model_attrs": model_detail, "missing_attr_models": missing_attr_models,
            "recent_changes": changes_detail, "scene_prompts": scene_detail}
