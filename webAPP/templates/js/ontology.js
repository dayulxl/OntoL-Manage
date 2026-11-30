// ====================================================================
// API
// ====================================================================
const API = '/api/v1/ontology';
const API_MODELS = '/api/v1/ontology-models';

async function api(path, opts) {
    const r = await fetch(API + path, opts);
    if (!r.ok) { const t = await r.text(); throw new Error(t); }
    return r.json();
}

async function apiModels(path) {
    const r = await fetch(API_MODELS + path);
    if (!r.ok) { const t = await r.text(); throw new Error(t); }
    return r.json();
}

function escHtml(s) { return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }

// 本体类型缓存
let _ontTypesCache = null;

async function fetchOntTypes() {
    if (_ontTypesCache) return _ontTypesCache;
    _ontTypesCache = await apiModels('/types/flat');
    return _ontTypesCache;
}

// LABEL_COLORS 已由 ontology-constants.js 提供

// 当前数据模式：'all'=全量 | 'base'=原始 | 'copy'=副本
var currentDataMode = (new URL(window.location)).searchParams.get('searchtype') || 'base';
var _allNodeData = []; // 全量节点缓存，左侧分类统计用
var _scenePickerParams = new URL(window.location).searchParams;
var _scenePickerMode = _scenePickerParams.get('scene_picker') === '1';
var _scenePickerSceneId = _scenePickerParams.get('scene_id') || '';
var _scenePickerNodeIds = new Set((_scenePickerParams.get('selected_nodes') || '').split(',').filter(Boolean));

function _renderScenePickerBar() {
    if (!_scenePickerMode || document.getElementById('scenePickerBar')) return;
    var bar = document.createElement('div');
    bar.id = 'scenePickerBar';
    bar.style.cssText = 'position:fixed;right:16px;top:108px;z-index:200;background:var(--bg-modal);border:1px solid var(--accent);border-radius:6px;padding:.65rem .8rem;color:var(--text);font-size:.78rem;display:flex;gap:.6rem;align-items:center;';
    bar.innerHTML = '<span id="scenePickerCount"></span><button class="btn btn-accent btn-sm" type="button" onclick="finishSceneGraphPicker()">确认选择</button>';
    document.body.appendChild(bar);
    _updateScenePickerBar();
}

function _updateScenePickerBar() {
    var count = document.getElementById('scenePickerCount');
    if (count) count.textContent = '已选 ' + _scenePickerNodeIds.size + ' 个图节点';
}

function finishSceneGraphPicker() {
    if (window.opener) {
        window.opener.postMessage({type: 'scene-node-picker', sceneId: _scenePickerSceneId, nodeIds: Array.from(_scenePickerNodeIds)}, window.location.origin);
    }
    window.close();
}

async function loadData(ontType) {
    let url = '/nodes?limit=500';
    if (ontType) url += '&ont_type=' + encodeURIComponent(ontType);
    if (currentDataMode === 'base') url += '&base_only=true';
    else if (currentDataMode === 'copy') url += '&copy_only=true';
    let edgeUrl = '/edges?limit=2000';
    if (currentDataMode === 'base') edgeUrl += '&base_only=true';
    else if (currentDataMode === 'copy') edgeUrl += '&copy_only=true';
    var [nodes, schema, edges] = await Promise.all([
        api(url),
        api('/schema').catch(() => ({ labels:[], relationship_types:[], node_count:0, edge_count:0 })),
        api(edgeUrl).catch(() => []),
    ]);
    if (!ontType) _allNodeData = nodes;
    document.getElementById('nodeCount').textContent =
        '节点: ' + nodes.length + ' | 边: ' + (edges.length || schema.edge_count || 0) + (ontType ? ' (' + ontType + ')' : '');
    return { nodes, schema, edges };
}

function switchDataMode(mode) {
    currentDataMode = mode;
    $('#dataModeGroup .data-mode-btn').removeClass('active');
    $('#dataModeGroup .data-mode-btn[data-mode="' + mode + '"]').addClass('active');
    var u = new URL(window.location);
    if (mode === 'all') u.searchParams.delete('searchtype');
    else u.searchParams.set('searchtype', mode);
    window.history.replaceState({}, '', u);
    _lastNeighborId = null;
    loadAndRender();
}

// ====================================================================
// 全局状态
// ====================================================================
let selectedNode = null;
let selectedEdge = null;
let sidebarMode = 'view'; // view | add | edge
let schemaData = { labels: [], relationship_types: [] };


function toFlowNode(n) {
    // 颜色以 ont_type 为准，不允许用 labels 兜底
    const ontType = n.properties?.ont_type || '';
    const name = n.properties?.name || n.properties?.title || '#' + (n.properties?.snowflake_id || n.id);
    const snowflakeId = n.properties?.snowflake_id;  // 雪花 ID（业务主键）
    const x = n.properties?._x != null ? n.properties._x : Math.random() * 500 + 50;
    const y = n.properties?._y != null ? n.properties._y : Math.random() * 400 + 50;
    return {
        id: String(n.id),
        type: nodeTypes[ontType] ? ontType : 'smoothstep',
        position: { x, y },
        data: { label: name, labelType: ontType, props: n.properties, snowflakeId: snowflakeId },
        className: '',
    };
}

function edgesToFlow(apiEdges) {
    return apiEdges
        .filter(e => e.id != null && e.source_id !== e.target_id)
        .map(e => ({
            id: String(e.id),
            source: String(e.source_id),
            target: String(e.target_id),
            type: 'step',
            markerEnd: { type: 'arrowclosed', color: '#64748b' },
            style: { stroke: '#64748b' },
            data: { type: e.type, props: e.properties || {} },
        }));
}

// ====================================================================
// ReactFlow 实例
// ====================================================================
let rfInstance = null;
let _setNodes = null;  // 暴露给全局 searchNodes 使用
let _setEdges = null;
let _lastNeighborId = null;  // 记录最后一次邻域查询的节点 ID

const rfContainer = document.getElementById('root');
const { ReactFlow, ReactFlowProvider, Controls, MiniMap, Background, Handle, Position, applyNodeChanges, applyEdgeChanges } = window.ReactFlow || {};
if (!ReactFlow) {
    rfContainer.innerHTML = '<div style="color:#f97316;padding:2rem;text-align:center;">ReactFlow CDN 加载失败，请检查网络连接</div>';
}

// 语义形状映射：本体类型 → 形状（菱形=行为/事件/异常，椭圆=主体/质量，矩形=实体/场景/规则等）
var SHAPE_MAP = {
    'M_BEHAVIOR': 'diamond', 'M_EVENT': 'diamond', 'M_EXCEPTION': 'diamond',
    'M_ACTOR': 'ellipse', 'M_QUALITY': 'ellipse',
};

function makeNodeComponent(label, color) {
    var shape = SHAPE_MAP[label] || '';
    return function NodeComp({ data }) {
        return React.createElement('div', {
            className: 'onto-node onto-node-' + (label || 'default') + (shape ? ' onto-node-' + shape : ''),
            style: { borderColor: color },
        },
            React.createElement(Handle, { type: 'target', position: Position.Left, className: 'node-handle node-handle-left' }),
            React.createElement('span', { className: 'onto-node-label' }, data.label),
            React.createElement(Handle, { type: 'source', position: Position.Right, className: 'node-handle node-handle-right' }),
        );
    };
}

const nodeTypes = {};
for (const [label, color] of Object.entries(LABEL_COLORS)) {
    nodeTypes[label] = makeNodeComponent(label, color);
}
// 兜底：未知标签也用圆点样式
nodeTypes['default'] = makeNodeComponent('default', '#64748b');

function renderApp() {
    if (!ReactFlow) return;

    const App = () => {
        const [nodes, setNodes] = React.useState([]);
        const [edges, setEdges] = React.useState([]);
        const reactFlowInstance = React.useRef(null);

        React.useEffect(() => {
            setupGraphState(setNodes, setEdges);
            _renderScenePickerBar();
            loadData().then(({ nodes: nodeData, schema, edges: edgeData }) => {
                schemaData = schema;
                _allNodeData = nodeData;
                ontoFilter.loadFromNodes(nodeData);
                // 从 URL 的 node_id 恢复节点模式（刷新/直接访问带 node_id 的链接时）
                var _urlNodeId = (new URL(window.location)).searchParams.get('node_id');
                if (_urlNodeId) {
                    // 节点模式：直接展开下游，不先渲染全局图（避免全局→节点模式的画面跳动）
                    showQueryCard();
                    loadNeighborhood(_urlNodeId);
                } else {
                    // 全局模式：渲染全部实体 + 按 level 布局 + 适配视图
                    const ns = nodeData.map(toFlowNode);
                    const es = edgesToFlow(edgeData);
                    _applyLevelLayout(ns, es);
                    _setNodes(ns);
                    _setEdges(es);
                    reactFlowInstance.current?.fitView({ padding: 0.2 });
                }
            }).catch(e => {
                rfContainer.innerHTML = `<div style="color:#f97316;padding:2rem;text-align:center;">
                    <p>❌ 图数据库连接失败</p><p style="font-size:0.8rem;color:#8892b0;">${e.message}</p>
                    <button onclick="location.reload()" style="margin-top:1rem;">重试</button></div>`;
            });
        }, []);

        const onInit = React.useCallback((inst) => {
            reactFlowInstance.current = inst;
            rfInstance = inst;
        }, []);

        const onNodeClick = React.useCallback((_, node) => {
            if (_scenePickerMode) {
                var nodeId = String(node.data?.snowflakeId || node.id);
                if (_scenePickerNodeIds.has(nodeId)) {
                    _scenePickerNodeIds.delete(nodeId);
                    node.className = '';
                } else {
                    _scenePickerNodeIds.add(nodeId);
                    node.className = 'selected';
                }
                _setNodes(function(items) { return items.map(function(item) { return item.id === node.id ? Object.assign({}, item, {className: node.className}) : item; }); });
                _updateScenePickerBar();
                return;
            }
            openNodeDetail(node);
            // 已在节点模式下点节点 → 只更新详情 + URL，不重新查询展开（画布不动）
            var _alreadyNodeMode = (new URL(window.location)).searchParams.has('node_id');
            if (!_alreadyNodeMode) {
                // 非节点模式首次点节点：进入节点模式，展开下游 + 显示查询卡片
                showQueryCard();
                loadNeighborhood(node.id);
            }
            // 更新 URL：记录当前聚焦节点 snowflake_id，便于刷新/分享定位
            var _u = new URL(window.location);
            _u.searchParams.set('node_id', String(node.id));
            window.history.replaceState({}, '', _u);
        }, []);

        const onEdgeClick = React.useCallback((_, edge) => {
            selectedEdge = edge;
            selectedNode = null;
            sidebarMode = 'view-edge';
            openSidebar();
        }, []);

        const onPaneClick = React.useCallback(() => {
            // 点击空白只取消选中，不退出节点模式（退出统一走「清除」按钮）
            closeSidebar();
            selectedNode = null;
            selectedEdge = null;
        }, []);

        const onConnect = React.useCallback((params) => {
            // 防自引用
            if (params.source === params.target) {
                alert('不能连接自身');
                return;
            }
            // 创建连线
            GraphCRUD.createEdge(params.source, params.target, '关联', {}).then(() => {
                if (_lastNeighborId) {
                    loadNeighborhood(_lastNeighborId);
                } else {
                    loadAndRender();
                }
            }).catch(e => alert('连线失败: ' + e.message));
        }, []);

        return React.createElement(ReactFlow, {
            nodes, edges,
            onNodesChange: (changes) => setNodes((nds) => applyNodeChanges(changes, nds)),
            onEdgesChange: (changes) => setEdges((eds) => applyEdgeChanges(changes, eds)),
            onConnect,
            onInit,
            onNodeClick,
            onEdgeClick,
            onPaneClick,
            nodeTypes,
            fitView: true,
            style: { background: 'transparent' },
            defaultEdgeOptions: {
                type: 'step',
                zIndex: 0,
                markerEnd: { type: 'arrowclosed', color: '#64748b' },
                style: { stroke: '#64748b' },
            },
        },
            React.createElement(Background, { color: 'rgba(0,212,255,0.04)', gap: 20 }),
            React.createElement(Controls),
            React.createElement(MiniMap, {
                nodeColor: (n) => LABEL_COLORS[n.data?.labelType] || '#64748b',
                maskColor: 'var(--bg-input)',
            })
        );
    };

    const root = ReactDOM.createRoot(rfContainer);
    root.render(React.createElement(App));
}

