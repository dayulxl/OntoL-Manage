"""
全量导出 Memgraph 图数据库所有数据（含副本节点/边）到 JSON 备份文件。
输出: infrastructure/db/backup/backup_graph_<timestamp>.json
"""
import argparse
import asyncio
import json
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.settings import get_settings
from infrastructure.graph.neo4j import create_driver, get_driver
from business.tool.dateUtils import DateUtils


async def main(uri: str | None = None, output_dir: str | None = None):
    s = get_settings()
    source_uri = uri or s.neo4j_uri
    await create_driver(source_uri, "" if uri else s.neo4j_user, "" if uri else s.neo4j_password or "")
    d = await get_driver()

    nodes = []
    edges = []

    async with d.session() as sess:
        # 查所有节点（含副本节点）
        result = await sess.run(
            "MATCH (n) RETURN n.snowflake_id AS nid, labels(n) AS labels, properties(n) AS props "
            "ORDER BY nid"
        )
        records = [r.data() async for r in result]
        for rec in records:
            nodes.append({
                "nid": rec["nid"],
                "labels": rec["labels"],
                "props": dict(rec["props"]),
            })

        # 查所有边（含副本边）
        result2 = await sess.run(
            "MATCH (a)-[r]->(b) "
            "RETURN r.snowflake_id AS rid, type(r) AS etype, properties(r) AS props, "
            "a.snowflake_id AS src_nid, b.snowflake_id AS tgt_nid "
            "ORDER BY rid"
        )
        edge_records = [r.data() async for r in result2]
        for rec in edge_records:
            edges.append({
                "rid": rec["rid"],
                "etype": rec["etype"],
                "props": dict(rec["props"]),
                "src_nid": rec["src_nid"],
                "tgt_nid": rec["tgt_nid"],
            })

    # 构建备份 JSON
    backup = {
        "export_time": DateUtils.now(),
        "export_timestamp": DateUtils.timestamp(),
        "source_uri": source_uri,
        "node_count": len(nodes),
        "edge_count": len(edges),
        "nodes": nodes,
        "edges": edges,
    }

    # 输出文件名 — 格式: graph_年-月-日_时-分-秒.json
    backup_ts = DateUtils.now().replace(" ", "_").replace(":", "-")
    backup_dir = output_dir or os.path.join(
        os.path.dirname(os.path.dirname(__file__)), "infrastructure", "db", "backup"
    )
    os.makedirs(backup_dir, exist_ok=True)
    out_path = os.path.join(backup_dir, f"graph_{backup_ts}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(backup, f, ensure_ascii=False, indent=2, default=str)

    print(f"节点: {len(nodes)}")
    print(f"边:   {len(edges)}")
    print(f"\n已写入: {out_path}")

    # 按 copy_version 分组统计
    cv_counts = {}
    for n in nodes:
        cv = n["props"].get("copy_version", "__原始__")
        cv_counts[cv] = cv_counts.get(cv, 0) + 1
    print(f"\ncopy_version 分布:")
    for cv, cnt in sorted(cv_counts.items(), key=lambda x: str(x[0])):
        print(f"  {cv}: {cnt} 个节点")

    # 按边类型分组统计
    et_counts = {}
    for e in edges:
        et = e["etype"]
        et_counts[et] = et_counts.get(et, 0) + 1
    print(f"\n边类型分布:")
    for et, cnt in sorted(et_counts.items(), key=lambda x: -x[1]):
        print(f"  {et}: {cnt} 条")

    await d.close()


def parse_args():
    parser = argparse.ArgumentParser(description="Export all Memgraph graph data to a JSON backup.")
    parser.add_argument("--uri", help="Source Bolt/Memgraph URI. Defaults to configured graph database.")
    parser.add_argument("--output-dir", help="Directory for the timestamped backup JSON.")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    asyncio.run(main(args.uri, args.output_dir))
