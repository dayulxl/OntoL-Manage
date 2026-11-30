"""
本体模板服务层
=============
本体模板页面的业务逻辑：模型树构建、继承字段查询、类型列表。

路由层只做参数解析 → 调用本层 → 格式化 HTTP 响应。
本层不操作 HTTP 对象（不抛 HTTPException，不读写 Request/Response）。
本层不写 SQL — 所有 SQL 通过 infrastructure/db/ontology_repo 执行。

═══════════════════════════════════════════════════════════════════
函数作用速查
═══════════════════════════════════════════════════════════════════

调用方: UI 配置页面 (/ontology-template /domain-model) — 不合并，各查各表
  · build_model_tree()                  → 左侧树
  · get_ontology_fields()               → /ontology-template 右侧详情，仅本体字段
  · get_ontology_field_codes()          → /ontology-template 批量code列表
  · get_domain_fields()                 → /domain-model  右侧详情，仅领域字段

调用方: 大模型管道 (/upload Step1+Step2) — 合并 ontol + domain 全量字段
  · get_merged_field_codes()            → 合并后仅返回code列表（FK主键关联）
  · resolve_domain_for_ont_type()       → 按ont_type匹配/创建领域模板
  · sync_domain_fields_from_extraction() → LLM提取新字段→写入领域表（排除ontol已有）

调用方: 大模型管道 (validation.py) — 合并字段模板
  · get_merged_fields()                 → 合并 ontol(继承链) + domain(级联) 全量字段，给LLM看
"""

from pathlib import Path

from common.contracts.domain_parent_relation import validate_domain_parent_relation_type
from config.settings import get_db_path
from infrastructure.db.ontology_repo import load_tree_models, load_attrs_by_mapping


# ═══════════════════════════════════════════════════════════════════════════
# 模型树构建 — UI配置页面
# ═══════════════════════════════════════════════════════════════════════════

# @作用: UI配置页面 (/ontology-template + /domain-model) 左侧树
# 不合并 ontol+domain，各页面只查自己表的字段
def build_model_tree(
    *,
    table: str,
    parent_col: str,
    desc_col: str,
    attr_mapping: str,
    extra_cols: str = "",
    default_expanded: bool = True,
    exclude_relations: bool = False,
) -> list[dict]:
    """通用模型树构建器 — 从指定表加载类型，输出 js-treeview 格式。

    参数:
        table: 模型表名 (ontol_model / ontol_domain_model)
        parent_col: 父级字段名 (ontol_parent_id / domain_parent_id)
        desc_col: 描述字段名 (ontol_model_desc / domain_description)
        attr_mapping: 字段映射类型 '00'=本体模板 / '01'=领域模板
        extra_cols: 额外 SELECT 列 (如 ontol_data_type AS type_code)
        default_expanded: 根节点是否默认展开（False=默认折叠，仅显示一级）

    影响范围:
        /ontology-template (attr_mapping='00')
        /domain-model (attr_mapping='01')

    SQL 执行在 infrastructure/db/ontology_repo，本函数做数据变换：
    list[model_row] + list[attr_row] → js-treeview 树结构
    """
    db_path = Path(get_db_path())
    if not db_path.exists():
        return []

    # 调 repo 取原始数据（SQL 在 infrastructure 层）
    models = load_tree_models(table, parent_col, desc_col, extra_cols, exclude_relations=exclude_relations)
    attrs = load_attrs_by_mapping(attr_mapping)

    if not models:
        return []

    # ↓ 以下全部是纯 Python 数据变换，不涉及 SQL
    # 按模型 ID 统计字段数（来自 attr_mapping 自身；load_attrs_by_mapping 统一输出 model_id 键）
    attr_counts: dict[str, int] = {}
    for a in attrs:
        mid = a["model_id"]
        attr_counts[mid] = attr_counts.get(mid, 0) + 1

    # 构建类型字典
    types: dict[str, dict] = {}
    for m in models:
        md = dict(m)
        types[md["id"]] = {
            "id": md["id"],
            "parent_id": md["parent_id"],
            "domain_parent_relation_type": validate_domain_parent_relation_type(
                md.get("domain_parent_relation_type")
            ) if table == "ontol_domain_model" else "",
            "name": md["name"],
            "code": md.get("code", ""),
            "type_code": md.get("type_code", md.get("domain_level", "")) or "",
            "desc": (md["desc"] or "").strip(),
            "synonym": (md.get("synonym") or "").strip(),
            "query_variant": (md.get("query_variant") or "").strip(),
            "field_count": attr_counts.get(md["id"], 0),
            "ontol_model_id": md.get("ontol_model_id", ""),
            "db_dynamic_source": (md.get("db_dynamic_source") or "").strip(),
        }

    # 递归构建树节点（纯数据变换）
    def build_node(type_id: str) -> dict:
        t = types[type_id]
        fc = t["field_count"]
        # 树节点显示名：优先中文名，无中文名时回退 code → id（避免 "code_中文名" 拼接丑陋）
        display_name = t["name"] or t["code"] or t["id"]
        node: dict = {
            "name": display_name,
            "id": t["id"],
            "parent_id": t.get("parent_id"),
            "code": t.get("code", ""),
            "typeCode": t["type_code"],
            "fieldCount": fc,
            "desc": t["desc"],
            "synonym": t.get("synonym", ""),
            "query_variant": t.get("query_variant", ""),
            "ontol_model_id": t.get("ontol_model_id", ""),
            "db_dynamic_source": t.get("db_dynamic_source", ""),
            "domain_parent_relation_type": t.get("domain_parent_relation_type", ""),
            "children": [],
        }
        child_ids = sorted(
            [cid for cid, ct in types.items()
             if ct.get("parent_id") == type_id and cid != type_id],
            key=lambda x: types[x]["name"]
        )
        for cid in child_ids:
            node["children"].append(build_node(cid))
        if not node["children"]:
            node.pop("children")
        return node

    # 收集根节点
    roots: list[dict] = []
    for tid, t in types.items():
        parent_id = t.get("parent_id")
        if not parent_id or parent_id not in types or parent_id == tid:
            node = build_node(tid)
            node["expanded"] = default_expanded
            roots.append(node)

    return roots


