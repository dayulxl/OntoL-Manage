// ====================================================================
// update_log_model.js — 模型修改更新记录
// 依赖：jQuery + Alpine.js + alpineGrid.js
// ====================================================================

function escHtml(s) { return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }

$(function () {
    AlpineGrid.mount('#mainGrid', {
        table: 'model-change-logs',
        search: { keys: ['name', 'description'], placeholder: '搜索变更...' },
        columns: [
            { key: 'model_name', label: '关联模型', sortable: false },
            { key: 'name', label: '变更批次', sortable: true },
            { key: 'change_type', label: '变更类型', sortable: false, formatter: _changeTypeBadge },
            { key: 'description', label: '说明', sortable: false, formatter: _truncateDesc },
            { key: 'create_time', label: '创建时间', sortable: true, formatter: _formatTime },
            { key: 'create_user', label: '创建人', sortable: false },
        ],
        formFields: [
            { key: 'model_id', label: '模型 ID', type: 'text' },
            { key: 'model_name', label: '模型名称', type: 'text' },
            { key: 'name', label: '变更批次名称', type: 'text', required: true },
            { key: 'change_type', label: '变更类型', type: 'select', options: [{ v: '00', l: '新增' }, { v: '01', l: '修改' }, { v: '02', l: '删除' }], required: true },
            { key: 'description', label: '说明', type: 'textarea' },
        ],
        hooks: {
            onRowClick: function (r) { _showDetail('model-change-details', r.id, r.name || r.id); },
            onAfterSave: function () { $('#detailWrap').removeClass('open'); },
            onAfterDelete: function () { $('#detailWrap').removeClass('open'); },
        }
    });
});

/** 变更类型 → 颜色徽标 */
function _changeTypeBadge(v) {
    var m = { '00': '<span class="chg-badge chg-added">新增</span>', '01': '<span class="chg-badge chg-modified">修改</span>', '02': '<span class="chg-badge chg-removed">删除</span>' };
    return m[v] || v || '—';
}

/** 截断描述文本 */
function _truncateDesc(v) {
    return v ? escHtml(v.substring(0, 40) + (v.length > 40 ? '...' : '')) : '—';
}

/** 格式化时间 */
function _formatTime(v) { return (v || '').substring(0, 16); }

// ═══ 明细子表 ═══

/** 查询并渲染明细表 */
function _showDetail(detailTable, logId, title) {
    $.ajax({
        url: '/api/v1/alpine/' + detailTable + '?limit=200&offset=0&search=' + encodeURIComponent(logId) + '&search_keys=log_id&order_by=sort_order&order_dir=asc',
        method: 'GET',
        success: function (d) {
            var rows = (d.data && d.data.rows) || [];
            $('#detailTitle').text(title);
            $('#detailWrap').addClass('open');
            if (!rows.length) { $('#detailBody').html('<div style="text-align:center;padding:1.5rem;color:var(--text-dim)">暂无明细</div>'); return; }
            var h = '<table class="ul-detail-table"><thead><tr><th>字段名</th><th>旧值</th><th>新值</th><th>变更</th></tr></thead><tbody>';
            for (var i = 0; i < rows.length; i++) {
                var r = rows[i];
                h += '<tr><td class="col-k">' + escHtml(r.field_label || r.field_name || '') + '</td>'
                    + '<td class="col-old">' + escHtml(r.old_value || '(空)') + '</td>'
                    + '<td class="col-new">' + escHtml(r.new_value || '(空)') + '</td>'
                    + '<td>' + _changeKindBadge(r.change_kind) + '</td></tr>';
            }
            h += '</tbody></table>';
            $('#detailBody').html(h);
        },
        error: function () { $('#detailWrap').addClass('open'); $('#detailBody').html('<div style="text-align:center;padding:1.5rem;color:var(--text-dim)">暂无明细</div>'); }
    });
}

/** 变更类型徽标 */
function _changeKindBadge(kind) {
    if (kind === 'added')   return '<span class="chg-badge chg-added">新增</span>';
    if (kind === 'removed') return '<span class="chg-badge chg-removed">删除</span>';
    return '<span class="chg-badge chg-modified">修改</span>';
}
