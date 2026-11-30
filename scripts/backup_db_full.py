"""
数据库全量备份 — SQLite（ontol.db + ontol_sys.db）+ Memgraph 图数据。
输出: infrastructure/db/backup/<类型>_年-月-日_时-分-秒.ext
用法: PYTHONPATH=d:/OntoL-Admin-Platform python scripts/backup_db_full.py
"""
import asyncio, json, sys, os, shutil, sqlite3
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.settings import get_settings
from infrastructure.graph.neo4j import create_driver, get_driver
from business.tool.dateUtils import DateUtils


# 备份时间戳 — 格式: 年-月-日_时-分-秒
backup_ts = DateUtils.now().replace(" ", "_").replace(":", "-")

# 备份目录
BACKUP_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "infrastructure", "db", "backup")


def backup_sqlite():
    """备份 SQLite 数据库 — WAL checkpoint + 文件复制"""
    s = get_settings()
    db_map = {
        "ontol": s.sqlite_db_path,
        "ontol_sys": s.sqlite_sys_db_path,
    }

    print("[1/2] SQLite WAL Checkpoint + 备份...")
    os.makedirs(BACKUP_DIR, exist_ok=True)

    for db_type, db_path in db_map.items():
        if not os.path.exists(db_path):
            print(f"  ⚠ {db_path} 不存在，跳过")
            continue

        # WAL Checkpoint — 将未提交写入合并到主文件
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.close()

        # 复制数据库文件
        out_path = os.path.join(BACKUP_DIR, f"{db_type}_{backup_ts}.db")
        shutil.copy2(db_path, out_path)
        size_kb = os.path.getsize(out_path) / 1024
        print(f"  {db_type}.db: {size_kb:.0f}KB ✓")


async def backup_memgraph():
    """备份 Memgraph 图数据库 — 全量节点和边导出 JSON"""
    s = get_settings()
    await create_driver(s.neo4j_uri, s.neo4j_user, s.neo4j_password or "")
    d = await get_driver()

    nodes = []
    edges = []

    async with d.session() as sess:
        # 查所有节点（含副本）
        result = await sess.run(
            "MATCH (n) RETURN n.snowflake_id AS nid, labels(n) AS labels, properties(n) AS props ORDER BY nid"
        )
        records = [r.data() async for r in result]
        for rec in records:
            nodes.append({
                "nid": rec["nid"],
                "labels": rec["labels"],
                "props": dict(rec["props"]),
            })

        # 查所有边（含副本）
        result2 = await sess.run(
            "MATCH (a)-[r]->(b) "
            "RETURN r.snowflake_id AS rid, type(r) AS etype, properties(r) AS props, "
            "a.snowflake_id AS src_nid, b.snowflake_id AS tgt_nid ORDER BY rid"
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

    backup = {
        "export_time": DateUtils.now(),
        "export_timestamp": DateUtils.timestamp(),
        "node_count": len(nodes),
        "edge_count": len(edges),
        "nodes": nodes,
        "edges": edges,
    }

    os.makedirs(BACKUP_DIR, exist_ok=True)
    out_path = os.path.join(BACKUP_DIR, f"graph_{backup_ts}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(backup, f, ensure_ascii=False, indent=2)

    print(f"  节点: {len(nodes)}")
    print(f"  边:   {len(edges)}")

    # 按 copy_version 分组统计
    cv_counts = {}
    for n in nodes:
        cv = n["props"].get("copy_version", "__原始__")
        cv_counts[cv] = cv_counts.get(cv, 0) + 1
    print(f"  copy_version 分布:")
    for cv, cnt in sorted(cv_counts.items(), key=lambda x: str(x[0])):
        print(f"    {cv}: {cnt} 个节点")


async def main():
    print("=== 数据库全量备份 ===")
    backup_sqlite()
    print("[2/2] Memgraph 图导出...")
    await backup_memgraph()

    print(f"\n=== 备份完成 ===")
    for f in sorted(os.listdir(BACKUP_DIR)):
        if backup_ts in f:
            print(f"  infrastructure/db/backup/{f}")


if __name__ == "__main__":
    asyncio.run(main())