# ═══════════════════════════════════════════════════════════════════════════
# 本体继承字段查询 — UI配置页面 (/ontology-template)
# ═══════════════════════════════════════════════════════════════════════════

# @作用: /ontology-template 右侧详情，仅查 ontol_model(attr_mapping='00') 字段，不合并 domain
def get_ontology_fields(model_id: str) -> dict:
    """获取指定本体模型的完整字段列表（含继承链 M_ROOT → ... → 当前模型）。

    子类型字段覆盖父类型同名字段，返回以 code 为键的字段列表。
    父类型字段在前，当前模型字段在后。

    Returns:
        {model_id, model_name, type_code, field_count, fields}

    Raises:
        ValueError: 模型不存在
    """
    from business.ontology import load_ontology_types, get_inherited_fields

    # UI 详情页需实时数据，绕过缓存直读 DB
    types = load_ontology_types(force_refresh=True)
    if model_id not in types:
        raise ValueError(f"本体模型不存在: {model_id}")

    fields = get_inherited_fields(model_id)
    # 按 source 排序：父类型字段在前，当前模型的字段在后
    sorted_fields = sorted(
        fields.values(),
        key=lambda f: (
            f.get("source_model", "") == model_id,  # 当前模型的排后面
            f.get("order", 0),
            f.get("code", ""),
        )
    )
    return {
        "model_id": model_id,
        "model_name": types[model_id]["name"],
        "type_code": types[model_id]["type_code"],
        "field_count": len(sorted_fields),
        "fields": sorted_fields,
    }


# @作用: /ontology-template 批量加载多模型的继承字段 code 列表，仅本体链，不合并
def get_ontology_field_codes(model_ids: list[str]) -> list[dict]:
    """[FEAT] 批量获取多个本体模型的继承字段 code 列表。

    对每个 model_id，沿 ontol_parent_id 链上溯 M_ROOT，收集所有继承字段
    （子类覆盖父类同 code 字段），返回按继承链排序的字段 code 数组。

    Args:
        model_ids: 本体模型 ID 列表，如 ["M_ENTITY", "M_BEHAVIOR"]

    Returns:
        [{"M_ENTITY": ["code1", "code2", ...]}, {"M_BEHAVIOR": ["code1", ...]}]
        不存在的 model_id 对应空数组 []

    影响范围:
        /ontology-template — 前端批量加载多模型的继承字段
    """
    from business.ontology import load_ontology_types, get_inherited_fields

    types = load_ontology_types()
    result: list[dict] = []

    for mid in model_ids:
        if mid not in types:
            result.append({mid: []})
            continue

        fields = get_inherited_fields(mid)
        # 按 source 排序：父类型字段在前，当前模型字段在后
        sorted_codes = [
            f["code"]
            for f in sorted(
                fields.values(),
                key=lambda f: (
                    f.get("source_model", "") == mid,
                    f.get("order", 0),
                    f.get("code", ""),
                )
            )
        ]
        result.append({mid: sorted_codes})

    return result


