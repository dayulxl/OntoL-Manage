// ====================================================================
// wargame_graph.js — Layer 2: 图遍历 + 布局引擎
// 职责：BFS 邻域拉取 / 子树过滤 / 有向图布局 / 统一渲染出口
// 依赖：wargame_api.js / wargame_store.js / graph-layout.js (全局)
// ====================================================================

// ═══ 内部工具 ═══

/**
 * 从节点/边列表中按 rootId 展开下游子树（单向 BFS）。
 * 返回过滤后的 {nodes, edges, rootId}。
 *
 * @param {Array} nodeList — [{id, labels, properties}, ...]
 * @param {Array} edgeList — [{source, target, type, eid, props}, ...]
 * @param {string} rootId   — 根节点 ID（source_id 或副本 id(n)）
 */
function _filterDownstream(nodeList, edgeList, rootId) {
    var nodeMap = _buildNodeMap(nodeList);
    var edges = _buildEdgeList(edgeList);
    // 根节点匹配：优先直接查，找不到则按 source_id 匹配
    var expandRootId = String(rootId);
    if (!nodeMap[expandRootId]) {
        var matchId = null;
        for (var nid in nodeMap) {
            if (String(nodeMap[nid].properties?.source_id) === expandRootId) { matchId = nid; break; }
        }
        expandRootId = matchId || Object.keys(nodeMap)[0] || '';
    }
    if (!expandRootId || !nodeMap[expandRootId]) return { nodes: [], edges: [], rootId: '' };
    // 单向邻接表（仅下游出边）+ BFS
    var adj = {}, allIds = Object.keys(nodeMap);
    for (var ai = 0; ai < allIds.length; ai++) { adj[allIds[ai]] = []; }
    for (var ei = 0; ei < edges.length; ei++) {
        var e = edges[ei];
        if (nodeMap[e.source] && nodeMap[e.target]) { adj[e.source].push(e.target); }
    }
    var reachable = {}, bfsQ = [expandRootId];
    reachable[expandRootId] = true;
    while (bfsQ.length > 0) {
        var cur = bfsQ.shift(), nbrs = adj[cur];
        if (!nbrs) continue;
        for (var ni = 0; ni < nbrs.length; ni++) {
            if (!reachable[nbrs[ni]]) { reachable[nbrs[ni]] = true; bfsQ.push(nbrs[ni]); }
        }
    }
    // 过滤节点和边
    var filtNodeMap = {}, filtEdgeList = [];
    for (var fid in reachable) { if (nodeMap[fid]) filtNodeMap[fid] = nodeMap[fid]; }
    for (var fei = 0; fei < edges.length; fei++) {
        if (reachable[edges[fei].source] && reachable[edges[fei].target])
            filtEdgeList.push(edges[fei]);
    }
    return { nodes: Object.values(filtNodeMap), edges: filtEdgeList, rootId: expandRootId };
}

/**
 * 按 rootId 展开下游子树并渲染（nodes/edges 由调用方传入）。
 * 调用链：副本初始化 → _expandCopeDownstream → _filterDownstream → _applyDirectedLayout → _renderLayout
 */
function _expandCopeDownstream(rootId, rootX, rootY, nodes, edges, copeName) {
    console.log('%c  📍 _expandCopeDownstream rootId=' + rootId + ' rootX=' + rootX + ' rootY=' + rootY, 'color:#60a5fa');
    edges = edges || [];
    if (!nodes || nodes.length === 0) { console.warn('  ❌ 副本无节点'); return false; }
    console.log('%c  🔢 副本原始数据 → 节点:' + nodes.length + ' 边:' + edges.length, 'color:#9ca18c');
    for (var _di = 0; _di < nodes.length; _di++) {
        console.log('    #' + _di + ' id=' + nodes[_di].id + ' source_id=' + (nodes[_di].properties?.source_id) + ' name=' + (nodes[_di].properties?.name));
    }
    var result = _filterDownstream(nodes, edges, rootId);
    console.log('%c  📊 _filterDownstream 结果 → rootId=' + result.rootId + ' 节点:' + result.nodes.length + ' 边:' + result.edges.length, 'color:#60a5fa');
    if (!result.rootId || result.nodes.length === 0) { console.warn('  ❌ 过滤后无节点'); return false; }
    var layout = _applyDirectedLayout(
        _buildNodeMap(result.nodes), result.edges,
        result.rootId, rootX || 600, rootY || 400);
    console.log('%c  🎨 布局完成 → 节点:' + layout.nodes.length + ' 边:' + layout.edges.length, 'color:#60a5fa');
    _renderLayout(layout.nodes, layout.edges, result.rootId, copeName || '推演副本');
    rfInstance?.fitView({ padding: 0.3, maxZoom: 1.5, duration: 400 });
    return true;
}

