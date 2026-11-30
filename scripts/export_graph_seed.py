"""
导出当前 Memgraph 图数据库数据，按 seed_production.py 格式输出。
只导出原始节点（无 copy_version），边通过 name 引用。
"""
import asyncio, json
from config.settings import get_settings
from infrastructure.graph.neo4j import create_driver, get_driver
from business.tool.dateUtils import DateUtils

# 生成的 seed 文件的 main() 函数模板
MAIN_TEMPLATE = r'''async def main():
    s = get_settings()
    await create_driver(s.neo4j_uri, s.neo4j_user, s.neo4j_password or "")
    d = await get_driver()
    from business.tool.snowflake import SnowflakeGenerator
    sf_gen = SnowflakeGenerator(worker_id=1, datacenter_id=1)

    name_to_sf = {}
    async with d.session() as sess:
        for n in NODES:
            label = n.pop("label")
            name = n.get("name")
            sf = sf_gen.next_id()
            n["snowflake_id"] = sf
            r = await sess.run("CREATE (x:" + label + ") SET x = $props RETURN x.snowflake_id AS sf", props=n)
            rec = await r.single()
            name_to_sf[name] = rec["sf"]
            print(f"  [{label:12s}] sf={rec['sf']}  {name}")

    async with d.session() as sess:
        for src, tgt, etype, props in EDGES:
            ssf, tsf = name_to_sf[src], name_to_sf[tgt]
            esf = sf_gen.next_id()
            props["snowflake_id"] = esf
            await sess.run(
                "MATCH (a) WHERE a.snowflake_id=$ssf MATCH (b) WHERE b.snowflake_id=$tsf CREATE (a)-[r:`" + etype + "`]->(b) SET r = $props",
                ssf=ssf, tsf=tsf, props=props,
            )
            print(f"  {src} --[{etype}]--> {tgt}")

    print(f"\nDONE: {len(NODES)} nodes, {len(EDGES)} edges")
'''


async def main():
    s = get_settings()
    await create_driver(s.neo4j_uri, s.neo4j_user, s.neo4j_password or "")
    d = await get_driver()

    now = DateUtils.timestamp()
    node_list = []
    edge_list = []

    async with d.session() as sess:
        # 查所有原始节点（无 copy_version）
        result = await sess.run(
            "MATCH (n) WHERE n.copy_version IS NULL "
            "RETURN n.snowflake_id AS nid, labels(n) AS labels, properties(n) AS props "
            "ORDER BY nid"
        )
        records = [r.data() async for r in result]
        print(f"节点总数: {len(records)}")

        for rec in records:
            nid = rec["nid"]
            labels = rec["labels"]
            props = dict(rec["props"])

            label = labels[0] if labels else "Entity"

            # 构建节点 dict
            node = {"label": label, "name": props.get("name", ""),
                    "code": props.get("code", ""),
                    "ont_type": props.get("ont_type", "M_ENTITY"),
                    "create_time": props.get("create_time", now),
                    "update_time": props.get("update_time", now)}

            # 其余属性（排除已加入的和内部属性）
            skip = {"name", "code", "ont_type", "create_time", "update_time",
                    "copy_version", "source_id", "snowflake_id"}
            for k, v in props.items():
                if k not in skip:
                    node[k] = v

            node_list.append(node)
            print(f"  [{label:12s}] #{nid:>5d}  {node['name']}")

        # 查所有边（排除连接副本节点的边）
        result2 = await sess.run(
            "MATCH (a)-[r]->(b) "
            "WHERE a.copy_version IS NULL AND b.copy_version IS NULL "
            "RETURN r.snowflake_id AS rid, type(r) AS etype, properties(r) AS props, "
            "a.name AS src_name, b.name AS tgt_name "
            "ORDER BY rid"
        )
        edge_records = [r.data() async for r in result2]
        print(f"\n边总数: {len(edge_records)}")

        for rec in edge_records:
            etype = rec["etype"]
            src = rec["src_name"]
            tgt = rec["tgt_name"]
            props = dict(rec["props"])

            if "validationType" not in props:
                props["validationType"] = "Strong"
            if "description" not in props:
                props["description"] = f"{src} → {tgt}"

            edge_list.append((src, tgt, etype, props))
            print(f"  {src} --[{etype}]--> {tgt}")

    print(f"\n--- 导出完成: {len(node_list)} nodes, {len(edge_list)} edges ---")

    # 生成 seed_production.py
    lines = [
        '"""',
        '图数据库种子数据 — 从当前 Memgraph 导出',
        f'导出时间: {DateUtils.now()}',
        '严格按本体级联链构建:',
        'M_ENTITY → R_CONTAINS → M_SCENE → R_CONTAINS → M_ACTOR',
        '    → R_VERIFIED_BY → M_QUALITY → R_GOVERNS → M_RULE',
        '    → R_GOVERNS → M_BEHAVIOR → R_PRODUCES → M_ENTITY (闭环)',
        '异常 M_EXCEPTION + R_RAISES 贯穿全程，R_TRIGGERS 串联行为。',
        '"""',
        'import asyncio, json',
        'from config.settings import get_settings',
        'from infrastructure.graph.neo4j import create_driver, get_driver',
        '',
        f'NOW = {now}',
        '',
        '# ── 节点 ──',
        'NODES = [',
    ]

    for n in node_list:
        label = n.pop("label")
        lines.append(f'    {{"label":"{label}", {json.dumps(n, ensure_ascii=False)[1:]}')
        n["label"] = label  # 恢复

    lines.append(']')
    lines.append('')
    lines.append('# ── 边 ──')
    lines.append('EDGES = [')

    for src, tgt, etype, props in edge_list:
        lines.append(f'    ("{src}","{tgt}","{etype}",')
        lines.append(f'     {json.dumps(props, ensure_ascii=False)}),')

    lines.append(']')
    lines.append('')
    lines.append(MAIN_TEMPLATE)
    lines.append('')
    lines.append('')
    lines.append('if __name__ == "__main__":')
    lines.append('    asyncio.run(main())')
    lines.append('')

    output_path = "d:/OntoL-Admin-Platform/scripts/seed_production.py"
    with open(output_path, "w", encoding="utf-8") as f:
        f.write('\n'.join(lines))

    print(f"\n已写入: {output_path}")


if __name__ == "__main__":
    asyncio.run(main())
