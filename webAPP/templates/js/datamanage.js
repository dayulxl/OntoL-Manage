const API = '/api/v1/datamanage';
let currentTypeId = '_all';
let allTypes = [];
let allDatasources = [];

// ── 页面 AJAX 快捷函数（封装 _ontol.api） ──
function dmDo(opts) { return _ontol.api($.extend({ url: API + opts.path }, opts)); }
function dmGet(path)   { return new Promise(function(ok,fail) { dmDo({ path: path, method: 'GET', success: function(d){ok(d);}, error: function(xhr){ try{ fail(new Error(JSON.parse(xhr.responseText).detail||xhr.statusText)); }catch(e){ fail(new Error(xhr.statusText)); } } }); }); }
function dmPost(path,d) { return new Promise(function(ok,fail) { dmDo({ path: path, method: 'POST', data: d, success: function(d){ok(d);}, error: function(xhr){ try{ fail(new Error(JSON.parse(xhr.responseText).detail||xhr.statusText)); }catch(e){ fail(new Error(xhr.statusText)); } } }); }); }
function dmPut(path,d)  { return new Promise(function(ok,fail) { dmDo({ path: path, method: 'PUT',  data: d, success: function(d){ok(d);}, error: function(xhr){ try{ fail(new Error(JSON.parse(xhr.responseText).detail||xhr.statusText)); }catch(e){ fail(new Error(xhr.statusText)); } } }); }); }
function dmDel(path)    { return new Promise(function(ok,fail) { dmDo({ path: path, method: 'DELETE', success: function(d){ok(d);}, error: function(xhr){ try{ fail(new Error(JSON.parse(xhr.responseText).detail||xhr.statusText)); }catch(e){ fail(new Error(xhr.statusText)); } } }); }); }
// escHtml 来自 base.html _ontol.escHtml()

// ── 数据源 字段定义（供 FormModal 共用） ──
function getDsFields() {
    return [
        { key: 'name',       label: '名称',     type: 'text',     placeholder: '数据源名称', required: true },
        { key: 'code',       label: '编码',     type: 'text',     placeholder: '数据源编码（唯一）' },
        { key: 'ontol_datasource_type_id', label: '分类', type: 'select', options: allTypes.map(function(t) { return { value: t.id, label: t.name + (t.is_system==='1' ? ' 🔒' : '') }; }) },
        { key: 'url_path',   label: '连接 URL 路径', type: 'text', placeholder: 'bolt://host:7687 / http://host/api / /path/to/db.sqlite' },
        { key: 'username',   label: '用户名',   type: 'text',     placeholder: '用户名' },
        { key: 'password',   label: '密码',     type: 'password', placeholder: '密码' },
        { key: 'config_extra', label: '额外配置 (JSON)', type: 'textarea', placeholder: '{"host":"...","database":"..."}', rows: 2 },
        { key: 'status',     label: '状态',     type: 'select',   options: [{value:'1',label:'启用'},{value:'0',label:'禁用'}] }
    ];
}

// ── 数据源 CRUD（走 FormModal） ──

function showDatasourceForm(id) {
    var isEdit = !!id;
    // 加载当前数据 / 空数据
    var load = isEdit
        ? dmGet('/datasources/' + id).then(function(d) {
            d.status = String(d.status || 1);  // 转为字符串供 select 匹配
            d.config_extra = d.config_extra || '{}';
            return d;
        })
        : Promise.resolve({ name: '', ontol_datasource_type_id: (currentTypeId !== '_all' ? currentTypeId : ''), username: '', url_path: '', password: '', config_extra: '{}', status: '1' });

    load.then(function(data) {
        FormModal.open({
            title: isEdit ? '编辑数据源' : '新增数据源',
            url: API + '/datasources',
            method: 'POST',
            data: data,
            fields: getDsFields(),
            rules: {
                name: { required: true, message: '名称不能为空' }
            },
            onSuccess: function() { refreshAll(); },
            onError: function(xhr) {
                var msg = '保存失败';
                try { msg = JSON.parse(xhr.responseText).detail || msg; } catch(e) {}
                alert(msg);
            }
        });
    }).catch(function(e) { alert(e.message); });
}