/**
 * 全系统唯一渲染出口 — 将布局结果写入 ReactFlow。
 * 副本展开 / 邻域展开 / 普通展开 全走此函数。
 */
/**
 * 原子刷画布 — 先 flushSync 清空，再写入。
 * flushSync 强制清空立即渲染，后续 _setNodes 走下一帧，两步不合并。
 */
function _flushRender(nodes, edges, centerId, centerLabel) {
    if (!_setNodes || !_setEdges) return;
    window._clearCanvas();
    _setNodes(nodes);
    _setEdges(edges);
    if (centerId !== undefined && centerId !== null) _lastNeighborId = centerId;
    if (selectedNode && centerId && String(selectedNode.id) === String(centerId) && sidebarEl.classList.contains('open')) {
        var _refreshed = nodes.find(function(n2) { return String(n2.id) === String(centerId); });
        if (_refreshed) { selectedNode = _refreshed; renderSidebar(); }
    }
    var btn = document.getElementById('wargameBtn');
    if (btn) btn.disabled = false;
    var label = '';
    if (nodes.length) {
        label = '实体: ' + nodes.length + ' | 关系: ' + edges.length;
        if (centerLabel) label += ' (子树: ' + centerLabel + ')';
    }
    document.getElementById('nodeCount').textContent = label || '—';
}

function _renderLayout(nodes, edges, centerId, centerLabel) {
    if (!nodes.length) return;
    _flushRender(nodes, edges, centerId, centerLabel);
}

// ═══ 底层 API — 查单个节点下游邻居 ═══

/** 查原始节点下游邻居 — /sandbox-wargame /ontology /view-model 共用 */
async function _fetchOriginalDownstreamNeighbors(nodeId) {
    try {
        var resp = await api('/neighborhood/' + nodeId + '?depth=1&direction=downstream&copy_version=');
        if (!resp || !resp.node) return { neighbors: [], edgeList: [] };
        var neighbors = resp.neighbors || [], edgeList = [];
        for (var i = 0; i < neighbors.length; i++) {
            var nb = neighbors[i];
            if (!nb.edge) continue;
            edgeList.push({ source: String(nb.edge.source_id), target: String(nb.edge.target_id), type: nb.edge.type,
                eid: String(nb.edge.id || (nb.edge.source_id + '-' + nb.edge.target_id + '-' + nb.edge.type)), props: nb.edge.properties || {} });
        }
        return { neighbors: neighbors, edgeList: edgeList };
    } catch (_) { return { neighbors: [], edgeList: [] }; }
}

/** 查副本节点下游邻居 — /sandbox-wargame-copy-forward-chain 专用 */
async function _fetchCopyDownstreamNeighbors(nodeId, copyVersion) {
    try {
        var resp = await api('/neighborhood/' + nodeId + '?depth=1&direction=downstream&copy_version=' + encodeURIComponent(copyVersion));
        if (!resp || !resp.node) return { neighbors: [], edgeList: [] };
        var neighbors = resp.neighbors || [], edgeList = [];
        for (var i = 0; i < neighbors.length; i++) {
            var nb = neighbors[i];
            if (!nb.edge) continue;
            edgeList.push({ source: String(nb.edge.source_id), target: String(nb.edge.target_id), type: nb.edge.type,
                eid: String(nb.edge.id || (nb.edge.source_id + '-' + nb.edge.target_id + '-' + nb.edge.type)), props: nb.edge.properties || {} });
        }
        return { neighbors: neighbors, edgeList: edgeList };
    } catch (_) { return { neighbors: [], edgeList: [] }; }
}

// ═══ 通用 BFS 下游展开 ═══

