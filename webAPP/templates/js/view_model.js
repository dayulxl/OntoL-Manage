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


// /ontology 和 /view-model 始终只查原始数据（非副本），不展示 copy_version 节点和边
async function loadData() {
    var [nodes, schema, edges] = await Promise.all([
        api('/nodes?limit=500&base_only=true'),
        api('/schema').catch(() => ({ labels:[], relationship_types:[], node_count:0, edge_count:0 })),
        api('/edges?limit=2000&base_only=true').catch(() => []),
    ]);
    document.getElementById('nodeCount').textContent =
        `节点: ${nodes.length} | 边: ${edges.length || schema.edge_count || 0}`;
    return { nodes, schema, edges };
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
        .filter(e => e.source_id !== e.target_id)  // 过滤自引用边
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
        const [highlightedNodeId, setHighlightedNodeId] = React.useState(null);
        const reactFlowInstance = React.useRef(null);

        React.useEffect(() => {
            setupGraphState(setNodes, setEdges);
            loadData().then(({ nodes: nodeData, schema, edges: edgeData }) => {
                schemaData = schema;
                const ns = nodeData.map(toFlowNode);
                const es = edgesToFlow(edgeData);
                // 按 level 分列 + 父子对齐（与世界建模 /ontology 一致）
                _applyLevelLayout(ns, es);
                _setNodes(ns);
                _setEdges(es);
                reactFlowInstance.current?.fitView({ padding: 0.2 });
                // 图数据加载完成后执行校验扫描
                scanValidation();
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
            selectedNode = node;
            selectedEdge = null;
            sidebarMode = 'view';
            openSidebar();
            setHighlightedNodeId(node.id);  // 高亮关联边，不改变画布内容
            // 更新 URL：记录当前聚焦节点 snowflake_id，便于刷新/分享定位
            var _u = new URL(window.location);
            _u.searchParams.set('node_id', String(node.id));
            window.history.replaceState({}, '', _u);
            // 推演轨迹：清空其他节点，只保留当前节点，沿下游展开画轨迹
            loadNeighborhood(node.id);
        }, []);

        const onEdgeClick = React.useCallback((_, edge) => {
            selectedEdge = edge;
            selectedNode = null;
            sidebarMode = 'view-edge';
            openSidebar();
            setHighlightedNodeId(null);
        }, []);

        const onPaneClick = React.useCallback(() => {
            closeSidebar();
            selectedNode = null;
            selectedEdge = null;
            setHighlightedNodeId(null);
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

        // 高亮选中节点的关联关系
        const highlightedEdges = React.useMemo(() => {
            if (!highlightedNodeId) return edges;
            return edges.map(e => {
                if (e.source === highlightedNodeId || e.target === highlightedNodeId) {
                    return {
                        ...e,
                        style: { stroke: '#00d4ff', strokeWidth: 2 },
                        animated: true,
                        markerEnd: { type: 'arrowclosed', color: '#00d4ff' },
                    };
                }
                return { ...e, style: { ...e.style, opacity: 0.15 }, markerEnd: { ...e.markerEnd, color: 'rgba(100,116,139,0.15)' } };
            });
        }, [edges, highlightedNodeId]);

        return React.createElement(ReactFlow, {
            nodes, edges: highlightedEdges,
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

// ====================================================================
// 全局函数 (工具栏 + 侧边栏)
// ====================================================================
function fitView() { rfInstance?.fitView({ padding: 0.2 }); }

function addNode() {
    selectedNode = null; selectedEdge = null;
    sidebarMode = 'add';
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

// 按 level 分列 + 父子对齐（子节点垂直对齐到父节点），用于全量节点默认布局
// 与世界建模（/ontology）默认排序一致：L0 左 → L2 右
// 参数: nodes — ReactFlow 节点数组；edges — ReactFlow 边数组
// 返回: 布局后的 nodes（原地修改 position）
function _applyLevelLayout(nodes, edges) {
    var GAP_X = 160, GAP_Y = 48;
    var nodeById = {};
    nodes.forEach(function (curNode) { nodeById[String(curNode.id)] = curNode; });
    // level 属性 → 列号（L0 → 0，L1 → 1 ...）
    var levelOf = {};
    nodes.forEach(function (curNode) {
        levelOf[String(curNode.id)] = parseInt(String((curNode.data.props && curNode.data.props.level) || '').replace(/\D/g, ''), 10) || 0;
    });
    // 父→子关系（沿边，source=子 target=父）
    var childrenMap = {}, parentMap = {};
    nodes.forEach(function (curNode) { childrenMap[String(curNode.id)] = []; });
    (edges || []).forEach(function (edge) {
        if (edge.source && edge.target && nodeById[edge.source] && nodeById[edge.target]) {
            childrenMap[edge.target].push(edge.source);
            parentMap[edge.source] = edge.target;
        }
    });
    // 根节点（无父）
    var roots = nodes.filter(function (curNode) { return !parentMap[String(curNode.id)]; });
    if (!roots.length) roots = nodes.slice();
    // 递归布局：父节点独占左列，子节点右列垂直排列，父与第一个子同一行
    var yCursor = 0;
    var placed = {};
    function layout(nodeId) {
        var children = childrenMap[nodeId] || [];
        var curNode = nodeById[nodeId];
        placed[nodeId] = true;
        if (!children.length) {
            var leafY = yCursor * GAP_Y;
            yCursor++;
            if (curNode) curNode.position = { x: GAP_X * (levelOf[nodeId] || 0), y: leafY };
            return leafY;
        }
        var childYs = children.map(function (childId) { return layout(childId); });
        // 父对齐第一个子（父与第一个子同一行，其余子往下排）
        var parentY = childYs[0];
        if (curNode) curNode.position = { x: GAP_X * (levelOf[nodeId] || 0), y: parentY };
        return parentY;
    }
    roots.forEach(function (rootId) { layout(String(rootId.id)); });
    // 孤立/环内节点兜底
    nodes.forEach(function (curNode) {
        if (!placed[String(curNode.id)]) {
            curNode.position = { x: GAP_X * (levelOf[String(curNode.id)] || 0), y: yCursor * GAP_Y };
            yCursor++;
        }
    });
    return nodes;
}

// 推演轨迹分层布局：当前节点列 0，下游沿出边依次分列，同列垂直分布
// 参数: nodes — ReactFlow 节点数组；edges — ReactFlow 边数组；centerId — 当前聚焦节点 id
// 返回: 布局后的 nodes（原地修改 position）
function _applyTrajectoryLayout(nodes, edges, centerId) {
    var GAP_X = 180, GAP_Y = 60;
    // 构建 id → 下游 id 列表（仅沿出边）
    var adj = {};
    nodes.forEach(function (curNode) { adj[String(curNode.id)] = []; });
    edges.forEach(function (edge) {
        if (adj[edge.source] !== undefined && adj[edge.target] !== undefined) adj[edge.source].push(edge.target);
    });
    // BFS 沿出边分配列号（中心节点列 0，下游列号递增）
    var colX = {}, queue = [String(centerId)], visited = {};
    colX[String(centerId)] = 0; visited[String(centerId)] = true;
    while (queue.length > 0) {
        var curId = queue.shift();
        (adj[curId] || []).forEach(function (nbrId) {
            if (!visited[nbrId]) { visited[nbrId] = true; colX[nbrId] = colX[curId] + 1; queue.push(nbrId); }
        });
    }
    nodes.forEach(function (curNode) { if (colX[String(curNode.id)] === undefined) colX[String(curNode.id)] = 0; });
    // 按列分组，同列垂直分布
    var cols = {};
    nodes.forEach(function (curNode) { var col = colX[String(curNode.id)]; (cols[col] = cols[col] || []).push(curNode); });
    Object.keys(cols).forEach(function (colKey) {
        var col = parseInt(colKey);
        var colNodes = cols[colKey];
        colNodes.forEach(function (curNode, index) {
            curNode.position = { x: GAP_X * col, y: GAP_Y * index - (GAP_Y * (colNodes.length - 1)) / 2 };
        });
    });
    return nodes;
}

async function loadNeighborhood(nodeId) {
    try {
        // 递归拉取全部下级节点（BFS，最多 30 轮）
        const seenIds = new Set();
        const nodeMap = {};   // id -> raw node data
        const edgeMap = {};   // edgeKey -> edge object
        const queue = [nodeId];
        let round = 0;
        const MAX_ROUNDS = 30;

        while (queue.length > 0 && round < MAX_ROUNDS) {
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
                    // 只展开下游（出边：source_id 为当前节点），构成推演轨迹
                    if (nb.edge && String(nb.edge.source_id) !== cid) continue;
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
        // 推演轨迹分层布局（当前节点居中，下游向右展开）
        _applyTrajectoryLayout(allNodes, allEdges, nodeId);
        if (_setNodes && _setEdges) {
            window._clearCanvas();
            _setNodes(allNodes);
            _setEdges(allEdges);
            _lastNeighborId = nodeId;
            const centerName = nodeMap[nodeId]?.properties?.name || nodeMap[nodeId]?.properties?.title || '#' + nodeId;
            document.getElementById('nodeCount').textContent =
                `节点: ${allNodes.length} | 边: ${allEdges.length} (子图: ${centerName})`;
              rfInstance?.fitView({ padding: 0.2, duration: 400 });
        }
    } catch (e) { console.error('邻域查询失败:', e); }
}

async function searchNodes() {
    const kw = document.getElementById('searchInput')?.value?.trim();
    if (!kw) { alert('请输入搜索关键词'); return; }
    try {
        const results = await api('/search?keyword=' + encodeURIComponent(kw) + '&limit=30&base_only=true');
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
    // 「清除」= 去掉 node_id 参数，整页跳转恢复最原始状态
    var _u = new URL(window.location);
    if (_u.searchParams.has('node_id')) {
        _u.searchParams.delete('node_id');
        window.location.href = _u.toString();
        return;
    }
    document.getElementById('searchInput').value = '';
    _lastNeighborId = null;
    // 重置左侧分类树选中态（恢复默认「实体 M1」）
    if (typeof clearTreeSelection === 'function') clearTreeSelection();
}

async function loadAndRender(filterLabel, ontType) {
    try {
        _lastNeighborId = null;
        let url = '/nodes?limit=500&base_only=true';
        if (filterLabel) url += '&label=' + encodeURIComponent(filterLabel);
        if (ontType) url += '&ont_type=' + encodeURIComponent(ontType);
        const [nodeData, schema, edgeData] = await Promise.all([
            api(url),
            api('/schema').catch(() => ({ labels:[], relationship_types:[], node_count:0, edge_count:0 })),
            api('/edges?limit=2000&base_only=true').catch(() => []),
        ]);
        schemaData = schema;
        const ns = nodeData.map(toFlowNode);
        var nodeIds = new Set(ns.map(function (curNode) { return String(curNode.id); }));
        const es = edgesToFlow(edgeData || []).filter(function (edge) { return nodeIds.has(edge.source) && nodeIds.has(edge.target); });
        // 按 level 分列 + 父子对齐（父节点左，子节点依次右排）
        _applyLevelLayout(ns, es);
        if (_setNodes && _setEdges) {
            window._clearCanvas();
            _setNodes(ns);
            _setEdges(es);
            var label = ontType ? ontType : (filterLabel || '');
            document.getElementById('nodeCount').textContent =
                `节点: ${ns.length} | 边: ${es.length}` + (label ? ` (${label})` : '');
              rfInstance?.fitView({ padding: 0.2, duration: 400 });
            scanValidation();
        }
    } catch (e) { alert('加载失败: ' + e.message); }
}

// ═══ 左侧模型目录树（替代 TypeFilterCard 本体筛选） ═══
// typeCode → ont_type 反查表，加载分类树时填充，供「被引用于」chip 显示分类标识符
var _typeCodeMap = {};

// ====================================================================
// 侧边栏
// ====================================================================
const sidebarEl = document.getElementById('sidebar');
const sidebarContent = document.getElementById('sidebarBody');
const sidebarFooter = document.getElementById('sidebarFooter');

function openSidebar() {
    sidebarEl.classList.add('open');
    sidebarFooter.innerHTML = ''; sidebarFooter.style.display = 'none';
    // 非节点/边详情模式（添加节点/关系/场景管理）清空元素摘要区
    if (sidebarMode !== 'view' && sidebarMode !== 'view-edge') { $('#propsSummary').empty(); }
    renderSidebar();
}
function closeSidebar() {
    // 常驻面板：关闭 = 清空选择并回到空状态（不隐藏面板）
    sidebarEl.classList.remove('open', 'wide');
    sidebarFooter.innerHTML = ''; sidebarFooter.style.display = 'none';
    selectedNode = null; selectedEdge = null;
    $('#sidebarTitle').html('');
    $('#propsSummary').empty();
    $('#sidebarBody').html('<div style="padding:2rem 1rem;text-align:center;color:var(--text-dim);font-size:0.8rem;">点击图中节点查看详情</div>');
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
        GraphSidebar.setTitle('创建节点');
        s.innerHTML = `
            <label>本体语义模板选择 <span style="color:#ef4444;">*</span> <span style="color:var(--text-dim);font-weight:400;">(选择后自动加载模板字段)</span></label>
            <select id="newOntType" onchange="onOntTypeChange()">
                <option value="">-- 请选择 --</option>
            </select>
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
                const ontSel = document.getElementById('newOntType');
                const sortedTypes = [...types].sort((a, b) => {
                    const aRoot = !a.parent_id || a.parent_id === 'M_ROOT';
                    const bRoot = !b.parent_id || b.parent_id === 'M_ROOT';
                    if (aRoot && !bRoot) return -1;
                    if (!aRoot && bRoot) return 1;
                    return (a.type_code || '').localeCompare(b.type_code || '') || a.name.localeCompare(b.name);
                });
                sortedTypes.forEach(t => {
                    if (ontSel) {
                        const opt = document.createElement('option');
                        opt.value = t.id;
                        const isRoot = !t.parent_id || t.parent_id === 'M_ROOT';
                        opt.textContent = `${isRoot ? '📂 ' : '└ '}${t.name} (${t.type_code||'?'}) · ${t.field_count}字段`;
                        ontSel.appendChild(opt);
                    }
                });
            } catch (e) { console.error('加载本体类型失败:', e); }
        })();
        return;
    }

    // 添加关系模式
    if (sidebarMode === 'add-edge') {
        const nodeOpts = _addEdgeNodes.map(n => {
            const name = n.properties?.name || n.properties?.title || '#' + n.id;
            return `<option value="${n.id}">#${n.id} ${name}</option>`;
        }).join('');
        // 关系类型下拉 — 中文名从数据库取
        const relTypes = schemaData.relationship_types?.length
            ? schemaData.relationship_types.map(t => {
                var zh = t.name || '';
                return `<option value="${t.code}">${zh ? zh + ' — ' : ''}${t.code}</option>`;
            }).join('')
            : '<option value="关联">关联</option>';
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
        renderPropsSummary(selectedNode);  // 先渲染元素摘要（名称/统计/引用）
        GraphSidebar.renderNodeDetail(selectedNode, {});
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

        // 所有字段按顺序渲染，id/create_time/update_time 由后端自动生成不显示
        fields.forEach(f => {
            if (f.code === 'id' || f.code === 'create_time' || f.code === 'update_time' || f.code === 'snowflake_id' || f.code === 'source_id' || f.code === 'copy_version') return;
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
        closeSidebar();
        _setNodes(function(prev) { return prev.concat(toFlowNode(newNode)); });
    }
    catch (e) { alert('创建失败: ' + e.message); }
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
                <h4 style="margin:0;color:var(--text);font-size ${label} 详情</h4>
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

// 在 renderSidebar() 中增加场景管理模式
const _originalRenderSidebar = renderSidebar;
renderSidebar = function() {
    if (sidebarMode === 'sceneManager') {
        renderSceneManager();
        return;
    }
    _originalRenderSidebar();
};

// ════════════════════════════════════════════════════════════════
// 三栏式本体建模界面 — 左侧分类树 / Tab 切换 / 元素摘要 / 校验
// ════════════════════════════════════════════════════════════════

// 分类树展示顺序（产品标准：数字升序 M1→M8，字母编号 ME/MT 排后）
var _treeOrder = ['M1', 'M2', 'M3', 'M4', 'M5', 'M6', 'M7', 'M8', 'ME', 'MT'];

// 加载左侧模型目录树（实体本体），按指定顺序渲染
// 加载左侧模型目录树（实体本体），按产品标准数字升序渲染
function loadModelTree() {
    fetch('/api/v1/ontology-models/tree?exclude_relations=true')
        .then(function (response) { return response.json(); })
        .then(function (tree) {
            // tree 为 js-treeview 格式，根节点 M_ROOT，children 为 10 个实体本体
            var root = Array.isArray(tree) ? tree[0] : tree;
            var items = (root && root.children) ? root.children : (Array.isArray(tree) ? tree : []);
            // 建立 ont_type(id) → typeCode 反查表，供「被引用于」chip 显示标识符
            _typeCodeMap = {};
            items.forEach(function (item) { if (item.id && item.typeCode) _typeCodeMap[item.id] = item.typeCode; });
            // 按产品标准数字升序排序（未知类型排尾部）
            items.sort(function (itemA, itemB) {
                var indexA = _treeOrder.indexOf(itemA.typeCode); if (indexA === -1) indexA = 99;
                var indexB = _treeOrder.indexOf(itemB.typeCode); if (indexB === -1) indexB = 99;
                return indexA - indexB;
            });
            var html = '';
            items.forEach(function (item) {
                html += '<div class="vm-tree-item" data-ont="' + escHtml(item.id) + '" data-code="' + escHtml(item.typeCode || '') + '" onclick="onTreeItemClick(this)">'
                    + '<span class="vm-tree-icon">⬡</span>'
                    + '<span>' + escHtml(item.name) + '</span>'
                    + '<span class="vm-tree-code">' + escHtml(item.typeCode || '') + '</span>'
                    + '</div>';
            });
            $('#modelTree').html(html);
            // 默认选中「实体 M1」（对应 M_ENTITY，与默认图数据一致）
            var defaultEl = $('#modelTree .vm-tree-item[data-code="M1"]');
            if (defaultEl.length) selectTreeItem(defaultEl[0], false);
        })
        .catch(function (error) { console.error('加载分类树失败:', error); });
}

// 点击分类树项 → 选中 + 按 ont_type 过滤中间图
function onTreeItemClick(element) { selectTreeItem(element, true); }

// 选中分类树项；doLoad=true 时按 ont_type 刷新图数据
function selectTreeItem(element, doLoad) {
    $('#modelTree .vm-tree-item').removeClass('active');
    $(element).addClass('active');
    if (doLoad) {
        var ontType = $(element).attr('data-ont');
        loadAndRender(undefined, ontType);
    }
}

// 重置分类树选中态为默认「实体 M1」
function clearTreeSelection() {
    var defaultEl = $('#modelTree .vm-tree-item[data-code="M1"]');
    if (defaultEl.length) selectTreeItem(defaultEl[0], true);
}

// 切换中间画布 Tab：模型图 / 结构化编辑 / YAML
function switchTab(tab) {
    $('.vm-tab').removeClass('active');
    $('.vm-tab[data-tab="' + tab + '"]').addClass('active');
    $('#root').toggle(tab === 'graph');
    $('#structView').toggle(tab === 'struct');
    $('#yamlView').toggle(tab === 'yaml');
    if (tab === 'struct') renderStructTable();
    else if (tab === 'yaml') renderYamlView();
    else if (tab === 'graph') { setTimeout(function () { rfInstance?.fitView({ padding: 0.2 }); }, 50); }
}

// 结构化编辑：表格形式列出当前画布节点，name 可编辑
function renderStructTable() {
    var nodes = typeof _getNodes === 'function' ? _getNodes() : [];
    var basicKeys = GraphSidebar.NODE_BASIC_KEYS || [];
    var html = '<table class="vm-struct-table"><thead><tr><th>名称</th><th>编码</th><th>本体类型</th><th>属性数</th></tr></thead><tbody>';
    nodes.forEach(function (curNode) {
        var props = curNode.data?.props || {};
        var name = props.name || props.title || '#' + curNode.id;
        var code = props.code || '';
        var ontType = props.ont_type || curNode.data?.labelType || '';
        var attrCount = 0;
        for (var propKey in props) { if (basicKeys.indexOf(propKey) < 0 && !propKey.startsWith('ontoL_')) attrCount++; }
        html += '<tr>'
            + '<td><input value="' + escHtml(name) + '" data-node-id="' + escHtml(curNode.id) + '" onchange="onStructNameChange(this)" /></td>'
            + '<td>' + escHtml(code) + '</td>'
            + '<td>' + escHtml(ontType) + '</td>'
            + '<td>' + attrCount + '</td>'
            + '</tr>';
    });
    html += '</tbody></table>';
    $('#structView').html(html);
}

// 结构化编辑：修改节点名称 → 更新图数据
function onStructNameChange(inp) {
    var id = $(inp).attr('data-node-id');
    var name = $(inp).val().trim();
    if (!name) { alert('名称不能为空'); renderStructTable(); return; }
    GraphCRUD.updateNode(id, { name: name }).then(function () {
        // 同步更新画布缓存节点（name + label）
        if (typeof _setNodes === 'function') {
            _setNodes(function (prev) {
                return prev.map(function (curNode) {
                    if (String(curNode.id) === String(id)) {
                        return { ...curNode, data: { ...curNode.data, label: name, props: { ...(curNode.data.props || {}), name: name } } };
                    }
                    return curNode;
                });
            });
        }
    }).catch(function (error) { alert('更新失败: ' + error.message); });
}

// YAML：把当前画布节点+边序列化为 YAML 文本
function renderYamlView() {
    var nodes = typeof _getNodes === 'function' ? _getNodes() : [];
    var edges = typeof _getEdges === 'function' ? _getEdges() : [];
    var lines = ['nodes:'];
    nodes.forEach(function (curNode) {
        var props = curNode.data?.props || {};
        var name = props.name || props.title || '#' + curNode.id;
        lines.push('  - id: "' + curNode.id + '"');
        lines.push('    name: "' + String(name).replace(/"/g, '\\"') + '"');
        if (props.ont_type) lines.push('    ont_type: "' + props.ont_type + '"');
        if (props.code) lines.push('    code: "' + String(props.code).replace(/"/g, '\\"') + '"');
    });
    lines.push('edges:');
    edges.forEach(function (edge) {
        lines.push('  - source: "' + edge.source + '"');
        lines.push('    target: "' + edge.target + '"');
        lines.push('    type: "' + (edge.data?.type || '') + '"');
    });
    $('#yamlView').html('<pre>' + escHtml(lines.join('\n')) + '</pre>');
}

// 单个统计卡片
function statCard(label, num) {
    return '<div class="ps-stat"><div class="ps-stat-num">' + num + '</div><div class="ps-stat-label">' + escHtml(label) + '</div></div>';
}

// 计算节点统计（属性 / 行为 / 查询 / Mapping）
// 参数: node — ReactFlow 节点对象
// 返回: { attr, behavior, query, mapping } 四个统计指标
function computeStats(node) {
    var props = node.data?.props || {};
    var basicKeys = GraphSidebar.NODE_BASIC_KEYS || [];
    // 属性 = 业务字段数（排除系统字段）
    var attrCount = 0;
    for (var propKey in props) { if (basicKeys.indexOf(propKey) < 0 && !propKey.startsWith('ontoL_')) attrCount++; }
    // 行为 = 下游 M_BEHAVIOR 数；查询 = db_dynamic_source 里的 query 数；Mapping = template 关联字段数
    var behaviorCount = 0, queryCount = 0, mappingCount = 0;
    var edges = typeof _getEdges === 'function' ? _getEdges() : [];
    var nodes = typeof _getNodes === 'function' ? _getNodes() : [];
    // 构建 id → 节点映射，用于按边源/目标查找节点
    var nodeMap = {};
    nodes.forEach(function (curNode) { nodeMap[curNode.id] = curNode; });
    // 遍历出边，统计下游行为本体数量
    edges.forEach(function (edge) {
        if (String(edge.source) === String(node.id)) {
            var targetNode = nodeMap[edge.target];
            if (targetNode && targetNode.data && targetNode.data.labelType === 'M_BEHAVIOR') behaviorCount++;
        }
    });
    // 查询 = db_dynamic_source 里配置的 query 数
    try {
        var dynamicSource = props.ontoL_db_dynamic_source;
        if (dynamicSource) {
            var sourceObj = typeof dynamicSource === 'string' ? JSON.parse(dynamicSource) : dynamicSource;
            if (sourceObj && sourceObj.db_source && sourceObj.db_source.query) queryCount = 1;
        }
    } catch (parseErr) { /* db_dynamic_source 非 JSON，忽略 */ }
    return { attr: attrCount, behavior: behaviorCount, query: queryCount, mapping: mappingCount };
}

// 计算引用关系：指向当前节点的入边源节点（被引用于）
// 参数: node — ReactFlow 节点对象
// 返回: 源节点数组（每个元素是 ReactFlow 节点）
function computeRefs(node) {
    var edges = typeof _getEdges === 'function' ? _getEdges() : [];
    var nodes = typeof _getNodes === 'function' ? _getNodes() : [];
    // 构建 id → 节点映射，便于按边源查找源节点
    var nodeMap = {};
    nodes.forEach(function (curNode) { nodeMap[curNode.id] = curNode; });
    var refs = [];
    // 遍历入边，收集引用当前节点的源节点
    edges.forEach(function (edge) {
        if (String(edge.target) === String(node.id)) {
            var sourceNode = nodeMap[edge.source];
            if (sourceNode) refs.push(sourceNode);
        }
    });
    return refs;
}

// 渲染右侧元素摘要区（当前元素 + 统计卡片 + 引用关系）
function renderPropsSummary(node) {
    var props = node.data?.props || {};
    var name = props.name || props.title || '#' + (props.snowflake_id || node.id);
    var desc = props.ontoL_description || '';
    var stats = computeStats(node);
    var refs = computeRefs(node);

    var html = '<div class="ps-head">'
        + '<div class="ps-kicker">当前元素</div>'
        + '<div class="ps-name">' + escHtml(name) + '</div>'
        + (desc ? '<div class="ps-desc">' + escHtml(desc) + '</div>' : '')
        + '</div>'
        + '<div class="ps-stats">'
        + statCard('属性', stats.attr) + statCard('行为', stats.behavior)
        + statCard('查询', stats.query) + statCard('Mapping', stats.mapping)
        + '</div>';

    html += '<div class="ps-refs"><div class="ps-refs-title">被引用于</div>';
    if (refs.length) {
        refs.forEach(function (sourceNode) {
            var sourceProps = sourceNode.data?.props || {};
            var sourceName = sourceProps.name || sourceProps.title || '#' + sourceNode.id;
            var ontType = sourceProps.ont_type || sourceNode.data?.labelType || '';
            var typeCode = _typeCodeMap[ontType] || '';
            html += '<span class="ps-ref-chip"><strong>' + escHtml(typeCode) + '</strong>.' + escHtml(sourceName) + '</span>';
        });
    } else {
        html += '<span style="font-size:0.68rem;color:var(--text-dim);">—</span>';
    }
    html += '</div>';

    $('#propsSummary').html(html);
}

// 校验扫描：检查节点 DSL 里引用的属性是否存在于节点 properties
function scanValidation() {
    var nodes = typeof _getNodes === 'function' ? _getNodes() : [];
    var warnings = [];
    // 遍历画布节点，逐字段扫描 DSL 属性引用
    nodes.forEach(function (curNode) {
        var props = curNode.data?.props || {};
        var nodeName = props.name || '#' + curNode.id;
        // 遍历 precondition / func / execution 里的 $.attr("X") 引用
        ['ontoL_precondition', 'func', 'ontoL_execution'].forEach(function (field) {
            var dsl = props[field];
            if (!dsl) return;
            // 正则匹配 $.attr("X") 里引用的属性名（分组 1）
            var attrRegex = /\$\.attr\(\s*["']([^"']+)["']\s*\)/g;
            var match;
            while ((match = attrRegex.exec(dsl)) !== null) {
                if (!(match[1] in props)) warnings.push(nodeName + ' 引用的字段 ' + match[1] + ' 需要确认');
            }
        });
    });
    var bar = $('#vmWarnBar');
    if (warnings.length) {
        bar.text('⚠ 模拟校验：' + warnings.slice(0, 3).join('；') + (warnings.length > 3 ? ' 等 ' + warnings.length + ' 项' : ''));
    } else {
        bar.text('✓ 暂无校验警告');
    }
}

// ── 底部/头部占位按钮（评审流程后续接入） ──
function onStageClick() { alert('当前阶段：功能建设中'); }
function onRunLogClick() { alert('运行记录：功能建设中'); }
function onAiFixClick() { alert('AI修复建议：功能建设中'); }
function onSubmitClick() { alert('提交模型评审：功能建设中'); }

// ════════════════════════════════════════════════════════════════
// 大模型建议（底部按钮 → 调 LLM 分析图数据 → 弹窗展示建议）
// ════════════════════════════════════════════════════════════════

// 构建图数据概要文本（供大模型建议上下文）
// 返回: 多行文本，含节点/边总数、类型分布、节点清单
function buildGraphSummary() {
    var nodes = typeof _getNodes === 'function' ? _getNodes() : [];
    var edges = typeof _getEdges === 'function' ? _getEdges() : [];
    // 统计节点类型分布
    var typeCount = {};
    nodes.forEach(function (curNode) {
        var ontType = curNode.data?.props?.ont_type || curNode.data?.labelType || '未知';
        typeCount[ontType] = (typeCount[ontType] || 0) + 1;
    });
    var lines = ['当前本体模型图数据概要：'];
    lines.push('- 节点总数：' + nodes.length + '，边总数：' + edges.length);
    lines.push('- 节点类型分布：');
    Object.keys(typeCount).forEach(function (typeKey) {
        lines.push('  · ' + typeKey + '：' + typeCount[typeKey] + ' 个');
    });
    lines.push('- 节点清单（前 30 个）：');
    nodes.slice(0, 30).forEach(function (curNode) {
        var props = curNode.data?.props || {};
        var name = props.name || props.title || '#' + curNode.id;
        var ontType = props.ont_type || curNode.data?.labelType || '';
        lines.push('  · [' + ontType + '] ' + name);
    });
    return lines.join('\n');
}

// 点击「大模型建议」按钮 → 调 LLM 分析图数据给出建议
function onSuggestionClick() {
    var modelId = $('#defaultModel').val() || '';
    if (!modelId) { alert('未配置 LLM 模型，请先在 LLM 配置页面添加模型'); return; }
    // 打开弹窗 + 显示加载态
    $('#suggestionModal').show();
    $('#suggestionContent').html('<div style="color:var(--text-dim);padding:1rem;text-align:center;">⏳ 大模型分析中...</div>');
    // 系统提示词：本体建模评审专家
    var systemPrompt = '你是一个专业的本体建模与知识图谱评审专家。请基于用户提供的本体模型图数据，给出客观、可落地的建模建议，包括：① 当前模型结构的合理性评估；② 发现的问题与风险；③ 具体的优化建议。用中文回答，条理清晰，分点列出。';
    // 构建对话消息（chat_only 模式，纯 LLM 建议，不调用工具）
    var messages = [
        { role: 'system', content: systemPrompt },
        { role: 'user', content: buildGraphSummary() + '\n\n请给出你的建模建议。' }
    ];
    var body = JSON.stringify({
        messages: messages,
        model: modelId,
        temperature: 0.3,
        max_tokens: 4096,
        tool_mode: 'chat_only',
    });
    // 发起 SSE 流式请求
    fetch('/api/v1/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: body,
    }).then(function (resp) {
        if (!resp.ok) return resp.text().then(function (t) { throw new Error(t); });
        return readSuggestionSSE(resp);
    }).catch(function (error) {
        $('#suggestionContent').html('<div style="color:#ef4444;">❌ 请求失败：' + (error.message || '未知错误') + '</div>');
    });
}

// 读取大模型建议 SSE 流（chat_only 模式仅 content/done/error 事件）
function readSuggestionSSE(resp) {
    var reader = resp.body.getReader();
    var decoder = new TextDecoder();
    var buffer = '';
    // 清空加载态，准备以纯文本逐字追加建议
    var contentEl = $('#suggestionContent')[0];
    contentEl.innerHTML = '';
    function pump() {
        return reader.read().then(function (result) {
            if (result.done) return;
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
                    if (evt.type === 'content' && evt.content) {
                        // 纯文本追加（不解析 HTML，防注入）
                        contentEl.textContent += evt.content;
                    } else if (evt.type === 'error') {
                        contentEl.textContent = '❌ ' + (evt.error || '未知错误');
                    }
                } catch (_) {}
            }
            return pump();
        });
    }
    return pump();
}

// 关闭大模型建议弹窗
function closeSuggestion() { $('#suggestionModal').hide(); }

// ── 初始化：DOM 就绪后加载分类树 ──
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () { loadModelTree(); });
} else {
    loadModelTree();
}
