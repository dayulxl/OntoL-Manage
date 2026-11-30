// ====================================================================
// wargame_api.js — Layer 1: 基础设施
// 职责：API 封装 / 本体类型缓存 / 数据格式转换 / 颜色图例
// 被依赖：所有上层文件
// ====================================================================

// ── 常量 ──
const API = '/api/v1/ontology';
const API_MODELS = '/api/v1/ontology-models';
const API_SCHEMA = '/api/v1/ontology/schema';
const COPE_API = '/api/v1/situation-cope-versions';
const COPE_INFER_API = '/api/v1/cope-versions';  // 推理机共享原版 API

// ── 缓存（var 确保跨脚本共享）──
var _ontTypesCache = null;
var _rTypesCache = null;

// ═══ API 函数 ═══

/** 拉取全量 M_* 本体类型列表，带内存缓存 */
async function fetchOntTypes() {
    if (_ontTypesCache) return _ontTypesCache;
    var r = await fetch(API_MODELS + '/types/flat');
    if (!r.ok) throw new Error(await r.text());
    _ontTypesCache = await r.json();
    return _ontTypesCache;
}

/** 从本体类型中筛选 R_* 关系类型（parent_id=R_ROOT），供边类型下拉使用 */
async function fetchRTypes() {
    if (_rTypesCache) return _rTypesCache;
    var types = await fetchOntTypes();
    _rTypesCache = types.filter(function(t) {
        return (t.code || t.id || '').startsWith('R_') && t.parent_id === 'R_ROOT';
    }).map(function(t) { return { code: t.code || t.id, name: t.name, desc: t.desc }; });
    return _rTypesCache;
}

/** 拉取指定模型的继承字段列表（沿 ontol_parent_id 上溯合并） */
async function fetchInheritedFields(modelId) {
    var r = await fetch(API_MODELS + '/' + encodeURIComponent(modelId) + '/inherited-fields');
    if (!r.ok) throw new Error(await r.text());
    return (await r.json()).fields || [];
}

/** 封装 fetch — 统一日志、错误处理、JSON 解析 */
async function api(path, opts) {
    const url = API + path;
    const method = opts?.method || 'GET';
    const body = opts?.body;
    console.groupCollapsed(`%c📡 API ${method} %c${path}`,
        'color:#f59e0b;font-weight:bold', 'color:#9ca18c');
    console.log('URL:', url);
    if (body) { try { console.log('Body:', JSON.parse(body)); } catch (_) { console.log('Body:', body); } }
    const start = performance.now();
    const r = await fetch(url, opts);
    const elapsed = (performance.now() - start).toFixed(1);
    if (!r.ok) {
        const t = await r.text();
        console.error(`%c❌ ${r.status} %c(${elapsed}ms)`,
            'color:#ef4444;font-weight:bold', 'color:#9ca18c');
        console.error('Response:', t);
        console.groupEnd();
        throw new Error(t);
    }
    const json = await r.json();
    console.log(`%c✅ ${r.status} %c(${elapsed}ms)`,
        'color:#10b981;font-weight:bold', 'color:#9ca18c');
    console.log('Response:', json);
    console.groupEnd();
    return json;
}

// ═══ 数据加载 ═══

