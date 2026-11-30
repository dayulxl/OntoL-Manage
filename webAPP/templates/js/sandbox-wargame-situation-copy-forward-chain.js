// ====================================================================
// sandbox_wargame.js — Layer 4: React 入口
// 职责：ReactFlow mount / 事件回调 / CDN 轮询 / 启动代码
// 依赖：所有下层文件（通过 <script> 加载顺序保证）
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
            // 暴露 setter/getter 给全部域函数
            _setNodes = setNodes;
            _setEdges = setEdges;
            _getNodes = () => nodesRef.current;
            _getEdges = () => edgesRef.current;

            const urlParams = new URLSearchParams(window.location.search);
            const copeIdFromUrl = urlParams.get('id');
            if (copeIdFromUrl && !copeModeId) {
                // 副本模式：隐藏本体筛选 + 图例
                $('#typeFilterPanel, #colorLegend').hide();
                loadCopeGraph(copeIdFromUrl).then(function() {
                    refreshCopeSwitcher(copeIdFromUrl);
                    refreshCopeInfo();
                }).catch(e => {
                    rfContainer.innerHTML = `<div style="color:#f59e0b;padding:2rem;text-align:center;">
                        <p>❌ 推演副本加载失败</p><p style="font-size:0.8rem;color:#9ca18c;">${e.message}</p>
                        <button onclick="exitCopeMode()" style="margin-top:1rem;">退出推演模式</button></div>`;
                });
            } else {
                loadData().then(({ nodes: nodeData, schema, edges }) => {
                    schemaData = schema;
                    const ns = nodeData.map(toFlowNode);
                    const es = edgesToFlow(edges);
                    setNodes(ns);
                    setEdges(es);
                    reactFlowInstance.current?.fitView({ padding: 0.3, maxZoom: 1.5 });
                }).catch(e => {
                    rfContainer.innerHTML = `<div style="color:#f59e0b;padding:2rem;text-align:center;">
                        <p>❌ 推演数据加载失败</p><p style="font-size:0.8rem;color:#9ca18c;">${e.message}</p>
                        <button onclick="location.reload()" style="margin-top:1rem;">重试</button></div>`;
                });
            }
        }, []);

        const onInit = React.useCallback((inst) => { reactFlowInstance.current = inst; rfInstance = inst; }, []);

        const onNodeClick = React.useCallback((_, node) => {
            console.group('%c🖱️ 点击节点 %c' + node.data?.label,
                'color:#f59e0b;font-weight:bold', 'color:#d4d0c0');
            console.log('节点 ID:', node.id);
            console.log('标签类型:', node.data?.labelType);
            console.log('属性:', node.data?.props);
            console.log('位置:', node.position);
            console.groupEnd();
            selectedNode = node;
            _pinnedNode = node;
            selectedEdge = null;
            sidebarMode = 'view';
            openSidebar();
            $('#wargameBtn').prop('disabled', false);
            if (!copeModeId) {
                _searchMode = false;
                var clickedId = node.id;
                _doExpand(node).then(function() {
                    if (sidebarEl.classList.contains('open')) {
                        var curNodes = _getNodes();
                        var refreshed = curNodes.find(function(n) { return String(n.id) === String(clickedId); });
                        if (refreshed) { selectedNode = refreshed; renderSidebar(); }
                    }
                });
            }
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
            }).catch(e => alert('建立关系失败: ' + e.message));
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

// 页面加载时立即渲染默认图例 + 本体分类筛选
renderColorLegend();
var ontoFilter = _ontol.TypeFilter.createOntoFilter({
    containerId: 'typeFilterPanel',
    onChange: function(selected) {
        loadAndRender(selected.length ? selected.join(',') : undefined);
    },
});

// ── 副本下拉切换（仅本页使用）──

async function refreshCopeSwitcher(currentId) {
    var $sel = $('#copeSwitcher');
    if (!$sel.length) return;
    try {
        var rows = await fetchCopeVersions();
        var html = '';
        for (var i = 0; i < rows.length; i++) {
            var r = rows[i];
            var sel = r.id === currentId ? ' selected' : '';
            html += '<option value="' + r.id + '"' + sel + '>' + r.name + ' (' + r.init_note_name + ')</option>';
        }
        $sel.html(html);
        if (rows.length > 0) $sel.css('display', 'inline-block');
    } catch (e) { console.error('加载副本列表失败:', e); }
}

function switchCope(copeId) {
    if (!copeId || copeId === copeModeId) return;
    window.location.href = '/sandbox-wargame-copy-forward-chain?id=' + copeId;
}

/** 切换推演模式 → 更新副本配置字段 */
async function switchCopeMode(mode) {
    if (!copeModeId) return;
    try {
        await fetch(COPE_API + '/' + copeModeId, {
            method: 'PUT', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ cope_mode: mode }),
        });
        console.log('✅ 推演模式已更新: ' + mode);
    } catch (e) { console.warn('更新推演模式失败: ' + e.message); }
}

// ═══ 副本操作（仅本页使用） ═══