// 等 ReactFlow CDN 加载完再渲染（轮询，最多等 10 秒）
function waitForReactFlow() {
    if (window.ReactFlow && window.ReactDOM) {
        renderApp();
    } else {
        rfContainer.innerHTML = '<div style="color:#f59e0b;padding:2rem;text-align:center;">ReactFlow CDN 加载失败，请刷新页面</div>';
    }
}
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function() { waitForReactFlow(); });
} else {
    waitForReactFlow();
}

// Delete 键全局监听 → 走后端删除
document.addEventListener('keydown', function(e) {
    if (e.key === 'Delete' && (selectedNode || selectedEdge)) {
        e.preventDefault();
        deleteSelected();
    }
});

function fitView() { rfInstance?.fitView({ padding: 0.2 }); }

// 创建节点时的父节点 ID：节点模式下=当前聚焦节点（下游本体），全局模式下=null（只能创建实体本体）
var _createParentId = null;

function addNode() {
    selectedNode = null; selectedEdge = null;
    sidebarMode = 'add';
    // 记录创建上下文：节点模式下新节点挂到当前聚焦节点下游
    _createParentId = _lastNeighborId || null;
    openSidebar();
}

async function deleteSelected() {
    if (selectedNode) {
        GraphSidebar.deleteFromCanvas('node', selectedNode.id);
    } else if (selectedEdge) {
        GraphSidebar.deleteFromCanvas('edge', selectedEdge.id);
    } else {
        alert('请先点击选择节点或边');
    }
}

// ═══ 展开方式（按关系类型 → 布局模式）═══
var currentLayoutMode = 'tree';  // tree | timeline | radial | causal

/** 切换展开布局模式并重新布局 */
function switchLayoutMode(mode) {
    currentLayoutMode = mode;
    if (_lastNeighborId) loadNeighborhood(_lastNeighborId);
    else loadAndRender();
}

/** 按布局模式给节点分配坐标（层次化/时间轴/辐射） */
function _applyLayoutMode(nodes, edges, centerId, mode) {
    var GAP_X = 160, GAP_Y = 48;
    var map = {}, adj = {};
    nodes.forEach(function(n) { map[String(n.id)] = n; adj[String(n.id)] = []; });
    edges.forEach(function(e) {
        if (map[e.source] && map[e.target]) adj[String(e.source)].push(String(e.target));
    });

    if (mode === 'timeline') {
        // 时间轴：按 level 数字水平排列（L0 左 → L2 右）
        var sorted = nodes.slice().sort(function(a, b) {
            var la = parseInt(String((a.data.props && a.data.props.level) || '').replace(/\D/g, ''), 10) || 0;
            var lb = parseInt(String((b.data.props && b.data.props.level) || '').replace(/\D/g, ''), 10) || 0;
            return la - lb;
        });
        sorted.forEach(function(n, i) { n.position = { x: GAP_X * i, y: 0 }; });
    } else if (mode === 'radial') {
        // 辐射：中心节点居中，其余圆形分布
        var center = map[String(centerId)];
        var others = nodes.filter(function(n) { return String(n.id) !== String(centerId); });
        if (center) center.position = { x: 0, y: 0 };
        var R = Math.max(280, others.length * 45);
        others.forEach(function(n, i) {
            var angle = (2 * Math.PI * i) / Math.max(1, others.length);
            n.position = { x: R * Math.cos(angle), y: R * Math.sin(angle) };
        });
    } else {
        // hierarchical（默认）：BFS 按出边方向分列，同列垂直居中
        var colX = {}, q = [String(centerId)], visited = {};
        colX[String(centerId)] = 0; visited[String(centerId)] = true;
        while (q.length) {
            var cur = q.shift();
            (adj[cur] || []).forEach(function(nbr) {
                if (!visited[nbr]) { visited[nbr] = true; colX[nbr] = colX[cur] + 1; q.push(nbr); }
            });
        }
        nodes.forEach(function(n) { if (colX[String(n.id)] === undefined) colX[String(n.id)] = 0; });
        var cols = {};
        nodes.forEach(function(n) { var c = colX[String(n.id)]; (cols[c] = cols[c] || []).push(n); });
        Object.keys(cols).forEach(function(ck) {
            var col = parseInt(ck);
            cols[ck].forEach(function(n, k) {
                n.position = { x: GAP_X * col, y: GAP_Y * k - (GAP_Y * (cols[ck].length - 1)) / 2 };
            });
        });
    }
    return nodes;
}

/** 按 level 分列 + 父子关系对齐（子节点垂直对齐到父节点），用于全量节点视图 */
function _applyLevelLayout(nodes, edges) {
    var GAP_X = 160, GAP_Y = 48;
    var nodeById = {};
    nodes.forEach(function(n) { nodeById[String(n.id)] = n; });

    // level 属性 → 列号
    var levelOf = {};
    nodes.forEach(function(n) {
        levelOf[String(n.id)] = parseInt(String((n.data.props && n.data.props.level) || '').replace(/\D/g, ''), 10) || 0;
    });

    // 父→子 关系（R_SUBCLASS_OF: source=子, target=父）
    var childrenMap = {}, parentMap = {};
    nodes.forEach(function(n) { childrenMap[String(n.id)] = []; });
    (edges || []).forEach(function(e) {
        if (e.source && e.target && nodeById[e.source] && nodeById[e.target]) {
            childrenMap[e.target].push(e.source);
            parentMap[e.source] = e.target;
        }
    });

    // 根节点（无父）
    var roots = nodes.filter(function(n) { return !parentMap[String(n.id)]; });
    if (!roots.length) roots = nodes.slice();

    // 递归布局：叶子先占位，父节点取子节点 y 的中间值
    var yCursor = 0;
    var placed = {};
    function layout(nodeId) {
        var children = childrenMap[nodeId] || [];
        var n = nodeById[nodeId];
        placed[nodeId] = true;
        if (!children.length) {
            var y = yCursor * GAP_Y;
            yCursor++;
            if (n) n.position = { x: GAP_X * (levelOf[nodeId] || 0), y: y };
            return y;
        }
        var childYs = children.map(function(c) { return layout(c); });
        var midY = (childYs[0] + childYs[childYs.length - 1]) / 2;
        if (n) n.position = { x: GAP_X * (levelOf[nodeId] || 0), y: midY };
        return midY;
    }

    roots.forEach(function(r) { layout(String(r.id)); });

    // 孤立/环内节点兜底
    nodes.forEach(function(n) {
        if (!placed[String(n.id)]) {
            n.position = { x: GAP_X * (levelOf[String(n.id)] || 0), y: yCursor * GAP_Y };
            yCursor++;
        }
    });

    return nodes;
}

// ═══ 图谱查询配置卡片 ═══
var currentVisibleNodes = 160;  // 可视节点数上限
var currentExpandDepth = 3;     // 展开深度

/** 显示查询卡片（点击节点后） */
function showQueryCard() { $('#queryCard').show(); }

/** 收起卡片并回到全局视角 */
function hideQueryCard() {
    $('#queryCard').hide();
    _lastNeighborId = null;
    loadAndRender();
}

/** 更新卡片统计信息 */
function _updateQueryStats(nodeCount, edgeCount) {
    $('#qcNodeCount').text(nodeCount + ' / ' + nodeCount + ' 节点');
    $('#qcEdgeCount').text(edgeCount + ' 条边');
}

/** 切换可视节点数 */
function switchVisibleNodes(value) {
    currentVisibleNodes = parseInt(value) || 160;
    if (_lastNeighborId) loadNeighborhood(_lastNeighborId);
}

/** 切换展开深度 */
function switchExpandDepth(value) {
    currentExpandDepth = parseInt(value) || 1;
    if (_lastNeighborId) loadNeighborhood(_lastNeighborId);
}

/** 卡片内搜索节点 — 跟点击逻辑一致：搜索到实体后展开其下游特征本体 */
async function qcSearchNode() {
    var kw = $('#qcSearch').val().trim();
    if (!kw) { alert('请输入搜索关键词'); return; }
    try {
        var searchUrl = '/search?keyword=' + encodeURIComponent(kw) + '&limit=5';
        if (currentDataMode === 'base') searchUrl += '&base_only=true';
        var results = await api(searchUrl);
        if (!results.length) { alert('未找到匹配节点'); return; }
        // 取第一个匹配实体，展开它（跟点击逻辑一致）
        showQueryCard();
        loadNeighborhood(results[0].id);
    } catch (e) { alert('搜索失败: ' + e.message); }
}

/** 重置卡片配置 */
function qcReset() {
    $('#qcSearch').val('');
    $('#layoutMode').val('tree'); currentLayoutMode = 'tree';
    $('#qcVisibleNodes').val(160); currentVisibleNodes = 160;
    $('#qcDepth').val(3); currentExpandDepth = 3;
    // 重置配置不退出卡片模式：若处于卡片模式，用新配置重新展开当前节点；否则回到全局
    if (_lastNeighborId) loadNeighborhood(_lastNeighborId);
    else loadAndRender();
}

/** 刷新可视关系 */
function qcRefreshRelation() {
    if (_lastNeighborId) loadNeighborhood(_lastNeighborId);
    else loadAndRender();
}

/** 切换查询卡片页签：类图谱 / 实体图谱（血缘关系） */
function handleQueryTabKeydown(event) {
    var tabs = $('#queryCard .qc-tab');
    var index = tabs.index(event.currentTarget);
    var next = index;
    if (event.key === 'ArrowRight') next = (index + 1) % tabs.length;
    else if (event.key === 'ArrowLeft') next = (index - 1 + tabs.length) % tabs.length;
    else if (event.key === 'Home') next = 0;
    else if (event.key === 'End') next = tabs.length - 1;
    else return;
    event.preventDefault();
    switchQueryTab(tabs.eq(next).data('qctab'));
    tabs[next].focus();
}

