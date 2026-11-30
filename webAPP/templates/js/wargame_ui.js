// ====================================================================
// wargame_ui.js — Layer 4: UI 渲染
// 职责：侧边栏 5 态渲染 / 工具栏动作 / 上下文选择器 / 边/节点 CRUD UI
// 依赖：wargame_api.js / wargame_store.js / wargame_core.js / GraphSidebar (全局)
// ====================================================================

// ═══ 通用：刷新画布（副本模式 → 副本图，邻域模式 → 邻域，否则 → 全量）═══

/** 所有 CRUD 操作后统一调此函数刷新画布。副本模式走 loadCopeGraph，否则按 _lastNeighborId 判断。 */
function _refreshGraph() {
    if (copeModeId) { loadCopeGraph(copeModeId); }
    else if (_lastNeighborId) { loadNeighborhood(_lastNeighborId); }
    else { loadAndRender(); }
}

// ═══ 侧边栏开关 ═══

function openSidebar() { sidebarEl.classList.add('open'); sidebarFooter.innerHTML = ''; sidebarFooter.style.display = 'none'; renderSidebar(); }

function closeSidebar() {
    sidebarEl.classList.remove('open');
    sidebarFooter.innerHTML = ''; sidebarFooter.style.display = 'none';
    selectedNode = null; selectedEdge = null;
}

// ═══ 工具栏 ═══

/** 打开创建节点面板 */
function addNode() {
    selectedNode = null; selectedEdge = null;
    sidebarMode = 'add';
    openSidebar();
}

/** 删除选中的节点或边 */
async function deleteSelected() {
    if (selectedNode) {
        if (!confirm('确定删除实体 "' + (selectedNode.data?.label || selectedNode.id) + '" 及其所有关系？')) return;
        try {
            await GraphCRUD.deleteNode(selectedNode.id);
            const deletedId = selectedNode.id;
            closeSidebar();
            // 若删除的正好是邻域中心节点，则退出邻域模式回全量
            if (_lastNeighborId === deletedId) { _lastNeighborId = null; }
            _refreshGraph();
        } catch (e) { alert('删除失败: ' + e.message); }
    } else if (selectedEdge) {
        if (!confirm('确定删除该关系？')) return;
        try {
            await GraphCRUD.deleteEdge(selectedEdge.id);
            closeSidebar();
            _refreshGraph();
        } catch (e) { alert('删除失败: ' + e.message); }
    } else {
        alert('请先点击选择实体或关系');
    }
}

// ═══ 上下文选择器（场景 / 对话历史，互斥）═══

function switchCtxMode(mode) {
    ctxMode = mode;
    updateCtxButtons();
    if (mode === 'scene') {
        selectedChatId = null; selectedChatTitle = '';
    } else {
        selectedSceneIds = [];
        document.getElementById('ctxSceneCount').textContent = '0';
    }
    openCtxModal();
}

function updateCtxButtons() {
    const sceneBtn = document.getElementById('ctxSceneBtn');
    const chatBtn = document.getElementById('ctxChatBtn');
    if (ctxMode === 'scene') {
        sceneBtn.style.background = 'rgba(124,58,237,0.2)';
        sceneBtn.style.borderColor = '#7c3aed'; sceneBtn.style.color = '#c4b5fd';
        chatBtn.style.background = 'rgba(124,58,237,0.08)';
        chatBtn.style.borderColor = 'rgba(124,58,237,0.2)'; chatBtn.style.color = 'rgba(196,181,253,0.5)';
    } else {
        chatBtn.style.background = 'rgba(124,58,237,0.2)';
        chatBtn.style.borderColor = '#7c3aed'; chatBtn.style.color = '#c4b5fd';
        sceneBtn.style.background = 'rgba(124,58,237,0.08)';
        sceneBtn.style.borderColor = 'rgba(124,58,237,0.2)'; sceneBtn.style.color = 'rgba(196,181,253,0.5)';
    }
}