# ═══════════════════════════════════════════════════════════════════════════
# 类型扁平列表 — UI配置页面
# ═══════════════════════════════════════════════════════════════════════════

# @作用: UI下拉框选项，含每个类型的继承字段数
def get_types_flat() -> list[dict]:
    """获取所有本体类型扁平列表（供下拉框使用），含继承字段数。"""
    from business.ontology import load_ontology_types, get_inherited_fields

    types = load_ontology_types()
    result: list[dict] = []
    for tid, t in types.items():
        inherited = get_inherited_fields(tid)
        result.append({
            "id": tid,
            "name": t["name"],
            "type_code": t["type_code"],
            "parent_id": t["parent_id"],
            "desc": t.get("desc", ""),
            "field_count": len(inherited),
        })
    return result


# ═══════════════════════════════════════════════════════════════════════════
# 领域继承字段查询 — UI配置页面 (/domain-model)
# ═══════════════════════════════════════════════════════════════════════════

# @作用: /domain-model 右侧详情，仅查 ontol_domain_attr 字段，不合并 ontol
def get_domain_fields(domain_id: str) -> dict:
    """获取指定业务领域模板的字段列表（仅含业务领域自身字段，沿 domain_parent_id 上溯）。

    不合并 ontol_model 字段——详情展示只显示业务领域独有的字段，
    ontol_model(attr_mapping='00') 的语义标准字段在 /ontology-template 页面管理。

    下级字段覆盖上级同 code 字段。父级字段在前，当前模型字段在后。

    Returns:
        {model_id, model_name, level, field_count, fields}

    Raises:
        ValueError: 模型不存在
    """
    from business.ontology import (
        load_domain_types, get_domain_inherited_fields, get_inherited_fields,
    )

    # UI 详情页需实时数据，绕过缓存直读 DB
    domain_types = load_domain_types(force_refresh=True)
    if domain_id not in domain_types:
        raise ValueError(f"领域模型不存在: {domain_id}")

    dt = domain_types[domain_id]
    # 预设字段由关联本体模板实时继承（M_ROOT -> M_ENTITY -> 当前实体）。
    # 领域字段仅作为当前实体的覆盖值或业务扩展，避免把模板字段复制进每个资产。
    fields = {
        code: {**field, "is_system": "1" if code.startswith("ontoL_") else "0"}
        for code, field in get_inherited_fields(dt.get("ontol_model_id") or "M_ENTITY").items()
    }
    for code, field in get_domain_inherited_fields(domain_id).items():
        if code in fields:
            fields[code]["default"] = field.get("default", fields[code].get("default", ""))
            fields[code]["override_id"] = field.get("id", "")
        else:
            fields[code] = field
    if "ontoL_db_dynamic_source" in fields:
        fields["ontoL_db_dynamic_source"]["default"] = dt.get("db_dynamic_source") or ""

    sorted_fields = sorted(
        fields.values(),
        key=lambda f: (
            f.get("source_model", "") == domain_id,
            f.get("order", 0),
            f.get("code", ""),
        )
    )
    return {
        "model_id": domain_id,
        "model_name": dt["name"],
        "level": dt["level"],
        "field_count": len(sorted_fields),
        "fields": sorted_fields,
    }


# @作用: 特征本体模板继承字段查询（沿 feature_parent_id 上溯），仅查 ontol_feature_attr 字段
def get_feature_fields(feature_id: str) -> dict:
    """获取指定特征本体模板的字段列表（仅含特征本体自身字段，沿 feature_parent_id 上溯）。

    下级字段覆盖上级同 code 字段。

    Returns:
        {model_id, model_name, level, field_count, fields}

    Raises:
        ValueError: 模型不存在
    """
    from business.ontology import load_feature_types, get_feature_inherited_fields

    feature_types = load_feature_types()
    if feature_id not in feature_types:
        raise ValueError(f"特征本体模型不存在: {feature_id}")

    at = feature_types[feature_id]
    fields = get_feature_inherited_fields(feature_id)

    sorted_fields = sorted(
        fields.values(),
        key=lambda f: (
            0 if f.get("source_model", "") == feature_id else 1,
            f.get("order", 0),
            f.get("code", ""),
        ),
    )

    return {
        "id": feature_id,
        "name": at["name"],
        "model_id": feature_id,
        "model_name": at["name"],
        "level": at["level"],
        "field_count": len(sorted_fields),
        "fields": sorted_fields,
    }