async function switchQueryTab(tab) {
    $('#queryCard .qc-tab').removeClass('active').attr({'aria-selected': 'false', 'tabindex': '-1'});
    $('#queryCard .qc-tab[data-qctab="' + tab + '"]').addClass('active').attr({'aria-selected': 'true', 'tabindex': '0'});
    if (tab === 'class') {
        $('#qcClassPanel').show();
        $('#qcEntityPanel').hide();
    } else {
        $('#qcClassPanel').hide();
        $('#qcEntityPanel').show();
        var nodeId = _lastNeighborId;
        if (!nodeId) { $('#qcLineageList').html('请先点击实体'); return; }
        $('#qcLineageList').html('加载血缘关系...');
        try {
            var nodes = await GraphLineage.load(nodeId);
            if (!nodes.length) { $('#qcLineageList').html('无血缘关系'); return; }
            var h = '';
            nodes.forEach(function(nd) {
                var p = nd.properties || {};
                var rel = nd._lineageRel || '';
                h += '<div style="display:flex;align-items:center;gap:0.4rem;padding:0.25rem 0;border-bottom:1px solid var(--border);">'
                    + '<span style="color:#f59e0b;font-size:11px;min-width:70px;">' + escHtml(rel) + '</span>'
                    + '<span style="flex:1;font-size:12px;">' + escHtml(p.name || p.code || '#' + nd.snowflake_id) + '</span>'
                    + '<span style="color:var(--text-dim);font-size:11px;">' + escHtml(p.ont_type || (nd.labels || [])[0] || '') + '</span></div>';
            });
            $('#qcLineageList').html(h);
        } catch (e) {
            $('#qcLineageList').html('血缘关系加载失败: ' + escHtml(e.message));
        }
    }
}

async function loadNeighborhood(nodeId, center) {
    try {
        // 递归拉取下级节点（BFS，深度受 currentExpandDepth 控制，节点数受 currentVisibleNodes 限制）
        const seenIds = new Set();
        const nodeMap = {};   // id -> raw node data
        const edgeMap = {};   // edgeKey -> edge object
        const queue = [nodeId];
        let round = 0;
        const maxDepth = currentExpandDepth || 1;
        const maxNodes = currentVisibleNodes || 160;

        while (queue.length > 0 && round < maxDepth && Object.keys(nodeMap).length < maxNodes) {
            round++;
            const batch = queue.splice(0, Math.min(3, queue.length));
            const results = await Promise.allSettled(
                batch.map(id => api('/neighborhood/' + id + '?depth=1'))
            );

            for (const result of results) {
                if (result.status !== 'fulfilled') continue;
                const data = result.value;
                if (!data.node) continue;

                const cid = String(data.node.id);
                if (!nodeMap[cid]) {
                    nodeMap[cid] = data.node;
                    seenIds.add(cid);
                }

                for (const nb of (data.neighbors || [])) {
                    // 只查询该本体的下游特征本体（R_CONTAINS 包含），其他实体消失
                    const _et = (nb.edge && nb.edge.type) || '';
                    if (_et !== 'R_CONTAINS') continue;
                    const nid = String(nb.node_sf);
                    if (!seenIds.has(nid)) {
                        nodeMap[nid] = {
                            id: nb.node_sf,
                            labels: nb.labels || [],
                            properties: nb.properties || {},
                        };
                        seenIds.add(nid);
                        queue.push(nid);
                    }
                    if (nb.edge) {
                        const ekey = String(nb.edge.id || (nb.edge.source_id + '-' + nb.edge.target_id + '-' + nb.edge.type));
                        if (!edgeMap[ekey]) {
                            edgeMap[ekey] = {
                                id: ekey,
                                source: String(nb.edge.source_id ?? cid),
                                target: String(nb.edge.target_id ?? nid),
                                type: 'step',
                                markerEnd: { type: 'arrowclosed', color: '#64748b' },
                                style: { stroke: '#64748b' },
                                data: { type: nb.edge.type, props: nb.edge.properties || {} },
                            };
                        }
                    }
                }
            }
        }

        const allNodes = Object.values(nodeMap).map(toFlowNode);
        const allEdges = Object.values(edgeMap);
        // 按选中的展开方式布局
        _applyLayoutMode(allNodes, allEdges, nodeId, currentLayoutMode);
        if (_setNodes && _setEdges) {
            window._clearCanvas();
            _setNodes(allNodes);
            _setEdges(allEdges);
            _lastNeighborId = nodeId;
            const centerName = nodeMap[nodeId]?.properties?.name || nodeMap[nodeId]?.properties?.title || '#' + nodeId;
            document.getElementById('nodeCount').textContent =
                `节点: ${allNodes.length} | 边: ${allEdges.length} (子图: ${centerName})`;
            _updateQueryStats(allNodes.length, allEdges.length);
            // 中心节点
            var _centerNode = allNodes.find(function(n) { return String(n.id) === String(nodeId); });
            // 点击的节点排到左中、下游往右展开（center=false 时保持画布位置不动）
            if (center !== false) {
                if (_centerNode && rfInstance) {
                    rfInstance.setCenter(_centerNode.position.x + 400, _centerNode.position.y, { zoom: 1.5, duration: 0 });
                } else {
                    rfInstance?.fitView({ padding: 0.2, duration: 0 });
                }
            }
            // 打开中心节点详情侧边栏（刷新带 node_id / 点节点进入节点模式时都走这里）
            if (_centerNode) openNodeDetail(_centerNode);
        }
    } catch (e) { console.error('邻域查询失败:', e); }
}

/** 打开节点详情侧边栏（复用：onNodeClick / loadNeighborhood 都走这里） */
function openNodeDetail(node) {
    selectedNode = node;
    selectedEdge = null;
    sidebarMode = 'view';
    openSidebar();
}

async function searchNodes() {
    const kw = document.getElementById('searchInput')?.value?.trim();
    if (!kw) { alert('请输入搜索关键词'); return; }
    try {
        let searchUrl = '/search?keyword=' + encodeURIComponent(kw) + '&limit=30';
        if (currentDataMode === 'base') searchUrl += '&base_only=true';
        const results = await api(searchUrl);
        if (!results.length) { alert('未找到匹配节点'); return; }
        // 逐个加载详情（含关系）
        const allNodes = [];
        for (const n of results) {
            try {
                const detail = await api('/nodes/' + n.id);
                allNodes.push(detail);
            } catch (_) { allNodes.push(n); }
        }
        const ns = allNodes.map(toFlowNode);
        // 从节点详情 relationships 格式转 ReactFlow 边
        const es = [], seen = new Set();
        const nodeIdSet = new Set(allNodes.map(n => String(n.id)));
        for (const n of allNodes) {
            if (!n.relationships) continue;
            for (const r of n.relationships) {
                const edgeId = r.edge_id || (r.source_id + '-' + r.target_id + '-' + r.type);
                if (seen.has(edgeId)) continue;
                seen.add(edgeId);
                es.push({ id: String(edgeId), source: String(r.source_id), target: String(r.target_id), type: 'step', markerEnd: { type: 'arrowclosed', color: '#64748b' }, style: { stroke: '#64748b' }, data: { type: r.type, props: r.props } });
                // 将未在搜索结果中的关联节点加入节点列表
                if (r.related_id != null && !nodeIdSet.has(String(r.related_id))) {
                    nodeIdSet.add(String(r.related_id));
                    allNodes.push({
                        id: r.related_id,
                        labels: r.related_labels || [],
                        properties: r.related_props || {},
                    });
                }
            }
        }
        // 重新生成节点列表（含新增的关联节点）
        const allNS = allNodes.map(toFlowNode);
        // 直接更新 ReactFlow 画布
        if (_setNodes && _setEdges) {
            window._clearCanvas();
            _setNodes(allNS);
            _setEdges(es);
            document.getElementById('nodeCount').textContent =
                `节点: ${allNS.length} | 边: ${es.length} (搜索: ${kw})`;
              rfInstance?.fitView({ padding: 0.2, duration: 400 });
        }
    } catch (e) { alert('搜索失败: ' + e.message); }
}

async function clearSearch() {
    // 「清除」= 退出节点模式：去掉 node_id 参数，整页跳转恢复最原始状态
    var _u = new URL(window.location);
    if (_u.searchParams.has('node_id')) {
        _u.searchParams.delete('node_id');
        window.location.href = _u.toString();
        return;
    }
    // 无 node_id（全局模式）：仅清空搜索框 + 局部回到全局
    document.getElementById('searchInput').value = '';
    hideQueryCard();  // 内部清空 _lastNeighborId + loadAndRender 回到全局
    // 重置左侧本体分类筛选（当前为 stub，保留以兼容旧逻辑）
    if (typeof ontoFilter !== 'undefined' && ontoFilter && ontoFilter.filter) ontoFilter.filter.clear();
}

async function loadAndRender(ontType) {
    try {
        _lastNeighborId = null;
        // 读取左侧本体筛选状态
        if (!ontType) {
            var sel = ontoFilter.filter.getSelected();
            if (sel.length) ontType = sel.join(',');
        }
        const { nodes: nodeData, schema, edges: edgeData } = await loadData(ontType);
        schemaData = schema;
        // 默认按 level 数字排序（L0→L1→L2...），同层级按 name，让布局更规整
        nodeData.sort(function(a, b) {
            var la = parseInt(String((a.properties && a.properties.level) || '').replace(/\D/g, ''), 10) || 0;
            var lb = parseInt(String((b.properties && b.properties.level) || '').replace(/\D/g, ''), 10) || 0;
            if (la !== lb) return la - lb;
            return String((a.properties && a.properties.name) || '').localeCompare(String((b.properties && b.properties.name) || ''));
        });
        const ns = nodeData.map(toFlowNode);
        var nodeIds = new Set(ns.map(function(n) { return String(n.id); }));
        var es = edgesToFlow(edgeData || []).filter(function(e) { return nodeIds.has(e.source) && nodeIds.has(e.target); });
        // 按 level 分列 + 父子对齐（子节点垂直对齐到父节点）
        _applyLevelLayout(ns, es);
        if (_setNodes && _setEdges) {
            window._clearCanvas();
            _setNodes(ns);
            _setEdges(es);
            document.getElementById('nodeCount').textContent =
                `节点: ${ns.length} | 边: ${es.length}` + (ontType ? ` (${ontType})` : '');
              rfInstance?.fitView({ padding: 0.2, duration: 400 });
        }
        // 缓存全量节点（无过滤时）
        if (!ontType) _allNodeData = nodeData;
        // 刷新左侧本体分类统计（用全量数据，不受当前筛选影响）
        ontoFilter.loadFromNodes(_allNodeData.length ? _allNodeData : nodeData);
    } catch (e) { alert('加载失败: ' + e.message); }
}

// ====================================================================
// 侧边栏
// ====================================================================
const sidebarEl = document.getElementById('sidebar');
const sidebarContent = document.getElementById('sidebarBody');
const sidebarFooter = document.getElementById('sidebarFooter');

function openSidebar() { sidebarEl.classList.add('open'); sidebarFooter.innerHTML = ''; sidebarFooter.style.display = 'none'; renderSidebar(); }
function closeSidebar() {
    sidebarEl.classList.remove('open', 'wide');
    sidebarFooter.innerHTML = ''; sidebarFooter.style.display = 'none';
    selectedNode = null; selectedEdge = null;
}

function addEdgeSidebar() { GraphSidebar.prepareAddEdgeSidebar(); }

