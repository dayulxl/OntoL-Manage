var API_DICT_TYPE = '/api/v1/dictionary-types';
var API_DICT = '/api/v1/dictionaries';
var API_DICT_RELATION = '/api/v1/dictionary-relations';
var API_SCENES = '/api/v1/scenes';

// 数据状态
var typeData = [];           // 所有字典域（扁平）
var activeType = null;       // 当前选中的字典域
var dictCountMap = {};       // 字典域ID → 词条数
var expandedIds = {};        // 展开状态: {id: true}

function escHtml(s){ return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }

async function apiGet(url) { var r=await fetch(url,{cache:'no-cache'}); if(!r.ok)throw Error((await r.json()).detail||r.statusText); return r.json(); }
async function apiPost(url,d) { var r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d),cache:'no-cache'}); if(!r.ok)throw Error((await r.json()).detail||r.statusText); return r.json(); }
async function apiPut(url,d) { var r=await fetch(url,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(d),cache:'no-cache'}); if(!r.ok)throw Error((await r.json()).detail||r.statusText); return r.json(); }
async function apiDel(url) { var r=await fetch(url,{method:'DELETE',cache:'no-cache'}); if(!r.ok)throw Error((await r.json()).detail||r.statusText); return r.json(); }

// ── 初始化 ──
async function init(){
    try { typeData = await apiGet(API_DICT_TYPE); } catch(e){ console.error(e); }
    await refreshCounts();
    renderTypeTree();
    updateFooter();
    // URL 带 tree_id 参数 → 自动选中分类 + 加载词条
    var tid = (new URL(window.location)).searchParams.get('tree_id');
    if (tid && typeData.some(function(t){ return t.id === tid; })) {
        selectType(tid);
    }
}
init();

// 拉取所有词条 → 按字典域 ID 计数
async function refreshCounts(){
    dictCountMap = {};
    try {
        var all = await apiGet(API_DICT);
        all.forEach(function(d){
            var tid = d.dictionary_type_id;
            if(tid){ dictCountMap[tid] = (dictCountMap[tid]||0) + 1; }
        });
    } catch(e){ console.error(e); }
}

// 更新底部状态栏
function updateFooter(){
    $('#statusDot').removeClass('offline');
    $('#statusText').text('数据已连接 · ' + typeData.length + ' 字典域');
    var total = 0;
    Object.values(dictCountMap).forEach(function(v){ total += v; });
    $('#dictCountSmall').text(total + ' 词条');
}

// ═══════════════════════════════════════════════════
//  左侧 — 树结构构建 & 递归渲染
// ═══════════════════════════════════════════════════

/** 从扁平列表按 parent_id 构建树节点 */
function buildTree(){
    // 按 parent_id 分组
    var map = {};  // parentId → [children]
    typeData.forEach(function(t){
        var pid = t.parent_id || '';
        if (!map[pid]) map[pid] = [];
        map[pid].push(t);
    });
    // 递归计算每个节点的后代词条总数
    function calcDictTotal(nodeId){
        var total = dictCountMap[nodeId] || 0;
        (map[nodeId] || []).forEach(function(ch){
            total += calcDictTotal(ch.id);
        });
        return total;
    }
    // 先算出每个节点的合并计数
    var mergedCount = {};
    typeData.forEach(function(t){
        mergedCount[t.id] = calcDictTotal(t.id);
    });
    return {map: map, mergedCount: mergedCount};
}

/** 渲染整棵树 */
function renderTypeTree(){
    var root = $('#typeTree');
    if(!typeData.length){
        root.html('<div style="text-align:center;color:var(--text-dim);padding:2rem;">暂无字典域，点击「＋ 新建」创建</div>');
        return;
    }
    var tree = buildTree();
    var roots = tree.map[''] || [];
    // 根节点按 create_time 降序
    roots.sort(function(a,b){ return (b.create_time||'').localeCompare(a.create_time||''); });
    var h = roots.map(function(n){ return renderTreeNode(n, 0, tree); }).join('');
    root.html(h || '<div style="text-align:center;color:var(--text-dim);padding:2rem;">暂无字典域，点击「＋ 新建」创建</div>');
    // 滚动到选中项
    if (activeType) {
        setTimeout(function(){
            var sel = root.find('.tree-leaf-content.selected');
            if (sel) sel[0].scrollIntoView({block:'nearest',behavior:'smooth'});
        }, 100);
    }
}

