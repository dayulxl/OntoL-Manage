/**
 * FormModal — 通用表单弹窗（jQuery + JSON 驱动）
 * ================================================
 *
 * 参考市面上通用 Form Builder 模式设计，JSON 声明式配置，
 * 内置校验引擎，适配项目 CSS 变量体系。
 *
 * ## 调用方式（两种）
 *
 *   // ① 简单模式：传 url，组件内部 AJAX
 *   FormModal.open({
 *       title: '新增数据源',
 *       url: '/api/v1/datamanage/datasources',    // POST 新增 / PUT 编辑
 *       method: 'POST',                           // 默认 POST，编辑模式自动改 PUT
 *       fields: [ ... ],
 *       rules: { ... },
 *       onSuccess: function(resp, data, isEdit) { ... },
 *       onError: function(xhr, data, isEdit) { ... }
 *   });
 *
 *   // ② 自定义模式：传 onSubmit，自行处理
 *   FormModal.open({
 *       title: '新增数据源',
 *       fields: [ ... ],
 *       rules: { ... },
 *       onSubmit: function(data, isEdit) { return $.ajax({...}); }
 *   });
 *
 * ## 参数速查
 *
 *   title     {string}   弹窗标题
 *   url       {string}   提交地址（与 onSubmit 二选一）
 *   method    {string}   请求方法，默认 POST（编辑自动改 PUT url/id）
 *   fields    {Array}    字段定义
 *   rules     {Object}   校验规则
 *   data      {Object}   预填数据（有 id → 编辑模式）
 *   width     {number}   弹窗宽度，默认 520
 *   onSubmit  {Function} 自定义提交 function(data, isEdit)
 *   onSuccess {Function} url 模式成功回调 function(resp, data, isEdit)
 *   onError   {Function} url 模式失败回调 function(xhr, data, isEdit)
 *   onClose   {Function} 关闭回调
 *
 *   FormModal.open({
 *       title: '新增数据源',
 *       fields: [
 *           { key: 'name', label: '名称', required: true },
 *           { key: 'url',  label: '连接地址', type: 'text', placeholder: 'bolt://...' },
 *           { key: 'type', label: '类型', type: 'select', options: [
 *               { value: 'sqlite', label: 'SQLite' },
 *               { value: 'mysql',  label: 'MySQL' }
 *           ]},
 *           { key: 'desc', label: '描述', type: 'textarea' }
 *       ],
 *       rules: {
 *           name: { required: true, minlength: 2, maxlength: 50, message: '名称 2~50 字' },
 *           url:  { pattern: /^(bolt|https?|jdbc)/, message: '须以 bolt/http/jdbc 开头' }
 *       },
 *       data: { name: '', url: '', type: 'sqlite', desc: '' },
 *       onSubmit: function(data) { $.ajax({...}); }
 *   });
 *
 * ## fields 字段类型
 *
 *   text     — 单行输入框（默认）
 *   textarea — 多行文本
 *   select   — 下拉框，需配 options: [{value, label}]
 *   password — 密码框
 *   number   — 数字输入
 *   switch   — 开关按钮
 *   readonly — 只读文字展示
 *   hidden   — 隐藏域
 *
 * ## rules 校验规则
 *
 *   required  — 必填
 *   minlength — 最小长度
 *   maxlength — 最大长度
 *   min       — 最小值（number）
 *   max       — 最大值（number）
 *   pattern   — 正则
 *   message   — 自定义错误文案
 *   validate  — 自定义校验函数 function(val, data) → 返回错误字符串或 true
 *
 * ## 行为规范（按项目标准）
 *
 *   - 不点击蒙层关闭，只通过"取消"/"关闭"按钮或 Escape 键
 *   - 提交时按钮显示 loading 态，防重复提交
 *   - 校验失败自动聚焦第一个错误字段
 *   - 弹窗打开时自动聚焦第一个可输入字段
 */