/**
 * 页面级边操作刷新回调 — 全系统统一命名 _edgeRefresh。
 * GraphSidebar 的 CRUD 方法（createEdge/insertNodeOnEdge 等）统一调此函数。
 */
function _edgeRefresh() {
    if (_lastNeighborId) { loadNeighborhood(_lastNeighborId); } else { loadAndRender(); }
}

function _moveBtnRowToFooter() {
    const body = document.getElementById('sidebarBody');
    const footer = document.getElementById('sidebarFooter');
    if (!body || !footer) return;
    const rows = body.querySelectorAll('.btn-row');
    if (rows.length > 0) {
        // Move the last btn-row to footer, remove others from body
        const last = rows[rows.length - 1];
        footer.innerHTML = last.innerHTML;
        footer.style.display = 'flex';
        last.remove();
        // Remove any remaining btn-rows
        body.querySelectorAll('.btn-row').forEach(r => r.remove());
    } else {
        footer.innerHTML = '';
        footer.style.display = 'none';
    }
}

function renderSidebar() {
    const s = sidebarContent;

    // 添加节点模式
    if (sidebarMode === 'add') {
        // 是否节点模式（创建下游本体）—— 全局模式下只能创建实体本体 M_ENTITY
        var _isChildMode = !!_createParentId;
        GraphSidebar.setTitle(_isChildMode ? '创建下游本体' : '创建实体本体');
        // 本体类型选择区：节点模式=下拉选子本体类型；全局模式=锁定实体本体
        var _typeSelectHtml;
        if (_isChildMode) {
            _typeSelectHtml = `
            <label>子本体类型 <span style="color:#ef4444;">*</span> <span style="color:var(--text-dim);font-weight:400;">(选择后自动加载模板字段)</span></label>
            <select id="newOntType" onchange="onOntTypeChange()">
                <option value="">-- 请选择 --</option>
            </select>`;
        } else {
            _typeSelectHtml = `
            <label>本体类型 <span style="color:var(--text-dim);font-weight:400;">(全局模式固定为实体本体)</span></label>
            <select id="newOntType" disabled style="opacity:0.6;cursor:not-allowed;background:var(--bg-input);">
                <option value="">实体本体 M_ENTITY</option>
            </select>
            <div style="font-size:0.7rem;color:var(--text-dim);margin-top:0.2rem;">全局模式下只能创建实体本体</div>`;
        }
        s.innerHTML = `
            ${_typeSelectHtml}
            <label>标签 <span style="color:var(--text-dim);font-weight:400;">(手动输入图数据库标签名)</span></label>
            <input id="newLabel" type="text" placeholder="如 Entity、Class、Property" value="Entity" />
            <div id="ontFields" style="margin-top:0.5rem;"></div>
            <div class="btn-row">
                <button onclick="createNode()">创建</button>
                <button onclick="closeSidebar()">取消</button>
            </div>`;

        // 异步加载本体类型列表到下拉框
        (async () => {
            try {
                const types = await fetchOntTypes();
                const $ontSel = $('#newOntType');
                if (_isChildMode) {
                    // 节点模式：只列出特征本体（排除实体本体 M_ENTITY），作为下游本体候选
                    types.filter(function(t) { return t.id !== 'M_ENTITY' && t.type_code !== 'M_ENTITY'; })
                        .forEach(function(t) {
                            $('<option>')
                                .val(t.id)
                                .text(`${t.name} (${t.type_code||'?'}) · ${t.field_count}字段`)
                                .appendTo($ontSel);
                        });
                } else {
                    // 全局模式：锁定实体本体 M_ENTITY，自动加载其字段
                    const entityType = types.find(function(t) { return t.id === 'M_ENTITY' || t.type_code === 'M_ENTITY'; });
                    if (entityType) {
                        // 只放一个实体本体 option，默认选中 → value 即 entityType.id
                        $ontSel.html(`<option value="${entityType.id}">实体本体 ${entityType.name} (M_ENTITY)</option>`);
                        onOntTypeChange();
                    }
                }
            } catch (e) { console.error('加载本体类型失败:', e); }
        })();
        return;
    }

    // 添加关系模式
    if (sidebarMode === 'add-edge') {
        // 关系类型下拉 — 中文名从数据库取
        const relTypes = schemaData.relationship_types?.length
            ? schemaData.relationship_types.map(t => {
                var zh = t.name || '';
                return `<option value="${t.code}">${zh ? zh + ' — ' : ''}${t.code}</option>`;
            }).join('')
            : '<option value="关联">关联</option>';
        const nodeOpts = _addEdgeNodes.map(n => {
            const name = n.properties?.name || n.properties?.title || '#' + n.id;
            return `<option value="${n.id}">#${n.id} ${name}</option>`;
        }).join('');
        GraphSidebar.setTitle('创建关系');
        s.innerHTML = `
            <label>源节点</label>
            <select id="edgeSource">${nodeOpts}</select>
            <label>目标节点</label>
            <select id="edgeTarget">${nodeOpts}</select>
            <label>关系类型</label>
            <select id="edgeType">${relTypes}</select>
            <hr style="border-color:rgba(0,212,255,0.1);margin:0.8rem 0;" />
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:0.4rem;">
                <h4 style="font-size:0.8rem;color:var(--text-dim);margin:0;">增加边属性</h4>
                <button onclick="addEdgePropRow()" style="font-size:0.65rem;padding:0.15rem 0.5rem;border:1px solid var(--accent);border-radius:3px;background:rgba(0,212,255,0.08);color:var(--accent);cursor:pointer;">+ 自定义</button>
            </div>
            <div id="edgePropsContainer" style="max-height:200px;overflow-y:auto;"></div>
            <div class="btn-row" style="margin-top:0.8rem;">
                <button onclick="GraphSidebar.createEdge(_edgeRefresh)">创建</button>
                <button onclick="closeSidebar()">取消</button>
                <button onclick="resetEdgeProps()" style="border-color:rgba(245,158,11,0.3);color:#f59e0b;">📋 标准属性</button>
            </div>`;
        return;
    }

    // 查看/编辑边属性（三层分组：BasicProps → ontoProps → DynamicProps）
    if (sidebarMode === 'view-edge' && selectedEdge) {
        const e = selectedEdge;
        var _canvasNodes = typeof _getNodes === 'function' ? _getNodes() : [];
        const srcName = _canvasNodes.find(n => String(n.id) === String(e.source))?.data?.props?.name || '#' + e.source;
        const tgtName = _canvasNodes.find(n => String(n.id) === String(e.target))?.data?.props?.name || '#' + e.target;
        var _edgeRefresh = 'if (_lastNeighborId) { loadNeighborhood(_lastNeighborId); } else { loadAndRender(); }';
        GraphSidebar.renderEdgeDetail(e, srcName, tgtName, { afterSaveEdge: _edgeRefresh, afterDeleteEdge: _edgeRefresh });
        return;
    }

    // 在边上插入节点模式
    if (sidebarMode === 'insert-node' && selectedEdge) {
        GraphSidebar.setTitle('⚡ 边上插入节点');
        const e = selectedEdge;
        const labels = schemaData.labels.length ? schemaData.labels : ['Entity', 'Class', 'Property', 'Type', 'Patrol', 'Individual'];
        const relTypes = schemaData.relationship_types?.length
            ? schemaData.relationship_types.map(t => `<option value="${t.code}">${(t.name ? t.name + ' — ' : '')}${t.code}</option>`).join('')
            : '<option value="关联">关联</option><option value="移动">移动</option><option value="包含">包含</option>';
        s.innerHTML = `
            <div style="background:rgba(0,212,255,0.06);padding:0.5rem;border-radius:4px;margin-bottom:0.6rem;font-size:0.75rem;">
                <div><b>上端:</b> #${e.source} → <b style="color:#f59e0b;">[新节点]</b> → #${e.target}</div>
            </div>
            <label>上端关系类型</label>
            <input id="upperRelType" list="relTypesUpper" placeholder="源→新节点" value="${e.data?.type || e.label || '关联'}" />
            <datalist id="relTypesUpper">${relTypes}</datalist>
            <div class="tech-line"></div>
            <label>新节点标签</label>
            <select id="midLabel">${labels.map(l => `<option value="${l}">${l}</option>`).join('')}</select>
            <label>新节点名称</label>
            <input id="midName" placeholder="节点名称" />
            <label>新节点编码</label>
            <input id="midCode" placeholder="可选编码" />
            <label style="display:flex;justify-content:space-between;align-items:center;">
                节点属性 <button onclick="addPropRow()" style="font-size:0.7rem;padding:0.1rem 0.4rem;">＋</button>
            </label>
            <div id="propRows"></div>
            <div class="tech-line"></div>
            <label>下端关系类型</label>
            <input id="lowerRelType" list="relTypesLower" placeholder="新节点→目标" value="${e.data?.type || e.label || '关联'}" />
            <datalist id="relTypesLower">${relTypes}</datalist>
            <div class="btn-row">
                <button onclick="GraphSidebar.insertNodeOnEdge(_edgeRefresh)" style="background:var(--accent);color:#000;font-weight:600;">插入</button>
                <button onclick="closeSidebar()">取消</button>
            </div>`;
        return;
    }

    // 查看节点模式
    if (selectedNode) {
        GraphSidebar.renderNodeDetail(selectedNode, {
            saveFn: 'GraphSidebar.saveNodeProps',
            deleteFn: 'deleteSelected',
        });
        setTimeout(function() { _moveBtnRowToFooter(); }, 100);
        return;
    }

    // 场景管理
    if (sidebarMode === 'sceneManager') {
        s.innerHTML = '<div style="text-align:center;padding:2rem;color:var(--text-dim);"><div class="ot-spinner" style="margin:0 auto 0.6rem;"></div>加载场景列表...</div>';
        renderSceneManager();
        return;
    }

    _moveBtnRowToFooter();
}

// ====================================================================
// 关系属性 — 增加边属性 & 动态编辑
// ====================================================================

// STandARD_EDGE_PROPS 已迁移到 GraphSidebar.STandARD_EDGE_PROPS（deprecated，过渡用）
const STandARD_EDGE_PROPS = GraphSidebar.STandARD_EDGE_PROPS;

function addEdgePropRow(key, val, placeholder) {
    const container = document.getElementById('edgePropsContainer');
    if (!container) return;
    placeholder = placeholder || '属性值';
    const row = document.createElement('div');
    row.className = 'edge-prop-row';
    row.style.cssText = 'display:flex;gap:0.3rem;margin-bottom:0.3rem;align-items:center;';
    row.innerHTML = `
        <input type="text" class="ep-key" value="${escHtml(key||'')}" placeholder="属性名" style="flex:1;font-size:0.72rem;padding:0.25rem 0.4rem;background:rgba(0,212,255,0.04);border:1px solid var(--border);border-radius:3px;color:var(--text);outline:none;" />
        <span style="color:var(--text-dim);font-size:0.6rem;">=</span>
        <input type="text" class="ep-val" value="${escHtml(val||'')}" placeholder="${escHtml(placeholder)}" style="flex:2;font-size:0.72rem;padding:0.25rem 0.4rem;background:rgba(0,212,255,0.04);border:1px solid var(--border);border-radius:3px;color:var(--text);outline:none;" />
        <button onclick="this.closest('.edge-prop-row').remove()" style="font-size:0.6rem;padding:0.15rem 0.35rem;border:1px solid rgba(239,68,68,0.3);border-radius:3px;background:transparent;color:#ef4444;cursor:pointer;" title="移除">✕</button>`;
    container.appendChild(row);
}