/** 递归渲染单个树节点 */
function renderTreeNode(node, level, tree){
    var children = (tree.map[node.id] || []);
    // 子节点按名称排序
    children.sort(function(a,b){ return (a.name||'').localeCompare(b.name||''); });
    var hasChildren = children.length > 0;
    var isExpanded = expandedIds[node.id] !== false;  // 默认展开
    var isActive = activeType && activeType.id === node.id;
    var isSys = node.is_system === '1';
    var cnt = tree.mergedCount[node.id] || 0;
    // 自动首次展开：有子节点且从未设置过展开状态 → 默认展开
    if (hasChildren && !(node.id in expandedIds)) {
        expandedIds[node.id] = true;
        isExpanded = true;
    }
    // 徽标
    var badges = '';
    if (cnt > 0) badges += '<span class="leaf-badge count">' + cnt + ' 词条</span>';
    if (isSys) badges += '<span class="leaf-badge sys">系统预设</span>';
    // 操作按钮
    var actions = '';
    if (!isSys) {
        actions = '<span class="leaf-actions">' +
            '<button class="btn-ico" onclick="event.stopPropagation();showTypeForm(\x27' + node.id + '\x27)" title="编辑">✏</button>' +
            '<button class="btn-ico btn-ico-danger" onclick="event.stopPropagation();delType(\x27' + node.id + '\x27)" title="删除">✕</button>' +
        '</span>';
    }
    // 展开/折叠按钮
    var expandoCls = hasChildren ? '' : ' hidden';
    var expandoText = hasChildren ? (isExpanded ? '-' : '+') : '·';

    var html = '<div class="tree-leaf">' +
        '<div class="tree-leaf-content' + (isActive ? ' selected' : '') + '" onclick="selectType(\x27' + node.id + '\x27)">' +
            '<span class="tree-expando' + expandoCls + '" onclick="event.stopPropagation();toggleNode(\x27' + node.id + '\x27)">' + expandoText + '</span>' +
            '<span class="tree-leaf-text">' + escHtml(node.name) + '</span>' +
            (badges ? '<span class="leaf-badges">' + badges + '</span>' : '') +
            actions +
        '</div>';
    // 子节点
    if (hasChildren) {
        html += '<div class="tree-child-leaves' + (isExpanded ? '' : ' hidden') + '" id="children-' + node.id + '">';
        html += children.map(function(ch){ return renderTreeNode(ch, level + 1, tree); }).join('');
        html += '</div>';
    }
    html += '</div>';
    return html;
}

/** 展开/折叠 */
function toggleNode(nodeId){
    var ch = $('#children-' + nodeId);
    if (!ch) return;
    var expando = ch.parent().find('.tree-expando');
    if (ch.hasClass('hidden')) {
        ch.removeClass('hidden');
        expandedIds[nodeId] = true;
        if (expando) expando.text('-');
    } else {
        ch.addClass('hidden');
        expandedIds[nodeId] = false;
        if (expando) expando.text('+');
    }
}

/** 全部展开 */
function expandAll(){
    // 所有有子节点的叶子
    var leaves = $('#typeTree .tree-leaf');
    leaves.each(function(){ var leaf = $(this);
        var childDiv = leaf.children('.tree-child-leaves');
        var expando = leaf.children('.tree-leaf-content').find('.tree-expando');
        if (childDiv){
            childDiv.removeClass('hidden');
            if (expando && !expando.hasClass('hidden')) expando.text('-');
        }
    });
    // 标记所有节点为展开
    typeData.forEach(function(t){ expandedIds[t.id] = true; });
}

/** 全部折叠 */
function collapseAll(){
    var leaves = $('#typeTree .tree-leaf');
    leaves.each(function(){ var leaf = $(this);
        var childDiv = leaf.children('.tree-child-leaves');
        var expando = leaf.children('.tree-leaf-content').find('.tree-expando');
        if (childDiv){
            childDiv.addClass('hidden');
            if (expando && !expando.hasClass('hidden')) expando.text('+');
        }
    });
    // 标记所有节点为折叠，但保留根节点可见
    typeData.forEach(function(t){ expandedIds[t.id] = false; });
}

