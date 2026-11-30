"""
业务 API 层 — 外部调用唯一入口
=============================
其他模块/子系统调用业务功能的唯一入口。**禁止跨过本层直接 import domain 内部模块。**

约束:
    from business.api import submit_audit   # ✅ 唯一合法入口
    from business.audit import ...          # ❌ 绕过 API 层，禁止

本层不写业务逻辑，只做:
    - re-export（透传 domain 模块的对外函数）
    - 数据转换（外部格式 ↔ 内部格式）
    - 路由分发（一个入口 → 多个 domain）
"""
from business.audit.audit_service import (  # noqa: F401
    submit_audit,
    record_audit_result,
    query_by_node,
    query_by_batch,
    AuditLogCreate,
    AuditLogResult,
    AuditLogUpdate,
)

# ── 上传/导入四步骤 — Agentic本体构建管线 (auto_import/) ──
# Step 1: 本体要素识别与分类（两次 LLM 调用）
from business.upload.auto_import.step1_classify import classify_ontology_elements  # noqa: F401
# Step 2: 级联链关联 + 异常链接 + 边属性填充 + 图查重
from business.upload.auto_import.step2_template import build_templates_and_check_graph  # noqa: F401
# Step 3: 属性填写
from business.upload.auto_import.step3_attributes import fill_entity_attributes  # noqa: F401
# Step 4: 审查 + 导入 + 审计
from business.upload.auto_import.step4_review import review_import_and_audit  # noqa: F401
# 统一管线编排器
from business.upload.auto_import.pipeline import (  # noqa: F401
    agentic_import_pipeline,
    agentic_import_pipeline_sse,
)

# ── 任务管理 ──
from business.dataPipeline.pipelineService import (  # noqa: F401
    create_task,
    get_task_list,
    get_task_by_id,
    update_task_sort_order,
    update_task,
    delete_task,
)
