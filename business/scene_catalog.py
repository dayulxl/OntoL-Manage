"""场景实体目录业务域 — 「创建本体场景」第 1 步：从本体资产中选择实体。

层级映射（与产品确认口径一致）:
    域   = ontol_domain_model 顶级模板（domain_level=0）
    类   = 域下的子级模板（下级任意层级，展平为类）
    实体 = 该类对应的图实例（Memgraph 节点，template_id = 类的模板 ID）

数据分工:
    域/类 骨架 + 字段数 → business/ontology/template_service.build_model_tree（SQLite）
    每类实例数          → GraphMemory.count_base_nodes_by_template（Memgraph 聚合）
    实体清单            → GraphMemory.list_nodes(template_id=...)
    已选实体落库        → infrastructure/db/scene_repo（ontol_scene_node）
"""

from business.dynamic_constant.onto_color_const import getOntoTypeColor
from business.ontology.template_service import build_model_tree
from infrastructure.db import scene_repo

# 图节点的内部记账属性 — 统计「属性数」时排除，避免把副本/追溯字段算成业务属性
INTERNAL_PROP_KEYS: frozenset[str] = frozenset({
    "snowflake_id", "node_id", "copy_version", "copy_state", "source_id",
    "source_state", "template_id", "inference_state", "create_time", "update_time",
})

# 实体清单单次返回上限 — 超出部分由前端提示缩小检索范围（PRD F8 虚拟滚动的前置约束）
ENTITY_LIST_LIMIT: int = 500


def _is_scene_selectable_entity(ontol_model_id: str) -> bool:
    """场景实体目录只允许领域实体模板，特征本体和关系模板均不得进入。"""
    return (ontol_model_id or "").strip().upper() == "M_ENTITY"


def _flatten_classes(nodes: list[dict]) -> list[dict]:
    """把某一棵域树下的所有后代模板展平为「类」列表。

    参数:
        nodes: 域的 children（js-treeview 结构，含嵌套 children）。

    返回:
        展平后的模板节点列表（不含域自身）。
    """
    flattened: list[dict] = []
    # 逐层展开子节点 — 递归收集所有后代，兼容超过两层的领域树
    for node in nodes:
        flattened.append(node)
        flattened.extend(_flatten_classes(node.get("children") or []))
    return flattened


def _build_class(class_node: dict, instance_counts: dict) -> dict:
    """把一个业务领域模板组装为「类」条目。

    参数:
        class_node: build_model_tree 输出的模板节点（含 id/name/code/fieldCount/ontol_model_id）。
        instance_counts: {模板 ID: 原始图实例数}。

    返回:
        类条目 {id, name, code, color, ontol_model_id, field_count, instance_count}。
    """
    return {
        "id": class_node["id"],
        "name": class_node.get("name", ""),
        "code": class_node.get("code", ""),
        "color": getOntoTypeColor(class_node.get("ontol_model_id")),
        "ontol_model_id": class_node.get("ontol_model_id", ""),
        "field_count": int(class_node.get("fieldCount", 0)),
        "instance_count": int(instance_counts.get(class_node["id"], 0)),
    }


async def build_scene_catalog(graph) -> dict:
    """构建场景实体目录（域 → 类）+ 每类实例数。

    参数:
        graph: GraphMemory 实例（由路由层通过 Depends(get_graph) 注入）。

    返回:
        {
          ontology: {domain_count, class_count, instance_count},
          domains: [{id, name, code, instance_count,
                     classes: [{id, name, code, color, ontol_model_id,
                                field_count, instance_count}]}]
        }

    设计说明: 实体清单不在此接口返回，改由 list_class_entities 按类懒加载，
    避免一次性把上万实例塞进首屏（PRD 首屏 < 2s）。
    """
    # 领域模板树 — attr_mapping='01' 取业务领域模板，extra_cols 带出 ontol_model_id 用于配色
    model_tree = build_model_tree(
        table="ontol_domain_model",
        parent_col="domain_parent_id",
        desc_col="domain_description",
        attr_mapping="01",
        extra_cols="domain_level AS type_code, ontol_model_id",
    )
    # 每个模板的原始图实例数（{template_id: 节点数}）
    instance_counts = await graph.count_base_nodes_by_template()

    domains: list[dict] = []
    class_count = 0
    instance_total = 0
    # 仅领域实体模板进入场景目录；关系模板与特征类模板均不参与实体选择。
    for root in model_tree:
        if not _is_scene_selectable_entity(root.get("ontol_model_id", "")):
            continue
        classes: list[dict] = []
        # 域模板自身直接挂有图实例时，把它也列为一个类。
        # 本体图按领域模板逐个生成节点，level 0 模板同样有实例；
        # 只收后代模板会让这些节点在任何类目下都取不到（曾漏掉 8/29 个实体）。
        if int(instance_counts.get(root["id"], 0)) > 0:
            classes.append(_build_class(root, instance_counts))
        # 遍历该域下的所有后代模板，逐个组装为「类」
        for class_node in _flatten_classes(root.get("children") or []):
            if not _is_scene_selectable_entity(class_node.get("ontol_model_id", "")):
                continue
            classes.append(_build_class(class_node, instance_counts))
        # 域实例数 = 其下所有类（含域自身类目）的实例数之和
        domain_instances = sum(item["instance_count"] for item in classes)
        domains.append({
            "id": root["id"],
            "name": root.get("name", ""),
            "code": root.get("code", ""),
            "instance_count": domain_instances,
            "classes": classes,
        })
        class_count += len(classes)
        instance_total += domain_instances

    return {
        "ontology": {
            "domain_count": len(domains),
            "class_count": class_count,
            "instance_count": instance_total,
        },
        "domains": domains,
    }


