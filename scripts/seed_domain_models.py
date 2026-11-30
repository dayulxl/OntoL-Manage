"""
种子脚本：写入 4 个业务领域模板 + 对应字段到 ontol.db
=====================================================
手动执行一次性导入，幂等（INSERT OR IGNORE）。
Usage: python scripts/seed_domain_models.py
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# 强制 UTF-8 输出（Windows GBK 兼容）
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from infrastructure.db.db_driver import get_driver
from business.tool.dateUtils import DateUtils

# ══════════════════════════════════════════════════════════════════
# 模板定义：4 个模板
# ══════════════════════════════════════════════════════════════════

templates = [
    # (id, name, code, domain_parent_id, domain_level, domain_description, ontol_model_id)
    ("DM_VESSEL",     "容器数据表",              "VESSEL",           None, 0,
     "化工容器设备数据治理规范模板，涵盖文档信息、工作介质、操作条件、设计参数、材质与防腐、隔热、容器结构、管口、夹套/盘管等分组", "M_ENTITY"),
    ("DM_ELECTRICAL", "用电条件表",              "ELECTRICAL",       None, 0,
     "用电设备条件数据治理规范模板，涵盖设备基本信息、负荷等级、电机特性、安装信息、运行方式等分组", "M_ENTITY"),
    ("DM_EXPLOSION",  "爆炸危险区域划分条件表",  "EXPLOSION_HAZARD", None, 0,
     "爆炸危险区域划分条件数据治理规范模板，涵盖工艺设备、危险物质、释放源、通风等分组", "M_SCENE"),
    ("DM_CONTROL",    "测量和控制系统条件表",    "CONTROL_SYSTEM",   None, 0,
     "测量和控制系统条件数据治理规范模板，涵盖仪表回路、管道参数、流量、压力、温度、介质特性、阀门等分组", "M_ENTITY"),
]

# ══════════════════════════════════════════════════════════════════
# 字段定义：(attr_id_prefix, domain_model_id, name, code, data_type, length, digit, default_val, required, attr_order, desc)
# ══════════════════════════════════════════════════════════════════

vessel_fields = [
    # 文档信息组
    ("VA_DOC_PRJ",  "DM_VESSEL", "项目号",                 "DOC_PROJECT_NO",               "VARCHAR","50",None,"","1",1,  "项目号，非空，字符数≤50"),
    ("VA_DOC_FILE", "DM_VESSEL", "文件号",                 "DOC_FILE_NO",                  "VARCHAR","50",None,"","1",2,  "文件号，非空，字符数≤50"),
    ("VA_DOC_MOD",  "DM_VESSEL", "修改记录",               "DOC_MODIFY",                   "VARCHAR","200",None,"","0",3, "修改记录，字符数≤200"),
    ("VA_DOC_PAGE", "DM_VESSEL", "页码信息",               "DOC_PAGE_INFO",                "VARCHAR","20",None,"","0",4, "格式为'第 X 页 共 Y 页'，X、Y为正整数"),
    ("VA_PRJ_NAME", "DM_VESSEL", "项目名称",               "PROJECT_NAME",                 "VARCHAR","200",None,"","1",5, "项目名称，非空，字符数≤200"),
    ("VA_DEV_NAME", "DM_VESSEL", "装置名称",               "DEVICE_NAME",                  "VARCHAR","200",None,"","0",6, "装置名称，字符数≤200"),
    ("VA_OWN_FILE", "DM_VESSEL", "业主文件号",             "OWNER_FILE_NO",                "VARCHAR","50",None,"","0",7, "业主文件号，字符数≤50"),
    ("VA_MAIN_IT",  "DM_VESSEL", "主项",                   "MAIN_ITEM",                    "VARCHAR","100",None,"","0",8, "主项，字符数≤100"),
    ("VA_DSG_STG",  "DM_VESSEL", "设计阶段",               "DESIGN_STAGE",                 "VARCHAR","50",None,"","0",9, "设计阶段，字符数≤50"),
    # 设备信息组
    ("VA_EQ_NAME",  "DM_VESSEL", "设备名称",               "EQUIP_NAME",                   "VARCHAR","100",None,"","1",10,"设备名称，非空，字符数≤100"),
    ("VA_EQ_TAG",   "DM_VESSEL", "设备位号",               "EQUIP_TAG",                    "VARCHAR","50",None,"","1",11,"设备位号，非空，字符数≤50"),
    ("VA_EQ_CNT",   "DM_VESSEL", "台数",                   "EQUIP_COUNT",                  "INT",    "4", None,"","1",12,"台数，非空，数值≥1，整数"),
    # 工作介质组
    ("VA_MD_NAME",  "DM_VESSEL", "工作介质名称",           "MEDIA_NAME",                   "VARCHAR","100",None,"","1",13,"工作介质名称，非空，字符数≤100"),
    ("VA_MD_PHASE", "DM_VESSEL", "工作介质相态",           "MEDIA_PHASE",                  "VARCHAR","1", None,"","1",14,"工作介质相态，G-气态/L-液态/S-固态"),
    ("VA_MD_DENS",  "DM_VESSEL", "操作温度液体密度",       "MEDIA_LIQUID_DENSITY",         "DOUBLE", "8", "2", "","0",15,"操作温度液体密度，数值≥0，单位kg/m³"),
    ("VA_MD_TOX",   "DM_VESSEL", "毒性",                   "MEDIA_TOXICITY",               "VARCHAR","10",None,"","0",16,"毒性，无/低/中/高"),
    ("VA_MD_EXPL",  "DM_VESSEL", "爆炸危险性",             "MEDIA_EXPLOSION_RISK",         "VARCHAR","2", None,"","0",17,"爆炸危险性，有/无"),
    ("VA_MD_FIRE",  "DM_VESSEL", "火灾危险性分类",         "MEDIA_FIRE_RISK_CLASS",        "VARCHAR","2", None,"","0",18,"火灾危险性分类，甲/乙/丙/丁/戊"),
    # 操作温度组
    ("VA_OT_MAX",   "DM_VESSEL", "操作温度-最高",          "OP_TEMP_MAX",                  "DOUBLE", "8", "2", "","0",19,"操作温度-最高，范围-200~1000，单位℃"),
    ("VA_OT_NOR",   "DM_VESSEL", "操作温度-正常",          "OP_TEMP_NORMAL",               "DOUBLE", "8", "2", "","0",20,"操作温度-正常，范围-200~1000，单位℃"),
    ("VA_OT_MIN",   "DM_VESSEL", "操作温度-最低",          "OP_TEMP_MIN",                  "DOUBLE", "8", "2", "","0",21,"操作温度-最低，范围-200~1000，单位℃"),
    # 操作压力组
    ("VA_OP_MAX",   "DM_VESSEL", "操作压力-最高",          "OP_PRESS_MAX",                 "DOUBLE", "8", "2", "","0",22,"操作压力-最高，数值≥0，单位MPa(G)"),
    ("VA_OP_NOR",   "DM_VESSEL", "操作压力-正常",          "OP_PRESS_NORMAL",              "DOUBLE", "8", "2", "","0",23,"操作压力-正常，数值≥0，单位MPa(G)"),
    ("VA_OP_MIN",   "DM_VESSEL", "操作压力-最低",          "OP_PRESS_MIN",                 "DOUBLE", "8", "2", "","0",24,"操作压力-最低，数值≥0，单位MPa(G)"),
    # 设计参数组
    ("VA_DSG_TMP",  "DM_VESSEL", "设计温度",               "DESIGN_TEMP",                  "DOUBLE", "8", "2", "","1",25,"设计温度，非空，范围-200~1000，单位℃"),
    ("VA_DSG_PRS",  "DM_VESSEL", "设计压力",               "DESIGN_PRESS",                 "DOUBLE", "8", "2", "","1",26,"设计压力，非空，数值≥0，单位MPa(G)"),
    ("VA_DSG_VAC",  "DM_VESSEL", "事故真空",               "DESIGN_VACUUM",                "DOUBLE", "8", "2", "","0",27,"事故真空，数值≥0，单位kPa(A)"),
    ("VA_DSG_TV",   "DM_VESSEL", "全容积",                 "DESIGN_TOTAL_VOLUME",          "DOUBLE", "10","2", "","0",28,"全容积，数值≥0，单位m³"),
    ("VA_DSG_OV",   "DM_VESSEL", "操作容积",               "DESIGN_OP_VOLUME",             "DOUBLE", "10","2", "","0",29,"操作容积，数值≥0，单位m³"),
    ("VA_DSG_HA",   "DM_VESSEL", "伴热面积",               "DESIGN_HEAT_AREA",             "DOUBLE", "8", "2", "","0",30,"伴热面积，数值≥0，单位m²"),
    ("VA_DSG_TUBE", "DM_VESSEL", "传热管规格",             "DESIGN_TUBE_SPEC",             "VARCHAR","50",None,"","0",31,"传热管规格，字符数≤50"),
    ("VA_DSG_TL",   "DM_VESSEL", "水包切线长度",           "DESIGN_TANGENT_LENGTH",        "DOUBLE", "8", "2", "","0",32,"水包切线长度，数值≥0，单位m"),
    # 材质与防腐组
    ("VA_MT_SHELL", "DM_VESSEL", "筒体材质",               "MATERIAL_SHELL",               "VARCHAR","50",None,"","1",33,"筒体材质，非空，字符数≤50"),
    ("VA_MT_HEAD",  "DM_VESSEL", "封头材质",               "MATERIAL_HEAD",                "VARCHAR","50",None,"","1",34,"封头材质，非空，字符数≤50"),
    ("VA_MT_INTER", "DM_VESSEL", "内件材质",               "MATERIAL_INTERNAL",            "VARCHAR","50",None,"","0",35,"内件材质，字符数≤50"),
    ("VA_MT_ACC",   "DM_VESSEL", "附件材质",               "MATERIAL_ACCESSORY",           "VARCHAR","50",None,"","0",36,"附件材质，字符数≤50"),
    ("VA_MT_CORR",  "DM_VESSEL", "腐(磨)蚀裕量",           "MATERIAL_CORROSION_ALLOWANCE", "DOUBLE", "5", "2", "","0",37,"腐(磨)蚀裕量，数值≥0，单位mm"),
    ("VA_MT_LINE",  "DM_VESSEL", "衬里防腐要求",           "MATERIAL_LINING_REQUIREMENT",  "VARCHAR","200",None,"","0",38,"衬里防腐要求，字符数≤200"),
    ("VA_MT_LTHK",  "DM_VESSEL", "衬里厚度",               "MATERIAL_LINING_THICKNESS",    "DOUBLE", "5", "2", "","0",39,"衬里厚度，数值≥0，单位mm"),
    # 隔热组
    ("VA_IN_TYPE",  "DM_VESSEL", "隔热类型",               "INSULATION_TYPE",              "VARCHAR","50",None,"","0",40,"隔热类型，字符数≤50"),
    ("VA_IN_MAT",   "DM_VESSEL", "隔热材质",               "INSULATION_MATERIAL",          "VARCHAR","50",None,"","0",41,"隔热材质，字符数≤50"),
    ("VA_IN_THK",   "DM_VESSEL", "隔热厚度",               "INSULATION_THICKNESS",         "DOUBLE", "5", "2", "","0",42,"隔热厚度，数值≥0，单位mm"),
    ("VA_IN_DENS",  "DM_VESSEL", "隔热容重",               "INSULATION_DENSITY",           "DOUBLE", "8", "2", "","0",43,"隔热容重，数值≥0，单位kg/m³"),
    ("VA_HEAT_MD",  "DM_VESSEL", "伴热介质",               "HEAT_MEDIA",                   "VARCHAR","50",None,"","0",44,"伴热介质，字符数≤50"),
    # 安全组
    ("VA_STATIC",   "DM_VESSEL", "静电接地要求",           "STATIC_GROUNDING",             "VARCHAR","2", None,"","0",45,"静电接地要求，有/无"),
    ("VA_FIRE",     "DM_VESSEL", "防火要求",               "FIRE_REQUIREMENT",             "VARCHAR","2", None,"","0",46,"防火要求，有/无"),
    # 容器结构组
    ("VA_VS_TYPE",  "DM_VESSEL", "容器结构型式",           "VESSEL_STRUCTURE_TYPE",        "VARCHAR","50",None,"","0",47,"容器结构型式，字符数≤50"),
    ("VA_VS_ID",    "DM_VESSEL", "容器内径",               "VESSEL_INNER_DIAMETER",        "DOUBLE", "10","2", "","0",48,"容器内径，数值≥0，单位mm"),
    ("VA_VS_LEN",   "DM_VESSEL", "容器长度",               "VESSEL_LENGTH",                "DOUBLE", "10","2", "","0",49,"容器长度，数值≥0，单位mm"),
    ("VA_VS_HTYPE", "DM_VESSEL", "封头型式",               "VESSEL_HEAD_TYPE",             "VARCHAR","50",None,"","0",50,"封头型式，字符数≤50"),
    ("VA_VS_SUPP",  "DM_VESSEL", "设备支撑型式",           "VESSEL_SUPPORT_TYPE",          "VARCHAR","10",None,"","0",51,"设备支撑型式，裙座/支腿/支耳/鞍座"),
    ("VA_VS_NZD",   "DM_VESSEL", "水包直径",               "VESSEL_NOZZLE_DIAMETER",       "DOUBLE", "10","2", "","0",52,"水包直径，数值≥0，单位mm"),
    ("VA_VS_NZTL",  "DM_VESSEL", "水包切线长度",           "VESSEL_NOZZLE_TANGENT_LENGTH", "DOUBLE", "10","2", "","0",53,"水包切线长度，数值≥0，单位mm"),
    ("VA_VS_HT",    "DM_VESSEL", "消除应力热处理",         "VESSEL_HEAT_TREATMENT",        "VARCHAR","2", None,"","0",54,"消除应力热处理，有/无"),
    ("VA_REMARK",   "DM_VESSEL", "说明",                   "REMARK",                       "VARCHAR","500",None,"","0",55,"说明，字符数≤500"),
    # 管口组
    ("VA_NZ_SYM",   "DM_VESSEL", "管口符号",               "NOZZLE_SYMBOL",                "VARCHAR","10",None,"","0",56,"管口符号，字符数≤10"),
    ("VA_NZ_DN",    "DM_VESSEL", "管口公称尺寸",           "NOZZLE_DN",                    "VARCHAR","10",None,"","0",57,"管口公称尺寸，字符数≤10"),
    ("VA_NZ_PRS",   "DM_VESSEL", "管口公称压力",           "NOZZLE_PRESS",                 "DOUBLE", "8", "2", "","0",58,"管口公称压力，数值≥0，单位MPa(G)"),
    ("VA_NZ_STD",   "DM_VESSEL", "管口连接标准",           "NOZZLE_STANDARD",              "VARCHAR","50",None,"","0",59,"管口连接标准，字符数≤50"),
    ("VA_NZ_FLANG", "DM_VESSEL", "法兰类型/密封面型式",    "NOZZLE_FLANGE_TYPE",           "VARCHAR","50",None,"","0",60,"法兰类型/密封面型式，字符数≤50"),
    ("VA_NZ_NAME",  "DM_VESSEL", "管口名称或用途",         "NOZZLE_NAME",                  "VARCHAR","100",None,"","0",61,"管口名称或用途，字符数≤100"),
    # 夹套/盘管组
    ("VA_JK_TYPE",  "DM_VESSEL", "夹套/盘管类型",          "JACKET_TYPE",                  "VARCHAR","50",None,"","0",62,"夹套/盘管类型，夹套/盘管/半管夹套/蜂窝夹套"),
    ("VA_JK_SPEC",  "DM_VESSEL", "夹套/盘管规格",          "JACKET_SPEC",                  "VARCHAR","50",None,"","0",63,"夹套/盘管规格，字符数≤50"),
    ("VA_JK_TAG",   "DM_VESSEL", "夹套/盘管位号",          "JACKET_TAG",                   "VARCHAR","50",None,"","0",64,"夹套/盘管位号，字符数≤50"),
    ("VA_JK_MDN",   "DM_VESSEL", "夹套/盘管介质名称",      "JACKET_MEDIA_NAME",            "VARCHAR","100",None,"","0",65,"夹套/盘管介质名称，字符数≤100"),
    ("VA_JK_MDP",   "DM_VESSEL", "夹套/盘管相态",          "JACKET_MEDIA_PHASE",           "VARCHAR","10",None,"","0",66,"夹套/盘管相态，G-气相/L-液相/S-固相"),
    ("VA_JK_MDD",   "DM_VESSEL", "夹套/盘管操作温度液体密度","JACKET_MEDIA_DENSITY",        "DOUBLE", "8", "2", "","0",67,"夹套/盘管操作温度液体密度，数值≥0，单位kg/m³"),
    ("VA_JK_MDT",   "DM_VESSEL", "夹套/盘管毒性",          "JACKET_MEDIA_TOXICITY",        "VARCHAR","20",None,"","0",68,"夹套/盘管毒性，无毒/低毒/中毒/高毒/剧毒"),
    ("VA_JK_MDE",   "DM_VESSEL", "夹套/盘管爆炸危险性",    "JACKET_MEDIA_EXPLOSION",       "VARCHAR","20",None,"","0",69,"夹套/盘管爆炸危险性，无爆炸危险/爆炸危险"),
    ("VA_JK_MDF",   "DM_VESSEL", "夹套/盘管火灾危险性分类","JACKET_MEDIA_FIRE_RISK",       "VARCHAR","20",None,"","0",70,"夹套/盘管火灾危险性分类，甲类/乙类/丙类/丁类/戊类"),
    ("VA_JK_OTMAX", "DM_VESSEL", "夹套/盘管操作温度-最高", "JACKET_OP_TEMP_MAX",           "DOUBLE", "8", "2", "","0",71,"夹套/盘管操作温度-最高，范围-200~1000，单位℃"),
    ("VA_JK_OTNOR", "DM_VESSEL", "夹套/盘管操作温度-正常", "JACKET_OP_TEMP_NORMAL",        "DOUBLE", "8", "2", "","0",72,"夹套/盘管操作温度-正常，范围-200~1000，单位℃"),
    ("VA_JK_OTMIN", "DM_VESSEL", "夹套/盘管操作温度-最低", "JACKET_OP_TEMP_MIN",           "DOUBLE", "8", "2", "","0",73,"夹套/盘管操作温度-最低，范围-200~1000，单位℃"),
    ("VA_JK_OPMAX", "DM_VESSEL", "夹套/盘管操作压力-最高", "JACKET_OP_PRESS_MAX",          "DOUBLE", "8", "2", "","0",74,"夹套/盘管操作压力-最高，数值≥0，单位MPa(G)"),
    ("VA_JK_OPNOR", "DM_VESSEL", "夹套/盘管操作压力-正常", "JACKET_OP_PRESS_NORMAL",       "DOUBLE", "8", "2", "","0",75,"夹套/盘管操作压力-正常，数值≥0，单位MPa(G)"),
    ("VA_JK_OPMIN", "DM_VESSEL", "夹套/盘管操作压力-最低", "JACKET_OP_PRESS_MIN",          "DOUBLE", "8", "2", "","0",76,"夹套/盘管操作压力-最低，数值≥0，单位MPa(G)"),
    ("VA_JK_DTEMP", "DM_VESSEL", "夹套/盘管设计温度",      "JACKET_DESIGN_TEMP",           "DOUBLE", "8", "2", "","0",77,"夹套/盘管设计温度，范围-200~1000，单位℃"),
    ("VA_JK_DPRS",  "DM_VESSEL", "夹套/盘管设计压力",      "JACKET_DESIGN_PRESS",          "DOUBLE", "8", "2", "","0",78,"夹套/盘管设计压力，数值≥0，单位MPa(G)"),
    ("VA_JK_VAC",   "DM_VESSEL", "夹套/盘管事故真空",      "JACKET_VACUUM",                "DOUBLE", "8", "2", "","0",79,"夹套/盘管事故真空，数值≥0，单位kPa(A)"),
    ("VA_JK_TV",    "DM_VESSEL", "夹套/盘管全容积",        "JACKET_TOTAL_VOLUME",          "DOUBLE", "8", "2", "","0",80,"夹套/盘管全容积，数值≥0，单位m³"),
    ("VA_JK_OV",    "DM_VESSEL", "夹套/盘管操作容积",      "JACKET_OP_VOLUME",             "DOUBLE", "8", "2", "","0",81,"夹套/盘管操作容积，数值≥0，单位m³"),
    ("VA_JK_HA",    "DM_VESSEL", "夹套/盘管伴热面积",      "JACKET_HEAT_AREA",             "DOUBLE", "8", "2", "","0",82,"夹套/盘管伴热面积，数值≥0，单位m²"),
    ("VA_JK_TUBE",  "DM_VESSEL", "夹套/盘管传热管规格",    "JACKET_TUBE_SPEC",             "VARCHAR","50",None,"","0",83,"夹套/盘管传热管规格，字符数≤50"),
    ("VA_JK_TL",    "DM_VESSEL", "夹套/盘管水包切线长度",  "JACKET_TANGENT_LENGTH",        "DOUBLE", "8", "2", "","0",84,"夹套/盘管水包切线长度，数值≥0，单位m"),
    ("VA_JK_SMT",   "DM_VESSEL", "夹套/盘管筒体材质",      "JACKET_SHELL_MATERIAL",        "VARCHAR","50",None,"","0",85,"夹套/盘管筒体材质，字符数≤50"),
    ("VA_JK_HMT",   "DM_VESSEL", "夹套/盘管封头材质",      "JACKET_HEAD_MATERIAL",         "VARCHAR","50",None,"","0",86,"夹套/盘管封头材质，字符数≤50"),
    ("VA_JK_IMT",   "DM_VESSEL", "夹套/盘管内件材质",      "JACKET_INTERNAL_MATERIAL",     "VARCHAR","50",None,"","0",87,"夹套/盘管内件材质，字符数≤50"),
    ("VA_JK_AMT",   "DM_VESSEL", "夹套/盘管附件材质",      "JACKET_ACCESSORY_MATERIAL",    "VARCHAR","50",None,"","0",88,"夹套/盘管附件材质，字符数≤50"),
    ("VA_JK_CORR",  "DM_VESSEL", "夹套/盘管腐(磨)蚀裕量",  "JACKET_CORROSION_ALLOWANCE",   "DOUBLE", "5", "2", "","0",89,"夹套/盘管腐(磨)蚀裕量，数值≥0，单位mm"),
    ("VA_JK_LREQ",  "DM_VESSEL", "夹套/盘管衬里防腐要求",  "JACKET_LINING_REQUIREMENT",    "VARCHAR","200",None,"","0",90,"夹套/盘管衬里防腐要求，字符数≤200"),
    ("VA_JK_LTHK",  "DM_VESSEL", "夹套/盘管衬里厚度",      "JACKET_LINING_THICKNESS",      "DOUBLE", "5", "2", "","0",91,"夹套/盘管衬里厚度，数值≥0，单位mm"),
    ("VA_JK_INTYPE","DM_VESSEL", "夹套/盘管隔热类型",      "JACKET_INSULATION_TYPE",       "VARCHAR","50",None,"","0",92,"夹套/盘管隔热类型，字符数≤50"),
    ("VA_JK_INMAT", "DM_VESSEL", "夹套/盘管隔热材质",      "JACKET_INSULATION_MATERIAL",   "VARCHAR","50",None,"","0",93,"夹套/盘管隔热材质，字符数≤50"),
    ("VA_JK_INTHK", "DM_VESSEL", "夹套/盘管隔热厚度",      "JACKET_INSULATION_THICKNESS",  "DOUBLE", "5", "2", "","0",94,"夹套/盘管隔热厚度，数值≥0，单位mm"),
    ("VA_JK_INDEN", "DM_VESSEL", "夹套/盘管隔热容重",      "JACKET_INSULATION_DENSITY",    "DOUBLE", "8", "2", "","0",95,"夹套/盘管隔热容重，数值≥0，单位kg/m³"),
]

electrical_fields = [
    ("EL_SEQ",    "DM_ELECTRICAL", "序号",                 "ELEC_SEQ_NO",           "INT",    "4",  None,"","1",1,  "序号，非空，数值≥1，整数"),
    ("EL_UNIT",   "DM_ELECTRICAL", "单元号",               "ELEC_UNIT_NO",          "VARCHAR","20", None,"","0",2,  "单元号，字符数≤20"),
    ("EL_EQTAG",  "DM_ELECTRICAL", "用电设备位号",         "ELEC_EQUIP_TAG",        "VARCHAR","50", None,"","1",3,  "用电设备位号，非空，字符数≤50"),
    ("EL_EQNAME", "DM_ELECTRICAL", "用电设备名称",         "ELEC_EQUIP_NAME",       "VARCHAR","100",None,"","1",4,  "用电设备名称，非空，字符数≤100"),
    ("EL_LOAD",   "DM_ELECTRICAL", "负荷等级",             "ELEC_LOAD_LEVEL",       "VARCHAR","10", None,"","1",5,  "负荷等级，一级/二级/三级"),
    ("EL_SELF",   "DM_ELECTRICAL", "自起动",               "ELEC_SELF_START",       "VARCHAR","2",  None,"","0",6,  "自起动，是/否"),
    ("EL_REV",    "DM_ELECTRICAL", "正反转",               "ELEC_REVERSIBLE",       "VARCHAR","2",  None,"","0",7,  "正反转，是/否"),
    ("EL_VARSPD", "DM_ELECTRICAL", "变速电机",             "ELEC_VARIABLE_SPEED",   "VARCHAR","2",  None,"","0",8,  "变速电机，是/否"),
    ("EL_SPEED",  "DM_ELECTRICAL", "转速",                 "ELEC_SPEED",            "DOUBLE", "8",  "2", "","0",9,  "转速，数值≥0，单位r/min"),
    ("EL_INSTYP", "DM_ELECTRICAL", "安装方式",             "ELEC_INSTALL_TYPE",     "VARCHAR","50", None,"","0",10, "安装方式，字符数≤50"),
    ("EL_INSLOC", "DM_ELECTRICAL", "安装位置",             "ELEC_INSTALL_LOC",      "VARCHAR","200",None,"","0",11, "安装位置，字符数≤200"),
    ("EL_MODEL",  "DM_ELECTRICAL", "设备型号",             "ELEC_MODEL",            "VARCHAR","50", None,"","0",12, "设备型号，字符数≤50"),
    ("EL_VOLT",   "DM_ELECTRICAL", "额定电压",             "ELEC_VOLTAGE",          "DOUBLE", "8",  "2", "","0",13, "额定电压，数值≥0，单位V"),
    ("EL_PHASE",  "DM_ELECTRICAL", "相数",                 "ELEC_PHASE_COUNT",      "INT",    "1",  None,"","1",14, "相数，非空，数值≥1，整数"),
    ("EL_RPWR",   "DM_ELECTRICAL", "额定功率",             "ELEC_RATED_POWER",      "DOUBLE", "8",  "2", "","0",15, "额定功率，数值≥0，单位kW"),
    ("EL_SPWR",   "DM_ELECTRICAL", "轴功率",               "ELEC_SHAFT_POWER",      "DOUBLE", "8",  "2", "","0",16, "轴功率，数值≥0，单位kW"),
    ("EL_RUNCON", "DM_ELECTRICAL", "运行方式-连续",        "ELEC_RUN_CONTINUOUS",   "VARCHAR","2",  None,"","0",17, "运行方式-连续，是/否"),
    ("EL_RUNINT", "DM_ELECTRICAL", "运行方式-间断",        "ELEC_RUN_INTERMITTENT", "VARCHAR","2",  None,"","0",18, "运行方式-间断，是/否"),
    ("EL_RUNSTB", "DM_ELECTRICAL", "运行方式-备用",        "ELEC_RUN_STANDBY",      "VARCHAR","2",  None,"","0",19, "运行方式-备用，是/否"),
    ("EL_CTLSUP", "DM_ELECTRICAL", "控制设备是否成套提供", "ELEC_CONTROL_SUPPLY",   "VARCHAR","2",  None,"","0",20, "控制设备是否成套提供，是/否"),
    ("EL_ANNHRS", "DM_ELECTRICAL", "年运行小时",           "ELEC_ANNUAL_HOURS",     "DOUBLE", "8",  "2", "","0",21, "年运行小时，数值≥0，单位hr"),
    ("EL_EQCNT",  "DM_ELECTRICAL", "台数",                 "ELEC_EQUIP_COUNT",      "INT",    "4",  None,"","1",22, "台数，非空，数值≥1，整数"),
    ("EL_REMARK", "DM_ELECTRICAL", "备注",                 "ELEC_REMARK",           "VARCHAR","500",None,"","0",23, "备注，字符数≤500"),
    ("EL_MODIFY", "DM_ELECTRICAL", "修改记录",             "ELEC_MODIFY",           "VARCHAR","200",None,"","0",24, "修改记录，字符数≤200"),
]

explosion_fields = [
    ("EX_SEQ",    "DM_EXPLOSION", "序号",               "EXPLOSION_SEQ_NO",        "INT",    "4",  None,"","1",1,  "序号，非空，数值≥1，整数"),
    ("EX_EQTAG",  "DM_EXPLOSION", "工艺设备位号",       "EXPLOSION_EQUIP_TAG",     "VARCHAR","50", None,"","1",2,  "工艺设备位号，非空，字符数≤50"),
    ("EX_EQNAME", "DM_EXPLOSION", "工艺设备名称",       "EXPLOSION_EQUIP_NAME",    "VARCHAR","100",None,"","1",3,  "工艺设备名称，非空，字符数≤100"),
    ("EX_UNIT",   "DM_EXPLOSION", "工艺设备单元号",     "EXPLOSION_UNIT_NO",       "VARCHAR","20", None,"","0",4,  "工艺设备单元号，字符数≤20"),
    ("EX_HAZMAT", "DM_EXPLOSION", "危险物质",           "EXPLOSION_HAZARD_MATERIAL","VARCHAR","100",None,"","1",5,  "危险物质，非空，字符数≤100"),
    ("EX_OPTEMP", "DM_EXPLOSION", "操作温度",           "EXPLOSION_OP_TEMP",       "DOUBLE", "8",  "2", "","0",6,  "操作温度，范围-200~1000，单位℃"),
    ("EX_OPPRS",  "DM_EXPLOSION", "操作压力",           "EXPLOSION_OP_PRESS",      "DOUBLE", "8",  "2", "","0",7,  "操作压力，数值≥0，单位MPa(G)"),
    ("EX_IGNIT",  "DM_EXPLOSION", "燃点",               "EXPLOSION_IGNITION_POINT", "DOUBLE", "8",  "2", "","0",8,  "燃点，数值≥0，单位℃"),
    ("EX_FLASH",  "DM_EXPLOSION", "闪点",               "EXPLOSION_FLASH_POINT",   "DOUBLE", "8",  "2", "","0",9,  "闪点，范围-100~300，单位℃"),
    ("EX_GASGV",  "DM_EXPLOSION", "气体比重",           "EXPLOSION_GAS_GRAVITY",   "DOUBLE", "8",  "2", "","0",10, "气体比重，数值≥0"),
    ("EX_HAZLVL", "DM_EXPLOSION", "危险等级",           "EXPLOSION_HAZARD_LEVEL",  "VARCHAR","10", None,"","1",11, "危险等级，0区/1区/2区"),
    ("EX_RELLOC", "DM_EXPLOSION", "释放源位置",         "EXPLOSION_RELEASE_LOC",   "VARCHAR","200",None,"","0",12, "释放源位置，字符数≤200"),
    ("EX_RELLVL", "DM_EXPLOSION", "释放源级别",         "EXPLOSION_RELEASE_LEVEL", "VARCHAR","10", None,"","0",13, "释放源级别，连续级/第一级/第二级"),
    ("EX_VENT",   "DM_EXPLOSION", "通风情况",           "EXPLOSION_VENTILATION",   "VARCHAR","50", None,"","0",14, "通风情况，字符数≤50"),
    ("EX_REMARK", "DM_EXPLOSION", "备注",               "EXPLOSION_REMARK",        "VARCHAR","500",None,"","0",15, "备注，字符数≤500"),
    ("EX_MODIFY", "DM_EXPLOSION", "修改记录",           "EXPLOSION_MODIFY",        "VARCHAR","200",None,"","0",16, "修改记录，字符数≤200"),
]

control_fields = [
    ("CT_SEQ",    "DM_CONTROL", "顺序号",                   "CONTROL_SEQ_NO",                     "INT",    "4",  None,"","1",1,  "顺序号，非空，数值≥1，整数"),
    ("CT_LOOP",   "DM_CONTROL", "仪表回路号",               "CONTROL_LOOP_NO",                    "VARCHAR","50", None,"","1",2,  "仪表回路号，非空，字符数≤50"),
    ("CT_USAGE",  "DM_CONTROL", "用途",                     "CONTROL_USAGE",                      "VARCHAR","100",None,"","0",3,  "用途，字符数≤100"),
    ("CT_INSTLOC","DM_CONTROL", "安装位置",                 "CONTROL_INSTALL_LOC",                "VARCHAR","20", None,"","0",4,  "安装位置，CR-控制室/LR-现场机柜室"),
    ("CT_INSTTAG","DM_CONTROL", "仪表位号",                 "CONTROL_INSTRUMENT_TAG",             "VARCHAR","50", None,"","1",5,  "仪表位号，非空，字符数≤50"),
    ("CT_DRAWNO", "DM_CONTROL", "PID图号或PCD图号",         "CONTROL_DRAWING_NO",                 "VARCHAR","50", None,"","0",6,  "PID图号或PCD图号，字符数≤50"),
    ("CT_LOGNO",  "DM_CONTROL", "物流号",                   "CONTROL_LOGISTICS_NO",               "VARCHAR","20", None,"","0",7,  "物流号，字符数≤20"),
    ("CT_DETTAG", "DM_CONTROL", "检测管编号或设备位号",     "CONTROL_DETECT_TAG",                 "VARCHAR","50", None,"","0",8,  "检测管编号或设备位号，字符数≤50"),
    ("CT_NOMDIA", "DM_CONTROL", "公称直径",                 "CONTROL_NOMINAL_DIAMETER",           "VARCHAR","20", None,"","0",9,  "公称直径，字符数≤20"),
    ("CT_PIPECL", "DM_CONTROL", "管道等级",                 "CONTROL_PIPE_CLASS",                 "VARCHAR","20", None,"","0",10, "管道等级，字符数≤20"),
    ("CT_PIPEOD", "DM_CONTROL", "管道外径",                 "CONTROL_PIPE_OUTER_DIAMETER",        "DOUBLE", "8",  "2", "","0",11, "管道外径，数值≥0，单位mm"),
    ("CT_PIPEWT", "DM_CONTROL", "管道壁厚",                 "CONTROL_PIPE_WALL_THICKNESS",        "DOUBLE", "8",  "2", "","0",12, "管道壁厚，数值≥0，单位mm"),
    ("CT_PIPEMT", "DM_CONTROL", "管道材质",                 "CONTROL_PIPE_MATERIAL",              "VARCHAR","50", None,"","0",13, "管道材质，字符数≤50"),
    # 流量组
    ("CT_FMAXKG", "DM_CONTROL", "流量-最大(kg/h)",          "CONTROL_FLOW_MAX_KG",                "DOUBLE", "10", "2", "","0",14, "流量-最大，数值≥0，单位kg/h"),
    ("CT_FNORKG", "DM_CONTROL", "流量-正常(kg/h)",          "CONTROL_FLOW_NORMAL_KG",             "DOUBLE", "10", "2", "","0",15, "流量-正常，数值≥0，单位kg/h"),
    ("CT_FMINKG", "DM_CONTROL", "流量-最小(kg/h)",          "CONTROL_FLOW_MIN_KG",                "DOUBLE", "10", "2", "","0",16, "流量-最小，数值≥0，单位kg/h"),
    ("CT_FMAXVL", "DM_CONTROL", "流量-最大(m³/s)",          "CONTROL_FLOW_MAX_VOL",               "DOUBLE", "10", "2", "","0",17, "流量-最大，数值≥0，单位m³/s"),
    ("CT_FNORVL", "DM_CONTROL", "流量-正常(m³/s)",          "CONTROL_FLOW_NORMAL_VOL",            "DOUBLE", "10", "2", "","0",18, "流量-正常，数值≥0，单位m³/s"),
    ("CT_FMINVL", "DM_CONTROL", "流量-最小(m³/s)",          "CONTROL_FLOW_MIN_VOL",               "DOUBLE", "10", "2", "","0",19, "流量-最小，数值≥0，单位m³/s"),
    # 压力组
    ("CT_USPMAX", "DM_CONTROL", "上游压力-最大(MPa.A)",     "CONTROL_UPSTREAM_PRESS_MAX",         "DOUBLE", "8",  "2", "","0",20, "上游压力-最大，数值≥0，单位MPa.A"),
    ("CT_USPNOR", "DM_CONTROL", "上游压力-正常(MPa.A)",     "CONTROL_UPSTREAM_PRESS_NORMAL",      "DOUBLE", "8",  "2", "","0",21, "上游压力-正常，数值≥0，单位MPa.A"),
    ("CT_USPMIN", "DM_CONTROL", "上游压力-最小(MPa.A)",     "CONTROL_UPSTREAM_PRESS_MIN",         "DOUBLE", "8",  "2", "","0",22, "上游压力-最小，数值≥0，单位MPa.A"),
    ("CT_VDSPRS", "DM_CONTROL", "调节阀下游压力(MPa.A)",    "CONTROL_VALVE_DOWNSTREAM_PRESS",     "DOUBLE", "8",  "2", "","0",23, "调节阀下游压力，数值≥0，单位MPa.A"),
    ("CT_VMAXDP", "DM_CONTROL", "阀关闭时最大压差(MPa)",    "CONTROL_VALVE_MAX_DIFF_PRESS",       "DOUBLE", "8",  "2", "","0",24, "阀关闭时最大压差，数值≥0，单位MPa"),
    ("CT_ORIFPL", "DM_CONTROL", "节流装置允许压损(kPa)",    "CONTROL_ORIFICE_ALLOWED_PRESS_LOSS", "DOUBLE", "8",  "2", "","0",25, "节流装置允许压损，数值≥0，单位kPa"),
    # 温度组
    ("CT_UTMAX",  "DM_CONTROL", "上游操作温度-最大(℃)",    "CONTROL_UPSTREAM_TEMP_MAX",          "DOUBLE", "8",  "2", "","0",26, "上游操作温度-最大，范围-200~1000，单位℃"),
    ("CT_UTNOR",  "DM_CONTROL", "上游操作温度-正常(℃)",    "CONTROL_UPSTREAM_TEMP_NORMAL",       "DOUBLE", "8",  "2", "","0",27, "上游操作温度-正常，范围-200~1000，单位℃"),
    ("CT_UTMIN",  "DM_CONTROL", "上游操作温度-最小(℃)",    "CONTROL_UPSTREAM_TEMP_MIN",          "DOUBLE", "8",  "2", "","0",28, "上游操作温度-最小，范围-200~1000，单位℃"),
    # 介质组
    ("CT_MDNAME", "DM_CONTROL", "介质名称",                 "CONTROL_MEDIA_NAME",                 "VARCHAR","100",None,"","1",29, "介质名称，非空，字符数≤100"),
    ("CT_MDPHASE","DM_CONTROL", "介质状态",                 "CONTROL_MEDIA_PHASE",                "VARCHAR","1",  None,"","1",30, "介质状态，L-液态/S-固态/G-气态/M-混合态"),
    ("CT_OPDENS", "DM_CONTROL", "操作密度(kg/m³)",          "CONTROL_OP_DENSITY",                 "DOUBLE", "8",  "2", "","0",31, "操作密度，数值≥0，单位kg/m³"),
    ("CT_STDDENS","DM_CONTROL", "标准密度(kg/Nm³)",         "CONTROL_STANDARD_DENSITY",           "DOUBLE", "8",  "2", "","0",32, "标准密度，数值≥0，单位kg/Nm³"),
    ("CT_AVGMW",  "DM_CONTROL", "平均分子量",               "CONTROL_AVERAGE_MOLECULAR_WEIGHT",   "DOUBLE", "8",  "2", "","0",33, "平均分子量，数值≥0"),
    ("CT_OPVISC", "DM_CONTROL", "操作状态动力粘度(mPa.s)",  "CONTROL_OP_VISCOSITY",               "DOUBLE", "8",  "2", "","0",34, "操作状态动力粘度，数值≥0，单位mPa.s"),
    ("CT_LIQSVP", "DM_CONTROL", "液体饱和蒸汽压(MPa.A)",    "CONTROL_LIQUID_SATURATED_VAPOR_PRESS","DOUBLE", "8",  "2", "","0",35, "液体饱和蒸汽压，数值≥0，单位MPa.A"),
    ("CT_CRITPR", "DM_CONTROL", "临界压力(MPa.A)",          "CONTROL_CRITICAL_PRESS",             "DOUBLE", "8",  "2", "","0",36, "临界压力，数值≥0，单位MPa.A"),
    ("CT_SPHTRT", "DM_CONTROL", "比热比(Cp/Cv)",            "CONTROL_SPECIFIC_HEAT_RATIO",        "DOUBLE", "8",  "2", "","0",37, "比热比，数值≥0"),
    ("CT_COMPZF", "DM_CONTROL", "压缩系数Z",                "CONTROL_COMPRESSIBILITY_FACTOR",     "DOUBLE", "8",  "2", "","0",38, "压缩系数Z，数值≥0"),
    ("CT_GASRH",  "DM_CONTROL", "气体相对湿度(%)",          "CONTROL_GAS_RELATIVE_HUMIDITY",      "DOUBLE", "8",  "2", "","0",39, "气体相对湿度，范围0~100，单位%"),
    ("CT_SVP",    "DM_CONTROL", "饱和蒸汽压(MPa.A)",        "CONTROL_SATURATED_VAPOR_PRESS",      "DOUBLE", "8",  "2", "","0",40, "饱和蒸汽压，数值≥0，单位MPa.A"),
    ("CT_SVTEMP", "DM_CONTROL", "饱和蒸汽温度(℃)",          "CONTROL_SATURATED_VAPOR_TEMP",       "DOUBLE", "8",  "2", "","0",41, "饱和蒸汽温度，范围-200~1000，单位℃"),
    ("CT_SVDENS", "DM_CONTROL", "饱和蒸汽密度(kg/m³)",      "CONTROL_SATURATED_VAPOR_DENSITY",    "DOUBLE", "8",  "2", "","0",42, "饱和蒸汽密度，数值≥0，单位kg/m³"),
    # 阀门组
    ("CT_VATIME", "DM_CONTROL", "阀动作时间(开/关)(s)",     "CONTROL_VALVE_ACTION_TIME",          "DOUBLE", "8",  "2", "","0",43, "阀动作时间(开/关)，数值≥0，单位s"),
    ("CT_VFAIL",  "DM_CONTROL", "气源故障阀动作",           "CONTROL_VALVE_FAIL_ACTION",          "VARCHAR","2",  None,"","0",44, "气源故障阀动作，FO-故障开/FC-故障关/FL-故障锁"),
    ("CT_VLEAK",  "DM_CONTROL", "阀泄漏量等级",             "CONTROL_VALVE_LEAKAGE_CLASS",        "VARCHAR","10", None,"","0",45, "阀泄漏量等级，字符数≤10"),
    # 测界面组
    ("CT_IUPLN",  "DM_CONTROL", "测界面用-上液体名称",     "CONTROL_INTERFACE_UPPER_LIQUID_NAME","VARCHAR","100",None,"","0",46, "测界面用-上液体名称，字符数≤100"),
    ("CT_IUPDS",  "DM_CONTROL", "测界面用-上液体密度",     "CONTROL_INTERFACE_UPPER_DENSITY",    "DOUBLE", "8",  "2", "","0",47, "测界面用-上液体密度，数值≥0，单位kg/m³"),
    ("CT_ILWLN",  "DM_CONTROL", "测界面用-下液体名称",     "CONTROL_INTERFACE_LOWER_LIQUID_NAME","VARCHAR","100",None,"","0",48, "测界面用-下液体名称，字符数≤100"),
    ("CT_ILWDS",  "DM_CONTROL", "测界面用-下液体密度",     "CONTROL_INTERFACE_LOWER_DENSITY",    "DOUBLE", "8",  "2", "","0",49, "测界面用-下液体密度，数值≥0，单位kg/m³"),
    # 报警组
    ("CT_ALARML", "DM_CONTROL", "报警设定-L",               "CONTROL_ALARM_L",                    "DOUBLE", "8",  "2", "","0",50, "报警设定-L，范围-200~1000"),
    ("CT_ALARMLL","DM_CONTROL", "报警设定-LL",              "CONTROL_ALARM_LL",                   "DOUBLE", "8",  "2", "","0",51, "报警设定-LL，范围-200~1000"),
]

# ══════════════════════════════════════════════════════════════════
# 执行导入
# ══════════════════════════════════════════════════════════════════

all_fields = vessel_fields + electrical_fields + explosion_fields + control_fields

def run():
    db = get_driver()
    now = DateUtils.now()

    # Step 1: 插入 4 个模板
    print("=" * 60)
    print("Step 1: 插入 4 个业务领域模板 ...")
    for (tid, name, code, parent, level, desc, onto_id) in templates:
        db.execute_sync(
            "INSERT OR IGNORE INTO ontol_domain_model "
            "(id, name, code, domain_parent_id, domain_level, domain_description, "
            " ontol_model_id, create_time, create_user, update_time, delete_flag, is_system) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,'1')",
            (tid, name, code, parent, level, desc, onto_id, now, "system", now, "0"),
        )
        print(f"  [OK] {name} ({code}) -- ontol_model_id={onto_id}")

    # Step 2: 插入所有字段到 ontol_domain_attr
    print(f"\nStep 2: 插入 {len(all_fields)} 个领域字段 ...")
    for (attr_id, domain_id, fname, fcode, dtype, dlen, ddig, defval, req, order, fdesc) in all_fields:
        db.execute_sync(
            "INSERT OR IGNORE INTO ontol_domain_attr "
            "(id, domain_model_id, name, code, attr_data_type, attr_length, attr_digit, "
            " attr_is_only, attr_cascade_colum, attr_data_source_flag, attr_data_source, "
            " attr_required, attr_default_value, attr_is_system, attr_order, attr_desc, "
            " create_user, create_time, delete_flag) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (attr_id, domain_id, fname, fcode, dtype, dlen, ddig or "",
             "0", None, None, None,
             req, defval or "", "1", order, fdesc,
             "system", now, "0"),
        )

    # 统计
    for code in ["VESSEL", "ELECTRICAL", "EXPLOSION_HAZARD", "CONTROL_SYSTEM"]:
        cnt = db.fetchall_sync(
            "SELECT COUNT(*) AS n FROM ontol_domain_attr WHERE domain_model_id IN "
            "(SELECT id FROM ontol_domain_model WHERE code=?) AND delete_flag='0'",
            (code,),
        )[0]["n"]
        print(f"  {code}: {cnt} 字段")

    print("\nDone! Import completed.")


if __name__ == "__main__":
    run()
