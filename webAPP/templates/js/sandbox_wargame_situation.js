// ====================================================================
// sandbox_wargame_situation.js — Layer 4: React 入口（态势推演独立版）
// 职责：ReactFlow mount / 事件回调 / CDN 轮询 / 启动代码
// 依赖：situation_cope_api / store / graph / core / ui（态势专用副本）
// ====================================================================


// ── ReactFlow CDN 检测 ──
const { ReactFlow, ReactFlowProvider, Controls, MiniMap, Background, applyNodeChanges, applyEdgeChanges } = window.ReactFlow || {};
if (!ReactFlow) {
    if (rfContainer) rfContainer.innerHTML = '<div style="color:#f59e0b;padding:2rem;text-align:center;">ReactFlow CDN 加载失败，请检查网络连接</div>';
    else console.error('sandbox-wargame: #root element not found');
}

// ── 节点组件（每种 Label 类型一个 React 组件）──

function makeNodeComponent(label, color) {
    return function NodeComp({ data }) {
        return React.createElement('div', {
                style: { borderColor: color, padding: '3px 6px', borderRadius: 4, maxWidth: 160, wordBreak: 'break-all' }
            },
            React.createElement('div', { style: { fontWeight: 600, fontSize: 12, maxWidth: 148, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' } }, data.label),
            data.props?.code &&
                React.createElement('div', { style: { fontSize: 9, color: '#9ca18c', marginTop: 1 } }, data.props.code)
        );
    };
}

const nodeTypes = {};
for (const [label, color] of Object.entries(LABEL_COLORS)) {
    nodeTypes[label] = makeNodeComponent(label, color);
}

// ── React 挂载 ──

function renderApp() {
    if (!ReactFlow) return;
    const App = () => {
        const [nodes, setNodes] = React.useState([]);
        const [edges, setEdges] = React.useState([]);
        const reactFlowInstance = React.useRef(null);
        const nodesRef = React.useRef(nodes);
        const edgesRef = React.useRef(edges);
        nodesRef.current = nodes;
        edgesRef.current = edges;

        React.useEffect(() => {
            // 态势专用画布状态
            _setNodes = function(v) { nodesRef.current = v; setNodes(v); };
            _setEdges = function(v) { edgesRef.current = v; setEdges(v); };
            _getNodes = function() { return nodesRef.current; };
            _getEdges = function() { return edgesRef.current; };

            loadData().then(async function(res) {
                if (_searchMode) return;
                schemaData = res.schema;
                var ns = res.nodes.map(toFlowNode);
                var es = edgesToFlow(res.edges);
                // 默认按 level 分列 + 父子对齐（与世界建模 /ontology 一致）
                _applyLevelLayout(ns, es);
                _setNodes(ns);
                _setEdges(es);
                reactFlowInstance.current?.fitView({ padding: 0.3, maxZoom: 1.5 });
                if (typeof ontoFilter !== 'undefined' && ontoFilter) ontoFilter.loadFromNodes(res.nodes);
            }).catch(function(e) {
                rfContainer.innerHTML = '<div style="color:#f59e0b;padding:2rem;text-align:center;">' +
                    '<p>❌ 推演数据加载失败</p><p style="font-size:0.8rem;color:#9ca18c;">' + e.message + '</p>' +
                    '<button onclick="location.reload()" style="margin-top:1rem;">重试</button></div>';
            });
        }, []);

        const onInit = React.useCallback(function(inst) { reactFlowInstance.current = inst; rfInstance = inst; }, []);

        const onNodeClick = React.useCallback(function(_, node) {
            console.group('%c🖱️ 点击节点 %c' + (node.data?.label || '#' + node.id),
                'color:#f59e0b;font-weight:bold', 'color:#d4d0c0');
            console.log('节点 ID:', node.id);
            console.log('标签类型:', node.data?.labelType);
            console.log('属性:', node.data?.props);
            console.log('位置:', node.position);
            console.groupEnd();
            selectedNode = node;
            selectedEdge = null;
            sidebarMode = 'view';
            openSidebar();
            var btn = document.getElementById('wargameBtn');
            if (_startNode && !copeModeId) {
                _endNode = node;
                _pinnedNode = node;
                updateWargameBtnLabel();
                return;
            }
            _startNode = node;
            _endNode = null;
            _pinnedNode = node;
            if (btn) btn.disabled = false;
            if (!copeModeId) {
                // 退出搜索模式，清空画布，展开下游
                _searchMode = false;
                _lastNeighborId = null;
                window._clearCanvas();
                var clickedId = node.id;
                _doExpand(node).then(function() {
                    if (sidebarEl.classList.contains('open')) {
                        var curNodes = _getNodes();
                        var refreshed = curNodes.find(function(n) { return String(n.id) === String(clickedId); });
                        if (refreshed) { selectedNode = refreshed; renderSidebar(); }
                    }
                });
            }
            updateWargameBtnLabel();
        }, []);

        const onEdgeClick = React.useCallback((_, edge) => {
            selectedEdge = edge; selectedNode = null; sidebarMode = 'view-edge'; openSidebar();
        }, []);

        const onPaneClick = React.useCallback(() => closeSidebar(), []);

        const onConnect = React.useCallback((params) => {
            var connProps = {};
            if (copeModeId) connProps.copy_version = copeModeId;
            GraphCRUD.createEdge(params.source, params.target, 'R_CONTAINS', connProps).then(function() {
                if (_lastNeighborId) { loadNeighborhood(_lastNeighborId); } else { loadAndRender(); }
            }).catch(function(e) { alert('建立关系失败: ' + e.message); });
        }, []);

        return React.createElement(ReactFlow, {
            nodes, edges,
            onNodesChange: (changes) => setNodes((nds) => applyNodeChanges(changes, nds)),
            onEdgesChange: (changes) => setEdges((eds) => applyEdgeChanges(changes, eds)),
            onConnect, onInit, onNodeClick, onEdgeClick, onPaneClick,
            nodeTypes,
            fitView: true,
            fitViewOptions: { padding: 0.3, maxZoom: 1.5 },
            minZoom: 0.1, maxZoom: 3,
            style: { background: 'transparent' },
            defaultEdgeOptions: {
                type: 'smoothstep', zIndex: 0,
                markerEnd: { type: 'arrowclosed', color: '#9ca18c' },
                style: { stroke: '#9ca18c' },
            },
        },
            React.createElement(Background, { color: 'rgba(245,158,11,0.03)', gap: 20 }),
            React.createElement(Controls),
            React.createElement(MiniMap, {
                nodeColor: (n) => LABEL_COLORS[n.data?.labelType] || '#9ca18c',
                maskColor: 'rgba(12,18,10,0.6)',
            })
        );
    };
    const root = ReactDOM.createRoot(rfContainer);
    root.render(React.createElement(App));
}

// ── CDN 轮询 ──

function waitForReactFlow() {
    if (window.ReactFlow && window.ReactDOM) {
        renderApp();
    } else {
        rfContainer.innerHTML = '<div style="color:#f59e0b;padding:2rem;text-align:center;">ReactFlow CDN 加载失败，请刷新页面</div>';
    }
}

// ── 启动 ──

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function() { waitForReactFlow(); });
} else {
    waitForReactFlow();
}

// ═══ 左侧本体分类筛选 - TypeFilterCard 组件（共享函数） ═══
// 兵力态势面板初始化
ForcePanel.init({ red: '红方', blue: '蓝方' });

var ontoFilter = _ontol.TypeFilter.createOntoFilter({
    containerId: 'typeFilterPanel',
    onChange: function(selected) {
        loadAndRender(selected.length ? selected.join(',') : undefined);
    },
});

// 页面加载时立即渲染默认图例
renderColorLegend();

// Delete 键监听 → 走后端删除
document.addEventListener('keydown', function(e) {
    if (e.key === 'Delete' && (selectedNode || selectedEdge)) {
        e.preventDefault();
        deleteSelected();
    }
});