function resetEdgeProps() {
    const container = document.getElementById('edgePropsContainer');
    if (!container) return;
    container.innerHTML = '';
    STandARD_EDGE_PROPS.forEach(p => addEdgePropRow(p.key, p.value, p.desc));
}

async function onOntTypeChange() {
    const modelId = document.getElementById('newOntType')?.value;
    const container = document.getElementById('ontFields');
    if (!container) return;

    if (!modelId) {
        container.innerHTML = '';
        return;
    }

    container.innerHTML = '<div style="color:var(--text-dim);font-size:0.75rem;padding:0.5rem 0;">⏳ 加载字段...</div>';
    try {
        const fields = await GraphSidebar.fetchInheritedFields(modelId);
        if (!fields || fields.length === 0) {
            container.innerHTML = '<div style="color:var(--text-dim);font-size:0.75rem;">该类型无定义字段</div>';
            return;
        }
        // 自动填标签为对应图数据库 label
        const types = _ontTypesCache || [];
        const selType = types.find(t => t.id === modelId);
        const labelEl = document.getElementById('newLabel');
        if (labelEl && selType) {
            const mapped = ONT_TYPE_LABEL_MAP[selType.type_code] || 'Entity';
            labelEl.value = mapped;
        }

        let html = '<div class="tech-line" style="margin:0.3rem 0;"></div>';
        html += `<div style="font-size:0.7rem;color:var(--accent);margin-bottom:0.4rem;">📋 模板字段 (${fields.length} 个)</div>`;

        // 所有字段按顺序渲染，系统自动生成字段不显示
        fields.forEach(f => {
            if (f.code === 'id' || f.code === 'create_time' || f.code === 'update_time'
                || f.code === 'snowflake_id' || f.code === 'source_id' || f.code === 'copy_version') return;
            const required = f.required === '1';
            const placeholder = f.default ? ` placeholder="${escHtml(f.default).replace(/"/g, '&quot;')}"` : '';
            const title = f.desc ? ` title="${escHtml(f.desc).replace(/"/g, '&quot;')}"` : '';
            // type 字段自动填入本体类型的 type_code，不可修改
            if (f.code === 'type') {
                const typeCode = selType?.type_code || '';
                html += `
                <label style="font-size:0.7rem;">${escHtml(f.name)} <code style="font-size:0.6rem;">${escHtml(f.code)}</code></label>
                <input id="ontField_type" value="${escHtml(typeCode)}" readonly style="margin-bottom:0.2rem;font-size:0.78rem;background:var(--bg-input);cursor:not-allowed;" title="由本体类型自动带入" />`;
                return;
            }
            html += `
            <label style="font-size:0.7rem;">${escHtml(f.name)} <code style="font-size:0.6rem;">${escHtml(f.code)}</code>${required ? ' <span style="color:#ef4444;">*</span>' : ''}</label>
            <input id="ontField_${escHtml(f.code)}"${placeholder}${title} style="margin-bottom:0.2rem;font-size:0.78rem;" />`;
        });

        container.innerHTML = html;
    } catch (e) {
        container.innerHTML = `<div style="color:#ef4444;font-size:0.75rem;">加载字段失败: ${escHtml(e.message)}</div>`;
    }
}

async function createNode() {
    const label = document.getElementById('newLabel')?.value || 'Entity';
    const ontType = document.getElementById('newOntType')?.value;
    if (!ontType) { alert('请选择本体类型'); return; }

    const props = {};
    if (ontType) props.ont_type = ontType;

    // 收集本体模板字段值（name/code 等从模板字段中取）
    const fieldContainer = document.getElementById('ontFields');
    if (fieldContainer) {
        const inputs = fieldContainer.querySelectorAll('input[id^="ontField_"]');
        inputs.forEach(inp => {
            const fieldCode = inp.id.replace('ontField_', '');
            const val = inp.value.trim();
            if (val) props[fieldCode] = val;
            else if (inp.placeholder) props[fieldCode] = inp.placeholder;
        });
        // 兜底：未渲染字段区时尝试从 select 本身取值
        if (inputs.length === 0 && ontType) {
            // 需要重新加载字段后再创建
            alert('模板字段尚未加载，请先选择本体类型加载字段');
            return;
        }
    }

    if (!props.name) { alert('名称 (name) 为必填字段'); return; }

    try {
        var newNode = await GraphCRUD.createNode(label, props);
        // 节点模式下：建 R_CONTAINS 边，把新节点挂到当前聚焦节点下游
        if (_createParentId) {
            await GraphCRUD.createEdge(_createParentId, newNode.id, 'R_CONTAINS', {});
        }
        closeSidebar();
        if (_createParentId) {
            // 节点模式：重新展开当前节点邻域，展示新增的下游本体
            loadNeighborhood(_createParentId);
        } else {
            // 全局模式：直接追加到画布，不刷新全页
            var flowNode = toFlowNode(newNode);
            _setNodes(function(prev) { return prev.concat(flowNode); });
        }
    } catch (e) { alert('创建失败: ' + e.message); }
}

async function updateNode(id) {
    if (!selectedNode) return;
    const oldProps = selectedNode.data?.props || {};

    const props = {};
    // 保留受保护字段不变
    for (const key of ['id', 'code', 'type', 'create_time', 'update_time']) {
        if (oldProps[key] !== undefined) props[key] = oldProps[key];
    }
    // name 可编辑，从 protected 区域读取
    const nameEl = document.getElementById('detail_name');
    props.name = nameEl?.value?.trim() || oldProps.name;
    if (!props.name) { alert('名称不能为空'); return; }

    // 收集业务属性
    const rows = document.querySelectorAll('#propRows > div');
    rows.forEach(row => {
        var k = row.querySelector('.prop-key')?.value?.trim();
        var v = row.querySelector('.prop-val')?.value?.trim() || '';
        if (k) { props[k] = v; }
    });
    // 收集本体通用属性（只能改值，key 为只读）
    const techRows = document.querySelectorAll('#techPropRows input[data-tech-key]');
    techRows.forEach(inp => {
        props[inp.getAttribute('data-tech-key')] = inp.value.trim();
    });
    try { await GraphCRUD.updateNode(id, props); closeSidebar(); loadAndRender(); }
    catch (e) { alert('更新失败: ' + e.message); }
}

function addPropRow(key, val) {
    const container = document.getElementById('propRows');
    if (!container) return;
    var cname = (typeof _l === 'function') ? _l(key || '') : (key || '');
    const div = document.createElement('div');
    div.style.cssText = 'display:flex;gap:0.3rem;margin-bottom:0.3rem;align-items:center;';
    div.innerHTML = `<span style="min-width:80px;font-size:0.72rem;color:var(--text);flex-shrink:0;">${escHtml(cname)}</span>
        <input class="prop-key" placeholder="属性名" value="${escHtml(key || '')}" style="flex:1;min-width:0;font-size:0.72rem;padding:0.25rem 0.4rem;background:var(--bg-input);border:1px solid var(--border);border-radius:3px;color:var(--text);outline:none;" />
        <input class="prop-val" placeholder="值" value="${escHtml(String(val || ''))}" style="flex:1;min-width:0;font-size:0.72rem;padding:0.25rem 0.4rem;background:var(--bg-input);border:1px solid var(--border);border-radius:3px;color:var(--text);outline:none;" />
        <button onclick="removePropRow(this)" style="flex:0 0 auto;font-size:0.7rem;padding:0.1rem 0.4rem;">✕</button>`;
    container.insertBefore(div, container.firstChild);
}

function removePropRow(btn) { btn.parentElement.remove(); }


// ====================================================================
// 场景管理
// ====================================================================
const SCENE_API = '/api/v1/scenes';

function showSceneManager() {
    selectedNode = null;
    selectedEdge = null;
    sidebarMode = 'sceneManager';
    sidebarEl.classList.add('wide');
    openSidebar();
}

async function loadScenes() {
    try {
        const r = await fetch(SCENE_API);
        if (!r.ok) throw new Error((await r.json()).detail || r.statusText);
        return await r.json();
    } catch (e) { alert('加载场景失败: ' + e.message); return []; }
}

async function renderSceneManager() {
    const s = sidebarContent;
    const scenes = await loadScenes();
    const listHtml = scenes.length === 0
        ? '<div style="text-align:center;padding:2rem;color:var(--text-dim);">暂无场景，点击上方按钮创建</div>'
        : scenes.map(sc => {
            const isSystem = sc.scene_is_system === '1';
            return `<div class="scene-card" style="background:rgba(6,10,24,0.6);border:1px solid ${isSystem?'rgba(124,58,237,0.3)':'var(--border)'};border-radius:8px;padding:0.8rem 1rem;margin-bottom:0.5rem;display:flex;align-items:center;justify-content:space-between;gap:0.8rem;">
                <div style="flex:1;min-width:0;">
                    <div style="display:flex;align-items:center;gap:0.5rem;margin-bottom:0.2rem;">
                        <span style="font-weight:600;color:var(--text);font-size:0.9rem;">${sc.name}</span>
                        ${isSystem ? '<span style="font-size:0.6rem;padding:0.1rem 0.4rem;border-radius:3px;background:rgba(124,58,237,0.2);color:var(--accent2);">🔒 系统预设</span>' : ''}
                    </div>
                    <div style="font-size:0.72rem;color:var(--text-dim);">
                        <code style="font-size:0.68rem;">${sc.id}</code>
                        ${sc.scene_desc ? ` · ${sc.scene_desc}` : ''}
                    </div>
                    <div style="font-size:0.65rem;color:var(--text-dim);margin-top:0.2rem;">创建: ${(sc.create_time||'').substring(0,16)}</div>
                </div>
                ${isSystem
                    ? '<span style="font-size:0.68rem;color:var(--text-dim);opacity:0.5;white-space:nowrap;">系统保护</span>'
                    : `<div style="display:flex;gap:0.3rem;flex-shrink:0;">
                        <button onclick="editSceneForm('${sc.id}')" style="font-size:0.7rem;padding:0.25rem 0.6rem;">✏ 编辑</button>
                        <button onclick="deleteSceneConfirm('${sc.id}','${sc.name}')" style="font-size:0.7rem;padding:0.25rem 0.6rem;border-color:#ef4444;color:#ef4444;">✕</button>
                    </div>`}
            </div>`;
        }).join('');

    s.innerHTML = `
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:1rem;">
            <h3 style="margin:0;">📋 场景管理</h3>
            <span style="font-size:0.7rem;color:var(--text-dim);">${scenes.length} 个场景</span>
        </div>
        <button class="btn" onclick="showCreateSceneForm()" style="width:100%;margin-bottom:1rem;">＋ 新建场景</button>
        <div class="tech-line" style="margin:0.6rem 0;"></div>
        ${listHtml}`;
}