function clearCtxSelection() {
    if (ctxMode === 'scene') {
        selectedSceneIds = [];
        document.getElementById('ctxSceneCount').textContent = '0';
        renderSceneList();
    } else {
        selectedChatId = null; selectedChatTitle = '';
        document.getElementById('ctxChatLabel').textContent = '—';
        renderChatList();
    }
}

function openCtxModal() {
    document.getElementById('ctxModal').style.display = 'flex';
    if (ctxMode === 'scene') {
        document.getElementById('ctxModalTitle').textContent = '📋 选择推演场景';
        document.getElementById('ctxModalHint').textContent = '多选场景作为推演上下文';
        document.getElementById('ctxModalHint2').textContent = `已选 ${selectedSceneIds.length} 个场景`;
        document.getElementById('ctxModalClearBtn').style.display = selectedSceneIds.length > 0 ? 'inline-block' : 'none';
        renderSceneList();
    } else {
        document.getElementById('ctxModalTitle').textContent = '💬 选择对话历史';
        document.getElementById('ctxModalHint').textContent = '单选一个AI对话，将携带其完整历史消息推演';
        document.getElementById('ctxModalHint2').textContent = selectedChatId ? '已选择' : '未选择';
        document.getElementById('ctxModalClearBtn').style.display = selectedChatId ? 'inline-block' : 'none';
        renderChatList();
    }
}

function closeCtxModal() { document.getElementById('ctxModal').style.display = 'none'; }

// ── 场景列表 ──

function renderSceneList() {
    const listEl = document.getElementById('ctxModalList');
    listEl.innerHTML = '<div style="text-align:center;padding:1rem;color:var(--text-dim);">加载中...</div>';
    fetch('/api/v1/scenes')
        .then(r => r.json())
        .then(scenes => {
            if (!scenes.length) {
                listEl.innerHTML = '<div style="text-align:center;padding:1rem;color:var(--text-dim);">暂无可用场景</div>';
                return;
            }
            listEl.innerHTML = scenes.map(sc => {
                const checked = selectedSceneIds.includes(sc.id);
                return `<label class="scene-check-row${checked ? ' checked' : ''}" data-sid="${sc.id}">
                    <input type="checkbox" value="${sc.id}" ${checked ? 'checked' : ''} />
                    <div style="flex:1;">
                        <div style="font-size:0.85rem;color:var(--text);">${sc.name}</div>
                        <div style="font-size:0.7rem;color:var(--text-dim);">${sc.scene_desc || ''}</div>
                    </div>
                    ${sc.scene_is_system === '1' ? '<span style="font-size:0.6rem;padding:0.1rem 0.4rem;border-radius:3px;background:rgba(124,58,237,0.2);color:var(--accent2);">预设</span>' : ''}
                </label>`;
            }).join('');
            listEl.querySelectorAll('.scene-check-row').forEach(row => {
                row.addEventListener('click', function(e) {
                    if (e.target.tagName === 'INPUT') return;
                    const cb = this.querySelector('input');
                    cb.checked = !cb.checked;
                    updateSceneCount();
                });
                row.querySelector('input').addEventListener('change', updateSceneCount);
            });
        })
        .catch(() => { listEl.innerHTML = '<div style="text-align:center;padding:1rem;color:#ef4444;">加载失败</div>'; });
}

function updateSceneCount() {
    const checks = document.querySelectorAll('#ctxModalList input[type="checkbox"]:checked');
    selectedSceneIds = Array.from(checks).map(c => c.value);
    document.getElementById('ctxSceneCount').textContent = selectedSceneIds.length;
    document.getElementById('ctxModalHint2').textContent = `已选 ${selectedSceneIds.length} 个场景`;
    document.getElementById('ctxModalClearBtn').style.display = selectedSceneIds.length > 0 ? 'inline-block' : 'none';
    document.querySelectorAll('#ctxModalList .scene-check-row').forEach(row => {
        row.classList.toggle('checked', row.querySelector('input').checked);
    });
}

