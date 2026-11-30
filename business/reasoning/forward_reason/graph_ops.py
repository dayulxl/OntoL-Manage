"""底层图操作（纯 DB 原子操作）— Memgraph 原子操作。全链路 snowflake_id 存字符串。"""

import json
import re
from contextlib import asynccontextmanager
from contextvars import ContextVar
from typing import Any, Optional

from common.exceptions.base import InfrastructureError as GraphQueryError
from common.utils.logger import get_logger
from infrastructure.graph.neo4j import get_driver
from infrastructure.graph.ontology_graph_repo import TYPE_TO_LABEL
from business.dynamic_constant.copy_data_status_const import INFERENCE_STATE_DEFAULT
from business.ontology.system_fields import PREFIX, field_value

_SYSTEM_REASONING_RESULTS = frozenset({
    "ontoL_precondition_val", "ontoL_precondition_msg",
    "ontoL_condition_val", "ontoL_condition_msg",
    "ontoL_execution_val", "ontoL_execution_msg",
    "ontoL_impacted_by", "ontoL_impact_oneself",
    "ontoL_db_dynamic_source_val", "ontoL_api_dynamic_source_val",
    "ontoL_llm_message", "ontoL_ds_node_cnt",
})
_DYNAMIC_SOURCE_PROTECTED_KEYS = _SYSTEM_REASONING_RESULTS | frozenset({
    "snowflake_id", "ontoL_snowflake_id", "source_id", "ontoL_source_id",
    "copy_version", "copy_state", "ontoL_copy_state", "Primary", "db_sim", "api_sim",
    "db_dynamic_source", "generated_key", "ont_type", "template_id",
})


def _is_protected_dynamic_key(key: str) -> bool:
    return key in _DYNAMIC_SOURCE_PROTECTED_KEYS or key.startswith(PREFIX)


def _sync_copy_state(props: dict) -> dict:
    result = dict(props)
    if "copy_state" in result:
        result["ontoL_copy_state"] = result["copy_state"]
    return result

logger = get_logger(__name__)

_generation_tx: ContextVar[Any | None] = ContextVar("generation_tx", default=None)


@asynccontextmanager
async def generated_graph_transaction():
    """Commit a complete asset generation or roll back all its graph writes."""
    if _generation_tx.get() is not None:
        raise RuntimeError("本体生成事务不能嵌套")
    driver = await get_driver()
    async with driver.session() as session:
        async with await session.begin_transaction() as tx:
            token = _generation_tx.set(tx)
            try:
                yield
            finally:
                _generation_tx.reset(token)


@asynccontextmanager
async def _generated_session():
    tx = _generation_tx.get()
    if tx is not None:
        yield tx
    else:
        driver = await get_driver()
        async with driver.session() as session:
            yield session


# ═══════════════════════════════════════════════════════════════
# DSL 类型强制 — 字符串数字 → 数字
# ═══════════════════════════════════════════════════════════════

def _auto_number(v: Any) -> Any:
    """纯数字字符串 → int/float，否则原样返回。"""
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return v
        if s.isdigit():
            return int(s)
        if s.startswith("-") and s[1:].isdigit():
            return int(s)
        if s.replace(".", "", 1).replace("-", "", 1).isdigit() and s.count(".") <= 1 and s.count("-") <= 1:
            if s.startswith("-") or "." in s:
                try: return float(s)
                except ValueError: pass
        try: return float(s)
        except ValueError: pass
    return v


def _auto_props(props: dict) -> dict:
    """dict 所有值：纯数字字符串 → int/float。"""
    return {k: _auto_number(v) for k, v in props.items()}


def _normalize_copy_source_snowflake(source_id: Any) -> int:
    """把副本空间的原始图 snowflake 溯源 ID 规范为 ``int``。

    副本 ``source_id`` 的契约始终是原始图元素的 snowflake ID。历史数据可能将
    它持久化成数字字符串；资产 UUID 和关系稳定键则属于原始空间，不能穿过这个边界。
    """
    if isinstance(source_id, bool):
        raise GraphQueryError("副本 source_id 必须是原始图 snowflake ID")
    if isinstance(source_id, int):
        normalized = source_id
    elif isinstance(source_id, str) and source_id.strip().isdigit():
        normalized = int(source_id.strip())
    else:
        raise GraphQueryError("副本 source_id 必须是原始图 snowflake ID")
    if normalized <= 0:
        raise GraphQueryError("副本 source_id 必须是正整数 snowflake ID")
    return normalized


# ═══════════════════════════════════════════════════════════════
# 节点查询 — 全链路 snowflake_id
# ═══════════════════════════════════════════════════════════════

async def get_edge_by_snowflake_id(edge_sf: int) -> Optional[dict]:
    """按边的 snowflake_id 查原始边，返回 {edge_sf, rel_type, rel_props, source_sf, target_sf}。"""
    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(
            "MATCH (a)-[r]->(b) WHERE r.snowflake_id = $sf "
            "AND (r.copy_version IS NULL OR r.copy_version = '') "
            "RETURN r.snowflake_id AS edge_sf, type(r) AS rel_type, properties(r) AS rel_props, "
            "a.snowflake_id AS source_sf, b.snowflake_id AS target_sf LIMIT 1",
            sf=edge_sf,
        )
        record = await result.single()
        if record is None:
            return None
        return {
            "edge_sf": record["edge_sf"], "rel_type": record["rel_type"],
            "rel_props": _auto_props(dict(record["rel_props"])),
            "source_sf": record["source_sf"], "target_sf": record["target_sf"],
        }


async def get_node(snowflake_id: int) -> Optional[dict]:
    """按 snowflake_id 查原始节点（不含副本），返回 {id, labels, props}。"""
    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(
            "MATCH (n) WHERE n.snowflake_id = $sf AND (n.copy_version IS NULL OR n.copy_version = '') "
            "RETURN n.snowflake_id AS id, labels(n) AS labels, properties(n) AS props LIMIT 1",
            sf=snowflake_id,
        )
        record = await result.single()
        if record is None:
            return None
        return {"id": record["id"], "labels": record["labels"], "props": _auto_props(dict(record["props"]))}


async def search_nodes(keyword: str, limit: int = 50, copy_version: str = "") -> list[dict]:
    """按 code / name / ont_type 模糊搜索节点。传 copy_version 时仅搜副本空间。"""
    driver = await get_driver()
    cv_filter = ""
    cv_params = {}
    if copy_version:
        cv_filter = "AND n.copy_version = $cv "
        cv_params = {"cv": copy_version}
    else:
        cv_filter = "AND (n.copy_version IS NULL OR n.copy_version = '') "
    async with driver.session() as session:
        result = await session.run(
            "MATCH (n) WHERE ((n.code IS NOT NULL AND n.code CONTAINS $kw) "
            "OR (n.name IS NOT NULL AND n.name CONTAINS $kw) "
            "OR (n.ont_type IS NOT NULL AND n.ont_type CONTAINS $kw)) "
            + cv_filter +
            "RETURN n.snowflake_id AS id, labels(n) AS labels, properties(n) AS props LIMIT $limit",
            kw=keyword, limit=limit, **cv_params,
        )
        return [{"id": r["id"], "labels": r["labels"], "props": _auto_props(dict(r["props"]))} for r in await result.data()]


# ═══════════════════════════════════════════════════════════════
# 副本节点定位 — 全链路 snowflake
# ═══════════════════════════════════════════════════════════════

