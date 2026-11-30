"""
固定边链推理引擎编排器
---------------------
walk_edge_chain(): Step 1(检查公理) → Step 2(复制克隆) → Step 3(推理返回)。

输入来自 Step 0 (PathFinder) 的 path_nodes + path_edges。

与主引擎的区别：
  · Step 2 → 只克隆路径上的节点+祖先，不 BFS 下游 5 层
  · Step 3 → 按路径边顺序逐边推理，不 BFS 遍历所有出边
"""

from dataclasses import dataclass, field
from typing import AsyncIterator, Optional

from common.utils.logger import get_logger
from infrastructure.graph.neo4j import get_driver
from business.reasoning.forward_reason.rules import RuleRegistry
from business.reasoning.forward_reason.engine import ReasoningEvent
from business.dynamic_constant.copy_data_status_const import INFERENCE_STATE_DEFAULT, INFERENCE_STATE_BLOCKED

logger = get_logger(__name__)

from business.reasoning.forward_reason.forward_target_chain_reason.step1_check import chain_step0_check       # noqa: E402
from business.reasoning.forward_reason.forward_target_chain_reason.step2_clone import chain_clone_and_relink   # noqa: E402
from business.reasoning.forward_reason.forward_target_chain_reason.step3_reason import chain_step2_reason      # noqa: E402


# ═══════════════════════════════════════════════════════════════════
# PathFinder — 内联寻路引擎（5 个模式）
# ═══════════════════════════════════════════════════════════════════

_MAX_SEARCH_DEPTH = 50