// ── 对话列表（从 localStorage 读取）──

function loadLocalConversations() {
    try { const raw = localStorage.getItem('chat_index'); return raw ? JSON.parse(raw) : []; }
    catch (_) { return []; }
}

function loadLocalConv(uuid) {
    try { const raw = localStorage.getItem('chat_' + uuid); return raw ? JSON.parse(raw) : null; }
    catch (_) { return null; }
}

function renderChatList() {
    const listEl = document.getElementById('ctxModalList');
    const index = loadLocalConversations();
    if (!index.length) {
        listEl.innerHTML = '<div style="text-align:center;padding:1rem;color:var(--text-dim);">暂无历史对话<br><br><span style="font-size:0.75rem;">请先在 <a href="/chat" style="color:var(--accent);">AI对话</a> 页面创建对话</span></div>';
        return;
    }
    listEl.innerHTML = index.map(uuid => {
        const conv = loadLocalConv(uuid);
        if (!conv) return '';
        const isActive = uuid === selectedChatId;
        const title = (conv.title || '').replace(/</g,'&lt;').replace(/>/g,'&gt;');
        const msgCount = (conv.messages || []).length;
        const time = (conv.updatedAt || conv.createdAt || '').substring(0, 16);
        const sceneNames = (conv.sceneNames || []).slice(0, 2).join(' · ');
        return `<div class="scene-check-row${isActive ? ' checked' : ''}" data-cid="${uuid}" style="cursor:pointer;">
            <input type="radio" name="chatSelect" value="${uuid}" ${isActive ? 'checked' : ''} style="accent-color:#7c3aed;" />
            <div style="flex:1;">
                <div style="font-size:0.85rem;color:var(--text);">${title}</div>
                <div style="font-size:0.7rem;color:var(--text-dim);">${msgCount} 条消息 · ${time}${sceneNames ? ' · 📋' + sceneNames : ''}</div>
            </div>
        </div>`;
    }).join('');
    listEl.querySelectorAll('.scene-check-row').forEach(row => {
        row.addEventListener('click', function(e) {
            if (e.target.tagName === 'INPUT') return;
            this.querySelector('input').checked = true;
            updateChatSelection();
        });
        row.querySelector('input').addEventListener('change', updateChatSelection);
    });
}

function updateChatSelection() {
    const radio = document.querySelector('#ctxModalList input[name="chatSelect"]:checked');
    if (radio) {
        selectedChatId = radio.value;
        const conv = loadLocalConv(selectedChatId);
        selectedChatTitle = conv ? (conv.title || '') : '';
        document.getElementById('ctxChatLabel').textContent = selectedChatTitle.substring(0, 8) + (selectedChatTitle.length > 8 ? '…' : '');
        document.getElementById('ctxChatLabel').style.opacity = '1';
        document.getElementById('ctxChatLabel').style.color = '#c4b5fd';
    } else {
        selectedChatId = null; selectedChatTitle = '';
        document.getElementById('ctxChatLabel').textContent = '—';
        document.getElementById('ctxChatLabel').style.opacity = '0.5';
        document.getElementById('ctxChatLabel').style.color = '';
    }
    document.getElementById('ctxModalHint2').textContent = selectedChatId ? '已选择' : '未选择';
    document.getElementById('ctxModalClearBtn').style.display = selectedChatId ? 'inline-block' : 'none';
    document.querySelectorAll('#ctxModalList .scene-check-row').forEach(row => {
        row.classList.toggle('checked', row.querySelector('input').checked);
    });
}

// ═══ 边操作 UI ═══

async function addEdgeSidebar() {
    selectedNode = null; selectedEdge = null;
    sidebarMode = 'add-edge';
    openSidebar();
    try {
        const results = await api('/nodes?limit=500');
        _addEdgeNodes = results;
        renderSidebar();
    } catch (_) { _addEdgeNodes = []; }
}

