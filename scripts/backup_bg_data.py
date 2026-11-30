"""备份当前 Memgraph 数据到 D:/Memgraph/bg_data"""
import json, sys; sys.path.insert(0, "d:/OntoL-Admin-Platform")
from config.settings import get_settings; from neo4j import GraphDatabase

s = get_settings()
drv = GraphDatabase.driver(s.neo4j_uri, auth=(s.neo4j_user, s.neo4j_password))

with drv.session() as session:
    # 备份节点
    nodes = list(session.run("MATCH (n) WHERE n.copy_version IS NULL OR n.copy_version = '' RETURN n"))
    with open("d:/Memgraph/bg_data/nodes.jsonl", "w", encoding="utf-8") as f:
        for rec in nodes:
            n = rec["n"]
            d = dict(n.items())
            d["_labels"] = list(n.labels)
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    print(f"节点: {len(nodes)}")

    # 备份边
    edges = list(session.run("MATCH (a)-[e]->(b) WHERE e.copy_version IS NULL OR e.copy_version = '' RETURN a, e, b"))
    with open("d:/Memgraph/bg_data/edges.jsonl", "w", encoding="utf-8") as f:
        for rec in edges:
            ed = dict(rec["e"].items())
            ed["_type"] = rec["e"].type
            ed["src_name"] = rec["a"].get("name", "")
            ed["tgt_name"] = rec["b"].get("name", "")
            f.write(json.dumps(ed, ensure_ascii=False) + "\n")
    print(f"边: {len(edges)}")

    # 摘要
    nc = session.run("MATCH (n) RETURN count(n)").single().value()
    ec = session.run("MATCH ()-[e]->() RETURN count(e)").single().value()
    with open("d:/Memgraph/bg_data/summary.json", "w", encoding="utf-8") as f:
        json.dump({"nodes": nc, "edges": ec, "original_nodes": len(nodes), "original_edges": len(edges)}, f, ensure_ascii=False, indent=2)
    print(f"摘要: 总节点={nc} 总边={ec} 原始节点={len(nodes)} 原始边={len(edges)}")

drv.close()
print("备份完成")
