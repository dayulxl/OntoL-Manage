"""
图数据库安全删除工具
--------------------
所有 Memgraph 节点/边删除操作的唯一安全入口。

安全规则（强制）：
  1. 删除前先查完整快照（节点属性 + 关联边 + 邻居信息）
  2. 快照写入本地 JSON 备份文件（可恢复）
  3. 打印快照到终端，用户确认后才执行删除
  4. 禁止绕过此工具直接跑 DELETE / DETACH DELETE

用法:
  import asyncio
  from business.tool.graph_deleter import safe_delete_nodes

  asyncio.run(safe_delete_nodes([945, 946], reason="清除重复的氯离子节点"))

备份文件位置:
  scripts/graph_deletion_backups/backup_<timestamp>_<reason>.json
"""

import asyncio, json, os
from pathlib import Path
from typing import Optional

from business.tool.dateUtils import DateUtils
from infrastructure.graph.neo4j import get_driver
from business.reasoning.forward_reason.graph_ops import _auto_props


# 备份目录（相对于项目根目录）
_BACKUP_DIR = Path(__file__).resolve().parent.parent.parent / "scripts" / "graph_deletion_backups"


def _ensure_backup_dir() -> Path:
    """确保备份目录存在。"""
    _BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    return _BACKUP_DIR


async def _query_node_snapshot(node_sf: int) -> Optional[dict]:
    """查询单个节点的完整快照：属性 + 所有出入边 + 关联邻居节点。

    Returns:
        None 如果节点不存在。
        {
          "sf": int,
          "labels": [...],
          "props": {...},
          "in_edges": [{etype, edge_id, edge_props, neighbor_id, neighbor_name, neighbor_type}],
          "out_edges": [{...}],
        }
    """
    driver = await get_driver()
    async with driver.session() as session:
        # 查节点本身
        r = await session.run(
            "MATCH (n) WHERE n.snowflake_id = $sf "
            "RETURN n.snowflake_id AS sf, labels(n) AS labels, properties(n) AS props",
            sf=node_sf,
        )
        rec = await r.single()
        if rec is None:
            return None

        snapshot = {
            "sf": rec["sf"],
            "labels": rec["labels"],
            "props": _auto_props(dict(rec["props"])),
            "in_edges": [],
            "out_edges": [],
        }

        # 查所有入边
        r = await session.run(
            "MATCH (m)-[e]->(n) WHERE n.snowflake_id = $sf "
            "RETURN type(e) AS etype, e.snowflake_id AS eid, properties(e) AS eprops, "
            "m.snowflake_id AS neighbor_sf, m.name AS neighbor_name, "
            "m.ont_type AS neighbor_type, m.copy_version AS neighbor_cv",
            sf=node_sf,
        )
        async for edge_rec in r:
            snapshot["in_edges"].append({
                "edge_type": edge_rec["etype"],
                "edge_id": edge_rec["eid"],
                "edge_props": _auto_props(dict(edge_rec["eprops"])),
                "neighbor_sf": edge_rec["neighbor_sf"],
                "neighbor_name": edge_rec["neighbor_name"],
                "neighbor_type": edge_rec["neighbor_type"],
                "neighbor_copy_version": edge_rec["neighbor_cv"],
            })

        # 查所有出边
        r = await session.run(
            "MATCH (n)-[e]->(m) WHERE n.snowflake_id = $sf "
            "RETURN type(e) AS etype, e.snowflake_id AS eid, properties(e) AS eprops, "
            "m.snowflake_id AS neighbor_sf, m.name AS neighbor_name, "
            "m.ont_type AS neighbor_type, m.copy_version AS neighbor_cv",
            sf=node_sf,
        )
        async for edge_rec in r:
            snapshot["out_edges"].append({
                "edge_type": edge_rec["etype"],
                "edge_id": edge_rec["eid"],
                "edge_props": _auto_props(dict(edge_rec["eprops"])),
                "neighbor_sf": edge_rec["neighbor_sf"],
                "neighbor_name": edge_rec["neighbor_name"],
                "neighbor_type": edge_rec["neighbor_type"],
                "neighbor_copy_version": edge_rec["neighbor_cv"],
            })

        return snapshot