class PathFinder:
    """图寻路引擎 — 查原始图数据（不含 copy_version）。"""

    @staticmethod
    def _checkNode(nodeId: str, label: str = "节点") -> int:
        if not nodeId or not str(nodeId).strip():
            raise ValueError(f"{label}不能为空")
        nodeInt = int(str(nodeId))
        if nodeInt == 0:
            raise ValueError(f"{label}不能为0")
        return nodeInt

    @staticmethod
    def _labelList(node) -> list[str]:
        try: return [str(l) for l in node.labels]
        except Exception: return []

    @staticmethod
    def _nodeDict(node) -> dict:
        return {"snowflake_id": node.get("snowflake_id"), "labels": PathFinder._labelList(node)}

    @staticmethod
    def _edgeDict(edge, sourceNode=None, targetNode=None) -> dict:
        d = {"snowflake_id": edge.get("snowflake_id"), "type": edge.type}
        if sourceNode is not None: d["source_snowflake_id"] = sourceNode.get("snowflake_id")
        if targetNode is not None: d["target_snowflake_id"] = targetNode.get("snowflake_id")
        return d

    @staticmethod
    def _buildResult(nodesList: list, edgesList: list, **extra) -> dict:
        nodeMap: dict = {n["snowflake_id"]: n for n in nodesList if n.get("snowflake_id") is not None}
        edgeMap: dict = {e["snowflake_id"]: e for e in edgesList if e.get("snowflake_id") is not None}
        result = {"nodes": list(nodeMap.values()), "edges": list(edgeMap.values())}
        result.update(extra)
        return result

    async def shortestPath(self, startNodeId: str, endNodeId: str) -> dict:
        startSf = self._checkNode(startNodeId, "初始节点")
        endSf = self._checkNode(endNodeId, "目标节点")
        driver = await get_driver()
        async with driver.session() as session:
            result = await session.run(
                "MATCH path = (a {snowflake_id: $start})-[*bfs]->(b {snowflake_id: $end}) "
                "WHERE all(n IN nodes(path) WHERE n.copy_version IS NULL OR n.copy_version = '') "
                "  AND all(r IN relationships(path) WHERE r.copy_version IS NULL OR r.copy_version = '') "
                "RETURN nodes(path) AS path_nodes, relationships(path) AS path_edges, size(relationships(path)) AS hops LIMIT 1",
                start=startSf, end=endSf)
            record = await result.single()
            if record is None:
                logger.info("shortestPath: 无路径", start=startSf, end=endSf)
                return {"nodes": [], "edges": [], "path_length": 0}
            nodesList = [self._nodeDict(n) for n in record["path_nodes"]]
            edgesList = [self._edgeDict(r, sourceNode=r.start_node, targetNode=r.end_node) for r in record["path_edges"]]
            return self._buildResult(nodesList, edgesList, path_length=record["hops"])

    async def weightedPath(self, startNodeId: str, endNodeId: str, weightMode: str = "highest") -> dict:
        if weightMode not in ("highest", "lowest"):
            raise ValueError("weightMode 必须是 'highest' 或 'lowest'")
        startSf = self._checkNode(startNodeId, "初始节点")
        endSf = self._checkNode(endNodeId, "目标节点")
        driver = await get_driver()
        async with driver.session() as session:
            result = await session.run(
                f"MATCH (a {{snowflake_id: $start}}), (b {{snowflake_id: $end}}) "
                "WHERE (a.copy_version IS NULL OR a.copy_version = '') AND (b.copy_version IS NULL OR b.copy_version = '') "
                f"MATCH p = (a)-[*..{_MAX_SEARCH_DEPTH}]-(b) "
                "WHERE all(n IN nodes(p) WHERE n.copy_version IS NULL OR n.copy_version = '') "
                "  AND all(r IN relationships(p) WHERE r.copy_version IS NULL OR r.copy_version = '') "
                "RETURN nodes(p) AS path_nodes, relationships(p) AS path_edges, size(relationships(p)) AS hops LIMIT 200",
                start=startSf, end=endSf)
            records = [r async for r in result]
        if not records:
            return {"nodes": [], "edges": [], "path_length": 0, "total_weight": 0.0, "weight_mode": weightMode}
        bestPath, bestWeight = records[0], float("-inf") if weightMode == "highest" else float("inf")
        for rec in records:
            tw = sum(float(r.get("ontoL_weight_value", 0) or 0) for r in rec["path_edges"])
            if (weightMode == "highest" and tw > bestWeight) or (weightMode == "lowest" and tw < bestWeight):
                bestWeight, bestPath = tw, rec
        nodesList = [self._nodeDict(n) for n in bestPath["path_nodes"]]
        edgesList = [self._edgeDict(r, sourceNode=r.start_node, targetNode=r.end_node) for r in bestPath["path_edges"]]
        return self._buildResult(nodesList, edgesList, path_length=bestPath["hops"], total_weight=bestWeight, weight_mode=weightMode)

    async def minCostPath(self, startNodeId: str, endNodeId: str, costFn) -> dict:
        return await self._scoredPath(self._checkNode(startNodeId, "初始节点"), self._checkNode(endNodeId, "目标节点"), costFn, minimize=True)

    async def maxValuePath(self, startNodeId: str, endNodeId: str, valueFn) -> dict:
        return await self._scoredPath(self._checkNode(startNodeId, "初始节点"), self._checkNode(endNodeId, "目标节点"), valueFn, minimize=False)

    async def _scoredPath(self, startSf: int, endSf: int, scoreFn, minimize: bool = True) -> dict:
        driver = await get_driver()
        async with driver.session() as session:
            result = await session.run(
                f"MATCH (a {{snowflake_id: $start}}), (b {{snowflake_id: $end}}) "
                "WHERE (a.copy_version IS NULL OR a.copy_version = '') AND (b.copy_version IS NULL OR b.copy_version = '') "
                f"MATCH p = (a)-[*..{_MAX_SEARCH_DEPTH}]-(b) "
                "WHERE all(n IN nodes(p) WHERE n.copy_version IS NULL OR n.copy_version = '') "
                "  AND all(r IN relationships(p) WHERE r.copy_version IS NULL OR r.copy_version = '') "
                "RETURN nodes(p) AS path_nodes, relationships(p) AS path_edges, size(relationships(p)) AS hops LIMIT 200",
                start=startSf, end=endSf)
            records = [r async for r in result]
        if not records:
            return {"nodes": [], "edges": [], "path_length": 0, "total_score": 0.0}
        bestPath, bestScore = records[0], float("inf") if minimize else float("-inf")
        for rec in records:
            ts = sum(scoreFn(dict(r)) for r in rec["path_edges"])
            if (minimize and ts < bestScore) or (not minimize and ts > bestScore):
                bestScore, bestPath = ts, rec
        nodesList = [self._nodeDict(n) for n in bestPath["path_nodes"]]
        edgesList = [self._edgeDict(r, sourceNode=r.start_node, targetNode=r.end_node) for r in bestPath["path_edges"]]
        return self._buildResult(nodesList, edgesList, path_length=bestPath["hops"], total_score=bestScore)

    async def fullChainPath(self, startNodeId: str, edgeType: str) -> dict:
        startSf = self._checkNode(startNodeId, "初始节点")
        driver = await get_driver()
        async with driver.session() as session:
            async def _fetch_out_edges(sf: int):
                # 过滤下游节点和边的 copy_version
                r2 = await session.run(
                    "MATCH (n {snowflake_id: $sf})-[e]->(m) "
                    "WHERE (m.copy_version IS NULL OR m.copy_version = '') "
                    "  AND (e.copy_version IS NULL OR e.copy_version = '') "
                    "RETURN e, m.snowflake_id AS tsf", sf=sf)
                return [(self._edgeDict(r["e"], sourceNode=r["e"].start_node, targetNode=r["e"].end_node), r["tsf"])
                        for r in [dict(rec) async for rec in r2] if r["e"] is not None and r["tsf"] is not None]

            nodeSet, edgeMap, visitedSf = {startSf}, {}, set()
            queue, layerCount = [(startSf, 0)], 0
            while queue and len(nodeSet) < 500 and layerCount < _MAX_SEARCH_DEPTH:
                layerCount += 1; level, queue = queue, []; enqueued = set()
                for sf, _depth in level:
                    if sf in visitedSf: continue
                    visitedSf.add(sf)
                    for edgeDict, tsf in await _fetch_out_edges(sf):
                        if sf == startSf and edgeType and edgeType.strip() and edgeDict["type"] != edgeType.strip(): continue
                        key = edgeDict.get("snowflake_id")
                        if key and key not in edgeMap: edgeMap[key] = edgeDict
                        if tsf not in nodeSet: nodeSet.add(tsf)
                        if tsf not in visitedSf and tsf not in enqueued: enqueued.add(tsf)
                for ns in enqueued: queue.append((ns, 0))
            sf_list = list(nodeSet); nodesList = []
            for i in range(0, len(sf_list), 100):
                r3 = await session.run("UNWIND $sfs AS sf MATCH (n {snowflake_id: sf}) RETURN n", sfs=sf_list[i:i+100])
                nodesList.extend(self._nodeDict(r["n"]) for r in [dict(rec) async for rec in r3])
            return self._buildResult(nodesList, list(edgeMap.values()), max_depth=0)