async def list_class_entities(graph, class_id: str, keyword: str = "") -> dict:
    """列出某个类下的实体（图实例）清单。

    参数:
        graph: GraphMemory 实例。
        class_id: 类对应的业务领域模板 ID（即图节点的 template_id）。
        keyword: 实体名称模糊检索词，空串不过滤。

    返回:
        {class_id, total, returned, entities: [{id, name, attr_count, ont_type, desc}]}
    """
    if not (class_id or "").strip():
        raise ValueError("class_id 不能为空")

    # 该类实例总数 — 与清单可能不等（清单有返回上限），单独聚合保证计数准确
    instance_counts = await graph.count_base_nodes_by_template()
    class_total = int(instance_counts.get(class_id, 0))

    # 类下实例清单 — base_only 排除副本节点，keyword 走名称模糊匹配
    node_rows = await graph.list_nodes(
        limit=ENTITY_LIST_LIMIT,
        base_only=True,
        template_id=class_id,
        keyword=keyword.strip() or None,
    )

    entities: list[dict] = []
    # 遍历图节点 — 组装实体行数据（id 转字符串，避免前端 int53 精度丢失）
    for node in node_rows:
        props = node.get("properties") or {}
        business_keys = [key for key in props.keys() if key not in INTERNAL_PROP_KEYS]
        entities.append({
            "id": str(node.get("id") or props.get("snowflake_id") or ""),
            "name": props.get("name") or props.get("code") or "",
            "attr_count": len(business_keys),
            "ont_type": props.get("ont_type", ""),
            "desc": props.get("ontoL_description", ""),
        })

    return {
        "class_id": class_id,
        "total": class_total,
        "returned": len(entities),
        "entities": entities,
    }


async def resolve_entities(graph, entity_ids: list[str]) -> list[dict]:
    """按 graph 节点 ID 解析实体展示信息（第 2 步返回第 1 步时恢复已选清单用）。

    参数:
        graph: GraphMemory 实例。
        entity_ids: 图节点 snowflake_id 字符串列表。

    返回:
        [{id, name, ont_type, class_id}]，未命中的 ID 由调用方按「已失效」处理。
    """
    # 空集合直接返回 — 避免构造无意义的 IN 查询
    if not entity_ids:
        return []

    # snowflake_id 在图库中是 int64 — 全链路字符串转回 int 再查
    numeric_ids: list[int] = []
    for entity_id in entity_ids:
        try:
            numeric_ids.append(int(entity_id))
        except (TypeError, ValueError):
            raise ValueError(f"实体 ID 非法: {entity_id}")

    # 图访问走 GraphMemory 的公开能力，不在业务层内联 Cypher（规范 C1）
    return await graph.get_nodes_by_snowflake_ids(numeric_ids)


def get_scene_entities(scene_id: str) -> dict:
    """读取场景已选实体 ID 列表。

    参数:
        scene_id: 场景主键 ID。

    返回:
        {scene_id, entity_ids}
    """
    if not scene_repo.scene_exists(scene_id):
        raise ValueError("场景不存在或已删除")
    return {"scene_id": scene_id, "entity_ids": scene_repo.list_scene_entity_ids(scene_id)}


async def replace_scene_entities(scene_id: str, entity_ids: list[str], graph) -> dict:
    """原子替换场景已选实体集合。

    参数:
        scene_id: 场景主键 ID。
        entity_ids: 图节点 snowflake_id 字符串列表（自动去重、去空）。

    返回:
        {scene_id, entity_ids, count}
    """
    if not scene_repo.scene_exists(scene_id):
        raise ValueError("场景不存在或已删除")

    # 去重并剔除空值 — 保持前端传入顺序
    normalized_ids = list(dict.fromkeys(
        str(entity_id).strip() for entity_id in entity_ids if str(entity_id).strip()
    ))
    numeric_ids: list[int] = []
    for entity_id in normalized_ids:
        try:
            numeric_ids.append(int(entity_id))
        except (TypeError, ValueError):
            raise ValueError(f"实体 ID 非法: {entity_id}")

    graph_nodes = await graph.get_nodes_by_snowflake_ids(numeric_ids)
    nodes_by_id = {node["id"]: node for node in graph_nodes}
    from business.domain_model.domain_service import list_domains

    entity_domain_ids = {
        domain["id"] for domain in list_domains()
        if domain.get("ontol_model_id") == "M_ENTITY"
    }
    invalid_ids = [
        entity_id for entity_id in normalized_ids
        if entity_id not in nodes_by_id
        or nodes_by_id[entity_id].get("ont_type") != "M_ENTITY"
        or nodes_by_id[entity_id].get("copy_version")
        or nodes_by_id[entity_id].get("class_id") not in entity_domain_ids
    ]
    if invalid_ids:
        raise ValueError("场景只能选择已生成的原始业务实体")

    scene_repo.replace_scene_entity_ids(scene_id, normalized_ids)
    return {"scene_id": scene_id, "entity_ids": normalized_ids, "count": len(normalized_ids)}
