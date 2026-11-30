/**
 * OntoL RBAC 体系通用 JS 接口
 * ==============================
 * 覆盖系统管理全部功能模块，命名空间 `Sys`。
 * 引用方式: <script src="/static/sys/sys.js"></script>
 * 配合后端 REST API:  /api/v1/sys/...
 *
 * 模块:
 *   Sys.Auth   — 登录/登出/会话/密码
 *   Sys.Menu   — 菜单拉取 & 渲染
 *   Sys.User   — 用户 CRUD + 分配角色/组织、重置密码
 *   Sys.Role   — 角色 CRUD + 分配权限/菜单/场景
 *   Sys.Dept   — 组织/部门 CRUD (树形)
 *   Sys.Perm   — 权限节点 CRUD
 *   Sys.Log    — 操作日志 / 登录日志 查询
 *   Sys.Util   — 通用工具 (escHtml / apiGet / toast …)
 */

(function (global) {
  'use strict';

  // ═══════════════════════════════════════════════════════════════════
  // 基础配置
  // ═══════════════════════════════════════════════════════════════════
  var BASE = '/api/v1/sys';

  // ═══════════════════════════════════════════════════════════════════
  // 通用工具 Util
  // ═══════════════════════════════════════════════════════════════════
  var Util = {
    escHtml: function (s) {
      return String(s || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
    },
    jsStr: function (s) {
      return JSON.stringify(String(s || ''));
    },
    now: function () {
      var d = new Date();
      return ('0' + d.getHours()).slice(-2) + ':' +
        ('0' + d.getMinutes()).slice(-2) + ':' +
        ('0' + d.getSeconds()).slice(-2);
    },
    /** 通用 GET */
    apiGet: function (url) {
      return fetch(url)
        .then(function (r) {
          if (!r.ok) return r.json().then(function (e) { throw new Error(e.detail || r.statusText); });
          return r.json();
        });
    },
    /** 通用 POST */
    apiPost: function (url, body) {
      return fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      }).then(function (r) {
        if (!r.ok) return r.json().then(function (e) { throw new Error(e.detail || r.statusText); });
        return r.json();
      });
    },
    /** 通用 PUT */
    apiPut: function (url, body) {
      return fetch(url, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      }).then(function (r) {
        if (!r.ok) return r.json().then(function (e) { throw new Error(e.detail || r.statusText); });
        return r.json();
      });
    },
    /** 通用 DELETE (软删) */
    apiDel: function (url) {
      return fetch(url, { method: 'DELETE' })
        .then(function (r) {
          if (!r.ok) return r.json().then(function (e) { throw new Error(e.detail || r.statusText); });
          return r.json();
        });
    },
    /** 轻量 toast 通知 */
    toast: function (msg, level) {
      var t = document.createElement('div');
      t.className = 'sys-toast sys-toast-' + (level || 'info');
      t.textContent = msg;
      t.style.cssText = 'position:fixed;top:16px;right:16px;padding:10px 18px;border-radius:6px;color:#fff;z-index:99999;max-width:380px;font-size:0.9rem;animation:sysFadeIn .3s;';
      if (level === 'error') t.style.background = '#ef4444';
      else if (level === 'success') t.style.background = '#22c55e';
      else if (level === 'warn') t.style.background = '#f59e0b';
      else t.style.background = '#3b82f6';
      document.body.appendChild(t);
      setTimeout(function () { t.remove(); }, 3000);
    },
    /** 格式时间 */
    fmtTime: function (t) {
      if (!t) return '';
      var d = new Date(t);
      if (isNaN(d.getTime())) return String(t).substring(0, 19);
      return d.getFullYear() + '-' +
        ('0' + (d.getMonth() + 1)).slice(-2) + '-' +
        ('0' + d.getDate()).slice(-2) + ' ' +
        ('0' + d.getHours()).slice(-2) + ':' +
        ('0' + d.getMinutes()).slice(-2);
    },
  };

  // ═══════════════════════════════════════════════════════════════════
  // 认证 Auth
  // ═══════════════════════════════════════════════════════════════════
  // Auth 全部委托给 window._ontol（base.html 统一入口），自身只管登录/登出/改密
  var Auth = {
    _key: 'ontol_session',
    /** 登录 */
    login: function (username, password) {
      return Util.apiPost(BASE + '/auth/login', { username: username, password: password })
        .then(function (data) {
          var session = { token: data.token || '', user: data.user || {} };
          localStorage.setItem(Auth._key, JSON.stringify(session));
          return data;
        });
    },
    /** 登出 */
    logout: function () {
      localStorage.removeItem(Auth._key);
      window.location.href = '/login';
    },
    /** 获取 token — 委托 window._ontol */
    getToken: function () {
      return (window._ontol && window._ontol.getToken) ? window._ontol.getToken() : '';
    },
    /** 获取当前用户信息 — 委托 window._ontol */
    currentUser: function () {
      return (window._ontol && window._ontol.getUser) ? window._ontol.getUser() : null;
    },
    /** 更新用户字段 — 委托 window._ontol */
    updateUser: function (patch) {
      if (window._ontol && window._ontol.saveUser) { window._ontol.saveUser(patch); }
    },
    /** 是否已登录 */
    isLogin: function () { return !!Auth.getToken(); },
    /** 修改密码 */
    changePwd: function (oldPwd, newPwd) {
      return Util.apiPut(BASE + '/auth/password', { old_password: oldPwd, new_password: newPwd });
    },
  };

  // ═══════════════════════════════════════════════════════════════════
  // 菜单 Menu
  // ═══════════════════════════════════════════════════════════════════
  var Menu = {
    _cache: null,
    /** 获取全部菜单树 */
    list: function (forceRefresh) {
      if (!forceRefresh && Menu._cache) return Promise.resolve(Menu._cache);
      return Util.apiGet(BASE + '/menus?page_size=500').then(function (data) {
        var list = (data && data.rows) || (data && data.menus) || data || [];
        if (!Array.isArray(list)) list = [];
        Menu._cache = list;
        return list;
      });
    },
    /** 获取用户可见菜单（按角色权限过滤） */
    myMenus: function () {
      return Util.apiGet(BASE + '/menus/my');
    },
    /** 按 parent_id 构建树结构 */
    buildTree: function (flatList, parentId) {
      parentId = parentId || '0';
      var children = flatList
        .filter(function (m) { return String(m.parent_id || '0') === String(parentId); })
        .sort(function (a, b) { return (a.sort_order || 0) - (b.sort_order || 0); });
      return children.map(function (m) {
        return {
          id: m.id, name: m.name, path: m.path || '', parent_id: m.parent_id,
          sort_order: m.sort_order || 0, icon: m.icon || '', menu_type: m.menu_type || '',
          children: Menu.buildTree(flatList, m.id),
        };
      });
    },
    /** 渲染导航栏 — 替换 #sysNavbar 或 selector 指定元素 */
    renderNavbar: function (selector) {
      return Menu.list().then(function (menus) {
        var tree = Menu.buildTree(menus, '0');
        var el = document.querySelector(selector || '#sysNavbar');
        if (!el) return;
        var html = '';
        for (var i = 0; i < tree.length; i++) {
          var m = tree[i];
          html += '<a href="' + Util.escHtml(m.path) + '">';
          if (m.icon) html += '<i class="icon-' + Util.escHtml(m.icon) + '"></i>';
          html += Util.escHtml(m.name) + '</a>';
        }
        el.innerHTML = html;
      });
    },
    /** 生成侧栏/树形菜单 HTML */
    renderSideMenu: function (parentId) {
      return Menu.list().then(function (menus) {
        var tree = Menu.buildTree(menus, parentId || '0');
        return Menu._renderTreeHtml(tree);
      });
    },
    _renderTreeHtml: function (nodes) {
      if (!nodes.length) return '';
      var h = '<ul class="sys-menu-tree">';
      for (var i = 0; i < nodes.length; i++) {
        var n = nodes[i];
        h += '<li><a href="' + Util.escHtml(n.path || '#') + '">' + Util.escHtml(n.name) + '</a>';
        if (n.children && n.children.length) h += Menu._renderTreeHtml(n.children);
        h += '</li>';
      }
      h += '</ul>';
      return h;
    },
    /** CRUD */
    create: function (data) { return Util.apiPost(BASE + '/menus', data); },
    update: function (id, data) { return Util.apiPut(BASE + '/menus/' + encodeURIComponent(id), data); },
    remove: function (id) { return Util.apiDel(BASE + '/menus/' + encodeURIComponent(id)); },
  };

  // ═══════════════════════════════════════════════════════════════════
  // 用户 User
  // ═══════════════════════════════════════════════════════════════════
  var User = {
    list: function (params) { return Util.apiGet(BASE + '/users' + Util._qs(params)); },
    get: function (id) { return Util.apiGet(BASE + '/users/' + encodeURIComponent(id)); },
    create: function (data) { return Util.apiPost(BASE + '/users', data); },
    update: function (id, data) { return Util.apiPut(BASE + '/users/' + encodeURIComponent(id), data); },
    remove: function (id) { return Util.apiDel(BASE + '/users/' + encodeURIComponent(id)); },
    /** 分配角色 */
    assignRoles: function (userId, roleIds) {
      return Util.apiPost(BASE + '/users/' + encodeURIComponent(userId) + '/roles', { role_ids: roleIds });
    },
    /** 获取用户的角色 */
    getUserRoles: function (userId) {
      return Util.apiGet(BASE + '/users/' + encodeURIComponent(userId) + '/roles');
    },
    /** 分配组织 */
    assignDepts: function (userId, deptIds) {
      return Util.apiPost(BASE + '/users/' + encodeURIComponent(userId) + '/depts', { dept_ids: deptIds });
    },
    /** 重置密码 */
    resetPassword: function (userId, newPwd) {
      return Util.apiPut(BASE + '/users/' + encodeURIComponent(userId) + '/password', { password: newPwd });
    },
  };

  // ═══════════════════════════════════════════════════════════════════
  // 角色 Role
  // ═══════════════════════════════════════════════════════════════════
  var Role = {
    list: function (params) { return Util.apiGet(BASE + '/roles' + Util._qs(params)); },
    get: function (id) { return Util.apiGet(BASE + '/roles/' + encodeURIComponent(id)); },
    create: function (data) { return Util.apiPost(BASE + '/roles', data); },
    update: function (id, data) { return Util.apiPut(BASE + '/roles/' + encodeURIComponent(id), data); },
    remove: function (id) { return Util.apiDel(BASE + '/roles/' + encodeURIComponent(id)); },
    /** 分配权限 */
    assignPermissions: function (roleId, permIds) {
      return Util.apiPost(BASE + '/roles/' + encodeURIComponent(roleId) + '/permissions', { permission_ids: permIds });
    },
    /** 获取角色权限 */
    getPermissions: function (roleId) {
      return Util.apiGet(BASE + '/roles/' + encodeURIComponent(roleId) + '/permissions');
    },
    /** 分配菜单 */
    assignMenus: function (roleId, menuIds) {
      return Util.apiPost(BASE + '/roles/' + encodeURIComponent(roleId) + '/menus', { menu_ids: menuIds });
    },
    /** 获取角色菜单 */
    getMenus: function (roleId) {
      return Util.apiGet(BASE + '/roles/' + encodeURIComponent(roleId) + '/menus');
    },
    /** 分配场景 */
    assignScenes: function (roleId, sceneIds) {
      return Util.apiPost(BASE + '/roles/' + encodeURIComponent(roleId) + '/scenes', { scene_ids: sceneIds });
    },
    /** 获取角色场景 */
    getScenes: function (roleId) {
      return Util.apiGet(BASE + '/roles/' + encodeURIComponent(roleId) + '/scenes');
    },
  };

  // ═══════════════════════════════════════════════════════════════════
  // 权限 Permission
  // ═══════════════════════════════════════════════════════════════════
  var Perm = {
    list: function (params) { return Util.apiGet(BASE + '/permissions' + Util._qs(params)); },
    get: function (id) { return Util.apiGet(BASE + '/permissions/' + encodeURIComponent(id)); },
    create: function (data) { return Util.apiPost(BASE + '/permissions', data); },
    update: function (id, data) { return Util.apiPut(BASE + '/permissions/' + encodeURIComponent(id), data); },
    remove: function (id) { return Util.apiDel(BASE + '/permissions/' + encodeURIComponent(id)); },
  };

  // ═══════════════════════════════════════════════════════════════════
  // 组织/部门 Dept
  // ═══════════════════════════════════════════════════════════════════
  var Dept = {
    list: function (params) { return Util.apiGet(BASE + '/depts' + Util._qs(params)); },
    /** 获取部门树 */
    tree: function () { return Util.apiGet(BASE + '/depts/tree'); },
    get: function (id) { return Util.apiGet(BASE + '/depts/' + encodeURIComponent(id)); },
    create: function (data) { return Util.apiPost(BASE + '/depts', data); },
    update: function (id, data) { return Util.apiPut(BASE + '/depts/' + encodeURIComponent(id), data); },
    remove: function (id) { return Util.apiDel(BASE + '/depts/' + encodeURIComponent(id)); },
  };

  // ═══════════════════════════════════════════════════════════════════
  // 角色组 RoleGroup
  // ═══════════════════════════════════════════════════════════════════
  var RoleGroup = {
    list: function (params) { return Util.apiGet(BASE + '/role-groups' + Util._qs(params)); },
    get: function (id) { return Util.apiGet(BASE + '/role-groups/' + encodeURIComponent(id)); },
    create: function (data) { return Util.apiPost(BASE + '/role-groups', data); },
    update: function (id, data) { return Util.apiPut(BASE + '/role-groups/' + encodeURIComponent(id), data); },
    remove: function (id) { return Util.apiDel(BASE + '/role-groups/' + encodeURIComponent(id)); },
    /** 给角色组分配角色 */
    assignRoles: function (groupId, roleIds) {
      return Util.apiPost(BASE + '/role-groups/' + encodeURIComponent(groupId) + '/roles', { role_ids: roleIds });
    },
    /** 获取角色组的角色 */
    getRoles: function (groupId) {
      return Util.apiGet(BASE + '/role-groups/' + encodeURIComponent(groupId) + '/roles');
    },
  };

  // ═══════════════════════════════════════════════════════════════════
  // 日志 Log (操作日志 + 登录日志)
  // ═══════════════════════════════════════════════════════════════════
  var Log = {
    /** 操作日志列表 */
    operList: function (params) { return Util.apiGet(BASE + '/oper-logs' + Util._qs(params)); },
    /** 登录日志列表 */
    loginList: function (params) { return Util.apiGet(BASE + '/login-logs' + Util._qs(params)); },
  };

  // ═══════════════════════════════════════════════════════════════════
  // 权限检查 Permission Checker
  // ═══════════════════════════════════════════════════════════════════
  var Can = {
    _perms: null,
    /** 加载当前用户权限集 */
    load: function () {
      return Util.apiGet(BASE + '/permissions/my').then(function (data) {
        Can._perms = new Set((data.permissions || data || []).map(function (p) { return p.code; }));
        return Can._perms;
      }).catch(function () { Can._perms = new Set(); });
    },
    /** 检查是否有某个权限 code */
    do: function (code) {
      if (!Can._perms) return true; // 未加载时宽容放行
      return Can._perms.has(code);
    },
    /** 按权限 code 隐藏 DOM 元素 */
    guard: function (code, selector) {
      if (Can.do(code)) return;
      var els = document.querySelectorAll(selector);
      for (var i = 0; i < els.length; i++) els[i].style.display = 'none';
    },
    /** 清除缓存 */
    clear: function () { Can._perms = null; },
  };

  // ═══════════════════════════════════════════════════════════════════
  // 内部辅助
  // ═══════════════════════════════════════════════════════════════════
  Util._qs = function (params) {
    if (!params) return '';
    var parts = [];
    for (var k in params) {
      if (params.hasOwnProperty(k) && params[k] !== undefined && params[k] !== null && params[k] !== '') {
        parts.push(encodeURIComponent(k) + '=' + encodeURIComponent(params[k]));
      }
    }
    return parts.length ? '?' + parts.join('&') : '';
  };

  // ═══════════════════════════════════════════════════════════════════
  // 统一 HTTP 客户端 Http
  // ============================
  // 所有 /api/ 请求自动注入 Bearer token，统一错误处理。
  // 替代页面内裸写 fetch()，保证鉴权、错误格式、SSE 流式一致。
  //
  // 方法:
  //   Sys.Http.get(url)                          → Promise<parsed JSON>
  //   Sys.Http.post(url, body)                    → Promise<parsed JSON>
  //   Sys.Http.put(url, body)                     → Promise<parsed JSON>
  //   Sys.Http.del(url)                           → Promise<parsed JSON>
  //   Sys.Http.postForm(url, formData)            → Promise<parsed JSON>  文件上传
  //   Sys.Http.postSse(url, body, onEvent)        → Promise<void>         SSE 流式
  //   Sys.Http.postRaw(url, body)                 → Promise<Response>     原始 Response
  //   Sys.Http.readError(res)                     → Promise<string>       错误体提取
  // ═══════════════════════════════════════════════════════════════════
  var Http = {
    /** 从 localStorage 读取 token */
    _token: function () {
      return Auth.getToken();
    },

    /** 构建带 Auth 头的 options */
    _opts: function (method, extra) {
      extra = extra || {};
      var headers = extra.headers || {};
      // 如果调用方传了 Content-Type 就保留，否则默认 JSON
      var hasContentType = false;
      if (headers instanceof Headers) {
        hasContentType = headers.has('Content-Type');
      } else {
        hasContentType = !!(headers['Content-Type'] || headers['content-type']);
      }
      if (!hasContentType) {
        if (headers instanceof Headers) {
          headers.set('Content-Type', 'application/json');
        } else {
          headers['Content-Type'] = 'application/json';
        }
      }
      var opts = { method: method, headers: headers };
      for (var k in extra) { if (k !== 'headers') opts[k] = extra[k]; }
      return opts;
    },

    /** 注入 token 到 headers */
    _injectToken: function (headers) {
      var token = Http._token();
      if (!token) return;
      if (headers instanceof Headers) {
        if (!headers.has('Authorization')) headers.set('Authorization', 'Bearer ' + token);
      } else {
        if (!headers.Authorization && !headers.authorization) headers['Authorization'] = 'Bearer ' + token;
      }
    },

    // ── JSON 响应解析 ──
    _parseJson: function (res) {
      return res.text().then(function (text) {
        try { return JSON.parse(text); } catch (_) { return text; }
      });
    },

    // ── 基础请求 ──
    _request: function (method, url, body, extra) {
      var opts = Http._opts(method, extra);
      Http._injectToken(opts.headers);
      if (body !== undefined) {
        opts.body = (typeof body === 'string') ? body : JSON.stringify(body);
      }
      return fetch(url, opts).then(function (res) {
        if (!res.ok) {
          return Http._parseJson(res).then(function (err) {
            var detail = (err && err.detail) || (err && err.message) || (typeof err === 'string' ? err : res.statusText);
            throw new Error(detail || ('HTTP ' + res.status));
          });
        }
        return Http._parseJson(res);
      });
    },

    // ── 公开方法 ──
    /** GET → JSON */
    get: function (url) { return Http._request('GET', url); },

    /** POST JSON → JSON */
    post: function (url, body) { return Http._request('POST', url, body || {}); },

    /** PUT JSON → JSON */
    put: function (url, body) { return Http._request('PUT', url, body || {}); },

    /** DELETE → JSON */
    del: function (url) { return Http._request('DELETE', url); },

    // ── 文件上传 FormData ──
    /** POST FormData → JSON（不设 Content-Type，浏览器自动带 boundary）*/
    postForm: function (url, formData) {
      var opts = { method: 'POST', body: formData };
      Http._injectToken(opts.headers = {});
      return fetch(url, opts).then(function (res) {
        if (!res.ok) return Http._parseJson(res).then(function (err) {
          var detail = (err && err.detail) || (err && err.message) || res.statusText;
          throw new Error(detail);
        });
        return Http._parseJson(res);
      });
    },

    // ── 原始 Response ──
    /** GET → 原始 Response（预览/下载等场景需要响应头/二进制内容）*/
    getRaw: function (url) {
      var headers = {};
      Http._injectToken(headers);
      return fetch(url, { headers: headers }).then(function (res) {
        if (!res.ok) throw new Error('HTTP ' + res.status + ' ' + res.statusText);
        return res;
      });
    },

    /** POST JSON → JSON */
    post: function (url, body) { return Http._request('POST', url, body || {}); },

    /** PUT JSON → JSON */
    put: function (url, body) { return Http._request('PUT', url, body || {}); },

    /** DELETE → JSON */
    del: function (url) { return Http._request('DELETE', url); },

    // ── 文件上传 FormData ──
    /** POST FormData → JSON（不设 Content-Type，浏览器自动带 boundary）*/
    postForm: function (url, formData) {
      var opts = { method: 'POST', body: formData };
      Http._injectToken(opts.headers = {});
      return fetch(url, opts).then(function (res) {
        if (!res.ok) return Http._parseJson(res).then(function (err) {
          var detail = (err && err.detail) || (err && err.message) || res.statusText;
          throw new Error(detail);
        });
        return Http._parseJson(res);
      });
    },

    // ── 原始 Response（调用方自行处理，SSE 等场景）──
    /** POST JSON → 原始 Response，不解析，仅检查 ok */
    postRaw: function (url, body) {
      var opts = Http._opts('POST');
      Http._injectToken(opts.headers);
      opts.body = JSON.stringify(body || {});
      return fetch(url, opts).then(function (res) {
        if (!res.ok) {
          return Http._parseJson(res).then(function (err) {
            var detail = (err && err.detail) || (err && err.message) || res.statusText;
            throw new Error(detail);
          });
        }
        return res;
      });
    },

    // ── SSE 流式 POST ──
    /**
     * POST → SSE 流，每收到一个 data: 事件调用 onEvent(eventObject)。
     * 返回 Promise<void>，流结束时 resolve。
     *
     * @param {string} url
     * @param {object} body
     * @param {function} onEvent  回调: (event: {step, event, message, data}) => void
     * @returns {Promise<void>}
     */
    postSse: function (url, body, onEvent) {
      return Http.postRaw(url, body).then(function (res) {
        var reader = res.body.getReader();
        var decoder = new TextDecoder('utf-8');
        var buffer = '';

        function pump() {
          return reader.read().then(function (_a) {
            var done = _a.done, value = _a.value;
            if (done) {
              // 处理 buffer 中残留的最后一行
              if (buffer.trim()) {
                var line = buffer.trim();
                if (line.indexOf('data: ') === 0) {
                  try { onEvent(JSON.parse(line.substring(6))); } catch (_) {}
                }
              }
              return;
            }
            buffer += decoder.decode(value, { stream: true });
            var lines = buffer.split('\n');
            buffer = lines.pop() || '';
            for (var i = 0; i < lines.length; i++) {
              var ln = lines[i].trim();
              if (!ln || ln.indexOf('data: ') !== 0) continue;
              try {
                var evt = JSON.parse(ln.substring(6));
                onEvent(evt);
              } catch (_) { /* 忽略解析失败的行 */ }
            }
            return pump();
          });
        }
        return pump();
      });
    },

    // ── 错误响应体提取 ──
    /** 从非 ok 的 Response 提取错误文本 */
    readError: function (res) {
      return res.text().catch(function () { return ''; }).then(function (text) {
        try { var j = JSON.parse(text); return j.detail || j.message || text.substring(0, 300); }
        catch (_) { return text.substring(0, 500) || ('HTTP ' + res.status + ' ' + res.statusText); }
      });
    },
  };

  // ═══════════════════════════════════════════════════════════════════
  // 挂载全局命名空间 Sys
  // ═══════════════════════════════════════════════════════════════════
  global.Sys = {
    BASE: BASE,
    Http: Http,
    Util: Util,
    Auth: Auth,
    Menu: Menu,
    User: User,
    Role: Role,
    Perm: Perm,
    Dept: Dept,
    RoleGroup: RoleGroup,
    Log: Log,
    Can: Can,
    /** 初始化加载权限 */
    init: function () { return Can.load(); },
  };

  // toast CSS 动画
  if (!document.getElementById('sys-toast-style')) {
    var sty = document.createElement('style');
    sty.id = 'sys-toast-style';
    sty.textContent = '@keyframes sysFadeIn{from{opacity:0;transform:translateY(-8px)}to{opacity:1;transform:translateY(0)}}';
    document.head.appendChild(sty);
  }

})(this);