// ═══════════════════════════════════════════════════
//  搜索过滤
// ═══════════════════════════════════════════════════

var _filterTimer = null;
function filterTypes(kw) {
    clearTimeout(_filterTimer);
    _filterTimer = setTimeout(function(){ _doFilter(kw); }, 200);
}
function _doFilter(kw) {
    kw = (kw || '').trim().toLowerCase();
    var leaves = $('#typeTree .tree-leaf');
    leaves.each(function(){ var leaf = $(this);
        var content = leaf.children('.tree-leaf-content');
        if (!content) return;
        var textEl = content.find('.tree-leaf-text');
        var name = (textEl ? textEl.text() : '').toLowerCase();
        // 子节点匹配
        var childLeaves = leaf.find('.tree-leaf');
        var childMatch = false;
        childLeaves.each(function(){ var cl = $(this);
            var cc = cl.children('.tree-leaf-content').find('.tree-leaf-text');
            if (cc && (!kw || (cc.text()||'').toLowerCase().indexOf(kw) >= 0)) childMatch = true;
        });
        var match = !kw || name.indexOf(kw) >= 0;
        leaf.css('display', (match || childMatch) ? '' : 'none');
        // 有匹配子节点 → 展开父节点
        if (childMatch && !match) {
            var childDiv = leaf.children('.tree-child-leaves');
            if (childDiv && childDiv.hasClass('hidden')) {
                childDiv.removeClass('hidden');
                var expando = content.find('.tree-expando');
                if (expando) { expando.text('-'); }
            }
        }
    });
}

// 选择字典域 → 加载关联 + 词条
function selectType(typeId){
    activeType = typeData.find(function(t){ return t.id === typeId; }) || null;
    renderTypeTree();
    loadTypeDetail(typeId);
    // URL 加主键参数，刷新时自动选中分类
    var u = new URL(window.location);
    u.searchParams.set('tree_id', typeId);
    window.history.replaceState({}, '', u);
}

// ═══════════════════════════════════════════════════
//  右侧 — 场景关联 + 词条列表
// ═══════════════════════════════════════════════════

// 场景缓存
var sceneMap = {};

async function loadScenes(){
    try { var list = await apiGet(API_SCENES); list.forEach(function(s){ sceneMap[s.id] = s.name || s.id; }); } catch(e){}
}

