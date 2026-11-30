/**
 * graph.js — 图引擎通用前端函数
 * 所有 ReactFlow 页面自动加载。
 *
 * 适用页面：
 *   /ontology  /view-model
 *   /sandbox-wargame  /sandbox-wargame-copy-forward-chain
 *
 * ═══════════════════════════════════════════════════════════════════
 * 画布渲染规范（强制）
 * ───────────────────────────────────────────────────────────────────
 * ① 清空画布 → window._clearCanvas()
 *    flushSync 强制同步刷帧，React 18 批处理无法合并。
 *
 * ② 写入新数据 → _setNodes() / _setEdges()
 *    紧接在 _clearCanvas 之后同步调用，走下一帧渲染。
 *
 * ③ 禁止异步清空（setTimeout / requestAnimationFrame / Promise）
 *    异步清空无意义：flushSync 已经破了 React 18 的批处理，
 *    清空立即渲染，写入走下一帧，不需要任何异步 gap。
 *
 * 示例（正确）：
 *   window._clearCanvas();
 *   _setNodes(newNodes);
 *   _setEdges(newEdges);
 *
 * 示例（错误）：
 *   window._clearCanvas();
 *   setTimeout(() => { _setNodes(ns); _setEdges(es); }, 0); // ❌ 禁止
 * ═══════════════════════════════════════════════════════════════════
 */

/**
 * 通用清空画布 — flushSync 强制同步刷帧。
 * 依赖全局变量 _setNodes / _setEdges（各页面 ReactFlow onInit 时注入）。
 */
window._clearCanvas = function() {
    if (typeof _setNodes === 'undefined' || typeof _setEdges === 'undefined') return;
    if (window.ReactDOM && window.ReactDOM.flushSync) {
        window.ReactDOM.flushSync(function() {
            _setNodes([]);
            _setEdges([]);
        });
    } else {
        _setNodes([]);
        _setEdges([]);
    }
};

// ═══════════════════════════════════════════════════════════════
//  GraphCRUD — 节点/边增删改查（全系统统一，禁止各页面手写）
//  调用方式: await GraphCRUD.updateNode(snowflake_id, props)
// ═══════════════════════════════════════════════════════════════
window.GraphCRUD = {
    BASE: '/api/v1/ontology',

    /** jQuery.ajax 统一入口 — 所有 CRUD 走同一条路 */
    _req: function(method, path, body) {
        return new Promise(function(resolve, reject) {
            $.ajax({
                url: window.GraphCRUD.BASE + path,
                method: method,
                contentType: 'application/json',
                data: body ? JSON.stringify(body) : undefined,
                success: function(r) { resolve(r); },
                error: function(xhr) { reject(new Error(xhr.responseText || xhr.statusText)); },
            });
        });
    },

    updateNode: function(sf, props, removeKeys) {
        var body = { properties: props };
        if (removeKeys && removeKeys.length) body.remove_keys = removeKeys;
        return this._req('PUT', '/nodes/' + sf, body);
    },
    deleteNode: function(sf)      { return this._req('DELETE', '/nodes/' + sf); },
    createNode: function(label, props) { return this._req('POST', '/nodes', { label: label, properties: props }); },

    updateEdge: function(sf, props) { return this._req('PUT', '/edges/' + sf, { properties: props }); },
    deleteEdge: function(sf)      { return this._req('DELETE', '/edges/' + sf); },
    createEdge: function(srcSf, tgtSf, relType, props) {
        return this._req('POST', '/edges', { source_id: srcSf, target_id: tgtSf, rel_type: relType, properties: props || {} });
    },
};

// ═══════════════════════════════════════════════════════════════
//  GraphLineage — 血缘关系查询（全系统通用）
//  查询节点的 R_SUBCLASS_OF / R_SUPERCLASS_OF 关系链。
//  调用方式: GraphLineage.load(nodeSnowflakeId, ontCode)
// ═══════════════════════════════════════════════════════════════
window.GraphLineage = {
    /** 查询血缘关系 */
    load: async function(nodeSf, ontCode) {
        // 先查本体模型中该类型的父子链
        var parents = await this._fetchRelated(nodeSf, 'R_SUBCLASS_OF', 'out');
        var children = await this._fetchRelated(nodeSf, 'R_SUBCLASS_OF', 'in');
        var supers = await this._fetchRelated(nodeSf, 'R_SUPERCLASS_OF', 'out');
        var subs = await this._fetchRelated(nodeSf, 'R_SUPERCLASS_OF', 'in');
        var all = [].concat(parents, children, supers, subs);
        // 去重
        var seen = {}, uniq = [];
        for (var i = 0; i < all.length; i++) {
            var sf = all[i].snowflake_id || all[i].properties?.snowflake_id;
            if (sf && !seen[sf]) { seen[sf] = true; uniq.push(all[i]); }
        }
        return uniq;
    },

    _fetchRelated: async function(nodeSf, relType, direction) {
        try {
            var url = '/api/v1/ontology/neighborhood/' + nodeSf + '?depth=1&direction=all';
            var r = await fetch(url);
            if (!r.ok) return [];
            var data = await r.json();
            var neighbors = data.neighbors || [];
            var nodes = [];
            for (var i = 0; i < neighbors.length; i++) {
                var nb = neighbors[i];
                var edge = nb.edge;
                if (!edge || edge.type !== relType) continue;
                nodes.push({
                    snowflake_id: nb.node_sf,
                    labels: nb.labels || [],
                    properties: nb.properties || {},
                    _lineageRel: relType + (direction === 'out' ? ' →' : ' ←')
                });
            }
            return nodes;
        } catch (e) { return []; }
    },
};

// ═══════════════════════════════════════════════════════════════
// 画布全局状态 — _nodesCache / _edgesCache 为唯一数据源
// 各页面 useEffect 里调 setupGraphState(setNodes, setEdges) 激活
// ═══════════════════════════════════════════════════════════════
var _nodesCache = [], _edgesCache = [];
var _getNodes = function() { return _nodesCache; };
var _getEdges = function() { return _edgesCache; };
function setupGraphState(setNodes, setEdges) {
    _setNodes = function(v) {
        if (typeof v === 'function') {
            setNodes(function(prev) { var r = v(prev); _nodesCache = r; return r; });
        } else {
            _nodesCache = v; setNodes(v);
        }
    };
    _setEdges = function(v) {
        if (typeof v === 'function') {
            setEdges(function(prev) { var r = v(prev); _edgesCache = r; return r; });
        } else {
            _edgesCache = v; setEdges(v);
        }
    };
}

/** 从画布移除节点（含关联边），不调 API */
function _canvasRemoveNode(nodeId) {
    var sid = String(nodeId);
    _setNodes(_nodesCache.filter(function(n) { return String(n.id) !== sid; }));
    _setEdges(_edgesCache.filter(function(e) { return String(e.source) !== sid && String(e.target) !== sid; }));
}
/** 从画布移除边，不调 API */
function _canvasRemoveEdge(edgeId) {
    var sid = String(edgeId);
    _setEdges(_edgesCache.filter(function(e) { return String(e.id) !== sid; }));
}

/** 画布节点/边删除 — 先调 API，成功后在画布移除 */
window.GraphCanvas = {
    deleteNode: function(nodeId) {
        return GraphCRUD.deleteNode(nodeId).then(function() { _canvasRemoveNode(nodeId); });
    },
    deleteEdge: function(edgeId) {
        return GraphCRUD.deleteEdge(edgeId).then(function() { _canvasRemoveEdge(edgeId); });
    },
};