/**
 * 页面级边操作刷新回调 — 全系统统一命名 _edgeRefresh。
 * GraphSidebar CRUD 方法统一调此函数刷新画布。
 */
function _edgeRefresh() { _refreshGraph(); }


// ═══ 侧边栏渲染 — 5 态分发 ═══

function renderSidebar() {
    const s = sidebarContent;
    // ── 态 1：添加实体 ──
    if (sidebarMode === 'add') {
        GraphSidebar.setTitle('创建节点');
        s.innerHTML = `
            <label>本体语义模板选择 <span style="color:#ef4444;">*</span> <span style="color:var(--text-dim);font-weight:400;">(选择后自动加载字段)</span></label>
            <select id="newOntType" onchange="onOntTypeChangeWargame()">
                <option value="">-- 请选择 --</option>
            </select>
            <label>标签 <span style="color:var(--text-dim);font-weight:400;">(自动关联图数据库标签)</span></label>
            <input id="newLabel" type="text" placeholder="自动生成" readonly value="Entity" />
            <div id="ontFieldsWargame" style="margin-top:0.5rem;"></div>
            <div class="btn-row">
                <button onclick="createNodeWargame()">创建</button>
                <button onclick="closeSidebar()">取消</button>
            </div>`;
        (async () => {
            try {
                var types = await fetchOntTypes();
                var sel = document.getElementById('newOntType');
                if (!sel) return;
                var sorted = [...types].sort(function(a, b) {
                    var aRoot = !a.parent_id || a.parent_id === 'M_ROOT';
                    var bRoot = !b.parent_id || b.parent_id === 'M_ROOT';
                    if (aRoot && !bRoot) return -1;
                    if (!aRoot && bRoot) return 1;
                    return (a.type_code || '').localeCompare(b.type_code || '') || (a.name || '').localeCompare(b.name || '');
                });
                sorted.forEach(function(t) {
                    var opt = document.createElement('option');
                    opt.value = t.id;
                    var isRoot = !t.parent_id || t.parent_id === 'M_ROOT';
                    opt.textContent = (isRoot ? '📂 ' : '└ ') + (t.name || '') + ' (' + (t.type_code || '?') + ') · ' + (t.field_count || 0) + '字段';
                    sel.appendChild(opt);
                });
            } catch (_) {}
        })();
        GraphSidebar.fixFooter(); return;
    }
    // ── 态 2：添加关系 ──
    if (sidebarMode === 'add-edge') {
        GraphSidebar.setTitle('创建关系');
        const nodeOpts = _addEdgeNodes.map(n => {
            const name = n.properties?.name || n.properties?.title || '#' + n.id;
            return `<option value="${n.id}">#${n.id} ${name}</option>`;
        }).join('');
        s.innerHTML = `
            <label>源实体</label>
            <select id="edgeSource">${nodeOpts}</select>
            <label>目标实体</label>
            <select id="edgeTarget">${nodeOpts}</select>
            <label>关系类型</label>
            <select id="edgeType"><option value="">-- 加载中 --</option></select>
            <div class="btn-row">
                <button onclick="GraphSidebar.createEdge(_edgeRefresh)">创建</button>
                <button onclick="closeSidebar()">取消</button>
            </div>`;
        (async () => {
            try {
                var rTypes = await fetchRTypes();
                var sel = document.getElementById('edgeType');
                if (!sel) return;
                sel.innerHTML = '';
                rTypes.forEach(function(t) {
                    var opt = document.createElement('option');
                    opt.value = t.code;
                    opt.textContent = t.code + ' — ' + (t.name || '');
                    sel.appendChild(opt);
                });
            } catch (_) {
                var sel = document.getElementById('edgeType');
                if (sel) sel.innerHTML = '<option value="R_CONTAINS">R_CONTAINS — 包含/归属</option>';
            }
        })();
        GraphSidebar.fixFooter(); return;
    }
    // ── 态 3：查看/编辑节点属性 ──
    if (selectedNode) {
        GraphSidebar.renderNodeDetail(selectedNode, { saveFn: "saveNodeProps", deleteFn: "deleteSelected" });
        setTimeout(function() { GraphSidebar.fixFooter(); }, 100);
        return;
    }
    // ── 态 4：查看/编辑边属性 ──
    if (sidebarMode === 'view-edge' && selectedEdge) {
        var e = selectedEdge;
        var _srcNode = (_addEdgeNodes || []).find(function(n) { return String(n.id) === String(e.source); });
        var _tgtNode = (_addEdgeNodes || []).find(function(n) { return String(n.id) === String(e.target); });
        var _srcSf = _srcNode?.properties?.snowflake_id || e.source;
        var _tgtSf = _tgtNode?.properties?.snowflake_id || e.target;
        var srcName = (_srcNode?.properties?.name ? _srcNode.properties.name + ' ' : '') + '#' + _srcSf;
        var tgtName = (_tgtNode?.properties?.name ? _tgtNode.properties.name + ' ' : '') + '#' + _tgtSf;
        GraphSidebar.renderEdgeDetail(e, srcName, tgtName, { afterSaveEdge: '_refreshGraph();', afterDeleteEdge: '_refreshGraph();' });
        setTimeout(function() { GraphSidebar.fixFooter(); }, 100);
        return;
    }
    // ── 态 5：边上插入节点 ──
    if (sidebarMode === 'insert-node' && selectedEdge) {
        GraphSidebar.setTitle('⚡ 边上插入节点');
        const e = selectedEdge;
        s.innerHTML = `
            <div style="background:rgba(245,158,11,0.08);padding:0.5rem;border-radius:4px;margin-bottom:0.6rem;font-size:0.75rem;">
                <div><b>上端:</b> #${e.source} → <b style="color:#f59e0b;">[新实体]</b> → #${e.target}</div>
            </div>
            <label>上端关系类型</label>
            <select id="upperRelType"><option value="">-- 加载中 --</option></select>
            <div class="tech-line"></div>
            <label>本体语义模板 <span style="color:#ef4444;">*</span></label>
            <select id="midOntType" onchange="onMidOntTypeChange()">
                <option value="">-- 请选择 --</option>
            </select>
            <label>图标签</label><input id="midLabel" type="text" value="Entity" readonly />
            <label>名称</label><input id="midName" placeholder="实体名称" />
            <label>编码</label><input id="midCode" placeholder="可选编码" />
            <div id="midOntFields" style="margin-top:0.5rem;"></div>
            <div class="tech-line"></div>
            <label>下端关系类型</label>
            <select id="lowerRelType"><option value="">-- 加载中 --</option></select>
            <div class="btn-row">
                <button onclick="GraphSidebar.insertNodeOnEdge(_edgeRefresh)" style="background:#f59e0b;color:#000;font-weight:600;">插入</button>
                <button onclick="closeSidebar()">取消</button>
            </div>`;
        (async () => {
            try {
                var types = await fetchOntTypes();
                var sel = document.getElementById('midOntType');
                if (!sel) return;
                var sorted = [...types].sort(function(a, b) {
                    var aRoot = !a.parent_id || a.parent_id === 'M_ROOT';
                    var bRoot = !b.parent_id || b.parent_id === 'M_ROOT';
                    if (aRoot && !bRoot) return -1;
                    if (!aRoot && bRoot) return 1;
                    return (a.type_code || '').localeCompare(b.type_code || '') || (a.name || '').localeCompare(b.name || '');
                });
                sorted.forEach(function(t) {
                    var opt = document.createElement('option');
                    opt.value = t.id;
                    var isRoot = !t.parent_id || t.parent_id === 'M_ROOT';
                    opt.textContent = (isRoot ? '📂 ' : '└ ') + (t.name || '') + ' (' + (t.type_code || '?') + ') · ' + (t.field_count || 0) + '字段';
                    sel.appendChild(opt);
                });
                var rTypes = await fetchRTypes();
                var edgeType = e.data?.type || e.label || '';
                ['upperRelType', 'lowerRelType'].forEach(function(id) {
                    var rSel = document.getElementById(id);
                    if (!rSel) return;
                    rSel.innerHTML = '';
                    rTypes.forEach(function(t) {
                        var opt2 = document.createElement('option');
                        opt2.value = t.code;
                        opt2.textContent = t.code + ' — ' + (t.name || '');
                        if (t.code === edgeType || edgeType.startsWith(t.code)) opt2.selected = true;
                        rSel.appendChild(opt2);
                    });
                });
            } catch (_) {}
        })();
        GraphSidebar.fixFooter(); return;
    }
    GraphSidebar.fixFooter();
}

