/**
 * 任务编排画布 — task_flow.html 独立 JS
 * ReactFlow 画布 + Alpine.js 工具栏 + jQuery DOM 操作
 */
'use strict';

// ═══════════ 常量 ═══════════
var FLOW_START = { start:{label:'开始',cls:'start',color:'#22c55e'} };
var FLOW_END   = { end:  {label:'结束',cls:'end',  color:'#ef4444'} };
var FLOW_DATA  = { sourceData:{label:'数据源',cls:'sourceData',color:'#4ade80'}, filter:{label:'过滤',cls:'filter',color:'#60a5fa'}, transform:{label:'转换',cls:'transform',color:'#fbbf24'}, join:{label:'合并',cls:'join',color:'#2dd4bf'}, aggregate:{label:'聚合',cls:'aggregate',color:'#c084fc'}, sink:{label:'输出',cls:'sink',color:'#f87171'} };
var FLOW_AGENT = { agent:{label:'LLM 智能体',cls:'agent',color:'#60a5fa'}, tool:{label:'工具调用',cls:'tool',color:'#fbbf24'}, router:{label:'条件路由',cls:'router',color:'#c084fc'}, approve:{label:'人工审批',cls:'approve',color:'#f472b6'} };
var ALL_DEFS = Object.assign({start:{label:'开始',cls:'start',color:'#22c55e'}, end:{label:'结束',cls:'end',color:'#ef4444'}}, FLOW_DATA, FLOW_AGENT);

// ═══════════ 画布全局状态 ═══════════
var escHtml = function (s) { return Sys && Sys.Util ? Sys.Util.escHtml(s) : String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); };
var rfInst = null, rfSetNodes = null, rfSetEdges = null, nodeSeq = 0;

