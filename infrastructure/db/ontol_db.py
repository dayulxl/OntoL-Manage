"""
ontoL_db.py — 图数据库通用查询接口
-----------------------------------
提供图数据库查询接口。调用方传参拿数据，不写 Cypher。

用法：from infrastructure.db.ontol_db import queryNodes; nodes = await queryNodes({"name": "容器", "ont_type": "M_ENTITY"}); await queryNodes({"snowflake_id": 123}, exact=True)
"""

from typing import Optional, Union

from common.utils.logger import get_logger

logger = get_logger(__name__)

# ── Cypher 参数安全白名单（只允许这些 key 出现在 WHERE 中）──
_ALLOWED_KEYS = {
    "snowflake_id", "name", "code", "ont_type", "source_id",
    "copy_version", "title", "ontoL_description", "ontoL_synonym", "ontoL_query_variant",
}

# ── 需要模糊匹配的 key（其余走精确匹配）──
_FUZZY_KEYS = {"name", "code", "title", "ontoL_description", "ontoL_synonym", "ontoL_query_variant"}


async def queryNodes(
    conditions: dict[str, Union[str, int, float]],
    *,
    exact: bool = False,
    limit: int = 50,
    orderBy: str = "name",
    baseOnly: bool = True,
) -> list[dict]:
    """通用图节点查询 — 传条件拿数据。

    Args:
        conditions: 查询条件，如 {"name": "容器", "ont_type": "M_ENTITY"}
                    支持多个条件 AND 组合；值传字符串走模糊匹配（name/code），数值走精确
        exact:     True=所有条件精确匹配，False=文本字段模糊匹配
        limit:      返回上限，默认 50
        orderBy:    排序字段，默认 name
        baseOnly:   True=仅查原始数据（无 copy_version 属性），False=全查

    Returns:
        [{snowflake_id, name, ont_type, labels, properties}, ...]

    Examples:
        # 按名称查
        nodes = await queryNodes({"name": "容器数据表"})

        # 按类型查
        nodes = await queryNodes({"ont_type": "M_BEHAVIOR"}, limit=200)

        # 按名称+类型
        nodes = await queryNodes({"name": "校验", "ont_type": "M_RULE"})

        # 精确查
        nodes = await queryNodes({"snowflake_id": 869266704004419584}, exact=True)
    """
    if not conditions:
        raise ValueError("conditions 不能为空，至少给一个条件")

    from infrastructure.graph.neo4j import get_driver

    # 构建 WHERE 子句
    wheres: list[str] = []
    params: dict = {"limit": limit}

    for i, (key, val) in enumerate(conditions.items()):
        # ── 安全校验 ──
        if key not in _ALLOWED_KEYS:
            raise ValueError(f"不支持的查询字段: {key}，允许: {_ALLOWED_KEYS}")

        pName = f"p{i}"
        params[pName] = val

        # ── 数值字段 → 精确匹配 ──
        if isinstance(val, (int, float)):
            wheres.append(f"n.{key} = ${pName}")
            continue

        # ── 文本字段 → 精确 or 模糊 ──
        valStr = str(val)
        if exact:
            wheres.append(f"n.{key} = ${pName}")
        elif key in _FUZZY_KEYS:
            wheres.append(f"toLower(n.{key}) CONTAINS toLower(${pName})")
        else:
            wheres.append(f"n.{key} = ${pName}")

    # ── 原始数据过滤 ──
    if baseOnly:
        wheres.append("(n.copy_version IS NULL OR n.copy_version = '')")

    # ── 排序字段白名单 ──
    orderKey = orderBy if orderBy in _ALLOWED_KEYS else "name"

    driver = await get_driver()
    async with driver.session() as session:
        cypher = (
            f"MATCH (n) "
            f"WHERE {' AND '.join(wheres)} "
            f"RETURN n.snowflake_id AS snowflake_id, "
            f"       n.name AS name, "
            f"       n.ont_type AS ont_type, "
            f"       labels(n) AS labels, "
            f"       properties(n) AS properties "
            f"ORDER BY n.{orderKey} "
            f"LIMIT $limit"
        )
        result = await session.run(cypher, **params)
        return [dict(rec) async for rec in result]


async def findNodeByName(name: str, limit: int = 10) -> list[dict]:
    """按节点 name 属性模糊查询图数据库（原始数据，不含副本）。

    Args:
        name:  节点名称关键词（模糊匹配）
        limit: 返回数量上限，默认 10

    Returns:
        [{snowflake_id, name, ont_type, labels, properties}, ...]
    """
    from infrastructure.graph.neo4j import get_driver

    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(
            "MATCH (n) "
            "WHERE (n.copy_version IS NULL OR n.copy_version = '') "
            "  AND toLower(n.name) CONTAINS toLower($name) "
            "RETURN n.snowflake_id AS snowflake_id, "
            "       n.name AS name, "
            "       n.ont_type AS ont_type, "
            "       labels(n) AS labels, "
            "       properties(n) AS properties "
            "ORDER BY n.name "
            "LIMIT $limit",
            name=name, limit=limit,
        )
        return [dict(rec) async for rec in result]