;(function($, window, undefined) {
'use strict';

var OVERLAY_ID = 'fmOverlay';
var DURATION   = 200;  // CSS transition 时长
var _opts      = null;  // 当前配置快照
var _submitting = false;

// ═══════════════════════════════════════════════════════════
// 模板引擎（轻量，零依赖）
// ═══════════════════════════════════════════════════════════

var FIELD_RENDERERS = {

    text: function(f, val) {
        return '<input type="text" id="fm_' + f.key + '" value="' + esc(val) + '"'
            + _attr(f, 'placeholder') + _attr(f, 'maxlength') + _attr(f, 'readonly') + ' />';
    },

    password: function(f, val) {
        return '<input type="password" id="fm_' + f.key + '" value="' + esc(val) + '"'
            + _attr(f, 'placeholder') + _attr(f, 'maxlength') + ' />';
    },

    number: function(f, val) {
        return '<input type="number" id="fm_' + f.key + '" value="' + esc(val) + '"'
            + _attr(f, 'placeholder') + (f.min != null ? ' min="' + f.min + '"' : '')
            + (f.max != null ? ' max="' + f.max + '"' : '')
            + (f.step != null ? ' step="' + f.step + '"' : '') + ' />';
    },

    textarea: function(f, val) {
        return '<textarea id="fm_' + f.key + '" rows="' + (f.rows || 3) + '"'
            + _attr(f, 'placeholder') + _attr(f, 'maxlength') + '>' + esc(val) + '</textarea>';
    },

    select: function(f, val) {
        var opts = f.options || [];
        var html = '<select id="fm_' + f.key + '">';
        for (var i = 0; i < opts.length; i++) {
            var o = opts[i];
            var sel = (val === o.value || val === o.label) ? ' selected' : '';
            html += '<option value="' + esc(o.value) + '"' + sel + '>' + esc(o.label || o.value) + '</option>';
        }
        html += '</select>';
        return html;
    },

    switch: function(f, val) {
        var on = (val === true || val === 'true' || val === 1 || val === '1');
        return '<label class="fm-switch">'
            + '<input type="checkbox" id="fm_' + f.key + '"' + (on ? ' checked' : '') + ' />'
            + '<span class="fm-switch-track"></span>'
            + '</label>';
    },

    readonly: function(f, val) {
        return '<div class="fm-readonly" id="fm_' + f.key + '">' + esc(val || f.value || '—') + '</div>';
    },

    hidden: function(f, val) {
        return '<input type="hidden" id="fm_' + f.key + '" value="' + esc(val) + '" />';
    }
};

// ═══════════════════════════════════════════════════════════
// 校验引擎
// ═══════════════════════════════════════════════════════════

function validate(fields, rules) {
    var ok = true;
    var firstErr = null;

    for (var i = 0; i < fields.length; i++) {
        var f  = fields[i];
        var $el = $('#fm_' + f.key);
        var $err = $('#fmE_' + f.key);
        if (!$el.length || f.type === 'hidden' || f.type === 'readonly') continue;

        var val  = '';
        if (f.type === 'switch') {
            val = $el.is(':checked');
        } else {
            val = ($el.val() || '').trim();
        }

        var rule = (rules && rules[f.key]) || {};
        var msg  = '';

        // ① required
        var isReq = rule.required !== undefined ? rule.required : !!f.required;
        if (isReq) {
            if (f.type === 'switch' ? !val : !val) {
                msg = rule.message || (f.label || f.key) + ' 不能为空';
            }
        }

        // ② minlength / maxlength
        if (!msg && val && rule.minlength && val.length < rule.minlength) {
            msg = rule.message || '最少 ' + rule.minlength + ' 个字符';
        }
        if (!msg && val && rule.maxlength && val.length > rule.maxlength) {
            msg = rule.message || '最多 ' + rule.maxlength + ' 个字符';
        }

        // ③ min / max (number)
        if (!msg && val && f.type === 'number' && rule.min != null && +val < +rule.min) {
            msg = rule.message || '不能小于 ' + rule.min;
        }
        if (!msg && val && f.type === 'number' && rule.max != null && +val > +rule.max) {
            msg = rule.message || '不能大于 ' + rule.max;
        }

        // ④ pattern
        if (!msg && val && rule.pattern && !rule.pattern.test(val)) {
            msg = rule.message || '格式不正确';
        }

        // ⑤ 自定义
        if (!msg && typeof rule.validate === 'function') {
            var data = collect(fields, true);  // include switch as bool
            var result = rule.validate(val, data);
            if (result !== true) msg = result || '校验不通过';
        }

        if (msg) {
            $err.text(msg).addClass('show');
            ok = false;
            if (!firstErr && f.type !== 'switch') firstErr = $el;
        } else {
            $err.text('').removeClass('show');
        }
    }

    // 聚焦第一个错误字段
    if (firstErr) setTimeout(function() { firstErr.focus(); }, 50);
    return ok;
}

// ═══════════════════════════════════════════════════════════
// 数据收集
// ═══════════════════════════════════════════════════════════

function collect(fields, switchAsBool) {
    var data = {};
    for (var i = 0; i < fields.length; i++) {
        var f = fields[i];
        var $el = $('#fm_' + f.key);
        if (!$el.length) { data[f.key] = f.value || ''; continue; }
        if (f.type === 'switch') {
            data[f.key] = switchAsBool ? $el.is(':checked') : ($el.is(':checked') ? '1' : '0');
        } else if (f.type === 'readonly') {
            data[f.key] = (f.value != null ? f.value : $el.text().trim());
        } else {
            data[f.key] = ($el.val() || '').trim();
        }
    }
    return data;
}

// ═══════════════════════════════════════════════════════════
// 构建 DOM
// ═══════════════════════════════════════════════════════════

function build(conf) {
    var fs    = conf.fields || [];
    var data  = conf.data  || {};
    var rules = conf.rules || {};
    var w     = (conf.width || 520) + 'px';

    // 是否为编辑模式（data 有 id 或显式设置）
    var isEdit = !!(data && (data.id || data._edit || conf._edit));

    var h = '<div class="fm-box" style="max-width:' + w + '">'
        + '<h3>' + esc(conf.title || '表单') + '</h3>';

    for (var i = 0; i < fs.length; i++) {
        var f    = fs[i];
        var val  = (data[f.key] !== undefined && data[f.key] !== null) ? data[f.key] : (f.value !== undefined ? f.value : '');
        var req  = f.required ? '<span class="fm-required">*</span> ' : '';
        var hint = (rules[f.key] && rules[f.key].message) ? '<span class="fm-rule">(' + esc(rules[f.key].message) + ')</span>' : '';

        // label
        if (f.type !== 'hidden') {
            h += '<label>' + req + esc(f.label || f.key) + hint + '</label>';
        }

        // render
        var renderer = FIELD_RENDERERS[f.type || 'text'] || FIELD_RENDERERS.text;
        h += renderer(f, val);

        // error slot
        if (f.type !== 'hidden') {
            h += '<div class="fm-err" id="fmE_' + f.key + '"></div>';
        }
    }

    h += '<div class="fm-acts">'
        + '<button class="btn fm-btn-cancel">取消</button>'
        + '<button class="btn btn-pri fm-btn-save">' + (isEdit ? '更新' : '保存') + '</button>'
        + '</div></div>';

    return h;
}

// ═══════════════════════════════════════════════════════════
// 弹窗生命周期
// ═══════════════════════════════════════════════════════════

function open(conf) {
    conf = conf || {};
    _opts = conf;
    _submitting = false;

    var isEdit = !!(conf.data && (conf.data.id || conf.data._edit || conf._edit));

    // 创建 / 更新 overlay
    var $overlay = $('#' + OVERLAY_ID);
    if (!$overlay.length) {
        $overlay = $('<div class="fm-overlay" id="' + OVERLAY_ID + '"></div>');
        $('body').append($overlay);
    }
    $overlay.html(build(conf)).addClass('on');

    // 保存按钮
    $overlay.find('.fm-btn-save').on('click', function() {
        if (_submitting) return;
        if (!validate(conf.fields || [], conf.rules || {})) return;

        var data = collect(conf.fields || [], false);
        _submitting = true;
        var $btn = $(this).addClass('fm-loading').text(isEdit ? '更新中...' : '保存中...').prop('disabled', true);

        function done()  { _submitting = false; close(); }
        function fail() { _submitting = false; $btn.removeClass('fm-loading').text(isEdit ? '更新' : '保存').prop('disabled', false); }

        // 方式 1：url + method（组件内部 AJAX）
        if (conf.url) {
            var method = (conf.method || 'POST').toUpperCase();
            var url = conf.url;
            // 编辑模式：PUT url/id
            if (isEdit && (method === 'POST' || method === 'PUT')) {
                var id = (conf.data && conf.data.id) ? conf.data.id : data.id;
                url = conf.url + (conf.url.endsWith('/') ? '' : '/') + encodeURIComponent(id);
                method = 'PUT';
            }
            var ajaxOpts = {
                url: url,
                method: method,
                headers: { 'Content-Type': 'application/json' },
                data: JSON.stringify(data),
                success: function(resp) { if (typeof conf.onSuccess === 'function') conf.onSuccess(resp, data, isEdit); done(); },
                error: function(xhr) {
                    if (typeof conf.onError === 'function') conf.onError(xhr, data, isEdit);
                    fail();
                }
            };
            $.ajax(ajaxOpts);
            return;
        }

        // 方式 2：onSubmit 自定义回调
        if (typeof conf.onSubmit !== 'function') { done(); return; }
        var ret = conf.onSubmit(data, isEdit);
        if (ret === false) { fail(); return; }
        if (ret && typeof ret.then === 'function') {
            ret.then(function(v) { if (v !== false) done(); else fail(); }).catch(fail);
        } else {
            done();
        }
    });

    // 取消按钮
    $overlay.find('.fm-btn-cancel').on('click', close);

    // Escape 键关闭
    $(document).off('keydown.fmClose').on('keydown.fmClose', function(e) {
        if (e.key === 'Escape') close();
    });

    // 自动聚焦第一个可输入字段
    setTimeout(function() {
        var $first = $overlay.find('input[type="text"]:visible, input[type="number"]:visible, input[type="password"]:visible, textarea:visible, select:visible').first();
        if ($first.length) $first.focus();
    }, 100);
}

function close() {
    $('#' + OVERLAY_ID).removeClass('on');
    $(document).off('keydown.fmClose');
    if (_opts && typeof _opts.onClose === 'function') {
        _opts.onClose();
    }
    _opts = null;
    _submitting = false;
}

// ═══════════════════════════════════════════════════════════
// 工具
// ═══════════════════════════════════════════════════════════

function esc(s) {
    s = '' + (s == null ? '' : s);
    return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

function _attr(f, name) {
    var v = f[name];
    if (v == null || v === '') return '';
    return ' ' + name + '="' + esc(v) + '"';
}

// ═══════════════════════════════════════════════════════════
// 暴露 API
// ═══════════════════════════════════════════════════════════

window.FormModal = {
    open: open,
    close: close
};

})(jQuery, window);