/**
 * 通用 BFS 下游展开 — 沿出边方向逐层拉取，合并成 {nodeMap, edgeList}。
 * maxDepth ≤10：记录 depth + 输出进度日志（_doExpand 场景）
 * maxDepth >10：不记录 depth、不输出日志（loadNeighborhood 场景）
 *
 * @param {number}      centerId   — 中心节点 ID
 * @param {Object|null} centerNode — 可选，预填充的中心节点 {labels, properties}
 * @param {number}      maxDepth   — 下游最大深度
 * @returns {{ nodeMap, edgeList, round, totalCalls }}
 */
async function _bfsDownstream(centerId, centerNode, maxDepth) {
    maxDepth = (maxDepth != null) ? maxDepth : 30;
    var isShallow = maxDepth <= 10;               // ≤10 层 → 记录 depth + 输出日志
    var maxRounds = Math.max(200, maxDepth * 30);  // 迭代上限 > 深度上限
    var nodeMap  = {};
    var edgeList = [];
    var edgeSeen = new Set();
    var seen     = new Set([String(centerId)]);
    var queue    = [{id: String(centerId), depth: 0}];
    var round    = 0;
    var totalCalls = 0;

    // 预填充中心节点
    if (centerNode) {
        nodeMap[String(centerId)] = { id: String(centerId), labels: centerNode.labels || [], properties: centerNode.properties || {}, depth: 0 };
    }

    while (queue.length > 0 && round < maxRounds) {
        round++;
        var batch = queue.splice(0, Math.min(8, queue.length));
        totalCalls += batch.length;
        if (isShallow) console.log('%c🔄 BFS 第 ' + round + ' 轮 %c— 查询 ' + batch.length + ' 个节点 (队列剩余 ' + queue.length + ')', 'color:#3b82f6', 'color:#9ca18c');

        var results = await Promise.allSettled(
            batch.map(function(d) {
                // 副本模式 → 查副本下游；非副本 → 查原始下游
                var fetcher = (typeof copeModeId !== 'undefined' && copeModeId)
                    ? _fetchCopyDownstreamNeighbors(d.id, copeModeId)
                    : _fetchOriginalDownstreamNeighbors(d.id);
                return fetcher.then(function(r) { return { parentId: d.id, parentDepth: d.depth, neighbors: r.neighbors, edgeList: r.edgeList }; });
            })
        );
        for (var ri = 0; ri < results.length; ri++) {
            var rv = results[ri];
            if (rv.status !== 'fulfilled' || !rv.value) continue;
            var pd       = rv.value.parentDepth;
            var parentId = rv.value.parentId;
            // 邻居
            for (var ni = 0; ni < rv.value.neighbors.length; ni++) {
                var nb         = rv.value.neighbors[ni];
                var nid        = nb.node_sf;
                var childDepth = pd + 1;
                if (childDepth > maxDepth) continue;
                if (!seen.has(nid)) {
                    seen.add(nid);
                    var ne = { id: nid, labels: nb.labels || [], properties: nb.properties || {} };
                    if (isShallow) ne.depth = childDepth;
                    nodeMap[nid] = ne;
                    queue.push({id: nid, depth: childDepth});
                }
            }
            // 边
            for (var ei = 0; ei < rv.value.edgeList.length; ei++) {
                var e    = rv.value.edgeList[ei];
                var ekey = String(e.eid);
                if (!edgeSeen.has(ekey)) {
                    edgeSeen.add(ekey);
                    edgeList.push(e);
                }
            }
        }
    }
    return { nodeMap: nodeMap, edgeList: edgeList, round: round, totalCalls: totalCalls };
}

// ═══ 展开入口 ═══

/**
 * 统一展开入口 — 点击节点时触发。
 * 副本模式：基于已有数据过滤子树并渲染
 * 普通模式：BFS 拉取邻域 → 有向图布局 → 渲染
 */