// ═══════════ Alpine 组件 ═══════════
document.addEventListener('alpine:init', function () {
  Alpine.data('sidebar', function () {
    var _cfg = function (s) { try { return s ? (typeof s === 'string' ? JSON.parse(s) : s) : {}; } catch (e) { return {}; } };
    var _jstr = function (o) { try { return JSON.stringify(o); } catch (e) { return '{}'; } };

    return {
      tasks: [], taskId: '', mode: '04',
      showProps: false, propTitle: '', propLabel: '', propType: '', propDesc: '', propNodeId: '',
      datasources: [], domainModels: [], llmConfigs: [], dynFunctions: [],
      // 通用配置
      propConfigJson: '{}',
      // source
      propDsId: '', propTableName: '', propQuery: '', propParams: '',
      // filter
      propCondition: '',
      // transform
      propMappingList: [], propTransformDomainId: '',
      // aggregate
      propAggField: '', propAggMetric: 'count', propAggGroupBy: '',
      // sink
      propSinkDomainId: '', propSinkOntType: 'M_ENTITY', propSinkMode: 'merge', propSinkMappingJson: '{}',
      // agent
      propAgentModel: '', propAgentSystemPrompt: '', propAgentTemp: '0', propAgentOutputField: 'response',
      // tool
      propToolName: '', propToolArgsJson: '{}',
      // router
      propRouterConditionsJson: '[]', propRouterDsl: '',
      // approve
      propApproveType: '',

      get nodeTypes() { return ALL_DEFS; },

      // ── 初始化 ──
      init: function () {
        window._tfSidebar = this;
        var m = window.location.pathname.match(/\/task-flow\/(.+)/);
        if (m) { this.taskId = m[1]; window._taskFlowId = m[1]; }
        var p = new URLSearchParams(window.location.search);
        if (!this.taskId) { var id = p.get('id'); if (id) { this.taskId = id; window._taskFlowId = id; } }
        var ut = p.get('type');
        if (ut === '00' || ut === '01' || ut === '02' || ut === '04') this.mode = ut;
        var self = this;
        // 加载下拉列表
        Sys.Util.apiGet('/api/v1/datamanage/datasources').then(function (d) { self.datasources = Array.isArray(d) ? d : []; }).catch(function () {});
        Sys.Util.apiGet('/api/v1/alpine/domain-models?page=0&page_size=500').then(function (d) { self.domainModels = (d && d.data && d.data.rows) || []; }).catch(function () {});
        Sys.Util.apiGet('/api/v1/alpine/dynamic-apis?page=0&page_size=500').then(function (d) { self.dynFunctions = (d && d.data && d.data.rows) || []; }).catch(function () {});
        Sys.Util.apiGet('/api/v1/tasks').then(function (d) { self.tasks = d.data || []; if (self.taskId) self.loadFlow(); });
      },

      // ── 切换任务 ──
      pickTask: function (tid) {
        this.taskId = tid;
        window.history.replaceState(null, '', '/task-flow/' + tid);
        this.loadFlow();
      },

      // ── 加载画布 ──
      loadFlow: function () {
        if (!this.taskId) return;
        $('#tfStatus').text('加载中...').css('color','');
        var self = this;
        Sys.Util.apiGet('/api/v1/task-flows/' + this.taskId).then(function (d) {
          setCanvas(d.data.nodes || [], d.data.edges || [], d.data.flow ? d.data.flow.viewport : null);
          $('#tfStatus').text('').css('color','');
        }).catch(function () { $('#tfStatus').text('加载失败').css('color','#ef4444'); });
      },

      // ── 保存 ──
      doSave: function () {
        if (!this.taskId) { alert('未选择任务'); return; }
        var self = this;
        $('#tfStatus').text('保存中...');
        doSaveFlow(this.taskId).then(function () {
          $('#tfStatus').text('已保存 ' + new Date().toLocaleTimeString()).css('color','var(--accent)');
          setTimeout(function () { $('#tfStatus').text('').css('color',''); }, 2500);
        }).catch(function () { $('#tfStatus').text('保存失败').css('color','#ef4444'); });
      },

      // ── 运行 ──
      doRun: function () {
        if (!this.taskId) { alert('未选择任务'); return; }
        var self = this;
        $('#tfStatus').text('先保存再执行...').css('color','');
        doSaveFlow(this.taskId).then(function () {
          $('#tfStatus').text('执行中...').css('color','var(--accent)');
          return Sys.Util.apiPost('/api/v1/task-flows/' + self.taskId + '/run', {});
        }).then(function (d) {
          var exe = d.data;
          var st = exe.status === 1 ? '成功' : (exe.status === 2 ? '失败' : '完成');
          var color = exe.status === 1 ? '#22c55e' : (exe.status === 2 ? '#ef4444' : 'var(--accent)');
          $('#tfStatus').text(st + ' | ' + exe.node_executions.length + ' 个节点').css('color', color);
          showExeResult(exe);
          setTimeout(function () { $('#tfStatus').text('').css('color',''); }, 5000);
        }).catch(function (e) {
          $('#tfStatus').text('执行失败: ' + (e && e.message || '')).css('color','#ef4444');
        });
      },

      // ── 工具箱 ──
      fitView: function () { if (rfInst) rfInst.fitView({ padding: 0.2 }); },
      clearCanvas: function () { if (!confirm('清空画布？')) return; setCanvas([], [], null); },
      // ── 删除选中节点和连线 ──
      deleteSelected: function () {
        if (!rfInst) return;
        var nodes = rfInst.getNodes(), edges = rfInst.getEdges();
        var selNodes = nodes.filter(function (n) { return n.selected; });
        var selEdges = edges.filter(function (e) { return e.selected; });
        if (!selNodes.length && !selEdges.length) { alert('请先点选要删除的节点或连线'); return; }
        var msg = [];
        if (selNodes.length) msg.push(selNodes.length + ' 个节点');
        if (selEdges.length) msg.push(selEdges.length + ' 条连线');
        if (!confirm('确认删除 ' + msg.join(' + ') + '？')) return;
        rfSetNodes(function (nds) { return nds.filter(function (n) { return !n.selected; }); });
        rfSetEdges(function (eds) { return eds.filter(function (e) { return !e.selected || !nodes.find(function (n) { return n.id === e.source || n.id === e.target; }); }); });
      },

      // ── 日志 ──
      showLogs: function () {
        if (!this.taskId) { alert('未选择任务'); return; }
        var self = this;
        Sys.Util.apiGet('/api/v1/task-flows/' + this.taskId + '/executions').then(function (d) {
          var exes = d.data || []; var rows = '';
          if (!exes.length) { rows = '<tr><td colspan="3" style="text-align:center;padding:1rem;">暂无执行记录</td></tr>'; }
          exes.reverse().forEach(function (r) {
            var st = r.status === 1 ? '✅ 成功' : (r.status === 2 ? '❌ 失败' : '⏳ 运行中');
            rows += '<tr style="cursor:pointer;" onclick="window._tfSidebar.showExeDetail(\'' + r.id + '\')"><td>' + st + '</td><td>' + (r.start_time||'').substring(0,16) + '</td><td style="max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">' + escHtml(r.error_message||'-') + '</td></tr>';
          });
          var h = '<div class="tf-prop-panel" id="tfLogPanel" style="top:48px;left:12px;width:500px;max-height:80vh;"><h3>📊 执行日志</h3><table style="width:100%;font-size:0.7rem;color:var(--text-dim);"><thead><tr><th>状态</th><th>时间</th><th>信息</th></tr></thead><tbody>'+rows+'</tbody></table><div class="btn-row" style="margin-top:0.6rem;"><button onclick="$(\'#tfLogPanel\').remove()">关闭</button></div></div>';
          $('#tfLogPanel').remove(); $('#tfCanvasWrap').append(h);
        }).catch(function () { alert('加载日志失败'); });
      },
      showExeDetail: function (eid) {
        var self = this;
        Sys.Util.apiGet('/api/v1/task-flows/' + self.taskId + '/executions/' + eid).then(function (d) {
          var r = d.data||{}; var rows='';
          (r.node_executions||[]).forEach(function(nr){var st=nr.status===2?'✅':(nr.status===3?'❌':'⏳');var inp=typeof nr.input_data==='object'?JSON.stringify(nr.input_data).substring(0,150):'';var out=typeof nr.output_data==='object'?JSON.stringify(nr.output_data).substring(0,200):'';rows+='<tr><td>'+st+'</td><td style="font-size:0.6rem;max-width:180px;word-break:break-all;">入:'+escHtml(inp)+'</td><td style="font-size:0.6rem;max-width:180px;word-break:break-all;">出:'+escHtml(out)+'</td></tr>';});
          var h='<div class="tf-prop-panel" id="tfExeDetail" style="top:48px;left:12px;width:620px;max-height:80vh;"><h3>📋 执行 #'+eid.substring(0,8)+' | '+(r.status===1?'成功':(r.status===2?'失败':'运行中'))+'</h3><table style="width:100%;font-size:0.7rem;color:var(--text-dim);"><thead><tr><th></th><th>输入</th><th>输出</th></tr></thead><tbody>'+rows+'</tbody></table><div class="btn-row" style="margin-top:0.6rem;"><button onclick="$(\'#tfExeDetail\').remove()">关闭</button></div></div>';
          $('#tfExeDetail').remove();$('#tfCanvasWrap').append(h);
        });
      },

      // ── 属性面板 ──
      openProps: function (nd) {
        this.propNodeId = nd.id;
        var dt = nd.data || {};
        this.propLabel = dt.label || '';
        this.propType = dt.nodeType || 'agent';
        this.propTitle = '节点 — ' + (ALL_DEFS[this.propType] ? ALL_DEFS[this.propType].label : this.propType);
        this.propDesc = dt.description || '';
        var cfg = dt.config || {};

        // 从 config 加载各节点类型的配置
        this.propDsId = cfg.datasource_id || ''; this.propTableName = cfg.table_name || ''; this.propQuery = cfg.query || ''; this.propParams = cfg.params ? _jstr(cfg.params) : '';
        this.propCondition = cfg.condition || '';
        this.propTransformDomainId = cfg.domain_model_id || '';
        // transform: mapping dict → [{src, dst}]
        var mapDict = cfg.mapping || {};
        this.propMappingList = Object.keys(mapDict).map(function (k) { return { src: k, dst: mapDict[k] }; });
        if (!this.propMappingList.length) this.propMappingList = [{ src: '', dst: '' }];
        this.propAggField = cfg.field || ''; this.propAggMetric = cfg.metric || 'count'; this.propAggGroupBy = cfg.group_by || '';
        this.propSinkDomainId = cfg.domain_model_id || ''; this.propSinkOntType = cfg.ont_type || 'M_ENTITY'; this.propSinkMode = cfg.mode || 'merge'; this.propSinkMappingJson = cfg.field_mapping ? _jstr(cfg.field_mapping) : '{}';
        this.propAgentModel = cfg.llm_model || ''; this.propAgentSystemPrompt = cfg.system_prompt || ''; this.propAgentTemp = cfg.temperature != null ? String(cfg.temperature) : '0'; this.propAgentOutputField = cfg.output_field || 'response';
        this.propToolName = cfg.tool_name || ''; this.propToolArgsJson = cfg.tool_args ? _jstr(cfg.tool_args) : '{}';
        this.propRouterConditionsJson = cfg.conditions ? _jstr(cfg.conditions) : '[]'; this.propRouterDsl = cfg.condition ? cfg.condition : '';
        this.propApproveType = cfg.approve_type || '';

        this._renderPropPanel(nd);
      },

      // ── 渲染属性面板 ──
      _renderPropPanel: function (nd) {
        var self = this;
        // 数据源下拉
        var dsOpts = '<option value="">-- 选择数据源 --</option>';
        (this.datasources||[]).forEach(function(ds){dsOpts+='<option value="'+ds.id+'"'+(String(ds.id)===String(self.propDsId)?' selected':'')+'>'+escHtml(ds.name)+'</option>';});

        var html = '<h3>' + escHtml(this.propTitle) + '</h3>'
          + '<label>名称</label><input type="text" id="tfLabel" maxlength="100" value="' + escHtml(this.propLabel) + '">'
          + '<label>类型</label><input type="text" readonly style="opacity:0.6;cursor:not-allowed;" value="' + escHtml(ALL_DEFS[this.propType]?ALL_DEFS[this.propType].label:this.propType) + '">';

        // ═══ 每种节点类型的专属配置 ═══
        var tp = this.propType;

        if (tp === 'sourceData') {
          html += '<div style="border-top:1px solid var(--border);margin:0.5rem 0;padding-top:0.5rem;"><label style="color:var(--accent);">📂 数据源配置</label>'
            + '<label>数据源</label><select id="tfDs">' + dsOpts + '</select>'
            + '<label>表名</label><input id="tfTable" maxlength="100" placeholder="如 users" value="' + escHtml(this.propTableName) + '">'
            + '<label>查询语句</label><textarea id="tfQuery" rows="8" style="min-height:140px;" placeholder="SELECT * FROM table WHERE ...">' + escHtml(this.propQuery) + '</textarea></div>';
        }

        if (tp === 'filter') {
          html += '<div style="border-top:1px solid var(--border);margin:0.5rem 0;padding-top:0.5rem;"><label style="color:var(--accent);">🔍 过滤条件</label>'
            + '<label>DSL 表达式</label><textarea id="tfCondition" rows="3" placeholder=\'$.attr("OP_TEMP_MAX") > 60\' >' + escHtml(this.propCondition) + '</textarea></div>';
        }

        if (tp === 'transform') {
          html += '<div style="border-top:1px solid var(--border);margin:0.5rem 0;padding-top:0.5rem;"><label style="color:var(--accent);">🔄 字段映射</label>'
            + '<label>领域模板</label><select id="tfTransformDomain"><option value="">-- 选择领域模板 --</option>';
          (this.domainModels||[]).forEach(function(dm){ html += '<option value="'+dm.id+'"'+(dm.id===self.propTransformDomainId?' selected':'')+'>'+escHtml(dm.name||dm.code)+'</option>'; });
          html += '</select>'
            + '<div style="display:flex;font-size:0.7rem;color:var(--text-dim);padding:0.2rem 0;"><span style="flex:1;">源字段</span><span style="width:20px;"></span><span style="flex:1;">目标字段</span><span style="width:24px;"></span></div>'
            + '<div id="tfMappingRows"></div>'
            + '<button id="tfMappingAdd" style="margin-top:0.3rem;padding:0.15rem 0.4rem;font-size:0.65rem;cursor:pointer;border:1px dashed var(--border);background:transparent;color:var(--text-dim);border-radius:3px;">+ 添加一行</button></div>';
        }

        if (tp === 'aggregate') {
          html += '<div style="border-top:1px solid var(--border);margin:0.5rem 0;padding-top:0.5rem;"><label style="color:var(--accent);">📈 聚合配置</label>'
            + '<label>聚合字段</label><input id="tfAggField" maxlength="50" placeholder="如 weight/price/count" value="' + escHtml(this.propAggField) + '">'
            + '<label>聚合方式</label><select id="tfAggMetric"><option value="count"'+(this.propAggMetric==='count'?' selected':'')+'>count 计数</option><option value="sum"'+(this.propAggMetric==='sum'?' selected':'')+'>sum 求和</option><option value="avg"'+(this.propAggMetric==='avg'?' selected':'')+'>avg 平均</option><option value="max"'+(this.propAggMetric==='max'?' selected':'')+'>max 最大</option><option value="min"'+(this.propAggMetric==='min'?' selected':'')+'>min 最小</option></select>'
            + '<label>分组字段（可选）</label><input id="tfAggGroupBy" maxlength="50" placeholder="如 category" value="' + escHtml(this.propAggGroupBy) + '"></div>';
        }

        if (tp === 'sink') {
          html += '<div style="border-top:1px solid var(--border);margin:0.5rem 0;padding-top:0.5rem;"><label style="color:var(--accent);">💾 落库配置（Memgraph）</label>'
            + '<label>领域模板</label><select id="tfSinkDomain"><option value="">-- 选择领域模板 --</option>';
          (this.domainModels||[]).forEach(function(dm){ html += '<option value="'+dm.id+'"'+(dm.id===self.propSinkDomainId?' selected':'')+'>'+escHtml(dm.name||dm.code)+'</option>'; });
          html += '</select>'
            + '<label>本体类型</label><select id="tfSinkOntType"><option value="M_ENTITY"'+(this.propSinkOntType==='M_ENTITY'?' selected':'')+'>M_ENTITY 实体</option><option value="M_BEHAVIOR"'+(this.propSinkOntType==='M_BEHAVIOR'?' selected':'')+'>M_BEHAVIOR 行为</option><option value="M_SCENE"'+(this.propSinkOntType==='M_SCENE'?' selected':'')+'>M_SCENE 场景</option><option value="M_QUALITY"'+(this.propSinkOntType==='M_QUALITY'?' selected':'')+'>M_QUALITY 质量</option></select>'
            + '<label>写入模式</label><select id="tfSinkMode"><option value="merge"'+(this.propSinkMode==='merge'?' selected':'')+'>merge 合并(推荐)</option><option value="create"'+(this.propSinkMode==='create'?' selected':'')+'>create 新建</option></select>'
            + '<label>字段映射（数据字段→Memgraph属性）</label><textarea id="tfSinkMapping" rows="5" placeholder=\'{"name":"name","OP_TEMP_MAX":"operate_temp_max"}\' >' + escHtml(this.propSinkMappingJson) + '</textarea></div>';
        }

        if (tp === 'agent') {
          html += '<div style="border-top:1px solid var(--border);margin:0.5rem 0;padding-top:0.5rem;"><label style="color:var(--accent);">🤖 LLM 配置</label>'
            + '<label>模型 ID（空=默认）</label><input id="tfAgentModel" maxlength="50" placeholder="留空用系统默认模型" value="' + escHtml(this.propAgentModel) + '">'
            + '<label>系统提示词</label><textarea id="tfAgentSysPrompt" rows="4" placeholder="你是数据分析助手...">' + escHtml(this.propAgentSystemPrompt) + '</textarea>'
            + '<label>温度 (0~1)</label><input id="tfAgentTemp" maxlength="5" placeholder="0" value="' + escHtml(this.propAgentTemp) + '">'
            + '<label>输出字段名</label><input id="tfAgentOutField" maxlength="50" value="' + escHtml(this.propAgentOutputField) + '"></div>';
        }

        if (tp === 'tool') {
          html += '<div style="border-top:1px solid var(--border);margin:0.5rem 0;padding-top:0.5rem;"><label style="color:var(--accent);">🔧 工具调用配置</label>'
            + '<label>工具名称</label><select id="tfToolName"><option value="">-- 选择工具 --</option><option value="search_knowledge_graph"'+(this.propToolName==='search_knowledge_graph'?' selected':'')+'>搜索知识图谱</option><option value="execute_cypher"'+(this.propToolName==='execute_cypher'?' selected':'')+'>执行 Cypher</option>';
          // 动态接口从 ontol_dynamic_api 表加载
          (this.dynFunctions||[]).forEach(function (fn) {
            html += '<option value="' + escHtml(fn.code||fn.name) + '"' + (self.propToolName === (fn.code||fn.name) ? ' selected' : '') + '>' + escHtml(fn.name||fn.code) + (fn.description ? ' — ' + escHtml(fn.description) : '') + '</option>';
          });
          html += '</select>'
            + '<label>工具参数 JSON</label><textarea id="tfToolArgs" rows="4" placeholder=\'{"keyword":"容器","cv":""}\' >' + escHtml(this.propToolArgsJson) + '</textarea></div>';
        }

        if (tp === 'router') {
          html += '<div style="border-top:1px solid var(--border);margin:0.5rem 0;padding-top:0.5rem;"><label style="color:var(--accent);">🔀 路由配置</label>'
            + '<label>DSL 条件（简单）</label><textarea id="tfRouterDsl" rows="2" placeholder=\'$.attr("confidence") > 0.8\' >' + escHtml(this.propRouterDsl) + '</textarea>'
            + '<label>多条件 JSON（复杂）</label><textarea id="tfRouterConds" rows="4" placeholder=\'[{"key":"confidence","op":">","value":0.8,"route_to":"通过"}]\' >' + escHtml(this.propRouterConditionsJson) + '</textarea></div>';
        }

        if (tp === 'approve') {
          html += '<div style="border-top:1px solid var(--border);margin:0.5rem 0;padding-top:0.5rem;"><label style="color:var(--accent);">✋ 审批配置</label>'
            + '<label>审批类型</label><input id="tfApproveType" maxlength="50" placeholder="如 manager_approve / data_review" value="' + escHtml(this.propApproveType) + '"></div>';
        }

        // ═══ 描述（通用） ═══
        html += '<label>描述</label><textarea id="tfDesc" rows="2" placeholder="可选">' + escHtml(this.propDesc) + '</textarea>'
          + '<div class="btn-row"><button class="del" id="tfDel">删除节点</button><button id="tfOk">确定</button></div>';

        var panel = $('#tfPropPanel');
        if (!panel.length) { panel = $('<div class="tf-prop-panel" id="tfPropPanel"></div>'); $('#tfCanvasWrap').append(panel); }
        panel.html(html).show();

        // 领域模板选择 → 自动填充下游字段
        function autoFillDomainFields(domainId, callback) {
          if (!domainId) return;
          Sys.Util.apiGet('/api/v1/domain-models/' + domainId + '/inherited-fields').then(function (d) {
            var fields = (d && d.fields) || [];
            if (fields.length) callback(fields);
          }).catch(function () {});
        }

        // transform: 领域模板绑定
        if (tp === 'transform') {
          $('#tfTransformDomain').on('change', function () {
            var did = $(this).val();
            self.propTransformDomainId = did;
            if (!did) return;
            autoFillDomainFields(did, function (fields) {
              var newList = fields.map(function (f) { return { src: f.code, dst: f.code }; });
              self.propMappingList = newList;
              renderMappingRows();
            });
          });

          var renderMappingRows = function () {
            var rs = '';
            (self.propMappingList || []).forEach(function (m, i) {
              rs += '<div style="display:flex;gap:0.3rem;margin-bottom:0.2rem;">'
                + '<input class="tfMapSrc" data-idx="' + i + '" style="flex:1;" maxlength="50" placeholder="源字段" value="' + escHtml(m.src) + '">'
                + '<span style="width:20px;text-align:center;line-height:2;color:var(--text-dim);">→</span>'
                + '<input class="tfMapDst" data-idx="' + i + '" style="flex:1;" maxlength="50" placeholder="目标字段" value="' + escHtml(m.dst) + '">'
                + '<button class="tfMapDel" data-idx="' + i + '" style="width:24px;padding:0;font-size:0.65rem;background:transparent;border:1px solid rgba(239,68,68,0.3);color:#ef4444;border-radius:3px;cursor:pointer;">✕</button></div>';
            });
            $('#tfMappingRows').html(rs);
            // 绑定输入事件
            $('.tfMapSrc').off('input').on('input', function () { var i = parseInt($(this).data('idx')); self.propMappingList[i].src = $(this).val(); });
            $('.tfMapDst').off('input').on('input', function () { var i = parseInt($(this).data('idx')); self.propMappingList[i].dst = $(this).val(); });
            $('.tfMapDel').off('click').on('click', function () { var i = parseInt($(this).data('idx')); self.propMappingList.splice(i, 1); if (!self.propMappingList.length) self.propMappingList = [{ src: '', dst: '' }]; renderMappingRows(); });
          };
          renderMappingRows();
          $('#tfMappingAdd').off('click').on('click', function () { self.propMappingList.push({ src: '', dst: '' }); renderMappingRows(); });
        }

        // sink: 领域模板绑定
        if (tp === 'sink') {
          $('#tfSinkDomain').on('change', function () {
            var did = $(this).val();
            self.propSinkDomainId = did;
            if (!did) return;
            autoFillDomainFields(did, function (fields) {
              var map = {};
              fields.forEach(function (f) { map[f.code] = f.code; });
              $('#tfSinkMapping').val(JSON.stringify(map, null, 2));
              self.propSinkMappingJson = JSON.stringify(map);
            });
          });
        }

        // OK 按钮
        $('#tfOk').off('click').on('click', function () {
          self.propLabel = $('#tfLabel').val();
          self.propDesc = $('#tfDesc').val();
          // 读各节点专属配置
          if (tp === 'sourceData') { var q = ($('#tfQuery').val()||'').trim(); if (/;/.test(q.replace(/''/g,'').replace(/'.*?'/g,''))) { alert('查询语句只允许单条SQL，不能包含分号'); return; } self.propDsId = ($('#tfDs').val()||''); self.propTableName = ($('#tfTable').val()||''); self.propQuery = q; self.propParams = ($('#tfParams').val()||''); }
          if (tp === 'filter') { self.propCondition = ($('#tfCondition').val()||''); }
          if (tp === 'transform') { /* list already synced via input events */ }
          if (tp === 'aggregate') { self.propAggField = ($('#tfAggField').val()||''); self.propAggMetric = ($('#tfAggMetric').val()||'count'); self.propAggGroupBy = ($('#tfAggGroupBy').val()||''); }
          if (tp === 'sink') { self.propSinkDomainId = ($('#tfSinkDomain').val()||''); self.propSinkOntType = ($('#tfSinkOntType').val()||'M_ENTITY'); self.propSinkMode = ($('#tfSinkMode').val()||'merge'); self.propSinkMappingJson = ($('#tfSinkMapping').val()||'{}'); }
          if (tp === 'transform') { self.propTransformDomainId = ($('#tfTransformDomain').val()||''); }
          if (tp === 'agent') { self.propAgentModel = ($('#tfAgentModel').val()||''); self.propAgentSystemPrompt = ($('#tfAgentSysPrompt').val()||''); self.propAgentTemp = ($('#tfAgentTemp').val()||'0'); self.propAgentOutputField = ($('#tfAgentOutField').val()||'response'); }
          if (tp === 'tool') { self.propToolName = ($('#tfToolName').val()||''); self.propToolArgsJson = ($('#tfToolArgs').val()||'{}'); }
          if (tp === 'router') { self.propRouterDsl = ($('#tfRouterDsl').val()||''); self.propRouterConditionsJson = ($('#tfRouterConds').val()||'[]'); }
          if (tp === 'approve') { self.propApproveType = ($('#tfApproveType').val()||''); }
          self.applyProps();
          panel.hide();
        });
        $('#tfDel').off('click').on('click', function () { self.deleteNode(); panel.hide(); });
      },

      applyProps: function () {
        if (!this.propNodeId) return;
        var nm = ALL_DEFS[this.propType] ? ALL_DEFS[this.propType].label : this.propType;
        var data = { label: this.propLabel || nm, nodeType: this.propType, description: this.propDesc || '' };
        var tp = this.propType;
        // 构造 config
        if (tp === 'sourceData') {
          var sp = {};
          try { if (this.propParams) sp = _cfg(this.propParams); } catch (e) {}
          data.config = { datasource_id: this.propDsId||'', table_name: this.propTableName||'', query: this.propQuery||'', params: sp };
        }
        if (tp === 'filter') { data.config = { condition: this.propCondition||'' }; }
        if (tp === 'transform') {
          var mapDict = {};
          (this.propMappingList||[]).forEach(function (m) { if (m.src && m.dst) mapDict[m.src] = m.dst; });
          data.config = { mapping: mapDict, domain_model_id: this.propTransformDomainId || '' };
        }
        if (tp === 'aggregate') { data.config = { field: this.propAggField||'', metric: this.propAggMetric||'count', group_by: this.propAggGroupBy||'' }; }
        if (tp === 'sink') { data.config = { ont_type: this.propSinkOntType||'M_ENTITY', mode: this.propSinkMode||'merge', field_mapping: _cfg(this.propSinkMappingJson), domain_model_id: this.propSinkDomainId || '' }; }
        if (tp === 'agent') { data.config = { llm_model: this.propAgentModel||'', system_prompt: this.propAgentSystemPrompt||'', temperature: parseFloat(this.propAgentTemp)||0, output_field: this.propAgentOutputField||'response' }; }
        if (tp === 'tool') { data.config = { tool_name: this.propToolName||'', tool_args: _cfg(this.propToolArgsJson) }; }
        if (tp === 'router') { data.config = { condition: this.propRouterDsl||'', conditions: _cfg(this.propRouterConditionsJson) }; }
        if (tp === 'approve') { data.config = { approve_type: this.propApproveType||'' }; }
        updateNode(this.propNodeId, data);
      },

      deleteNode: function () {
        if (this.propNodeId) { delNode(this.propNodeId); }
      }
    };
  });
});

