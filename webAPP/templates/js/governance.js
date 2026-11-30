(function () {
  'use strict';
  var API = '/api/v1/governance';
  var esc = window._ontol.escHtml;
  async function request(path, options) {
    var token = window._ontol && window._ontol.getToken ? window._ontol.getToken() : '';
    var headers = Object.assign({ 'Content-Type': 'application/json' }, (options && options.headers) || {});
    if (token) headers.Authorization = 'Bearer ' + token;
    var response = await fetch(API + path, Object.assign({}, options || {}, { headers: headers }));
    var body = await response.json().catch(function () { return {}; });
    if (!response.ok) throw new Error(body.detail || '请求失败');
    return body.data;
  }
  function state(value) { return '<span class="gov-state ' + esc(value) + '">' + esc(value) + '</span>'; }
  function empty(target, text) { target.innerHTML = '<div class="gov-empty">' + esc(text) + '</div>'; }
  function error(target, message) { target.innerHTML = '<p class="gov-notice">' + esc(message) + '</p>'; }
  async function loadReleases() {
    var target = document.getElementById('releaseRows');
    try {
      var items = await request('/releases'); document.getElementById('releaseCount').textContent = items.length + ' 个版本';
      if (!items.length) { target.innerHTML = '<tr><td colspan="5" class="gov-empty">尚未创建发布快照</td></tr>'; return; }
      target.innerHTML = items.map(function (item) {
        var actions = item.status === 'DRAFT' ? action(item.id, 'approve', '审批') : item.status === 'APPROVED' ? action(item.id, 'publish', '发布') : item.status === 'PUBLISHED' ? action(item.id, 'deprecate', '废弃') : '';
        return '<tr><td>v' + esc(item.version) + '</td><td><strong>' + esc(item.name) + '</strong><br><small>' + esc(item.description) + '</small></td><td>' + state(item.status) + '</td><td><code>' + esc((item.snapshot_sha256 || '').slice(0, 12)) + '</code></td><td><div class="gov-actions">' + actions + '</div></td></tr>';
      }).join('');
    } catch (err) { target.innerHTML = '<tr><td colspan="5" class="gov-empty">' + esc(err.message) + '</td></tr>'; }
  }
  function action(id, verb, label) { return '<button class="gov-btn" type="button" data-release="' + esc(id) + '" data-transition="' + esc(verb) + '">' + label + '</button>'; }
  function impactItems(data) {
    var changes = data.changes || []; var assets = data.affected_assets || [];
    return changes.map(function (x) { return '<div class="gov-item"><strong>' + esc(x.kind) + ' · ' + esc(x.entity) + '</strong><p>' + esc(x.code || x.id) + (x.previous_code ? '（原编码：' + esc(x.previous_code) + '）' : '') + (x.changed_fields ? '：' + esc(x.changed_fields.join('、')) : '') + '</p></div>'; }).join('') + assets.map(function (x) { return '<div class="gov-item"><strong>' + esc(x.asset_type) + '</strong><p>' + esc(x.asset_id) + ' · ' + esc(x.path) + '</p></div>'; }).join('');
  }
  function moreButton(kind, cursor, runId) { return '<div class="gov-actions"><button class="gov-btn" type="button" data-' + kind + '-more="' + esc(cursor) + '"' + (runId ? ' data-run-id="' + esc(runId) + '"' : '') + '>加载更多</button></div>'; }
  async function loadImpact(cursor, append) {
    var target = document.getElementById('impactContent'); if (!append) empty(target, '正在计算影响...');
    try {
      var data = await request('/impact' + (cursor ? '?cursor=' + encodeURIComponent(cursor) : ''));
      if (data.status !== 'ready') { error(target, data.warning); return; }
      var items = impactItems(data) || '<div class="gov-empty">当前本体与发布基线一致</div>';
      var more = data.next_cursor != null ? moreButton('impact', data.next_cursor) : '';
      if (append) {
        var existing = target.querySelector('[data-impact-more]'); if (existing) existing.parentElement.remove();
        // 首页尚未渲染出列表时无法追加，直接跳过，避免空引用报错
        var rows = target.querySelector('#impactRows'); if (!rows) return;
        rows.insertAdjacentHTML('beforeend', items + more);
      } else {
        var summary = data.summary || {};
        target.innerHTML = '<div class="gov-summary"><div class="gov-metric"><strong>' + (summary.total_changes || 0) + '</strong><span>总变更</span></div><div class="gov-metric"><strong>' + (summary.affected_assets || 0) + '</strong><span>明确引用资产</span></div></div><p class="gov-notice">基线 v' + esc(data.baseline.version) + '；仅统计已注册引用字段，未注册的自由文本与 DSL 不会被误报为受影响。</p><div class="gov-list" id="impactRows">' + items + more + '</div>';
      }
    } catch (err) { error(target, err.message); }
  }
  async function loadGate() {
    var target = document.getElementById('gateContent'); empty(target, '正在检查...');
    try {
      var data = await request('/quality-gate'); var meta = data.metadata || {}; var graph = data.graph || {};
      var issues = (meta.errors || []).concat(meta.warnings || [], graph.errors || [], graph.warnings || []);
      target.innerHTML = '<p class="gov-notice">总门禁 ' + state(data.status) + '；图实例检查 ' + state(graph.status || 'unavailable') + (graph.checked != null ? '，已检查 ' + esc(graph.checked) + ' 个原始节点。' : '。') + '</p><div class="gov-list">' + (issues.map(function (x) { return '<div class="gov-item"><strong>' + esc(x.code) + '</strong><p>' + esc(x.message) + '</p></div>'; }).join('') || '<div class="gov-empty">未发现阻断项或告警</div>') + '</div>';
    } catch (err) { error(target, err.message); }
  }
  async function loadRules() {
    var target = document.getElementById('ruleRows');
    try { var items = await request('/rules'); target.innerHTML = items.length ? items.map(function (item) {
      var buttons = item.status === 'DRAFT' ? ruleAction(item.id, 'approve', '审批') : item.status === 'APPROVED' ? ruleAction(item.id, 'publish', '发布') : '';
      return '<div class="gov-item"><strong>' + esc(item.rule_key) + ' v' + esc(item.version) + ' · ' + esc(item.name) + '</strong> ' + state(item.status) + '<p>' + esc(item.description) + '</p><div class="gov-actions">' + buttons + '<button class="gov-btn" type="button" data-rule-test="' + esc(item.id) + '">验证夹具</button></div></div>';
    }).join('') : '<div class="gov-empty">尚无治理规则版本</div>'; } catch (err) { error(target, err.message); }
  }
  function ruleAction(id, transition, label) { return '<button class="gov-btn" type="button" data-rule="' + esc(id) + '" data-rule-transition="' + transition + '">' + label + '</button>'; }
  async function loadRuns() {
    var target = document.getElementById('runRows');
    try { var items = await request('/inference-runs'); target.innerHTML = items.length ? items.map(function (item) { return '<div class="gov-item"><strong>' + esc(item.engine) + '</strong> ' + state(item.status) + '<p>' + esc(item.started_at) + ' · ' + esc(item.event_count) + ' 个事件</p><div class="gov-actions"><button class="gov-btn" type="button" data-proof="' + esc(item.id) + '">查看证据</button></div></div>'; }).join('') : '<div class="gov-empty">尚无已记录的推理运行</div>'; } catch (err) { error(target, err.message); }
  }
  function proofItems(data) { return (data.proofs || []).map(function (p) { return '<div class="gov-item"><strong>#' + esc(p.sequence_no) + ' · ' + esc(p.event_type) + '</strong><p>' + esc(p.message) + '</p><pre>' + esc(JSON.stringify(p.evidence, null, 2)) + '</pre></div>'; }).join(''); }
  async function loadProof(runId, cursor, append) { var target = document.getElementById('proofContent'); if (!append) empty(target, '正在加载证据链...'); try { var data = await request('/inference-runs/' + encodeURIComponent(runId) + '/proof' + (cursor ? '?after_sequence=' + encodeURIComponent(cursor) : '')); var items = proofItems(data) || '<div class="gov-empty">该运行尚未产生证据事件</div>'; var more = data.next_cursor != null ? moreButton('proof', data.next_cursor, runId) : ''; if (append) { var existing = target.querySelector('[data-proof-more]'); if (existing) existing.parentElement.remove(); target.insertAdjacentHTML('beforeend', items + more); } else target.innerHTML = items + more; } catch (err) { error(target, err.message); } }
  document.getElementById('releaseForm').addEventListener('submit', async function (event) { event.preventDefault(); try { await request('/releases', { method: 'POST', body: JSON.stringify({ name: document.getElementById('releaseName').value, description: document.getElementById('releaseDescription').value }) }); event.target.reset(); await Promise.all([loadReleases(), loadImpact()]); } catch (err) { alert(err.message); } });
  document.getElementById('releaseRows').addEventListener('click', async function (event) { var button = event.target.closest('[data-release]'); if (!button) return; button.disabled = true; try { await request('/releases/' + encodeURIComponent(button.dataset.release) + '/' + button.dataset.transition, { method: 'POST', body: '{}' }); await Promise.all([loadReleases(), loadImpact()]); } catch (err) { alert(err.message); } finally { button.disabled = false; } });
  document.getElementById('runGate').addEventListener('click', loadGate);
  // 必须包一层：直接把 loadImpact 当回调会把 MouseEvent 当成 cursor 参数传给后端
  document.getElementById('runImpact').addEventListener('click', function () { loadImpact(); });
  document.getElementById('loadRuns').addEventListener('click', loadRuns); document.getElementById('refreshAll').addEventListener('click', function () { loadReleases(); loadImpact(); loadGate(); loadRules(); loadRuns(); });
  document.getElementById('toggleRuleForm').addEventListener('click', function () { document.getElementById('ruleForm').classList.toggle('open'); });
  document.getElementById('ruleForm').addEventListener('submit', async function (event) { event.preventDefault(); try { await request('/rules', { method: 'POST', body: JSON.stringify({ rule_key: document.getElementById('ruleKey').value, name: document.getElementById('ruleName').value, description: document.getElementById('ruleDescription').value, definition: JSON.parse(document.getElementById('ruleDefinition').value), test_cases: JSON.parse(document.getElementById('ruleTests').value) }) }); event.target.reset(); event.target.classList.remove('open'); loadRules(); } catch (err) { alert('规则草稿未创建：' + err.message); } });
  document.getElementById('ruleRows').addEventListener('click', async function (event) { var test = event.target.closest('[data-rule-test]'); var transition = event.target.closest('[data-rule]'); try { if (test) { var outcome = await request('/rules/' + encodeURIComponent(test.dataset.ruleTest) + '/test', { method: 'POST', body: '{}' }); alert(outcome.message); } if (transition) { await request('/rules/' + encodeURIComponent(transition.dataset.rule) + '/' + transition.dataset.ruleTransition, { method: 'POST', body: '{}' }); loadRules(); } } catch (err) { alert(err.message); } });
  document.getElementById('runRows').addEventListener('click', function (event) { var button = event.target.closest('[data-proof]'); if (button) loadProof(button.dataset.proof); });
  document.getElementById('impactContent').addEventListener('click', function (event) { var button = event.target.closest('[data-impact-more]'); if (button) loadImpact(button.dataset.impactMore, true); });
  document.getElementById('proofContent').addEventListener('click', function (event) { var button = event.target.closest('[data-proof-more]'); if (button) loadProof(button.dataset.runId, button.dataset.proofMore, true); });
  loadReleases(); loadImpact(); loadRules(); loadRuns();
}());