def _format_snapshot(snapshots: list[dict]) -> str:
    """将节点快照列表格式化为可读文本。"""
    lines = []
    for sn in snapshots:
        if sn is None:
            continue
        nid = sn["sf"]
        name = sn["props"].get("name", "?")
        code = sn["props"].get("code", "?")
        ont = sn["props"].get("ont_type", "?")
        cv = sn["props"].get("copy_version", None)
        gf = sn["props"].get("source_id")
        labels = sn["labels"]
        is_copy = "COPY" if cv else "ORIGINAL"

        lines.append(f"{'─'*60}")
        lines.append(f"  #{nid} | [{is_copy}] {name} | code={code} | type={ont}")
        lines.append(f"  labels: {labels}")
        if cv:
            lines.append(f"  copy_version: {cv}")
        if gf:
            lines.append(f"  source_id: {gf}")
        lines.append(f"  properties ({len(sn['props'])} keys):")
        for k, v in sn["props"].items():
            if k in ("name", "code", "ont_type", "copy_version", "source_id"):
                continue
            v_str = str(v)
            if len(v_str) > 80:
                v_str = v_str[:77] + "..."
            lines.append(f"    {k}: {v_str}")

        lines.append(f"  edges:")
        lines.append(f"    IN  ({len(sn['in_edges'])}):")
        for e in sn["in_edges"]:
            cv_tag = f" [cv={e['neighbor_copy_version']}]" if e.get("neighbor_copy_version") else ""
            lines.append(
                f"      sf={e['neighbor_sf']} --[{e['edge_type']}]--> sf={nid}"
                f"  (neighbor: {e['neighbor_name']} | {e['neighbor_type']}){cv_tag}"
            )
            for ek, ev in e["edge_props"].items():
                ev_s = str(ev)
                if len(ev_s) > 80:
                    ev_s = ev_s[:77] + "..."
                lines.append(f"        edge_prop.{ek}: {ev_s}")

        lines.append(f"    OUT ({len(sn['out_edges'])}):")
        for e in sn["out_edges"]:
            cv_tag = f" [cv={e['neighbor_copy_version']}]" if e.get("neighbor_copy_version") else ""
            lines.append(
                f"      #{nid} --[{e['edge_type']}]--> #{e['neighbor_sf']}"
                f"  (neighbor: {e['neighbor_name']} | {e['neighbor_type']}){cv_tag}"
            )
            for ek, ev in e["edge_props"].items():
                ev_s = str(ev)
                if len(ev_s) > 80:
                    ev_s = ev_s[:77] + "..."
                lines.append(f"        edge_prop.{ek}: {ev_s}")

    lines.append(f"{'─'*60}")
    return "\n".join(lines)


async def snapshot_nodes(node_ids: list[int]) -> list[Optional[dict]]:
    """查询一批节点的完整快照（不删除，只查）。

    Returns:
        [snapshot_dict, ...]  None 表示该节点不存在。
    """
    # 并发查所有节点快照
    snapshots = await asyncio.gather(*[_query_node_snapshot(nid) for nid in node_ids])
    return list(snapshots)