// ═══════════ ReactFlow ═══════════
var RF = window.ReactFlow || {};
var nodeTypes = {};
['start','agent','tool','router','approve','end','sourceData','filter','transform','join','aggregate','sink'].forEach(function (t) { nodeTypes[t] = FlowNode; });

function FlowNode(_a) {
  var d = _a.data || {}, info = ALL_DEFS[d.nodeType] || { label: d.nodeType || 'Node', cls: 'agent', color: '#64748b' };
  return React.createElement('div', null,
    React.createElement(RF.Handle, { type: 'target', position: RF.Position.Left, className: 'tf-handle' }),
    React.createElement('div', { className: 'tf-node ' + info.cls, onClick: function () { var sb = window._tfSidebar; if (sb && sb.openProps) sb.openProps(_a); } },
      React.createElement('span', null, d.label || info.label),
      d.description ? React.createElement('span', { className: 'sub' }, d.description.slice(0, 30) + (d.description.length > 30 ? '...' : '')) : null
    ),
    React.createElement(RF.Handle, { type: 'source', position: RF.Position.Right, className: 'tf-handle' })
  );
}

function FlowApp() {
  var _n = React.useState([]), nodes = _n[0], sn = _n[1], _e = React.useState([]), edges = _e[0], se = _e[1];
  React.useEffect(function () { rfSetNodes = sn; rfSetEdges = se; if (pendingNodes) { setCanvas(pendingNodes, pendingEdges, pendingViewport); pendingNodes = null; } }, []);
  var onNodesChange = React.useCallback(function (c) { sn(function (nds) { return RF.applyNodeChanges(c, nds); }); }, []);
  var onEdgesChange = React.useCallback(function (c) { se(function (eds) { return RF.applyEdgeChanges(c, eds); }); }, []);
  var onConnect = React.useCallback(function (p) { se(function (eds) { return eds.concat([Object.assign({}, p, { id: 'e-' + Date.now() + '-' + Math.random().toString(36).slice(2, 6), type: 'smoothstep' })]); }); }, []);
  var onInit = React.useCallback(function (inst) { rfInst = inst; }, []);
  var onDragOver = React.useCallback(function (ev) { ev.preventDefault(); ev.dataTransfer.dropEffect = 'move'; }, []);
  var onEdgeClick = React.useCallback(function (ev, edge) {
    ev.stopPropagation();
    $('#tfEdgeMenu').remove();
    var wrap = document.getElementById('tfCanvasWrap');
    var rect = wrap ? wrap.getBoundingClientRect() : { left: 0, top: 0 };
    var menu = $('<div class="tf-prop-panel" id="tfEdgeMenu" style="left:' + (ev.clientX - rect.left - 50) + 'px;top:' + (ev.clientY - rect.top) + 'px;width:140px;padding:0.5rem;z-index:20;font-size:0.75rem;">'
      + '<button style="width:100%;padding:0.3rem;border:1px solid rgba(239,68,68,0.3);background:rgba(239,68,68,0.06);color:#ef4444;border-radius:4px;cursor:pointer;font-size:0.72rem;font-family:inherit;">🗑 删除连线</button></div>');
    menu.find('button').on('click', function () {
      se(function (eds) { return eds.filter(function (e) { return e.id !== edge.id; }); });
      menu.remove();
    });
    $('#tfCanvasWrap').append(menu);
    setTimeout(function () { $(document).one('click', function () { $('#tfEdgeMenu').remove(); }); }, 100);
  }, []);
  var onDrop = React.useCallback(function (ev) {
    ev.preventDefault(); var raw = ev.dataTransfer.getData('application/reactflow'); if (!raw) return;
    try { var item = JSON.parse(raw), pos = rfInst.screenToFlowPosition({ x: ev.clientX, y: ev.clientY }), nid = 'n-' + (++nodeSeq) + '-' + Date.now(), info = ALL_DEFS[item.nodeType] || { label: item.label || item.nodeType, cls: 'agent' };
      sn(function (nds) { return nds.concat([{ id: nid, type: item.nodeType, position: { x: pos.x - 50, y: pos.y - 16 }, data: { label: item.label || info.label, nodeType: item.nodeType, flowType: item.flowType || '04', description: '' } }]); });
      var tid = window._taskFlowId; if (tid) setTimeout(function () { doSaveFlow(tid).catch(function () {}); }, 300);
    } catch (e) {}
  }, []);
  return React.createElement(RF.ReactFlow, { nodes: nodes, edges: edges, nodeTypes: nodeTypes, onNodesChange: onNodesChange, onEdgesChange: onEdgesChange, onConnect: onConnect, onEdgeClick: onEdgeClick, onInit: onInit, onDragOver: onDragOver, onDrop: onDrop, deleteKeyCode: 'Delete', fitView: true, defaultEdgeOptions: { type: 'smoothstep', style: { stroke: '#8892b0', strokeWidth: 1.5 } } },
    React.createElement(RF.Controls, null), React.createElement(RF.MiniMap, { style: { width: 140, height: 90 } }), React.createElement(RF.Background, { color: 'rgba(0,212,255,0.04)', gap: 20 }));
}