async def get_clone_by_source_id(copy_version: str, source_id: int | str) -> Optional[dict]:
    """通过 source_id + copy_version 查副本节点, 返回 {id, labels, props} 或 None。"""
    source_id = _normalize_copy_source_snowflake(source_id)
    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(
            "MATCH (n) WHERE n.copy_version = $cv AND toString(n.source_id) = toString($sid) "
            "RETURN n.snowflake_id AS id, labels(n) AS labels, properties(n) AS props ORDER BY n.snowflake_id DESC LIMIT 1",
            cv=copy_version, sid=source_id,
        )
        record = await result.single()
        if record is None:
            return None
        return {"id": record["id"], "labels": record["labels"], "props": _auto_props(dict(record["props"]))}


async def get_clone_snowflake_id_by_source_id(copy_version: str, source_id: int | str) -> Optional[int]:
    """通过 source_id 查副本节点 snowflake_id, 找不到返回 None。"""
    node = await get_clone_by_source_id(copy_version, source_id)
    return node["id"] if node else None


async def get_clones_by_source_id(copy_version: str, source_id: int | str) -> list[int]:
    """通过 source_id + copy_version 查该原始节点的所有副本 snowflake_id（多实例场景）。返回列表（按 snowflake_id 升序）。"""
    source_id = _normalize_copy_source_snowflake(source_id)
    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(
            "MATCH (n) WHERE n.copy_version = $cv AND toString(n.source_id) = toString($sid) "
            "RETURN n.snowflake_id AS id ORDER BY n.snowflake_id ASC",
            cv=copy_version, sid=source_id,
        )
        return [r["id"] for r in await result.data()]


async def get_clone_by_snowflake_id(copy_version: str, snowflake_id: int) -> Optional[dict]:
    """按副本节点的 snowflake_id 查副本节点。"""
    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(
            "MATCH (n) WHERE n.snowflake_id = $sf AND n.copy_version = $cv "
            "RETURN n.snowflake_id AS id, labels(n) AS labels, properties(n) AS props LIMIT 1",
            sf=snowflake_id, cv=copy_version,
        )
        record = await result.single()
        if record is None:
            return None
        return {"id": record["id"], "labels": record["labels"], "props": _auto_props(dict(record["props"]))}


async def get_clone_edge_by_snowflake_id(copy_version: str, edge_sf: int) -> Optional[dict]:
    """按副本边的 snowflake_id 查副本边。"""
    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(
            "MATCH (a)-[r]->(b) WHERE r.snowflake_id = $sf AND r.copy_version = $cv "
            "RETURN r.snowflake_id AS edge_sf, type(r) AS rel_type, properties(r) AS rel_props, "
            "a.snowflake_id AS source_sf, b.snowflake_id AS target_sf LIMIT 1",
            sf=edge_sf, cv=copy_version,
        )
        record = await result.single()
        if record is None:
            return None
        return {
            "edge_sf": record["edge_sf"], "rel_type": record["rel_type"],
            "rel_props": _auto_props(dict(record["rel_props"])),
            "source_sf": record["source_sf"], "target_sf": record["target_sf"],
        }


async def list_all_clone_source_ids(copy_version: str) -> list[int]:
    """返回该副本下所有被克隆的原始节点 snowflake_id 列表。"""
    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(
            "MATCH (n) WHERE n.copy_version = $cv AND n.source_id IS NOT NULL "
            "RETURN n.source_id AS sid",
            cv=copy_version,
        )
        return [_normalize_copy_source_snowflake(r["sid"]) for r in await result.data()]


# ═══════════════════════════════════════════════════════════════
# 关系查询 — 全链路 snowflake
# ═══════════════════════════════════════════════════════════════

def _copy_space_clause(copy_version: str, *aliases: str) -> tuple[str, dict]:
    """Return a Cypher condition that keeps every alias in one graph space."""
    if copy_version:
        return " AND " + " AND ".join(f"{alias}.copy_version = $cv" for alias in aliases), {"cv": copy_version}
    return (
        " AND " + " AND ".join(
            f"({alias}.copy_version IS NULL OR {alias}.copy_version = '')" for alias in aliases
        ),
        {},
    )

async def get_relationships(node_sf: int, direction: str = "both") -> list[dict]:
    """按 snowflake_id 查节点所有关系（边类型、属性、对端节点）。"""
    clauses = {"out": "MATCH (n)-[r]->(m)", "in": "MATCH (n)<-[r]-(m)", "both": "MATCH (n)-[r]-(m)"}
    clause = clauses.get(direction, clauses["both"])
    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(
            f"{clause} WHERE n.snowflake_id = $sf "
            "RETURN type(r) AS rel_type, properties(r) AS rel_props, r.snowflake_id AS edge_sf, "
            "m.snowflake_id AS target_sf, labels(m) AS target_labels, properties(m) AS target_props",
            sf=node_sf,
        )
        return [
            {"rel_type": r["rel_type"], "rel_props": _auto_props(dict(r["rel_props"])),
             "edge_sf": r["edge_sf"],
             "target_sf": r["target_sf"], "target_labels": r["target_labels"],
             "target_props": _auto_props(dict(r["target_props"]))}
            for r in await result.data()
        ]


async def get_outgoing_inference_edges(node_sf: int, copy_version: str = "") -> list[dict]:
    """按 snowflake_id 查所有出边及下游节点（所有边类型均参与推理）。"""
    driver = await get_driver()
    cv_clause, cv_params = _copy_space_clause(copy_version, "n", "r", "m")
    async with driver.session() as session:
        result = await session.run(
            "MATCH (n)-[r]->(m) WHERE n.snowflake_id = $sf " + cv_clause + " "
            "RETURN m.snowflake_id AS id, labels(m) AS labels, properties(m) AS props, "
            "type(r) AS rel_type, properties(r) AS rel_props",
            sf=node_sf, **cv_params,
        )
        return [{"id": r["id"], "labels": r["labels"], "props": _auto_props(dict(r["props"])),
                 "rel_type": r["rel_type"], "rel_props": _auto_props(dict(r["rel_props"]))}
                for r in await result.data()]


async def get_outgoing_by_rel_type(node_sf: int, rel_type: str, copy_version: str = "") -> list[dict]:
    """按 snowflake_id + 关系类型查出边（OWL2 链爬取用）。"""
    driver = await get_driver()
    cv_clause, cv_params = _copy_space_clause(copy_version, "n", "r", "m")
    async with driver.session() as session:
        result = await session.run(
            "MATCH (n)-[r]->(m) WHERE n.snowflake_id = $sf "
            "AND type(r) = $rel " + cv_clause + " "
            "RETURN m.snowflake_id AS id, labels(m) AS labels, properties(m) AS props, "
            "type(r) AS rel_type, properties(r) AS rel_props",
            sf=node_sf, rel=rel_type, **cv_params,
        )
        return [{"id": r["id"], "labels": r["labels"], "props": _auto_props(dict(r["props"])),
                 "rel_type": r["rel_type"], "rel_props": _auto_props(dict(r["rel_props"]))}
                for r in await result.data()]


async def get_incoming_inference_edges(node_sf: int, copy_version: str = "") -> list[dict]:
    """按 snowflake_id 查所有入边及上游节点（所有边类型均参与推理）。

    prev_n/prev_r 的底层图查询 — 与 get_outgoing_inference_edges 方向相反：
    出边 = (n)-[r]->(m)，入边 = (m)-[r]->(n)。
    """
    driver = await get_driver()
    cv_clause, cv_params = _copy_space_clause(copy_version, "m", "r", "n")
    async with driver.session() as session:
        result = await session.run(
            "MATCH (m)-[r]->(n) WHERE n.snowflake_id = $sf " + cv_clause + " "
            "RETURN m.snowflake_id AS id, labels(m) AS labels, properties(m) AS props, "
            "type(r) AS rel_type, properties(r) AS rel_props",
            sf=node_sf, **cv_params,
        )
        return [{"id": r["id"], "labels": r["labels"], "props": _auto_props(dict(r["props"])),
                 "rel_type": r["rel_type"], "rel_props": _auto_props(dict(r["rel_props"]))}
                for r in await result.data()]


