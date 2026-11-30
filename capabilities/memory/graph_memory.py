"""
图记忆管理 — 全链路 snowflake_id（返回给前端时强制 string，避免 JS int53 精度丢失）
"""
from typing import Any, Optional
from neo4j._async.driver import AsyncDriver
from common.exceptions.base import InfrastructureError
from business.tool.dateUtils import DateUtils


class GraphMemory:

    def __init__(self, driver: AsyncDriver):
        self._driver = driver

    # ── Schema ──

    async def get_schema(self) -> dict:
        async with self._driver.session() as session:
            labels_result = await session.run("MATCH (n) UNWIND labels(n) AS label RETURN DISTINCT label")
            labels = [r["label"] async for r in labels_result]
            rels_result = await session.run("MATCH ()-[r]->() RETURN DISTINCT type(r) AS t")
            rel_types = [r["t"] async for r in rels_result]
            nc = (await (await session.run("MATCH (n) RETURN count(n) AS c")).single())["c"]
            ec = (await (await session.run("MATCH ()-[r]->() RETURN count(r) AS c")).single())["c"]
        # 补充 ontol_model 中 R_* 类型（即使图中暂无此类型边，也出现在下拉中）
        from infrastructure.db.db_driver import get_driver as _get_biz_driver
        biz = _get_biz_driver()
        r_rows = biz.fetchall_sync("SELECT code, name FROM ontol_model WHERE code LIKE 'R_%' AND delete_flag='0' ORDER BY code")
        # 图中已有类型：只取 code，name 从 DB 补
        idb = {r["code"]: r.get("name","") for r in r_rows if r.get("code")}
        rel_types = sorted(set(rel_types) | set(idb.keys()))
        rel_info = [{"code": t, "name": idb.get(t, "")} for t in rel_types]
        return {"labels": sorted(labels), "relationship_types": rel_info, "node_count": nc, "edge_count": ec}

    # ── Node CRUD (snowflake_id) ──

    async def list_nodes(self, label: Optional[str] = None, limit: int = 100, keyword: Optional[str] = None, base_only: bool = False, copy_only: bool = False, ont_type: Optional[str] = None, template_id: Optional[str] = None) -> list[dict]:
        """列出图节点。

        template_id: 按业务领域模板 ID 过滤（场景「选择实体」按类取实例用），
                     空值不过滤，不影响既有调用方。
        """
        clause = f"MATCH (n:`{label}`)" if label else "MATCH (n)"
        conds = []
        if keyword: conds.append("(n.name CONTAINS $kw OR n.title CONTAINS $kw)")
        if base_only: conds.append("(n.copy_version IS NULL OR n.copy_version = '')")
        if copy_only: conds.append("(n.copy_version IS NOT NULL AND n.copy_version <> '')")
        # 按模板 ID 过滤 — 场景实体清单按「类」（业务领域模板）取该类下的图实例
        if template_id: conds.append("n.template_id = $tid")
        types = [t.strip() for t in (ont_type or "").split(",") if t.strip()]
        if len(types) == 1: conds.append("n.ont_type = $ot")
        elif types: conds.append(f"n.ont_type IN [{', '.join(f'$ot{i}' for i in range(len(types)))}]")
        where = f" WHERE {' AND '.join(conds)}" if conds else ""
        params = {"kw": keyword, "ot": ont_type, "limit": limit, "tid": template_id}
        for i, t in enumerate(types): params[f"ot{i}"] = t
        async with self._driver.session() as session:
            r = await session.run(f"{clause}{where} RETURN n LIMIT $limit", **params)
            return [{"id": rec["n"]["snowflake_id"], "labels": list(rec["n"].labels),
                     "properties": {**dict(rec["n"]), "node_id": rec["n"]["snowflake_id"]}} async for rec in r]

    async def count_base_nodes_by_template(self) -> dict:
        """按业务领域模板 ID 聚合统计原始图（无 copy_version）节点数。

        返回:
            {template_id: 节点数}，template_id 为空/缺失的节点不计入。

        用途: 场景「选择实体」页给每个类显示实例规模，一次聚合避免逐类查询。
        """
        query = (
            "MATCH (n) WHERE (n.copy_version IS NULL OR n.copy_version = '') "
            "AND n.template_id IS NOT NULL AND n.template_id <> '' "
            "RETURN n.template_id AS tid, count(n) AS cnt"
        )
        async with self._driver.session() as session:
            result = await session.run(query)
            return {rec["tid"]: rec["cnt"] async for rec in result}

    async def get_nodes_by_snowflake_ids(self, snowflake_ids: list[int]) -> list[dict]:
        """按 snowflake_id 批量取节点（场景已选实体的展示信息恢复用）。

        参数:
            snowflake_ids: int64 雪花 ID 列表；空列表直接返回空。

        返回:
            [{id, name, ont_type, class_id}]，id 为字符串；图库中不存在的 ID 不会出现在结果里。
        """
        # 空列表直接返回 — 避免构造无意义的 IN 查询
        if not snowflake_ids:
            return []
        async with self._driver.session() as session:
            result = await session.run(
                "MATCH (n) WHERE n.snowflake_id IN $ids "
                "RETURN n.snowflake_id AS sf, n.name AS name, n.ont_type AS ont_type, "
                "n.template_id AS template_id, n.copy_version AS copy_version",
                ids=snowflake_ids,
            )
            return [
                {
                    "id": str(record["sf"]),
                    "name": record["name"] or "",
                    "ont_type": record["ont_type"] or "",
                    "class_id": record["template_id"] or "",
                    "copy_version": record["copy_version"] or "",
                }
                async for record in result
            ]

    async def get_node(self, node_sf: int) -> Optional[dict]:
        async with self._driver.session() as session:
            nr = await session.run("MATCH (n) WHERE n.snowflake_id = $sf RETURN n", sf=node_sf)
            nr_rec = await nr.single()
            if not nr_rec: return None
            n = nr_rec["n"]
            # 查关联边 — 直接用 (n)-[e]-(m) 获取两端 snowflake
            er = await session.run(
                "MATCH (n) WHERE n.snowflake_id = $sf MATCH (n)-[e]-(m) "
                "RETURN e.snowflake_id AS edge_sf, type(e) AS edge_type, properties(e) AS edge_props, "
                "n.snowflake_id AS src_sf, m.snowflake_id AS tgt_sf, "
                "m.snowflake_id AS related_id, labels(m) AS related_labels, properties(m) AS related_props",
                sf=node_sf)
            rels = []
            async for rec in er:
                if rec["tgt_sf"] is not None:
                    rels.append({"id": rec["edge_sf"], "edge_id": rec["edge_sf"], "type": rec["edge_type"],
                                 "props": dict(rec["edge_props"]),
                                 "source_id": rec["src_sf"], "target_id": rec["tgt_sf"],
                                 "related_id": rec["related_id"], "related_labels": rec["related_labels"],
                                 "related_props": dict(rec["related_props"])})
            props = dict(n)
            props["node_id"] = n["snowflake_id"]
            return {"id": n["snowflake_id"], "labels": list(n.labels), "properties": props,
                    "relationships": rels}

    async def create_node(self, label: str, properties: dict) -> dict:
        safe_label = label.replace("`", "")
        now = DateUtils.timestamp()
        properties["create_time"] = now; properties["update_time"] = now
        async with self._driver.session() as session:
            r = await session.run(f"CREATE (n:`{safe_label}`) SET n = $p RETURN n", p=properties)
            rec = await r.single()
            if not rec: raise InfrastructureError("Node create failed")
            n = rec["n"]
            return {"id": (n["snowflake_id"]), "labels": list(n.labels), "properties": dict(n)}

    async def update_node(self, node_sf: int, properties: dict, remove_keys: Optional[list[str]] = None) -> Optional[dict]:
        properties["update_time"] = DateUtils.timestamp()
        properties.pop("create_time", None)
        # snowflake_id 主键永远不变，禁止 update 带入
        properties.pop("snowflake_id", None)
        properties.pop("id", None)
        # 构建 REMOVE 子句
        remove_parts = []
        for k in (remove_keys or []):
            if k not in {"create_time","update_time","snowflake_id","type"} and k.isidentifier():
                remove_parts.append(f"n.`{k}`")
        remove_clause = " REMOVE " + ", ".join(remove_parts) if remove_parts else ""
        async with self._driver.session() as session:
            r = await session.run(
                f"MATCH (n) WHERE n.snowflake_id = $sf SET n += $p{remove_clause} RETURN n",
                sf=node_sf, p=properties)
            rec = await r.single()
            return {"id": rec["n"]["snowflake_id"], "labels": list(rec["n"].labels), "properties": dict(rec["n"])} if rec else None

    async def delete_node(self, node_sf: int) -> bool:
        async with self._driver.session() as session:
            r = await session.run("MATCH (n) WHERE n.snowflake_id = $sf DETACH DELETE n RETURN count(n) AS c", sf=node_sf)
            return (await r.single())["c"] > 0

    # ── Edge CRUD (snowflake_id) ──

    async def create_edge(self, source_sf: int, target_sf: int, rel_type: str, properties: Optional[dict] = None) -> dict:
        safe = rel_type.replace("`", "")
        p = properties or {}
        p["create_time"] = DateUtils.timestamp(); p["update_time"] = p["create_time"]
        # snowflake_id 从 dict 拆出，用 Cypher 字面量 int 直接写入，防止 Memgraph 存 string
        esf = p.pop("snowflake_id", None)
        # 未传入 snowflake_id → 自动生成
        if esf is None:
            from business.tool.snowflake import new_snowflake_id
            esf = new_snowflake_id()
        async with self._driver.session() as session:
            r = await session.run(
                f"MATCH (a) WHERE a.snowflake_id = $ssf MATCH (b) WHERE b.snowflake_id = $tsf "
                f"CREATE (a)-[e:`{safe}` $p]->(b) SET e.snowflake_id = {int(esf)} RETURN e, a.snowflake_id AS ssf, b.snowflake_id AS tsf",
                ssf=source_sf, tsf=target_sf, p=p)
            rec = await r.single()
            if not rec: raise InfrastructureError("Edge create failed")
            e = rec["e"]
            return {"id": (e["snowflake_id"]), "type": e.type, "properties": dict(e),
                    "source_sf": (rec["ssf"]), "target_sf": (rec["tsf"])}

    async def delete_edge(self, edge_sf: int) -> bool:
        async with self._driver.session() as session:
            r = await session.run("MATCH ()-[e]->() WHERE e.snowflake_id = $sf DELETE e RETURN count(e) AS c", sf=edge_sf)
            return (await r.single())["c"] > 0

    async def update_edge(self, edge_sf: int, properties: dict) -> Optional[dict]:
        p = dict(properties); p.pop("create_time", None); p["update_time"] = DateUtils.timestamp()
        # 主键保护 — snowflake_id 永远不变
        p.pop("snowflake_id", None); p.pop("id", None)
        async with self._driver.session() as session:
            r = await session.run("MATCH ()-[e]->() WHERE e.snowflake_id = $sf SET e += $p RETURN e.snowflake_id AS sf, properties(e) AS p", sf=edge_sf, p=p)
            rec = await r.single()
            return {"id": (rec["sf"]), "properties": dict(rec["p"] or {})} if rec else None

    async def list_all_edges(self, limit: int = 2000, base_only: bool = False, copy_only: bool = False) -> list[dict]:
        # 构建 WHERE 条件，e.snowflake_id IS NOT NULL 为必须条件
        conds = ["e.snowflake_id IS NOT NULL"]
        if base_only:
            conds.append("(a.copy_version IS NULL OR a.copy_version = '') AND (b.copy_version IS NULL OR b.copy_version = '')")
        if copy_only:
            conds.append("(a.copy_version IS NOT NULL AND a.copy_version <> '') AND (b.copy_version IS NOT NULL AND b.copy_version <> '')")
        where = f"WHERE {' AND '.join(conds)} "
        async with self._driver.session() as session:
            r = await session.run(
                f"MATCH (a)-[e]->(b) {where}RETURN e.snowflake_id AS sf, type(e) AS t, properties(e) AS p, "
                f"a.snowflake_id AS ssf, b.snowflake_id AS tsf ORDER BY sf LIMIT $limit", limit=limit)
            return [{"id": (rec["sf"]), "type": rec["t"], "source_id": (rec["ssf"]), "target_id": (rec["tsf"]),
                     "properties": rec["p"] or {}} async for rec in r]

    # ── Search / Neighborhood ──

    async def search_original_nodes(self, keyword: str, limit: int = 20) -> list[dict]:
        """搜索原始节点 — 只查无 copy_version 的数据。"""
        kw = keyword.lower()
        cy = "MATCH (n) WHERE (n.copy_version IS NULL OR n.copy_version = '') AND (toLower(n.name) CONTAINS $kw OR toLower(n.title) CONTAINS $kw OR toLower(n.code) CONTAINS $kw OR toString(n.snowflake_id) CONTAINS $kw) RETURN n LIMIT $limit"
        async with self._driver.session() as session:
            r = await session.run(cy, kw=kw, limit=limit)
            return [{"id": rec["n"]["snowflake_id"], "labels": list(rec["n"].labels), "properties": dict(rec["n"])} async for rec in r]

    async def search_copy_nodes(self, keyword: str, copy_version: str, limit: int = 20) -> list[dict]:
        """搜索副本节点 — 按 copy_version 过滤。"""
        kw = keyword.lower()
        cy = "MATCH (n) WHERE n.copy_version = $cv AND (toLower(n.name) CONTAINS $kw OR toLower(n.title) CONTAINS $kw OR toLower(n.code) CONTAINS $kw OR toString(n.snowflake_id) CONTAINS $kw) RETURN n LIMIT $limit"
        async with self._driver.session() as session:
            r = await session.run(cy, kw=kw, limit=limit, cv=copy_version)
            return [{"id": rec["n"]["snowflake_id"], "labels": list(rec["n"].labels), "properties": dict(rec["n"])} async for rec in r]

    async def search_nodes(self, keyword: str, limit: int = 20, base_only: bool = False, copy_version: str = "") -> list[dict]:
        kw = keyword.lower()
        if copy_version:
            cy = "MATCH (n) WHERE n.copy_version = $cv AND (toLower(n.name) CONTAINS $kw OR toLower(n.title) CONTAINS $kw OR toLower(n.code) CONTAINS $kw OR toString(n.snowflake_id) CONTAINS $kw) RETURN n LIMIT $limit"
            params = {"kw": kw, "limit": limit, "cv": copy_version}
        elif base_only:
            cy = "MATCH (n) WHERE (n.copy_version IS NULL OR n.copy_version = '') AND (toLower(n.name) CONTAINS $kw OR toLower(n.title) CONTAINS $kw OR toLower(n.code) CONTAINS $kw OR toString(n.snowflake_id) CONTAINS $kw) RETURN n LIMIT $limit"
            params = {"kw": kw, "limit": limit}
        else:
            cy = "MATCH (n) WHERE toLower(n.name) CONTAINS $kw OR toLower(n.title) CONTAINS $kw OR toLower(n.code) CONTAINS $kw OR toString(n.snowflake_id) CONTAINS $kw RETURN n LIMIT $limit"
            params = {"kw": kw, "limit": limit}
        async with self._driver.session() as session:
            r = await session.run(cy, **params)
            return [{"id": rec["n"]["snowflake_id"], "labels": list(rec["n"].labels), "properties": dict(rec["n"])} async for rec in r]

    async def get_original_neighborhood(self, node_sf: int, depth: int = 2) -> dict:
        """原始节点邻域 — 只查无 copy_version 的邻居。"""
        depth = max(1, min(depth, 3))
        async with self._driver.session() as session:
            nr = await session.run("MATCH (n) WHERE n.snowflake_id = $sf RETURN n", sf=node_sf)
            nr_rec = await nr.single()
            if not nr_rec: return {"node": None, "neighbors": []}
            n = nr_rec["n"]
            rows = await session.run(
                "MATCH (n) WHERE n.snowflake_id = $sf MATCH (n)-[e]-(m) WHERE (m.copy_version IS NULL OR m.copy_version = '') "
                "RETURN DISTINCT m.snowflake_id AS node_sf, labels(m) AS labels, properties(m) AS props, "
                "e.snowflake_id AS edge_sf, type(e) AS edge_type, properties(e) AS edge_props, "
                "n.snowflake_id AS src_sf, m.snowflake_id AS tgt_sf", sf=node_sf)
            grouped = {}
            async for rec in rows:
                msf = rec["node_sf"]
                if msf not in grouped:
                    grouped[msf] = {"node_sf": msf, "labels": rec["labels"], "properties": dict(rec["props"]), "path_length": 1, "edge": None}
                if grouped[msf]["edge"] is None:
                    grouped[msf]["edge"] = {"id": rec["edge_sf"], "type": rec["edge_type"], "properties": dict(rec["edge_props"]),
                        "source_id": rec["src_sf"], "target_id": rec["tgt_sf"]}
            return {"node": {"id": n["snowflake_id"], "labels": list(n.labels), "properties": dict(n)}, "neighbors": list(grouped.values())}

    async def get_copy_neighborhood(self, node_sf: int, copy_version: str, depth: int = 2) -> dict:
        """副本节点邻域 — 按 copy_version 过滤。"""
        depth = max(1, min(depth, 3))
        async with self._driver.session() as session:
            nr = await session.run("MATCH (n) WHERE n.snowflake_id = $sf RETURN n", sf=node_sf)
            nr_rec = await nr.single()
            if not nr_rec: return {"node": None, "neighbors": []}
            n = nr_rec["n"]
            rows = await session.run(
                "MATCH (n) WHERE n.snowflake_id = $sf MATCH (n)-[e]-(m) WHERE m.copy_version = $cv "
                "RETURN DISTINCT m.snowflake_id AS node_sf, labels(m) AS labels, properties(m) AS props, "
                "e.snowflake_id AS edge_sf, type(e) AS edge_type, properties(e) AS edge_props, "
                "n.snowflake_id AS src_sf, m.snowflake_id AS tgt_sf", sf=node_sf, cv=copy_version)
            grouped = {}
            async for rec in rows:
                msf = rec["node_sf"]
                if msf not in grouped:
                    grouped[msf] = {"node_sf": msf, "labels": rec["labels"], "properties": dict(rec["props"]), "path_length": 1, "edge": None}
                if grouped[msf]["edge"] is None:
                    grouped[msf]["edge"] = {"id": rec["edge_sf"], "type": rec["edge_type"], "properties": dict(rec["edge_props"]),
                        "source_id": rec["src_sf"], "target_id": rec["tgt_sf"]}
            return {"node": {"id": n["snowflake_id"], "labels": list(n.labels), "properties": dict(n)}, "neighbors": list(grouped.values())}

    async def get_neighborhood(self, node_sf: int, depth: int = 2, copy_version: str = "") -> dict:
        depth = max(1, min(depth, 3))
        cv_where = "AND (m.copy_version IS NULL OR m.copy_version = '')" if not copy_version else "AND m.copy_version = $cv "
        params = {"sf": node_sf}
        if copy_version:
            params["cv"] = copy_version
        async with self._driver.session() as session:
            nr = await session.run("MATCH (n) WHERE n.snowflake_id = $sf RETURN n", sf=node_sf)
            nr_rec = await nr.single()
            if not nr_rec: return {"node": None, "neighbors": []}
            n = nr_rec["n"]
            # 直接用 (n)-[e]-(m) 拿到两端 snowflake，不走 startNode/endNode
            rows = await session.run(
                f"MATCH (n) WHERE n.snowflake_id = $sf MATCH (n)-[e]-(m) WHERE true {cv_where}"
                "RETURN DISTINCT m.snowflake_id AS node_sf, labels(m) AS labels, properties(m) AS props, "
                "e.snowflake_id AS edge_sf, type(e) AS edge_type, properties(e) AS edge_props, "
                "n.snowflake_id AS src_sf, m.snowflake_id AS tgt_sf",
                **params)
            grouped: dict = {}
            async for rec in rows:
                msf = (rec["node_sf"])
                if msf not in grouped:
                    grouped[msf] = {"node_sf": msf, "labels": rec["labels"], "properties": dict(rec["props"]),
                                    "path_length": 1, "edge": None}
                if grouped[msf]["edge"] is None:
                    grouped[msf]["edge"] = {"id": (rec["edge_sf"]), "type": rec["edge_type"],
                        "properties": dict(rec["edge_props"]),
                        "source_id": (rec["src_sf"]), "target_id": (rec["tgt_sf"])}
            return {"node": {"id": (n["snowflake_id"]), "labels": list(n.labels), "properties": dict(n)},
                    "neighbors": list(grouped.values())}

    async def get_downstream_original_neighborhood(self, node_sf: int, depth: int = 1) -> dict:
        """原始节点下游邻域 — 只查无 copy_version 的邻居。"""
        depth = max(1, min(depth, 3))
        async with self._driver.session() as session:
            nr = await session.run("MATCH (n) WHERE n.snowflake_id = $sf RETURN n", sf=node_sf)
            nr_rec = await nr.single()
            if not nr_rec: return {"node": None, "neighbors": []}
            n = nr_rec["n"]
            rows = await session.run(
                "MATCH (n) WHERE n.snowflake_id = $sf MATCH (n)-[e]->(m) WHERE (m.copy_version IS NULL OR m.copy_version = '') "
                "RETURN DISTINCT m.snowflake_id AS node_sf, labels(m) AS labels, properties(m) AS props, "
                "e.snowflake_id AS edge_sf, type(e) AS edge_type, properties(e) AS edge_props, "
                "n.snowflake_id AS src_sf, m.snowflake_id AS tgt_sf", sf=node_sf)
            grouped = {}
            async for rec in rows:
                msf = rec["node_sf"]
                if msf not in grouped:
                    grouped[msf] = {"node_sf": msf, "labels": rec["labels"], "properties": dict(rec["props"]), "path_length": 1, "edge": None}
                if grouped[msf]["edge"] is None:
                    grouped[msf]["edge"] = {"id": rec["edge_sf"], "type": rec["edge_type"], "properties": dict(rec["edge_props"]),
                        "source_id": rec["src_sf"], "target_id": rec["tgt_sf"]}
            return {"node": {"id": n["snowflake_id"], "labels": list(n.labels), "properties": dict(n)}, "neighbors": list(grouped.values())}

    async def get_downstream_copy_neighborhood(self, node_sf: int, copy_version: str, depth: int = 1) -> dict:
        """副本节点下游邻域 — 按 copy_version 过滤。"""
        depth = max(1, min(depth, 3))
        async with self._driver.session() as session:
            nr = await session.run("MATCH (n) WHERE n.snowflake_id = $sf RETURN n", sf=node_sf)
            nr_rec = await nr.single()
            if not nr_rec: return {"node": None, "neighbors": []}
            n = nr_rec["n"]
            rows = await session.run(
                "MATCH (n) WHERE n.snowflake_id = $sf MATCH (n)-[e]->(m) WHERE m.copy_version = $cv "
                "RETURN DISTINCT m.snowflake_id AS node_sf, labels(m) AS labels, properties(m) AS props, "
                "e.snowflake_id AS edge_sf, type(e) AS edge_type, properties(e) AS edge_props, "
                "n.snowflake_id AS src_sf, m.snowflake_id AS tgt_sf", sf=node_sf, cv=copy_version)
            grouped = {}
            async for rec in rows:
                msf = rec["node_sf"]
                if msf not in grouped:
                    grouped[msf] = {"node_sf": msf, "labels": rec["labels"], "properties": dict(rec["props"]), "path_length": 1, "edge": None}
                if grouped[msf]["edge"] is None:
                    grouped[msf]["edge"] = {"id": rec["edge_sf"], "type": rec["edge_type"], "properties": dict(rec["edge_props"]),
                        "source_id": rec["src_sf"], "target_id": rec["tgt_sf"]}
            return {"node": {"id": n["snowflake_id"], "labels": list(n.labels), "properties": dict(n)}, "neighbors": list(grouped.values())}

    async def get_downstream_neighborhood(self, node_sf: int, depth: int = 1, copy_version: str = "") -> dict:
        cv_where = "AND (m.copy_version IS NULL OR m.copy_version = '')" if not copy_version else "AND m.copy_version = $cv "
        params = {"sf": node_sf}
        if copy_version:
            params["cv"] = copy_version
        async with self._driver.session() as session:
            nr = await session.run("MATCH (n) WHERE n.snowflake_id = $sf RETURN n", sf=node_sf)
            nr_rec = await nr.single()
            if not nr_rec: return {"node": None, "neighbors": []}
            n = nr_rec["n"]
            rows = await session.run(
                f"MATCH (n) WHERE n.snowflake_id = $sf MATCH (n)-[e]->(m) WHERE true {cv_where}"
                "RETURN DISTINCT m.snowflake_id AS node_sf, labels(m) AS labels, properties(m) AS props, "
                "e.snowflake_id AS edge_sf, type(e) AS edge_type, properties(e) AS edge_props, "
                "n.snowflake_id AS src_sf, m.snowflake_id AS tgt_sf",
                **params)
            grouped: dict = {}
            async for rec in rows:
                msf = (rec["node_sf"])
                if msf not in grouped:
                    grouped[msf] = {"node_sf": msf, "labels": rec["labels"], "properties": dict(rec["props"]),
                                    "path_length": 1, "edge": None}
                if grouped[msf]["edge"] is None:
                    grouped[msf]["edge"] = {"id": (rec["edge_sf"]), "type": rec["edge_type"],
                        "properties": dict(rec["edge_props"]),
                        "source_id": (rec["src_sf"]), "target_id": (rec["tgt_sf"])}
            return {"node": {"id": (n["snowflake_id"]), "labels": list(n.labels), "properties": dict(n)},
                    "neighbors": list(grouped.values())}

    async def execute_readonly_cypher(self, query: str, params: Optional[dict] = None) -> list[dict]:
        upper = query.strip().upper()
        for kw in ["CREATE","DELETE","DROP","SET","MERGE","REMOVE","DETACH"]:
            if upper.startswith(kw) or f"\n{kw}" in upper or f" {kw}" in upper:
                raise InfrastructureError(f"Read-only query rejected: {kw}")
        async with self._driver.session() as session:
            r = await session.run(query, **(params or {}))
            return [dict(rec) async for rec in r]

    def as_langchain_graph(self):
        from langchain_neo4j import Neo4jGraph
        return Neo4jGraph(url="bolt://127.0.0.1:7687", username="", password="", enhanced_schema=True)
