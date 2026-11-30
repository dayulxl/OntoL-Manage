"""
导入 Memgraph 备份数据 (D:\Memgraph\bg_data\)
读取 nodes.jsonl + edges.jsonl，写入 Memgraph 图数据库。
"""
import json
import asyncio
import sys
import os

# 确保项目根目录在 sys.path 中
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from infrastructure.graph.neo4j import get_driver, create_driver


async def importNodes(driver, nodesPath: str) -> dict:
    """导入节点：读取 JSONL，逐条 CREATE 节点"""
    stats = {"total": 0, "created": 0, "skipped": 0, "errors": 0}

    with open(nodesPath, encoding="utf-8") as f:
        lines = f.readlines()

    print(f"[节点] 共 {len(lines)} 条记录，开始导入...")

    async with driver.session() as session:
        for lineIdx, line in enumerate(lines):
            if not line.strip():
                continue
            try:
                node = json.loads(line)
            except json.JSONDecodeError as e:
                print(f"  [错误] 第{lineIdx+1}行 JSON 解析失败: {e}")
                stats["errors"] += 1
                continue

            # 提取标签
            labels = node.pop("_labels", [])
            # 移除原生 _id（导入不用）
            node.pop("_id", None)

            if not labels:
                print(f"  [警告] 第{lineIdx+1}行无 _labels，跳过")
                stats["skipped"] += 1
                continue

            stats["total"] += 1
            name = node.get("name", f"node_{lineIdx}")
            sfId = node.get("snowflake_id", "")

            # 先检查是否已存在（按 snowflake_id）
            checkResult = await session.run(
                "MATCH (n {snowflake_id: $sf}) RETURN n.snowflake_id AS sid",
                sf=sfId,
            )
            record = await checkResult.single()
            if record:
                print(f"  [跳过] snowflake_id={sfId} name={name} 已存在")
                stats["skipped"] += 1
                continue

            # 构造 Cypher CREATE 语句
            labelStr = ":".join(labels)
            # 用 SET 逐属性写入，避免 Map 语法问题
            cypher = f"CREATE (n:{labelStr} {{snowflake_id: $sf}})"
            await session.run(cypher, sf=sfId)

            # 逐属性 SET
            for key, val in node.items():
                if val is None:
                    continue
                if key == "snowflake_id":
                    continue
                # 属性名需要避免 Cypher 关键字冲突，用反引号包裹
                setCypher = "MATCH (n {snowflake_id: $sf}) SET n.`" + key + "` = $val"
                try:
                    await session.run(setCypher, sf=sfId, val=val)
                except Exception as setErr:
                    print(f"  [警告] SET n.{key}={val} 失败: {setErr}")

            stats["created"] += 1
            if stats["created"] % 10 == 0:
                print(f"  进度: {stats['created']} 个节点已创建...")

    print(f"[节点] 完成: 共{stats['total']}条, 新建{stats['created']}, 跳过{stats['skipped']}, 错误{stats['errors']}")
    return stats