async def get_incoming_by_rel_type(node_sf: int, rel_type: str, copy_version: str = "") -> list[dict]:
    """按 snowflake_id + 关系类型查入边（上游节点）。"""
    driver = await get_driver()
    cv_clause, cv_params = _copy_space_clause(copy_version, "m", "r", "n")
    async with driver.session() as session:
        result = await session.run(
            "MATCH (m)-[r]->(n) WHERE n.snowflake_id = $sf "
            "AND type(r) = $rel " + cv_clause + " "
            "RETURN m.snowflake_id AS id, labels(m) AS labels, properties(m) AS props, "
            "type(r) AS rel_type, properties(r) AS rel_props",
            sf=node_sf, rel=rel_type, **cv_params,
        )
        return [{"id": r["id"], "labels": r["labels"], "props": _auto_props(dict(r["props"])),
                 "rel_type": r["rel_type"], "rel_props": _auto_props(dict(r["rel_props"]))}
                for r in await result.data()]


# ═══════════════════════════════════════════════════════════════
# 祖先链爬取 — 全链路 snowflake
# ═══════════════════════════════════════════════════════════════

async def climb_relationship_chain(node_sf: int, rel_type: str) -> list[list[dict]]:
    """BFS 向上爬祖先链。返回按层级排列的祖先列表。

    返回: [[曾祖父层], [祖父层], [父层]]，最高祖先在前。
    每层内多个平级节点，属性继承时取交集。
    """
    levels = []  # 从近到远: [parents, grandparents, ...]
    visited = {node_sf}

    # 获取直接父亲
    parents = await get_outgoing_by_rel_type(node_sf, rel_type)
    current = []
    for p in parents:
        sf = (p.get("props", {}) or {}).get("snowflake_id")
        if sf is not None and sf not in visited:
            visited.add(sf)
            current.append(p)

    # BFS 逐层向上
    while current:
        levels.append(current)
        next_level = []
        for node in current:
            upper = await get_outgoing_by_rel_type(node["id"], rel_type)
            for u in upper:
                sf = (u.get("props", {}) or {}).get("snowflake_id")
                if sf is not None and sf not in visited:
                    visited.add(sf)
                    next_level.append(u)
        current = next_level

    # 反转：最高祖先在前
    levels.reverse()
    return levels


# ═══════════════════════════════════════════════════════════════
# 写操作 — 全链路 snowflake
# ═══════════════════════════════════════════════════════════════

# 参数名占位符正则：支持英文（a-zA-Z_ 开头）与中文（一-鿿）参数名，如 :PJID / :商品名称。
# 参数名以空格/引号/非参数名字符为边界结束（空格分割语义），替换时取当前节点同名属性值。
_PARAM_RE = re.compile(r":([a-zA-Z_一-鿿][a-zA-Z0-9_一-鿿]*)")

# 容错：LLM 生成的 JSON 常见对象/数组末尾多逗号（trailing comma）
_TRAILING_COMMA_RE = re.compile(r",\s*([}\]])")


def _strip_trailing_comma(s: str) -> str:
    """去掉 JSON 字符串中的 trailing comma（对象/数组末尾多余逗号），LLM 生成 JSON 常见错误。"""
    return _TRAILING_COMMA_RE.sub(r"\1", s)


def parse_multi_instance(props: dict, source_code: str = "db_dynamic_source") -> tuple[bool, bool]:
    """解析节点 db_dynamic_source 里的 multi_instance 配置，返回 (multi, follow)。

    multi: true → 副本多实例（查询返回多行时一行一个副本）
    follow: true → 下游节点同比例复制（级联传播）
    """
    raw = field_value(props, source_code)
    if not raw or not str(raw).strip():
        return False, False
    try:
        cfg = json.loads(_strip_trailing_comma(raw)) if isinstance(raw, str) else raw
    except (ValueError, TypeError):
        return False, False
    if not isinstance(cfg, dict):
        return False, False
    mi = cfg.get("multi_instance") or {}
    multi = str(mi.get("multi", "")).lower() == "true"
    follow = str(mi.get("follow", "")).lower() == "true"
    return multi, follow


async def _query_dynamic_source(props: dict) -> tuple[list, dict] | None:
    """解析 db_dynamic_source 配置并执行查询，返回 (rows, mapping)。无配置/无必填字段返回 None。

    db_source → 动态 SQL 数据源（/datamanage）：db_code→ontol_datasource，query→SQL 语句。

    出错直接抛异常，由调用方报错并阻断节点，不静默吞。
    """
    raw = field_value(props, "db_dynamic_source")
    if not raw or not str(raw).strip():
        return None
    # 解析 db_dynamic_source JSON 配置（容错：去掉 LLM 生成 JSON 的 trailing comma）
    cfg = json.loads(_strip_trailing_comma(raw)) if isinstance(raw, str) else raw
    if not isinstance(cfg, dict):
        raise ValueError(f"db_dynamic_source 配置不是 JSON 对象: {str(raw)[:100]}")
    if "dynamic-api" in cfg:
        raise ValueError("动态接口须配置在 ontoL_api_dynamic_source.api_source")
    mapping = cfg.get("props") if "props" in cfg else None
    if mapping is not None and not isinstance(mapping, dict):
        raise ValueError("db_dynamic_source.props 必须是对象")

    # ① 动态 SQL 数据源分支（db_source）
    db_src = cfg.get("db_source")
    if db_src:
        db_code = db_src.get("db_code")
        db_name = db_src.get("db_name")
        query = db_src.get("query")
        if isinstance(query, str) and not query.strip():
            query = None
        if not db_code:
            return None
        if "Primary" in props:
            raise ValueError("数据库简写字段应为 db_sim")
        db_sim = props.get("db_sim")
        if query and db_sim:
            raise ValueError("db_source.query 与节点 db_sim 不能同时配置")
        if not query:
            from business.datamanage.datasource_executor import execute_datasource_sim_query

            if isinstance(db_sim, str):
                db_sim = json.loads(_strip_trailing_comma(db_sim))
            rows = await execute_datasource_sim_query(str(db_code), db_sim, db_name)
            return rows, mapping
        # 从当前节点属性取查询参数（:XMMC → props["XMMC"]），取不到默认 "undefined"
        params = {}
        for name in _PARAM_RE.findall(str(query)):
            params[name] = props.get(name, "undefined")
        # 调用数据源通用执行器（只负责调用，不感知具体驱动）
        from business.datamanage.datasource_executor import execute_datasource_query
        rows = await execute_datasource_query(str(db_code), query, params, db_name)
        return rows, mapping


    return None


def _dynamic_row_changes(row: dict, mapping: dict | None, source: str = "db_dynamic_source") -> dict:
    """Map selected columns, or add every safe result column when props is absent."""
    if mapping is not None:
        protected = [key for key in mapping if not isinstance(key, str) or _is_protected_dynamic_key(key)]
        if protected:
            raise ValueError(f"{source}.props 不能写入推理机内部字段: {protected}")
        return {target: row[source] for target, source in mapping.items() if source in row}
    return {key: value for key, value in row.items()
            if isinstance(key, str) and not _is_protected_dynamic_key(key)}


