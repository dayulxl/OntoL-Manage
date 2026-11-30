"""
共享工具 — 本体/关系类型定义 & 提示词格式化函数
=============================================
被各步骤提示词模块共用，不放业务逻辑。
"""


def fmt_field(f: dict) -> str:
    """格式化一个字段为提示词中的一行。"""
    req = "必填" if f.get("required", "0") == "1" else "可选"
    default = f"，默认值={f.get('default')}" if f.get("default") else ""
    return (
        f"  - {f.get('code','')} ({f.get('name','')}): "
        f"{req}, {f.get('data_type','VARCHAR')}, "
        f"长度={f.get('length','—')}{default} — {f.get('desc','')}"
    )


# ═══════════════════════════════════════════════════════════════
# 本体类型定义（10 种 M_* — 实体分类用）
# ═══════════════════════════════════════════════════════════════

ENTITY_ONTOLOGY_TYPES = [
    {"code": "M_ROOT",     "name": "基本本体", "desc": "文档的元数据信息（如标题、版本号、作者、适用范围），所有内容的根节点"},
    {"code": "M_ENTITY",   "name": "实体",     "desc": "文档中提到的具体名词对象（如：用户、订单、API接口、数据库表、硬件设备）"},
    {"code": "M_ACTOR",    "name": "行为主体", "desc": "执行动作的角色（如：管理员、前端服务、第三方网关、审核员）"},
    {"code": "M_EVENT",    "name": "事件",     "desc": "触发流程的关键节点或状态变更（如：提交申请、支付成功、系统报警、登录失败）"},
    {"code": "M_SCENE",    "name": "场景",     "desc": "业务发生的上下文环境（如：高并发促销场景、弱网环境、后台管理端、移动端首页）"},
    {"code": "M_BEHAVIOR", "name": "行为",     "desc": "具体的动作描述或操作步骤（如：点击按钮、调用接口、校验参数、写入日志）"},
    {"code": "M_RULE",     "name": "规则",     "desc": "必须遵守的逻辑判断或约束条件（如：IF-THEN逻辑、权限控制、必填项校验、计算公式）"},
    {"code": "M_RULER",    "name": "规则主体",  "desc": "推理规则的组织与分类主体，用于关联和归类推理规则"},
    {"code": "M_EXCEPTION","name": "异常补偿", "desc": "错误处理机制、兜底策略或回滚流程（如：超时重试、降级方案、退款流程、报错提示）"},
    {"code": "M_TEMPLATE", "name": "模板",     "desc": "标准化的格式、报文结构或UI布局（如：JSON响应体结构、邮件通知模板、表单样式）"},
    {"code": "M_QUALITY",  "name": "质量约束", "desc": "非功能性需求或SLA指标（如：响应时间<200ms、可用性99.9%、数据一致性要求）"},
]

# ═══════════════════════════════════════════════════════════════
# 关系类型定义（12 种 R_* — 关系提取用）
# ═══════════════════════════════════════════════════════════════

RELATION_ONTOLOGY_TYPES = [
    {"code": "R_ROOT",          "name": "基本关系-边", "desc": "所有关系的元数据或根节点，用于记录关系的来源、置信度或创建时间"},
    {"code": "R_PRODUCES",      "name": "产生",        "desc": "因果关系中的产出。如：[行为]R_PRODUCES[事件]，[系统]R_PRODUCES[日志]"},
    {"code": "R_DEPENDS_ON",    "name": "依赖",        "desc": "前置条件或资源需求。如：[服务A]R_DEPENDS_ON[服务B]，[任务]R_DEPENDS_ON[数据源]"},
    {"code": "R_CONTAINS",      "name": "包含/归属",    "desc": "层级结构或组成关系。如：[场景]R_CONTAINS[步骤]，[模块]R_CONTAINS[功能点]"},
    {"code": "R_INSTANTIATES",  "name": "实例化/套用",  "desc": "抽象到具体的映射。如：[模板]R_INSTANTIATES[具体报文]，[规则]R_INSTANTIATES[校验逻辑]"},
    {"code": "R_SUBCLASS_OF",   "name": "父子/继承",    "desc": "子类指向父类，继承父类全部属性，同名属性子类覆盖。如：[不锈钢容器]R_SUBCLASS_OF[容器]"},
    {"code": "R_SUPERCLASS_OF", "name": "超类/派生",    "desc": "父类指向子类，表示超类派生出多个子类的方向，R_SUBCLASS_OF 的逆关系。如：[容器]R_SUPERCLASS_OF[不锈钢容器]"},
    {"code": "R_RAISES",        "name": "引发/抛出",    "desc": "异常或特定信号的触发。如：[代码块]R_RAISES[异常类型]，[操作]R_RAISES[警报]"},
    {"code": "R_GENERATES",     "name": "生成",        "desc": "内容的创建或派生。如：[输入数据]R_GENERATES[报表]，[API]R_GENERATES[Token]"},
    {"code": "R_GOVERNS",       "name": "约束/管辖",    "desc": "规则对实体的限制作用。如：[质量约束]R_GOVERNS[接口响应]，[规则]R_GOVERNS[用户行为]"},
    {"code": "R_TRIGGERS",      "name": "触发/流转",    "desc": "流程的推进或状态机的跳转。如：[事件A]R_TRIGGERS[行为B]，[条件满足]R_TRIGGERS[流程分支]"},
    {"code": "R_CALLS",         "name": "调用",        "desc": "程序或服务间的交互。如：[前端页面]R_CALLS[后端接口]，[微服务A]R_CALLS[微服务B]"},
    {"code": "R_VERIFIED_BY",   "name": "验证/差距分析","desc": "合规性检查或测试关系。如：[功能实现]R_VERIFIED_BY[测试用例]，[实际指标]R_VERIFIED_BY[质量标准]"},
]


def fmt_ontology_types(types: list[dict]) -> str:
    """格式化本体/关系类型列表为提示词中的编号列表。"""
    lines = []
    for i, t in enumerate(types, 1):
        lines.append(f"{i}. **{t['code']}_{t['name']}**: {t['desc']}")
    return "\n".join(lines)