// ═══ 本体类型选择 → 加载模板字段 ═══

async function onOntTypeChangeWargame() {
    var sel = document.getElementById('newOntType');
    var labelEl = document.getElementById('newLabel');
    var fieldsEl = document.getElementById('ontFieldsWargame');
    if (!sel || !labelEl || !fieldsEl) return;
    var modelId = sel.value;
    if (!modelId) { labelEl.value = ''; fieldsEl.innerHTML = ''; return; }
    var types = _ontTypesCache || [];
    var typeInfo = types.find(function(t) { return t.id === modelId; }) || {};
    var label = ONT_TYPE_LABEL_MAP[modelId] || 'Entity';
    labelEl.value = label;
    try {
        var fields = await fetchInheritedFields(modelId);
        if (!fields || !fields.length) { fieldsEl.innerHTML = '<p style="color:var(--text-dim);font-size:0.75rem;">无模板字段</p>'; return; }
        var h = '<table class="props-table"><tbody>';
        fields.forEach(function(f) {
            var def = f.default !== null && f.default !== undefined && f.default !== '' ? f.default : (f.required === '1' ? '(必填)' : '');
            var reqStyle = f.required === '1' ? 'color:#ef4444;' : '';
            h += '<tr><td style="' + reqStyle + ';width:40%;font-size:0.72rem;">' + escHtml(f.code) + (f.required === '1' ? ' *' : '') + '</td>'
               + '<td style="font-size:0.72rem;"><input class="ontFieldInput" data-key="' + escHtml(f.code) + '" '
               + 'placeholder="' + (f.desc || f.name || '') + '" value="' + escHtml(String(def)) + '" '
               + 'style="width:100%;background:var(--bg-input);border:1px solid var(--border);color:var(--text);font-size:0.72rem;padding:0.15rem 0.3rem;border-radius:3px;" /></td></tr>';
        });
        h += '</tbody></table>';
        fieldsEl.innerHTML = h;
    } catch (_) { fieldsEl.innerHTML = ''; }
}

