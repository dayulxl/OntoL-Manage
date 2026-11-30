"""路径过滤引擎 — filterPath 统一过滤 + 路径优选。"""

from typing import Callable, Optional

from common.utils.logger import get_logger
from infrastructure.graph.neo4j import get_driver

logger = get_logger(__name__)


def _buildResult(nodesList: list, edgesList: list, **extra) -> dict:
    nodeMap = {n["snowflake_id"]: n for n in nodesList if n.get("snowflake_id") is not None}
    edgeMap = {e["snowflake_id"]: e for e in edgesList if e.get("snowflake_id") is not None}
    return {"nodes": list(nodeMap.values()), "edges": list(edgeMap.values()), **extra}


async def filterPathByLambda(
    pathResult: dict,
    nodeFns: Optional[list[Callable[[dict], bool]]] = None,
    edgeFns: Optional[list[Callable[[dict], bool]]] = None,
    keepOrphanNodes: bool = False,
) -> dict:
    nodes = pathResult.get("nodes", [])
    edges = pathResult.get("edges", [])
    if not nodes and not edges:
        return {**pathResult, "filter_stats": {"before_nodes": 0, "after_nodes": 0, "before_edges": 0, "after_edges": 0}}

    beforeNodes = len(nodes); beforeEdges = len(edges)
    nodeFns = nodeFns or []; edgeFns = edgeFns or []

    if not nodeFns and not edgeFns:
        return {**pathResult, "filter_stats": {"before_nodes": beforeNodes, "after_nodes": beforeNodes, "before_edges": beforeEdges, "after_edges": beforeEdges}}

    driver = await get_driver(); keepNodeSfs = set()

    async with driver.session() as session:
        if nodeFns:
            sfList = [n.get("snowflake_id") for n in nodes if n.get("snowflake_id") is not None]
            nodeFullProps = {}
            for i in range(0, len(sfList), 100):
                r = await session.run("UNWIND $sfs AS sf MATCH (n {snowflake_id: sf}) RETURN n", sfs=sfList[i:i+100])
                async for rec in r:
                    n = rec["n"]; sf = n.get("snowflake_id")
                    if sf is not None: nodeFullProps[sf] = dict(n)
            for n in nodes:
                sf = n.get("snowflake_id")
                if sf is None: continue
                props = nodeFullProps.get(sf, {}); keep = True
                for fn in nodeFns:
                    try:
                        if not fn(props): keep = False; break
                    except Exception: keep = False; break
                if keep: keepNodeSfs.add(sf)
        else:
            for n in nodes:
                sf = n.get("snowflake_id")
                if sf is not None: keepNodeSfs.add(sf)

        keepEdges = []
        if edges:
            edgeFullProps = {}
            if edgeFns:
                edgeSfList = [e.get("snowflake_id") for e in edges if e.get("snowflake_id") is not None]
                for i in range(0, len(edgeSfList), 100):
                    r = await session.run("UNWIND $sfs AS sf MATCH ()-[e {snowflake_id: sf}]->() RETURN e", sfs=edgeSfList[i:i+100])
                    async for rec in r:
                        e = rec["e"]; esf = e.get("snowflake_id")
                        if esf is not None: edgeFullProps[esf] = dict(e)
            for e in edges:
                keep = True
                if edgeFns:
                    props = edgeFullProps.get(e.get("snowflake_id"), {})
                    for fn in edgeFns:
                        try:
                            if not fn(props): keep = False; break
                        except Exception: keep = False; break
                if keep:
                    src = e.get("source_snowflake_id"); tgt = e.get("target_snowflake_id")
                    if src not in keepNodeSfs or tgt not in keepNodeSfs: keep = False
                if keep: keepEdges.append(e)

        if not keepOrphanNodes:
            connectedSfs = set()
            for e in keepEdges:
                if e.get("source_snowflake_id"): connectedSfs.add(e["source_snowflake_id"])
                if e.get("target_snowflake_id"): connectedSfs.add(e["target_snowflake_id"])
            finalNodeSfs = keepNodeSfs & connectedSfs
        else:
            finalNodeSfs = keepNodeSfs
        finalNodes = [n for n in nodes if n.get("snowflake_id") in finalNodeSfs]

    afterNodes = len(finalNodes); afterEdges = len(keepEdges)
    return _buildResult(finalNodes, keepEdges,
                        filter_stats={"before_nodes": beforeNodes, "after_nodes": afterNodes,
                                      "before_edges": beforeEdges, "after_edges": afterEdges})


async def filterPath(
    pathResult: dict,
    nodeName: Optional[str] = None,
    nodeProps: Optional[dict] = None,
    edgeType: Optional[str] = None,
    edgeProps: Optional[dict] = None,
    nodeFns: Optional[list[Callable[[dict], bool]]] = None,
    edgeFns: Optional[list[Callable[[dict], bool]]] = None,
    keepOrphanNodes: bool = False,
    pickMode: str = "",
) -> dict:
    """按条件过滤 + 路径优选。pickMode 与推理机 cope_mode 一致。

    pickMode="" — 不过滤路径
    pickMode="03" — 最小代价（默认按 ontoL_weight_value 属性值最小）
    pickMode="04" — 最大价值（默认按 ontoL_weight_value 属性值最大），如 "04:custom_score" 指定其他属性
    """
    combinedNodeFns = list(nodeFns or [])
    combinedEdgeFns = list(edgeFns or [])
    if nodeName and nodeName.strip():
        _nm = nodeName.strip()
        combinedNodeFns.append(lambda p, n=_nm: n in str(p.get("name", "")))
    if nodeProps:
        _np = dict(nodeProps)
        combinedNodeFns.append(lambda p, np=_np: all(str(p.get(k, "")) == str(v) for k, v in np.items()))
    if edgeType and edgeType.strip():
        _et = edgeType.strip()
        combinedEdgeFns.append(lambda p, t=_et: p.get("type") == t)
    if edgeProps:
        _ep = dict(edgeProps)
        combinedEdgeFns.append(lambda p, ep=_ep: all(str(p.get(k, "")) == str(v) for k, v in ep.items()))

    result = await filterPathByLambda(
        pathResult,
        nodeFns=combinedNodeFns if combinedNodeFns else None,
        edgeFns=combinedEdgeFns if combinedEdgeFns else None,
        keepOrphanNodes=keepOrphanNodes)

    edges = result.get("edges", [])
    if pickMode and len(edges) > 1:
        if pickMode.startswith("03"):
            # 最小代价 — 默认使用关系模板的系统权重字段
            prop = pickMode.split(":", 1)[1] if ":" in pickMode else "ontoL_weight_value"
            result["edges"] = [min(edges, key=lambda e: float(e.get(prop, 0) or 0))]
        elif pickMode.startswith("04"):
            # 最大价值 — 默认使用关系模板的系统权重字段
            prop = pickMode.split(":", 1)[1] if ":" in pickMode else "ontoL_weight_value"
            result["edges"] = [max(edges, key=lambda e: float(e.get(prop, 0) or 0))]

        if len(result["edges"]) == 1 and result.get("nodes"):
            selected = result["edges"][0]
            source_sf = selected.get("source_snowflake_id")
            target_sf = selected.get("target_snowflake_id")
            by_sf = {node.get("snowflake_id"): node for node in result["nodes"]}
            result["nodes"] = [by_sf[sf] for sf in dict.fromkeys((source_sf, target_sf)) if sf in by_sf]
            result["filter_stats"]["after_nodes"] = len(result["nodes"])
            result["filter_stats"]["after_edges"] = 1

    return result
