"""
插入四个工程专业 M_ENTITY 节点到 Memgraph 图数据库。
使用 graph_ops.merge_node 安全写入（幂等，不会重复创建）。

运行: cd d:/OntoL-Admin-Platform && PYTHONPATH=d:/OntoL-Admin-Platform python scripts/insert_disciplines.py
"""
import asyncio, sys
from pathlib import Path

# 确保项目根目录在 sys.path 中
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from config.settings import get_settings
from infrastructure.graph.neo4j import create_driver, get_driver
from business.reasoning.forward_reason.graph_ops import merge_node
from business.tool.dateUtils import DateUtils

# 四个专业实体
DISCIPLINES = [
    {
        "name": "工艺专业",
        "code": "PROCESS_ENGINEERING",
        "description": "化工工艺工程设计专业，负责工艺流程设计、物料衡算、热量衡算、设备选型等",
    },
    {
        "name": "电气专业",
        "code": "ELECTRICAL_ENGINEERING",
        "description": "电气工程设计专业，负责供配电系统、照明、防雷接地、电气设备选型等",
    },
    {
        "name": "工艺+电气联合",
        "code": "PROCESS_ELECTRICAL_COMBINED",
        "description": "工艺与电气联合工程设计，负责工艺设备与电气系统的接口协调、联动控制等跨专业集成",
    },
    {
        "name": "仪表专业",
        "code": "INSTRUMENT_ENGINEERING",
        "description": "仪表自动化工程设计专业，负责检测仪表、控制系统、联锁逻辑、DCS/SIS 等",
    },
]


async def main():
    # 连接图数据库
    s = get_settings()
    await create_driver(s.neo4j_uri, s.neo4j_user, s.neo4j_password or "")

    now_ts = DateUtils.timestamp()
    print(f"  时间戳: {now_ts}")
    print(f"  共 {len(DISCIPLINES)} 个专业实体待处理\n")

    for disc in DISCIPLINES:
        name = disc["name"]
        code = disc["code"]

        # 构建属性字典
        props = {
            "code": code,
            "create_time": now_ts,
            "update_time": now_ts,
            "description": disc["description"],
            "verification_state": "0",
        }

        # 使用 graph_ops.merge_node — 按 name 匹配，幂等安全
        await merge_node(
            name=name,
            props=props,
            ont_type="M_ENTITY",
            labels=["Entity"],
        )
        print(f"  [OK] {name} (code={code})")

    print(f"\n  完成。共写入 {len(DISCIPLINES)} 个专业实体节点。")


if __name__ == "__main__":
    asyncio.run(main())