// ═══════════ 画布操作 ═══════════
function setCanvas(nodes, edges, viewport) {
  if (!rfSetNodes || !rfSetEdges) return;
  var maxN = 0;
  nodes.forEach(function (n) { var m = (n.id || '').match(/n-(\d+)/); if (m) maxN = Math.max(maxN, parseInt(m[1])); });
  nodeSeq = maxN;
  // 迁移旧数据：source → src
  nodes.forEach(function (n) {
    if (n.type === 'source') n.type = 'sourceData';
    if (n.data && n.data.nodeType === 'source') n.data.nodeType = 'sourceData';
    if (!n.type) n.type = n.data ? n.data.nodeType || 'agent' : 'agent';
  });
  rfSetNodes(nodes); rfSetEdges(edges);
  if (rfInst && viewport) setTimeout(function () { rfInst.setViewport(viewport); }, 200);
}
function updateNode(nodeId, data) { if (!rfSetNodes) return; rfSetNodes(function (nds) { return nds.map(function (n) { if (n.id === nodeId) { n.data = Object.assign({}, n.data, data); n.type = data.nodeType || n.type; } return n; }); }); }
function delNode(nodeId) { if (!rfSetNodes || !rfSetEdges) return; rfSetNodes(function (nds) { return nds.filter(function (n) { return n.id !== nodeId; }); }); rfSetEdges(function (eds) { return eds.filter(function (e) { return e.source !== nodeId && e.target !== nodeId; }); }); }
function doSaveFlow(taskId) { var nodes = [], edges = [], vp = rfInst ? rfInst.getViewport() : null; if (rfInst) { nodes = rfInst.getNodes(); edges = rfInst.getEdges(); } return Sys.Util.apiPost('/api/v1/task-flows/' + taskId, { nodes: nodes.map(function (n) { var d = n.data || {}; return { node_id: n.id, node_type: d.nodeType || n.type || 'agent', flow_type: d.flowType || '04', position_x: n.position.x, position_y: n.position.y, label: d.label || '', node_data: d, style_config: n.style || {} }; }), edges: edges.map(function (e) { return { edge_id: e.id, source_node_id: e.source, target_node_id: e.target, source_handle: e.sourceHandle || '', target_handle: e.targetHandle || '', edge_type: e.type || 'default', edge_data: e.data || {}, style_config: e.style || {} }; }), viewport: vp ? { x: vp.x, y: vp.y, zoom: vp.zoom } : null }); }