async def resolve_dynamic_source(props: dict) -> dict | None:
    """节点执行时解析 db_dynamic_source：查数据源执行查询，映射结果（第一行）到副本属性。

    推理机约定执行顺序：precondition → db_dynamic_source → execution。
    出错直接抛异常，由调用方（step3_reason）报错并阻断节点，不静默吞。

    :return: 写入副本节点的属性 dict（db_dynamic_source_val + 映射属性）；无配置或查询无结果返回 None。
    """
    result = await _query_dynamic_source(props)
    if result is None:
        return None
    rows, mapping = result
    # 动态数据来源返回值：把查询结果全量写入 db_dynamic_source_val（JSON 字符串），空结果也写 []
    changes = {"ontoL_db_dynamic_source_val": json.dumps(rows, ensure_ascii=False, default=str)}
    if rows and isinstance(rows[0], dict):
        changes.update(_dynamic_row_changes(rows[0], mapping))
    props.update(changes)
    return changes


async def resolve_dynamic_source_rows(props: dict) -> list[dict] | None:
    """解析 db_dynamic_source 并执行查询，返回全部行（用于多实例克隆确定实例数）。无配置返回 None。"""
    result = await _query_dynamic_source(props)
    if result is None:
        return None
    rows, _ = result
    return rows


async def resolve_api_dynamic_source(props: dict) -> dict | None:
    """Run the independent API source and map its first response row."""
    from business.datamanage.api_dynamic_source import query_api_dynamic_source

    result = await query_api_dynamic_source(props)
    if result is None:
        return None
    rows, mapping = result
    changes = {"ontoL_api_dynamic_source_val": json.dumps(rows, ensure_ascii=False, default=str)}
    if rows and isinstance(rows[0], dict):
        changes.update(_dynamic_row_changes(rows[0], mapping, "api_dynamic_source"))
    props.update(changes)
    return changes


def _build_clone_props(node: dict, original_sf: int, copy_version: str) -> dict:
    """构造副本节点 props：复制原始 props + 注入 snowflake_id/copy_version/source_id/copy_state + 填默认字段。

    防护：拒绝克隆已有 copy_version 的节点（防止副本污染扩散）。
    """
    from business.tool.snowflake import next_snowflake_id
    original_sf = _normalize_copy_source_snowflake(original_sf)
    props = dict(node["props"])
    for code in _SYSTEM_REASONING_RESULTS:
        props.pop(code, None)

    if props.get("copy_version") and str(props["copy_version"]).strip():
        raise GraphQueryError(
            f"clone_node 拒绝克隆副本节点: snowflake_id={original_sf}, "
            f"该节点已有 copy_version={props['copy_version']}，请用原始节点 snowflake_id")
    # snowflake_id 统一字符串存入 Memgraph（单例 generator，保证全局唯一，避免同一毫秒裂变多副本 ID 重复）
    props["snowflake_id"] = next_snowflake_id()
    props["ontoL_snowflake_id"] = props["snowflake_id"]
    props["copy_version"] = copy_version
    props["source_id"] = original_sf
    props["ontoL_source_id"] = original_sf
    props["copy_state"] = INFERENCE_STATE_DEFAULT
    props.setdefault("ontoL_validationType", "0")  # 推理机克隆数据默认待验证
    for f in ("description", "llm_message", "precondition_msg", "precondition",
              "precondition_val", "execution", "execution_val", "execution_msg", "impacted_by", "ds_node_cnt"):
        props.setdefault(PREFIX + f, "")
    props = _sync_copy_state(props)
    return props


async def _create_clone_node(node: dict, props: dict) -> int:
    """执行 CREATE 创建副本节点，返回副本 snowflake_id。"""
    # [FIX] 系统规范：ont_type 为准，labels 无关。label 由 ont_type 映射，避免原始节点 labels 为空生成 CREATE (n:) 解析失败
    ont_type = str(props.get("ont_type") or "")
    labels_str = TYPE_TO_LABEL.get(ont_type, "Entity")
    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(
            f"CREATE (n:{labels_str}) SET n = $props RETURN n.snowflake_id AS new_sf", props=props)
        rec = await result.single()
        return rec["new_sf"]


async def clone_node(original_sf: int | str, copy_version: str) -> int:
    """克隆原始节点到副本空间（按 snowflake_id）。返回副本节点 snowflake_id。"""
    original_sf = _normalize_copy_source_snowflake(original_sf)
    node = await get_node(original_sf)
    if node is None:
        raise GraphQueryError(f"Node snowflake_id={original_sf} not found for cloning")

    # 先查是否已有副本
    existing = await get_clone_snowflake_id_by_source_id(copy_version, original_sf)
    if existing is not None:
        return existing

    # 构造副本 props（分配新 snowflake_id + 注入 copy_version/source_id/copy_state）
    props = _build_clone_props(node, original_sf, copy_version)
    return await _create_clone_node(node, props)


async def force_clone_node(original_sf: int | str, copy_version: str) -> int:
    """强制克隆（绕过幂等），每个上游裂变副本独立克隆一个下游副本。

    裂变图遍历用：上游节点裂变 N 份后，每个上游副本需要独立的下游副本（各自 precondition
    从各自上游复制值），不能复用同一副本。source_id 仍是原始节点 sf（与 clone_node 一致）。
    """
    original_sf = _normalize_copy_source_snowflake(original_sf)
    node = await get_node(original_sf)
    if node is None:
        raise GraphQueryError(f"Node snowflake_id={original_sf} not found for cloning")
    props = _build_clone_props(node, original_sf, copy_version)
    return await _create_clone_node(node, props)


async def clone_node_multi(
    original_sf: int | str, copy_version: str,
    query_result: tuple[list, dict] | None = None,
) -> list[int]:
    """多实例克隆：解析节点 db_dynamic_source，查询，按行数克隆 N 个副本节点（一行一个，映射对应行数据）。

    无 db_dynamic_source 配置或查询无结果时退回单克隆（返回 [副本sf]）。

    :return: 副本节点 snowflake_id 列表
    """
    original_sf = _normalize_copy_source_snowflake(original_sf)
    node = await get_node(original_sf)
    if node is None:
        raise GraphQueryError(f"Node snowflake_id={original_sf} not found for cloning")

    # 已有多实例副本则直接返回（幂等）
    existing = await get_clones_by_source_id(copy_version, original_sf)
    if existing:
        return existing

    # 查询数据源（多行）→ 无配置/无结果退回单克隆
    result = query_result if query_result is not None else await _query_dynamic_source(node.get("props", {}))
    if result is None or not result[0]:
        return [await clone_node(original_sf, copy_version)]
    rows, mapping = result

    new_sfs: list[int] = []
    for row in rows:
        # 每个实例独立构造 props（独立 snowflake_id），并映射当前行数据
        props = _build_clone_props(node, original_sf, copy_version)
        # 映射当前行：db_dynamic_source_val 写当前行 + props 映射
        props["ontoL_db_dynamic_source_val"] = json.dumps(row, ensure_ascii=False, default=str)
        if isinstance(row, dict):
            props.update(_dynamic_row_changes(row, mapping))
        new_sf = await _create_clone_node(node, props)
        new_sfs.append(new_sf)

    return new_sfs


