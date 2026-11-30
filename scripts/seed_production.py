"""
图数据库种子数据 — 从当前 Memgraph 导出
导出时间: 2026-07-20 17:42:21
严格按本体级联链构建:
M_ENTITY → R_CONTAINS → M_SCENE → R_CONTAINS → M_ACTOR
    → R_VERIFIED_BY → M_QUALITY → R_GOVERNS → M_RULE
    → R_GOVERNS → M_BEHAVIOR → R_PRODUCES → M_ENTITY (闭环)
异常 M_EXCEPTION + R_RAISES 贯穿全程，R_TRIGGERS 串联行为。

异常补偿三等级 (M_EXCEPTION):
  EXCEPTION_ERROR   — 严重  ERROR   阻断提交，必须修正后方可保存
  EXCEPTION_WARNING — 警告  WARNING 弹窗确认，填写豁免理由后可继续
  EXCEPTION_INFO    — 提示  INFO    仅界面展示，不限制操作
"""
import asyncio, json
from config.settings import get_settings
from infrastructure.graph.neo4j import create_driver, get_driver

NOW = 1784569341

# ── 节点 ──
NODES = [
    {"label":"Entity", "name": "容器数据表", "code": "VESSEL", "ont_type": "M_ENTITY", "create_time": 1784557573, "update_time": 1784568565, "DESIGN_HEAT_AREA": "", "DESIGN_OP_VOLUME": "", "DESIGN_PRESS": "", "DESIGN_STAGE": "", "DESIGN_TANGENT_LENGTH": "", "DESIGN_TEMP": "", "DESIGN_TOTAL_VOLUME": "", "DESIGN_TUBE_SPEC": "", "DESIGN_VACUUM": "", "DEVICE_NAME": "", "DOC_FILE_NO": "", "DOC_MODIFY": "", "DOC_PAGE_INFO": "", "DOC_PROJECT_NO": "", "EQUIP_COUNT": "", "EQUIP_NAME": "", "EQUIP_TAG": "", "FIRE_REQUIREMENT": "", "HEAT_MEDIA": "", "INSULATION_DENSITY": "", "INSULATION_MATERIAL": "", "INSULATION_THICKNESS": "", "INSULATION_TYPE": "", "JACKET_ACCESSORY_MATERIAL": "", "JACKET_CORROSION_ALLOWANCE": "", "JACKET_DESIGN_PRESS": "", "JACKET_DESIGN_TEMP": "", "JACKET_HEAD_MATERIAL": "", "JACKET_HEAT_AREA": "", "JACKET_INSULATION_DENSITY": "", "JACKET_INSULATION_MATERIAL": "", "JACKET_INSULATION_THICKNESS": "", "JACKET_INSULATION_TYPE": "", "JACKET_INTERNAL_MATERIAL": "", "JACKET_LINING_REQUIREMENT": "", "JACKET_LINING_THICKNESS": "", "JACKET_MEDIA_DENSITY": "", "JACKET_MEDIA_EXPLOSION": "", "JACKET_MEDIA_FIRE_RISK": "", "JACKET_MEDIA_NAME": "", "JACKET_MEDIA_PHASE": "", "JACKET_MEDIA_TOXICITY": "", "JACKET_OP_PRESS_MAX": "", "JACKET_OP_PRESS_MIN": "", "JACKET_OP_PRESS_NORMAL": "", "JACKET_OP_TEMP_MAX": "", "JACKET_OP_TEMP_MIN": "", "JACKET_OP_TEMP_NORMAL": "", "JACKET_OP_VOLUME": "", "JACKET_SHELL_MATERIAL": "", "JACKET_SPEC": "", "JACKET_TAG": "", "JACKET_TANGENT_LENGTH": "", "JACKET_TOTAL_VOLUME": "", "JACKET_TUBE_SPEC": "", "JACKET_TYPE": "", "JACKET_VACUUM": "", "MAIN_ITEM": "", "MATERIAL_ACCESSORY": "", "MATERIAL_CORROSION_ALLOWANCE": "", "MATERIAL_HEAD": "", "MATERIAL_INTERNAL": "", "MATERIAL_LINING_REQUIREMENT": "", "MATERIAL_LINING_THICKNESS": "", "MATERIAL_SHELL": "", "MEDIA_EXPLOSION_RISK": "", "MEDIA_FIRE_RISK_CLASS": "", "MEDIA_LIQUID_DENSITY": "", "MEDIA_NAME": "", "MEDIA_PHASE": "", "MEDIA_TOXICITY": "", "NOZZLE_DN": "", "NOZZLE_FLANGE_TYPE": "", "NOZZLE_NAME": "", "NOZZLE_PRESS": "", "NOZZLE_STANDARD": "", "NOZZLE_SYMBOL": "", "OP_PRESS_MAX": "", "OP_PRESS_MIN": "", "OP_PRESS_NORMAL": "", "OP_TEMP_MAX": "", "OP_TEMP_MIN": "", "OP_TEMP_NORMAL": "", "OWNER_FILE_NO": "", "PROJECT_NAME": "", "REMARK": "", "STATIC_GROUNDING": "", "VESSEL_HEAD_TYPE": "", "VESSEL_HEAT_TREATMENT": "", "VESSEL_INNER_DIAMETER": "", "VESSEL_LENGTH": "", "VESSEL_NOZZLE_DIAMETER": "", "VESSEL_NOZZLE_TANGENT_LENGTH": "", "VESSEL_STRUCTURE_TYPE": "", "VESSEL_SUPPORT_TYPE": "", "domain": "", "verification_state": "0", "version": "1"}
    {"label":"Entity", "name": "用电条件表", "code": "ELECTRICAL", "ont_type": "M_ENTITY", "create_time": 1784557573, "update_time": 1784564225, "ELEC_ANNUAL_HOURS": "", "ELEC_CONTROL_SUPPLY": "", "ELEC_EQUIP_COUNT": "", "ELEC_EQUIP_NAME": "", "ELEC_EQUIP_TAG": "", "ELEC_INSTALL_LOC": "", "ELEC_INSTALL_TYPE": "", "ELEC_LOAD_LEVEL": "", "ELEC_MODEL": "", "ELEC_MODIFY": "", "ELEC_PHASE_COUNT": "", "ELEC_RATED_POWER": "", "ELEC_REMARK": "", "ELEC_REVERSIBLE": "", "ELEC_RUN_CONTINUOUS": "", "ELEC_RUN_INTERMITTENT": "", "ELEC_RUN_STANDBY": "", "ELEC_SELF_START": "", "ELEC_SEQ_NO": "", "ELEC_SHAFT_POWER": "", "ELEC_SPEED": "", "ELEC_UNIT_NO": "", "ELEC_VARIABLE_SPEED": "", "ELEC_VOLTAGE": "", "domain": "", "verification_state": "0", "version": "1"}
    {"label":"Scene", "name": "爆炸危险区域划分条件表", "code": "EXPLOSION_HAZARD", "ont_type": "M_SCENE", "create_time": 1784557573, "update_time": 1784557573, "EXPLOSION_EQUIP_NAME": "", "EXPLOSION_EQUIP_TAG": "", "EXPLOSION_FLASH_POINT": "", "EXPLOSION_GAS_GRAVITY": "", "EXPLOSION_HAZARD_LEVEL": "", "EXPLOSION_HAZARD_MATERIAL": "", "EXPLOSION_IGNITION_POINT": "", "EXPLOSION_MODIFY": "", "EXPLOSION_OP_PRESS": "", "EXPLOSION_OP_TEMP": "", "EXPLOSION_RELEASE_LEVEL": "", "EXPLOSION_RELEASE_LOC": "", "EXPLOSION_REMARK": "", "EXPLOSION_SEQ_NO": "", "EXPLOSION_UNIT_NO": "", "EXPLOSION_VENTILATION": "", "domain": "", "domain_level": 0, "domain_model_id": "DM_EXPLOSION", "verification_state": "0"}
    {"label":"Entity", "name": "测量和控制系统条件表", "code": "CONTROL_SYSTEM", "ont_type": "M_ENTITY", "create_time": 1784557573, "update_time": 1784557573, "CONTROL_ALARM_L": "", "CONTROL_ALARM_LL": "", "CONTROL_AVERAGE_MOLECULAR_WEIGHT": "", "CONTROL_COMPRESSIBILITY_FACTOR": "", "CONTROL_CRITICAL_PRESS": "", "CONTROL_DETECT_TAG": "", "CONTROL_DRAWING_NO": "", "CONTROL_FLOW_MAX_KG": "", "CONTROL_FLOW_MAX_VOL": "", "CONTROL_FLOW_MIN_KG": "", "CONTROL_FLOW_MIN_VOL": "", "CONTROL_FLOW_NORMAL_KG": "", "CONTROL_FLOW_NORMAL_VOL": "", "CONTROL_GAS_RELATIVE_HUMIDITY": "", "CONTROL_INSTALL_LOC": "", "CONTROL_INSTRUMENT_TAG": "", "CONTROL_INTERFACE_LOWER_DENSITY": "", "CONTROL_INTERFACE_LOWER_LIQUID_NAME": "", "CONTROL_INTERFACE_UPPER_DENSITY": "", "CONTROL_INTERFACE_UPPER_LIQUID_NAME": "", "CONTROL_LIQUID_SATURATED_VAPOR_PRESS": "", "CONTROL_LOGISTICS_NO": "", "CONTROL_LOOP_NO": "", "CONTROL_MEDIA_NAME": "", "CONTROL_MEDIA_PHASE": "", "CONTROL_NOMINAL_DIAMETER": "", "CONTROL_OP_DENSITY": "", "CONTROL_OP_VISCOSITY": "", "CONTROL_ORIFICE_ALLOWED_PRESS_LOSS": "", "CONTROL_PIPE_CLASS": "", "CONTROL_PIPE_MATERIAL": "", "CONTROL_PIPE_OUTER_DIAMETER": "", "CONTROL_PIPE_WALL_THICKNESS": "", "CONTROL_SATURATED_VAPOR_DENSITY": "", "CONTROL_SATURATED_VAPOR_PRESS": "", "CONTROL_SATURATED_VAPOR_TEMP": "", "CONTROL_SEQ_NO": "", "CONTROL_SPECIFIC_HEAT_RATIO": "", "CONTROL_STANDARD_DENSITY": "", "CONTROL_UPSTREAM_PRESS_MAX": "", "CONTROL_UPSTREAM_PRESS_MIN": "", "CONTROL_UPSTREAM_PRESS_NORMAL": "", "CONTROL_UPSTREAM_TEMP_MAX": "", "CONTROL_UPSTREAM_TEMP_MIN": "", "CONTROL_UPSTREAM_TEMP_NORMAL": "", "CONTROL_USAGE": "", "CONTROL_VALVE_ACTION_TIME": "", "CONTROL_VALVE_DOWNSTREAM_PRESS": "", "CONTROL_VALVE_FAIL_ACTION": "", "CONTROL_VALVE_LEAKAGE_CLASS": "", "CONTROL_VALVE_MAX_DIFF_PRESS": "", "domain": "", "domain_level": 0, "domain_model_id": "DM_CONTROL", "verification_state": "0"},

    # ── 异常补偿 (M_EXCEPTION) — 三个标准等级 ──
    {"label":"Exception", "name": "异常补偿-严重", "code": "EXCEPTION_ERROR", "ont_type": "M_EXCEPTION", "create_time": NOW, "update_time": NOW, "description": "违反强制性工程标准或存在明确安全风险", "severity": "error", "severity_level": 1, "action": "阻断提交，必须修正后方可保存", "block_submission": True, "require_fix": True, "order": 1, "verification_state": "0"},
    {"label":"Exception", "name": "异常补偿-警告", "code": "EXCEPTION_WARNING", "ont_type": "M_EXCEPTION", "create_time": NOW, "update_time": NOW, "description": "存在工程不合理性或潜在风险，需人工判断", "severity": "warning", "severity_level": 2, "action": "弹窗确认，填写豁免理由后可继续", "block_submission": False, "require_exemption_reason": True, "order": 2, "verification_state": "0"},
    {"label":"Exception", "name": "异常补偿-提示", "code": "EXCEPTION_INFO", "ont_type": "M_EXCEPTION", "create_time": NOW, "update_time": NOW, "description": "辅助性工程提示信息", "severity": "info", "severity_level": 3, "action": "仅界面展示，不限制操作", "block_submission": False, "require_fix": False, "order": 3, "verification_state": "0"},
]

# ── 边 ──
EDGES = [
]

async def main():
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
            # 分配 snowflake_id（全系统唯一标识）
            sf = sf_gen.next_id()
            n["snowflake_id"] = sf
            r = await sess.run("CREATE (x:" + label + ") SET x = $props RETURN x.snowflake_id AS sf", props=n)
            rec = await r.single()
            name_to_sf[name] = rec["sf"]
            print(f"  [{label:12s}] sf={rec['sf']}  {name}")

    async with d.session() as sess:
        for src, tgt, etype, props in EDGES:
            ssf, tsf = name_to_sf[src], name_to_sf[tgt]
            # 为边也分配 snowflake_id
            esf = sf_gen.next_id()
            props["snowflake_id"] = esf
            await sess.run(
                "MATCH (a) WHERE a.snowflake_id=$ssf MATCH (b) WHERE b.snowflake_id=$tsf CREATE (a)-[r:`" + etype + "`]->(b) SET r = $props",
                ssf=ssf, tsf=tsf, props=props,
            )
            print(f"  {src} --[{etype}]--> {tgt}")

    print(f"\nDONE: {len(NODES)} nodes, {len(EDGES)} edges")



if __name__ == "__main__":
    asyncio.run(main())