// ── 显示执行结果 ──
function showExeResult(exe) { var nodes = exe.node_executions || []; var rows = ''; nodes.forEach(function (nr) { var st = nr.status === 2 ? '✅' : (nr.status === 3 ? '❌' : '⏳'); var msg = nr.msg || ''; var errCls = nr.status === 3 ? 'color:#f59e0b;' : ''; rows += '<tr><td>' + st + '</td><td><b>' + escHtml(nr.label||'') + '</b><br><span style="font-size:0.6rem;' + errCls + '">' + escHtml(msg) + '</span></td><td style="font-size:0.62rem;max-width:180px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">' + escHtml(JSON.stringify(nr.result||{}).substring(0,150)) + '</td></tr>'; }); var h = '<div class="tf-prop-panel" id="tfExePanel" style="top:48px;width:480px;"><h3>📊 执行结果 | ' + (exe.status===1?'成功':'失败') + '</h3><table style="width:100%;font-size:0.7rem;color:var(--text-dim);"><thead><tr><th></th><th>节点 / 信息</th><th>result</th></tr></thead><tbody>' + rows + '</tbody></table><div class="btn-row" style="margin-top:0.6rem;"><button onclick="$(\'#tfExePanel\').remove()">关闭</button></div></div>'; $('#tfExePanel').remove(); $('#tfCanvasWrap').append(h); }