async def clone_node_replicate(original_sf: int | str, copy_version: str, count: int) -> list[int]:
    """复制 count 份副本节点（follow 级联用），每份数据相同（都是原始节点的克隆，不映射行数据）。"""
    original_sf = _normalize_copy_source_snowflake(original_sf)
    node = await get_node(original_sf)
    if node is None:
        raise GraphQueryError(f"Node snowflake_id={original_sf} not found for cloning")

    # 已有多实例副本则直接返回（幂等）
    existing = await get_clones_by_source_id(copy_version, original_sf)
    if existing:
        return existing

    new_sfs: list[int] = []
    for _ in range(count):
        props = _build_clone_props(node, original_sf, copy_version)
        new_sfs.append(await _create_clone_node(node, props))
    return new_sfs


async def dynamic_replicate_node(
    copy_sf: int, copy_props: dict, copy_version: str, *, reuse_precloned: bool = False,
) -> list[int]:
    """动态裂变节点（推理阶段给 db_dynamic_source 用）。

    执行 db_dynamic_source 查询，multi=true 且返回多行时裂变：当前副本映射第一行，
    其余行新增克隆副本（每份映射对应行数据）。非 multi / 单行 / 无结果时返回 [copy_sf]。

    与 clone_node_multi 的区别：用副本节点当前 props（含 precondition 复制的上游值，如 XMBM）
    作为查询参数，而非原始节点 props。
    """
    multi, _ = parse_multi_instance(copy_props)
    if reuse_precloned and multi and copy_props.get("ontoL_db_dynamic_source_val"):
        existing = await get_clones_by_source_id(copy_version, copy_props.get("source_id"))
        if existing:
            return existing
    result = await _query_dynamic_source(copy_props)
    if result is None:
        # 无配置（db_dynamic_source 空 / db_code 或 query 为空）→ 不阻断，返回自身
        return [copy_sf]
    rows, mapping = result
    if not rows:
        # [FEAT] 有配置但查询返回空数据 → 抛异常，由调用方按 precondition 一致逻辑阻断（自身04 + 级联下游04）
        raise GraphQueryError("未查询到数据")

    # 非 multi 或单行 → 映射到当前副本（复用 resolve_dynamic_source 的单行映射语义）
    if not multi or len(rows) <= 1:
        changes = {"ontoL_db_dynamic_source_val": json.dumps(rows, ensure_ascii=False, default=str)}
        if rows and isinstance(rows[0], dict):
            changes.update(_dynamic_row_changes(rows[0], mapping))
        await update_node_props(copy_sf, changes, allow_null=True)
        return [copy_sf]

    # 多行裂变：第一份复用当前副本，其余新增克隆
    original_sf = _normalize_copy_source_snowflake(copy_props.get("source_id"))
    node = await get_node(original_sf)
    if node is None:
        return [copy_sf]

    new_sfs: list[int] = [copy_sf]
    # 第一行映射到当前副本
    first_row = rows[0]
    first_changes = {"ontoL_db_dynamic_source_val": json.dumps(first_row, ensure_ascii=False, default=str)}
    first_changes.update(_dynamic_row_changes(first_row, mapping))
    await update_node_props(copy_sf, first_changes, allow_null=True)

    # 其余行新增克隆副本
    for row in rows[1:]:
        props = _build_clone_props(node, original_sf, copy_version)
        # 继承 precondition 复制的上游值（如 XMBM）——保留非空的动态值
        for k, v in copy_props.items():
            if k in ("snowflake_id", "ontoL_snowflake_id", "copy_version", "source_id",
                     "ontoL_source_id", "copy_state", "ontoL_copy_state", "ontoL_db_dynamic_source_val"):
                continue
            if v is not None and str(v).strip() != "":
                props[k] = v
        props["ontoL_db_dynamic_source_val"] = json.dumps(row, ensure_ascii=False, default=str)
        props.update(_dynamic_row_changes(row, mapping))
        new_sfs.append(await _create_clone_node(node, props))

    return new_sfs


async def api_replicate_node(copy_sf: int, copy_props: dict, copy_version: str) -> list[int]:
    """Resolve an API source on a copy and expand one copy per response row if configured."""
    from business.datamanage.api_dynamic_source import query_api_dynamic_source

    result = await query_api_dynamic_source(copy_props)
    if result is None:
        return [copy_sf]
    rows, mapping = result
    if not rows:
        raise GraphQueryError("动态接口未返回数据")
    multi, _ = parse_multi_instance(copy_props, "api_dynamic_source")
    if not multi or len(rows) == 1:
        changes = {"ontoL_api_dynamic_source_val": json.dumps(rows, ensure_ascii=False, default=str)}
        if isinstance(rows[0], dict):
            changes.update(_dynamic_row_changes(rows[0], mapping, "api_dynamic_source"))
        await update_node_props(copy_sf, changes, allow_null=True)
        return [copy_sf]

    original_sf = _normalize_copy_source_snowflake(copy_props.get("source_id"))
    original = await get_node(original_sf)
    if original is None:
        raise GraphQueryError(f"动态接口裂变的原始节点不存在: {original_sf}")

    new_sfs = [copy_sf]
    for index, row in enumerate(rows):
        changes = {"ontoL_api_dynamic_source_val": json.dumps(row, ensure_ascii=False, default=str)}
        if isinstance(row, dict):
            changes.update(_dynamic_row_changes(row, mapping, "api_dynamic_source"))
        if index == 0:
            await update_node_props(copy_sf, changes, allow_null=True)
            continue
        new_props = _build_clone_props(original, original_sf, copy_version)
        for key, value in copy_props.items():
            if key not in {"snowflake_id", "ontoL_snowflake_id", "copy_version",
                           "source_id", "ontoL_source_id", "copy_state", "ontoL_copy_state",
                           "ontoL_api_dynamic_source_val"} and value is not None and str(value).strip():
                new_props[key] = value
        new_props.update(changes)
        new_sfs.append(await _create_clone_node(original, new_props))
    return new_sfs


async def clone_edge(
    src_sf: int,
    tgt_sf: int,
    rel_type: str,
    rel_props: dict,
    *,
    source_id: int | str,
    copy_version: str = "",
) -> int:
    """副本节点间建边（端点用 snowflake_id）。source_id=原始边的 snowflake_id。

    与 clone_node 完全一致：强制分配新 snowflake_id、copy_state 默认待处理、填充标准边字段。
    """
    from business.tool.snowflake import next_snowflake_id
    props = dict(rel_props or {})
    for code in _SYSTEM_REASONING_RESULTS:
        props.pop(code, None)
    source_id = _normalize_copy_source_snowflake(source_id)

    # 防护：禁止克隆已有 copy_version 的边（防止副本污染扩散）
    if props.get("copy_version") and str(props["copy_version"]).strip():
        raise GraphQueryError(
            f"clone_edge 拒绝克隆副本边: rel_type={rel_type}, "
            f"该边已有 copy_version={props['copy_version']}，请用原始边 snowflake_id")
    # 强制分配新的 snowflake_id（原始边 ID 只进 source_id 追溯，不复用；单例保证唯一）
    props["snowflake_id"] = next_snowflake_id()
    props["ontoL_snowflake_id"] = props["snowflake_id"]
    props["copy_version"] = copy_version
    props["source_id"] = source_id
    props["ontoL_source_id"] = source_id
    props["copy_state"] = INFERENCE_STATE_DEFAULT
    # 填充标准边字段默认值
    for f in ("description", "condition", "condition_val", "condition_msg",
              "execution", "execution_val", "execution_msg", "impacted_by"):
        props.setdefault(PREFIX + f, "")
    props = _sync_copy_state(props)
    driver = await get_driver()
    async with driver.session() as session:
        exist = await session.run(
            "MATCH (a)-[r:`" + rel_type + "`]->(b) WHERE a.snowflake_id=$src AND b.snowflake_id=$tgt "
            "AND a.copy_version=$cv AND b.copy_version=$cv "
            "RETURN r.snowflake_id AS rsf",
            src=src_sf, tgt=tgt_sf, cv=copy_version)
        exist_rec = await exist.single()
        if exist_rec and exist_rec["rsf"] is not None:
            props["snowflake_id"] = exist_rec["rsf"]
            props["ontoL_snowflake_id"] = exist_rec["rsf"]
            await session.run(
                "MATCH ()-[r]->() WHERE r.snowflake_id=$rsf SET r += $props",
                rsf=exist_rec["rsf"], props=props)
        elif exist_rec:
            # 旧边存在但无 snowflake_id → 补写
            await session.run(
                "MATCH (a)-[r:`" + rel_type + "`]->(b) WHERE a.snowflake_id=$src AND b.snowflake_id=$tgt "
                "AND a.copy_version=$cv AND b.copy_version=$cv SET r += $props",
                src=src_sf, tgt=tgt_sf, cv=copy_version, props=props)
        else:
            await session.run(
                "MATCH (a), (b) WHERE a.snowflake_id=$src AND b.snowflake_id=$tgt "
                "AND a.copy_version=$cv AND b.copy_version=$cv "
                f"CREATE (a)-[r:`{rel_type}`]->(b) SET r = $props",
                src=src_sf, tgt=tgt_sf, cv=copy_version, props=props)
    return props["snowflake_id"]