async function loadTypeDetail(typeId){
    var panel = $('#mainPanel');
    var emptyEl = $('#emptyState');
    var contentEl = $('#mainContent');

    emptyEl.css('display', 'none');
    contentEl.css('display', 'block');
    contentEl.html('<div class="ot-loading"><div class="ot-spinner"></div>加载中...</div>');
    panel.scrollTop(0);

    // 确保场景数据已加载
    if (!Object.keys(sceneMap).length) await loadScenes();

    var title = activeType ? escHtml(activeType.name) : typeId;
    var titleDesc = activeType && activeType.dictionary_description ? '<p style="font-size:0.82rem;color:var(--text-dim);margin-top:0.3rem;">' + escHtml(activeType.dictionary_description) + '</p>' : '';

    try {
        // 并行加载关联和词条
        var [relations, allDicts] = await Promise.all([
            apiGet(API_DICT_RELATION + '?type_id=' + encodeURIComponent(typeId)),
            apiGet(API_DICT)
        ]);
        var dicts = allDicts.filter(function(d){ return d.dictionary_type_id === typeId; });

        var html = '';

        // ── Section 1: 场景关联 ──
        html += '<div class="ot-main-header"><h2>🔗 ' + title + ' <span style="font-size:0.72rem;color:var(--text-dim);">场景关联 (' + relations.length + ')</span></h2>' +
            '<button class="btn btn-accent btn-sm" onclick="showRelationForm()">＋ 新建关联</button></div>';
        html += titleDesc;
        if (!relations.length) {
            html += '<div class="ot-empty" style="min-height:80px;margin-bottom:2rem;"><p style="font-size:0.8rem;">暂无场景关联，点击「＋ 新建关联」创建</p></div>';
        } else {
            html += '<table class="dict-table" style="margin-bottom:2rem;"><thead><tr>' +
                '<th style="width:140px;">编码</th>' +
                '<th style="width:160px;">名称</th>' +
                '<th style="width:180px;">所属场景</th>' +
                '<th style="width:90px;">创建时间</th>' +
                '<th style="width:60px;">操作</th>' +
            '</tr></thead><tbody>' +
            relations.map(function(r){
                return '<tr>' +
                    '<td><code>' + escHtml(r.code||'—') + '</code></td>' +
                    '<td>' + escHtml(r.name) + '</td>' +
                    '<td>' + escHtml(sceneMap[r.scene_id] || r.scene_id) + '</td>' +
                    '<td>' + (r.create_time||'').substring(0,10) + '</td>' +
                    '<td><span class="btn-group">' +
                        '<button class="btn btn-sm" onclick="showRelationForm(\x27' + r.id + '\x27)">✏</button>' +
                        '<button class="btn btn-sm btn-danger" onclick="delRelation(\x27' + r.id + '\x27)">✕</button>' +
                    '</span></td></tr>';
            }).join('') + '</tbody></table>';
        }

        // ── Section 2: 词条列表 ──
        html += '<div class="ot-main-header" style="border-top:1px solid var(--border);padding-top:1.2rem;">' +
            '<h2>📖 ' + title + ' <span style="font-size:0.72rem;color:var(--text-dim);">词条 (' + dicts.length + ')</span></h2>' +
            '<button class="btn btn-accent btn-sm" onclick="showDictForm()">＋ 新建词条</button></div>';
        if (!dicts.length) {
            html += '<div class="ot-empty" style="min-height:80px;"><p style="font-size:0.8rem;">该字典域下尚无词条</p></div>';
        } else {
            html += '<table class="dict-table"><thead><tr>' +
                '<th style="width:140px;">编码</th>' +
                '<th style="width:140px;">词条名称</th>' +
                '<th style="width:130px;">翻译</th>' +
                '<th>内容</th>' +
                '<th style="width:90px;">创建时间</th>' +
                '<th style="width:60px;">操作</th>' +
            '</tr></thead><tbody>' +
            dicts.map(function(d){
                return '<tr>' +
                    '<td><code>' + escHtml(d.code||'—') + '</code></td>' +
                    '<td>' + escHtml(d.name) + '</td>' +
                    '<td>' + escHtml(d.translation||'—') + '</td>' +
                    '<td class="content-cell" title="' + escHtml(d.dictionary_content||'') + '">' + escHtml(d.dictionary_content||'—') + '</td>' +
                    '<td>' + (d.create_time||'').substring(0,10) + '</td>' +
                    '<td><span class="btn-group">' +
                        '<button class="btn btn-sm" onclick="showDictForm(\x27' + d.id + '\x27)">✏</button>' +
                        '<button class="btn btn-sm btn-danger" onclick="delDict(\x27' + d.id + '\x27)">✕</button>' +
                    '</span></td></tr>';
            }).join('') + '</tbody></table>';
        }

        contentEl.html(html);
    } catch(e) {
        contentEl.html('<div class="ot-empty" style="min-height:200px;"><p style="color:#ef4444;">加载失败: ' + escHtml(e.message) + '</p></div>');
    }
}

// ═══════════════════════════════════════════════════
//  场景关联 增删改
// ═══════════════════════════════════════════════════

function buildSceneOptions(selectedSceneId){
    var opts = '';
    var sorted = Object.keys(sceneMap).sort(function(a,b){ return (sceneMap[a]||'').localeCompare(sceneMap[b]||''); });
    sorted.forEach(function(sid){
        var sel = sid === selectedSceneId ? ' selected' : '';
        opts += '<option value="' + sid + '"' + sel + '>' + escHtml(sceneMap[sid]) + '</option>';
    });
    return opts || '<option value="">— 无场景 —</option>';
}

