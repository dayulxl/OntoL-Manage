"""跑推演：项目(XMMC=项目管理系统建设) → 多实例裂变 → 全链路。"""
import asyncio
import json

from config.settings import Settings
from infrastructure.graph.neo4j import create_driver, close_driver


async def main():
    s = Settings()
    await create_driver(s.neo4j_uri, s.neo4j_user, s.neo4j_password or "")
    out = {"events": [], "edge_summary": [], "error": None, "clone_node_names": []}
    try:
        from infrastructure.graph.neo4j import get_driver
        driver = await get_driver()
        seed_sf = 877735030196146176
        nodeMap, edgeMap, visited = {}, {}, set()
        queue = [(seed_sf, 0)]
        async with driver.session() as session:
            while queue and len(nodeMap) < 1000:
                sf, depth = queue.pop(0)
                if sf in visited: continue
                visited.add(sf)
                nr = await session.run("MATCH (n {snowflake_id: $sf}) WHERE n.copy_version IS NULL OR n.copy_version = '' RETURN n", sf=sf)
                rec = await nr.single()
                if rec:
                    n = rec["n"]
                    nodeMap[sf] = {"snowflake_id": n.get("snowflake_id"), "labels": list(n.labels), "properties": dict(n.items())}
                if depth >= 20: continue
                er = await session.run("MATCH (n {snowflake_id: $sf})-[e]->(m) WHERE (n.copy_version IS NULL OR n.copy_version='') AND (m.copy_version IS NULL OR m.copy_version='') AND (e.copy_version IS NULL OR e.copy_version='') RETURN e, m", sf=sf)
                async for rec in er:
                    e = rec["e"]; m = rec["m"]
                    msf = m.get("snowflake_id"); esf = e.get("snowflake_id")
                    if msf is None or esf is None: continue
                    if msf not in nodeMap:
                        nodeMap[msf] = {"snowflake_id": msf, "labels": list(m.labels), "properties": dict(m.items())}
                    if esf not in edgeMap:
                        edgeMap[esf] = {"snowflake_id": esf, "type": e.type, "source_snowflake_id": sf, "target_snowflake_id": msf, "properties": dict(e.items())}
                    if msf not in visited: queue.append((msf, depth + 1))

        nodes = list(nodeMap.values()); edges = list(edgeMap.values())
        init_props = {"XMMC": "项目管理系统建设"}

        from business.reasoning.forward_reason.forward_target_chain_reason.engine_api_chat import filter_engine
        async for ev in filter_engine(pathResult={"nodes": nodes, "edges": edges}, confidence_threshold=0.5, copy_version="", init_node_props=init_props):
            if ev.event == "edge_card":
                src = ev.data.get("source", {}).get("name", "")
                tgt = ev.data.get("target", {}).get("name", "")
                out["edge_summary"].append({"src": src, "tgt": tgt, "status": ev.data.get("status"),
                                            "pre_msg": (ev.data.get("target", {}).get("precondition_msg") or "")[:120]})
            elif ev.event == "error":
                out["error"] = ev.message

        # 查副本空间实际克隆了多少节点
        from business.reasoning.forward_reason.graph_ops import run_cypher
        r = await run_cypher("MATCH (n) WHERE n.copy_version IS NOT NULL AND n.copy_version <> '' RETURN n.name AS name, count(*) AS c")
        out["copy_node_count_by_name"] = [dict(x) for x in r.get("records", [])]
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {e}"
        import traceback
        out["traceback"] = traceback.format_exc()[-1500:]
    finally:
        await close_driver()

    with open("d:/OntoL-Admin-Platform/_tmp_run3.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2, default=str)
    print("WROTE")


if __name__ == "__main__":
    asyncio.run(main())