async def update_node_props(node_sf: int, props: dict, *, allow_null: bool = False) -> None:
    """增量合并节点属性（按 snowflake_id），全量写入不过滤。"""
    props = _sync_copy_state({k: v for k, v in (props or {}).items() if allow_null or v is not None})
    if not props:
        return
    driver = await get_driver()
    async with driver.session() as session:
        await session.run("MATCH (n) WHERE n.snowflake_id = $sf SET n += $props", sf=node_sf, props=props)


async def update_edge_props(edge_sf: int, props: dict) -> None:
    """更新副本边的属性（按 snowflake_id），全量写入不过滤。"""
    props = _sync_copy_state({k: v for k, v in (props or {}).items() if v is not None})
    if not props:
        return
    driver = await get_driver()
    async with driver.session() as session:
        await session.run("MATCH ()-[r]->() WHERE r.snowflake_id = $sf SET r += $props", sf=edge_sf, props=props)


# ═══════════════════════════════════════════════════════════════
# 属性继承（纯数据操作）
# ═══════════════════════════════════════════════════════════════

def merge_inherited_props(ancestor_levels: list[list[dict]], seed: dict) -> tuple[dict, bool]:
    """层级属性合并：顶层祖先 → 逐层向下传递，种子节点最高优先级。

    同层多节点：同名同值才继承，不同值→冲突（不继承，has_conflict=True）。
    下层覆盖上层同名属性。

    ancestor_levels: [[曾祖父], [祖父], [父]]
    Returns: (merged_props, has_conflict)
    """
    _skip = {"snowflake_id", "source_id", "copy_version", "id", "create_time", "update_time"}
    has_conflict = False
    merged = {}

    for level in ancestor_levels:
        if not level:
            continue
        # 收集本层 props（跳过系统字段）
        if len(level) == 1:
            level_props = {k: v for k, v in level[0].get("props", {}).items()
                          if v is not None and v != "" and k not in _skip}
        else:
            # 多节点取交集
            level_props = {}
            all_keys = set()
            for node in level:
                for k, v in node.get("props", {}).items():
                    if v is not None and v != "" and k not in _skip:
                        all_keys.add(k)
            for k in all_keys:
                vals = set()
                for node in level:
                    v = node.get("props", {}).get(k)
                    if v is not None and v != "":
                        vals.add(v)
                if len(vals) == 1:
                    level_props[k] = vals.pop()
                else:
                    has_conflict = True  # 同层平级祖父互斥

        # 下层覆盖上层
        merged.update(level_props)

    # 种子节点覆盖（最高优先级）
    for k, v in seed.get("props", {}).items():
        if v is not None and v != "":
            merged[k] = v
    return merged, has_conflict


# ═══════════════════════════════════════════════════════════════
# 推理链遍历 — 全链路 snowflake
# ═══════════════════════════════════════════════════════════════

async def walk_inference_chain(
    node_sf: int,
    result: list[dict],
    visited: set[int],
    max_depth: int | None = None,
    current_depth: int = 0,
) -> None:
    """沿推理边递归下探原始图，收集下游节点。全链路 snowflake_id。"""
    if node_sf in visited:
        return
    if max_depth is not None and current_depth >= max_depth:
        return
    visited.add(node_sf)
    records = await get_outgoing_inference_edges(node_sf)
    for r in records:
        ds = {"id": r["id"], "labels": r["labels"], "props": r["props"]}
        result.append(ds)
        await walk_inference_chain(r["id"], result, visited, max_depth, current_depth + 1)


# ═══════════════════════════════════════════════════════════════
# 副本空间关系查询与遍历 — 全链路 snowflake
# ═══════════════════════════════════════════════════════════════

async def get_clone_outgoing_inference_edges(copy_version: str, clone_sf: int) -> list[dict]:
    """查副本节点的所有出边（所有边类型均参与推理，全链路 snowflake）。"""
    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(
            "MATCH (a)-[r]->(b) WHERE a.snowflake_id = $sf AND a.copy_version = $cv "
            "AND b.copy_version = $cv "
            "RETURN b.snowflake_id AS target_sf, r.snowflake_id AS edge_sf, type(r) AS rel_type, "
            "labels(b) AS target_labels, properties(b) AS target_props, properties(r) AS rel_props",
            sf=clone_sf, cv=copy_version)
        return [{"target_sf": r["target_sf"], "edge_sf": r["edge_sf"],
                 "rel_type": r["rel_type"], "rel_props": _auto_props(dict(r["rel_props"])),
                 "target_labels": r["target_labels"], "target_props": _auto_props(dict(r["target_props"]))}
                for r in await result.data()]


async def walk_inference_chain_in_copy(
    copy_version: str,
    clone_sf: int,
    result: list[int],
    visited: set[int],
    max_depth: int | None = None,
    current_depth: int = 0,
    max_nodes: int = 0,
) -> None:
    """在副本空间中沿推理边遍历，收集下游副本节点 snowflake_id。"""
    if clone_sf in visited:
        return
    if max_depth is not None and current_depth >= max_depth:
        return
    if max_nodes > 0 and len(result) >= max_nodes:
        return
    visited.add(clone_sf)
    edges = await get_clone_outgoing_inference_edges(copy_version, clone_sf)
    for e in edges:
        if max_nodes > 0 and len(result) >= max_nodes:
            return
        result.append(e["target_sf"])
        await walk_inference_chain_in_copy(copy_version, e["target_sf"], result, visited, max_depth, current_depth + 1, max_nodes)


# ═══════════════════════════════════════════════════════════════
# Cypher 裸执行
# ═══════════════════════════════════════════════════════════════