function showCreateSceneForm() {
    const s = sidebarContent;
    s.innerHTML = `
        <h3>📋 新建场景</h3>
        <div class="tech-line" style="margin:0.6rem 0;"></div>
        <label>场景ID <span style="color:#ef4444;">*</span></label>
        <input id="s-id" placeholder="唯一ID，如 SCENE_DEFENSE" maxlength="32" />
        <label>场景名称 <span style="color:#ef4444;">*</span></label>
        <input id="s-name" placeholder="场景名称" maxlength="100" />
        <label>场景描述</label>
        <textarea id="s-desc" rows="3" placeholder="描述这个场景的用途和范围" style="resize:vertical;"></textarea>
        <div class="tech-line" style="margin:0.8rem 0;"></div>
        <div class="btn-row">
            <button onclick="createScene()" style="flex:1;">✅ 创建场景</button>
            <button onclick="renderSceneManager()">← 返回列表</button>
        </div>`;
}

async function createScene() {
    const id = document.getElementById('s-id')?.value?.trim();
    const name = document.getElementById('s-name')?.value?.trim();
    if (!id || !name) { alert('场景ID和名称不能为空'); return; }
    const desc = document.getElementById('s-desc')?.value?.trim() || '';
    try {
        const r = await fetch(SCENE_API, {
            method: 'POST',
            headers: {'Content-Type':'application/json'},
            body: JSON.stringify({id, name: name, scene_desc: desc}),
        });
        if (!r.ok) { const d = await r.json(); throw new Error(d.detail || r.statusText); }
        await renderSceneManager();
    } catch (e) { alert('创建失败: ' + e.message); }
}

async function editSceneForm(sceneId) {
    try {
        const r = await fetch(`${SCENE_API}/${encodeURIComponent(sceneId)}`);
        if (!r.ok) throw new Error('加载失败');
        const sc = await r.json();
        const isSystem = sc.scene_is_system === '1';
        const s = sidebarContent;
        s.innerHTML = `
            <h3>✏ 编辑场景</h3>
            <div class="tech-line" style="margin:0.6rem 0;"></div>
            <label>场景ID</label>
            <input value="${sc.id}" readonly style="opacity:0.6;background:var(--bg-input);" />
            <label>场景名称 ${isSystem ? '<span style="color:#7c3aed;font-size:0.7rem;">🔒 系统预设</span>' : '<span style="color:#ef4444;">*</span>'}</label>
            <input id="s-name" value="${sc.name}" maxlength="100" ${isSystem ? 'readonly style="opacity:0.6;background:var(--bg-input);"' : ''} />
            <label>场景描述</label>
            <textarea id="s-desc" rows="3" style="resize:vertical;" ${isSystem ? 'readonly style="opacity:0.6;background:var(--bg-input);"' : ''}>${sc.scene_desc||''}</textarea>
            <div style="font-size:0.7rem;color:var(--text-dim);margin-top:0.3rem;">
                类型: <span style="color:${isSystem?'#c4b5fd':'#22c55e'};">${isSystem ? '🔒 系统预设 · 不可删改' : '📝 自定义场景'}</span> &nbsp;|&nbsp;
                创建: ${(sc.create_time||'').substring(0,16)}
            </div>
            <div class="tech-line" style="margin:0.8rem 0;"></div>
            <div class="btn-row">
                ${isSystem
                    ? '<span style="color:var(--text-dim);font-size:0.75rem;flex:1;">系统预设场景不可修改，仅可查看</span>'
                    : `<button onclick="updateScene('${sc.id}')" style="flex:1;">💾 保存修改</button>
                       <button onclick="deleteSceneConfirm('${sc.id}','${sc.name}')" style="border-color:#ef4444;color:#ef4444;">🗑 删除</button>`}
                <button onclick="renderSceneManager()">← 返回列表</button>
            </div>`;
    } catch (e) { alert('加载场景详情失败: ' + e.message); }
}

async function updateScene(sceneId) {
    const name = document.getElementById('s-name')?.value?.trim();
    if (!name) { alert('名称不能为空'); return; }
    const desc = document.getElementById('s-desc')?.value?.trim() || '';
    try {
        const r = await fetch(`${SCENE_API}/${encodeURIComponent(sceneId)}`, {
            method: 'PUT',
            headers: {'Content-Type':'application/json'},
            body: JSON.stringify({name: name, scene_desc: desc}),
        });
        if (!r.ok) { const d = await r.json(); throw new Error(d.detail || r.statusText); }
        await renderSceneManager();
    } catch (e) { alert('更新失败: ' + e.message); }
}

function deleteSceneConfirm(sceneId, name) {
    if (!confirm(`确定删除场景 "${name}" (${sceneId}) 吗？`)) return;
    fetch(`${SCENE_API}/${encodeURIComponent(sceneId)}?soft=true`, {method:'DELETE'})
        .then(async r => {
            if (!r.ok) { const d = await r.json(); throw new Error(d.detail || r.statusText); }
            await renderSceneManager();
        })
        .catch(e => alert('删除失败: ' + e.message));
}

// ====================================================================
// 节点历史
// ====================================================================

async function loadNodeHistory(nodeId) {
    const section = document.getElementById('historySection');
    if (!section) return;
    try {
        const r = await fetch(`${API}/nodes/${nodeId}/history`);
        if (!r.ok) throw new Error('加载失败');
        const records = await r.json();
        if (!records || records.length === 0) {
            section.innerHTML = '<h4 style="font-size:0.8rem;color:var(--accent);margin-bottom:0.4rem;">📜 历史版本</h4><div style="font-size:0.7rem;color:var(--text-dim);text-align:center;padding:0.5rem;">暂无历史记录</div>';
            return;
        }
        const ACTION_LABELS = { create: '创建', update: '更新', delete: '删除', edge_create: '创建关系', edge_delete: '删除关系' };
        const ACTION_COLORS = { create: '#22c55e', update: '#f59e0b', delete: '#ef4444', edge_create: '#3b82f6', edge_delete: '#ef4444' };
        let html = '<h4 style="font-size:0.8rem;color:var(--accent);margin-bottom:0.4rem;">📜 历史版本 (' + records.length + ')</h4>';
        html += '<div style="max-height:200px;overflow-y:auto;" id="historyList">';
        for (let i = 0; i < records.length; i++) {
            const rec = records[i];
            let ctx = {};
            try { ctx = typeof rec.context === 'string' ? JSON.parse(rec.context) : (rec.context || {}); } catch (_) {}
            const action = ctx.action || '?';
            const color = ACTION_COLORS[action] || '#9ca18c';
            const label = ACTION_LABELS[action] || action;
            const time = (rec.create_time || '').substring(0, 16);
            let detail = '';
            if (action === 'create') {
                detail = '标签: ' + (ctx.label || '—');
            } else if (action === 'update') {
                const changed = Object.keys(ctx.new_props || {}).filter(k => JSON.stringify(ctx.new_props[k]) !== JSON.stringify((ctx.old_props||{})[k]));
                detail = '变更: ' + (changed.length > 0 ? changed.slice(0, 4).join(', ') : '—');
            } else if (action === 'delete') {
                detail = '已删除快照';
            } else if (action === 'edge_create') {
                detail = '关系: ' + (ctx.rel_type || '—') + ' → #' + (ctx.target_id || '?');
            } else if (action === 'edge_delete') {
                detail = '删除关系: ' + (ctx.rel_type || '—');
            }
            // 缓存历史数据
            if (!window._historyCache) window._historyCache = {};
            window._historyCache[rec.id] = { rec, ctx, action, time, label };
            html += `<div class="history-row" data-rec-id="${rec.id}" style="display:flex;align-items:flex-start;gap:0.5rem;padding:0.35rem 0;border-bottom:1px solid var(--border);font-size:0.7rem;cursor:pointer;border-radius:4px;" title="点击查看详情">
                <span style="display:inline-block;width:6px;height:6px;border-radius:50%;background:${color};margin-top:0.3rem;flex-shrink:0;"></span>
                <div style="flex:1;min-width:0;">
                    <span style="color:${color};font-weight:600;">${label}</span>
                    <span style="color:var(--text-dim);font-size:0.65rem;"> · ${time}</span>
                    <div style="color:var(--text-dim);">${detail}</div>
                </div>
                <span style="font-size:0.6rem;color:var(--text-dim);opacity:0.5;flex-shrink:0;">▶</span>
            </div>`;
        }
        html += '</div>';
        section.innerHTML = html;

        // 缓存数据先存，再绑事件
        section.querySelectorAll('.history-row').forEach(row => {
            row.onclick = function() {
                showHistoryDetail(this.getAttribute('data-rec-id'));
            };
        });
    } catch (e) {
        section.innerHTML = '<h4 style="font-size:0.8rem;color:var(--accent);margin-bottom:0.4rem;">📜 历史版本</h4><div style="font-size:0.7rem;color:#ef4444;">加载失败</div>';
    }
}

function showHistoryDetail(recId) {
    if (!window._historyCache || !window._historyCache[recId]) return;
    const { ctx, action, time, label } = window._historyCache[recId];

    // 高亮当前选中行
    document.querySelectorAll('.history-row').forEach(el => el.style.background = '');
    const clicked = document.querySelector(`.history-row[data-rec-id="${recId}"]`);
    if (clicked) clicked.style.background = 'rgba(0,212,255,0.08)';

    let bodyHtml = '';
    if (action === 'update') {
        const oldProps = ctx.old_props || {};
        const newProps = ctx.new_props || {};
        const allKeys = [...new Set([...Object.keys(oldProps), ...Object.keys(newProps)])];
        bodyHtml = `<div style="color:var(--accent);margin-bottom:0.5rem;font-weight:600;">📝 更新详情 · ${time}</div>`;
        bodyHtml += '<table style="width:100%;font-size:0.72rem;border-collapse:collapse;">';
        bodyHtml += '<thead><tr style="color:var(--text-dim);font-size:0.65rem;border-bottom:1px solid var(--border);"><th style="text-align:left;padding:4px 6px;">字段</th><th style="text-align:left;padding:4px 6px;">旧值</th><th style="text-align:left;padding:4px 6px;">新值</th></tr></thead><tbody>';
        for (const k of allKeys) {
            const ov = oldProps[k] !== undefined ? String(oldProps[k] ?? '') : '';
            const nv = newProps[k] !== undefined ? String(newProps[k] ?? '') : '';
            const changed = JSON.stringify(oldProps[k]) !== JSON.stringify(newProps[k]);
            bodyHtml += `<tr style="${changed ? 'background:rgba(245,158,11,0.08);' : ''}border-bottom:1px solid var(--border);">
                <td style="padding:4px 6px;color:var(--accent);"><code style="font-size:0.65rem;">${escHtml(k)}</code></td>
                <td style="padding:4px 6px;color:${changed ? '#ef4444' : '#888'};${changed ? 'text-decoration:line-through;' : ''}max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${escHtml(ov)}">${escHtml(ov).substring(0,50) || '—'}</td>
                <td style="padding:4px 6px;color:${changed ? '#22c55e' : '#888'};max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${escHtml(nv)}">${escHtml(nv).substring(0,50) || '—'}</td>
            </tr>`;
        }
        bodyHtml += '</tbody></table>';
    } else {
        bodyHtml = `<div style="color:var(--accent);margin-bottom:0.5rem;font-weight:600;">📋 ${label} · ${time}</div>`;
        bodyHtml += `<pre style="white-space:pre-wrap;word-break:break-all;color:#c0c8e0;font-size:0.72rem;margin:0;max-height:50vh;overflow-y:auto;">${escHtml(JSON.stringify(ctx, null, 2))}</pre>`;
    }

    // 移除旧弹窗
    const old = document.getElementById('historyModal');
    if (old) old.remove();

    const modal = document.createElement('div');
    modal.id = 'historyModal';
    modal.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,0.65);z-index:300;display:flex;align-items:center;justify-content:center;';
    modal.innerHTML = `
        <div style="background:var(--bg-modal);border:1px solid rgba(0,212,255,0.25);border-radius:10px;padding:1.2rem;max-width:550px;width:92%;max-height:75vh;overflow-y:auto;box-shadow:0 8px 40px rgba(0,0,0,0.5);">
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:0.8rem;">
                <h4 style="margin:0;color:var(--text);font-size:0.9rem;">${label} 详情</h4>
                <button onclick="document.getElementById('historyModal').remove()" style="background:none;border:none;color:var(--text-dim);font-size:1.2rem;cursor:pointer;line-height:1;">✕</button>
            </div>
            ${bodyHtml}
            <div style="text-align:right;margin-top:0.8rem;">
                <button onclick="document.getElementById('historyModal').remove()" style="font-size:0.75rem;padding:0.3rem 1rem;">关闭</button>
            </div>
        </div>`;
    document.body.appendChild(modal);
    modal.addEventListener('click', function(e) { if (e.target === modal) modal.remove(); });
}