async def importEdges(driver, edgesPath: str) -> dict:
    """导入边：读取 JSONL，MATCH 源/目标节点 → CREATE 关系"""
    stats = {"total": 0, "created": 0, "skipped": 0, "errors": 0}

    with open(edgesPath, encoding="utf-8") as f:
        lines = f.readlines()

    print(f"[边] 共 {len(lines)} 条记录，开始导入...")

    async with driver.session() as session:
        for lineIdx, line in enumerate(lines):
            if not line.strip():
                continue
            try:
                edge = json.loads(line)
            except json.JSONDecodeError as e:
                print(f"  [错误] 第{lineIdx+1}行 JSON 解析失败: {e}")
                stats["errors"] += 1
                continue

            edgeType = edge.pop("_type", None)
            srcName = edge.pop("src_name", None)
            tgtName = edge.pop("tgt_name", None)
            edge.pop("_id", None)
            sfId = edge.get("snowflake_id", "")

            if not edgeType or not srcName or not tgtName:
                print(f"  [警告] 第{lineIdx+1}行缺少 _type/src_name/tgt_name，跳过")
                stats["skipped"] += 1
                continue

            stats["total"] += 1

            # 先检查是否已存在（按 snowflake_id）
            if sfId:
                checkResult = await session.run(
                    "MATCH ()-[r {snowflake_id: $sf}]->() RETURN r.snowflake_id AS sid",
                    sf=sfId,
                )
                record = await checkResult.single()
                if record:
                    print(f"  [跳过] edge snowflake_id={sfId} ({srcName} → {tgtName}) 已存在")
                    stats["skipped"] += 1
                    continue

            # MATCH 源和目标节点（按 name）
            # 边类型可能含特殊字符，用反引号包裹
            relType = edgeType.replace(" ", "_")
            cypher = (
                "MATCH (a {name: $srcName}), (b {name: $tgtName}) "
                f"CREATE (a)-[r:`{relType}` {{snowflake_id: $sf}}]->(b)"
            )

            try:
                await session.run(cypher, srcName=srcName, tgtName=tgtName, sf=sfId)
            except Exception as createErr:
                print(f"  [错误] CREATE EDGE ({srcName} → {tgtName}) 失败: {createErr}")
                stats["errors"] += 1
                continue

            # 逐属性 SET 到边上
            for key, val in edge.items():
                if val is None:
                    continue
                if key in ("src_name", "tgt_name", "_type", "snowflake_id"):
                    continue
                setCypher = (
                    "MATCH (a {name: $srcName})-[r:`" + relType
                    + "` {snowflake_id: $sf}]->(b {name: $tgtName}) SET r.`"
                    + key + "` = $val"
                )
                try:
                    await session.run(
                        setCypher,
                        srcName=srcName,
                        tgtName=tgtName,
                        sf=sfId,
                        val=val,
                    )
                except Exception as setErr:
                    print(f"  [警告] SET r.{key}={val} 失败: {setErr}")

            stats["created"] += 1
            if stats["created"] % 10 == 0:
                print(f"  进度: {stats['created']} 条边已创建...")

    print(f"[边] 完成: 共{stats['total']}条, 新建{stats['created']}, 跳过{stats['skipped']}, 错误{stats['errors']}")
    return stats


async def verify(driver):
    """验证导入结果"""
    async with driver.session() as session:
        # 节点统计
        result = await session.run("MATCH (n) RETURN count(n) AS cnt")
        nodeCount = (await result.single())["cnt"]

        # 边统计
        result = await session.run("MATCH ()-[r]->() RETURN count(r) AS cnt")
        edgeCount = (await result.single())["cnt"]

        # 标签分布
        print("\n[验证] 标签分布:")
        result = await session.run(
            "MATCH (n) RETURN labels(n) AS lbls, count(n) AS cnt ORDER BY cnt DESC"
        )
        async for record in result:
            print(f"  {record['lbls']}: {record['cnt']}")

        # 边类型分布
        print("\n[验证] 边类型分布:")
        result = await session.run(
            "MATCH ()-[r]->() RETURN type(r) AS t, count(r) AS cnt ORDER BY cnt DESC"
        )
        async for record in result:
            print(f"  {record['t']}: {record['cnt']}")

        print(f"\n[验证] 总计: {nodeCount} 节点, {edgeCount} 边")


async def main():
    # 路径
    baseDir = r"D:\Memgraph\bg_data"
    nodesPath = os.path.join(baseDir, "nodes.jsonl")
    edgesPath = os.path.join(baseDir, "edges.jsonl")

    # 检查文件存在
    if not os.path.exists(nodesPath):
        print(f"[错误] 找不到节点文件: {nodesPath}")
        return
    if not os.path.exists(edgesPath):
        print(f"[错误] 找不到边文件: {edgesPath}")
        return

    print("=" * 50)
    print("Memgraph 备份数据导入工具")
    print(f"节点文件: {nodesPath}")
    print(f"边文件:   {edgesPath}")
    print("=" * 50)

    # 获取驱动
    print("\n连接 Memgraph...")
    # 初始化驱动（bolt://localhost:7687，无认证）
    await create_driver("bolt://127.0.0.1:7687", "", "")
    driver = await get_driver()
    print("连接成功！\n")

    # 导入节点
    nodeStats = await importNodes(driver, nodesPath)

    # 导入边
    edgeStats = await importEdges(driver, edgesPath)

    # 验证
    await verify(driver)

    print("\n" + "=" * 50)
    print("导入完成！")
    print(f"  节点: 新建 {nodeStats['created']}, 跳过 {nodeStats['skipped']}, 错误 {nodeStats['errors']}")
    print(f"  边:   新建 {edgeStats['created']}, 跳过 {edgeStats['skipped']}, 错误 {edgeStats['errors']}")
    print("=" * 50)


if __name__ == "__main__":
    asyncio.run(main())