# ═══════════════════════════════════════════════════════════════
# 共享：清理副本节点
# ═══════════════════════════════════════════════════════════════

async def clear_cope_nodes(copy_version: str) -> int:
    """物理删除指定副本的所有图节点和边。"""
    from infrastructure.graph.neo4j import get_driver
    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(
            "MATCH (n) WHERE n.copy_version = $cv DETACH DELETE n RETURN count(n) AS deleted",
            cv=copy_version,
        )
        record = await result.single()
        return record["deleted"] if record else 0


# ═══════════════════════════════════════════════════════════════
# 工具：edge_chain → path 转换（兼容旧调用方）
# ═══════════════════════════════════════════════════════════════

async def build_path_from_edge_chain(edge_chain: list[int]) -> tuple[list[dict], list[dict]]:
    """从边 snowflake_id 列表构建 path_nodes + path_edges。

    这是兼容旧 API 的适配函数。新代码应直接使用 Step 0 (PathFinder) 的输出。
    """
    from business.reasoning.forward_reason.graph_ops import get_edge_by_snowflake_id

    path_edges: list[dict] = []
    node_sfs_seen: set[int] = set()
    path_nodes: list[dict] = []

    for edge_sf in edge_chain:
        edge = await get_edge_by_snowflake_id(edge_sf)
        if edge is None:
            continue
        path_edges.append({
            "snowflake_id": edge_sf,
            "type": edge["rel_type"],
            "source_snowflake_id": edge["source_sf"],
            "target_snowflake_id": edge["target_sf"],
        })
        # 按路径顺序收集节点（先源后目标，首次出现才加入）
        if edge["source_sf"] not in node_sfs_seen:
            node_sfs_seen.add(edge["source_sf"])
            path_nodes.append({"snowflake_id": edge["source_sf"]})
        if edge["target_sf"] not in node_sfs_seen:
            node_sfs_seen.add(edge["target_sf"])
            path_nodes.append({"snowflake_id": edge["target_sf"]})

    return path_nodes, path_edges


# ═══════════════════════════════════════════════════════════════
# 编排器
# ═══════════════════════════════════════════════════════════════

