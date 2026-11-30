"""
导入容器/电气/防爆/控制 四个领域模板的属性字段到 ontol_domain_attr。
check = 校验规则，attr_desc = 枚举值说明。
"""
import sqlite3
from business.tool.uuid_gen import new_id

DB = "infrastructure/db/ontol.db"

# 领域模板 ID → code 映射
DM_VESSEL = "DM_VESSEL"
DM_ELECTRICAL = "DM_ELECTRICAL"
DM_EXPLOSION = "DM_EXPLOSION"
DM_CONTROL = "DM_CONTROL"

def _id():
    return new_id()

# ============================================================
# 字段定义：(domain_id, code, attr_data_type, attr_length, attr_required, check, attr_desc)
# ============================================================
FIELDS = [
    # ── DM_VESSEL：文档 ──
    (DM_VESSEL, "DOC_PROJECT_NO",       "VARCHAR", "50",  "1", "非空；字符数≤50", ""),
    (DM_VESSEL, "DOC_FILE_NO",          "VARCHAR", "50",  "1", "非空；字符数≤50", ""),
    (DM_VESSEL, "DOC_MODIFY",           "VARCHAR", "200", "0", "字符数≤200", ""),
    (DM_VESSEL, "DOC_PAGE_INFO",        "VARCHAR", "50",  "0", "格式为'第 X 页 共 Y 页'，X、Y为正整数", ""),
    # ── DM_VESSEL：项目 ──
    (DM_VESSEL, "PROJECT_NAME",         "VARCHAR", "200", "1", "非空；字符数≤200", ""),
    (DM_VESSEL, "DEVICE_NAME",          "VARCHAR", "200", "0", "字符数≤200", ""),
    (DM_VESSEL, "OWNER_FILE_NO",        "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "MAIN_ITEM",            "VARCHAR", "100", "0", "字符数≤100", ""),
    (DM_VESSEL, "DESIGN_STAGE",         "VARCHAR", "50",  "0", "字符数≤50", ""),
    # ── DM_VESSEL：设备 ──
    (DM_VESSEL, "EQUIP_NAME",           "VARCHAR", "100", "1", "非空；字符数≤100", ""),
    (DM_VESSEL, "EQUIP_TAG",            "VARCHAR", "50",  "1", "非空；字符数≤50", ""),
    (DM_VESSEL, "EQUIP_COUNT",          "INTEGER", "",     "1", "非空；数值≥1；整数", ""),
    # ── DM_VESSEL：介质 ──
    (DM_VESSEL, "MEDIA_NAME",           "VARCHAR", "100", "1", "非空；字符数≤100", ""),
    (DM_VESSEL, "MEDIA_PHASE",          "VARCHAR", "10",  "1", "非空；仅允许取值G/L/S", "G-气态；L-液态；S-固态"),
    (DM_VESSEL, "MEDIA_LIQUID_DENSITY",  "DECIMAL", "",    "0", "数值≥0；单位kg/m³", ""),
    (DM_VESSEL, "MEDIA_TOXICITY",       "VARCHAR", "10",  "0", "仅允许取值：无/低/中/高", "无-无毒；低-低毒；中-中毒；高-高毒"),
    (DM_VESSEL, "MEDIA_EXPLOSION_RISK", "VARCHAR", "10",  "0", "仅允许取值：有/无", "有-有爆炸危险；无-无爆炸危险"),
    (DM_VESSEL, "MEDIA_FIRE_RISK_CLASS","VARCHAR", "10",  "0", "仅允许取值：甲/乙/丙/丁/戊", "甲类/乙类/丙类/丁类/戊类"),
    # ── DM_VESSEL：操作温度 ──
    (DM_VESSEL, "OP_TEMP_MAX",          "DECIMAL", "",     "0", "数值范围-200~1000；单位℃", ""),
    (DM_VESSEL, "OP_TEMP_NORMAL",       "DECIMAL", "",     "0", "数值范围-200~1000；单位℃", ""),
    (DM_VESSEL, "OP_TEMP_MIN",          "DECIMAL", "",     "0", "数值范围-200~1000；单位℃", ""),
    # ── DM_VESSEL：操作压力 ──
    (DM_VESSEL, "OP_PRESS_MAX",         "DECIMAL", "",     "0", "数值≥0；单位MPa(G)", ""),
    (DM_VESSEL, "OP_PRESS_NORMAL",      "DECIMAL", "",     "0", "数值≥0；单位MPa(G)", ""),
    (DM_VESSEL, "OP_PRESS_MIN",         "DECIMAL", "",     "0", "数值≥0；单位MPa(G)", ""),
    # ── DM_VESSEL：设计参数 ──
    (DM_VESSEL, "DESIGN_TEMP",          "DECIMAL", "",     "1", "非空；数值范围-200~1000；单位℃", ""),
    (DM_VESSEL, "DESIGN_PRESS",         "DECIMAL", "",     "1", "非空；数值≥0；单位MPa(G)", ""),
    (DM_VESSEL, "DESIGN_VACUUM",        "DECIMAL", "",     "0", "数值≥0；单位kPa(A)", ""),
    (DM_VESSEL, "DESIGN_TOTAL_VOLUME",  "DECIMAL", "",     "0", "数值≥0；单位m³", ""),
    (DM_VESSEL, "DESIGN_OP_VOLUME",     "DECIMAL", "",     "0", "数值≥0；单位m³", ""),
    (DM_VESSEL, "DESIGN_HEAT_AREA",     "DECIMAL", "",     "0", "数值≥0；单位m²", ""),
    (DM_VESSEL, "DESIGN_TUBE_SPEC",     "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "DESIGN_TANGENT_LENGTH","DECIMAL", "",     "0", "数值≥0；单位m", ""),
    # ── DM_VESSEL：材料 ──
    (DM_VESSEL, "MATERIAL_SHELL",              "VARCHAR", "50",  "1", "非空；字符数≤50", ""),
    (DM_VESSEL, "MATERIAL_HEAD",               "VARCHAR", "50",  "1", "非空；字符数≤50", ""),
    (DM_VESSEL, "MATERIAL_INTERNAL",           "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "MATERIAL_ACCESSORY",          "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "MATERIAL_CORROSION_ALLOWANCE","DECIMAL", "",     "0", "数值≥0；单位mm", ""),
    (DM_VESSEL, "MATERIAL_LINING_REQUIREMENT", "VARCHAR", "200", "0", "字符数≤200", ""),
    (DM_VESSEL, "MATERIAL_LINING_THICKNESS",   "DECIMAL", "",     "0", "数值≥0；单位mm", ""),
    # ── DM_VESSEL：保温 ──
    (DM_VESSEL, "INSULATION_TYPE",      "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "INSULATION_MATERIAL",  "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "INSULATION_THICKNESS", "DECIMAL", "",     "0", "数值≥0；单位mm", ""),
    (DM_VESSEL, "INSULATION_DENSITY",   "DECIMAL", "",     "0", "数值≥0；单位kg/m³", ""),
    # ── DM_VESSEL：其他 ──
    (DM_VESSEL, "HEAT_MEDIA",           "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "STATIC_GROUNDING",     "VARCHAR", "10",  "0", "仅允许取值：有/无", "有-有静电接地要求；无-无静电接地要求"),
    (DM_VESSEL, "FIRE_REQUIREMENT",     "VARCHAR", "10",  "0", "仅允许取值：有/无", "有-有防火要求；无-无防火要求"),
    # ── DM_VESSEL：容器结构 ──
    (DM_VESSEL, "VESSEL_STRUCTURE_TYPE",       "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "VESSEL_INNER_DIAMETER",       "DECIMAL", "",     "0", "数值≥0；单位mm", ""),
    (DM_VESSEL, "VESSEL_LENGTH",               "DECIMAL", "",     "0", "数值≥0；单位mm", ""),
    (DM_VESSEL, "VESSEL_HEAD_TYPE",            "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "VESSEL_SUPPORT_TYPE",         "VARCHAR", "20",  "0", "仅允许取值：裙座/支腿/支耳/鞍座", "裙座/支腿/支耳/鞍座"),
    (DM_VESSEL, "VESSEL_NOZZLE_DIAMETER",      "DECIMAL", "",     "0", "数值≥0；单位mm", ""),
    (DM_VESSEL, "VESSEL_NOZZLE_TANGENT_LENGTH","DECIMAL", "",     "0", "数值≥0；单位mm", ""),
    (DM_VESSEL, "VESSEL_HEAT_TREATMENT",       "VARCHAR", "10",  "0", "仅允许取值：有/无", "有-需要热处理；无-不需要热处理"),
    # ── DM_VESSEL：备注 ──
    (DM_VESSEL, "REMARK",                "VARCHAR", "500", "0", "字符数≤500", ""),
    # ── DM_VESSEL：管口 ──
    (DM_VESSEL, "NOZZLE_SYMBOL",        "VARCHAR", "10",  "0", "字符数≤10", ""),
    (DM_VESSEL, "NOZZLE_DN",            "VARCHAR", "10",  "0", "字符数≤10", ""),
    (DM_VESSEL, "NOZZLE_PRESS",         "DECIMAL", "",     "0", "数值≥0；单位MPa(G)", ""),
    (DM_VESSEL, "NOZZLE_STANDARD",      "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "NOZZLE_FLANGE_TYPE",   "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "NOZZLE_NAME",          "VARCHAR", "100", "0", "字符数≤100", ""),
    # ── DM_VESSEL：夹套 ──
    (DM_VESSEL, "JACKET_TYPE",                 "VARCHAR", "50",  "0", "字符数≤50；枚举值：夹套/盘管/半管夹套/蜂窝夹套", "夹套/盘管/半管夹套/蜂窝夹套"),
    (DM_VESSEL, "JACKET_SPEC",                 "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "JACKET_TAG",                  "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "JACKET_MEDIA_NAME",           "VARCHAR", "100", "0", "字符数≤100", ""),
    (DM_VESSEL, "JACKET_MEDIA_PHASE",          "VARCHAR", "10",  "0", "字符数≤10；枚举值：G-气相/L-液相/S-固相", "G-气相；L-液相；S-固相"),
    (DM_VESSEL, "JACKET_MEDIA_DENSITY",        "DECIMAL", "",     "0", "数值≥0", ""),
    (DM_VESSEL, "JACKET_MEDIA_TOXICITY",       "VARCHAR", "20",  "0", "字符数≤20；枚举值：无毒/低毒/中毒/高毒/剧毒", "无毒/低毒/中毒/高毒/剧毒"),
    (DM_VESSEL, "JACKET_MEDIA_EXPLOSION",      "VARCHAR", "20",  "0", "字符数≤20；枚举值：无爆炸危险/爆炸危险", "无爆炸危险/爆炸危险"),
    (DM_VESSEL, "JACKET_MEDIA_FIRE_RISK",      "VARCHAR", "20",  "0", "字符数≤20；枚举值：甲类/乙类/丙类/丁类/戊类", "甲类/乙类/丙类/丁类/戊类"),
    (DM_VESSEL, "JACKET_OP_TEMP_MAX",          "DECIMAL", "",     "0", "数值范围-200~1000", ""),
    (DM_VESSEL, "JACKET_OP_TEMP_NORMAL",       "DECIMAL", "",     "0", "数值范围-200~1000", ""),
    (DM_VESSEL, "JACKET_OP_TEMP_MIN",          "DECIMAL", "",     "0", "数值范围-200~1000", ""),
    (DM_VESSEL, "JACKET_OP_PRESS_MAX",         "DECIMAL", "",     "0", "数值≥0", ""),
    (DM_VESSEL, "JACKET_OP_PRESS_NORMAL",      "DECIMAL", "",     "0", "数值≥0", ""),
    (DM_VESSEL, "JACKET_OP_PRESS_MIN",         "DECIMAL", "",     "0", "数值≥0", ""),
    (DM_VESSEL, "JACKET_DESIGN_TEMP",          "DECIMAL", "",     "0", "数值范围-200~1000", ""),
    (DM_VESSEL, "JACKET_DESIGN_PRESS",         "DECIMAL", "",     "0", "数值≥0", ""),
    (DM_VESSEL, "JACKET_VACUUM",               "DECIMAL", "",     "0", "数值≥0", ""),
    (DM_VESSEL, "JACKET_TOTAL_VOLUME",         "DECIMAL", "",     "0", "数值≥0", ""),
    (DM_VESSEL, "JACKET_OP_VOLUME",            "DECIMAL", "",     "0", "数值≥0", ""),
    (DM_VESSEL, "JACKET_HEAT_AREA",            "DECIMAL", "",     "0", "数值≥0", ""),
    (DM_VESSEL, "JACKET_TUBE_SPEC",            "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "JACKET_TANGENT_LENGTH",       "DECIMAL", "",     "0", "数值≥0", ""),
    (DM_VESSEL, "JACKET_SHELL_MATERIAL",       "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "JACKET_HEAD_MATERIAL",        "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "JACKET_INTERNAL_MATERIAL",    "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "JACKET_ACCESSORY_MATERIAL",   "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "JACKET_CORROSION_ALLOWANCE",  "DECIMAL", "",     "0", "数值≥0", ""),
    (DM_VESSEL, "JACKET_LINING_REQUIREMENT",   "VARCHAR", "200", "0", "字符数≤200", ""),
    (DM_VESSEL, "JACKET_LINING_THICKNESS",     "DECIMAL", "",     "0", "数值≥0", ""),
    (DM_VESSEL, "JACKET_INSULATION_TYPE",      "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "JACKET_INSULATION_MATERIAL",  "VARCHAR", "50",  "0", "字符数≤50", ""),
    (DM_VESSEL, "JACKET_INSULATION_THICKNESS", "DECIMAL", "",     "0", "数值≥0", ""),
    (DM_VESSEL, "JACKET_INSULATION_DENSITY",   "DECIMAL", "",     "0", "数值≥0", ""),

    # ── DM_ELECTRICAL ──
    (DM_ELECTRICAL, "ELEC_SEQ_NO",             "INTEGER", "",    "1", "非空；数值≥1；整数", ""),
    (DM_ELECTRICAL, "ELEC_UNIT_NO",            "VARCHAR", "20", "0", "字符数≤20", ""),
    (DM_ELECTRICAL, "ELEC_EQUIP_TAG",          "VARCHAR", "50", "1", "非空；字符数≤50", ""),
    (DM_ELECTRICAL, "ELEC_EQUIP_NAME",         "VARCHAR", "100","1", "非空；字符数≤100", ""),
    (DM_ELECTRICAL, "ELEC_LOAD_LEVEL",         "VARCHAR", "10", "1", "非空；仅允许取值：一级/二级/三级", "一级/二级/三级"),
    (DM_ELECTRICAL, "ELEC_SELF_START",         "VARCHAR", "10", "0", "仅允许取值：是/否", "是-允许自起动；否-不允许自起动"),
    (DM_ELECTRICAL, "ELEC_REVERSIBLE",         "VARCHAR", "10", "0", "仅允许取值：是/否", "是-支持正反转；否-仅单向运行"),
    (DM_ELECTRICAL, "ELEC_VARIABLE_SPEED",     "VARCHAR", "10", "0", "仅允许取值：是/否", "是-变速电机；否-定速电机"),
    (DM_ELECTRICAL, "ELEC_SPEED",              "DECIMAL", "",    "0", "数值≥0；单位r/min", ""),
    (DM_ELECTRICAL, "ELEC_INSTALL_TYPE",       "VARCHAR", "50", "0", "字符数≤50", ""),
    (DM_ELECTRICAL, "ELEC_INSTALL_LOC",        "VARCHAR", "200","0", "字符数≤200", ""),
    (DM_ELECTRICAL, "ELEC_MODEL",              "VARCHAR", "50", "0", "字符数≤50", ""),
    (DM_ELECTRICAL, "ELEC_VOLTAGE",            "DECIMAL", "",    "0", "数值≥0；单位V", ""),
    (DM_ELECTRICAL, "ELEC_PHASE_COUNT",        "INTEGER", "",    "1", "非空；数值≥1；整数", ""),
    (DM_ELECTRICAL, "ELEC_RATED_POWER",        "DECIMAL", "",    "0", "数值≥0；单位kW", ""),
    (DM_ELECTRICAL, "ELEC_SHAFT_POWER",        "DECIMAL", "",    "0", "数值≥0；单位kW", ""),
    (DM_ELECTRICAL, "ELEC_RUN_CONTINUOUS",     "VARCHAR", "10", "0", "仅允许取值：是/否", "是-连续运行；否-不连续运行"),
    (DM_ELECTRICAL, "ELEC_RUN_INTERMITTENT",   "VARCHAR", "10", "0", "仅允许取值：是/否", "是-间断运行；否-不间断运行"),
    (DM_ELECTRICAL, "ELEC_RUN_STANDBY",        "VARCHAR", "10", "0", "仅允许取值：是/否", "是-备用设备；否-主用设备"),
    (DM_ELECTRICAL, "ELEC_CONTROL_SUPPLY",     "VARCHAR", "10", "0", "仅允许取值：是/否", "是-成套提供；否-单独提供"),
    (DM_ELECTRICAL, "ELEC_ANNUAL_HOURS",       "DECIMAL", "",    "0", "数值≥0；单位hr", ""),
    (DM_ELECTRICAL, "ELEC_EQUIP_COUNT",        "INTEGER", "",    "1", "非空；数值≥1；整数", ""),
    (DM_ELECTRICAL, "ELEC_REMARK",             "VARCHAR", "500","0", "字符数≤500", ""),
    (DM_ELECTRICAL, "ELEC_MODIFY",             "VARCHAR", "200","0", "字符数≤200", ""),

    # ── DM_EXPLOSION ──
    (DM_EXPLOSION, "EXPLOSION_SEQ_NO",          "INTEGER", "",    "1", "非空；数值≥1；整数", ""),
    (DM_EXPLOSION, "EXPLOSION_EQUIP_TAG",       "VARCHAR", "50", "1", "非空；字符数≤50", ""),
    (DM_EXPLOSION, "EXPLOSION_EQUIP_NAME",      "VARCHAR", "100","1", "非空；字符数≤100", ""),
    (DM_EXPLOSION, "EXPLOSION_UNIT_NO",         "VARCHAR", "20", "0", "字符数≤20", ""),
    (DM_EXPLOSION, "EXPLOSION_HAZARD_MATERIAL", "VARCHAR", "100","1", "非空；字符数≤100", ""),
    (DM_EXPLOSION, "EXPLOSION_OP_TEMP",         "DECIMAL", "",    "0", "数值范围-200~1000；单位℃", ""),
    (DM_EXPLOSION, "EXPLOSION_OP_PRESS",        "DECIMAL", "",    "0", "数值≥0；单位MPa(G)", ""),
    (DM_EXPLOSION, "EXPLOSION_IGNITION_POINT",  "DECIMAL", "",    "0", "数值≥0；单位℃", ""),
    (DM_EXPLOSION, "EXPLOSION_FLASH_POINT",     "DECIMAL", "",    "0", "数值范围-100~300；单位℃", ""),
    (DM_EXPLOSION, "EXPLOSION_GAS_GRAVITY",     "DECIMAL", "",    "0", "数值≥0", ""),
    (DM_EXPLOSION, "EXPLOSION_HAZARD_LEVEL",    "VARCHAR", "10", "1", "非空；仅允许取值：1区/2区/0区", "0区/1区/2区"),
    (DM_EXPLOSION, "EXPLOSION_RELEASE_LOC",     "VARCHAR", "200","0", "字符数≤200", ""),
    (DM_EXPLOSION, "EXPLOSION_RELEASE_LEVEL",   "VARCHAR", "20", "0", "仅允许取值：连续级/第一级/第二级", "连续级/第一级/第二级"),
    (DM_EXPLOSION, "EXPLOSION_VENTILATION",     "VARCHAR", "50", "0", "字符数≤50", ""),
    (DM_EXPLOSION, "EXPLOSION_REMARK",          "VARCHAR", "500","0", "字符数≤500", ""),
    (DM_EXPLOSION, "EXPLOSION_MODIFY",          "VARCHAR", "200","0", "字符数≤200", ""),

    # ── DM_CONTROL ──
    (DM_CONTROL, "CONTROL_SEQ_NO",                       "INTEGER", "",    "1", "非空；数值≥1；整数", ""),
    (DM_CONTROL, "CONTROL_LOOP_NO",                      "VARCHAR", "50", "1", "非空；字符数≤50", ""),
    (DM_CONTROL, "CONTROL_USAGE",                        "VARCHAR", "100","0", "字符数≤100", ""),
    (DM_CONTROL, "CONTROL_INSTALL_LOC",                  "VARCHAR", "10", "0", "仅允许取值：CR/LR", "CR-控制室；LR-现场机柜室"),
    (DM_CONTROL, "CONTROL_INSTRUMENT_TAG",               "VARCHAR", "50", "1", "非空；字符数≤50", ""),
    (DM_CONTROL, "CONTROL_DRAWING_NO",                   "VARCHAR", "50", "0", "字符数≤50", ""),
    (DM_CONTROL, "CONTROL_LOGISTICS_NO",                 "VARCHAR", "20", "0", "字符数≤20", ""),
    (DM_CONTROL, "CONTROL_DETECT_TAG",                   "VARCHAR", "50", "0", "字符数≤50", ""),
    (DM_CONTROL, "CONTROL_NOMINAL_DIAMETER",             "VARCHAR", "20", "0", "字符数≤20", ""),
    (DM_CONTROL, "CONTROL_PIPE_CLASS",                   "VARCHAR", "20", "0", "字符数≤20", ""),
    (DM_CONTROL, "CONTROL_PIPE_OUTER_DIAMETER",          "DECIMAL", "",    "0", "数值≥0；单位mm", ""),
    (DM_CONTROL, "CONTROL_PIPE_WALL_THICKNESS",          "DECIMAL", "",    "0", "数值≥0；单位mm", ""),
    (DM_CONTROL, "CONTROL_PIPE_MATERIAL",                "VARCHAR", "50", "0", "字符数≤50", ""),
    (DM_CONTROL, "CONTROL_FLOW_MAX_KG",                  "DECIMAL", "",    "0", "数值≥0；单位kg/h", ""),
    (DM_CONTROL, "CONTROL_FLOW_NORMAL_KG",               "DECIMAL", "",    "0", "数值≥0；单位kg/h", ""),
    (DM_CONTROL, "CONTROL_FLOW_MIN_KG",                  "DECIMAL", "",    "0", "数值≥0；单位kg/h", ""),
    (DM_CONTROL, "CONTROL_FLOW_MAX_VOL",                 "DECIMAL", "",    "0", "数值≥0；单位m³/s", ""),
    (DM_CONTROL, "CONTROL_FLOW_NORMAL_VOL",              "DECIMAL", "",    "0", "数值≥0；单位m³/s", ""),
    (DM_CONTROL, "CONTROL_FLOW_MIN_VOL",                 "DECIMAL", "",    "0", "数值≥0；单位m³/s", ""),
    (DM_CONTROL, "CONTROL_UPSTREAM_PRESS_MAX",           "DECIMAL", "",    "0", "数值≥0；单位MPa.A", ""),
    (DM_CONTROL, "CONTROL_UPSTREAM_PRESS_NORMAL",        "DECIMAL", "",    "0", "数值≥0；单位MPa.A", ""),
    (DM_CONTROL, "CONTROL_UPSTREAM_PRESS_MIN",           "DECIMAL", "",    "0", "数值≥0；单位MPa.A", ""),
    (DM_CONTROL, "CONTROL_VALVE_DOWNSTREAM_PRESS",       "DECIMAL", "",    "0", "数值≥0；单位MPa.A", ""),
    (DM_CONTROL, "CONTROL_VALVE_MAX_DIFF_PRESS",         "DECIMAL", "",    "0", "数值≥0；单位MPa", ""),
    (DM_CONTROL, "CONTROL_ORIFICE_ALLOWED_PRESS_LOSS",   "DECIMAL", "",    "0", "数值≥0；单位kPa", ""),
    (DM_CONTROL, "CONTROL_UPSTREAM_TEMP_MAX",            "DECIMAL", "",    "0", "数值范围-200~1000；单位℃", ""),
    (DM_CONTROL, "CONTROL_UPSTREAM_TEMP_NORMAL",         "DECIMAL", "",    "0", "数值范围-200~1000；单位℃", ""),
    (DM_CONTROL, "CONTROL_UPSTREAM_TEMP_MIN",            "DECIMAL", "",    "0", "数值范围-200~1000；单位℃", ""),
    (DM_CONTROL, "CONTROL_MEDIA_NAME",                   "VARCHAR", "100","1", "非空；字符数≤100", ""),
    (DM_CONTROL, "CONTROL_MEDIA_PHASE",                  "VARCHAR", "10", "1", "非空；仅允许取值L/S/G/M", "L-液态；S-固态；G-气态；M-混合态"),
    (DM_CONTROL, "CONTROL_OP_DENSITY",                   "DECIMAL", "",    "0", "数值≥0；单位kg/m³", ""),
    (DM_CONTROL, "CONTROL_STANDARD_DENSITY",             "DECIMAL", "",    "0", "数值≥0；单位kg/Nm³", ""),
    (DM_CONTROL, "CONTROL_AVERAGE_MOLECULAR_WEIGHT",     "DECIMAL", "",    "0", "数值≥0", ""),
    (DM_CONTROL, "CONTROL_OP_VISCOSITY",                 "DECIMAL", "",    "0", "数值≥0；单位mPa.s", ""),
    (DM_CONTROL, "CONTROL_LIQUID_SATURATED_VAPOR_PRESS", "DECIMAL", "",    "0", "数值≥0；单位MPa.A", ""),
    (DM_CONTROL, "CONTROL_CRITICAL_PRESS",               "DECIMAL", "",    "0", "数值≥0；单位MPa.A", ""),
    (DM_CONTROL, "CONTROL_SPECIFIC_HEAT_RATIO",          "DECIMAL", "",    "0", "数值≥0", ""),
    (DM_CONTROL, "CONTROL_COMPRESSIBILITY_FACTOR",       "DECIMAL", "",    "0", "数值≥0", ""),
    (DM_CONTROL, "CONTROL_GAS_RELATIVE_HUMIDITY",        "DECIMAL", "",    "0", "数值范围0~100；单位%", ""),
    (DM_CONTROL, "CONTROL_SATURATED_VAPOR_PRESS",        "DECIMAL", "",    "0", "数值≥0；单位MPa.A", ""),
    (DM_CONTROL, "CONTROL_SATURATED_VAPOR_TEMP",         "DECIMAL", "",    "0", "数值范围-200~1000；单位℃", ""),
    (DM_CONTROL, "CONTROL_SATURATED_VAPOR_DENSITY",      "DECIMAL", "",    "0", "数值≥0；单位kg/m³", ""),
    (DM_CONTROL, "CONTROL_VALVE_ACTION_TIME",            "DECIMAL", "",    "0", "数值≥0；单位s", ""),
    (DM_CONTROL, "CONTROL_VALVE_FAIL_ACTION",            "VARCHAR", "10", "0", "仅允许取值：FO/FC/FL", "FO-故障开；FC-故障关；FL-故障锁"),
    (DM_CONTROL, "CONTROL_VALVE_LEAKAGE_CLASS",          "VARCHAR", "10", "0", "字符数≤10", ""),
    (DM_CONTROL, "CONTROL_INTERFACE_UPPER_LIQUID_NAME",  "VARCHAR", "100","0", "字符数≤100", ""),
    (DM_CONTROL, "CONTROL_INTERFACE_UPPER_DENSITY",      "DECIMAL", "",    "0", "数值≥0；单位kg/m³", ""),
    (DM_CONTROL, "CONTROL_INTERFACE_LOWER_LIQUID_NAME",  "VARCHAR", "100","0", "字符数≤100", ""),
    (DM_CONTROL, "CONTROL_INTERFACE_LOWER_DENSITY",      "DECIMAL", "",    "0", "数值≥0；单位kg/m³", ""),
    (DM_CONTROL, "CONTROL_ALARM_L",                      "DECIMAL", "",    "0", "数值范围-200~1000", ""),
    (DM_CONTROL, "CONTROL_ALARM_LL",                     "DECIMAL", "",    "0", "数值范围-200~1000", ""),
]

# ============================================================
def main():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # 确认领域模板 ID
    for dm_id in [DM_VESSEL, DM_ELECTRICAL, DM_EXPLOSION, DM_CONTROL]:
        row = cur.execute(
            "SELECT id, name, code FROM ontol_domain_model WHERE id=? AND delete_flag='0'", (dm_id,)
        ).fetchone()
        if not row:
            print(f"ERROR: domain model {dm_id} not found!")
            return
        print(f"Domain: {row['id']} | {row['code']} | {row['name']}")

    # 物理删除各领域模板下所有非系统字段
    for dm_id in [DM_VESSEL, DM_ELECTRICAL, DM_EXPLOSION, DM_CONTROL]:
        cur.execute(
            "DELETE FROM ontol_domain_attr WHERE domain_model_id=? AND attr_is_system='0'", (dm_id,)
        )
    conn.commit()
    print(f"Cleared existing non-system fields for 4 domains.")

    # 逐条插入
    inserted = 0
    order_counter = {}  # domain_id → next attr_order

    for (domain_id, code, data_type, length, required, check, attr_desc) in FIELDS:
        if domain_id not in order_counter:
            order_counter[domain_id] = 0
        order_counter[domain_id] += 1

        cur.execute(
            """INSERT INTO ontol_domain_attr
               (id, domain_model_id, name, code, attr_data_type, attr_length,
                attr_required, attr_order, attr_desc, \"check\",
                create_time, create_user, delete_flag, is_system, update_time, update_user)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), '', '0', '0', '', '')""",
            (_id(), domain_id, code, code, data_type, length,
             required, order_counter[domain_id], attr_desc, check)
        )
        inserted += 1

    conn.commit()
    print(f"Inserted {inserted} fields.")

    # 验证
    for dm_id in [DM_VESSEL, DM_ELECTRICAL, DM_EXPLOSION, DM_CONTROL]:
        cnt = cur.execute(
            "SELECT COUNT(*) as c FROM ontol_domain_attr WHERE domain_model_id=? AND delete_flag='0'", (dm_id,)
        ).fetchone()["c"]
        print(f"  {dm_id}: {cnt} fields")

    conn.close()
    print("Done.")

if __name__ == "__main__":
    main()