// 在 renderSidebar() 中增加场景管理 + 执行动作模式
const _originalRenderSidebar = renderSidebar;
renderSidebar = function() {
    if (sidebarMode === 'sceneManager') {
        renderSceneManager();
        return;
    }
    if (sidebarMode === 'executionLog') {
        renderExecutionLog();
        return;
    }
    _originalRenderSidebar();
};

// ═══ 左侧本体类型筛选 - TypeFilterCard 组件（共享函数） ═══
var ontoFilter = _ontol.TypeFilter.createOntoFilter({
    containerId: 'typeFilterPanel',
    onChange: function(selected) {
        loadAndRender(selected.length ? selected.join(',') : undefined);
    },
});

// [FEAT] 颜色图例（共享函数）
_ontol.TypeFilter.renderColorLegend('colorLegendDropdown');

// ====================================================================
// 执行动作 — AI 修改日志
// ====================================================================
function showExecutionLog() {
    selectedNode = null;
    selectedEdge = null;
    sidebarMode = 'executionLog';
    sidebarEl.classList.add('wide');
    openSidebar();
}

async function loadExecutionLogs(page) {
    page = page || 0;
    // 调 Alpine 通用 API 获取模型修改日志列表
    try {
        var r = await $.ajax({
            url: '/api/v1/alpine/model-change-logs?limit=30&offset=' + (page * 30) + '&order_by=create_time&order_dir=desc',
            method: 'GET',
        });
        return r.rows || [];
    } catch (e) {
        console.error('加载修改日志失败:', e);
        return [];
    }
}

async function loadExecutionLogDetails(logId) {
    // 调 Alpine 通用 API 获取明细
    try {
        var r = await $.ajax({
            url: '/api/v1/alpine/model-change-details?limit=200&offset=0&search=' + encodeURIComponent(logId) + '&search_keys=log_id&order_by=sort_order&order_dir=asc',
            method: 'GET',
        });
        return r.rows || [];
    } catch (e) {
        console.error('加载修改明细失败:', e);
        return [];
    }
}

async function renderExecutionLog() {
    var s = sidebarContent;
    var logs = await loadExecutionLogs(0);
    var changeTypeMap = { '00': '<span class="chg-badge chg-added">新增</span>', '01': '<span class="chg-badge chg-modified">修改</span>', '02': '<span class="chg-badge chg-removed">删除</span>' };

    var listHtml = logs.length === 0
        ? '<div style="text-align:center;padding:2rem;color:var(--text-dim);">暂无 AI 修改记录<br><span style="font-size:0.7rem;">通过 AI 对话修改图数据后会自动记录</span></div>'
        : logs.map(function(log) {
            return '<div class="scene-card exe-log-card" data-log-id="' + escHtml(log.id) + '" style="background:var(--bg-card);border:1px solid var(--border);border-radius:8px;padding:0.8rem 1rem;margin-bottom:0.5rem;cursor:pointer;transition:border-color 0.2s;">'
                + '<div style="display:flex;align-items:center;justify-content:space-between;gap:0.8rem;">'
                + '<div style="flex:1;min-width:0;">'
                + '<div style="display:flex;align-items:center;gap:0.5rem;margin-bottom:0.2rem;">'
                + '<span style="font-weight:600;color:var(--text);font-size:0.9rem;">' + escHtml(log.name || '未命名') + '</span>'
                + (changeTypeMap[log.change_type] || '')
                + '</div>'
                + '<div style="font-size:0.72rem;color:var(--text-dim);">'
                + (log.model_name ? '模型: <span style="color:var(--accent);">' + escHtml(log.model_name) + '</span> · ' : '')
                + (log.description ? escHtml(log.description.substring(0, 60) + (log.description.length > 60 ? '...' : '')) : '无说明')
                + '</div>'
                + '<div style="font-size:0.65rem;color:var(--text-dim);margin-top:0.2rem;">'
                + '创建: ' + (log.create_time || '').substring(0, 16)
                + (log.create_user ? ' · ' + escHtml(log.create_user) : '')
                + '</div>'
                + '</div>'
                + '<span style="font-size:0.6rem;color:var(--text-dim);opacity:0.5;flex-shrink:0;">▶</span>'
                + '</div>'
                + '<div class="exe-detail-wrap" style="display:none;margin-top:0.5rem;padding-top:0.5rem;border-top:1px solid var(--border);"></div>'
                + '</div>';
        }).join('');

    s.innerHTML = ''
        + '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:1rem;">'
        + '<h3 style="margin:0;">📋 执行动作</h3>'
        + '<button onclick="renderExecutionLog()" style="font-size:0.7rem;padding:0.25rem 0.6rem;">🔄 刷新</button>'
        + '</div>'
        + '<div class="tech-line" style="margin:0.6rem 0;"></div>'
        + '<div id="exeLogList">' + listHtml + '</div>';

    // 绑定点击事件 — 展开/折叠明细
    $('#exeLogList').off('click', '.exe-log-card').on('click', '.exe-log-card', async function() {
        var card = this;
        var detailWrap = card.querySelector('.exe-detail-wrap');
        // 如果已展开，折叠
        if (detailWrap.style.display !== 'none') {
            detailWrap.style.display = 'none';
            return;
        }
        // 展开并加载明细
        var logId = card.getAttribute('data-log-id');
        detailWrap.innerHTML = '<div style="text-align:center;padding:0.5rem;color:var(--text-dim);">⏳ 加载明细...</div>';
        detailWrap.style.display = 'block';
        var details = await loadExecutionLogDetails(logId);
        if (!details || details.length === 0) {
            detailWrap.innerHTML = '<div style="text-align:center;padding:0.5rem;color:var(--text-dim);font-size:0.72rem;">暂无明细</div>';
        } else {
            var tbody = details.map(function(d) {
                return '<tr>'
                    + '<td style="color:var(--accent);">' + escHtml(d.field_label || d.field_name || '—') + '</td>'
                    + '<td style="color:#ef4444;max-width:180px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="' + escHtml(d.old_value || '') + '">' + escHtml((d.old_value || '(空)').substring(0, 60)) + '</td>'
                    + '<td style="color:#22c55e;max-width:180px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="' + escHtml(d.new_value || '') + '">' + escHtml((d.new_value || '(空)').substring(0, 60)) + '</td>'
                    + '<td>' + _changeKindBadge(d.change_kind) + '</td>'
                    + '</tr>';
            }).join('');
            detailWrap.innerHTML = '<table style="width:100%;border-collapse:collapse;font-size:0.72rem;">'
                + '<thead><tr style="color:var(--text-dim);font-size:0.65rem;border-bottom:1px solid var(--border);">'
                + '<th style="text-align:left;padding:4px 6px;">字段</th>'
                + '<th style="text-align:left;padding:4px 6px;">旧值</th>'
                + '<th style="text-align:left;padding:4px 6px;">新值</th>'
                + '<th style="text-align:left;padding:4px 6px;">变更</th>'
                + '</tr></thead><tbody>' + tbody + '</tbody></table>';
        }
    });

    // 悬停高亮
    $('#exeLogList').off('mouseenter mouseleave', '.exe-log-card')
        .on('mouseenter', '.exe-log-card', function() { this.style.borderColor = 'rgba(0,212,255,0.35)'; })
        .on('mouseleave', '.exe-log-card', function() { this.style.borderColor = 'var(--border)'; });
}

function _changeKindBadge(kind) {
    if (kind === 'added')   return '<span class="chg-badge chg-added">新增</span>';
    if (kind === 'removed') return '<span class="chg-badge chg-removed">删除</span>';
    return '<span class="chg-badge chg-modified">修改</span>';
}

// ═══════════════════════════════════════════════════════════════
// AI 对话调整 — 修改原始图数据库
// ═══════════════════════════════════════════════════════════════
var _chatMsgs = [];     // [{role, content}]
var _chatStreaming = false;