/** 并行拉取节点 + Schema + 边，返回 {nodes, schema, edges} */
async function loadData(ontType) {
    // 副本模式 → 查副本图数据；非副本 → 查原始数据（base_only）
    if (typeof copeModeId !== 'undefined' && copeModeId) {
        var copeResp = await fetch(COPE_API + '/' + encodeURIComponent(copeModeId) + '/graph');
        if (!copeResp.ok) throw new Error(await copeResp.text());
        var copeRaw = await copeResp.json();
        var nodes = copeRaw.nodes || [];
        var edgeData = copeRaw.edges || [];
        document.getElementById('nodeCount').textContent = '实体: ' + nodes.length + ' | 关系: ' + edgeData.length;
        loadOntologyTypes();
        return { nodes, schema: { labels: [], relationship_types: [], node_count: nodes.length, edge_count: edgeData.length }, edges: edgeData };
    }
    // 构建 URL，支持 ont_type 过滤
    // /sandbox-wargame 只查原始数据
    var nodesUrl = '/nodes?limit=500&base_only=true';
    if (ontType) nodesUrl += '&ont_type=' + encodeURIComponent(ontType);
    var [nodes, schema, edgeData] = await Promise.all([
        api(nodesUrl),
        api('/schema').catch(() => ({ labels:[], relationship_types:[], node_count:0, edge_count:0 })),
        api('/edges?limit=2000&base_only=true').catch(() => []),
    ]);
    document.getElementById('nodeCount').textContent =
        `实体: ${schema.node_count || nodes.length} | 关系: ${edgeData.length || schema.edge_count || 0}` + (ontType ? ` (${ontType})` : '');
    loadOntologyTypes();
    return { nodes, schema, edges: edgeData };
}

/** 拉取 M_* 本体类型列表，更新 LABEL_NAMES 映射 + 图例 */
async function loadOntologyTypes() {
    try {
        var r = await fetch('/api/v1/ontology-models');
        if (r.ok) {
            var list = await r.json();
            ontologyTypes = (list.data || list || []).filter(function(m) {
                return (m.ontol_type || m.ontol_data_type || '') === '01' || (m.code || '').startsWith('M_');
            }).map(function(m) { return { code: m.code || m.id, name: m.name }; });
            for (var i = 0; i < ontologyTypes.length; i++) {
                var t = ontologyTypes[i];
                LABEL_NAMES[t.code] = t.name;
            }
            renderColorLegend();
        }
    } catch (_) {}
}

/** 拉取副本配置列表 */
async function fetchCopeVersions() {
    const r = await fetch(COPE_API);
    if (!r.ok) throw new Error(await r.text());
    return r.json();
}

/** 拉取副本元数据（不包含图节点/边），返回 {cope_name, cope_mode, init_note_id, ...} */
async function fetchCopeMeta(copeId) {
    var r = await fetch(COPE_API + '/' + encodeURIComponent(copeId));
    if (!r.ok) throw new Error(await r.text());
    return r.json();
}

// ═══ 数据格式转换 ═══

/** M_* code → Memgraph Label */
function _typeToLabel(code) {
    var m = { 'M_ENTITY': 'Entity', 'M_BEHAVIOR': 'Behavior', 'M_RULE': 'Rule',
              'M_SCENE': 'Scene', 'M_ACTOR': 'Actor', 'M_EXCEPTION': 'Exception',
              'M_QUALITY': 'Quality', 'M_EVENT': 'Event', 'M_TEMPLATE': 'Template' };
    return m[code] || 'Entity';
}

/** API 节点对象 → ReactFlow 节点对象 */
function toFlowNode(n) {
    const ontType = n.properties?.ont_type || '';
    const name = n.properties?.name || n.properties?.title || '#' + (n.properties?.snowflake_id || n.id);
    const snowflakeId = n.properties?.snowflake_id;
    const x = n.properties?._x != null ? n.properties._x : Math.random() * 500 + 50;
    const y = n.properties?._y != null ? n.properties._y : Math.random() * 400 + 50;
    return {
        id: String(n.id),
        type: 'default',
        position: { x, y },
        data: { label: name, labelType: ontType, props: n.properties, snowflakeId: snowflakeId },
        className: LABEL_COLORS[ontType] ? 'node-' + ontType : 'node-default',
        style: { borderColor: LABEL_COLORS[ontType] || '#9ca18c' },
    };
}