/** 重新克隆 — 根据副本模式寻路 → 检查公理 → 克隆，不推演 */
async function clearCopeNodes() {
    if (!copeModeId) { alert('副本ID为空'); return; }
    var d = await fetchCopeMeta(copeModeId);
    if (!d) { alert('副本数据为空'); return; }
    // 雪花 ID 用字符串避免 JS Number 精度丢失（>2^53）
    var initNodeId = String(d.init_note_id || '');
    var targetNodeId = String(d.target_note_id || '');
    var copeMode = d.cope_mode;
    var edgeType = d.init_rel_name;
    if (!initNodeId) { alert('副本缺少初始节点'); return; }
    if (!confirm('确定重新克隆副本「' + (d.name || d.cope_name) + '」？\n\n将清空所有副本节点，根据副本模式重新寻路并克隆。')) return;
    var $btn = $('#reReasonBtn');
    if ($btn.length) { $btn.prop('disabled', true).text('⏳ 重新克隆中...'); }
    try {
        var resp = await fetch(COPE_INFER_API + '/' + copeModeId + '/reclone', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                copy_version: copeModeId,
                cope_mode: copeMode,
                init_node_id: initNodeId,
                target_node_id: targetNodeId,
                edge_type: edgeType,
                cost_prop: (copeMode === '03') ? edgeType : '',
                value_prop: (copeMode === '04') ? edgeType : '',
            }),
        });
        if (!resp.ok) throw new Error(await resp.text());
        // 读取 SSE 流
        var reader = resp.body.getReader();
        var decoder = new TextDecoder();
        var buffer = '';
        while (true) {
            var chunk = await reader.read();
            if (chunk.done) break;
            buffer += decoder.decode(chunk.value, { stream: true });
            var lines = buffer.split('\n');
            buffer = lines.pop() || '';
            for (var i = 0; i < lines.length; i++) {
                var line = lines[i].trim();
                if (!line.startsWith('data: ')) continue;
                try {
                    var ev = JSON.parse(line.slice(6));
                    console.log('🔄 reclone', ev.step, ev.event, ev.message);
                } catch (e2) {}
            }
        }
        console.log('✅ 重新克隆完成');
        await loadCopeGraph(copeModeId);
    } catch (e) { alert('重新克隆失败: ' + e.message); }
    if ($btn.length) { $btn.prop('disabled', false).text('🔄 重新克隆'); }
}

async function reReason() {
    if (!copeModeId) { alert('进入副本模式才可以重新推理'); return; }
    var d = await fetchCopeMeta(copeModeId);
    if (!d) { alert('副本数据为空'); return; }
    var initNodeId = d.init_note_id;
    if (!confirm('确定重新克隆「' + (d.name || d.cope_name) + '」？\n\n将清空所有副本节点，从原始数据重新克隆。')) return;
    try {
        var resp = await fetch(COPE_API + '/' + copeModeId + '/nodes', { method: 'DELETE' });
        if (!resp.ok) throw new Error('HTTP ' + resp.status);
        var data = await resp.json();
        console.log('🗑 已清空 ' + data.node_count + ' 个副本节点');
        if (initNodeId) {
            var cloneResp = await fetch(COPE_API + '/' + copeModeId + '/clone?init_node_id=' + encodeURIComponent(initNodeId), { method: 'POST' });
            if (cloneResp.ok) console.log('✅ 重新克隆完成');
        }
        await loadCopeGraph(copeModeId);
    } catch (e) { alert('重新克隆失败: ' + e.message); }
}

/** 再次推理 — 不重新克隆，直接在已有副本节点上推理 */
async function reInferStart() {
    if (!copeModeId) { alert('进入副本模式才可以执行再次推理'); return; }
    var d = await fetchCopeMeta(copeModeId);
    if (!d) { alert('副本数据为空'); return; }
    var initNodeId = String(d.init_note_id || '');
    if (!initNodeId) { alert('副本缺少初始节点'); return; }
    var conf = _parseConfidence();
    var $btn = $('#reInferBtn');
    if ($btn.length) { $btn.prop('disabled', true).text('⏳ 推理中...'); }
    var allEdgeCards = [], allLogs = [];
    try {
        var result = await _readReasoningSSE(COPE_INFER_API + '/' + copeModeId + '/re-infer', {
            init_node_id: initNodeId, confidence_threshold: conf.value,
            init_node_props: d.precondition ? { ontoL_precondition: d.precondition } : null,
        });
        allEdgeCards = result.edgeCards;
        allLogs = result.logs;
        console.log('✅ 再次推理完成');
        await loadCopeGraph(copeModeId);
        _renderCopeResult(allEdgeCards, allLogs, initNodeId, copeModeId);
    } catch (e) {
        console.error('❌ 再次推理失败:', e.message);
        var $el = $('#copeTabInfer');
        if ($el.length) $el.html('<div style="text-align:center;padding:2rem;color:#ef4444;font-size:0.8rem;">❌ 再次推理失败<br><span style="font-size:0.7rem;">' + escHtml(e.message) + '</span></div>');
    } finally {
        if ($btn.length) { $btn.prop('disabled', false).text('🔄 再次推理'); }
    }
}

// ═══ 右侧 Tab 面板 ═══

function toggleRightPanel() {
    $('#copeRightPanel').toggleClass('open');
}

function switchCopeTab(name) {
    $('.cope-tab').removeClass('active');
    $('.cope-tab-content').removeClass('active');
    var tabs = $('.cope-tab');
    if (name === 'info') { $(tabs[0]).addClass('active'); $('#copeTabInfo').addClass('active'); }
    else if (name === 'chat') { $(tabs[1]).addClass('active'); $('#copeTabChat').addClass('active'); }
    else if (name === 'infer') { $(tabs[2]).addClass('active'); $('#copeTabInfer').addClass('active'); }
}