@dataclass
class ChainReasoningEngine:
    """固定边链推理机 — 四步流水线编排。

    前端传 path_nodes + path_edges（来自 Step 0 寻路），引擎按路径序执行推理。
    """

    registry: RuleRegistry
    confidence_threshold: float = 0.5
    copy_version: str = ""

    async def walk_edge_chain(
        self,
        path_nodes: list[dict],
        path_edges: list[dict],
        copy_version: str,
        rules: Optional[list[str]] = None,
        init_node_props: Optional[dict] = None,
    ) -> AsyncIterator[ReasoningEvent]:
        """固定边链推理主入口。

        流程：Step 1 检查公理 → Step 2 复制克隆 → Step 3 推理返回。

        Args:
            path_nodes: Step 0 返回的路径节点 [{snowflake_id, ...}, ...]，第一个为种子
            path_edges: Step 0 返回的路径边 [{snowflake_id, type, source_snowflake_id, target_snowflake_id}, ...]
            copy_version: 副本版本号（推理沙盒）
            rules: 启用的规则名列表，None=全部启用
        """
        self.copy_version = copy_version

        if rules:
            for r in self.registry.rules.values():
                r.enabled = r.name in rules
        else:
            for r in self.registry.rules.values():
                r.enabled = True

        if not path_nodes:
            yield ReasoningEvent(step=0, event="error", message="path_nodes 为空")
            return

        # ── 从路径提取种子节点 ──
        seed_init_snowflake_id = path_nodes[0].get("snowflake_id")
        if seed_init_snowflake_id is None:
            yield ReasoningEvent(step=0, event="error", message="path_nodes[0] 无 snowflake_id")
            return

        # 提取边 snowflake_id 列表
        edge_chain = [e.get("snowflake_id") for e in path_edges if e.get("snowflake_id") is not None]
        if not edge_chain:
            yield ReasoningEvent(step=0, event="error", message="path_edges 为空，无推理路径")
            return

        # ── 解析种子名称 ──
        from business.reasoning.forward_reason.graph_ops import get_node, get_clone_by_snowflake_id, get_clone_snowflake_id_by_source_id

        seed_node = await get_node(seed_init_snowflake_id)
        if seed_node:
            seed_props = seed_node["props"]
            seed_name = seed_props.get("name") or seed_props.get("code") or f"sf={seed_init_snowflake_id}"
            seed_copy_sf = await get_clone_snowflake_id_by_source_id(copy_version, seed_init_snowflake_id) if copy_version else None
            seed_copy_sf = seed_copy_sf if seed_copy_sf else 0
        else:
            copy_seed = await get_clone_by_snowflake_id(copy_version, seed_init_snowflake_id) if copy_version else None
            if copy_seed is None:
                yield ReasoningEvent(step=0, event="error", message=f"种子节点 sf={seed_init_snowflake_id} 不存在")
                return
            cp = copy_seed["props"]
            seed_copy_sf = seed_init_snowflake_id  # 已是副本节点
            seed_name = cp.get("name") or cp.get("code") or f"sf={seed_init_snowflake_id}"

        # ── 边链概要 ──
        yield ReasoningEvent(step=0, event="log",
            message=f"📐 边链推理 — {len(path_nodes)} 个节点, {len(edge_chain)} 条边, 种子: {seed_name} (sf={seed_init_snowflake_id})")

        # ═══ Step 1: 检查数据公理 ═══
        yield ReasoningEvent(step=1, event="step_start",
            message=f"═══ Step 1: 检查数据公理 | 种子: {seed_name} (sf={seed_init_snowflake_id}) | 路径: {len(path_nodes)} 节点, {len(edge_chain)} 边")

        block_event = await chain_step0_check(seed_init_snowflake_id, self.copy_version)
        if block_event is not None:
            block_event.step = 1
            yield block_event
            yield ReasoningEvent(step=1, event="done", message="═══ 推理停止 — Step 1 公理校验阻断",
                data={"copy_version": self.copy_version, "blocked": True})
            return

        yield ReasoningEvent(step=1, event="log", message=f"  ✅ Step 1 公理校验通过 → {seed_name} 可以推理")

        # ═══ Step 2: 复制克隆 ═══
        # 清旧副本节点，重新克隆
        if seed_copy_sf != 0:
            deleted = await clear_cope_nodes(self.copy_version)
            if deleted > 0:
                yield ReasoningEvent(step=2, event="log",
                    message=f"  🧹 清理旧副本节点 — {deleted} 个节点已删除")

        yield ReasoningEvent(step=2, event="step_start",
            message=f"═══ Step 2: 复制克隆 | 路径 {len(path_nodes)} 节点 + {len(edge_chain)} 边 → 副本 {self.copy_version}")

        clone_count = 0
        async for ev in chain_clone_and_relink(path_nodes, path_edges, self.copy_version, parent_step=2, init_node_props=init_node_props):
            yield ev
            if ev.event == "step_end" and ev.data:
                clone_count = ev.data.get("clone_count", 0)

        # 定位种子副本节点
        from business.reasoning.forward_reason.graph_ops import get_clone_by_source_id
        copy_seed_node = await get_clone_by_source_id(self.copy_version, seed_init_snowflake_id)
        if copy_seed_node is None:
            yield ReasoningEvent(step=2, event="error",
                message=f"❌ Step 2 失败 — 克隆后无法定位种子副本节点 (source_id={seed_init_snowflake_id})")
            return
        step3_copy_sf = copy_seed_node["props"].get("snowflake_id")
        yield ReasoningEvent(step=2, event="log",
            message=f"  📌 推理起点副本定位: sf={step3_copy_sf} (source_id={seed_init_snowflake_id})")

        yield ReasoningEvent(step=2, event="step_end",
            message=f"Step 2 完成",
            data={"step3_copy_sf": step3_copy_sf, "copy_version": self.copy_version})

        # ═══ Step 3: 推理返回 ═══
        from business.reasoning.forward_reason.engine import _init_inference
        reset_count = await _init_inference(self.copy_version)
        if reset_count > 0:
            yield ReasoningEvent(step=3, event="log",
                message=f"  🔄 推理初始化完成 → {reset_count} 个节点已重置")

        yield ReasoningEvent(step=3, event="step_start",
            message=f"═══ Step 3: 推理返回 | 起点 copy_sf={step3_copy_sf} | {len(edge_chain)} 条边")

        try:
            async for event in chain_step2_reason(step3_copy_sf, self.copy_version,
                                                   self.confidence_threshold, edge_chain, reuse_precloned=True):
                yield event
        except Exception as e:
            logger.error("forward_target_chain_reason_step3_error", extra={"error": str(e)})
            yield ReasoningEvent(step=3, event="error", message=f"边链推理异常: {e}")
            raise

        yield ReasoningEvent(step=0, event="done", message="═══ 边链推理完成",
            data={"copy_version": self.copy_version, "edge_chain": edge_chain})


# ═══════════════════════════════════════════════════════════════
# 重新克隆（只克隆不推演）— 根据副本模式寻路 → 检查 → 克隆
# ═══════════════════════════════════════════════════════════════

