// ====================================================================
// 本体常量 — 全系统共享，3 个图页面共用（/ontology, /view-model, /sandbox-wargame）
// ⚠️ 修改此处影响三个页面，禁止各自内联定义
// ====================================================================

// 本体类型 → 图数据库 label 映射
var ONT_TYPE_LABEL_MAP = {
    'M_ENTITY': 'Entity', 'M_BEHAVIOR': 'Behavior', 'M_RULE': 'Rule',
    'M_SCENE': 'Scene', 'M_ACTOR': 'Actor', 'M_EXCEPTION': 'Exception',
    'M_QUALITY': 'Quality', 'M_EVENT': 'Event', 'M_TEMPLATE': 'Template',
    'M_ROOT': 'Entity', 'M_BASE_ONTOLOGY': 'Entity',
};

// 本体类型配色 — 以 ont_type 为唯一来源，禁止兜底，缺数据补数据
var LABEL_COLORS = {
    M_ENTITY:    '#f59e0b',
    M_BEHAVIOR:  '#3b82f6',
    M_RULE:      '#8b5cf6',
    M_SCENE:     '#10b981',
    M_ACTOR:     '#ef4444',
    M_EXCEPTION: '#f97316',
    M_QUALITY:   '#06b6d4',
    M_EVENT:     '#eab308',
    M_TEMPLATE:  '#6b7280',
};

// 本体类型中文名 — 启动时从 /api/v1/ontology-models 动态加载
var LABEL_NAMES = {};