function showRelationForm(relationId){
    var isEdit = !!relationId;
    (async function(){
        var ex = {};
        if(isEdit){ try { ex = await apiGet(API_DICT_RELATION); ex = ex.find(function(r){return r.id===relationId;}) || {}; } catch(e){} }
        var selScene = ex.scene_id || '';
        if (!Object.keys(sceneMap).length) await loadScenes();
        var sceneOpts = '<option value="">— 请选择 —</option>' + buildSceneOptions(selScene);
        $('#modalBox').html(
            '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:0.4rem;"><h3 style="margin:0;">' + (isEdit ? '编辑场景关联' : '新建场景关联') + '</h3><button class="btn" onclick="closeModal()" title="关闭" style="border:none;background:none;color:var(--text-dim);font-size:1.2rem;padding:0;line-height:1;">✕</button></div>' +
            '<label>所属场景 <span style="color:#ef4444;">*</span></label>' +
            '<select id="fr-scene">' + sceneOpts + '</select>' +
            '<label>关联编码</label>' +
            '<input id="fr-code" value="' + escHtml(ex.code||'') + '" placeholder="关联编码" maxlength="200" />' +
            '<label>关联名称</label>' +
            '<input id="fr-name" value="' + escHtml(ex.name||'') + '" placeholder="关联名称" maxlength="200" />' +
            '<div class="btn-row">' +
                '<button class="btn btn-accent" onclick="' + (isEdit ? 'updRelation(\x27'+relationId+'\x27)' : 'addRelation()') + '">💾 保存</button>' +
                '<button class="btn" onclick="closeModal()">取消</button>' +
            '</div>');
        $('#modalOverlay').css('display', 'flex');
    })();
}

async function addRelation(){
    var sceneId = $('#fr-scene').val();
    if(!sceneId){ alert('请选择场景'); return; }
    try {
        await apiPost(API_DICT_RELATION, {
            id: '', scene_id: sceneId,
            ontol_dictionary_type_id: activeType ? activeType.id : null,
            name: $('#fr-name').val().trim() || '',
            code: $('#fr-code').val().trim() || ''
        });
        closeModal();
        if(activeType) loadTypeDetail(activeType.id);
    } catch(e) { alert('创建失败: ' + e.message); }
}

async function updRelation(relationId){
    var sceneId = $('#fr-scene').val();
    if(!sceneId){ alert('请选择场景'); return; }
    try {
        await apiPut(API_DICT_RELATION + '/' + relationId, {
            scene_id: sceneId,
            ontol_dictionary_type_id: activeType ? activeType.id : null,
            name: $('#fr-name').val().trim() || '',
            code: $('#fr-code').val().trim() || ''
        });
        closeModal();
        if(activeType) loadTypeDetail(activeType.id);
    } catch(e) { alert('更新失败: ' + e.message); }
}

async function delRelation(relationId){
    if(!confirm('确定删除该场景关联？')) return;
    try { await apiDel(API_DICT_RELATION + '/' + relationId + '?soft=true'); if(activeType) loadTypeDetail(activeType.id); }
    catch(e) { alert('删除失败: ' + e.message); }
}

// ═══════════════════════════════════════════════════
//  字典域 增删改
// ═══════════════════════════════════════════════════

/** 构建父字典域选项（平铺，缩进表示层级） */
function buildParentOptions(currentId){
    // 递归收集所有非自身+非子孙节点的选项
    var descendants = new Set();
    if (currentId) {
        // 收集所有子孙（防止循环）
        (function collect(pid){
            typeData.filter(function(t){ return t.parent_id === pid; }).forEach(function(t){
                descendants.add(t.id);
                collect(t.id);
            });
        })(currentId);
    }
    function opts(pid, lvl){
        var children = typeData.filter(function(t){ return (t.parent_id||'') === (pid||''); });
        children.sort(function(a,b){ return (a.name||'').localeCompare(b.name||''); });
        var h = '';
        children.forEach(function(t){
            if (t.id === currentId || descendants.has(t.id)) return;  // 跳过自身和子孙
            var indent = '&nbsp;&nbsp;'.repeat(lvl);
            var isSelected = '';
            // 编辑模式：当前项的 parent_id 匹配
            if (currentId && typeData.find(function(x){return x.id===currentId;})?.parent_id === t.id) {
                isSelected = ' selected';
            }
            h += '<option value="' + t.id + '"' + isSelected + '>' + indent + '├ ' + escHtml(t.name) + '</option>';
            h += opts(t.id, lvl + 1);
        });
        return h;
    }
    return opts('', 0);
}