/** 从包含 relationships 的节点数组中提取去重边列表。以边 snowflake_id 去重。 */
function nodesToEdges(nodes) {
    var nodeIds = new Set(nodes.map(function(n) { return String(n.id); }));
    var edges = [], seen = new Set(), seenNode = new Set(), uniqNodes = [];
    // 按 id 去重节点
    for (var i = 0; i < nodes.length; i++) {
        var nid = String(nodes[i].id);
        if (!seenNode.has(nid)) { seenNode.add(nid); uniqNodes.push(nodes[i]); }
    }
    for (var i = 0; i < uniqNodes.length; i++) {
        var n = uniqNodes[i];
        if (!n.relationships) continue;
        for (var j = 0; j < n.relationships.length; j++) {
            var r = n.relationships[j];
            var src = String(r.source_id ?? n.id);
            var tgt = String(r.target_id ?? r.related_id);
            // 只保留两端节点都在当前视图内的边
            if (!nodeIds.has(src) || !nodeIds.has(tgt)) continue;
            // 以边 snowflake_id 去重 — 同一条边从不同端点看 key 一样
            var ek = String(r.id || r.edge_id || (src + '-' + tgt + '-' + r.type));
            if (seen.has(ek)) continue;
            seen.add(ek);
            edges.push({
                id: String(r.id || r.edge_id || ek),
                source: src, target: tgt,
                type: 'smoothstep', label: r.type,
                markerEnd: { type: 'arrowclosed', color: '#9ca18c' },
                style: { stroke: '#9ca18c' },
                data: { type: r.type, props: r.props || {} },
            });
        }
    }
    return edges;
}

/** /edges API 平铺数组 → ReactFlow 边数组 */
function edgesToFlow(apiEdges) {
    if (!apiEdges || !apiEdges.length) return [];
    return apiEdges
        .filter(function(e) { return e.source_id !== e.target_id; })
        .map(function(e) {
            return {
                id: String(e.id),
                source: String(e.source_id),
                target: String(e.target_id),
                type: 'smoothstep',
                markerEnd: { type: 'arrowclosed', color: '#9ca18c' },
                style: { stroke: '#9ca18c' },
                data: { type: e.type, props: e.properties || {} },
            };
        });
}

// ═══ 共享 SSE 读取 — 推理机推演/再次推理共用 ═══

/** 读取推理机 SSE 流，收集 edge_cards + logs。返回 {edgeCards, logs} */
async function _readReasoningSSE(url, body) {
    var resp = await fetch(url, { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(body) });
    if (!resp.ok) throw new Error('HTTP ' + resp.status + ' — ' + (await resp.text().catch(function(){return '';})));
    var reader = resp.body.getReader();
    var decoder = new TextDecoder();
    var buffer = '';
    var allEdgeCards = [], allLogs = [];
    while (true) {
        var chunk = await reader.read();
        if (chunk.done) {
            if (buffer.trim() && buffer.trim().startsWith('data: ')) {
                try { var ev = JSON.parse(buffer.trim().slice(6)); allLogs.push(ev.message); if (ev.event === 'edge_card' && ev.data) allEdgeCards.push(ev.data); } catch(e) {}
            }
            break;
        }
        buffer += decoder.decode(chunk.value, { stream: true });
        var lines = buffer.split('\n');
        buffer = lines.pop() || '';
        for (var i = 0; i < lines.length; i++) {
            var line = lines[i].trim();
            if (!line.startsWith('data: ')) continue;
            try { var ev = JSON.parse(line.slice(6)); allLogs.push(ev.message); if (ev.event === 'edge_card' && ev.data) allEdgeCards.push(ev.data); } catch(e) {}
        }
    }
    return { edgeCards: allEdgeCards, logs: allLogs };
}

// ═══ 共享工具 ═══

/** 从置信度控件读取 {enabled, value} */
function _parseConfidence() {
    var enabled = true, value = 0;
    var $enable = $('#confidenceEnable');
    if ($enable.length && !$enable.is(':checked')) enabled = false;
    if (enabled) {
        value = parseFloat($('#confidenceVal').val());
        if (isNaN(value)) value = 0;
    }
    return { enabled: enabled, value: value };
}

// ═══ 图例渲染 ═══

/** 从 LABEL_COLORS + LABEL_NAMES 渲染颜色图例下拉（委托共享函数） */
function renderColorLegend() {
    _ontol.TypeFilter.renderColorLegend('colorLegendDropdown', typeof LABEL_NAMES !== 'undefined' ? LABEL_NAMES : undefined);
}