async function deleteDatasource(id) {
    if (!confirm('确定删除此数据源吗？')) return;
    try { await dmDel('/datasources/' + id); await refreshAll(); }
    catch(e) { alert('删除失败: ' + e.message); }
}

// ====================================================================
// 初始化
// ====================================================================

async function init() {
    try {
        const [types, dss] = await Promise.all([
            dmGet('/datasource-types'),
            dmGet('/datasources')
        ]);
        allTypes = types;
        allDatasources = dss;
    } catch(e) {
        document.getElementById('dmSidebar').innerHTML = '<div style="color:#ef4444;padding:1rem;font-size:0.75rem;">❌ ' + _ontol.escHtml(e.message) + '</div>';
        return;
    }
    renderSidebar();
    // URL 带 tree_id 参数 → 自动选中分类
    var tid = (new URL(window.location)).searchParams.get('tree_id');
    if (tid && (tid === '_all' || allTypes.some(function(t){ return t.id === tid; }))) {
        selectType(tid);
    } else {
        selectType('_all');
    }
}

function renderSidebar() {
    var el = document.getElementById('dmSidebar');
    // 统计每个类型下的数据源数量
    var counts = {};
    for (var i = 0; i < allDatasources.length; i++) {
        var tid = allDatasources[i].ontol_datasource_type_id || '_none';
        counts[tid] = (counts[tid] || 0) + 1;
    }
    var totalCount = allDatasources.length;

    var itemsHtml = '';
    for (var i = 0; i < allTypes.length; i++) {
        var t = allTypes[i];
        var cnt = counts[t.id] || 0;
        var sys = t.is_system === '1' ? '<span class="sys-tag">🔒</span>' : '';
        itemsHtml += '<div class="dm-sidebar-item ' + (currentTypeId === t.id ? 'active' : '') + '" data-tid="' + t.id + '" onclick="selectType(\'' + t.id + '\')">'
            + '🗄 ' + _ontol.escHtml(t.name) + sys
            + '<span class="item-actions">'
            + '<button class="act-btn" title="编辑分类" onclick="event.stopPropagation();showTypeForm(\'' + t.id + '\')">✏</button>'
            + (!t.isSystem && t.is_system !== '1' ? '<button class="act-btn act-del" title="删除分类" onclick="event.stopPropagation();deleteType(\'' + t.id + '\')">✕</button>' : '')
            + '</span>'
            + '<span class="count">' + cnt + '</span>'
            + '</div>';
    }

    el.innerHTML = '<div class="sidebar-title">接口分类</div>'
        + '<div class="dm-sidebar-item ' + (currentTypeId === '_all' ? 'active' : '') + '" data-tid="_all" onclick="selectType(\'_all\')">📋 全部 <span class="count">' + totalCount + '</span></div>'
        + itemsHtml
        + '<div class="dm-sidebar-divider"></div>'
        + '<div class="dm-sidebar-item" style="color:var(--accent);" onclick="showTypeForm()">＋ 新增分类</div>'
        + '<div class="dm-sidebar-divider"></div>'
        + '<div class="dm-sidebar-item" style="color:#f59e0b;" onclick="showLogModal()">📋 数据源日志</div>';
}

function selectType(tid) {
    currentTypeId = tid;
    document.querySelectorAll('.dm-sidebar-item[data-tid]').forEach(function(el) {
        el.classList.toggle('active', el.dataset.tid === tid);
    });
    document.querySelector('.dm-sidebar-item[onclick*="_all"]') && (document.querySelector('.dm-sidebar-item[onclick*="_all"]').classList.toggle('active', tid === '_all'));
    renderCards();
    // URL 加主键参数，刷新时自动选中分类
    var u = new URL(window.location);
    u.searchParams.set('tree_id', tid);
    window.history.replaceState({}, '', u);
}

// ====================================================================
// 右侧卡片
// ====================================================================