async def run_cypher(query: str, params: dict = None) -> dict:
    """执行 Cypher 语句，返回结构化结果。"""
    import time
    q = query.strip()
    q_upper = q.upper()
    is_write = any(kw in q_upper for kw in (" SET ", " CREATE ", " MERGE ", " DELETE ", " REMOVE ", " DETACH "))
    start = time.perf_counter()
    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(q, params or {})
        records = []
        async for rec in result:
            if len(records) >= 500:
                records.append({"__truncated__": True, "note": "超过500条，已截断"})
                break
            records.append(dict(rec))
        summary = await result.consume()
    elapsed = (time.perf_counter() - start) * 1000
    out = {"ok": True, "query_type": "write" if is_write else "read", "row_count": len(records), "elapsed_ms": round(elapsed, 1)}
    if summary and summary.counters:
        out["counters"] = {
            "nodes_created": summary.counters.nodes_created,
            "nodes_deleted": summary.counters.nodes_deleted,
            "relationships_created": summary.counters.relationships_created,
            "relationships_deleted": summary.counters.relationships_deleted,
            "properties_set": summary.counters.properties_set,
            "labels_added": summary.counters.labels_added,
        }
    if records:
        out["records"] = records
    return out


# ═══════════════════════════════════════════════════════════════
# 通用图操作（upload / 导入公用）
# ═══════════════════════════════════════════════════════════════

async def search_nodes_by_names(names: list[str]) -> dict[str, dict]:
    """按 name 批量查节点。返回 {name: {snowflake_id, labels, props}}。"""
    if not names:
        return {}
    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(
            "MATCH (n) WHERE n.name IN $names "
            "RETURN n.name AS name, labels(n) AS labels, properties(n) AS props, n.snowflake_id AS sf",
            names=names,
        )
        nodes: dict[str, dict] = {}
        for record in await result.data():
            nm = record["name"]
            if nm:
                nodes[nm] = {
                    "snowflake_id": record["sf"],
                    "labels": record["labels"],
                    "props": _auto_props(dict(record["props"])),
                }
        return nodes


async def search_edges_by_names(names: list[str]) -> dict[tuple, dict]:
    """查指定名称节点之间的所有边。返回 {(subj, pred, obj): {props}}。"""
    if not names:
        return {}
    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(
            "MATCH (a)-[r]->(b) WHERE a.name IN $names AND b.name IN $names "
            "RETURN a.name AS subj, type(r) AS pred, b.name AS obj, properties(r) AS props",
            names=names,
        )
        edges: dict[tuple, dict] = {}
        for record in await result.data():
            subj, pred, obj = record["subj"] or "", record["pred"] or "", record["obj"] or ""
            if subj and obj and pred:
                edges[(subj, pred, obj)] = {"props": _auto_props(dict(record["props"]))}
        return edges


async def merge_node(name: str, props: dict, ont_type: str, labels: list[str] | None = None) -> None:
    """MERGE 节点 — 按 name 匹配。"""
    # 只过滤 None（Memgraph 不支持 null 属性），保留空字符串字段——
    # 字段骨架需完整，如「生成本体」时默认值为空的自定义字段仍要保留 key（历史教训：PJID 被 `v != ""` 误删）
    clean = {k: v for k, v in (props or {}).items() if v is not None}
    clean["name"] = name
    clean["ont_type"] = ont_type
    clean["domain"] = (props or {}).get("domain", "")
    label_list = list(labels or [])
    label_str = ":".join(label_list) if label_list else ""
    set_labels = f" SET n:{label_str}" if label_str else ""
    driver = await get_driver()
    async with driver.session() as session:
        await session.run(
            f"MERGE (n {{name: $name}}) SET n += $props SET n.ont_type = $ont_type{set_labels}",
            name=name, props=clean, ont_type=ont_type,
        )


async def upsert_generated_base_node(
    name: str,
    source_id: str,
    props: dict,
    ont_type: str,
    labels: list[str] | None = None,
) -> bool | None:
    """按资产 ``source_id`` 新建或更新原始图节点。

    只查询 ``copy_version`` 为空的节点，副本既不会命中，也不会被更新。旧版本生成的
    原始节点没有 ``source_id``，首次同步时按 ``template_id`` 兼容匹配并补齐溯源键。

    Returns:
        ``True`` 表示创建，``False`` 表示更新，``None`` 表示版本未变、跳过。
    """
    if not (source_id or "").strip():
        raise ValueError("source_id 不能为空")
    clean = {key: value for key, value in (props or {}).items() if value is not None}
    generated_key = f"generated-node:{source_id}"
    clean["name"] = name
    clean["source_id"] = source_id
    clean["ontoL_source_id"] = source_id
    if clean.get("snowflake_id") is not None:
        clean["ontoL_snowflake_id"] = clean["snowflake_id"]
    clean["generated_key"] = generated_key
    clean["template_id"] = clean.get("template_id") or source_id
    clean["ont_type"] = ont_type
    clean["domain"] = (props or {}).get("domain", "")
    label_list = list(labels or [])
    label_str = ":".join(label_list) if label_list else ""
    set_labels = f" SET n:{label_str}" if label_str else ""
    async with _generated_session() as session:
        # 仅迁移有可验证数字旧溯源的原始节点；空溯源可能是人工资产，不能自动接管。
        existing_result = await session.run(
            "MATCH (n) "
            "WHERE (n.copy_version IS NULL OR n.copy_version = '') "
            "AND (n.source_id = $source_id OR "
            "(n.template_id = $template_id AND n.generated_key IS NULL "
            "AND toString(n.source_id) =~ '^[1-9][0-9]*$')) "
            "WITH n LIMIT 2 RETURN collect(n.snowflake_id) AS snowflake_ids, "
            "collect(n.version) AS versions, collect(n.generated_key) AS generated_keys",
            source_id=source_id,
            template_id=clean["template_id"],
        )
        existing_record = await existing_result.single()
        existing_ids = list(existing_record["snowflake_ids"]) if existing_record else []
        if len(existing_ids) > 1:
            raise GraphQueryError(
                f"资产 source_id={source_id} 匹配到多个历史原始节点，拒绝自动迁移"
            )
        if existing_ids:
            if (existing_record.get("generated_keys") == [generated_key]
                    and existing_record.get("versions") == [clean.get("version")]):
                return None
            clean["snowflake_id"] = existing_ids[0]
            clean["ontoL_snowflake_id"] = existing_ids[0]
            result = await session.run(
                f"MATCH (n) WHERE n.snowflake_id = $snowflake_id "
                "AND (n.copy_version IS NULL OR n.copy_version = '') "
                f"SET n = $props{set_labels} SET n:GeneratedOntology "
                "RETURN n.snowflake_id AS snowflake_id",
                snowflake_id=existing_ids[0],
                props=clean,
            )
            await result.consume()
            return False

        # generated_key 的数据库唯一约束使此 MERGE 在多 worker 下保持单一原始节点。
        result = await session.run(
            f"MERGE (n:GeneratedOntology {{generated_key: $generated_key}}) "
            f"ON CREATE SET n = $props, n.__generated_created = true "
            f"ON MATCH SET n = $props, n.__generated_created = false "
            f"WITH n, n.__generated_created AS created REMOVE n.__generated_created "
            f"{set_labels} RETURN created, n.snowflake_id AS snowflake_id",
            generated_key=generated_key, props=clean,
        )
        record = await result.single()
        return bool(record and record["created"])


async def merge_edge_by_name(subj_name: str, obj_name: str, edge_type: str, props: dict) -> None:
    """MATCH 两端节点 (by name) → MERGE 边 → SET 属性。"""
    clean = {k: v for k, v in (props or {}).items() if v is not None and v != ""}
    safe_type = edge_type.replace("`", "")
    driver = await get_driver()
    async with driver.session() as session:
        await session.run(
            f"MATCH (a {{name: $subj}}) MATCH (b {{name: $obj}}) "
            f"MERGE (a)-[r:`{safe_type}`]->(b) SET r += $props",
            subj=subj_name, obj=obj_name, props=clean,
        )