async function onMidOntTypeChange() {
    var sel = document.getElementById('midOntType');
    var labelEl = document.getElementById('midLabel');
    var fieldsEl = document.getElementById('midOntFields');
    if (!sel || !labelEl || !fieldsEl) return;
    var modelId = sel.value;
    if (!modelId) { labelEl.value = ''; fieldsEl.innerHTML = ''; return; }
    labelEl.value = ONT_TYPE_LABEL_MAP[modelId] || 'Entity';
    try {
        var fields = await fetchInheritedFields(modelId);
        if (!fields || !fields.length) { fieldsEl.innerHTML = ''; return; }
        var h = '';
        fields.forEach(function(f) {
            h += '<div style="display:flex;gap:0.3rem;margin-bottom:0.25rem;">'
               + '<input class="midFieldInput" data-key="' + escHtml(f.code) + '" placeholder="' + escHtml(f.code) + '" '
               + 'style="flex:1;background:var(--bg-input);border:1px solid var(--border);color:var(--text);font-size:0.72rem;padding:0.15rem 0.3rem;border-radius:3px;" /></div>';
        });
        fieldsEl.innerHTML = h;
    } catch (_) { fieldsEl.innerHTML = ''; }
}

// ═══ 节点 CRUD ═══

async function createNodeWargame() {
    var label = document.getElementById('newLabel')?.value?.trim() || 'Entity';
    var nameEl = document.querySelector('.ontFieldInput[data-key="name"]');
    var name = nameEl ? nameEl.value.trim() : (document.getElementById('newName')?.value?.trim() || '');
    if (!name) { alert('请输入名称'); return; }
    var props = { name: name };
    var fieldInputs = document.querySelectorAll('.ontFieldInput');
    for (var i = 0; i < fieldInputs.length; i++) {
        var inp = fieldInputs[i];
        var k = inp.getAttribute('data-key');
        var v = inp.value.trim();
        if (k && v) props[k] = v;
    }
    var ontTypeSel = document.getElementById('newOntType');
    if (ontTypeSel && ontTypeSel.value) props.ont_type = ontTypeSel.value;
    try {
        await GraphCRUD.createNode(label, props);
        closeSidebar();
        _refreshGraph();
    } catch (e) { alert('创建失败: ' + e.message); }
}