function renderCards() {
    var el = document.getElementById('dmContent');
    var filtered = allDatasources;
    var typeLabel = '全部';
    if (currentTypeId !== '_all') {
        filtered = allDatasources.filter(function(ds) { return ds.ontol_datasource_type_id === currentTypeId; });
        var t2 = allTypes.find(function(t) { return t.id === currentTypeId; });
        typeLabel = t2 ? t2.name : currentTypeId;
    }

    var cardsHtml = '';
    for (var i = 0; i < filtered.length; i++) {
        var ds = filtered[i];
        var typeName = allTypes.find(function(t) { return t.id === ds.ontol_datasource_type_id; });
        var typeLabel2 = typeName ? typeName.name : (ds.ontol_datasource_type_id || '未分类');
        var stClass = ds.status === 1 ? 'success' : 'danger';
        var stText = ds.status === 1 ? '● 启用' : '○ 禁用';
        cardsHtml += '<div class="dm-card" onclick="showDatasourceForm(\'' + ds.id + '\')">'
            + '<button class="dm-card-del" onclick="event.stopPropagation();deleteDatasource(\'' + ds.id + '\')" title="删除">×</button>'
            + '<div class="card-title">' + _ontol.escHtml(ds.name) + '</div>'
            + '<div class="card-meta"><span>🗄 ' + _ontol.escHtml(typeLabel2) + '</span></div>'
            + '<div class="card-tags">'
            + '<span class="card-tag">' + _ontol.escHtml(ds.username) + '</span>'
            + '<span class="card-tag ' + stClass + '">' + stText + '</span>'
            + '<span class="card-tag">' + (ds.create_time||'').substring(0,10) + '</span>'
            + '</div></div>';
    }

    el.innerHTML = ''
        + '<div class="dm-header">'
        + '<h2><span class="dot"></span> ' + _ontol.escHtml(typeLabel) + ' 数据源 <span style="font-size:0.7rem;color:var(--text-dim);">(' + filtered.length + ')</span></h2>'
        + '<div style="display:flex;gap:0.5rem;">'
        + '<button class="btn" style="border-color:var(--border);color:var(--accent);font-size:0.72rem;" onclick="showTypeForm()">＋ 新增分类</button>'
        + '</div></div>'
        + '<div class="dm-cards">'
        + '<div class="dm-card add-card" onclick="showDatasourceForm()"><div class="add-icon">＋</div><div>新增数据源</div></div>'
        + (filtered.length === 0 ? '<div style="grid-column:1/-1;text-align:center;padding:3rem;color:var(--text-dim);">暂无数据源</div>' : '')
        + cardsHtml
        + '</div>';
}

// ====================================================================
// 数据源分类弹窗 (CRUD)
// ====================================================================

function showTypeForm(id) {
    var isEdit = !!id;
    var modal = document.createElement('div');
    modal.className = 'modal-overlay';
    modal.innerHTML = '<div class="modal-box"><div style="text-align:center;padding:1rem;">加载中...</div></div>';
    document.body.appendChild(modal);

    var loadForm = function() {
        var data = { name: '', datasource_description: '', is_system: '0' };
        var isSys = false;
        function render() {
            modal.querySelector('.modal-box').innerHTML = ''
                + '<h4>' + (isEdit ? '✏ 编辑分类' : '＋ 新增分类') + '</h4>'
                + '<label>分类名称 <span style="color:#ef4444;">*</span></label>'
                + '<input id="f-tname" value="' + _ontol.escHtml(data.name) + '" ' + (isSys ? 'readonly style="opacity:0.5;"' : '') + ' />'
                + (isSys ? '<div style="font-size:0.65rem;color:#f59e0b;margin-top:2px;">🔒 系统预设分类，名称不可修改</div>' : '')
                + '<label>描述说明</label>'
                + '<input id="f-tdesc" value="' + _ontol.escHtml(data.datasource_description || '') + '" ' + (isSys ? 'readonly style="opacity:0.5;"' : '') + ' />'
                + (!isEdit ? '<label>类型</label><select id="f-tsys"><option value="0">自定义</option><option value="1">系统预设</option></select>' : '')
                + '<div class="btn-row">'
                + (isEdit && !isSys ? '<button class="btn btn-danger" onclick="deleteType(\'' + _ontol.escHtml(id) + '\')">🗑 删除</button>' : '')
                + '<div style="flex:1;"></div>'
                + '<button class="btn" style="border-color:var(--border);color:var(--text-dim);" onclick="this.closest(\'.modal-overlay\').remove()">取消</button>'
                + '<button class="btn" onclick="saveType(\'' + (isEdit ? _ontol.escHtml(id) : '') + '\',' + isSys + ')">💾 保存</button>'
                + '</div>';
        }
        if (isEdit) {
            dmGet('/datasource-types/' + encodeURIComponent(id)).then(function(d) {
                data = d; isSys = d.is_system === '1'; render();
            }).catch(function(e) { alert(e.message); modal.remove(); });
        } else { render(); }
    };
    loadForm();
}

