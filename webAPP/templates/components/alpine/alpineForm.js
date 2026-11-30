/**
 * AlpineForm — jQuery + Alpine.js 通用表单组件（表结构自动推导 + 前端校验）
 * ========================================================================
 * 加载顺序：jQuery → Alpine.js → alpineForm.js
 * jQuery 负责 DOM / AJAX，Alpine.js 负责响应式绑定。
 *
 * ── 全自动（只传 table，连 fields 都不写）──
 * AlpineForm.mount('#overlay', { table: 'semantic-mappings' });
 * // → GET /_meta → 读表结构 → 自动生成字段 + NOT NULL→required 校验
 *
 * ── 半自动（传 table + fields）──
 * AlpineForm.mount('#overlay', {
 *   table: 'semantic-mappings',
 *   fields: [{ key:'name', label:'名称', type:'text', required:true }],
 * });
 *
 * ── 自定义（传 apiBase）──
 * AlpineForm.mount('#overlay', { apiBase: '/api/v1/custom', fields: [...] });
 */

var AlpineForm = (function () {
  'use strict';

  function mount(el, opts) {
    var $container = $(el);
    if (!$container.length) { console.error('[AlpineForm] 容器不存在:', el); return null; }
    return new FormInstance($container, opts);
  }

  // ═══ 列名模式 → 表单字段推导 ═══

  var _FIELD_PATTERNS = [
    { re: /^id$/,                       type: 'text',   hidden: true },
    { re: /_time$|^create_time$|^update_time$/, type: 'text', hidden: true },
    { re: /_flag$|^delete_flag$/,       type: 'text',   hidden: true },
    { re: /_user$/,                     type: 'text',   hidden: true },
    { re: /^is_system$/,                type: 'text',   hidden: true },
    { re: /_id$/,                       type: 'text',   hidden: true },  // FK 外键默认隐藏
    { re: /^snowflake_id$/,             type: 'text',   hidden: true },
    { re: /^description$|^desc$|_desc$|_content$|_msg$/, type: 'textarea', rows: 4 },
    { re: /^code$/,                     type: 'text',   required: true },
    { re: /^name$/,                     type: 'text',   required: true },
    { re: /^sort_order$|^order$/,       type: 'number' },
    { re: /^priority$|^level$/,         type: 'number', min: 0 },
    { re: /^cron_expression$/,          type: 'text',   placeholder: '0 3 * * *' },
  ];

  function _inferField(colMeta) {
    var key    = colMeta.key;
    var colType = (colMeta.type || '').toUpperCase();
    var f = { key: key, label: _keyToLabel(key), type: 'text' };
    if (/INT|NUM|REAL|FLOAT|DECIMAL/.test(colType)) { f.type = 'number'; }
    // 模式匹配覆盖
    for (var i = 0; i < _FIELD_PATTERNS.length; i++) {
      var p = _FIELD_PATTERNS[i];
      if (p.re.test(key)) {
        f.type        = p.type        || f.type;
        f.hidden      = p.hidden      !== undefined ? p.hidden      : f.hidden;
        f.required    = p.required    || f.required;
        f.placeholder = p.placeholder || f.placeholder;
        f.rows        = p.rows        || f.rows;
        f.min         = p.min         !== undefined ? p.min : f.min;
        break;
      }
    }
    // NOT NULL 且非 PK → required
    if (colMeta.required && colMeta.pk !== 1) { f.required = true; }
    return f;
  }

  function _keyToLabel(key) {
    var s = key.replace(/^ontol_/, '').replace(/^domain_/, '').replace(/^feature_/, '').replace(/^cope_/, '');
    s = s.replace(/_/g, ' ');
    s = s.replace(/\b\w/g, function (c) { return c.toUpperCase(); });
    return s;
  }

  // ═══ 实例 ═══

  function FormInstance($container, opts) {
    this.$container = $container;
    this.opts       = opts || {};
    this.table      = this.opts.table || '';
    this.apiBase    = this.table ? ('/api/v1/alpine/' + this.table) : (this.opts.apiBase || '');
    this._explicitFields = this.opts.fields || null;
    this._cachedMeta     = null;
    this._autoFields     = null;
    this._metaLoading    = null;
    this.title    = this.opts.title || { create: '新建', edit: '编辑' };
    this.onSaved  = this.opts.onSaved || null;
    this.hooks    = this.opts.hooks || {};
    this.mode     = 'create';
    this.editId   = null;
    this.uid      = 'af' + Math.random().toString(36).slice(2, 8);
    this.xDataName = '_afData_' + this.uid;
  }

  FormInstance.prototype._resolveFields = function () {
    if (this._explicitFields) return this._explicitFields;
    if (this._autoFields)     return this._autoFields;
    return [];
  };

  /**
   * 预加载表结构 — $.ajax GET /_meta
   * @returns {Promise<Array>}
   */
  FormInstance.prototype._loadMeta = function () {
    if (this._cachedMeta)  return $.Deferred().resolve(this._cachedMeta).promise();
    if (!this.table)       return $.Deferred().resolve([]).promise();
    if (this._metaLoading) return this._metaLoading;

    var self = this;
    this._metaLoading = $.getJSON(this.apiBase + '/_meta').then(function (json) {
      var cols   = (json.data || json).fields || [];
      var fields = $.map(cols, function (c) { return _inferField(c); });
      // hidden 排末尾
      fields.sort(function (a, b) { return (a.hidden ? 1 : 0) - (b.hidden ? 1 : 0); });
      self._cachedMeta  = fields;
      self._autoFields  = fields;
      self._metaLoading = null;
      return fields;
    }).fail(function () {
      console.error('[AlpineForm] 加载表结构失败');
      self._metaLoading = null;
      return [];
    });
    return this._metaLoading;
  };

  // ── 打开弹窗 ──

  /**
   * @param {string} [id]      编辑时传行 ID，不传=新建
   * @param {object} [prefill] 新建时的预填数据
   */
  FormInstance.prototype.open = function (id, prefill) {
    var self = this;
    this.mode   = id ? 'edit' : 'create';
    this.editId = id || null;

    var dfd = this._explicitFields ? $.Deferred().resolve(this._explicitFields) : this._loadMeta();
    dfd.then(function (rawFields) {
      // resolve select options（支持 function）
      var resolvedFields = $.map(rawFields, function (f) {
        var opts = f.options;
        if (typeof opts === 'function') opts = opts();
        if (!opts || !$.isArray(opts)) opts = [];
        // 标准格式兼容：{value,label} → {v,l}
        if (opts.length && opts[0].value !== undefined && opts[0].v === undefined) {
          opts = $.map(opts, function (o) { return { v: o.value, l: o.label }; });
        }
        return $.extend({}, f, { options: opts });
      });
      self._render(id, prefill, resolvedFields);
    });
  };

  // ── 渲染 ──

  FormInstance.prototype._render = function (id, prefill, resolvedFields) {
    var self = this;
    // visibleFields = 去掉 hidden
    var visibleFields = $.grep(resolvedFields, function (f) { return !f.hidden; });

    // Alpine x-data
    window[this.xDataName] = function () {
      var data = {
        open: true, title: id ? self.title.edit : self.title.create,
        fields: resolvedFields, visibleFields: visibleFields,
        errors: {}, submitting: false, touched: {},
      };
      $.each(resolvedFields, function (i, f) {
        data[f.key]      = f.default !== undefined ? f.default : '';
        data.errors[f.key]  = '';
        data.touched[f.key] = (self.mode === 'edit');
      });
      return $.extend(data, {
        close: function () { this.open = false; self._onClosed(); },
        validateField: function (key) {
          this.touched[key] = true;
          var field = _findField(resolvedFields, key);
          if (!field) return;
          this.errors[key] = _validateField(field, this[key], this) || '';
        },
        validateAll: function () {
          var valid = true;
          var _that = this;
          $.each(resolvedFields, function (i, f2) {
            _that.touched[f2.key] = true;
            var err = _validateField(f2, _that[f2.key], _that);
            _that.errors[f2.key] = err || '';
            if (err) valid = false;
          });
          return valid;
        },
        submit: function () {
          var _this = this;
          $.each(resolvedFields, function (j, f2) { _this.touched[f2.key] = true; });
          if (!this.validateAll()) return;
          this.submitting = true;
          var payload = {};
          var _ctx = this;
          $.each(resolvedFields, function (k, fk) {
            if (fk.type === 'hidden' || fk.always) {
              payload[fk.key] = _ctx[fk.key];
            } else if (_ctx[fk.key] !== '' && _ctx[fk.key] !== null && _ctx[fk.key] !== undefined) {
              payload[fk.key] = fk.type === 'number' ? parseFloat(_ctx[fk.key]) : _ctx[fk.key];
            }
          });
          payload._mode = self.mode;
          if (self.mode === 'edit' && self.editId) payload.id = self.editId;

          if (self.hooks.beforeSubmit) {
            var override = self.hooks.beforeSubmit(payload);
            if (override === false) { this.submitting = false; return; }
            if (override) payload = override;
          }

          $.ajax({
            url: self.apiBase, method: 'POST',
            contentType: 'application/json',
            data: JSON.stringify(payload),
          }).done(function (resp) {
            self._closeOverlay();
            if (self.hooks.afterSubmit) self.hooks.afterSubmit(resp);
            if (self.onSaved) self.onSaved(resp.data || resp);
          }).fail(function (xhr) {
            var msg = '提交失败';
            try { var e = $.parseJSON(xhr.responseText); msg = e.detail || msg; } catch (ex) {}
            alert(msg);
          }).always(function () {
            self._setAlpine('submitting', false);
          });
        },
      });
    };

    // ———————————————————————— jQuery 拼 HTML ————————————————————————
    var realIdxMap = {}; // key → resolvedFields index（用于 select options 引用）
    $.each(resolvedFields, function (ri, f) { realIdxMap[f.key] = ri; });

    var html = '';
    html += '<div class="af-overlay" x-data="' + this.xDataName + '()" x-show="open">';
    html += '<div class="af-modal" @click.stop="">';

    // header
    html += '<div class="af-modal-header">';
    html += '<span class="af-modal-title" x-text="title"></span>';
    html += '<button class="af-modal-close" @click="close()">✕</button>';
    html += '</div>';

    // body — 只渲染 visibleFields
    html += '<div class="af-body">';
    $.each(visibleFields, function (fi, f) {
      var realIdx = realIdxMap[f.key];
      var errBind   = '{error:touched[\'' + f.key + '\']&&errors[\'' + f.key + '\']}';
      var inputBind = '@input="validateField(\'' + f.key + '\')"';
      var changeBind = '@change="validateField(\'' + f.key + '\')"';

      html += '<div class="af-field"';
      if (f.visible) {
        html += ' x-show="visibleFields[' + fi + '].visible({';
        var first = true;
        $.each(resolvedFields, function (fk) {
          if (!first) html += ',';
          first = false;
          html += fk.key + ': ' + fk.key;
        });
        html += '})"';
      }
      html += '>';

      // label
      html += '<label class="af-label">' + escHtml(f.label || f.key);
      if (f.required || (f.rules && _hasRequiredRule(f.rules))) {
        html += '<span class="af-required">*</span>';
      }
      html += '</label>';

      // input
      if (f.type === 'select') {
        html += '<select class="af-select" :class="' + errBind + '" x-model="' + f.key + '" data-key="' + f.key + '" ' + changeBind + '>';
        html += '<option value="">-- 请选择 --</option></select>';
        // 用 jQuery 后续填充 options
        self._selectFields = self._selectFields || {};
        self._selectFields[f.key] = f.options || [];
      } else if (f.type === 'textarea') {
        html += '<textarea class="af-textarea" :class="' + errBind + '" x-model="' + f.key + '" rows="' + (f.rows || 3) + '" ' + inputBind + '></textarea>';
      } else if (f.type === 'number') {
        html += '<input type="number" class="af-input" :class="' + errBind + '" x-model.number="' + f.key + '" ' + inputBind + '>';
      } else if (f.type === 'hidden') {
        html += '<input type="hidden" x-model="' + f.key + '">';
      } else {
        html += '<input type="' + (f.type || 'text') + '" class="af-input" :class="' + errBind + '" x-model="' + f.key + '" placeholder="' + escHtml(f.placeholder || '') + '" ' + inputBind + '>';
      }

      html += '<div class="af-error-msg" :class="{show:touched[\'' + f.key + '\']&&errors[\'' + f.key + '\']}" x-text="errors[\'' + f.key + '\']"></div>';
      html += '</div>';
    });
    html += '</div>';

    // footer
    html += '<div class="af-footer">';
    html += '<button class="af-btn" @click="close()">取消</button>';
    html += '<button class="af-btn primary" :disabled="submitting" @click="submit()">';
    html += '<span x-show="!submitting">保存</span><span x-show="submitting">保存中...</span></button>';
    html += '</div>';
    html += '</div></div>';

    this.$container.html(html);
    // jQuery 填充 select options（Alpine 管数据绑定，jQuery 管 DOM）
    if (this._selectFields) {
      $.each(this._selectFields, function (key, opts) {
        var $sel = self.$container.find('[data-key="' + key + '"]');
        $.each(opts, function (oi, opt) {
          var v = opt.v !== undefined ? opt.v : opt.value;
          var l = opt.l !== undefined ? opt.l : opt.label;
          $sel.append('<option value="' + escHtml(String(v)) + '">' + escHtml(String(l)) + '</option>');
        });
      });
      this._selectFields = null;
    }
    if (window.Alpine) { window.Alpine.initTree(this.$container[0]); }

    // ── 编辑: $.ajax GET /{id} 回填 ──
    if (id) {
      if (this.hooks.beforeOpen) this.hooks.beforeOpen(id);
      $.getJSON(this.apiBase + '/' + encodeURIComponent(id)).done(function (json) {
        var row = json.data || json;
        self._setAlpineMulti(row);
        self._setAlpine('title', self.title.edit);
      }).fail(function () { alert('加载数据失败'); });
    } else if (prefill) {
      var self2 = this;
      setTimeout(function () { self2._setAlpineMulti(prefill); }, 50);
    }
  };

  // ── 关闭 ──

  FormInstance.prototype.close         = function () { this._closeOverlay(); };
  FormInstance.prototype._closeOverlay = function () { this.$container.empty(); };
  FormInstance.prototype._onClosed     = function () { if (this.hooks.onClose) this.hooks.onClose(); };

  // ── jQuery → Alpine 数据桥（用 Alpine.$data 公开 API）──

  FormInstance.prototype._getData = function () {
    // 获取 Alpine 组件实例数据
    var el = this.$container.find('.af-overlay')[0];
    return el && window.Alpine ? window.Alpine.$data(el) : null;
  };

  FormInstance.prototype._setAlpine = function (key, val) {
    var data = this._getData();
    if (data) data[key] = val;
  };
  FormInstance.prototype._setAlpineMulti = function (obj) {
    var data = this._getData();
    if (data) { for (var k in obj) { data[k] = obj[k]; } }
  };

  // ═══ 校验引擎 ═══

  function _findField(fields, key) {
    for (var i = 0; i < fields.length; i++) { if (fields[i].key === key) return fields[i]; }
    return null;
  }

  function _validateField(field, val, formData) {
    if (!field) return '';
    var rules = [];
    if (field.required) rules.push({ type: 'required', msg: (field.label || field.key) + ' 为必填' });
    if (field.min !== undefined && field.min !== null) rules.push({ type: 'min', value: field.min, msg: '最小值 ' + field.min });
    if (field.max !== undefined && field.max !== null) rules.push({ type: 'max', value: field.max, msg: '最大值 ' + field.max });
    if (field.rules) rules = rules.concat(field.rules);
    for (var ri = 0; ri < rules.length; ri++) {
      var err = _applyRule(rules[ri], val, formData);
      if (err) return err;
    }
    if (typeof field.validate === 'function') {
      var customErr = field.validate(val, formData);
      if (customErr) return customErr;
    }
    return '';
  }

  function _applyRule(rule, val, formData) {
    var s = val === null || val === undefined ? '' : String(val).trim();
    switch (rule.type) {
      case 'required':   if (!s)                                return rule.msg || '此项为必填';
      case 'minLength':  if (s && s.length < rule.value)        return rule.msg || ('至少 ' + rule.value + ' 个字符');
      case 'maxLength':  if (s && s.length > rule.value)        return rule.msg || ('最多 ' + rule.value + ' 个字符');
      case 'min':        if (s && parseFloat(s) < rule.value)   return rule.msg || ('最小值 ' + rule.value);
      case 'max':        if (s && parseFloat(s) > rule.value)   return rule.msg || ('最大值 ' + rule.value);
      case 'pattern':    if (s && !rule.value.test(s))          return rule.msg || '格式不正确';
      case 'custom':     if (typeof rule.fn === 'function')     return rule.fn(val, formData) || '';
    }
    return '';
  }

  function _hasRequiredRule(rules) {
    if (!rules || !rules.length) return false;
    for (var i = 0; i < rules.length; i++) { if (rules[i].type === 'required') return true; }
    return false;
  }

  function escHtml(s) { return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }

  return { mount: mount };
})();