/** 保存节点属性（副本模式 = 存副本，常规模式 = 存原始） */
async function saveNodeProps(nodeId) {
    var props = Object.assign({}, selectedNode?.data?.props || {});
    // 收集旧容器动态属性
    var edited = GraphSidebar.collectDynamicProps();
    Object.keys(edited).forEach(function(k) { props[k] = edited[k]; });
    // 收集新容器 #propRows 业务属性（renderNodeDetail 路径）— 值取自 span 的 data-value
    var propRows = document.getElementById('propRows');
    var currentBizKeys = [];
    if (propRows) {
        $(propRows).find('div').each(function() {
            var keyInput = $(this).find('.prop-key');
            var valEl = $(this).find('.prop-val');
            if (keyInput.length && valEl.length) {
                var k = keyInput.val().trim();
                var v = valEl.attr('data-value');
                if (v === undefined) v = valEl.text().trim();
                if (k) { props[k] = v; currentBizKeys.push(k); }
            }
        });
    }
    // 收集新容器 #tabTech 本体属性 — 值取自 span 的 data-value
    var tabTech = document.getElementById('tabTech');
    if (tabTech) {
        $(tabTech).find('[data-tech-key]').each(function() {
            var k = $(this).attr('data-tech-key');
            var v = $(this).attr('data-value');
            if (v === undefined) v = $(this).text().trim();
            if (k) props[k] = v;
        });
    }
    // 读取 name（兼容新旧两种渲染路径）
    var nameEl = document.getElementById('detail_name') || document.getElementById('editName');
    var name = nameEl?.value?.trim();
    if (name) props.name = name;
    var nodeLabel = name || ('#' + nodeId);
    var isCopyNode = selectedNode?.data?.props?.copy_version;
    if (copeModeId && !isCopyNode) {
        if (!confirm('当前为副本模式，是否保存到原始节点(ID=' + nodeId + ')【' + nodeLabel + '】？')) return;
    }
    // 计算被删除的业务字段（原始业务 keys - 当前保留 keys），显式传 remove_keys
    var removeKeys = [];
    if (GraphSidebar._origBizKeys && GraphSidebar._origBizKeys.length) {
        removeKeys = GraphSidebar._origBizKeys.filter(function(k) { return currentBizKeys.indexOf(k) < 0; });
    }
    try {
        await GraphCRUD.updateNode(nodeId, props, removeKeys);
        closeSidebar();
        _refreshGraph();
    } catch (e) { alert('保存失败: ' + e.message); }
}

/** 边上插入节点 — 删旧边 → 建新节点 → 建两条新边 */