async def reclone_by_cope_mode(
    copy_version: str,
    cope_mode: str,
    init_node_id: str,
    target_node_id: str = "",
    edge_type: str = "",
    weight_mode: str = "highest",
    cost_prop: str = "",
    value_prop: str = "",
    init_node_props: Optional[dict] = None,
) -> AsyncIterator[ReasoningEvent]:
    """根据副本模式重新克隆节点和边，不推演。

    流程：清理旧副本节点 → Step 0 寻路 → Step 1 检查公理 → Step 2 克隆。

    Args:
        copy_version: 副本版本号
        cope_mode: 副本模式 — "00"=最短路径 "01"=最优模式 "02"=全链路模式
        init_node_id: 初始节点 snowflake_id（必填）
        target_node_id: 目标节点 snowflake_id（最短/最优模式必填）
        edge_type: 边类型名（全链路模式必填）
        weight_mode: 权重模式（最优模式用，"highest" | "lowest"）
    """
    if not copy_version:
        yield ReasoningEvent(step=0, event="error", message="copy_version 不能为空")
        return

    # ── 清理旧副本节点 ──
    deleted = await clear_cope_nodes(copy_version)
    if deleted > 0:
        yield ReasoningEvent(step=0, event="log",
            message=f"🧹 清理旧副本节点 — {deleted} 个节点已删除")

    # ── Step 0: 寻路 ──
    yield ReasoningEvent(step=0, event="step_start",
        message=f"═══ Step 0: 寻路 | 模式={cope_mode} | 初始={init_node_id}")

    pf = PathFinder()
    path_result: dict = {}

    if cope_mode == "00":
        if not target_node_id:
            yield ReasoningEvent(step=0, event="error", message="最短路径模式需要 target_node_id")
            return
        yield ReasoningEvent(step=0, event="log",
            message=f"  最短路径: sf={init_node_id} → sf={target_node_id}")
        path_result = await pf.shortestPath(init_node_id, target_node_id)

    elif cope_mode == "01":
        if not target_node_id:
            yield ReasoningEvent(step=0, event="error", message="最优模式需要 target_node_id")
            return
        yield ReasoningEvent(step=0, event="log",
            message=f"  权重最优路径: sf={init_node_id} → sf={target_node_id} (mode={weight_mode})")
        path_result = await pf.weightedPath(init_node_id, target_node_id, weight_mode)

    elif cope_mode == "02":
        if not edge_type:
            yield ReasoningEvent(step=0, event="error", message="全链路模式需要 edge_type")
            return
        yield ReasoningEvent(step=0, event="log",
            message=f"  下游遍历: sf={init_node_id} → 边类型={edge_type}")
        path_result = await pf.fullChainPath(init_node_id, edge_type)

    elif cope_mode == "03":
        if not target_node_id:
            yield ReasoningEvent(step=0, event="error", message="最小代价模式需要 target_node_id")
            return
        prop = cost_prop or "ontoL_weight_value"
        yield ReasoningEvent(step=0, event="log",
            message=f"  💰 最小代价路径: sf={init_node_id} → sf={target_node_id} (prop={prop})")
        path_result = await pf.minCostPath(init_node_id, target_node_id,
            lambda e: float(e.get(prop) or 0))

    elif cope_mode == "04":
        if not target_node_id:
            yield ReasoningEvent(step=0, event="error", message="最大价值模式需要 target_node_id")
            return
        prop = value_prop or "ontoL_weight_value"
        yield ReasoningEvent(step=0, event="log",
            message=f"  ⭐ 最大价值路径: sf={init_node_id} → sf={target_node_id} (prop={prop})")
        path_result = await pf.maxValuePath(init_node_id, target_node_id,
            lambda e: float(e.get(prop) or 0))

    else:
        yield ReasoningEvent(step=0, event="error", message=f"未知 cope_mode: {cope_mode}")
        return

    path_nodes = path_result.get("nodes", [])
    path_edges = path_result.get("edges", [])

    if not path_nodes:
        from business.reasoning.forward_reason.graph_ops import get_node as _gn, get_outgoing_inference_edges as _goe
        _MD = _MAX_SEARCH_DEPTH
        diag_a = await _gn(int(init_node_id)) if init_node_id else None
        diag_b = await _gn(int(target_node_id)) if target_node_id else None
        a_name = (diag_a.get("props", {}) or {}).get("name", "?") if diag_a else "不存在"
        b_name = (diag_b.get("props", {}) or {}).get("name", "?") if diag_b else "不存在"
        a_edges = await _goe(int(init_node_id)) if diag_a else []
        b_edges = await _goe(int(target_node_id)) if diag_b and target_node_id else []
        yield ReasoningEvent(step=0, event="error",
            message=f"寻路结果为空 — 深度{_MD}跳内无路径 | 初始: {a_name}(sf={init_node_id}) 出边{len(a_edges)}条 | 目标: {b_name}(sf={target_node_id}) 出边{len(b_edges)}条")
        return

    yield ReasoningEvent(step=0, event="step_end",
        message=f"Step 0 完成 — 找到 {len(path_nodes)} 个节点, {len(path_edges)} 条边")

    # ── 种子 = 路径第一个节点 ──
    seed_sf = path_nodes[0].get("snowflake_id")

    # ── Step 1: 检查数据公理 ──
    yield ReasoningEvent(step=1, event="step_start",
        message=f"═══ Step 1: 检查数据公理 | 种子 sf={seed_sf}")

    block_event = await chain_step0_check(seed_sf, copy_version)
    if block_event is not None:
        block_event.step = 1
        yield block_event
        yield ReasoningEvent(step=1, event="done", message="═══ 重新克隆停止 — Step 1 公理校验阻断",
            data={"copy_version": copy_version, "blocked": True})
        return

    yield ReasoningEvent(step=1, event="log", message=f"  ✅ Step 1 公理校验通过 → seed sf={seed_sf}")

    # ── Step 2: 复制克隆（不推演）──
    yield ReasoningEvent(step=2, event="step_start",
        message=f"═══ Step 2: 复制克隆 | {len(path_nodes)} 节点 + {len(path_edges)} 边 → 副本 {copy_version}")

    clone_count = 0
    edge_count = 0
    async for ev in chain_clone_and_relink(path_nodes, path_edges, copy_version, parent_step=2, init_node_props=init_node_props):
        yield ev
        if ev.event == "step_end" and ev.data:
            clone_count = ev.data.get("clone_count", 0)
            edge_count = ev.data.get("edge_count", 0)

    yield ReasoningEvent(step=0, event="done",
        message=f"═══ 重新克隆完成 | 克隆 {clone_count} 个节点, 建边 {edge_count} 条 | 不推演",
        data={"copy_version": copy_version, "clone_count": clone_count, "edge_count": edge_count})


