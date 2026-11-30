// ====================================================================
// ontology_cockpit.js — 本体驾驶舱
// 数据源：复用图数据 API（/api/v1/ontology/* + /api/v1/data-history）
// ====================================================================

var Cockpit = (function () {
    // 图数据 API 基路径（节点/边/搜索/邻域）
    var ONTO_API = '/api/v1/ontology';
    // 图数据变更记录 API（用于预警事件流）
    var HISTORY_API = '/api/v1/data-history';

    // 本体类型 → 中文名/图标 映射（11 种 M_*）
    var TYPE_META = {
        'M_ENTITY':   { icon: '📦', label: '实体' },
        'M_SCENE':    { icon: '🎬', label: '场景' },
        'M_ACTOR':    { icon: '🤖', label: '行为主体' },
        'M_QUALITY':  { icon: '📏', label: '数据质量' },
        'M_RULE':     { icon: '📜', label: '规则' },
        'M_BEHAVIOR': { icon: '⚡', label: '行为' },
        'M_EXCEPTION':{ icon: '🚨', label: '异常' },
    };

    /** 请求 JSON（自动注入 token，由 base.html 全局拦截处理） */
    async function apiGet(url) {
        var r = await fetch(url);
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
    }

    /** 更新顶栏时钟（每秒） */
    function tickClock() {
        var el = document.getElementById('ckClock');
        if (!el) return;
        var d = new Date();
        var p = function (n) { return (n < 10 ? '0' : '') + n; };
        el.textContent = d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate())
            + ' ' + p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds());
    }

    /** 渲染空态/加载态 */
    function renderEmpty(sel, msg) {
        var el = document.getElementById(sel);
        if (el) el.innerHTML = '<div class="tbox-empty">' + (msg || '暂无数据') + '</div>';
    }

    // ────────────────────────────────────────────────────────────────
    // 左：本体结构总览 (T-Box) — 按 ont_type 分组统计实例数
    // ────────────────────────────────────────────────────────────────
    async function loadTBox() {
        var canvas = document.getElementById('tboxCanvas');
        try {
            var nodes = await apiGet(ONTO_API + '/nodes?base_only=true&limit=500');
            if (!Array.isArray(nodes) || nodes.length === 0) {
                renderEmpty('tboxCanvas', '暂无本体实例数据');
                return;
            }
            // 按 ont_type 分组统计实例数
            var byType = {};
            for (var i = 0; i < nodes.length; i++) {
                var ot = (nodes[i].properties && nodes[i].properties.ont_type) || 'UNKNOWN';
                byType[ot] = (byType[ot] || 0) + 1;
            }
            var types = Object.keys(byType);
            if (types.length === 0) { renderEmpty('tboxCanvas', '无本体类型数据'); return; }
            // 按实例数降序
            types.sort(function (a, b) { return byType[b] - byType[a]; });
            var maxCnt = byType[types[0]] || 1;

            var html = '';
            for (var j = 0; j < types.length; j++) {
                var t = types[j];
                var cnt = byType[t];
                var meta = TYPE_META[t] || { icon: '🔹', label: t };
                var pct = Math.max(4, Math.round((cnt / maxCnt) * 100));
                html += '<div class="tbox-node">'
                    + '<span class="tn-cnt">' + cnt + ' 实例</span>'
                    + '<div class="tn-name">' + meta.icon + ' ' + (meta.label !== t ? meta.label : t) + '</div>'
                    + '<div class="tn-type">' + t + '</div>'
                    + '<div class="tn-bar"><i style="width:' + pct + '%"></i></div>'
                    + '</div>';
            }
            canvas.innerHTML = html;
        } catch (e) {
            renderEmpty('tboxCanvas', '本体结构加载失败: ' + e.message);
        }
    }

    // ────────────────────────────────────────────────────────────────
    // 中：实时业务监控 (KPI) — 节点/边/类型统计
    // ────────────────────────────────────────────────────────────────
    async function loadKPIs() {
        try {
            // 并行拉节点 + 边
            var nodesP = apiGet(ONTO_API + '/nodes?base_only=true&limit=500');
            var edgesP = apiGet(ONTO_API + '/edges?base_only=true');
            var results = await Promise.all([nodesP, edgesP]);
            var nodes = results[0] || [];
            var edges = results[1] || [];

            var nodeCnt = nodes.length;
            var edgeCnt = edges.length;

            // 统计类型数 + 有动态数据源的节点数（可视为"动态数据"实例）
            var typeSet = {};
            var dynCnt = 0;
            for (var i = 0; i < nodes.length; i++) {
                var p = nodes[i].properties || {};
                if (p.ont_type) typeSet[p.ont_type] = true;
                if (p.ontoL_db_dynamic_source) dynCnt++;
            }

            var typeCnt = Object.keys(typeSet).length;
            // 告警级（有动态数据源的节点，视为需关注）
            var warnCnt = dynCnt;

            var kpis = [
                { icon: '🧩', label: '本体实例总数', val: nodeCnt, cls: nodeCnt > 0 ? 'ok' : '' },
                { icon: '🔗', label: '关系边总数', val: edgeCnt, cls: edgeCnt > 0 ? 'ok' : '' },
                { icon: '🏷️', label: '本体类型数', val: typeCnt, cls: 'ok' },
                { icon: '⚡', label: '动态数据源实例', val: dynCnt, cls: dynCnt > 0 ? 'warn' : 'ok' },
            ];

            var html = '';
            for (var k = 0; k < kpis.length; k++) {
                var it = kpis[k];
                html += '<div class="kpi-card ' + it.cls + '">'
                    + '<div class="k-icon">' + it.icon + '</div>'
                    + '<div class="k-val">' + it.val + '</div>'
                    + '<div class="k-label">' + it.label + '</div>'
                    + '</div>';
            }
            document.getElementById('kpiGrid').innerHTML = html;
        } catch (e) {
            renderEmpty('kpiGrid', '监控数据加载失败: ' + e.message);
        }
    }

    // ────────────────────────────────────────────────────────────────
    // 右：智能推理预警中心 — 从图数据变更记录生成事件流
    // ────────────────────────────────────────────────────────────────
    async function loadAlerts() {
        var stream = document.getElementById('alertStream');
        try {
            var data = await apiGet(HISTORY_API + '?limit=15');
            var rows = (data && data.rows) || data || [];
            if (!rows.length) {
                renderEmpty('alertStream', '暂无推理预警事件');
                return;
            }
            var html = '';
            for (var i = 0; i < rows.length; i++) {
                var row = rows[i];
                // 解析 context JSON，提取 action + 节点名
                var action = '变更';
                var nodeName = '';
                try {
                    var ctx = JSON.parse(row.context || '{}');
                    action = ctx.action || action;
                    nodeName = ctx.name || ctx.node_name || '';
                } catch (e) { /* context 非 JSON，忽略 */ }

                var time = (row.create_time || '').slice(11, 16) || '--:--';
                var level = 'blue';
                var advice = '';
                if (action === 'delete') { level = 'red'; advice = '实例被移除，请核对数据一致性'; }
                else if (action === 'update') { level = 'yellow'; advice = '实例属性变更，建议复查关联关系'; }
                else if (action === 'create') { level = 'blue'; advice = '新实例入库，建议补全关键属性'; }

                html += '<div class="alert-item ' + level + '">'
                    + '<span class="a-level"></span>'
                    + '<span class="a-time">[' + time + ']</span>'
                    + '<div class="a-body">'
                    + (nodeName ? '<b>' + escHtml(nodeName) + '</b> ' : '')
                    + escHtml(action)
                    + '<div class="a-advice">' + advice + '</div>'
                    + '</div></div>';
            }
            stream.innerHTML = html;
        } catch (e) {
            renderEmpty('alertStream', '预警加载失败: ' + e.message);
        }
    }

    function escHtml(s) {
        return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    }

    // ────────────────────────────────────────────────────────────────
    // 底部：实例全链路追溯 — 搜索节点 + 展示邻域关系链
    // ────────────────────────────────────────────────────────────────
    async function trace() {
        var input = document.getElementById('traceInput');
        var kw = (input.value || '').trim();
        if (!kw) { alert('请输入要追溯的实例名称 / 编码 / ID'); return; }
        var result = document.getElementById('tracerResult');
        result.innerHTML = '<div class="tbox-empty">追溯中...</div>';
        try {
            // 搜索节点
            var nodes = await apiGet(ONTO_API + '/search?keyword=' + encodeURIComponent(kw));
            if (!Array.isArray(nodes) || nodes.length === 0) {
                result.innerHTML = '<div class="tracer-empty">未找到匹配实例「' + escHtml(kw) + '」</div>';
                return;
            }
            // 取第一个匹配节点，拉邻域
            var node = nodes[0];
            var nid = node.id || (node.properties && node.properties.snowflake_id);
            if (!nid) {
                result.innerHTML = '<div class="tracer-empty">节点缺少 ID，无法追溯</div>';
                return;
            }
            var hood = await apiGet(ONTO_API + '/neighborhood/' + encodeURIComponent(nid) + '?depth=1');
            var centerNode = (hood && hood.node) || node;
            var neighbors = (hood && hood.neighbors) || [];

            // 渲染：中心节点 + 边 + 邻居（get_neighborhood 返回 {node, neighbors}）
            var html = '<div class="trace-chain">';
            var centerName = (centerNode.properties && centerNode.properties.name) || (node.properties && node.properties.name) || kw;
            html += traceNodeHtml(centerNode.id || node.id, centerName, centerNode.properties && centerNode.properties.ont_type);
            for (var i = 0; i < neighbors.length; i++) {
                var nb = neighbors[i];
                var edge = nb.edge || {};
                var rel = edge.type || 'relates';
                var nbName = (nb.properties && nb.properties.name) || '?';
                html += '<span class="trace-edge">—' + escHtml(rel) + '→</span>';
                html += traceNodeHtml(nb.node_sf, nbName, nb.properties && nb.properties.ont_type);
            }
            html += '</div>';
            result.innerHTML = html;
        } catch (e) {
            result.innerHTML = '<div class="tracer-empty">追溯失败: ' + escHtml(e.message) + '</div>';
        }
    }

    function traceNodeHtml(id, name, ontType) {
        var meta = TYPE_META[ontType] || { icon: '🔹', label: ontType };
        return '<div class="trace-node">' + meta.icon + ' ' + escHtml(name)
            + '<span class="tn-t">' + escHtml(ontType || '') + '</span></div>';
    }

    // ────────────────────────────────────────────────────────────────
    // 对外接口
    // ────────────────────────────────────────────────────────────────
    function refresh() {
        tickClock();
        loadTBox();
        loadKPIs();
        loadAlerts();
    }

    // 初始化
    (function init() {
        tickClock();
        setInterval(tickClock, 1000);
        refresh();
    })();

    return { refresh: refresh, trace: trace };
})();