/** 渲染副本信息到 Tab 1 */
async function refreshCopeInfo() {
    var $el = $('#copeTabInfo');
    if (!$el.length) return;
    if (!copeModeId) { $el.html('<div style="text-align:center;padding:2rem;color:var(--text-dim);">暂无副本</div>'); return; }
    try {
        var d = await fetchCopeMeta(copeModeId);
        if (!d) { $el.html('<div style="text-align:center;padding:2rem;color:var(--text-dim);">副本不存在</div>'); return; }
        var copeModeMap = { '00': '最短路径', '01': '最优模式', '02': '全链路模式', '03': '最小代价', '04': '最大价值' };
        var nodeCount = _getNodes ? _getNodes().length : 0;
        var edgeCount = _getEdges ? _getEdges().length : 0;
        var copeStatusLabel = (window._ontol && window._ontol.statusLabels) ? window._ontol.statusLabels[d.cope_version_status] : '';
        var copeModeLabel = copeModeMap[d.cope_mode || '00'];
        var h = '';
        h += '<div class="cope-info-section"><div class="cope-info-title">副本名称</div><div class="cope-info-value" style="color:#10b981;font-weight:600;">' + escHtml(d.cope_name || d.name) + '</div></div>';
        h += '<div class="cope-info-section"><div class="cope-info-title">副本 ID</div><div class="cope-info-value" style="font-size:0.7rem;font-family:monospace;">' + escHtml(d.id) + '</div></div>';
        h += '<div class="cope-info-section"><div class="cope-info-title">状态</div><div class="cope-info-value">' + escHtml(copeStatusLabel) + '</div></div>';
        h += '<div class="cope-info-section"><div class="cope-info-title">置信度</div><div class="cope-info-value">' + escHtml(d.confidence) + '</div></div>';
        h += '<div class="cope-info-section"><div class="cope-info-title">副本类型</div><div class="cope-info-value">' + escHtml(copeModeLabel) + '</div></div>';
        h += '<div class="cope-info-section"><div class="cope-info-title">初始节点</div><div class="cope-info-value">' + escHtml(d.init_note_name) + '</div></div>';
        h += '<div class="cope-info-section"><div class="cope-info-title">初始节点雪花ID</div><div class="cope-info-value" style="font-size:0.7rem;font-family:monospace;">' + escHtml(d.init_note_id) + '</div></div>';
        h += '<div class="cope-info-section"><div class="cope-info-title">目标节点</div><div class="cope-info-value">' + escHtml(d.target_note_name) + '</div></div>';
        h += '<div class="cope-info-section"><div class="cope-info-title">目标节点雪花ID</div><div class="cope-info-value" style="font-size:0.7rem;font-family:monospace;">' + escHtml(d.target_note_id) + '</div></div>';
        h += '<div class="cope-info-section"><div class="cope-info-title">初始方向</div>';
        h += '<select id="copeInfoInitRel" style="width:100%;padding:0.35rem;border:1px solid var(--border);border-radius:4px;background:var(--bg-input);color:var(--text);font-size:0.82rem;">';
        h += '<option value="">-- 加载中... --</option>';
        h += '</select>';
        h += '</div>';
        h += '<div class="cope-info-section" style="text-align:center;">';
        h += '<button id="copeInfoSaveBtn" onclick="saveCopePanelFields()" style="background:rgba(16,185,129,0.2);border:1px solid #10b981;color:#10b981;padding:0.4rem 1.5rem;border-radius:6px;cursor:pointer;font-weight:600;">💾 保存</button>';
        h += '</div>';
        if (d.description) {
            h += '<div class="cope-info-section"><div class="cope-info-title">描述</div><div class="cope-info-value">' + escHtml(d.description) + '</div></div>';
        }
        h += '<div class="cope-info-section"><div class="cope-info-title">统计</div>';
        h += '<div class="cope-info-row"><span class="key">画布节点数</span><span class="val" style="color:#f59e0b;">' + nodeCount + '</span></div>';
        h += '<div class="cope-info-row"><span class="key">画布边数</span><span class="val" style="color:#f59e0b;">' + edgeCount + '</span></div>';
        if (d.create_time) h += '<div class="cope-info-row"><span class="key">创建时间</span><span class="val">' + escHtml(d.create_time) + '</span></div>';
        h += '</div>';
        $el.html(h);
        // 根据初始节点查询下游边类型，动态填充初始方向下拉框
        _loadInitRelOptions(String(d.init_note_id), d.init_rel_name || d.init_rel_id || '', '#copeInfoInitRel');
    } catch (e) {
        $el.html('<div style="text-align:center;padding:2rem;color:#ef4444;">加载失败: ' + escHtml(e.message) + '</div>');
    }
}

/** 副本面板保存按钮 — 更新目标节点和初始方向到 relation 表 */
async function saveCopePanelFields() {
    if (!copeModeId) { alert('副本ID为空'); return; }
    var initRelVal = $('#copeInfoInitRel').val().trim();
    var initRelName = initRelVal;
    var initRelId = initRelVal;
    var d = await fetchCopeMeta(copeModeId);
    var initNoteId = d ? String(d.init_note_id || '') : '';
    var initNoteName = d ? String(d.init_note_name || '') : '';
    var targetId = d ? String(d.target_note_id || '') : '';
    var targetName = d ? String(d.target_note_name || '') : '';
    var $btn = $('#copeInfoSaveBtn');
    if ($btn.length) { $btn.prop('disabled', true).text('⏳ 保存中...'); }
    try {
        var resp = await fetch(COPE_API + '/' + copeModeId + '/relation', {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                ontol_cope_config_id: copeModeId,
                init_note_id: initNoteId,
                init_note_name: initNoteName,
                target_note_id: targetId,
                target_note_name: targetName,
                init_rel_id: initRelId,
                init_rel_name: initRelName,
            }),
        });
        if (!resp.ok) throw new Error(await resp.text());
        console.log('✅ 副本面板保存成功');
    } catch (e) { alert('保存失败: ' + e.message); }
    if ($btn.length) { $btn.prop('disabled', false).text('💾 保存'); }
}

// ═══ AI 对话 — 副本数据调整 ═══

// // 关闭聊天面板 → 切回副本信息 tab
function toggleChatPanel() {
    switchCopeTab('info');
}