async def getNodeByName(name: str) -> Optional[dict]:
    """按节点 name 精确查询图数据库（原始数据，不含副本）。

    Args:
        name: 节点名称（精确匹配）

    Returns:
        {snowflake_id, name, ont_type, labels, properties} 或 None
    """
    from infrastructure.graph.neo4j import get_driver

    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(
            "MATCH (n) "
            "WHERE (n.copy_version IS NULL OR n.copy_version = '') "
            "  AND n.name = $name "
            "RETURN n.snowflake_id AS snowflake_id, "
            "       n.name AS name, "
            "       n.ont_type AS ont_type, "
            "       labels(n) AS labels, "
            "       properties(n) AS properties "
            "LIMIT 1",
            name=name,
        )
        rec = await result.single()
        return dict(rec) if rec else None


async def findNodeByCode(code: str, limit: int = 10) -> list[dict]:
    """按节点 code 属性模糊查询图数据库（原始数据，不含副本）。

    Args:
        code:  节点编码关键词（模糊匹配）
        limit: 返回数量上限，默认 10

    Returns:
        [{snowflake_id, name, ont_type, labels, properties}, ...]
    """
    from infrastructure.graph.neo4j import get_driver

    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(
            "MATCH (n) "
            "WHERE (n.copy_version IS NULL OR n.copy_version = '') "
            "  AND toLower(n.code) CONTAINS toLower($code) "
            "RETURN n.snowflake_id AS snowflake_id, "
            "       n.name AS name, "
            "       n.code AS code, "
            "       n.ont_type AS ont_type, "
            "       labels(n) AS labels, "
            "       properties(n) AS properties "
            "ORDER BY n.code "
            "LIMIT $limit",
            code=code, limit=limit,
        )
        return [dict(rec) async for rec in result]


async def findNodeByOntType(ontType: str, limit: int = 50) -> list[dict]:
    """按 ont_type 精确查询图数据库（原始数据，不含副本）。

    Args:
        ontType: 本体类型编码（如 M_ENTITY, M_BEHAVIOR）
        limit:   返回数量上限，默认 50

    Returns:
        [{snowflake_id, name, ont_type, labels, properties}, ...]
    """
    from infrastructure.graph.neo4j import get_driver

    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(
            "MATCH (n) "
            "WHERE (n.copy_version IS NULL OR n.copy_version = '') "
            "  AND n.ont_type = $ot "
            "RETURN n.snowflake_id AS snowflake_id, "
            "       n.name AS name, "
            "       n.ont_type AS ont_type, "
            "       labels(n) AS labels, "
            "       properties(n) AS properties "
            "ORDER BY n.name "
            "LIMIT $limit",
            ot=ontType, limit=limit,
        )
        return [dict(rec) async for rec in result]


async def queryByName(keyword: str, limit: int = 20) -> dict:
    """按关键词搜索图数据库，匹配节点 name / synonym / query_variant 三个属性，
    返回节点及其关联关系。

    Args:
        keyword: 搜索关键词（模糊匹配）
        limit:   返回节点数量上限，默认 20

    Returns:
        {"nodes": [{snowflake_id, name, ont_type, labels, properties}, ...],
         "edges":  [{snowflake_id, type, source_sf, target_sf, properties}, ...]}
    """
    from infrastructure.graph.neo4j import get_driver

    driver = await get_driver()
    kw = keyword.lower()
    async with driver.session() as session:
        # 查匹配节点（name / synonym / query_variant 三字段模糊匹配）
        nodeResult = await session.run(
            "MATCH (n) "
            "WHERE (n.copy_version IS NULL OR n.copy_version = '') "
            "  AND (toLower(n.name) CONTAINS $kw "
            "    OR toLower(n.ontoL_synonym) CONTAINS $kw "
            "    OR toLower(n.ontoL_query_variant) CONTAINS $kw) "
            "RETURN n.snowflake_id AS snowflake_id, "
            "       n.name AS name, "
            "       n.ont_type AS ont_type, "
            "       labels(n) AS labels, "
            "       properties(n) AS properties "
            "ORDER BY n.name "
            "LIMIT $limit",
            kw=kw, limit=limit,
        )
        nodes = [dict(rec) for rec in await nodeResult.data()]

        if not nodes:
            return {"nodes": [], "edges": []}

        # 收集所有匹配节点 sf ，查它们之间的边
        nodeSfs = [n["snowflake_id"] for n in nodes]
        edgeResult = await session.run(
            "UNWIND $sfs AS sf "
            "MATCH (a {snowflake_id: sf})-[e]-(b) "
            "WHERE (e.copy_version IS NULL OR e.copy_version = '') "
            "  AND (b.copy_version IS NULL OR b.copy_version = '') "
            "  AND b.snowflake_id IN $sfs "
            "RETURN DISTINCT e.snowflake_id AS snowflake_id, "
            "       type(e) AS type, "
            "       a.snowflake_id AS source_sf, "
            "       b.snowflake_id AS target_sf, "
            "       properties(e) AS properties",
            sfs=nodeSfs,
        )
        edges = [dict(rec) for rec in await edgeResult.data()]

        return {"nodes": nodes, "edges": edges}