async function _doExpand(node) {
    if (!_setNodes || !_setEdges) return;
    _pinnedNode = node;
    selectedNode = node;
    console.group('%c🌳 展开本体子树 %c' + (node.data?.label || '#' + node.id),
        'color:#f59e0b;font-weight:bold', 'color:#d4d0c0');
    console.log('根节点 ID:', node.id, '| 类型:', node.data?.labelType);
    var expandStart = performance.now();
    try {
        // 推演副本模式：有副本节点时基于图数据筛选子树；无时走正常 API 查主图邻域
        if (copeModeId && _hasCopyNodes) {
            try {
                var _resp = await fetch(COPE_API + '/' + copeModeId + '/graph');
                if (_resp.ok) {
                    var _data = await _resp.json();
                    if (_data.nodes && _data.nodes.length > 0) {
                        _expandCopeDownstream(node.id, node.position.x, node.position.y, _data.nodes, _data.edges, _data.cope_name);
                        console.log('%c✅ 推演副本筛选完成', 'color:#10b981;font-weight:bold', 'color:#9ca18c');
                        console.groupEnd();
                        return;
                    }
                }
            } catch (_) {}
        }
        // 构造中心节点对象，传给 BFS
        var _centerProps = Object.assign({}, node.data?.props);
        if (!_centerProps.name && node.data?.label) { _centerProps.name = node.data.label; }
        var centerNode = { labels: [node.data?.labelType || 'Entity'], properties: _centerProps };
        // 拉全部下游（最多10层）
        var r = await _bfsDownstream(node.id, centerNode, 10);
        if (Object.keys(r.nodeMap).length === 1 && r.edgeList.length === 0) {
            console.log('%cℹ️ 种子节点无关联邻居 %c— 仅展示单节点', 'color:#f59e0b', 'color:#9ca18c');
        }
        // 布局 → 渲染
        var _layout = _applyDirectedLayout(r.nodeMap, r.edgeList, String(node.id), node.position.x, node.position.y);
        _renderLayout(_layout.nodes, _layout.edges, node.id, node.data?.label);
        var elapsed = (performance.now() - expandStart).toFixed(0);
        console.log('%c✅ 展开完成 %c— ' + Object.keys(r.nodeMap).length + ' 个实体, ' + r.edgeList.length + ' 条关系, BFS ' + r.round + ' 轮, 共 ' + r.totalCalls + ' 次邻域查询, 耗时 ' + elapsed + 'ms',
            'color:#10b981;font-weight:bold', 'color:#9ca18c');
        console.groupEnd();
        rfInstance?.fitView({ padding: 0.3, duration: 400 });
    } catch (e) {
        console.error('%c❌ 展开失败:', 'color:#ef4444', e);
        console.groupEnd();
    }
}

/**
 * BFS 邻域查询（30 轮）→ 有向图布局 → 渲染。
 * 用于拖拽连线后 / 删除后 / 从搜索结果展开时刷新画布。
 */
async function loadNeighborhood(nodeId) {
    try {
        var r = await _bfsDownstream(nodeId, null, 30);
        var layout = _applyDirectedLayout(r.nodeMap, r.edgeList, String(nodeId), 600, 400);
        _renderLayout(layout.nodes, layout.edges, String(nodeId),
            r.nodeMap[String(nodeId)]?.properties?.name || r.nodeMap[String(nodeId)]?.properties?.title);
        rfInstance?.fitView({ padding: 0.3, maxZoom: 1.5, duration: 400 });
    } catch (e) { console.error('邻域查询失败:', e); }
}

/** 关键词搜索节点 → 逐个加载详情 → 渲染。_searchMode 阻止 loadData 竞态覆盖。 */
async function searchNodes() {
    var kw = document.getElementById('searchInput')?.value?.trim();
    if (!kw) { alert('请输入搜索关键词'); return; }
    try {
        // 副本模式查副本，非副本查原始
        var cv = (typeof copeModeId !== 'undefined' && copeModeId) ? copeModeId : '';
        var results = await api('/search?keyword=' + encodeURIComponent(kw) + '&limit=30&copy_version=' + encodeURIComponent(cv));
        if (!results.length) { alert('未找到匹配实体'); return; }
        // 按 id 去重搜索结果
        var seen = new Set(), uniq = [];
        for (var i = 0; i < results.length; i++) {
            var nid = String(results[i].id);
            if (!seen.has(nid)) { seen.add(nid); uniq.push(results[i]); }
        }
        // 逐个拉详情
        var allNodes = [], done = new Set();
        for (var j = 0; j < uniq.length; j++) {
            var uid = String(uniq[j].id);
            if (done.has(uid)) continue;
            done.add(uid);
            try { var d = await api('/nodes/' + uniq[j].id); allNodes.push(d); }
            catch (_) { allNodes.push(uniq[j]); }
        }
        if (_setNodes && _setEdges) {
            _searchMode = true;
            _lastNeighborId = null;
            var ns = allNodes.map(toFlowNode);
            var es = nodesToEdges(allNodes);
            _flushRender(ns, es, null, '搜索: ' + kw);
            rfInstance?.fitView({ padding: 0.3, maxZoom: 1.5, duration: 400 });
        }
    } catch (e) { alert('搜索失败: ' + e.message); }
}