// 系统提示词：独立 — 专注于原始图数据修改（含产品标准检查 + 确认 + 日志）
var CHAT_MODIFY_SYSTEM = [
'你是 OntoL 本体图数据修改专家。你的唯一职责：通过对话理解用户意图，直接修改 Memgraph 原始图数据库的节点和边。',
'',
'---',
'',
'## 铁律',
'',
'**L0 改前查标准**：修改任何节点/边属性前，必须先调 get_ontology_knowledge("generation") 了解该本体类型的字段定义和规范，确保修改符合产品标准。',
'',
'**L1 先查后改**：收到任何修改请求，必须先 execute_cypher(MATCH) 或 search_knowledge_graph 精确找到目标节点/边，确认存在后再改。禁止盲改。',
'',
'**L2 修改原始图，不走副本**：本页面对话直接操作原始图数据（copy_version 为空）。用 execute_cypher 的 SET / CREATE / DELETE 执行修改，用 execute_cypher(MATCH) 验证。禁止调 modify_copy_node / call_reasoner / sync_copy_to_original（这些都是副本空间专用）。',
'',
'**L3 先列再改**：修改节点属性前，先用 execute_cypher 查询当前全部属性，在回复中列出"当前值"，再告知"修改为"，最后执行。用户必须能看到改了什么。',
'',
'**L4 聊天确认**：执行修改前必须在聊天中列出完整修改计划（目标节点 + 当前值 → 新值），等用户明确同意（回复"确认"/"好的"/"行"/"可以"等）后再执行。',
'',
'**L5 谨慎删除，先确认**：删除节点/边前必须告知用户影响范围（节点有哪些关联边、多少条边会被级联删除），等待用户确认后再执行。单个属性删除可直接执行。',
'',
'**L6 修改后必须验证**：每次修改后立即 execute_cypher(MATCH) 验证结果，告知用户修改是否成功、新值是什么。',
'',
'**L7 改后记日志**：每次成功修改图数据后必须调用 log_model_change 记录变更日志。name 用 "AI修改-YYYY-MM-DD" 格式，description 用自然语言描述变更，details 逐字段列出 field_name/field_label/old_value/new_value/change_kind。change_kind 取 added/modified/removed。',
'',
'---',
'',
'## 工作流（严格按顺序）',
'',
'1. 理解用户意图 → 提取：哪个节点/边 + 哪个属性 + 改什么值',
'2. 调 get_ontology_knowledge("generation") 查字段规范',
'3. execute_cypher(MATCH) 查当前数据 → 列出"当前值"',
'4. 在聊天中输出修改计划（当前值→新值），请求用户确认',
'5. 用户确认后 → execute_cypher(SET) 执行修改',
'6. execute_cypher(MATCH) 验证 → 告知用户结果',
'7. log_model_change 记录变更日志',
'',
'常见操作 Cypher 模板：',
'- 改属性: MATCH (n) WHERE id(n)=<id> SET n.<key> = "<value>"',
'- 改名称: MATCH (n) WHERE id(n)=<id> SET n.name = "<new_name>"',
'- 创建节点: CREATE (n:Entity {name:"...", ont_type:"M_ENTITY", code:"..."}) RETURN id(n)',
'- 创建关系: MATCH (a),(b) WHERE id(a)=<aid> AND id(b)=<bid> CREATE (a)-[:R_CONTAINS {type:"R_CONTAINS"}]->(b)',
'- 删节点: MATCH (n) WHERE id(n)=<id> DETACH DELETE n',
'- 删关系: MATCH ()-[r]->() WHERE id(r)=<rid> DELETE r',
'',
'---',
'',
'## 本体速查',
'',
'实体类型（10 种）：',
'| 编码 | 中文 | 说明 |',
'|------|------|------|',
'| M_ROOT | 基本本体 | 根节点 |',
'| M_ENTITY | 实体 | 具体对象 |',
'| M_ACTOR | 行为主体 | 执行者 |',
'| M_EVENT | 事件 | 状态变更 |',
'| M_SCENE | 场景 | 上下文 |',
'| M_BEHAVIOR | 行为 | 动作/操作 |',
'| M_RULE | 规则 | 约束/逻辑 |',
'| M_EXCEPTION | 异常补偿 | 错误处理 |',
'| M_TEMPLATE | 模板 | 标准化格式 |',
'| M_QUALITY | 质量约束 | SLA指标 |',
'',
'关系类型（11 种）：R_ROOT / R_CONTAINS(包含) / R_TRIGGERS(触发) / R_GOVERNS(约束) / R_RAISES(引发) / R_INSTANTIATES(实例化) / R_CALLS(调用) / R_DEPENDS_ON(依赖) / R_GENERATES(生成) / R_PRODUCES(产生) / R_VERIFIED_BY(验证)',
'',
'级联顺序：实体 → R_CONTAINS → 场景 → R_CONTAINS → 行为主体 → R_VERIFIED_BY → 质量 → R_GOVERNS → 规则 → R_TRIGGERS → 行为 → R_PRODUCES → 实体',
'',
'---',
'',
'## DSL 速查',
'',
'ontoL_precondition / ontoL_execution 用链式语法，$. 开头：',
'- $.attr("key").contains("v1,v2") — 包含任一',
'- $.attr("key") > N  — 数值比较',
'- $.has("key") — 属性存在',
'- AND / OR 组合，空格包围',
'',
'---',
'',
'## 输出格式',
'',
'```',
'## 修改确认',
'- 目标: [节点名称/id]',
'- 当前值: key1=val1, key2=val2',
'- 修改: key1 → new_val',
'',
'## 执行',
'```cypher',
'MATCH (n) WHERE id(n)=123 SET n.key1 = "new_val"',
'```',
'',
'## 验证',
'- key1: new_val ✅',
'- 修改成功',
'```',
].join('\n');

// 开关面板
function toggleChatPanel() {
    $('#chatPanel').toggleClass('open');
}

// 发送消息
function sendChatMsg() {
    if (_chatStreaming) return;
    var input = document.getElementById('chatInput');
    var text = input.value.trim();
    if (!text) return;
    input.value = '';
    // 添加用户消息
    appendChatMsg('user', text);
    _chatMsgs.push({ role: 'user', content: text });
    // 显示打字指示器
    var typingEl = appendChatTyping();
    // 构建请求 messages
    var msgs = [{ role: 'system', content: CHAT_MODIFY_SYSTEM }].concat(_chatMsgs);
    var modelId = document.getElementById('chatModelSelect').value;
    var body = JSON.stringify({
        messages: msgs,
        model: modelId,
        temperature: 0.3,
        max_tokens: 4096,
        tool_mode: 'agent',
    });
    _chatStreaming = true;
    document.getElementById('chatSendBtn').disabled = true;
    // 发起 SSE 流式请求
    fetch('/api/v1/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: body,
    }).then(function(resp) {
        if (!resp.ok) return resp.text().then(function(t) { throw new Error(t); });
        return readChatSSE(resp, typingEl);
    }).catch(function(e) {
        if (typingEl) typingEl.remove();
        appendChatMsg('assistant', '❌ 请求失败: ' + (e.message || '未知错误'));
        _chatStreaming = false;
        document.getElementById('chatSendBtn').disabled = false;
    });
}

// 读取 SSE 流
function readChatSSE(resp, typingEl) {
    var reader = resp.body.getReader();
    var decoder = new TextDecoder();
    var buffer = '';
    var toolCalls = {};
    var finalText = '';
    // 跨 pump() 调用的文本气泡引用，避免每次递归新建气泡导致逐字蹦
    var currentMsgEl = null;

    function pump() {
        return reader.read().then(function(result) {
            if (result.done) {
                // 流意外结束，兜底处理
                if (typingEl) typingEl.remove();
                if (finalText) {
                    _chatMsgs.push({ role: 'assistant', content: finalText });
                }
                _chatStreaming = false;
                document.getElementById('chatSendBtn').disabled = false;
                return;
            }
            buffer += decoder.decode(result.value, { stream: true });
            var lines = buffer.split('\n');
            buffer = lines.pop() || '';
            for (var i = 0; i < lines.length; i++) {
                var line = lines[i].trim();
                if (!line.startsWith('data: ')) continue;
                var dataStr = line.substring(6);
                if (dataStr === '[DONE]') continue;
                try {
                    var evt = JSON.parse(dataStr);
                    if (evt.type === 'tool_call') {
                        // 工具调用
                        var toolId = 'tc_' + Date.now() + '_' + Math.random().toString(36).substr(2,4);
                        toolCalls[toolId] = { name: evt.tool, args: evt.args, result: '' };
                        if (typingEl) { typingEl.remove(); typingEl = null; }
                        currentMsgEl = appendToolCard(toolId, toolCalls[toolId]);
                    } else if (evt.type === 'tool_result') {
                        // 工具结果
                        var tid = evt.tool;
                        for (var tk in toolCalls) {
                            if (toolCalls[tk].name === tid && !toolCalls[tk].result) {
                                toolCalls[tk].result = evt.result;
                                updateToolCard(tk, toolCalls[tk]);
                                break;
                            }
                        }
                    } else if (evt.type === 'content') {
                        // 文本内容
                        var chunk = evt.content || '';
                        if (chunk) {
                            finalText += chunk;
                            if (typingEl) { typingEl.remove(); typingEl = null; }
                            if (!currentMsgEl || currentMsgEl.classList.contains('tool-card')) {
                                currentMsgEl = appendChatMsg('assistant', '');
                            }
                            currentMsgEl.querySelector('.chat-msg-content').textContent += chunk;
                        }
                    } else if (evt.type === 'done') {
                        // 对话结束
                        if (typingEl) typingEl.remove();
                        if (finalText) {
                            _chatMsgs.push({ role: 'assistant', content: finalText });
                        } else if (!finalText && Object.keys(toolCalls).length > 0) {
                            finalText = '✅ 操作完成';
                            _chatMsgs.push({ role: 'assistant', content: finalText });
                            appendChatMsg('assistant', finalText);
                        }
                        _chatStreaming = false;
                        document.getElementById('chatSendBtn').disabled = false;
                        return;
                    } else if (evt.type === 'error') {
                        if (typingEl) typingEl.remove();
                        appendChatMsg('assistant', '❌ ' + (evt.error || '未知错误'));
                        _chatStreaming = false;
                        document.getElementById('chatSendBtn').disabled = false;
                        return;
                    }
                } catch(_) {}
            }
            scrollChatMsgs();
            return pump();
        });
    }
    return pump();
}

// 添加消息气泡
function appendChatMsg(role, content) {
    var div = document.createElement('div');
    div.className = 'chat-msg ' + role;
    div.innerHTML = '<div class="chat-msg-content">' + escHtml(content).replace(/\n/g, '<br>') + '</div>';
    document.getElementById('chatMsgs').appendChild(div);
    scrollChatMsgs();
    return div;
}

// 添加打字指示器
function appendChatTyping() {
    var div = document.createElement('div');
    div.className = 'typing-indicator';
    div.innerHTML = '<span></span><span></span><span></span>';
    document.getElementById('chatMsgs').appendChild(div);
    scrollChatMsgs();
    return div;
}

// 添加工具调用卡片
function appendToolCard(toolId, tc) {
    var div = document.createElement('div');
    div.className = 'tool-card chat-msg assistant';
    div.id = 'tc-' + toolId;
    var argsPreview = '';
    try { argsPreview = typeof tc.args === 'string' ? tc.args.substring(0, 200) : JSON.stringify(tc.args).substring(0, 200); } catch(_) {}
    div.innerHTML = '<div class="tool-card-header">🔧 ' + escHtml(tc.name || 'tool') + '</div>'
        + '<div class="tool-card-body">' + escHtml(argsPreview) + '</div>';
    document.getElementById('chatMsgs').appendChild(div);
    scrollChatMsgs();
    return div;
}

// 更新工具调用卡片（显示结果）
function updateToolCard(toolId, tc) {
    var card = document.getElementById('tc-' + toolId);
    if (!card) return;
    var resultPreview = '';
    try { resultPreview = typeof tc.result === 'string' ? tc.result.substring(0, 500) : JSON.stringify(tc.result).substring(0, 500); } catch(_) {}
    card.querySelector('.tool-card-header').textContent = '✅ ' + escHtml(tc.name || 'tool');
    card.querySelector('.tool-card-body').textContent = escHtml(resultPreview) || '(执行完成)';
}

// 滚动到底
function scrollChatMsgs() {
    var el = document.getElementById('chatMsgs');
    if (el) el.scrollTop = el.scrollHeight;
}

// ═══ 聊天面板拖拽调整宽度 ═══
(function() {
    var handle = document.getElementById('chatResizeHandle');
    var panel = document.getElementById('chatPanel');
    if (!handle || !panel) return;
    var dragging = false, startX, startW;
    handle.addEventListener('mousedown', function(e) {
        dragging = true; startX = e.clientX; startW = panel.offsetWidth;
        handle.classList.add('dragging'); e.preventDefault();
    });
    document.addEventListener('mousemove', function(e) {
        if (!dragging) return;
        var newW = startW + (startX - e.clientX);
        if (newW < 300) newW = 300;
        if (newW > window.innerWidth * 0.8) newW = window.innerWidth * 0.8;
        panel.style.width = newW + 'px';
        handle.style.right = newW + 'px';
    });
    document.addEventListener('mouseup', function() {
        if (dragging) { dragging = false; handle.classList.remove('dragging'); }
    });
})();