async function saveType(id, isSys) {
    if (isSys) { document.querySelector('.modal-overlay') && document.querySelector('.modal-overlay').remove(); return; }
    var data = {
        name: document.getElementById('f-tname') && document.getElementById('f-tname').value.trim() || '',
        datasource_description: document.getElementById('f-tdesc') && document.getElementById('f-tdesc').value.trim() || ''
    };
    if (!id) data.is_system = document.getElementById('f-tsys') && document.getElementById('f-tsys').value || '0';
    if (!data.name) { alert('分类名称不能为空'); return; }
    try {
        if (id) { await dmPut('/datasource-types/' + encodeURIComponent(id), data); }
        else { await dmPost('/datasource-types', data); }
        var overlay = document.querySelector('.modal-overlay'); if (overlay) overlay.remove();
        await refreshAll();
    } catch(e) { alert('保存失败: ' + e.message); }
}

async function deleteType(id) {
    if (!confirm('确定删除此分类吗？')) return;
    try {
        await dmDel('/datasource-types/' + encodeURIComponent(id));
        var overlay = document.querySelector('.modal-overlay'); if (overlay) overlay.remove();
        await refreshAll();
    } catch(e) { alert('删除失败: ' + e.message); }
}

// ====================================================================
// 数据源日志弹窗
// ====================================================================

var logPage = 1;
var logFilters = { datasource_id: '', biz_id: '', batch_no: '', date_from: '', date_to: '' };

async function showLogModal() {
    var modal = document.createElement('div');
    modal.className = 'modal-overlay';
    modal.innerHTML = '<div class="modal-box-wide"><div style="text-align:center;padding:1rem;">加载中...</div></div>';
    document.body.appendChild(modal);

    var dsOptions = '';
    try {
        if (allDatasources.length === 0) allDatasources = await dmGet('/datasources');
        for (var i = 0; i < allDatasources.length; i++) {
            dsOptions += '<option value="' + allDatasources[i].id + '">' + _ontol.escHtml(allDatasources[i].name || allDatasources[i].id) + '</option>';
        }
    } catch(e) {}

    logPage = 1;
    logFilters = { datasource_id: '', biz_id: '', batch_no: '', date_from: '', date_to: '' };

    modal.querySelector('.modal-box-wide').innerHTML = ''
        + '<h4>📋 数据源日志</h4>'
        + '<div class="log-filter-bar" id="logFilterBar">'
        + '<select id="lf-dsid" style="min-width:160px;"><option value="">全部数据源</option>' + dsOptions + '</select>'
        + '<input id="lf-biz" placeholder="业务单号" />'
        + '<input id="lf-batch" placeholder="批次号" />'
        + '<input id="lf-date-from" type="date" title="开始日期" style="max-width:130px;" />'
        + '<span class="filter-sep">—</span>'
        + '<input id="lf-date-to" type="date" title="结束日期" style="max-width:130px;" />'
        + '<button class="btn" style="border-color:var(--accent);color:var(--accent);" onclick="applyLogFilter()">🔍 查询</button>'
        + '<button class="btn" style="border-color:var(--border);color:var(--text-dim);" onclick="resetLogFilter()">↺ 重置</button>'
        + '</div>'
        + '<div class="log-stats" id="logStats">加载中...</div>'
        + '<div class="log-table-wrap" id="logTableWrap"><div style="text-align:center;padding:1rem;color:var(--text-dim);">加载中...</div></div>'
        + '<div class="log-pagination" id="logPagination"></div>'
        + '<div class="btn-row" style="margin-top:0.8rem;">'
        + '<button class="btn" style="border-color:var(--border);color:var(--text-dim);" onclick="this.closest(\'.modal-overlay\').remove()">关闭</button>'
        + '</div>';

    await loadLogData();
}

