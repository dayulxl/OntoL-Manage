/**
 * AlpineGrid — jQuery + Alpine.js 通用列表组件
 * =============================================
 * 加载顺序：jQuery → Alpine.js → alpineGrid.js
 * jQuery 负责 DOM / AJAX，Alpine.js 负责响应式绑定。
 *
 * ── 全自动（只传 table + columns）──
 * AlpineGrid.mount('#container', {
 *   table: 'semantic-mappings',
 *   columns: [{ key:'name', label:'名称', sortable:true }],
 * });
 * // → 自动生成 ＋新建 / ✏编辑 / 🗑删除 → 全走后端 /api/v1/alpine/{table}
 *
 * ── 自定义（传 apiBase）──
 * AlpineGrid.mount('#container', {
 *   apiBase: '/api/v1/custom',
 *   columns: [...],
 *   actions: [{ label:'✏', onClick: (row) => ... }],
 * });
 */

var AlpineGrid = (function () {
  'use strict';

  function mount(el, opts) {
    var $container = $(el);
    if (!$container.length) { console.error('[AlpineGrid] 容器不存在:', el); return null; }
    var inst = new GridInstance($container, opts);
    inst._init();
    return inst;
  }

  // ═══ 实例 ═══

  function GridInstance($container, opts) {
    this.$container = $container;
    this.opts = opts || {};

    // 双模式：table → /api/v1/alpine/{table}；apiBase → 直接用
    this.table = this.opts.table || '';
    this.apiBase = this.table ? ('/api/v1/alpine/' + this.table) : (this.opts.apiBase || '');

    // 列定义
    this.columns = this.opts.columns || [];
    this.pagination = $.extend({ pageSize: 20 }, this.opts.pagination);

    // 搜索
    if (this.opts.search === false || this.opts.search === null) {
      this.search = null;
    } else {
      this.search = $.extend({ placeholder: '搜索...', keys: [] }, (this.opts.search || {}));
    }

    // 操作按钮
    if (this.opts.actions === false) {
      this.actions = [];
    } else if (this.opts.actions && this.opts.actions.length) {
      this.actions = this.opts.actions;
    } else if (this.table) {
      this.actions = [
        { label: '✏', class: '',  builtin: 'edit'   },
        { label: '🗑', class: 'danger', builtin: 'delete' },
      ];
    } else {
      this.actions = [];
    }

    // 工具栏按钮
    if (this.opts.toolbarButtons === false) {
      this.toolbarButtons = [];
    } else if (this.opts.toolbarButtons && this.opts.toolbarButtons.length) {
      this.toolbarButtons = this.opts.toolbarButtons;
    } else if (this.table) {
      this.toolbarButtons = [{ label: '＋ 新建', class: 'accent', builtin: 'create' }];
    } else {
      this.toolbarButtons = [];
    }

    // 表单
    this.formFields = this.opts.formFields || [];
    this.formTitle = this.opts.formTitle || null;
    this.formId = null;

    // 钩子
    this.hooks = this.opts.hooks || {};
    this.emptyTemplate = this.opts.emptyTemplate || null;

    // 运行时
    this.rows = [];
    this.total = 0;
    this.page = 0;
    this.pageSize = this.pagination.pageSize;
    this.orderBy = '';
    this.orderDir = 'asc';
    this.keyword = '';
    this.loading = false;
    this.uid = 'ag' + Math.random().toString(36).slice(2, 8);
    this.xDataName = '_agData_' + this.uid;

    this._ensureForm();
  }

  // ── 关联表单 ──

  GridInstance.prototype._ensureForm = function () {
    if (!this.table) return;
    var self = this;
    var $overlay = $('#alpine-form-overlay');
    if (!$overlay.length) {
      $overlay = $('<div id="alpine-form-overlay"></div>');
      $('body').append($overlay);
    }
    if ($overlay[0]._alpineForm && $overlay[0]._alpineForm.table === this.table) {
      this.formId = $overlay[0]._alpineForm;
      return;
    }
    this.formId = AlpineForm.mount('#alpine-form-overlay', {
      table: this.table,
      fields: this.formFields,
      title: this.formTitle || {},
      onSaved: function (d) { self.refresh(); if (self.hooks.onAfterSave) self.hooks.onAfterSave(d); },
    });
    this.formId.grid = this;
  };

  // ── 初始化 ──

  GridInstance.prototype._init = function () {
    this._render();
    this.fetch();
  };

  // ── 渲染骨架 ──

  GridInstance.prototype._render = function () {
    var self = this;

    // 构建 Alpine x-data
    window[this.xDataName] = function () {
      return {
        rows: [], total: 0, page: 0, pageSize: self.pageSize,
        keyword: '', orderBy: '', orderDir: 'asc', loading: false,
        actions: self.actions, columns: self.columns,
        toolbarButtons: self.toolbarButtons,
        hasSearch: self.search && self.search.keys && self.search.keys.length > 0,
        get totalPages() { return Math.ceil(this.total / this.pageSize) || 0; },
        get pageStart()  { return this.total === 0 ? 0 : this.page * this.pageSize + 1; },
        get pageEnd()    { return Math.min((this.page + 1) * this.pageSize, this.total); },
        get pages() {
          var tp = this.totalPages, p = this.page, arr = [];
          if (tp <= 7) { for (var i = 0; i < tp; i++) arr.push(i); return arr; }
          arr.push(0); if (p > 2) arr.push(-1);
          for (var i = Math.max(1, p - 1); i <= Math.min(tp - 2, p + 1); i++) arr.push(i);
          if (p < tp - 3) arr.push(-1); arr.push(tp - 1); return arr;
        },
        sort: function (col) {
          if (!col.sortable) return;
          if (this.orderBy === col.key) { this.orderDir = this.orderDir === 'asc' ? 'desc' : 'asc'; }
          else { this.orderBy = col.key; this.orderDir = 'asc'; }
          self._doFetch();
        },
        doSearch:  function () { clearTimeout(self._searchTimer); self._searchTimer = setTimeout(function () { self.page = 0; self._doFetch(); }, 400); },
        goPage:    function (p) { if (p >= 0 && p < this.totalPages) { self.page = p; self._doFetch(); } },
        doAction:  function (action, row, ev) {
          ev.stopPropagation();
          if (action.builtin) { self._handleBuiltin(action.builtin, row); }
          else if (action.onClick) { action.onClick(row); }
        },
        rowClick:  function (row) { if (self.hooks.onRowClick) self.hooks.onRowClick(row); },
        toolbarClick: function (btn) {
          if (btn.builtin === 'create') { self._handleBuiltin('create'); }
          else if (btn.onClick) { btn.onClick(); }
        },
      };
    };

    // ————————————————————————
    // 用 jQuery 拼接 HTML 字符串
    // ————————————————————————
    var html = '';
    html += '<div class="ag-wrap" x-data="' + this.xDataName + '()" x-cloak>';

    // 工具栏
    html += '<div class="ag-toolbar">';
    if (this.search && this.search.keys && this.search.keys.length) {
      html += '<input type="text" class="ag-search" x-model="keyword" placeholder="' + escHtml(this.search.placeholder) + '" @keyup.enter="doSearch()" @input="doSearch()">';
    }
    $.each(this.toolbarButtons, function (bi, btn) {
      html += '<button class="ag-btn ' + escHtml(btn.class || '') + '" @click="toolbarClick(toolbarButtons[' + bi + '])">' + btn.label + '</button>';
    });
    html += '<span class="ag-counter" x-text="\'共 \' + total + \' 条\'"></span>';
    html += '</div>';

    // 表格
    html += '<div style="overflow-x:auto;"><table class="ag-table"><thead><tr>';
    $.each(this.columns, function (ci, col) {
      var sortCls = col.sortable ? ' sortable' : '';
      html += '<th class="ag-th' + sortCls + '" style="' + (col.width ? 'width:' + col.width + ';' : '') + '" @click="sort(columns[' + ci + '])">';
      html += escHtml(col.label || col.key);
      if (col.sortable) {
        html += '<span class="ag-sort-arrow" :class="{active:orderBy===\'' + col.key + '\'}" x-text="orderBy===\'' + col.key + '\' ? (orderDir===\'asc\'?\'▲\':\'▼\') : \'⇅\'"></span>';
      }
      html += '</th>';
    });
    if (this.actions.length) {
      html += '<th class="ag-th" style="width:' + (this.actions.length * 44 + 12) + 'px;">操作</th>';
    }
    html += '</tr></thead><tbody>';

    // 空状态
    html += '<template x-if="rows.length === 0 && !loading">';
    if (this.emptyTemplate) {
      html += '<tr><td colspan="' + (this.columns.length + (this.actions.length ? 1 : 0)) + '">' + this.emptyTemplate() + '</td></tr>';
    } else {
      html += '<tr><td colspan="' + (this.columns.length + (this.actions.length ? 1 : 0)) + '"><div class="ag-empty"><div class="ag-empty-ico">📋</div><div>暂无数据</div></div></td></tr>';
    }
    html += '</template>';

    // 加载中
    html += '<template x-if="loading">';
    html += '<tr><td colspan="' + (this.columns.length + (this.actions.length ? 1 : 0)) + '" style="text-align:center;padding:1.5rem;color:var(--text-dim);">⏳ 加载中...</td></tr>';
    html += '</template>';

    // 数据行
    html += '<template x-for="(row, ri) in rows" :key="ri"><tr class="ag-tr" @click="rowClick(row)">';
    $.each(this.columns, function (cj, col2) {
      if (col2.formatter) {
        html += '<td class="ag-td" x-html="columns[' + cj + '].formatter(row.' + col2.key + ', row)"></td>';
      } else {
        html += '<td class="ag-td" x-text="row.' + col2.key + '"></td>';
      }
    });
    if (this.actions.length) {
      html += '<td class="ag-td" style="white-space:nowrap;">';
      $.each(this.actions, function (ai, act) {
        html += '<button class="ag-row-btn ' + escHtml(act.class || '') + '" @click.stop="doAction(actions[' + ai + '], row, $event)">' + act.label + '</button> ';
      });
      html += '</td>';
    }
    html += '</tr></template></tbody></table></div>';

    // 分页
    html += '<div class="ag-footer" x-show="totalPages > 1">';
    html += '<button class="ag-page-btn" :disabled="page===0" @click="goPage(0)">«</button>';
    html += '<button class="ag-page-btn" :disabled="page===0" @click="goPage(page-1)">‹</button>';
    html += '<template x-for="(p, pi) in pages" :key="pi">';
    html += '<span x-show="p === -1" class="ag-page-info">…</span>';
    html += '<button x-show="p !== -1" class="ag-page-btn" :class="{active:p===page}" @click="goPage(p)" x-text="p+1"></button>';
    html += '</template>';
    html += '<button class="ag-page-btn" :disabled="page >= totalPages-1" @click="goPage(page+1)">›</button>';
    html += '<button class="ag-page-btn" :disabled="page >= totalPages-1" @click="goPage(totalPages-1)">»</button>';
    html += '<span class="ag-page-info" x-text="pageStart+\'-\'+pageEnd+\' / \'+total"></span>';
    html += '</div>';

    html += '</div>'; // x-data

    // jQuery 写入 DOM
    this.$container.html(html);
    if (window.Alpine) { window.Alpine.initTree(this.$container[0]); }
  };

  // ── 内置操作 ──

  GridInstance.prototype._handleBuiltin = function (action, row) {
    var form = this.formId;
    if (!form) { console.warn('[AlpineGrid] 未绑定 AlpineForm'); return; }
    if (action === 'create') { form.open(); }
    else if (action === 'edit') { form.open(row.id); }
    else if (action === 'delete') {
      var name = row.name || row.code || row.id;
      if (!confirm('确定删除 "' + name + '" 吗？')) return;
      var self2 = this;
      $.ajax({
        url: this.apiBase, method: 'POST',
        contentType: 'application/json',
        data: JSON.stringify({ id: row.id, _mode: 'delete' }),
      }).done(function (d) {
        if (self2.hooks.onAfterDelete) self2.hooks.onAfterDelete(d);
        self2.refresh();
      }).fail(function () { alert('删除失败'); });
    }
  };

  // ── jQuery AJAX 拉取数据 ──

  GridInstance.prototype._doFetch = function () {
    var self = this;
    this.loading = true;
    this._setAlpine('loading', true);

    var params = {};
    params.page      = this.page;
    params.page_size = this.pageSize;
    if (this.keyword && this.search && this.search.keys) {
      params.search      = this.keyword;
      params.search_keys = this.search.keys.join(',');
    }
    if (this.orderBy) { params.order_by = this.orderBy; params.order_dir = this.orderDir; }

    var url = this.apiBase;
    if (this.hooks.beforeFetch) { url = this.hooks.beforeFetch(url, params) || url; }

    $.getJSON(url, params).done(function (json) {
      var data = json.data || json;
      var rows = data.rows || [];
      if (self.hooks.afterFetch) rows = self.hooks.afterFetch(rows) || rows;
      self.rows = rows;
      self.total = data.total || 0;
      self.page = data.page || 0;
      self.loading = false;
      self._setAlpineMulti({ rows: rows, total: self.total, page: self.page, loading: false });
    }).fail(function (xhr, status, err) {
      console.error('[AlpineGrid] 加载失败:', err);
      self.loading = false;
      self._setAlpine('loading', false);
    });
  };

  // ── jQuery → Alpine 数据桥（用 Alpine.$data 公开 API）──

  GridInstance.prototype._getData = function () {
    var el = this.$container.find('[x-data]')[0];
    return el && window.Alpine ? window.Alpine.$data(el) : null;
  };

  GridInstance.prototype._setAlpine = function (key, val) {
    var data = this._getData();
    if (data) data[key] = val;
  };

  GridInstance.prototype._setAlpineMulti = function (obj) {
    var data = this._getData();
    if (data) { for (var k in obj) { data[k] = obj[k]; } }
  };

  // ── 公共方法 ──

  GridInstance.prototype.refresh = function () { this._doFetch(); };
  GridInstance.prototype.fetch   = function () { this.page = 0; this.keyword = ''; this._doFetch(); };
  GridInstance.prototype.destroy = function () { this.$container.empty(); };

  // ═══ 工具 ═══

  function escHtml(s) {
    return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  return { mount: mount };
})();