async def upsert_generated_base_edge(
    source_id: str,
    subj_source_id: str,
    obj_source_id: str,
    edge_type: str,
    props: dict,
) -> bool | None:
    """按稳定资产关系键新建或更新一条原始图边。

    边及两端节点都限定在原始空间。副本边的 ``source_id`` 记录原始边雪花 ID，
    因而绝不会进入本函数的匹配范围。

    Returns:
        ``True`` 表示创建，``False`` 表示更新，``None`` 表示版本未变、跳过。
    """
    if not (source_id or "").strip():
        raise ValueError("边 source_id 不能为空")
    generated_key = f"generated-edge:{source_id}"
    clean = {key: value for key, value in (props or {}).items() if value is not None}
    clean["source_id"] = source_id
    clean["ontoL_source_id"] = source_id
    if clean.get("snowflake_id") is not None:
        clean["ontoL_snowflake_id"] = clean["snowflake_id"]
    clean["generated_key"] = generated_key
    safe_type = edge_type.replace("`", "")
    async with _generated_session() as session:
        existing_result = await session.run(
            "MATCH (a)-[r]->(b) "
            "WHERE (a.copy_version IS NULL OR a.copy_version = '') "
            "AND (b.copy_version IS NULL OR b.copy_version = '') "
            "AND (r.copy_version IS NULL OR r.copy_version = '') "
            "AND (r.source_id = $source_id OR "
            "(r.generated_key IS NULL "
            "AND type(r) = $edge_type "
            "AND toString(r.source_id) =~ '^[1-9][0-9]*$' "
            "AND toString(a.source_id) = toString($subj_source_id) "
            "AND toString(b.source_id) = toString($obj_source_id))) "
            "WITH r, a, b LIMIT 2 "
            "RETURN collect([r.snowflake_id, type(r), a.source_id, b.source_id, "
            "r.version, r.generated_key]) AS matches",
            source_id=source_id,
            subj_source_id=subj_source_id,
            obj_source_id=obj_source_id,
            edge_type=safe_type,
        )
        existing_record = await existing_result.single()
        matches = list(existing_record["matches"]) if existing_record else []
        if len(matches) > 1:
            raise GraphQueryError(
                f"关系 source_id={source_id} 匹配到多个历史原始边，拒绝自动迁移"
            )
        existing = None
        if matches:
            match = matches[0]
            existing = {
                "snowflake_id": match[0], "edge_type": match[1],
                "subject_source_id": match[2], "object_source_id": match[3],
                "version": match[4] if len(match) > 4 else None,
                "generated_key": match[5] if len(match) > 5 else None,
            }

        if existing:
            # 关系类型或端点变化时重建该条原始边；旧副本边不会受到影响。
            same_shape = (
                existing["edge_type"] == safe_type
                and str(existing["subject_source_id"] or subj_source_id) == str(subj_source_id)
                and str(existing["object_source_id"] or obj_source_id) == str(obj_source_id)
            )
            if same_shape:
                if (existing["generated_key"] == generated_key
                        and existing["version"] == clean.get("version")):
                    return None
                clean["snowflake_id"] = existing["snowflake_id"]
                clean["ontoL_snowflake_id"] = existing["snowflake_id"]
                result = await session.run(
                    "MATCH ()-[r]->() WHERE r.snowflake_id = $snowflake_id "
                    "AND (r.copy_version IS NULL OR r.copy_version = '') "
                    "SET r = $props RETURN r.snowflake_id AS snowflake_id",
                    snowflake_id=existing["snowflake_id"],
                    props=clean,
                )
                await result.consume()
                return False
            deleted = await session.run(
                "MATCH ()-[r]->() WHERE r.snowflake_id = $snowflake_id "
                "AND (r.copy_version IS NULL OR r.copy_version = '') DELETE r",
                snowflake_id=existing["snowflake_id"],
            )
            await deleted.consume()

        # 锁节点与 generated_key 的唯一约束让不同 worker 对同一资产关系串行写入。
        result = await session.run(
            f"MERGE (lock:OntologyGenerationLock {{generated_key: $generated_key}}) "
            "ON CREATE SET lock.created_at = timestamp() "
            "SET lock.updated_at = timestamp() "
            "WITH lock "
            "MATCH (a:GeneratedOntology {generated_key: $subject_key}) "
            "MATCH (b:GeneratedOntology {generated_key: $object_key}) "
            f"MERGE (a)-[r:`{safe_type}` {{generated_key: $generated_key}}]->(b) "
            "ON CREATE SET r = $props, r.__generated_created = true "
            "ON MATCH SET r = $props, r.__generated_created = false "
            "WITH r, r.__generated_created AS created REMOVE r.__generated_created "
            "RETURN created, r.snowflake_id AS snowflake_id",
            generated_key=generated_key,
            subject_key=f"generated-node:{subj_source_id}",
            object_key=f"generated-node:{obj_source_id}",
            props=clean,
        )
        record = await result.single()
        if record is None:
            raise ValueError("原始图边的端点不存在，无法生成关系")
        return bool(record["created"])


async def delete_generated_base_edge(source_id: str) -> bool:
    """删除一条已解除资产关系对应的原始边，绝不触及副本。"""
    async with _generated_session() as session:
        result = await session.run(
            "MATCH (a)-[r]->(b) "
            "WHERE (a.copy_version IS NULL OR a.copy_version = '') "
            "AND (b.copy_version IS NULL OR b.copy_version = '') "
            "AND (r.copy_version IS NULL OR r.copy_version = '') "
            "AND r.source_id = $source_id DELETE r",
            source_id=source_id,
        )
        summary = await result.consume()
        return bool(summary.counters.relationships_deleted)


async def delete_stale_generated_base_edges(
    source_prefix: str, expected_source_ids: set[str],
) -> int:
    """删除指定生成边族中已不再由资产声明的原始边，绝不删除节点或副本。"""
    async with _generated_session() as session:
        result = await session.run(
            "MATCH (a)-[r]->(b) "
            "WHERE (a.copy_version IS NULL OR a.copy_version = '') "
            "AND (b.copy_version IS NULL OR b.copy_version = '') "
            "AND (r.copy_version IS NULL OR r.copy_version = '') "
            "AND r.source_id STARTS WITH $source_prefix "
            "AND NOT r.source_id IN $expected_source_ids "
            "DELETE r",
            source_prefix=source_prefix,
            expected_source_ids=sorted(expected_source_ids),
        )
        summary = await result.consume()
        return summary.counters.relationships_deleted


async def count_nodes() -> int:
    """统计图中全部节点数量。"""
    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run("MATCH (n) RETURN count(n) AS cnt")
        record = await result.single()
        return record["cnt"] if record else 0


async def traverse_neighbors(node_sf: int, depth: int = 5) -> list[dict]:
    """多跳遍历节点邻居（snowflake_id）。"""
    depth = max(1, min(depth, 5))
    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(
            f"""
            MATCH (n) WHERE n.snowflake_id = $sf
            OPTIONAL MATCH path = (n)-[*1..{depth}]-(m)
            WITH n, m, relationships(path) AS rels, length(path) AS dist
            WHERE m IS NOT NULL
            RETURN collect(DISTINCT {{
                path_length: dist,
                target_name: m.name,
                target_type: m.type,
                relation: type(rels[0]),
                relation_type: rels[0].type
            }}) AS neighbors
            """,
            sf=node_sf,
        )
        record = await result.single()
        return record["neighbors"] if record and record["neighbors"] else []