// 发送消息
function sendChatMsg() {
    if (_chatStreaming) return;
    var $input = $('#chatInput');
    if (!$input.length) return;
    var text = $input.val().trim();
    if (!text) return;
    $input.val('');
    // 用户消息
    _appendChatMsg('user', text);
    _chatMsgs.push({ role: 'user', content: text });
    var typingEl = _appendChatTyping();
    var msgs = [{ role: 'system', content: SANDBOX_CHAT_PROMPT }].concat(_chatMsgs);
    var modelId = $('#chatModelSelect').val();
    var body = JSON.stringify({ messages: msgs, model: modelId, temperature: 0.3, max_tokens: 4096, tool_mode: 'agent' });
    _chatStreaming = true;
    $('#chatSendBtn').prop('disabled', true);
    fetch('/api/v1/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: body })
        .then(function(r) { if (!r.ok) return r.text().then(function(t) { throw new Error(t); }); return _readChatSSE(r, typingEl); })
        .catch(function(e) { if (typingEl) typingEl.remove(); _appendChatMsg('assistant', '❌ 请求失败: ' + e.message); _chatStreaming = false; $('#chatSendBtn').prop('disabled', false); });
}

var _chatMsgs = [];
var _chatStreaming = false;

function _appendChatMsg(role, content) {
    var $el = $('#chatMsgs');
    if (!$el.length) return null;
    var $div = $('<div class="chat-msg ' + role + '"><div class="chat-msg-content">' + escHtml(content).replace(/\n/g, '<br>') + '</div></div>');
    $el.append($div);
    $el.scrollTop($el[0].scrollHeight);
    return $div[0];
}

function _appendChatTyping() {
    var $el = $('#chatMsgs');
    if (!$el.length) return null;
    var $div = $('<div class="typing-indicator"><span></span><span></span><span></span></div>');
    $el.append($div);
    $el.scrollTop($el[0].scrollHeight);
    return $div[0];
}

function _readChatSSE(resp, typingEl) {
    var reader = resp.body.getReader();
    var decoder = new TextDecoder();
    var buffer = '';
    var toolCalls = {};
    var finalText = '';
    var currentMsgEl = null;

    function pump() {
        return reader.read().then(function(result) {
            if (result.done) {
                if (typingEl) typingEl.remove();
                if (finalText) _chatMsgs.push({ role: 'assistant', content: finalText });
                _chatStreaming = false;
                $('#chatSendBtn').prop('disabled', false);
                return;
            }
            buffer += decoder.decode(result.value, { stream: true });
            var lines = buffer.split('\n');
            buffer = lines.pop() || '';
            for (var i = 0; i < lines.length; i++) {
                var line = lines[i].trim();
                if (!line.startsWith('data: ')) continue;
                var ds = line.substring(6);
                if (ds === '[DONE]') continue;
                try {
                    var evt = JSON.parse(ds);
                    if (evt.type === 'tool_call') {
                        var tid = 'tc_' + Date.now() + '_' + Math.random().toString(36).substr(2,4);
                        toolCalls[tid] = { name: evt.tool, args: evt.args, result: '' };
                        if (typingEl) { typingEl.remove(); typingEl = null; }
                        currentMsgEl = _appendToolCard(tid, toolCalls[tid]);
                    } else if (evt.type === 'tool_result') {
                        for (var tk in toolCalls) {
                            if (toolCalls[tk].name === evt.tool && !toolCalls[tk].result) {
                                toolCalls[tk].result = evt.result;
                                _updateToolCard(tk, toolCalls[tk]);
                                break;
                            }
                        }
                    } else if (evt.type === 'content') {
                        var chunk = evt.content || '';
                        if (chunk) {
                            finalText += chunk;
                            if (typingEl) { typingEl.remove(); typingEl = null; }
                            if (!currentMsgEl || currentMsgEl.classList.contains('tool-card')) {
                                currentMsgEl = _appendChatMsg('assistant', '');
                            }
                            $(currentMsgEl).find('.chat-msg-content').text(function(i, t) { return t + chunk; });
                        }
                    } else if (evt.type === 'done') {
                        if (typingEl) typingEl.remove();
                        if (finalText) _chatMsgs.push({ role: 'assistant', content: finalText });
                        _chatStreaming = false;
                        $('#chatSendBtn').prop('disabled', false);
                        return;
                    } else if (evt.type === 'error') {
                        if (typingEl) typingEl.remove();
                        _appendChatMsg('assistant', '❌ ' + evt.error);
                        _chatStreaming = false;
                        $('#chatSendBtn').prop('disabled', false);
                        return;
                    }
                } catch(_) {}
            }
            $('#chatMsgs').scrollTop($('#chatMsgs')[0] ? $('#chatMsgs')[0].scrollHeight : 0);
            return pump();
        });
    }
    return pump();
}

function _appendToolCard(tcId, tc) {
    var $el = $('#chatMsgs');
    if (!$el.length) return null;
    var a = '';
    try { a = typeof tc.args === 'string' ? tc.args.substring(0,200) : JSON.stringify(tc.args).substring(0,200); } catch(_) {}
    var $div = $('<div class="tool-card chat-msg assistant" id="tc-' + tcId + '">'
        + '<div class="tool-card-header">🔧 ' + escHtml(tc.name) + '</div>'
        + '<div class="tool-card-body">' + escHtml(a) + '</div></div>');
    $el.append($div);
    $el.scrollTop($el[0].scrollHeight);
    return $div[0];
}

function _updateToolCard(tcId, tc) {
    var $card = $('#tc-' + tcId);
    if (!$card.length) return;
    var r = '';
    try { r = typeof tc.result === 'string' ? tc.result.substring(0,500) : JSON.stringify(tc.result).substring(0,500); } catch(_) {}
    $card.find('.tool-card-header').text('✅ ' + escHtml(tc.name));
    $card.find('.tool-card-body').text(escHtml(r));
}

// ═══ 推理结果 → Tab 3 — 推演按钮 & 再次推理 共用 ═══

/** 渲染边卡片到 tab 3。推演按钮和再次推理均走此函数。 */
function _renderCopeResult(edgeCards, logs, initNodeId, copeId) {
    var $el = $('#copeTabInfer');
    if (!$el.length) return;
    var $wrapper = $('<div style="padding:0.5rem;"></div>');
    $wrapper.append('<div style="display:flex;align-items:center;gap:0.8rem;margin-bottom:0.6rem;padding:0.5rem;background:var(--bg-card);border:1px solid var(--border);border-radius:6px;">'
        + '<span style="color:#f59e0b;font-weight:600;">📝 推理结果</span>'
        + '<span style="font-size:0.72rem;color:var(--text-dim);">种子:'+escHtml(String(initNodeId||''))+'</span>'
        + '<span style="font-size:0.72rem;color:var(--text-dim);">共 '+edgeCards.length+' 边</span></div>');
    $el.empty().append($wrapper);
    if (edgeCards.length || logs.length) {
        ReasonerCards.render($wrapper[0], edgeCards, null, logs);
    } else {
        $wrapper.append('<div style="color:var(--text-dim);font-size:0.75rem;text-align:center;padding:1rem;">推理未产生数据</div>');
    }
}

// 拦截 tool_result 中的 call_reasoner → 渲染到 tab 3
var _origUpdateToolCard = _updateToolCard;
_updateToolCard = function(tcId, tc) {
    _origUpdateToolCard(tcId, tc);
    if (tc.name === 'call_reasoner' || tc.name === 'run_chat_reasoning') {
        ReasonerCards.render(tc.result, $('#copeTabInfer'));
        switchCopeTab('infer');
    }
};

// ═══ 推理结果卡片点击编辑（jQuery，按雪花ID从后台查全量数据）═══

/** 初始化推理卡片编辑器 — 创建弹窗 + 绑定全局点击 */
function initInferCardEditor() {
    if ($('#inferEditModal').length) return;
    // 创建编辑弹窗
    var $modal = $('<div id="inferEditModal" class="modal-overlay" style="display:none;">'
        + '<div class="modal-box" style="max-width:560px;max-height:85vh;overflow-y:auto;">'
        + '<h4 id="inferEditTitle" style="color:var(--accent);margin-bottom:0.8rem;"></h4>'
        + '<div id="inferEditLoading" style="text-align:center;padding:2rem;color:var(--text-dim);display:none;">⏳ 加载中...</div>'
        + '<div id="inferEditRows" style="max-height:55vh;overflow-y:auto;"></div>'
        + '<div class="modal-actions" style="margin-top:0.8rem;">'
        + '<button class="btn-ghost infer-edit-cancel">取消</button>'
        + '<button id="inferEditSaveBtn" style="background:var(--accent);color:#000;font-weight:600;">💾 保存</button>'
        + '</div></div>');
    $('body').append($modal);
    // 取消按钮
    $modal.find('.infer-edit-cancel').on('click', function() { $('#inferEditModal').hide(); });
    // 点击遮罩关闭
    $modal.on('click', function(e) { if (e.target === this) $(this).hide(); });

    // ── 点击卡片内三段区域 → 从后台查全量数据并编辑 ──
    $(document).on('click', '#copeResultCards .card-sec', function(e) {
        e.stopPropagation();
        var nsf = $(this).attr('data-nsf');
        var sec = $(this).attr('data-sec'); // "node" | "edge"
        if (!nsf || nsf === 'undefined') { alert('该区域无雪花ID'); return; }
        var url = sec === 'edge' ? '/api/v1/ontology/edges/' + nsf : '/api/v1/ontology/nodes/' + nsf;
        if (copeModeId) url += '?copy_version=' + copeModeId;
        var label = sec === 'edge' ? '边 ' + nsf : '节点 ' + nsf;
        // 显示加载中
        $('#inferEditRows').hide();
        $('#inferEditLoading').show();
        $('#inferEditSaveBtn').hide();
        $('#inferEditTitle').text(label + ' — 加载中...');
        $('#inferEditModal').show();
        // 从后台取全量数据
        $.ajax({
            url: url, method: 'GET',
            success: function(data) {
                var props = {}, name = '';
                if (sec === 'edge') {
                    props = data.rel_props || {};
                    name = props.name || props.rel_type || data.rel_type || '';
                    $('#inferEditSaveBtn').data('nsf', nsf).data('sec', 'edge');
                } else {
                    props = data.props || data.properties || {};
                    name = props.name || props.code || '';
                    $('#inferEditSaveBtn').data('nsf', nsf).data('sec', 'node');
                }
                // 构建编辑表单
                var skip = { id:1, source_id:1, copy_version:1, create_time:1, update_time:1, snowflake_id:1, copy_state:1 };
                var h = '<div style="display:flex;font-size:0.8rem;color:var(--text-dim);padding:0.3rem 0;border-bottom:1px solid var(--border);"><span style="flex:1;font-weight:600;">属性名</span><span style="flex:2;font-weight:600;">值</span></div>';
                var keys = Object.keys(props).sort();
                var cnt = 0;
                for (var i = 0; i < keys.length; i++) {
                    var k = keys[i];
                    if (skip[k]) continue;
                    var v = props[k];
                    if (v === null || v === undefined) v = '';
                    if (typeof v === 'object') v = JSON.stringify(v);
                    v = String(v);
                    h += '<div style="display:flex;gap:0.4rem;align-items:center;padding:0.25rem 0;border-bottom:1px solid rgba(0,212,255,0.04);">'
                        + '<span style="flex:1;font-size:0.78rem;color:var(--accent);word-break:break-all;">' + escHtml(k) + '</span>'
                        + '<input class="edit-prop-val" data-key="' + escHtml(k) + '" value="' + escHtml(v) + '" style="flex:2;font-size:0.78rem;padding:0.3rem 0.4rem;background:var(--bg-input);border:1px solid var(--border);border-radius:4px;color:var(--text);" />'
                        + '</div>';
                    cnt++;
                }
                if (cnt === 0) h += '<div style="color:var(--text-dim);padding:1rem;text-align:center;">无属性</div>';
                $('#inferEditTitle').text(name);
                $('#inferEditRows').html(h).show();
                $('#inferEditLoading').hide();
                $('#inferEditSaveBtn').show();
            },
            error: function(xhr) {
                $('#inferEditLoading').hide();
                $('#inferEditRows').html('<div style="color:#ef4444;padding:1rem;">❌ 查询失败: ' + (xhr.responseText || xhr.status) + '</div>').show();
                $('#inferEditSaveBtn').hide();
            }
        });
    });

    // 保存按钮
    $('#inferEditSaveBtn').on('click', function() {
        var props = {};
        $('#inferEditRows .edit-prop-val').each(function() {
            props[$(this).data('key')] = $(this).val();
        });
        var nsf = $(this).data('nsf');
        var sec = $(this).data('sec');
        var $btn = $(this);
        $btn.prop('disabled', true).text('⏳ 保存中...');
        var url = sec === 'edge' ? '/api/v1/ontology/edges/' + nsf : '/api/v1/ontology/nodes/' + nsf;
        if (copeModeId) url += '?copy_version=' + copeModeId;
        $.ajax({
            url: url, method: 'PUT', contentType: 'application/json',
            data: JSON.stringify({ properties: props }),
            success: function() {
                $('#inferEditModal').hide();
                alert('✅ 已保存');
            },
            error: function(xhr) {
                alert('❌ 保存失败: ' + (xhr.responseText || xhr.status));
            },
            complete: function() {
                $btn.prop('disabled', false).text('💾 保存');
            }
        });
    });
}
initInferCardEditor();

// ═══ 面板拖拽调整宽度（jQuery）═══
(function() {
    var $handle = $('#copeResizeHandle');
    var $panel = $('#copeRightPanel');
    if (!$handle.length || !$panel.length) return;
    var dragging = false, startX, startW;
    $handle.on('mousedown', function(e) {
        dragging = true; startX = e.clientX; startW = $panel.width();
        $handle.addClass('dragging');
        e.preventDefault();
    });
    $(document).on('mousemove', function(e) {
        if (!dragging) return;
        var newW = startW + (startX - e.clientX);
        if (newW < 300) newW = 300;
        if (newW > $(window).width() * 0.8) newW = $(window).width() * 0.8;
        $panel.css('width', newW + 'px');
    }).on('mouseup', function() {
        if (dragging) { dragging = false; $handle.removeClass('dragging'); }
    });
})();

$(document).on('keydown', function(e) {
    if (e.key === 'Delete' && (selectedNode || selectedEdge)) {
        e.preventDefault();
        deleteSelected();
    }
});

// ═══ 对比差异 — 副本 vs 原始 ═══

var _DIFF_KIND = { added:{color:'#34d399',label:'新增'}, modified:{color:'#f59e0b',label:'修改'}, removed:{color:'#ef4444',label:'删除'}, only_cope:{color:'#60a5fa',label:'仅副本'} };
var _DIFF_KIND_DEFAULT = { color: '#9ca18c', label: '' };
var _diffData = null;

function copeDiff() {
    if (!copeModeId) { alert('进入副本模式才可以对比差异'); return; }
    $('#copeDiffModal').show();
    $('#diffContent').html('<div style="text-align:center;padding:2rem;color:var(--text-dim);">⏳ 正在对比差异...</div>');
    $('#diffSummary').text('');
    $('#diffApplyBtn').prop('disabled', true);
    $('#diffStatus').text('');
    $.ajax({
        url: COPE_API + '/' + copeModeId + '/diff',
        method: 'GET',
        success: function(data) {
            _diffData = data;
            var s = data.summary;
            $('#diffSummary').html('节点 <b>' + s.total_nodes + '</b> 个（有差异 <b style="color:#f59e0b;">' + s.nodes_with_diff + '</b> / 仅副本 <b style="color:#60a5fa;">' + s.nodes_only_cope + '</b>）&nbsp;&nbsp;|&nbsp;&nbsp;边 <b>' + s.total_edges + '</b> 条（有差异 <b style="color:#f59e0b;">' + s.edges_with_diff + '</b> / 仅副本 <b style="color:#60a5fa;">' + s.edges_only_cope + '</b>）');
            renderDiffContent();
        },
        error: function(xhr) { $('#diffContent').html('<div style="text-align:center;padding:2rem;color:#ef4444;">❌ 对比失败: ' + escHtml(xhr.responseText || xhr.statusText) + '</div>'); }
    });
}

function closeDiffModal() { $('#copeDiffModal').hide(); _diffData = null; }

// ═══ 渲染 ═══

function renderDiffContent() {
    if (!_diffData) return;
    var showAll = $('#diffShowAll')[0].checked;
    var h = _renderDiffNodes(_diffData.nodes, showAll) + _renderDiffEdges(_diffData.edges, showAll);
    if (!h) h = '<div style="text-align:center;padding:2rem;color:var(--text-dim);">暂无数据</div>';
    $('#diffContent').html(h);
    updateApplyBtnState();
}

function _renderDiffNodes(nodes, showAll) {
    if (!nodes || !nodes.length) return '';
    var h = '';
    for (var i = 0; i < nodes.length; i++) { var nd = nodes[i]; if (showAll || nd.has_diff) h += _renderDiffGroup(nd.sf, nd.name, nd.labels, nd.source_id, nd.has_diff, 'node', nd.diffs, i); }
    return h;
}

function _renderDiffEdges(edges, showAll) {
    if (!edges || !edges.length) return '';
    var h = '';
    for (var i = 0; i < edges.length; i++) { var ed = edges[i]; if (showAll || ed.has_diff) h += _renderDiffGroup(ed.edge_sf, ed.type, null, ed.source_id, ed.has_diff, 'edge', ed.diffs, i); }
    return h;
}

function _renderDiffGroup(sf, name, labels, sourceId, hasDiff, groupType, diffs, index) {
    var border = hasDiff ? 'rgba(245,158,11,0.2)' : 'rgba(255,255,255,0.06)';
    var nameColor = groupType === 'edge' ? 'color:#f59e0b;' : 'color:var(--text);';
    var h = '<div class="diff-group" style="margin-bottom:0.5rem;border:1px solid ' + border + ';border-radius:6px;overflow:hidden;">';
    h += '<div class="diff-group-hd" style="display:flex;align-items:center;gap:0.4rem;padding:0.4rem 0.6rem;background:var(--bg-card);cursor:pointer;font-size:0.8rem;" onclick="$(this).next().toggle()">';
    if (hasDiff) { h += '<input type="checkbox" class="diff-item-cb" data-group="' + groupType + '" data-sf="' + sf + '" style="accent-color:#10b981;" title="全选" onclick="event.stopPropagation();var c=this.checked;$(this).closest(\'.diff-group\').find(\'.diff-field-cb\').prop(\'checked\',c);updateApplyBtnState();" />'; }
    else { h += '<span style="width:15px;"></span>'; }
    h += '<span style="' + nameColor + 'font-weight:600;">' + escHtml(name) + '</span>';
    h += '<span style="font-size:0.65rem;color:var(--text-dim);">sf=' + sf + '</span>';
    if (sourceId) h += '<span style="font-size:0.65rem;color:var(--text-dim);">→ 原始 sf=' + sourceId + '</span>';
    if (!hasDiff) h += '<span style="font-size:0.7rem;color:#34d399;">✅ 无差异</span>';
    if (labels && labels.length) h += '<span style="font-size:0.65rem;color:var(--text-dim);margin-left:auto;">' + labels.join(', ') + '</span>';
    h += '<span onclick="event.stopPropagation();openDiffPropModal(\'' + groupType + '\',' + index + ')" title="并排对比属性" style="cursor:pointer;font-size:0.9rem;margin-left:' + (labels ? '0.3rem' : 'auto') + ';">🔍</span>';
    h += '</div>';
    if (hasDiff) { h += '<div class="diff-group-bd" style="padding:0.3rem 0.6rem;">'; for (var j = 0; j < diffs.length; j++) h += _renderDiffRow(diffs[j], sf, groupType); h += '</div>'; }
    h += '</div>';
    return h;
}

function _renderDiffRow(d, sf, type) {
    var k = _DIFF_KIND[d.kind] || _DIFF_KIND_DEFAULT;
    var h = '<div class="diff-row" style="display:flex;align-items:center;gap:0.4rem;font-size:0.72rem;padding:0.2rem 0;border-bottom:1px solid rgba(255,255,255,0.03);">';
    if (d.kind === 'removed') h += '<input type="checkbox" class="diff-field-cb" data-sf="' + sf + '" data-field="' + escHtml(d.field) + '" data-cope-val="" data-kind="removed" data-type="' + type + '" style="accent-color:#ef4444;" title="删除原始中的该字段（慎用）" />';
    else if (d.kind === 'only_cope') h += '<input type="checkbox" class="diff-field-cb" data-sf="' + sf + '" data-field="" data-cope-val="" data-kind="only_cope" data-type="' + type + '" style="accent-color:#60a5fa;" title="在原始图中创建此' + (type === 'node' ? '节点' : '边') + '" />';
    else h += '<input type="checkbox" class="diff-field-cb" data-sf="' + sf + '" data-field="' + escHtml(d.field) + '" data-cope-val="' + escHtml(d.cope_val) + '" data-kind="' + d.kind + '" data-type="' + type + '" style="accent-color:#10b981;" />';
    h += '<span style="color:' + k.color + ';font-weight:600;min-width:40px;">' + k.label + '</span>';
    h += '<span style="color:var(--accent);min-width:100px;max-width:140px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="' + escHtml(d.field) + '">' + escHtml(d.field) + '</span>';
    h += '<span style="flex:1;color:#34d399;word-break:break-all;" title="副本值">' + escHtml(String(d.cope_val || '(空)')) + '</span>';
    if (d.kind !== 'only_cope') { h += '<span style="color:var(--text-dim);font-size:0.65rem;">→</span>'; h += '<span style="flex:1;color:var(--text-dim);word-break:break-all;" title="原始值">' + escHtml(String(d.orig_val || '(空)')) + '</span>'; }
    h += '</div>';
    return h;
}

function toggleDiffFilter() { renderDiffContent(); }
function toggleSelectAllDiff(cb) { $('#diffContent .diff-field-cb, #diffContent .diff-item-cb').prop('checked', cb.checked); updateApplyBtnState(); }
function updateApplyBtnState() { var c = $('#diffContent .diff-field-cb:checked').length; $('#diffApplyBtn').prop('disabled', c === 0); $('#diffStatus').text(c > 0 ? '已选 ' + c + ' 项' : ''); }
$(document).on('change', '#diffContent .diff-field-cb, #diffContent .diff-item-cb', function() { updateApplyBtnState(); });

// ═══ 差异应用 ═══

function applyDiffToOrig() {
    if (!_diffData) return;
    var selected = _collectSelectedDiffs();
    if (!selected.length) { alert('请先勾选要应用的差异项'); return; }
    if (!confirm('确定将选中的 ' + selected.length + ' 项差异应用到原始数据？')) return;
    var $btn = $('#diffApplyBtn'), $status = $('#diffStatus');
    $btn.prop('disabled', true).text('⏳ 应用中...'); $status.text('');
    $.ajax({
        url: COPE_API + '/' + copeModeId + '/diff-apply', method: 'POST', contentType: 'application/json',
        data: JSON.stringify({ selected: selected }),
        success: function(r) { $status.html('<span style="color:#34d399;">✅ 已应用 ' + r.applied_count + ' 项</span>'); if (r.details) console.log('diff-apply:', r.details); loadCopeGraph(copeModeId); },
        error: function(xhr) { $status.html('<span style="color:#ef4444;">❌ 应用失败: ' + escHtml(xhr.responseText || xhr.statusText) + '</span>'); },
        complete: function() { $btn.prop('disabled', false).text('✅ 应用到原始数据'); }
    });
}

function _collectSelectedDiffs() {
    var s = [];
    $('#diffContent .diff-field-cb:checked').each(function() {
        var $c = $(this); s.push({ sf: $c.attr('data-sf')||'', field: $c.attr('data-field')||'', cope_val: $c.attr('data-cope-val')||'', kind: $c.attr('data-kind')||'', type: $c.attr('data-type')||'node' });
    });
    return s;
}

// ═══ 属性并排对比弹窗 ═══

function openDiffPropModal(type, index) {
    var item = _lookupDiffItem(type, index);
    if (!item) return;
    $('#diffPropTitle').html('🔍 ' + (type === 'node' ? '节点' : '边') + '属性对比 — ' + escHtml(item.name) + ' <span style="font-size:0.6rem;color:var(--text-dim);">sf=' + escHtml(item.sf) + '</span>');
    $('#diffPropBody').html(_renderPropTable(item));
    $('#diffPropApplyBtn').data('prop-type', type).prop('disabled', true);
    $('#diffPropStatus').text('');
    $('#diffPropModal').show();
}

function _lookupDiffItem(type, index) {
    if (!_diffData) return null;
    if (type === 'node') { var nd = _diffData.nodes[index]; return nd ? { sf: nd.sf, name: nd.name, source_id: nd.source_id, diffs: nd.diffs } : null; }
    var ed = _diffData.edges[index]; return ed ? { sf: ed.edge_sf, name: ed.type, source_id: ed.source_id, diffs: ed.diffs } : null;
}

function _renderPropTable(item) {
    var diffs = item.diffs || [];
    if (!diffs.length) return '<div style="text-align:center;padding:2rem;color:#34d399;">✅ 无差异</div>';
    var h = '<table style="width:100%;border-collapse:collapse;font-size:0.78rem;"><thead><tr style="border-bottom:2px solid var(--border);">';
    h += '<th style="width:28px;"></th><th style="text-align:left;padding:0.4rem 0.5rem;width:22%;color:var(--accent);">属性名</th><th style="text-align:left;padding:0.4rem 0.5rem;color:#34d399;">📋 副本值</th><th style="text-align:left;padding:0.4rem 0.5rem;color:var(--text-dim);">📄 原始值</th>';
    h += '</tr></thead><tbody>';
    for (var i = 0; i < diffs.length; i++) h += _renderPropRow(item.sf, diffs[i], i);
    h += '</tbody></table>';
    return h;
}

function _renderPropRow(sf, d, idx) {
    var k = _DIFF_KIND[d.kind] || _DIFF_KIND_DEFAULT;
    var bg = idx % 2 === 0 ? 'rgba(255,255,255,0.01)' : 'rgba(255,255,255,0.03)';
    var h = '<tr style="background:' + bg + ';border-bottom:1px solid rgba(255,255,255,0.04);">';
    if (d.kind !== 'only_cope') h += '<td style="padding:0.25rem;text-align:center;"><input type="checkbox" class="prop-apply-cb" data-sf="' + sf + '" data-field="' + escHtml(d.field) + '" data-cope-val="' + escHtml(d.cope_val) + '" data-kind="' + d.kind + '" onchange="updatePropApplyBtn()" /></td>';
    else h += '<td style="padding:0.25rem;"></td>';
    h += '<td style="padding:0.35rem 0.5rem;color:' + k.color + ';font-weight:600;vertical-align:top;word-break:break-all;">' + escHtml(d.field) + '</td>';
    if (d.kind === 'removed') h += '<td style="padding:0.35rem 0.5rem;color:#ef4444;font-style:italic;">（已删除）</td>';
    else h += '<td style="padding:0.35rem 0.5rem;color:#34d399;word-break:break-all;vertical-align:top;' + (d.kind === 'modified' ? 'background:rgba(52,211,153,0.06);' : '') + '">' + escHtml(d.cope_val || '(空)') + '</td>';
    if (d.kind === 'added') h += '<td style="padding:0.35rem 0.5rem;color:var(--text-dim);font-style:italic;">（原始无此字段）</td>';
    else if (d.kind === 'only_cope') h += '<td style="padding:0.35rem 0.5rem;color:var(--text-dim);font-style:italic;">' + escHtml(d.orig_val || '—') + '</td>';
    else h += '<td style="padding:0.35rem 0.5rem;color:var(--text-dim);word-break:break-all;vertical-align:top;' + (d.kind === 'modified' ? 'background:rgba(245,158,11,0.04);' : '') + '">' + escHtml(d.orig_val || '(空)') + '</td>';
    h += '</tr>';
    return h;
}

function updatePropApplyBtn() { var c = $('#diffPropBody .prop-apply-cb:checked').length; $('#diffPropApplyBtn').prop('disabled', c === 0); $('#diffPropStatus').text(c > 0 ? '已选 ' + c + ' 项' : ''); }

function applyDiffFromProp() {
    var selected = [];
    var propType = $('#diffPropApplyBtn').data('prop-type') || 'node';
    $('#diffPropBody .prop-apply-cb:checked').each(function() { var $c = $(this); selected.push({ sf: $c.attr('data-sf')||'', field: $c.attr('data-field')||'', cope_val: $c.attr('data-cope-val')||'', kind: $c.attr('data-kind')||'', type: propType }); });
    if (!selected.length) { alert('请先勾选要应用的属性'); return; }
    if (!confirm('确定将选中的 ' + selected.length + ' 个属性更新到原始数据？')) return;
    var $btn = $('#diffPropApplyBtn'); $btn.prop('disabled', true).text('⏳ 应用中...'); $('#diffPropStatus').text('');
    $.ajax({
        url: COPE_API + '/' + copeModeId + '/diff-apply', method: 'POST', contentType: 'application/json',
        data: JSON.stringify({ selected: selected }),
        success: function(r) { $('#diffPropStatus').html('<span style="color:#34d399;">✅ 已应用 ' + r.applied_count + ' 项</span>'); loadCopeGraph(copeModeId); },
        error: function(xhr) { $('#diffPropStatus').html('<span style="color:#ef4444;">❌ 应用失败: ' + escHtml(xhr.responseText || xhr.statusText) + '</span>'); },
        complete: function() { $btn.prop('disabled', false).text('✅ 应用到原始数据'); }
    });
}

function closeDiffPropModal() { $('#diffPropModal').hide(); }

var _forcePanelLoaded = false;
function toggleForcePanel() {
    var rp = $('#redForcePanel');
    if (rp.is(':visible')) { rp.hide(); $('#blueForcePanel').hide(); return; }
    if (!_forcePanelLoaded) {
        loadData().then(function(res) { ForcePanel.load(res.nodes); _forcePanelLoaded = true; }).catch(function(e) { alert('兵力数据加载失败: ' + e.message); });
    }
    rp.show(); $('#blueForcePanel').show();
}