async def safe_delete_nodes(
    node_ids: list[int],
    reason: str = "",
    confirmed: bool = False,
) -> dict:
    """安全删除节点及其关联边。

    流程:
      1. 逐节点查询完整快照（属性 + 出入边 + 邻居）
      2. 写入本地 JSON 备份文件
      3. 打印快照摘要
      4. 若 confirmed=False → 返回快照但不删除（等用户确认再调一次 confirmed=True）
      5. 若 confirmed=True → 执行 DETACH DELETE

    Args:
        node_ids: 待删除的节点 ID 列表
        reason: 删除原因（用于备份文件名和日志）
        confirmed: 必须为 True 才会真正执行删除，False 时仅查询快照

    Returns:
        {
            "deleted": [...],
            "not_found": [...],
            "backup_file": "..." | None,
            "snapshots": [{...}, ...],
            "error": "..." | None,
        }
    """
    # 步骤 1：查询完整快照
    snapshots = await snapshot_nodes(node_ids)
    found_snapshots = [s for s in snapshots if s is not None]
    not_found = [node_ids[i] for i, s in enumerate(snapshots) if s is None]

    # 统计快照信息
    copy_count = sum(1 for s in found_snapshots if s["props"].get("copy_version"))
    original_count = len(found_snapshots) - copy_count

    # 步骤 2：写入 JSON 备份
    backup_file = None
    if found_snapshots:
        _ensure_backup_dir()
        ts = DateUtils.compact()
        safe_reason = reason.replace(" ", "_").replace("/", "_")[:60] if reason else "no_reason"
        backup_file = _BACKUP_DIR / f"backup_{ts}_{safe_reason}.json"

        # 转换为可序列化格式（处理 datetime/timestamp 等）
        backup_data = {
            "deleted_at": ts,
            "reason": reason,
            "node_count": len(found_snapshots),
            "original_count": original_count,
            "copy_count": copy_count,
            "snapshots": _snapshots_to_serializable(found_snapshots),
        }
        with open(backup_file, "w", encoding="utf-8") as f:
            json.dump(backup_data, f, ensure_ascii=False, indent=2)

    # 步骤 3：打印快照
    print(f"\n{'='*60}")
    print(f"  Graph Safe Delete — Snapshot Report")
    print(f"{'='*60}")
    print(f"  Reason: {reason or '(not specified)'}")
    print(f"  To delete: {len(node_ids)} nodes")
    print(f"    Found:  {len(found_snapshots)} ({original_count} original + {copy_count} copy)")
    print(f"    Not found: {len(not_found)}")
    if backup_file:
        print(f"  Backup: {backup_file}")
    print()

    print(_format_snapshot(found_snapshots))

    # 打印丢失的节点
    for nid in not_found:
        print(f"  [WARN] Node #{nid}: NOT FOUND in graph")

    if not confirmed:
        print(f"\n  >>> Review the snapshot above carefully <<<")
        print(f"  >>> If confirmed, call again with confirmed=True to execute deletion <<<")
        return {
            "deleted": [],
            "not_found": not_found,
            "backup_file": str(backup_file) if backup_file else None,
            "snapshots": found_snapshots,
            "error": None,
        }

    # 步骤 4：执行删除
    deleted = []
    driver = await get_driver()
    async with driver.session() as session:
        for sf in node_ids:
            # 删除前再确认节点还存在
            r = await session.run("MATCH (n) WHERE n.snowflake_id = $sf RETURN n.snowflake_id AS sf", sf=sf)
            if await r.single() is None:
                continue
            await session.run("MATCH (n) WHERE n.snowflake_id = $sf DETACH DELETE n", sf=sf)
            deleted.append(sf)
            print(f"  [DELETED] sf={sf}")

    print(f"\n  Done. {len(deleted)} nodes deleted.")
    return {
        "deleted": deleted,
        "not_found": not_found,
        "backup_file": str(backup_file) if backup_file else None,
        "snapshots": found_snapshots,
        "error": None,
    }


def _snapshots_to_serializable(snapshots: list[dict]) -> list[dict]:
    """将快照转换为 JSON 可序列化格式（处理 datetime/数字类型）。"""
    import json as _json

    # 先 round-trip 一把处理常见问题
    # 但实际上直接存就行，dict 里的值都是 str/int/float/bool/list
    # 主要风险是 props 里有特殊对象，用 default=str 兜底
    result = []
    for s in snapshots:
        result.append(_json.loads(_json.dumps(s, default=str)))
    return result


async def safe_delete_by_name(name: str, confirmed: bool = False) -> dict:
    """按 name 查找并安全删除节点（先查快照再删）。

    Args:
        name: 节点 name 属性值
        confirmed: 必须为 True 才执行删除

    Returns:
        同 safe_delete_nodes
    """
    driver = await get_driver()
    async with driver.session() as session:
        r = await session.run(
            "MATCH (n) WHERE n.name = $name RETURN n.snowflake_id AS sf ORDER BY n.snowflake_id",
            name=name,
        )
        ids = [rec["sf"] async for rec in r]

    if not ids:
        print(f"  [WARN] No nodes found with name='{name}'")
        return {"deleted": [], "not_found": [], "backup_file": None, "snapshots": [], "error": None}

    return await safe_delete_nodes(ids, reason=f"delete_by_name_{name}", confirmed=confirmed)
