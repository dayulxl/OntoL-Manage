"""
项目管理系统业务数据 → 图数据库（Memgraph）生成脚本
==================================================
把「项目/合同/付款/审批/注意事项/风险/制度/外部数据源」8 个业务类型
作为图节点 + 关系边写入 Memgraph（业务数据，非本体模板）。

节点属性：name/code/ont_type + 各业务字段（空值占位，待填）
关系映射（对象属性 → R_* 边类型）：
    hasContract        项目 --R_CONTAINS--> 合同
    hasPayment         合同 --R_CONTAINS--> 付款记录
    hasApproval        合同/项目 --R_GOVERNS--> 审批记录
    hasPrecaution      审批记录 --R_RAISES--> 注意事项
    requiresVerification 注意事项 --R_GOVERNS--> 审批记录
    identifiedBy       风险事件 --R_VERIFIED_BY--> 制度规范/外部数据源
    appliesTo          制度规范 --R_GOVERNS--> 项目/合同
"""
import asyncio

from business.upload.import_service import import_entities_to_graph

# 8 个业务类型节点：name, ont_type, properties(含 code + 字段空值)
ENTITIES = [
    {"name": "项目", "ont_type": "M_ENTITY", "properties": {
        "code": "PROJECT",
        "project_name": "", "project_code": "",
        "project_status": "", "project_owner": "",
    }},
    {"name": "合同", "ont_type": "M_ENTITY", "properties": {
        "code": "CONTRACT",
        "contract_no": "", "contract_amount": 0,
        "sign_date": "", "fulfillment_status": "",
    }},
    {"name": "付款记录", "ont_type": "M_BEHAVIOR", "properties": {
        "code": "PAYMENT_RECORD",
        "payment_amount": 0, "payment_date": "",
        "payment_node": "", "invoice_info": "", "is_verified": "",
    }},
    {"name": "审批记录", "ont_type": "M_BEHAVIOR", "properties": {
        "code": "APPROVAL_RECORD",
        "approver_role": "", "approval_time": "",
        "approval_opinion": "", "attention_notes": "",
    }},
    {"name": "注意事项", "ont_type": "M_QUALITY", "properties": {
        "code": "PRECAUTION",
        "precaution_content": "", "proposer": "",
        "is_implemented": "", "implementation_proof": "",
    }},
    {"name": "风险事件", "ont_type": "M_EXCEPTION", "properties": {
        "code": "RISK_EVENT",
        "risk_type": "", "risk_level": "",
        "trigger_condition": "", "impact_scope": "",
    }},
    {"name": "制度规范", "ont_type": "M_RULE", "properties": {
        "code": "REGULATION",
        "regulation_name": "", "applicable_scope": "", "regulation_clauses": "",
    }},
]

# 关系边（对象属性 → R_* 类型），subj/obj 用节点 name
RELATIONSHIPS = [
    # hasContract：项目 -> 合同
    {"start_node_id": "项目", "type": "R_CONTAINS", "end_node_id": "合同", "properties": {"description": "项目包含合同"}},
    # hasPayment：合同 -> 付款记录
    {"start_node_id": "合同", "type": "R_CONTAINS", "end_node_id": "付款记录", "properties": {"description": "合同关联付款"}},
    # hasApproval：合同 -> 审批记录 / 项目 -> 审批记录
    {"start_node_id": "合同", "type": "R_GOVERNS", "end_node_id": "审批记录", "properties": {"description": "合同变更需审批"}},
    {"start_node_id": "项目", "type": "R_GOVERNS", "end_node_id": "审批记录", "properties": {"description": "项目变更需审批"}},
    # hasPrecaution：审批记录 -> 注意事项
    {"start_node_id": "审批记录", "type": "R_RAISES", "end_node_id": "注意事项", "properties": {"description": "审批提出注意事项"}},
    # requiresVerification：注意事项 -> 审批记录（后续审批验证）
    {"start_node_id": "注意事项", "type": "R_GOVERNS", "end_node_id": "审批记录", "properties": {"description": "后续审批需验证注意事项落实"}},
    # identifiedBy：风险事件 -> 制度规范 / 外部数据源
    {"start_node_id": "风险事件", "type": "R_VERIFIED_BY", "end_node_id": "制度规范", "properties": {"description": "风险识别依据制度"}},
    {"start_node_id": "风险事件", "type": "R_VERIFIED_BY", "end_node_id": "外部数据源", "properties": {"description": "风险识别依据外部数据源"}},
    # appliesTo：制度规范 -> 项目 / 合同
    {"start_node_id": "制度规范", "type": "R_GOVERNS", "end_node_id": "项目", "properties": {"description": "制度适用于项目"}},
    {"start_node_id": "制度规范", "type": "R_GOVERNS", "end_node_id": "合同", "properties": {"description": "制度适用于合同"}},
]


async def main():
    # 初始化图数据库驱动（独立脚本需手动建连接）
    from config.settings import get_settings
    from infrastructure.graph.neo4j import create_driver
    s = get_settings()
    await create_driver(uri=s.neo4j_uri, user=s.neo4j_user, password=s.neo4j_password or "")
    result = await import_entities_to_graph(
        entities=ENTITIES,
        relationships=RELATIONSHIPS,
        filename="project_management_ontology",
    )
    print("导入结果:", result)


if __name__ == "__main__":
    asyncio.run(main())