# ═══════════════════════════════════════════════════════════════
# 再次推理 — 直接在已有副本节点上推理，不重新克隆
# ═══════════════════════════════════════════════════════════════

async def re_infer_cope(
    copy_version: str,
    init_node_id: str = "",
    confidence_threshold: float = 0.5,
    edge_chain: Optional[list[int]] = None,
    init_node_props: Optional[dict] = None,
) -> AsyncIterator[ReasoningEvent]:
    """直接在已有副本节点上重新推理，不寻路、不克隆。

    适用场景：前端修改副本属性后点「再次推理」→ 端侧收集卡片边 sf 传过来 →
    本函数做副本检查 → 交 step3 推理。

    Args:
        copy_version: 副本版本号
        init_node_id: 原始图初始节点 snowflake_id（用于定位副本种子 + 副本检查）
        confidence_threshold: 置信度阈值
        edge_chain: 边 snowflake_id 列表（前端从推理结果卡片提取，不传则BFS全展开）
        init_node_props: 初始节点属性覆盖 dict（如 {'ontoL_precondition': '...'}），定位种子副本后覆盖再推理，无值不赋
    """
    if not copy_version:
        yield ReasoningEvent(step=0, event="error", message="copy_version 不能为空")
        return

    if not init_node_id:
        yield ReasoningEvent(step=0, event="error", message="init_node_id 不能为空")
        return

    # ── 副本检查 — chain_step0_check 副本优先，不合法则全停 ──
    yield ReasoningEvent(step=0, event="step_start",
        message=f"═══ 副本检查 | 种子 source_id={init_node_id}")
    block_event = await chain_step0_check(int(init_node_id), copy_version)
    if block_event is not None:
        yield block_event
        yield ReasoningEvent(step=0, event="done",
            message="═══ 再次推理停止 — 副本检查阻断",
            data={"copy_version": copy_version, "blocked": True})
        return
    yield ReasoningEvent(step=0, event="log", message="✅ 副本检查通过")

    # ── 定位副本种子 ──
    from business.reasoning.forward_reason.graph_ops import get_clone_by_source_id
    copy_seed_node = await get_clone_by_source_id(copy_version, int(init_node_id))
    if copy_seed_node is None:
        yield ReasoningEvent(step=0, event="error",
            message=f"副本空间中找不到种子节点 (source_id={init_node_id})，请先执行完整推演")
        return
    step3_copy_sf = copy_seed_node["props"].get("snowflake_id")

    # ── 覆盖初始节点属性（前置条件对齐，动态赋值，无值不赋）──
    if init_node_props:
        from business.reasoning.forward_reason.graph_ops import update_node_props
        await update_node_props(step3_copy_sf, init_node_props)

    # ── 推理初始化 ──
    from business.reasoning.forward_reason.engine import _init_inference
    reset_count = await _init_inference(copy_version)
    if reset_count > 0:
        yield ReasoningEvent(step=0, event="log",
            message=f"🔄 推理初始化完成 → {reset_count} 个节点已重置")

    # ── 拼接 edge_chain ──
    if not edge_chain:
        yield ReasoningEvent(step=0, event="error",
            message="edge_chain 为空，无法推理")
        return
    yield ReasoningEvent(step=0, event="log",
        message=f"📐 边链拼接完成 → {len(edge_chain)} 条边")

    yield ReasoningEvent(step=0, event="step_start",
        message=f"═══ Step 3 推理 | 起点 copy_sf={step3_copy_sf} | {len(edge_chain)} 条边")

    try:
        async for event in chain_step2_reason(step3_copy_sf, copy_version, confidence_threshold, edge_chain):
            yield event
    except Exception as e:
        logger.error("re_infer_cope_error", extra={"error": str(e)})
        yield ReasoningEvent(step=0, event="error", message=f"再次推理异常: {e}")
        raise

    yield ReasoningEvent(step=0, event="done",
        message=f"═══ 再次推理完成 | 副本 {copy_version}",
        data={"copy_version": copy_version})