# @作用: /domain-model 批量加载领域字段 code，合并 ontol_model 级联字段（FK→本体继承链）
def get_merged_field_codes(domain_ids: list[str]) -> list[dict]:
    """[FEAT] 批量获取多个业务实例模板的继承字段 code 列表。

    对每个 domain_id，沿 domain_parent_id 链上溯到根，逐级收集领域模板自身字段
    （ontol_domain_attr 专用表）。不合并 ontol_model 字段——二者独立互补。

    合并规则：从根到叶逐级叠加，下级同 code 覆盖上级（child wins）。

    Args:
        domain_ids: 业务实例模板 ID 列表

    Returns:
        [{"DM_ENTITY": ["code1", "code2", ...]}, {"DM_RULE": ["code1", ...]}]
        不存在的 domain_id 对应空数组 []

    Raises:
        ValueError: 某 domain_id 不在 ontol_domain_model 中

    影响范围:
        /domain-model — 前端批量加载多领域模型的级联继承字段
    """
    from business.ontology import load_domain_types

    domain_types = load_domain_types()
    result: list[dict] = []

    for did in domain_ids:
        if did not in domain_types:
            result.append({did: []})
            continue

        # ── 1. 收集 domain_parent_id 链（从当前节点→根）──
        chain: list[str] = []
        current: str | None = did
        visited: set[str] = set()
        while current and current in domain_types and current not in visited:
            chain.append(current)
            visited.add(current)
            current_type = domain_types[current]
            current = (
                current_type.get("parent_id")
                if current_type.get("parent_relation_type") == "R_SUBCLASS_OF"
                else None
            )

        # ── 2. 从根到叶逐级合并字段（根先入，叶后覆盖）──
        all_fields: dict[str, dict] = {}

        for dmid in reversed(chain):
            dt = domain_types[dmid]
            source_name = dt.get("name", "")

            # domain 自身字段（ontol_domain_attr 专用表），不合并 ontol_model 字段
            for f in dt.get("fields", []):
                code = f.get("code", "")
                if code:
                    all_fields[code] = {**f, "source_model": dmid, "source_name": source_name}

        # ── 3. 排序 + 提取 code ──
        sorted_codes = [
            f["code"]
            for f in sorted(
                all_fields.values(),
                key=lambda f: (
                    f.get("source_model", "") == did,  # 当前模型的排后面
                    f.get("order", 0),
                    f.get("code", ""),
                )
            )
        ]
        result.append({did: sorted_codes})

    return result