/** 清空搜索，全量重载 */
async function clearSearch() {
    document.getElementById('searchInput').value = '';
    _lastNeighborId = null;
    _searchMode = false;  // 退出搜索模式
    // 重置左侧本体分类筛选（clear 内部触发 onChange → loadAndRender）
    if (typeof ontoFilter !== 'undefined' && ontoFilter && ontoFilter.filter) {
        ontoFilter.filter.clear();
    } else {
        _refreshGraph();
    }
}

/** 全量重新加载数据并渲染（不进邻域模式） */
// 按 level 分列 + 父子对齐（子节点垂直对齐到父节点），与世界建模（/ontology）默认排序一致
// 参数: nodes — ReactFlow 节点数组；edges — ReactFlow 边数组
// 返回: 布局后的 nodes（原地修改 position）
function _applyLevelLayout(nodes, edges) {
    var GAP_X = 180, GAP_Y = 90;
    var nodeById = {};
    nodes.forEach(function (curNode) { nodeById[String(curNode.id)] = curNode; });
    // level 属性 → 行号（L0 → 0 行，L1 → 1 行 ...，父在上、子在下）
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
    // 递归布局：叶子先占位（x 递增），父节点取子节点 x 中间值，y = level 行号（父上子下）
    var xCursor = 0;
    var placed = {};
    function layout(nodeId) {
        var children = childrenMap[nodeId] || [];
        var curNode = nodeById[nodeId];
        placed[nodeId] = true;
        if (!children.length) {
            var leafX = xCursor * GAP_X;
            xCursor++;
            if (curNode) curNode.position = { x: leafX, y: GAP_Y * (levelOf[nodeId] || 0) };
            return leafX;
        }
        var childXs = children.map(function (childId) { return layout(childId); });
        // 父节点对齐到第一个子节点（父与子在同一列）
        var parentX = childXs[0];
        if (curNode) curNode.position = { x: parentX, y: GAP_Y * (levelOf[nodeId] || 0) };
        return parentX;
    }
    roots.forEach(function (rootId) { layout(String(rootId.id)); });
    // 孤立/环内节点兜底
    nodes.forEach(function (curNode) {
        if (!placed[String(curNode.id)]) {
            curNode.position = { x: xCursor * GAP_X, y: GAP_Y * (levelOf[String(curNode.id)] || 0) };
            xCursor++;
        }
    });
    return nodes;
}

async function loadAndRender(ontType) {
    if (_searchMode) return;
    try {
        _lastNeighborId = null;
        const { nodes: nodeData, schema, edges } = await loadData(ontType);
        schemaData = schema;
        // 默认按 level 数字排序（L0→L1→L2...），与世界建模一致
        nodeData.sort(function (itemA, itemB) {
            var levelA = parseInt(String((itemA.properties && itemA.properties.level) || '').replace(/\D/g, ''), 10) || 0;
            var levelB = parseInt(String((itemB.properties && itemB.properties.level) || '').replace(/\D/g, ''), 10) || 0;
            if (levelA !== levelB) return levelA - levelB;
            return String((itemA.properties && itemA.properties.name) || '').localeCompare(String((itemB.properties && itemB.properties.name) || ''));
        });
        const ns = nodeData.map(toFlowNode);
        const es = edgesToFlow(edges);
        // 按 level 分列 + 父子对齐（父节点左，子节点依次右排）
        _applyLevelLayout(ns, es);
        if (_setNodes && _setEdges) {
            _flushRender(ns, es, null, ontType || null);
            rfInstance?.fitView({ padding: 0.3, maxZoom: 1.5, duration: 400 });
        }
        // 只在全量刷新时更新筛选面板；筛选触发的加载不更新（避免面板统计被过滤数据覆盖）
        if (!ontType && typeof ontoFilter !== 'undefined' && ontoFilter) ontoFilter.loadFromNodes(nodeData);
    } catch (e) { alert('加载失败: ' + e.message); }
}