function showTypeForm(typeId){
    var isEdit = !!typeId;
    var ex = {};
    if(isEdit){ ex = typeData.find(function(t){return t.id===typeId;}) || {}; }
    var pOptions = '<option value="">— 无（根节点）—</option>' + buildParentOptions(typeId);
    $('#modalBox').html(
        '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:0.4rem;"><h3 style="margin:0;">' + (isEdit ? '编辑字典域' : '新建字典域') + '</h3><button class="btn" onclick="closeModal()" title="关闭" style="border:none;background:none;color:var(--text-dim);font-size:1.2rem;padding:0;line-height:1;">✕</button></div>' +
        '<label>所属父级</label>' +
        '<select id="ft-parent">' + pOptions + '</select>' +
        '<label>字典域名称 <span style="color:#ef4444;">*</span></label>' +
        '<input id="ft-name" value="' + escHtml(ex.name||'') + '" placeholder="字典域名称" maxlength="200" />' +
        '<label>描述</label>' +
        '<input id="ft-desc" value="' + escHtml(ex.dictionary_description||'') + '" placeholder="字典域描述" maxlength="500" />' +
        '<div class="btn-row">' +
            '<button class="btn btn-accent" onclick="' + (isEdit ? 'updType(\x27'+typeId+'\x27)' : 'addType()') + '">💾 保存</button>' +
            '<button class="btn" onclick="closeModal()">取消</button>' +
        '</div>');
    $('#modalOverlay').css('display', 'flex');
}

async function addType(){
    var n = $('#ft-name').val().trim();
    if(!n){ alert('请输入字典域名称'); return; }
    try {
        await apiPost(API_DICT_TYPE, {
            id:'', name:n,
            parent_id: $('#ft-parent').val() || null,
            dictionary_description: $('#ft-desc').val().trim()||null,
            is_system:'0'
        });
        closeModal();
        typeData = await apiGet(API_DICT_TYPE);
        renderTypeTree();
        updateFooter();
    } catch(e) { alert('创建失败: ' + e.message); }
}

async function updType(id){
    var n = $('#ft-name').val().trim();
    if(!n){ alert('请输入字典域名称'); return; }
    try {
        await apiPut(API_DICT_TYPE+'/'+id, {
            name:n,
            parent_id: $('#ft-parent').val() || null,
            dictionary_description: $('#ft-desc').val().trim()||null
        });
        closeModal();
        typeData = await apiGet(API_DICT_TYPE);
        renderTypeTree();
        updateFooter();
        if(activeType && activeType.id===id) { activeType = typeData.find(function(t){return t.id===id;}); loadTypeDetail(id); }
    } catch(e) { alert('更新失败: ' + e.message); }
}

async function delType(id){
    if(!confirm('确定删除该字典域？字典域下的词条将变为未分类。')) return;
    try {
        await apiDel(API_DICT_TYPE+'/'+id+'?soft=true');
        typeData = await apiGet(API_DICT_TYPE);
        if(activeType && activeType.id===id){
            activeType = null;
            $('#emptyState').css('display', 'flex');
            $('#mainContent').css('display', 'none');
        }
        await refreshCounts();
        renderTypeTree();
        updateFooter();
    } catch(e) { alert('删除失败: ' + e.message); }
}

// ═══════════════════════════════════════════════════
//  词条 增删改
// ═══════════════════════════════════════════════════

/** 构建字典域下拉选项（树形缩进） */
function buildTypeOptions(selectedTypeId){
    // 递归构建缩进下拉
    function opts(pid, lvl){
        var children = typeData.filter(function(t){ return (t.parent_id||'') === (pid||''); });
        children.sort(function(a,b){ return (a.name||'').localeCompare(b.name||''); });
        var h = '';
        children.forEach(function(t){
            var indent = '&nbsp;&nbsp;'.repeat(lvl);
            var sel = t.id === selectedTypeId ? ' selected' : '';
            h += '<option value="' + t.id + '"' + sel + '>' + indent + '├ ' + escHtml(t.name) + '</option>';
            h += opts(t.id, lvl + 1);
        });
        return h;
    }
    return '<option value="">— 无 —</option>' + opts('', 0);
}

