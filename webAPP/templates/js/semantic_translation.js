/**
 * 语义转换管理 — semantic_translation.html 专用 JS
 * API 走 /api/v1/semantic-mapping-types /semantic-mappings /scene-semantic-relations
 * 树组件: _ontol.TreeSidebar（通用封装，base.html 已加载）
 */
var Semantic = (function() {

var API_TYPE = '/api/v1/semantic-mapping-types';
var API_MAP  = '/api/v1/semantic-mappings';
var API_REL  = '/api/v1/scene-semantic-relations';
var tree = null;
var activeType = null;
var mappingGrid = null;

function escHtml(s) { return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }

// ═══ 初始化（jQuery AJAX 加载数据 → 建树） ═══
function init() {
    // 先渲染空壳（按钮立即可见）
    tree = _ontol.TreeSidebar.create({
        containerId: 'sidebarTree',
        title: '语义分类',
        data: [],
        searchPlaceholder: '搜索分类...',
        template: { downloadUrl: API_TYPE + '/export-excel', fileName: '语义分类模板.xlsx' },
        import: { accept: '.xlsx,.xls', onChange: function(file) { importTypesFromExcel(file); } },
        extraButtons: [{ label: '＋ 新建', cls: 'accent', onClick: function() { showCreateType(); } }],
        badges: function(node) {
            var h = '';
            if (node.fieldCount > 0) h += '<span class="leaf-badge count">' + node.fieldCount + '</span>';
            if (node.code) h += '<span class="leaf-badge type">' + escHtml(node.code) + '</span>';
            return h;
        },
        urlParam: 'tree_id',
        onClick: function(node) { selectType(node); },
    });
    // AJAX 加载数据后刷新树
    loadTreeData();
}

function loadTreeData() {
    $.getJSON(API_TYPE, function(types) {
        $.getJSON(API_MAP, function(allMaps) {
            var counts = {};
            $.each(allMaps, function(i, m) { var tid = m.dictionary_type_id; if (tid) counts[tid] = (counts[tid]||0) + 1; });
            S_TYPES = $.map(types, function(r) { return {id:r.id, name:r.name, code:r.code||'', desc:r.ontol_semantic_mapping_content||'', fieldCount:counts[r.id]||0, typeCode:'', expanded:false}; });
            tree.refresh(S_TYPES);
        });
    }).fail(function() { /* 表空或无数据 */ });
}

function selectType(node) {
    activeType = node;
    $('#emptyState').hide();
    $('#detailContent').show();
    loadTypeDetail(node.id);
}

function resetSelection() {
    activeType = null;
    $('#emptyState').show();
    $('#detailContent').hide().empty();
}

// ═══ 详情加载 ═══
async function loadTypeDetail(typeId) {
    try {
        var t = await apiGet(API_TYPE + '/' + encodeURIComponent(typeId));
        var maps = await apiGet(API_MAP + '?dictionary_type_id=' + encodeURIComponent(typeId));
        activeType = t;
        renderDetail(t, maps);
    } catch(e) {
        $('#detailContent').html('<p style="color:#ef4444;">加载失败: ' + e.message + '</p>');
    }
}

function renderDetail(t, maps) {
    if (mappingGrid) { mappingGrid.destroy(); mappingGrid = null; }

    var h = '';
    h += '<div class="ot-detail-header">';
    h += '<div class="breadcrumb"><a href="#" onclick="Semantic.resetSelection();return false;">语义转换</a></div>';
    h += '<h1>' + escHtml(t.name||'') + '</h1>';
    h += '<p class="desc">' + escHtml(t.code||'') + '</p>';
    h += '</div>';

    h += '<div class="ot-info">';
    h += '<dt>ID</dt><dd style="font-size:0.7rem;">' + escHtml(t.id||'') + '</dd>';
    h += '<dt>编码</dt><dd>' + escHtml(t.code||'-') + '</dd>';
    if (t.ontol_semantic_mapping_content) h += '<dt>分类说明</dt><dd>' + escHtml(t.ontol_semantic_mapping_content) + '</dd>';
    h += '</div>';

    h += '<div class="ot-section"><h3><span class="dot"></span> 翻译映射列表 (' + (maps.length||0) + ')</h3>';
    h += '<div id="mappingGridWrap" style="font-size:0.75rem;"></div>';
    h += '</div>';

    h += '<div class="ot-actions">';
    h += '<button class="btn btn-accent" onclick="Semantic.showCreateMapping(\'' + t.id + '\')">＋ 新建映射</button>';
    h += '<button class="btn" onclick="Semantic.showEditType(\'' + t.id + '\')">✏ 编辑分类</button>';
    h += '<button class="btn btn-danger" onclick="Semantic.deleteTypeConfirm(\'' + t.id + '\',\'' + escHtml(t.name||'') + '\')">🗑 删除分类</button>';
    h += '</div>';

    $('#detailContent').html(h);

    if (maps.length) {
        mappingGrid = new gridjs.Grid({
            columns: [
                { id: 'scene_id', name: '场景ID', width: '120px' },
                { id: 'name', name: '名称', width: '140px' },
                { id: 'code',  name: '编码', width: '100px' },
                { id: 'translation', name: '翻译值' },
                { id: 'actions', name: '操作', width: '120px', sort: false, formatter: function(_cell, row) {
                    return gridjs.html(
                        '<button class="btn btn-sm" onclick="Semantic.showEditMapping(\'' + row.id + '\')">✏</button> ' +
                        '<button class="btn btn-sm btn-danger" onclick="Semantic.deleteMappingConfirm(\'' + row.id + '\',\'' + escHtml(row.name||row.code) + '\')">🗑</button>'
                    );
                }},
            ],
            data: maps,
            search: false,
            sort: true,
            pagination: maps.length > 20 ? { limit: 20 } : false,
        });
        mappingGrid.render(document.getElementById('mappingGridWrap'));
    }
}

// ═══ 分类 CRUD ═══
function showCreateType() {
    $('#emptyState').hide();
    $('#detailContent').show().html(
        '<div class="ot-detail-header"><h1>新建语义分类</h1><p class="desc">创建翻译分类（如：中文↔英文、缩写↔全称）</p></div>' +
        '<div style="max-width:500px;">' +
            '<label>名称 <span style="color:#ef4444;">*</span></label><input id="f-name" placeholder="分类名称" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>编码</label><input id="f-code" placeholder="唯一编码" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>分类说明</label><textarea id="f-desc" rows="2" placeholder="分类说明" style="width:100%;margin-bottom:1rem;"></textarea>' +
            '<div class="ot-actions"><button class="btn btn-accent" onclick="Semantic.createType()">创建</button><button class="btn" onclick="Semantic.resetSelection()">取消</button></div>' +
        '</div>'
    );
}

async function createType() {
    var name = ($('#f-name').val()||'').trim();
    if (!name) return alert('请填写名称');
    var data = {name:name, code:($('#f-code').val()||'').trim(), ontol_semantic_mapping_content:($('#f-desc').val()||'').trim()};
    try { await apiPost(API_TYPE, data); await refresh(); }
    catch(e) { alert('创建失败: ' + e.message); }
}

function showEditType(typeId) {
    var t = activeType || {};
    $('#detailContent').html(
        '<div class="ot-detail-header"><div class="breadcrumb"><a href="#" onclick="Semantic.selectType(activeType||{});return false;">← 返回</a></div><h1>编辑分类</h1></div>' +
        '<div style="max-width:500px;">' +
            '<label>名称</label><input id="f-name" value="' + escHtml(t.name||'') + '" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>编码</label><input id="f-code" value="' + escHtml(t.code||'') + '" style="width:100%;margin-bottom:0.6rem;" />' +
            '<label>分类说明</label><textarea id="f-desc" rows="2" style="width:100%;margin-bottom:1rem;">' + escHtml(t.ontol_semantic_mapping_content||'') + '</textarea>' +
            '<div class="ot-actions"><button class="btn btn-accent" onclick="Semantic.saveEditType(\'' + typeId + '\')">保存</button><button class="btn" onclick="Semantic.selectType(activeType||{});return false;">取消</button></div>' +
        '</div>'
    );
}

async function saveEditType(typeId) {
    var data = {};
    data.name = ($('#f-name').val()||'').trim();
    data.code = ($('#f-code').val()||'').trim();
    data.ontol_semantic_mapping_content = ($('#f-desc').val()||'').trim();
    try { await apiPut(API_TYPE + '/' + encodeURIComponent(typeId), data); await refresh(); }
    catch(e) { alert('保存失败: ' + e.message); }
}

function deleteTypeConfirm(typeId, name) {
    if (!confirm('确定删除分类 "' + name + '" 吗？')) return;
    apiDel(API_TYPE + '/' + encodeURIComponent(typeId)).then(function() {
        resetSelection(); refresh();
    }).catch(function(e) { alert('删除失败: ' + e.message); });
}

// ═══ 映射 CRUD ═══
function showCreateMapping(typeId) {
    $('#semanticOverlay').html(
        '<div class="overlay-panel">' +
            '<h2>新建翻译映射</h2>' +
            '<label>名称 <span style="color:#ef4444;">*</span></label><input id="m-name" style="width:100%;margin-bottom:0.5rem;" />' +
            '<label>编码</label><input id="m-code" style="width:100%;margin-bottom:0.5rem;" />' +
            '<label>场景ID <span style="color:#ef4444;">*</span></label><input id="m-scene" placeholder="场景ID" style="width:100%;margin-bottom:0.5rem;" />' +
            '<label>翻译值</label><input id="m-translation" placeholder="不同场景下的翻译映射" style="width:100%;margin-bottom:0.5rem;" />' +
            '<label>翻译说明</label><textarea id="m-content" rows="2" placeholder="翻译说明内容" style="width:100%;margin-bottom:1rem;"></textarea>' +
            '<div class="ot-actions"><button class="btn btn-accent" onclick="Semantic.createMapping(\'' + typeId + '\')">创建</button><button class="btn" onclick="$(\'#semanticOverlay\').removeClass(\'open\')">取消</button></div>' +
        '</div>'
    ).addClass('open');
}

async function createMapping(typeId) {
    var name = ($('#m-name').val()||'').trim();
    if (!name) return alert('请填写名称');
    var scene = ($('#m-scene').val()||'').trim();
    if (!scene) return alert('请填写场景ID');
    var data = {
        name: name,
        code: ($('#m-code').val()||'').trim() || '',
        scene_id: scene,
        dictionary_type_id: typeId,
        translation: ($('#m-translation').val()||'').trim() || '',
        dictionary_content: ($('#m-content').val()||'').trim() || '',
    };
    try {
        await apiPost(API_MAP, data);
        $('#semanticOverlay').removeClass('open');
        if (activeType) loadTypeDetail(activeType.id);
        await refresh();
    } catch(e) { alert('创建失败: ' + e.message); }
}

function showEditMapping(mappingId) {
    apiGet(API_MAP + '/' + encodeURIComponent(mappingId)).then(function(m) {
        $('#semanticOverlay').html(
            '<div class="overlay-panel">' +
                '<h2>编辑映射</h2>' +
                '<label>名称</label><input id="m-name" value="' + escHtml(m.name||'') + '" style="width:100%;margin-bottom:0.5rem;" />' +
                '<label>编码</label><input id="m-code" value="' + escHtml(m.code||'') + '" style="width:100%;margin-bottom:0.5rem;" />' +
                '<label>场景ID</label><input id="m-scene" value="' + escHtml(m.scene_id||'') + '" style="width:100%;margin-bottom:0.5rem;" />' +
                '<label>翻译值</label><input id="m-translation" value="' + escHtml(m.translation||'') + '" style="width:100%;margin-bottom:0.5rem;" />' +
                '<label>翻译说明</label><textarea id="m-content" rows="2" style="width:100%;margin-bottom:1rem;">' + escHtml(m.dictionary_content||'') + '</textarea>' +
                '<div class="ot-actions"><button class="btn btn-accent" onclick="Semantic.saveEditMapping(\'' + mappingId + '\')">保存</button><button class="btn" onclick="$(\'#semanticOverlay\').removeClass(\'open\')">取消</button></div>' +
            '</div>'
        ).addClass('open');
    }).catch(function(e) { alert('加载失败: ' + e.message); });
}

async function saveEditMapping(mappingId) {
    var data = {};
    data.name = ($('#m-name').val()||'').trim();
    data.code = ($('#m-code').val()||'').trim();
    data.scene_id = ($('#m-scene').val()||'').trim();
    data.translation = ($('#m-translation').val()||'').trim();
    data.dictionary_content = ($('#m-content').val()||'').trim();
    try {
        await apiPut(API_MAP + '/' + encodeURIComponent(mappingId), data);
        $('#semanticOverlay').removeClass('open');
        if (activeType) loadTypeDetail(activeType.id);
    } catch(e) { alert('保存失败: ' + e.message); }
}

function deleteMappingConfirm(mappingId, name) {
    if (!confirm('确定删除映射 "' + name + '" 吗？')) return;
    apiDel(API_MAP + '/' + encodeURIComponent(mappingId)).then(function() {
        if (activeType) loadTypeDetail(activeType.id);
        refresh();
    }).catch(function(e) { alert('删除失败: ' + e.message); });
}

// ═══ 刷新 ═══
async function refresh() {
    try {
        var types = await new Promise(function(resolve) { $.getJSON(API_TYPE, resolve); });
        var allMaps = await new Promise(function(resolve) { $.getJSON(API_MAP, resolve); });
        var counts = {};
        $.each(allMaps, function(i, m) { var tid = m.dictionary_type_id; if (tid) counts[tid] = (counts[tid]||0) + 1; });
        S_TYPES = $.map(types, function(r) { return {id:r.id, name:r.name, code:r.code||'', desc:r.ontol_semantic_mapping_content||'', fieldCount:counts[r.id]||0, typeCode:'', expanded:false}; });
        tree.refresh(S_TYPES);
        if (activeType) loadTypeDetail(activeType.id);
    } catch(e) { console.error('刷新失败:', e); }
}

// ═══ API 封装 ═══
async function apiGet(url) { var r = await fetch(url); if (!r.ok) throw new Error((await r.json()).detail || r.statusText); return r.json(); }
async function apiPost(url, body) { var r = await fetch(url, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}); if (!r.ok) throw new Error((await r.json()).detail || r.statusText); return r.json(); }
async function apiPut(url, body) { var r = await fetch(url, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}); if (!r.ok) throw new Error((await r.json()).detail || r.statusText); return r.json(); }
async function apiDel(url) { var r = await fetch(url, {method:'DELETE'}); if (!r.ok) throw new Error((await r.json()).detail || r.statusText); return r.json(); }