// ═══════════ 启动 ═══════════
var pendingNodes = null, pendingEdges = null, pendingViewport = null;
var _origSC = setCanvas;
setCanvas = function (n, e, v) { if (!rfSetNodes || !rfSetEdges) { pendingNodes = n; pendingEdges = e; pendingViewport = v; return; } _origSC(n, e, v); };
(function boot() { if (!RF.ReactFlow || !window.React || !window.ReactDOM) { setTimeout(boot, 200); return; } var root = document.getElementById('tfRoot'); if (!root) { setTimeout(boot, 100); return; } var App = React.createElement(FlowApp); if (ReactDOM.createRoot) { ReactDOM.createRoot(root).render(App); setTimeout(function () { if (pendingNodes) { setCanvas(pendingNodes, pendingEdges, pendingViewport); pendingNodes = null; } }, 200); } else { ReactDOM.render(App, root); setTimeout(function () { if (pendingNodes) { setCanvas(pendingNodes, pendingEdges, pendingViewport); pendingNodes = null; } }, 100); } $('.tf-palette-item[draggable]').on('dragstart', function (ev) { var $el = $(this); ev.originalEvent.dataTransfer.setData('application/reactflow', JSON.stringify({ nodeType: $el.data('nt'), flowType: $el.data('ft'), label: $el.data('lb') })); ev.originalEvent.dataTransfer.effectAllowed = 'move'; }); })();