function showDictForm(dictId){
    var isEdit = !!dictId;
    (async function(){
        var ex = {};
        if(isEdit){ try { ex = await apiGet(API_DICT+'/'+dictId); } catch(e){} }
        var selTypeId = ex.dictionary_type_id || (!isEdit && activeType ? activeType.id : '');
        var typeOptions = buildTypeOptions(selTypeId);
        $('#modalBox').html(
            '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:0.4rem;"><h3 style="margin:0;">' + (isEdit ? '编辑词条' : '新建词条') + '</h3><button class="btn" onclick="closeModal()" title="关闭" style="border:none;background:none;color:var(--text-dim);font-size:1.2rem;padding:0;line-height:1;">✕</button></div>' +
            '<label>词条编码 <span style="color:#ef4444;">*</span></label>' +
            '<input id="f-code" value="' + escHtml(ex.code||'') + '" placeholder="词条编码（唯一标识）" maxlength="100" />' +
            '<label>词条名称 <span style="color:#ef4444;">*</span></label>' +
            '<input id="f-name" value="' + escHtml(ex.name||'') + '" placeholder="词条名称" maxlength="200" />' +
            '<label>翻译</label>' +
            '<input id="f-translation" value="' + escHtml(ex.translation||'') + '" placeholder="不同场景下的翻译" maxlength="500" />' +
            '<label>所属字典域</label>' +
            '<select id="f-typeid">' + typeOptions + '</select>' +
            '<label>词条内容</label>' +
            '<textarea id="f-content" rows="8" placeholder="词条内容...">' + escHtml(ex.dictionary_content||'') + '</textarea>' +
            '<div class="btn-row">' +
                '<button class="btn btn-accent" onclick="' + (isEdit ? 'updDict(\x27'+dictId+'\x27)' : 'addDict()') + '">💾 保存</button>' +
                '<button class="btn" onclick="closeModal()">取消</button>' +
            '</div>');
        $('#modalOverlay').css('display', 'flex');
    })();
}

async function addDict(){
    var name = $('#f-name').val().trim();
    if(!name){ alert('请输入词条名称'); return; }
    var code = $('#f-code').val().trim();
    if(!code){ alert('请输入词条编码'); return; }
    try {
        await apiPost(API_DICT, {
            id: '', scene_id: 'SCENE_DEFAULT', name: name,
            code: code,
            dictionary_type_id: $('#f-typeid').val() || null,
            dictionary_content: $('#f-content').val().trim() || '',
            translation: $('#f-translation').val().trim() || null
        });
        closeModal(); await refreshCounts(); renderTypeTree(); updateFooter();
        if(activeType) loadTypeDetail(activeType.id);
    } catch(e) { alert('创建失败: ' + e.message); }
}

async function updDict(dictId){
    var name = $('#f-name').val().trim();
    if(!name){ alert('请输入词条名称'); return; }
    try {
        await apiPut(API_DICT+'/'+dictId, {
            name: name,
            code: $('#f-code').val().trim() || null,
            dictionary_type_id: $('#f-typeid').val() || null,
            dictionary_content: $('#f-content').val().trim() || '',
            translation: $('#f-translation').val().trim() || null
        });
        closeModal(); await refreshCounts(); renderTypeTree(); updateFooter();
        if(activeType) loadTypeDetail(activeType.id);
    } catch(e) { alert('更新失败: ' + e.message); }
}

async function delDict(dictId){
    if(!confirm('确定删除该词条？')) return;
    try { await apiDel(API_DICT+'/'+dictId+'?soft=true'); await refreshCounts(); renderTypeTree(); updateFooter(); if(activeType) loadTypeDetail(activeType.id); }
    catch(e) { alert('删除失败: ' + e.message); }
}

function closeModal(){ $('#modalOverlay').css('display', 'none'); }
