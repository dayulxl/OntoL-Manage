"""从 D:/Memgraph/bg_data 还原图数据"""
import json, sys
sys.path.insert(0, "d:/OntoL-Admin-Platform")
from config.settings import get_settings
from neo4j import GraphDatabase

s = get_settings()
drv = GraphDatabase.driver(s.neo4j_uri, auth=(s.neo4j_user, s.neo4j_password))

with drv.session() as session:
    # 1. 清空全图
    r = session.run("MATCH (n) DETACH DELETE n RETURN count(n)")
    print(f"清空: {r.single().value()} 个节点已删除")

    # 2. 导入节点
    nodes = []
    with open("d:/Memgraph/bg_data/nodes.jsonl", encoding="utf-8") as f:
        for line in f:
            nodes.append(json.loads(line))
    print(f"读取节点: {len(nodes)}")

    skip = {"_id", "_labels"}
    for i, nd in enumerate(nodes):
        label = nd["_labels"][0] if nd["_labels"] else "Entity"
        props = {k: v for k, v in nd.items() if k not in skip and v is not None and v != ""}
        sf = int(props.pop("snowflake_id", 0))
        session.run(f"CREATE (n:`{label}`) SET n = $props SET n.snowflake_id = {sf}", props=props)
        if (i + 1) % 20 == 0:
            print(f"  节点: {i+1}/{len(nodes)}")
    print(f"节点导入完成: {len(nodes)}")

    # 3. 导入边 — 用 query 变量逐个拼接，避免 f-string 被 bash 吃
    edges = []
    with open("d:/Memgraph/bg_data/edges.jsonl", encoding="utf-8") as f:
        for line in f:
            edges.append(json.loads(line))
    print(f"读取边: {len(edges)}")

    skip_e = {"_id", "_type", "type", "src_name", "tgt_name"}
    ok, fail = 0, 0
    for i, ed in enumerate(edges):
        # 边类型全部设为 R
        rel_type = "R"
        props = {k: v for k, v in ed.items() if k not in skip_e and v is not None and v != ""}
        esf = int(props.pop("snowflake_id", 0))
        try:
            result = session.run(
                "MATCH (a {name: $sn}), (b {name: $tn}) "
                "CREATE (a)-[r:`" + rel_type + "`]->(b) SET r = $props SET r.snowflake_id = " + str(esf) + " RETURN count(r) AS c",
                sn=ed["src_name"], tn=ed["tgt_name"], props=props
            )
            rec = result.single()
            if rec and rec["c"] > 0:
                ok += 1
            else:
                fail += 1
                print(f"  ⚠ 边 {ed.get('snowflake_id','?')}: {ed['src_name']} -[{rel_type}]-> {ed['tgt_name']} — 端节点未找到")
        except Exception as e:
            fail += 1
            print(f"  ❌ 边 {ed.get('snowflake_id','?')} 异常: {e}")
        if (i + 1) % 20 == 0:
            print(f"  边: {i+1}/{len(edges)} ok={ok} fail={fail}")
    print(f"边导入完成: ok={ok} fail={fail}")

    # 验证
    nc = session.run("MATCH (n) RETURN count(n)").single().value()
    ec = session.run("MATCH ()-[e]->() RETURN count(e)").single().value()
    print(f"验证: 节点={nc}, 边={ec}")

drv.close()
print("还原完成")