# ═══════════════════════════════════════════════════════════════
# 推演（全流程）— 根据副本模式寻路 → 检查 → 克隆 → 推理
# ═══════════════════════════════════════════════════════════════

async def walk_edge_chain_by_mode(
    copy_version: str,
    cope_mode: str,
    init_node_id: str,
    target_node_id: str = "",
    edge_type: str = "",
    weight_mode: str = "highest",
    cost_prop: str = "",
    value_prop: str = "",
    confidence_threshold: float = 0.5,
    rules: Optional[list[str]] = None,
    init_node_props: Optional[dict] = None,
    activate_exception_seed: bool = False,
) -> AsyncIterator[ReasoningEvent]:
    """根据副本模式：寻路 → 检查公理 → 克隆 → 推理。完整四步流水线。

    Args:
        copy_version/cope_mode/init_node_id/target_node_id/edge_type/... 见下方参数
        init_node_props: 初始节点属性覆盖 dict，克隆后动态覆盖到种子副本节点，无值不赋
    """
    if not copy_version:
        yield ReasoningEvent(step=0, event="error", message="copy_version 不能为空")
        return

    # 入口日志
    logger.warning(f"[walk_edge_chain_by_mode] cope_mode={cope_mode} init={init_node_id} target={target_node_id} edge_type={edge_type} cost={cost_prop} value={value_prop}")
    yield ReasoningEvent(step=0, event="log",
        message=f"  📋 收到参数: cope_mode={cope_mode} init={init_node_id} target={target_node_id} edge_type={edge_type}")

    # ── 清理旧副本节点 ──
    deleted = await clear_cope_nodes(copy_version)
    if deleted > 0:
        yield ReasoningEvent(step=0, event="log",
            message=f"🧹 清理旧副本节点 — {deleted} 个节点已删除")

    # ── Step 0: 寻路 ──
    yield ReasoningEvent(step=0, event="step_start",
        message=f"═══ Step 0: 寻路 | 模式={cope_mode} | 初始={init_node_id}")

    pf = PathFinder()
    path_result: dict = {}

    if cope_mode == "00":
        # 最短路径：初始节点 + 目标节点
        if not target_node_id:
            yield ReasoningEvent(step=0, event="error", message="最短路径模式需要 target_node_id")
            return
        yield ReasoningEvent(step=0, event="log",
            message=f"  📏 最短路径: sf={init_node_id} → sf={target_node_id}")
        path_result = await pf.shortestPath(init_node_id, target_node_id)

    elif cope_mode == "01":
        # 最优模式：初始节点 + 目标节点 + 权重
        if not target_node_id:
            yield ReasoningEvent(step=0, event="error", message="最优模式需要 target_node_id")
            return
        yield ReasoningEvent(step=0, event="log",
            message=f"  ⚖️ 权重最优路径: sf={init_node_id} → sf={target_node_id} (mode={weight_mode})")
        path_result = await pf.weightedPath(init_node_id, target_node_id, weight_mode)

    elif cope_mode == "02":
        # 全链路模式：从初始节点 BFS 全量下游，不限边类型
        yield ReasoningEvent(step=0, event="log",
            message=f"  🔗 下游遍历: sf={init_node_id} → 全边类型")
        path_result = await pf.fullChainPath(init_node_id, edge_type or "")

    elif cope_mode == "03":
        # 最小代价模式：初始节点 + 目标节点 + 自定义 cost 属性
        if not target_node_id:
            yield ReasoningEvent(step=0, event="error", message="最小代价模式需要 target_node_id")
            return
        prop = cost_prop or "ontoL_weight_value"
        yield ReasoningEvent(step=0, event="log",
            message=f"  💰 最小代价: sf={init_node_id} → sf={target_node_id} (prop={prop})")
        path_result = await pf.minCostPath(init_node_id, target_node_id,
            lambda e: float(e.get(prop) or 0))

    elif cope_mode == "04":
        # 最大价值模式：初始节点 + 目标节点 + 自定义 value 属性
        if not target_node_id:
            yield ReasoningEvent(step=0, event="error", message="最大价值模式需要 target_node_id")
            return
        prop = value_prop or "ontoL_weight_value"
        yield ReasoningEvent(step=0, event="log",
            message=f"  ⭐ 最大价值: sf={init_node_id} → sf={target_node_id} (prop={prop})")
        path_result = await pf.maxValuePath(init_node_id, target_node_id,
            lambda e: float(e.get(prop) or 0))

    else:
        yield ReasoningEvent(step=0, event="error", message=f"未知 cope_mode: {cope_mode}")
        return

    path_nodes = path_result.get("nodes", [])
    path_edges = path_result.get("edges", [])

    if not path_nodes:
        from business.reasoning.forward_reason.graph_ops import get_node as _gn, get_outgoing_inference_edges as _goe
        _MD = _MAX_SEARCH_DEPTH
        diag_a = await _gn(int(init_node_id)) if init_node_id else None
        diag_b = await _gn(int(target_node_id)) if target_node_id else None
        a_name = (diag_a.get("props", {}) or {}).get("name", "?") if diag_a else "不存在"
        b_name = (diag_b.get("props", {}) or {}).get("name", "?") if diag_b else "不存在"
        a_edges = await _goe(int(init_node_id)) if diag_a else []
        b_edges = await _goe(int(target_node_id)) if diag_b and target_node_id else []
        yield ReasoningEvent(step=0, event="error",
            message=f"寻路结果为空 — 深度{_MD}跳内无路径 | 初始: {a_name}(sf={init_node_id}) 出边{len(a_edges)}条 | 目标: {b_name}(sf={target_node_id}) 出边{len(b_edges)}条")
        return

    yield ReasoningEvent(step=0, event="step_end",
        message=f"Step 0 完成 — 找到 {len(path_nodes)} 个节点, {len(path_edges)} 条边")

    # ── Step 1: 检查数据公理 ──
    seed_sf = path_nodes[0].get("snowflake_id")
    seed_name = f"sf={seed_sf}"

    yield ReasoningEvent(step=1, event="step_start",
        message=f"═══ Step 1: 检查数据公理 | 种子 sf={seed_sf}")

    block_event = await chain_step0_check(seed_sf, copy_version)
    if block_event is not None:
        block_event.step = 1
        yield block_event
        yield ReasoningEvent(step=1, event="done", message="═══ 推理停止 — Step 1 公理校验阻断",
            data={"copy_version": copy_version, "blocked": True})
        return

    yield ReasoningEvent(step=1, event="log", message=f"  ✅ Step 1 公理校验通过 → seed sf={seed_sf}")

    # ── Step 2: 复制克隆 ──
    yield ReasoningEvent(step=2, event="step_start",
        message=f"═══ Step 2: 复制克隆 | {len(path_nodes)} 节点 + {len(path_edges)} 边 → 副本 {copy_version}")

    clone_count = 0
    edge_count = 0
    async for ev in chain_clone_and_relink(path_nodes, path_edges, copy_version, parent_step=2, init_node_props=init_node_props):
        yield ev
        if ev.event == "step_end" and ev.data:
            clone_count = ev.data.get("clone_count", 0)
            edge_count = ev.data.get("edge_count", 0)

    # 定位种子副本节点
    from business.reasoning.forward_reason.graph_ops import get_clone_by_source_id
    copy_seed_node = await get_clone_by_source_id(copy_version, seed_sf)
    if copy_seed_node is None:
        yield ReasoningEvent(step=2, event="error",
            message=f"❌ Step 2 失败 — 克隆后无法定位种子副本节点 (source_id={seed_sf})")
        return
    step3_copy_sf = copy_seed_node["props"].get("snowflake_id")

    yield ReasoningEvent(step=2, event="step_end",
        message=f"Step 2 完成 — 克隆 {clone_count} 节点, 建边 {edge_count} 条",
        data={"step3_copy_sf": step3_copy_sf, "copy_version": copy_version})

    # ── Step 3: 推理返回 ──
    edge_chain = [e.get("snowflake_id") for e in path_edges if e.get("snowflake_id") is not None]

    from business.reasoning.forward_reason.engine import _init_inference
    reset_count = await _init_inference(copy_version)
    if activate_exception_seed:
        from business.reasoning.forward_reason.graph_ops import update_node_props
        await update_node_props(step3_copy_sf, {"copy_state": "00", "ontoL_copy_state": "00"})
    if reset_count > 0:
        yield ReasoningEvent(step=3, event="log",
            message=f"  🔄 推理初始化完成 → {reset_count} 个节点已重置")

    yield ReasoningEvent(step=3, event="step_start",
        message=f"═══ Step 3: 推理返回 | 起点 copy_sf={step3_copy_sf} | {len(edge_chain)} 条边")

    try:
        async for event in chain_step2_reason(step3_copy_sf, copy_version,
                                               confidence_threshold, edge_chain, reuse_precloned=True):
            yield event
    except Exception as e:
        logger.error("reclone_reason_step3_error", extra={"error": str(e)})
        yield ReasoningEvent(step=3, event="error", message=f"边链推理异常: {e}")
        raise

    yield ReasoningEvent(step=0, event="done",
        message=f"═══ 推演完成 | 模式={cope_mode} | {clone_count} 节点, {edge_count} 边",
        data={"copy_version": copy_version, "clone_count": clone_count, "edge_count": edge_count})