async function loadLogData() {
    var params = new URLSearchParams();
    if (logFilters.datasource_id) params.set('datasource_id', logFilters.datasource_id);
    if (logFilters.biz_id) params.set('biz_id', logFilters.biz_id);
    if (logFilters.batch_no) params.set('batch_no', logFilters.batch_no);
    if (logFilters.date_from) params.set('date_from', logFilters.date_from);
    if (logFilters.date_to) params.set('date_to', logFilters.date_to);
    params.set('page', logPage);
    params.set('page_size', '30');

    try {
        var r1 = await dmGet('/datasource-logs?' + params.toString());
        var r2 = await dmGet('/datasource-logs/stats');
        renderLogTable(r1, r2);
    } catch(e) {
        var wrap = document.getElementById('logTableWrap');
        if (wrap) wrap.innerHTML = '<div style="text-align:center;padding:1rem;color:#ef4444;">❌ ' + _ontol.escHtml(e.message) + '</div>';
    }
}

function renderLogTable(data, stats) {
    document.getElementById('logStats').innerHTML = '<span>📊 总日志数: <strong>' + stats.total + '</strong></span>'
        + '<span>📅 今日: <strong>' + stats.today + '</strong></span>'
        + '<span>📄 当前页: <strong>' + data.data.length + '</strong> 条</span>';

    var rows = data.data;
    if (rows.length === 0) {
        document.getElementById('logTableWrap').innerHTML = '<div style="text-align:center;padding:2rem;color:var(--text-dim);">暂无日志数据</div>';
    } else {
        var tbody = '';
        for (var i = 0; i < rows.length; i++) {
            tbody += '<tr>'
                + '<td>' + _ontol.escHtml(rows[i].datasource_name || rows[i].ontol_datasource_id || '—') + '</td>'
                + '<td class="cell-mono">' + (_ontol.escHtml(rows[i].biz_id || '') || '<span class="cell-empty">—</span>') + '</td>'
                + '<td>' + (_ontol.escHtml(rows[i].batch_no || '') || '<span class="cell-empty">—</span>') + '</td>'
                + '<td>' + _ontol.escHtml(rows[i].create_time || '') + '</td>'
                + '</tr>';
        }
        document.getElementById('logTableWrap').innerHTML = '<table class="log-table"><thead><tr><th>数据源</th><th>业务单号</th><th>批次号</th><th>创建时间</th></tr></thead><tbody>' + tbody + '</tbody></table>';
    }

    document.getElementById('logPagination').innerHTML = '<button class="btn" ' + (logPage <= 1 ? 'disabled' : '') + ' onclick="logGoPage(' + (logPage - 1) + ')">‹ 上一页</button>'
        + '<span class="page-info">' + data.page + ' / ' + data.total_pages + '</span>'
        + '<button class="btn" ' + (logPage >= data.total_pages ? 'disabled' : '') + ' onclick="logGoPage(' + (logPage + 1) + ')">下一页 ›</button>';
}

function logGoPage(p) { logPage = p; loadLogData(); }

function applyLogFilter() {
    logFilters.datasource_id = (document.getElementById('lf-dsid') && document.getElementById('lf-dsid').value) || '';
    logFilters.biz_id = (document.getElementById('lf-biz') && document.getElementById('lf-biz').value.trim()) || '';
    logFilters.batch_no = (document.getElementById('lf-batch') && document.getElementById('lf-batch').value.trim()) || '';
    logFilters.date_from = (document.getElementById('lf-date-from') && document.getElementById('lf-date-from').value) || '';
    logFilters.date_to = (document.getElementById('lf-date-to') && document.getElementById('lf-date-to').value) || '';
    logPage = 1;
    loadLogData();
}

function resetLogFilter() {
    ['lf-dsid','lf-biz','lf-batch','lf-date-from','lf-date-to'].forEach(function(id) {
        var el = document.getElementById(id); if (el) el.value = '';
    });
    logFilters = { datasource_id: '', biz_id: '', batch_no: '', date_from: '', date_to: '' };
    logPage = 1;
    loadLogData();
}

// ====================================================================
// 刷新
// ====================================================================

async function refreshAll() {
    var r1 = await dmGet('/datasource-types');
    var r2 = await dmGet('/datasources');
    allTypes = r1;
    allDatasources = r2;
    renderSidebar();
    renderCards();
}

// ====================================================================
// 启动
// ====================================================================
init();