# @作用: 大模型管道 (/upload Step1) — 按LLM产出ont_type匹配/创建领域模板
def resolve_domain_for_ont_type(ont_type: str, domain_type: str = "", domain_code: str = "") -> str:
    """[FEAT] 按 domain_code/domain_type 匹配或创建业务实例模板。

    定位：
      - ontol_model       = 系统本体标准语言（固定，M_ENTITY/实体...），定义字段骨架
      - ontol_domain_model = 业务实例模板（火力发电厂、变电站...），独立的分类体系
      - Memgraph           = 具体业务实例数据，按模板填充属性值

    ontol_domain_model 与 ontol_model 无直接关联，不通过 ontol_model_id 绑定。

    匹配策略（按优先级）：
    1. domain_code 非空 → 精确匹配 ontol_domain_model.code
    2. domain_type 非空 → 精确匹配 ontol_domain_model.code
    3. 同义词模糊匹配 ontol_domain_model.domain_synonym
    4. 均未命中 → 自动创建 domain 记录（code=domain_code, name=domain_type）

    Args:
        ont_type: LLM 分类出的本体类型 code（如 "M_ENTITY"），仅用于校验类型存在
        domain_type: LLM 产出的业务分类名（如 "火力发电厂"）
        domain_code: LLM 产出的业务编码（如 "GB/T_4754-4411"）

    Returns:
        ontol_domain_model 的 id
    """
    from infrastructure.db.ontology_repo import (
        find_domain_by_code, search_domain_by_synonym,
        append_domain_synonym, insert_domain_model,
    )
    from business.ontology import clear_domain_cache

    # 1. domain_code（国标/行业标准编码）精确匹配 — 优先级最高
    if domain_code:
        existing = find_domain_by_code(domain_code)
        if existing:
            return existing["id"]

    # 2. domain_type 精确匹配
    if domain_type:
        existing = find_domain_by_code(domain_type)
        if existing:
            return existing["id"]

    # 3. 同义词模糊匹配
    synonym_match = search_domain_by_synonym(domain_type or ont_type)
    if synonym_match:
        append_domain_synonym(synonym_match["id"], domain_type or ont_type)
        return synonym_match["id"]

    # 4. 自动创建 domain 记录
    final_code = domain_code if domain_code else (domain_type if domain_type else ont_type)
    final_name = domain_type if domain_type else (domain_code if domain_code else ont_type)
    data = {
        "name": final_name,
        "code": final_code,
        "domain_parent_relation_type": "R_SUBCLASS_OF",
        "domain_level": 0,
        "domain_description": f"自动创建: {final_name}（业务实例模板）",
        "domain_synonym": ont_type,
    }
    new_id = insert_domain_model(data)

    # 5. 清除 domain 缓存
    clear_domain_cache()

    return new_id


# ═══════════════════════════════════════════════════════════════════════════
# LLM 自动字段同步 — 大模型管道 (/upload Step1)
# ═══════════════════════════════════════════════════════════════════════════
#
# 安全边界原则（强制）：
#   允许 LLM 修改：
#     - ontol_domain_model         业务领域节点模板
#     - ontol_domain_attr          领域字段（attr_is_system='0'）
#   禁止 LLM 修改：
#     - ontol_model                本体模板表
#     - ontol_model_attr           本体字段（attr_mapping='00'）
#     - attr_is_system='1'         系统预设字段（任何表）
#     - ontol_model 及 ontol_domain_model 中的 is_system='1' 记录
# ==========================================================================

# @作用: 大模型管道 (/upload Step1) — LLM提取新字段后同步到领域表，排除ontol已有字段不重复插入
def sync_domain_fields_from_extraction(domain_id: str, entities: list[dict]) -> int:
    """[FEAT] LLM 提取字段后，将新字段自动同步到业务领域模板。

    只操作 ontol_domain_attr 专用表（attr_is_system='0'），
    不触碰 ontol_model 和 ontol_model_attr 的本体字段。

    对比 LLM 提取出的实体 properties key → domain 已有字段 code，
    新字段自动插入 ontol_domain_attr。

    Args:
        domain_id: ontol_domain_model 的 id
        entities: LLM 提取后的实体列表 [{"properties": {"code": "val", ...}}, ...]

    Returns:
        新增字段数量

    影响范围:
        /upload Step1 — LLM 自动扩展业务领域字段模板
    """
    from infrastructure.db.ontology_repo import list_domain_attr_codes, batch_insert_attrs
    from business.ontology import clear_domain_cache

    # 1. 收集 LLM 提取出的所有字段 code（去重）
    extracted_codes: set[str] = set()
    for ent in entities:
        props = ent.get("properties") or {}
        for code in props:
            if code and isinstance(code, str) and props[code] and not code.startswith("ontoL_"):
                extracted_codes.add(code)

    if not extracted_codes:
        return 0

    # 2. 查 domain 已有字段 code（ontol_domain_attr 专用表）
    existing_codes = list_domain_attr_codes(domain_id)

    # 3. 取差集：LLM提取 - domain已有 = 真正的业务新字段
    new_codes = {
        code for code in extracted_codes - existing_codes
        if "ontoL_" + code not in existing_codes
    }
    if not new_codes:
        return 0

    # 4. 构造 attr 记录并批量插入 ontol_domain_attr（attr_is_system='0'）
    new_attrs = [
        {"code": code, "name": code, "data_type": "VARCHAR",
         "required": "0", "desc": f"自动提取自 LLM 解析"}
        for code in sorted(new_codes)
    ]
    count = batch_insert_attrs(new_attrs, domain_id, attr_mapping="01")

    # 5. 清除缓存
    clear_domain_cache()

    return count