// ═══ Excel 导入 ═══
async function importTypesFromExcel(file) {
    if (!confirm('即将从 Excel 批量导入语义分类。\n\n格式: 操作 | 分类名称 | 编码 | 分类说明\n操作列填: 新增 / 修改(按编码匹配) / 删除(按编码匹配)\n\n确定继续？')) return;
    var fd = new FormData(); fd.append('file', file);
    try {
        var r = await fetch(API_TYPE + '/import-excel', { method: 'POST', body: fd });
        var data = await r.json();
        if (!r.ok) throw new Error(data.detail || '导入失败');
        alert('导入完成: 新增 ' + data.created + ' 个, 修改 ' + data.updated + ' 个, 删除 ' + data.deleted + ' 个');
        await refresh();
    } catch(e) { alert('导入失败: ' + e.message); }
}

return {
    init: init,
    selectType: selectType,
    resetSelection: resetSelection,
    showCreateType: showCreateType,
    createType: createType,
    showEditType: showEditType,
    saveEditType: saveEditType,
    deleteTypeConfirm: deleteTypeConfirm,
    showCreateMapping: showCreateMapping,
    createMapping: createMapping,
    showEditMapping: showEditMapping,
    saveEditMapping: saveEditMapping,
    deleteMappingConfirm: deleteMappingConfirm,
    refresh: refresh,
};

})();

$(function() { Semantic.init(); });
