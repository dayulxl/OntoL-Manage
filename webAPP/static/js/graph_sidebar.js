/**
 * 通用图编辑器侧边栏 — 5 页面共用。
 * 节点/边详情 + 血缘关系。
 */
var _addEdgeNodes = []; // 创建关系时的候选节点列表（全局共享）

const GraphSidebar = (function () {
    'use strict';

    // ═══ 常量 ═══
    const NODE_BASIC_KEYS = ['snowflake_id','name','code','ont_type','create_time','update_time','source_id','copy_version','copy_state','inference_state'];
    const EDGE_BASIC_KEYS = ['snowflake_id','type','create_time','update_time','source_id','target_id','copy_version'];
    const LABELS = { ontoGroup:'🔧 本体属性', dynamicGroup:'📝 动态属性', loading:'⏳ 加载属性...' };

    // ═══ DOM ═══
    const _el = document.getElementById('sidebar');
    const _body = document.getElementById('sidebarBody');
    const _footer = document.getElementById('sidebarFooter');
    const _ontoKeysCache = {};

    function _moveBtnRowToFooter() {
        if (!_body || !_footer) return;
        var $rows = $(_body).find('.btn-row');
        if ($rows.length > 0) {
            var $last = $rows.last();
            _footer.innerHTML = $last.html();
            _footer.style.display = 'flex';
            $rows.remove();
        } else {
            _footer.innerHTML = ''; _footer.style.display = 'none';
        }
    }

    function _label(code) {
        if (typeof FieldLabels !== 'undefined' && FieldLabels.isLoaded) return FieldLabels.getName(code);
        return code;
    }

    function _labelHtml(code) {
        var name = _label(code);
        return '<div style="display:flex;flex-direction:column;gap:0.05rem;">'
            + '<span style="font-size:0.55rem;color:var(--text-dim);opacity:0.5;line-height:1;">' + escHtml(code) + '</span>'
            + '<span style="font-size:0.72rem;color:var(--text);line-height:1.2;">' + escHtml(name) + '</span></div>';
    }


    return {
        get body() { return _body; },
        get footer() { return _footer; },
        get NODE_BASIC_KEYS() { return NODE_BASIC_KEYS; },
        get EDGE_BASIC_KEYS() { return EDGE_BASIC_KEYS; },
        get LABELS() { return LABELS; },
        label: _label,

        // ═══ ontoProps ═══
        getOntoKeys: async function(modelId) {
            if (!modelId) return new Set();
            if (_ontoKeysCache[modelId]) return _ontoKeysCache[modelId];
            try {
                var resp = await fetch('/api/v1/ontology-models/' + encodeURIComponent(modelId) + '/inherited-fields');
                var data = await resp.json();
                _ontoKeysCache[modelId] = new Set((data.fields||[]).map(function(f) { return f.code; }));
                return _ontoKeysCache[modelId];
            } catch (_) { return new Set(); }
        },
        getTechKeys: async function(ontType) { return await this.getOntoKeys(ontType); },

        // 拉取指定模型的继承字段列表（沿 ontol_parent_id 上溯合并），返回 fields 数组
        fetchInheritedFields: async function(modelId) {
            var resp = await fetch('/api/v1/ontology-models/' + encodeURIComponent(modelId) + '/inherited-fields');
            if (!resp.ok) throw new Error(await resp.text());
            return (await resp.json()).fields || [];
        },

        // ═══ 属性分组 ═══
        classifyProps: function(flatProps, basicKeys, ontoKeySet) {
            var basicP = {}, ontoP = {}, dynP = {}, used = new Set();
            for (var i = 0; i < basicKeys.length; i++) { var k = basicKeys[i]; if (k in flatProps) { basicP[k] = flatProps[k]; used.add(k); } }
            for (var k in flatProps) { if (used.has(k)) continue; if (k.startsWith('ontoL_')) { ontoP[k] = flatProps[k]; used.add(k); } }
            for (var k in flatProps) { if (!used.has(k)) dynP[k] = flatProps[k]; }
            return { basicProps: basicP, ontoProps: ontoP, dynamicProps: dynP };
        },

        // ═══ 渲染组件 ═══
        renderNodeBasic: function(container, basicProps) {
            var labelMap = {snowflake_id:'雪花ID',name:'名称',code:'编码',ont_type:'本体类型',source_id:'原始节点',copy_version:'副本',create_time:'创建时间',update_time:'修改时间'};
            var html = '<div style="background:rgba(0,212,255,0.04);padding:0.6rem;border-radius:6px;margin-bottom:0.6rem;font-size:0.78rem;">';
            ['snowflake_id','name','code','ont_type','source_id','copy_version','create_time','update_time'].forEach(function(k) {
                if (!(k in basicProps)) return;
                var v = basicProps[k];
                if (k === 'create_time' || k === 'update_time') v = typeof v === 'number' ? new Date(v*1000).toISOString().replace('T',' ').substring(0,19) : String(v||'—');
                html += '<div><b style="color:var(--text-dim);">' + (labelMap[k]||k) + ':</b> ' + escHtml(String(v!=null?v:'—')) + '</div>';
            });
            container.insertAdjacentHTML('beforeend', html + '</div>');
        },

        renderEdgeBasic: function(container, basicProps, edgeMeta) {
            edgeMeta = edgeMeta || {};
            var typeLabel = edgeMeta.type || basicProps.type || '';
            var ct = basicProps.create_time;
            var ctStr = ct ? (typeof ct==='number' ? new Date(ct*1000).toISOString().replace('T',' ').substring(0,19) : String(ct).substring(0,19)) : '—';
            var html = '<div style="background:rgba(0,212,255,0.04);padding:0.6rem 0.7rem;border-radius:6px;margin-bottom:0.6rem;font-size:0.78rem;">'
                + '<div style="display:flex;align-items:center;gap:0.5rem;margin-bottom:0.4rem;">'
                + (typeLabel ? '<span style="font-size:0.82rem;font-weight:600;color:var(--accent);">' + escHtml(typeLabel) + '</span>' : '')
                + '<span style="font-size:0.68rem;color:var(--text-dim);">#' + escHtml(String(basicProps.snowflake_id||edgeMeta.edgeId||'—')) + '</span></div>'
                + '<div style="display:flex;align-items:center;gap:0.5rem;margin-bottom:0.3rem;padding:0.35rem 0.5rem;background:rgba(0,0,0,0.15);border-radius:4px;font-size:0.76rem;">'
                + '<span style="color:#f59e0b;font-weight:600;">' + escHtml(edgeMeta.sourceName||'?') + '</span>'
                + '<span style="color:var(--text-dim);">→</span>'
                + '<span style="color:#22c55e;font-weight:600;">' + escHtml(edgeMeta.targetName||'?') + '</span></div>';
            // 基础字段全部展示 — 已展示的 snowflake_id/type/create_time 跳过
            var _labelMap = {snowflake_id:'雪花ID',type:'类型',source_id:'原始边',target_id:'目标边',copy_version:'副本',create_time:'创建时间',update_time:'修改时间'};
            var _skip = {snowflake_id:1, type:1, create_time:1};
            Object.keys(basicProps).forEach(function(_k) {
                if (_skip[_k]) return;
                var _v = basicProps[_k];
                if (_k === 'update_time') _v = typeof _v === 'number' ? new Date(_v*1000).toISOString().replace('T',' ').substring(0,19) : String(_v||'—');
                html += '<div style="font-size:0.65rem;color:var(--text-dim);padding:0.1rem 0;">' + (_labelMap[_k]||_k) + ': ' + escHtml(String(_v!=null?_v:'—')) + '</div>';
            });
            html += '<div style="font-size:0.65rem;color:var(--text-dim);opacity:0.7;">创建: ' + escHtml(ctStr) + '</div></div>';
            container.insertAdjacentHTML('beforeend', html);
        },

        renderOntoProps: function(container, ontoProps, editable) {
            var keys = Object.keys(ontoProps); if (!keys.length) return;
            var html = '<details style="margin-bottom:0.6rem;font-size:0.72rem;">'
                + '<summary style="color:var(--text-dim);cursor:pointer;padding:0.2rem 0;">' + LABELS.ontoGroup + ' (' + keys.length + '项)</summary>'
                + '<div id="ontoPropsContainer" style="padding:0.2rem 0 0 0.6rem;border-left:2px solid var(--border);margin-top:0.2rem;">';
            keys.forEach(function(k) {
                var v = ontoProps[k], labelH = _labelHtml(k);
                if (editable) {
                    html += '<div class="onto-prop-row" style="display:flex;gap:0.3rem;margin-bottom:0.25rem;align-items:center;">'
                        + '<span style="color:var(--text-dim);min-width:100px;font-size:0.68rem;flex-shrink:0;">' + labelH + '</span>'
                        + '<input type="text" class="onto-val" data-onto-key="' + escHtml(k) + '" value="' + escHtml(String(v!=null?v:'')) + '" style="flex:1;font-size:0.72rem;padding:0.2rem 0.35rem;background:var(--bg-input);border:1px solid var(--border);border-radius:3px;color:var(--text);outline:none;" /></div>';
                } else {
                    html += '<div style="display:flex;gap:0.3rem;margin-bottom:0.1rem;">'
                        + '<span style="color:var(--text-dim);min-width:100px;font-size:0.68rem;">' + labelH + '</span>'
                        + '<span style="color:#9ca18c;font-size:0.68rem;word-break:break-all;">' + escHtml(String(v!=null?v:'—')) + '</span></div>';
                }
            });
            container.insertAdjacentHTML('beforeend', html + '</div></details>');
        },

        renderDynamicProps: function(container, dynamicProps, editable) {
            var keys = Object.keys(dynamicProps);
            var html = '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:0.3rem;">'
                + '<span style="font-size:0.78rem;color:var(--text-dim);">' + LABELS.dynamicGroup + ' (' + keys.length + '项)</span>';
            if (editable) html += '<button onclick="GraphSidebar.addDynamicRow()" style="font-size:0.65rem;padding:0.1rem 0.5rem;border:1px solid var(--accent);border-radius:3px;background:rgba(0,212,255,0.08);color:var(--accent);cursor:pointer;">＋ 添加</button>';
            html += '</div>';
            if (!keys.length) { html += '<p style="color:#9ca18c;font-size:0.78rem;">无动态属性</p>'; }
            else {
                html += '<div id="dynamicPropsContainer" style="max-height:300px;overflow-y:auto;">';
                keys.forEach(function(k) {
                    var v = dynamicProps[k];
                    if (editable) {
                        html += '<div class="dyn-prop-row" style="display:flex;gap:0.3rem;margin-bottom:0.3rem;align-items:center;">'
                            + '<span style="min-width:80px;font-size:0.72rem;color:var(--text);flex-shrink:0;">' + escHtml(_label(k)) + '</span>'
                            + '<input type="text" class="dyn-key" value="' + escHtml(k) + '" placeholder="属性名" style="flex:1;min-width:0;font-size:0.72rem;padding:0.25rem 0.4rem;background:var(--bg-input);border:1px solid var(--border);border-radius:3px;color:var(--text);outline:none;" />'
                            + '<input type="text" class="dyn-val" value="' + escHtml(String(v!=null?v:'')) + '" placeholder="属性值" style="flex:1;min-width:0;font-size:0.72rem;padding:0.25rem 0.4rem;background:var(--bg-input);border:1px solid var(--border);border-radius:3px;color:var(--text);outline:none;" />'
                            + '<button onclick="$(this).closest(\'.dyn-prop-row\').remove()" style="flex:0 0 auto;font-size:0.7rem;padding:0.1rem 0.4rem;border:1px solid rgba(239,68,68,0.3);border-radius:3px;background:transparent;color:#ef4444;cursor:pointer;">✕</button></div>';
                    } else {
                        html += '<div style="display:flex;gap:0.3rem;margin-bottom:0.15rem;font-size:0.72rem;">'
                            + '<span style="color:#f59e0b;min-width:100px;">' + _labelHtml(k) + '</span>'
                            + '<span style="color:var(--text);word-break:break-all;">' + escHtml(String(v!=null?v:'—')) + '</span></div>';
                    }
                });
                html += '</div>';
            }
            container.insertAdjacentHTML('beforeend', html);
        },

        addDynamicRow: function() {
            var $c = $('#dynamicPropsContainer'); if (!$c.length) return;
            $c.append('<div class="dyn-prop-row" style="display:flex;gap:0.3rem;margin-bottom:0.3rem;align-items:center;">'
                + '<span style="min-width:80px;font-size:0.72rem;color:var(--text-dim);flex-shrink:0;">—</span>'
                + '<input type="text" class="dyn-key" value="" placeholder="属性名" style="flex:1;min-width:0;font-size:0.72rem;padding:0.25rem 0.4rem;background:var(--bg-input);border:1px solid var(--border);border-radius:3px;color:var(--text);outline:none;" />'
                + '<input type="text" class="dyn-val" value="" placeholder="属性值" style="flex:1;min-width:0;font-size:0.72rem;padding:0.25rem 0.4rem;background:var(--bg-input);border:1px solid var(--border);border-radius:3px;color:var(--text);outline:none;" />'
                + '<button onclick="$(this).closest(\'.dyn-prop-row\').remove()" style="flex:0 0 auto;font-size:0.7rem;padding:0.1rem 0.4rem;border:1px solid rgba(239,68,68,0.3);border-radius:3px;background:transparent;color:#ef4444;cursor:pointer;">✕</button>');
        },

        collectDynamicProps: function() {
            var r = {};
            document.querySelectorAll('#dynamicPropsContainer .dyn-prop-row').forEach(function(row) {
                var k = row.querySelector('.dyn-key')?.value?.trim(), v = row.querySelector('.dyn-val')?.value?.trim();
                if (k) r[k] = v;
            });
            document.querySelectorAll('#ontoPropsContainer .onto-prop-row').forEach(function(row) {
                var inp = row.querySelector('.onto-val');
                if (inp) r[inp.getAttribute('data-onto-key')] = inp.value.trim();
            });
            console.log('[collectDynamicProps] result:', JSON.stringify(r));
            return r;
        },

        /**
         * 点击节点详情的属性值 → 弹出通用编辑框，确认后把新值回填到该属性显示。
         * 值暂存在 span 的 data-value 属性里，最终由 saveNodeProps 读取提交。
         * @param {HTMLElement} el 被点击的属性值 span（含 data-key / data-label / data-value）
         */
        editPropValue: function(el) {
            var key = el.getAttribute('data-key') || el.getAttribute('data-tech-key') || '';
            var label = el.getAttribute('data-label') || key;
            var curVal = el.getAttribute('data-value');
            if (curVal === null || curVal === undefined) curVal = el.textContent || '';
            // 移除已有弹窗，避免重复叠加
            var old = document.getElementById('propEditModal');
            if (old) old.remove();
            var modal = document.createElement('div');
            modal.id = 'propEditModal';
            modal.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,0.65);z-index:500;display:flex;align-items:center;justify-content:center;';
            modal.innerHTML =
                '<div style="background:var(--bg-modal);border:1px solid var(--border-glow);border-radius:10px;padding:1.2rem;max-width:520px;width:92%;box-shadow:0 8px 40px rgba(0,0,0,0.5);">'
                + '<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:0.8rem;">'
                + '<h4 style="margin:0;color:var(--text);font-size:0.9rem;">✏️ 编辑属性</h4>'
                + '<button id="propEditClose" style="background:none;border:none;color:var(--text-dim);font-size:1.2rem;cursor:pointer;line-height:1;">✕</button></div>'
                + '<div style="color:var(--text-dim);font-size:0.72rem;margin-bottom:0.4rem;">' + escHtml(label) + ' <code style="color:var(--accent);">' + escHtml(key) + '</code></div>'
                + '<textarea id="propEditInput" rows="4" style="width:100%;resize:vertical;background:var(--bg-input);border:1px solid var(--border);border-radius:6px;color:var(--text);font-size:0.8rem;padding:0.5rem;outline:none;box-sizing:border-box;font-family:inherit;">' + escHtml(curVal) + '</textarea>'
                + '<div style="text-align:right;margin-top:0.9rem;display:flex;gap:0.5rem;justify-content:flex-end;">'
                + '<button id="propEditCancel" style="font-size:0.75rem;padding:0.35rem 0.9rem;border:1px solid var(--border);background:transparent;color:var(--text-dim);border-radius:4px;cursor:pointer;">取消</button>'
                + '<button id="propEditSave" style="font-size:0.75rem;padding:0.35rem 0.9rem;background:var(--accent);color:#000;font-weight:600;border:none;border-radius:4px;cursor:pointer;">确定</button>'
                + '</div></div>';
            document.body.appendChild(modal);
            var input = document.getElementById('propEditInput');
            // 关闭弹窗（不写回）
            var close = function() { modal.remove(); };
            // 确认：把新值回填到属性值 span，并做高亮提示
            var save = function() {
                var newVal = input.value;
                el.setAttribute('data-value', newVal);
                el.textContent = newVal;
                el.style.color = '#22c55e';
                modal.remove();
            };
            document.getElementById('propEditSave').onclick = save;
            document.getElementById('propEditCancel').onclick = close;
            document.getElementById('propEditClose').onclick = close;
            // Ctrl/Cmd+Enter 保存、Esc 取消
            input.addEventListener('keydown', function(e) {
                if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); save(); }
                if (e.key === 'Escape') close();
            });
            // 点击蒙层关闭（不写回）
            modal.addEventListener('click', function(e) { if (e.target === modal) close(); });
            input.focus();
            var len = input.value.length; input.setSelectionRange(len, len);
        },

        /** 节点详情「＋ 添加」按钮 → 新增一行业务属性（值可点击编辑），通用于所有页面 */
        addBizPropRow: function() {
            var container = document.getElementById('propRows');
            if (!container) return;
            var div = document.createElement('div');
            div.style.cssText = 'display:flex;gap:0.3rem;margin-bottom:0.3rem;align-items:center;';
            div.innerHTML =
                '<span style="min-width:80px;font-size:0.72rem;color:var(--text-dim);flex-shrink:0;">—</span>'
                + '<input class="prop-key" placeholder="属性名" value="" style="flex:1;min-width:0;font-size:0.72rem;padding:0.25rem 0.4rem;background:var(--bg-input);border:1px solid var(--border);border-radius:3px;color:var(--text);outline:none;" />'
                + '<span class="prop-val" data-key="" data-label="新属性" data-value="" onclick="GraphSidebar.editPropValue(this)" style="flex:1;min-width:0;font-size:0.72rem;padding:0.25rem 0.4rem;background:var(--bg-input);border:1px dashed var(--border);border-radius:3px;color:var(--text-dim);cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">点击编辑值</span>'
                + '<button onclick="$(this).closest(&quot;div&quot;).remove()" style="flex:0 0 auto;font-size:0.7rem;padding:0.1rem 0.4rem;border:1px solid rgba(239,68,68,0.3);border-radius:3px;background:transparent;color:#ef4444;cursor:pointer;">✕</button>';
            container.appendChild(div);
        },

        // ═══════════════════════════════════════════
        //  节点详情 — 通用渲染（5 页面共用）
        //  页签: 📋 节点详情 | 🔗 血缘关系
        // ═══════════════════════════════════════════

        renderNodeDetail: async function(node, opts) {
            var o = opts || {}, n = node, props = n.data?.props || {};
            var _l = GraphSidebar.label;
            var clMap = {name:'名称',code:'编码',ont_type:'本体类型',create_time:'创建时间',update_time:'修改时间'};
            var _cl = function(k) { return clMap[k] || _l(k); };

            await FieldLabels.ready;
            var ont = props.ont_type || n.data?.labelType || '';
            var techSet = ont ? (await GraphSidebar.getTechKeys(ont).catch(function(){ return new Set(); })) : new Set();
            var fOrder = Array.from(techSet);

            var seen = new Set(), ordered = [];
            for (var i = 0; i < fOrder.length; i++) { var fk = fOrder[i]; if (props.hasOwnProperty(fk) && !seen.has(fk)) { ordered.push(fk); seen.add(fk); } }
            for (var k in props) { if (!seen.has(k)) ordered.push(k); }

            var protectedP = [], techE = [], bizE = [];
            for (var i = 0; i < ordered.length; i++) {
                var kk = ordered[i], vv = props[kk];
                if (NODE_BASIC_KEYS.indexOf(kk) >= 0) { if (kk !== 'id' && kk !== 'type') protectedP.push([kk, vv]); }
                else if (kk.startsWith('ontoL_')) techE.push([kk, vv]);
                else bizE.push([kk, vv]);
            }
            // 记录原始业务属性 keys，供 saveNodeProps 计算被删除的字段（remove_keys）
            GraphSidebar._origBizKeys = bizE.map(function(e) { return e[0]; });

            // ── 标题：仅节点详情 ──
            var hdrTabs = '<span class="hdr-tab active" data-tab="detail" onclick="GraphSidebar._switchHdr(this.dataset.tab)" style="cursor:pointer;color:var(--accent);">📋 节点详情</span>';
            GraphSidebar.setTitle(hdrTabs);

            // ── 内容 ──
            var sfVal = n.data?.snowflakeId || props.snowflake_id || n.id;
            var h = '<label>雪花 ID</label><input value="' + escHtml(String(sfVal)) + '" readonly />'
                + '<label>图内 ID</label><input value="' + escHtml(String(n.id)) + '" readonly style="font-size:0.7rem;color:var(--text-dim);" />'
                + '<label>标签</label><input value="' + escHtml(n.data?.labelType || '') + '" readonly />';
            for (var pi = 0; pi < protectedP.length; pi++) {
                var pk = protectedP[pi][0], pv = protectedP[pi][1];
                h += '<label>' + escHtml(_cl(pk)) + '</label>'
                    + '<input id="detail_' + pk + '" value="' + escHtml(String(pv ?? '')) + '" ' + (pk === 'name' ? '' : 'readonly style="background:var(--bg-input);cursor:not-allowed;"') + ' />';
            }
            // 业务属性 + 本体属性 + 历史页签
            h += '<div id="detailContent">';
            h += '<div class="sb-tabs" style="display:flex;gap:0;margin:0.6rem 0 0.4rem;border-bottom:2px solid var(--border);">'
                + '<div class="sb-tab active" data-tab="biz" onclick="GraphSidebar._t2(this.dataset.tab)" style="padding:0.35rem 0.8rem;cursor:pointer;font-size:0.75rem;color:var(--accent);border-bottom:2px solid var(--accent);margin-bottom:-2px;">📋 业务属性</div>';
            if (techE.length) h += '<div class="sb-tab" data-tab="tech" onclick="GraphSidebar._t2(this.dataset.tab)" style="padding:0.35rem 0.8rem;cursor:pointer;font-size:0.75rem;color:var(--text-dim);">🔧 本体属性 (' + techE.length + ')</div>';
            if (typeof loadNodeHistory === 'function') h += '<div class="sb-tab" data-tab="hist" onclick="GraphSidebar._t2(this.dataset.tab)" style="padding:0.35rem 0.8rem;cursor:pointer;font-size:0.75rem;color:var(--text-dim);">📜 历史</div>';
            h += '</div>';
            h += '<div id="tabBiz"><div style="display:flex;justify-content:space-between;align-items:center;margin:0.4rem 0 0.2rem;">'
                + '<span style="font-size:0.78rem;color:var(--text-dim);">业务属性</span>'
                + '<button onclick="GraphSidebar.addBizPropRow()" style="font-size:0.7rem;padding:0.1rem 0.4rem;">＋ 添加</button></div><div id="propRows">';
            for (var bi = 0; bi < bizE.length; bi++) {
                var bk = bizE[bi][0], bv = bizE[bi][1];
                // 属性值改为点击弹出编辑框（span 存值 + data-value），键名仍为内联输入框便于改名
                h += '<div style="display:flex;gap:0.3rem;margin-bottom:0.3rem;align-items:center;">'
                    + '<span style="min-width:80px;font-size:0.72rem;color:var(--text);flex-shrink:0;">' + escHtml(_l(bk)) + '</span>'
                    + '<input class="prop-key" placeholder="属性名" value="' + escHtml(bk) + '" style="flex:1;min-width:0;font-size:0.72rem;padding:0.25rem 0.4rem;background:var(--bg-input);border:1px solid var(--border);border-radius:3px;color:var(--text);outline:none;" />'
                    + '<span class="prop-val" data-key="' + escHtml(bk) + '" data-label="' + escHtml(_l(bk)) + '" data-value="' + escHtml(String(bv ?? '')) + '" onclick="GraphSidebar.editPropValue(this)" style="flex:1;min-width:0;font-size:0.72rem;padding:0.25rem 0.4rem;background:var(--bg-input);border:1px solid var(--border);border-radius:3px;color:var(--text);cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">' + escHtml(String(bv ?? '')) + '</span>'
                    + '<button onclick="$(this).closest(&quot;div&quot;).remove()" style="flex:0 0 auto;font-size:0.7rem;padding:0.1rem 0.4rem;">✕</button></div>';
            }
            h += '</div></div>';
            if (techE.length) {
                h += '<div id="tabTech" style="display:none;">';
                for (var ti = 0; ti < techE.length; ti++) {
                    var tk = techE[ti][0], tv = techE[ti][1];
                    // 本体属性值改为点击弹出编辑框（span 存值 + data-value）
                    h += '<div style="display:flex;gap:0.3rem;margin-bottom:0.3rem;align-items:center;">'
                        + '<span style="color:var(--text-dim);min-width:110px;font-size:0.72rem;">' + escHtml(_l(tk)) + '</span>'
                        + '<span data-tech-key="' + escHtml(tk) + '" data-label="' + escHtml(_l(tk)) + '" data-value="' + escHtml(String(tv ?? '')) + '" onclick="GraphSidebar.editPropValue(this)" style="flex:1;min-width:0;background:var(--bg-input);border:1px solid var(--border);color:var(--text);font-size:0.72rem;padding:0.15rem 0.3rem;border-radius:3px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">' + escHtml(String(tv ?? '')) + '</span></div>';
                }
                h += '</div>';
            }
            if (typeof loadNodeHistory === 'function') h += '<div id="tabHist" style="display:none;font-size:0.7rem;color:var(--text-dim);text-align:center;padding:0.5rem;">加载中...</div>';
            h += '</div>'; // detailContent

            // ── 按钮 ──
            var saveFn = o.saveFn || 'GraphSidebar.saveNodeProps';
            var deleteFn = o.deleteFn || "GraphSidebar.deleteFromCanvas('node','" + n.id + "')";
            h += '<div style="height:1px;background:var(--border);margin:0.6rem 0;"></div>'
                + '<div class="btn-row"><button onclick="' + saveFn + '(\'' + n.id + '\')" style="background:var(--accent);color:#000;font-weight:600;">💾 保存</button>'
                + '<button onclick="' + deleteFn + '" style="border-color:#ef4444;color:#ef4444;">🗑 删除</button></div>';

            var s = typeof sidebarContent !== 'undefined' ? sidebarContent : $('#sidebarContent')[0];
            if (s) s.innerHTML = h;
            if (typeof loadNodeHistory === 'function') loadNodeHistory(n.id);
            GraphSidebar._lNodeId = n.id;
        },

        // ═══ 边详情 ═══
        renderEdgeDetail: async function(edge, srcName, tgtName, opts) {
            var o = opts || {}, e = edge, eProps = e.data?.props || e.data?.properties || e.properties || {};
            var relType = eProps.type || e.data?.type || e.data?.label || e.label || '关联';
            srcName = srcName || '#' + e.source; tgtName = tgtName || '#' + e.target;

            GraphSidebar.setTitle('📎 关系详情');

            // 关系类型 — 有下拉数据就渲染 select，否则 input
            var relTypeInput;
            var relTypes = (typeof schemaData !== 'undefined' && schemaData.relationship_types?.length)
                ? schemaData.relationship_types : null;
            if (relTypes) {
                relTypeInput = '<select id="viewEdgeType" style="width:100%;margin-bottom:0.6rem;font-size:0.78rem;padding:0.35rem 0.5rem;background:var(--bg-input);border:1px solid var(--border);border-radius:4px;color:var(--text);outline:none;">'
                    + relTypes.map(function(t) {
                        var zh = t.name || '';
                        var code = t.code;
                        var sel = code === relType ? ' selected' : '';
                        return '<option value="' + code + '"' + sel + '>' + (zh ? zh + ' — ' : '') + code + '</option>';
                    }).join('')
                    + '</select>';
            } else {
                relTypeInput = '<input id="viewEdgeType" type="text" placeholder="边类型" value="' + escHtml(relType) + '" '
                    + 'style="width:100%;margin-bottom:0.6rem;font-size:0.78rem;padding:0.35rem 0.5rem;background:rgba(0,212,255,0.04);border:1px solid var(--border);border-radius:4px;color:var(--text);outline:none;" />';
            }

            var h = '<div id="propsArea" style="color:var(--text-dim);font-size:0.8rem;text-align:center;padding:0.5rem;">' + LABELS.loading + '</div>'
                + '<label>关系类型</label>'
                + relTypeInput;
            if (!o.readOnly) {
                // afterSaveEdge / afterDeleteEdge: 保存/删除后刷新逻辑（各页面传 JS 代码字符串）
                var afterSaveEdge = o.afterSaveEdge || '';
                var afterDeleteEdge = o.afterDeleteEdge || '';
                h += '<div class="btn-row" style="margin-top:0.8rem;">'
                    + '<button onclick="GraphSidebar.saveEdgeProps(\'' + e.id + '\').then(function(){' + afterSaveEdge + '})" style="background:var(--accent);color:#000;font-weight:600;">💾 保存</button>'
                    + '<button onclick="GraphSidebar.switchToInsertNode()">边上插节点</button>'
                    + '<button onclick="GraphSidebar.deleteEdge(\'' + e.id + '\', function(){' + afterDeleteEdge + '})" style="border-color:#ef4444;color:#ef4444;">删除</button></div>';
            }

            var s = typeof sidebarContent !== 'undefined' ? sidebarContent : $('#sidebarContent')[0];
            if (s) s.innerHTML = h;

            await FieldLabels.ready;
            var ontoKeySet = await GraphSidebar.getOntoKeys('R_ROOT').catch(function() { return new Set(); });
            var groups = GraphSidebar.classifyProps(eProps, EDGE_BASIC_KEYS, ontoKeySet);
            var area = document.getElementById('propsArea');
            if (!area) return;
            area.innerHTML = '';
            GraphSidebar.renderEdgeBasic(area, groups.basicProps, { edgeId: e.id, sourceName: srcName, targetName: tgtName, type: relType });
            GraphSidebar.renderOntoProps(area, groups.ontoProps, !o.readOnly);
            GraphSidebar.renderDynamicProps(area, groups.dynamicProps, !o.readOnly);
        },

        // ═══ 标题页签：仅节点详情 ═══
        _switchHdr: function(tab) {
            $('.hdr-tab').css('color', 'var(--text-dim)');
            $('.hdr-tab[data-tab="' + tab + '"]').css('color', 'var(--accent)');
            var s = typeof sidebarContent !== 'undefined' ? sidebarContent : $('#sidebarContent')[0];
            if (!s) return;
            if (tab === 'detail') {
                if (GraphSidebar._savedDetail) { s.innerHTML = GraphSidebar._savedDetail; GraphSidebar._savedDetail = null; }
            }
        },

        // ═══ 内部页签：业务属性 / 本体属性 / 历史 ═══
        _t2: function(tab) {
            var tabs = { biz:'tabBiz', tech:'tabTech', hist:'tabHist' };
            for (var t in tabs) {
                $('#' + tabs[t])[t === tab ? 'show' : 'hide']();
                $('.sb-tab[data-tab="' + t + '"]').css({
                    color: t === tab ? 'var(--accent)' : 'var(--text-dim)',
                    borderBottomColor: t === tab ? 'var(--accent)' : 'transparent'
                });
            }
            if (tab === 'hist' && typeof loadNodeHistory === 'function') loadNodeHistory(GraphSidebar._lNodeId);
        },


        // ═══ 侧边栏 ═══
        _lNodeId: null,
        open: function() { _el.classList.add('open'); },
        close: function() {
            _el.classList.remove('open','wide');
            if (_footer) { _footer.innerHTML = ''; _footer.style.display = 'none'; }
            $('#sidebarTitle').text('');
        },
        setTitle: function(title) { $('#sidebarTitle').html(title); },
        /** 关闭侧边栏 */
        close: function() {
            $('#sidebar').removeClass('open').removeClass('wide');
            $('#sidebarFooter').empty().hide();
            if (typeof selectedNode !== 'undefined') selectedNode = null;
            if (typeof selectedEdge !== 'undefined') selectedEdge = null;
        },
        /**
         * 画布 CRUD 设计原则：
         *   增删改节点/边 → 只动画布局部（_setNodes/_setEdges fn），不走 loadAndRender
         *   搜索/过滤/重置     → 全量刷新画布
         */
        /** 保存节点属性 — 只传表单里改过的字段，后端 SET += 合并，不丢原有字段 */
        saveNodeProps: async function(nodeId) {
            var props = {};
            // 读取 name
            var nameEl = document.getElementById('detail_name');
            if (nameEl) props.name = nameEl.value.trim();
            // 收集旧容器动态属性（空值不传，不覆盖原有字段）
            var dynProps = GraphSidebar.collectDynamicProps ? GraphSidebar.collectDynamicProps() : {};
            for (var dk in dynProps) { if (dynProps[dk] !== '') props[dk] = dynProps[dk]; }
            // 收集旧容器本体属性（空值不传）
            var ontoContainer = document.getElementById('ontoPropsContainer');
            if (ontoContainer) {
                $(ontoContainer).find('.onto-prop-row').each(function() {
                    var k = $(this).find('.onto-prop-key').text().trim();
                    var v = $(this).find('input').val();
                    if (k && v !== '') props[k] = v;
                });
            }
            // 收集新容器 #propRows 业务属性（renderNodeDetail 路径）— 值取自 span 的 data-value
            var propRows = document.getElementById('propRows');
            var currentBizKeys = [];
            if (propRows) {
                $(propRows).find('div').each(function() {
                    var keyInput = $(this).find('.prop-key');
                    var valEl = $(this).find('.prop-val');
                    if (keyInput.length && valEl.length) {
                        var k = keyInput.val().trim();
                        var v = valEl.attr('data-value');
                        if (v === undefined) v = valEl.text().trim();
                        if (k) { props[k] = v; currentBizKeys.push(k); }
                    }
                });
            }
            // 收集新容器 #tabTech 本体属性（renderNodeDetail 路径）— 值取自 span 的 data-value
            var tabTech = document.getElementById('tabTech');
            if (tabTech) {
                $(tabTech).find('[data-tech-key]').each(function() {
                    var k = $(this).attr('data-tech-key');
                    var v = $(this).attr('data-value');
                    if (v === undefined) v = $(this).text().trim();
                    if (k) props[k] = v;
                });
            }
            // 名称必填校验
            if (!props.name) { alert('名称不能为空'); return; }
            // 计算被删除的业务字段（原始业务 keys - 当前保留 keys），显式传 remove_keys
            var removeKeys = [];
            if (GraphSidebar._origBizKeys && GraphSidebar._origBizKeys.length) {
                removeKeys = GraphSidebar._origBizKeys.filter(function(k) { return currentBizKeys.indexOf(k) < 0; });
            }
            console.log('[saveNodeProps] sending:', JSON.stringify(props), 'removeKeys:', JSON.stringify(removeKeys));
            try {
                // 调 API 保存（SET n += $p 只覆盖传入字段）
                await GraphCRUD.updateNode(nodeId, props, removeKeys);
                // 更新画布节点名
                if (typeof _setNodes === 'function') {
                    _setNodes(function(prev) {
                        return prev.map(function(n) {
                            if (String(n.id) === String(nodeId)) {
                                return { ...n, data: { ...n.data, label: props.name, props: { ...n.data.props, ...props } } };
                            }
                            return n;
                        });
                    });
                }
                GraphSidebar.close();
            } catch(e) { alert('保存失败: ' + e.message); }
        },

        fixFooter: function() { _moveBtnRowToFooter(); },

        // ═══ [DEPRECATED] ═══
        get STandARD_EDGE_PROPS() {
            return [{key:'ontoL_validationType',value:'Strong',desc:'规则级别'},{key:'ontoL_execution',value:'',desc:'动态函数编码'},{key:'ontoL_description',value:'',desc:'说明描述'},{key:'ontoL_llm_message',value:'',desc:'LLM推理说明'}];
        },
        get STandARD_EDGE_KEYS() { return new Set(['ontoL_validationType','ontoL_execution','ontoL_description','ontoL_llm_message']); },
        get NODE_CORE_KEYS() { return NODE_BASIC_KEYS; },

        addEdgePropRow: function(key, val, placeholder) {
            var $c = $('#edgePropsContainer'); if (!$c.length) return;
            $c.append('<div class="edge-prop-row" style="display:flex;gap:0.3rem;margin-bottom:0.3rem;align-items:center;">'
                + '<input type="text" class="ep-key" value="' + escHtml(key||'') + '" placeholder="属性名" style="flex:1;font-size:0.72rem;padding:0.25rem 0.4rem;background:rgba(0,212,255,0.04);border:1px solid var(--border);border-radius:3px;color:var(--text);outline:none;" />'
                + '<span style="color:var(--text-dim);font-size:0.6rem;">=</span>'
                + '<input type="text" class="ep-val" value="' + escHtml(val||'') + '" placeholder="' + (placeholder||'') + '" style="flex:2;font-size:0.72rem;padding:0.25rem 0.4rem;background:rgba(0,212,255,0.04);border:1px solid var(--border);border-radius:3px;color:var(--text);outline:none;" />'
                + '<button onclick="$(this).closest(\'.edge-prop-row\').remove()" style="font-size:0.6rem;padding:0.15rem 0.35rem;border:1px solid rgba(239,68,68,0.3);border-radius:3px;background:transparent;color:#ef4444;cursor:pointer;">✕</button>');
        },
        resetEdgeProps: function() {
            var $c = $('#edgePropsContainer'); if (!$c.length) return;
            $c.empty(); var self = this;
            this.STandARD_EDGE_PROPS.forEach(function(p) { self.addEdgePropRow(p.key,p.value,p.desc); });
        },
        /** 保存边属性 — 全系统唯一实现。收集动态+本体属性，处理类型变更（delete+create），关闭侧边栏。 */
        saveEdgeProps: async function(edgeId, copeVersionId, afterSave) {
            var props = this.collectDynamicProps();
            // 边类型
            var typeEl = document.getElementById('viewEdgeType');
            var newType = typeEl?.value?.trim();
            if (newType) props.type = newType;
            // 副本模式：自动从全局 copeModeId 注入 copy_version
            var cvId = copeVersionId || (typeof copeModeId !== 'undefined' ? copeModeId : '');
            if (cvId) props.copy_version = cvId;
            // 旧类型（用于判断是否需要 delete+create）
            var oldType = (typeof selectedEdge !== 'undefined' && selectedEdge)
                ? (selectedEdge.data?.type || selectedEdge.data?.label || selectedEdge.label || '') : '';
            try {
                await GraphCRUD.updateEdge(edgeId, props);
                // 类型变化 → 删旧建新（边类型在 Memgraph 中是 type(r)，只能删了重建）
                if (newType && newType !== oldType && typeof selectedEdge !== 'undefined' && selectedEdge) {
                    var srcId = selectedEdge.source;
                    var tgtId = selectedEdge.target;
                    await GraphCRUD.deleteEdge(edgeId);
                    var createProps = Object.assign({}, props);
                    await GraphCRUD.createEdge(srcId, tgtId, newType, createProps);
                }
                this.close();
                if (afterSave) afterSave();
            } catch(e) { alert('保存失败: ' + e.message); }
        },
        /** 删除边 — 确认后调 GraphCRUD 删除，关闭侧边栏。 */
        deleteEdge: async function(edgeId, afterDeleteEdge) {
            if (!confirm('确定删除此关系？')) return;
            try {
                await GraphCRUD.deleteEdge(edgeId);
                this.close();
                if (afterDeleteEdge) afterDeleteEdge();
            } catch(e) { alert('删除失败: ' + e.message); }
        },
        /** 切换到边上插入节点模式 */
        switchToInsertNode: function() {
            if (typeof selectedEdge === 'undefined' || !selectedEdge) {
                alert('请先在画布上点击选中一条边');
                return;
            }
            if (typeof sidebarMode !== 'undefined') sidebarMode = 'insert-node';
            if (typeof renderSidebar === 'function') renderSidebar();
        },
        /** 创建边（老式表单） — 从 #edgeSource/#edgeTarget/#edgeType/#edgePropsContainer 读取 */

        /** 加载候选节点列表 → 填充边创建表单下拉框（各页面 addEdgeSidebar 统一入口） */
        prepareAddEdgeSidebar: async function() {
            typeof selectedNode !== 'undefined' && (selectedNode = null);
            typeof selectedEdge !== 'undefined' && (selectedEdge = null);
            if (typeof sidebarMode !== 'undefined') sidebarMode = 'add-edge';
            if (typeof openSidebar === 'function') openSidebar();
            try {
                var url = '/api/v1/ontology/nodes?limit=500';
                // 按当前数据模式过滤（base=原始、copy=副本、all=全量；未定义默认原始），跟工具栏一致
                var _dataMode = typeof currentDataMode !== 'undefined' ? currentDataMode : 'base';
                if (_dataMode === 'base') url += '&base_only=true';
                else if (_dataMode === 'copy') url += '&copy_only=true';
                if (typeof ontoFilter !== 'undefined' && ontoFilter && ontoFilter.filter) {
                    var sel = ontoFilter.filter.getSelected();
                    if (sel.length) url += '&ont_type=' + encodeURIComponent(sel.join(','));
                }
                var resp = await fetch(url);
                if (!resp.ok) throw new Error(await resp.text());
                var results = await resp.json();
                _addEdgeNodes = results;
                if (typeof renderSidebar === 'function') renderSidebar();
            } catch(e) { alert('加载节点列表失败: ' + e.message); }
        },

        createEdge: async function(afterCreateEdge) {
            var srcId = document.getElementById('edgeSource')?.value;
            var tgtId = document.getElementById('edgeTarget')?.value;
            var relType = document.getElementById('edgeType')?.value?.trim() || 'R_CONTAINS';
            if (!srcId || !tgtId) { alert('请选择源实体和目标实体'); return; }
            if (srcId === tgtId) { alert('源实体和目标实体不能相同'); return; }
            var props = {};
            // 收集老式表单属性
            document.querySelectorAll('#edgePropsContainer .edge-prop-row').forEach(function(row) {
                var k = row.querySelector('.ep-key')?.value?.trim();
                var v = row.querySelector('.ep-val')?.value?.trim();
                if (k) props[k] = v;
            });
            // 副本模式
            if (typeof copeModeId !== 'undefined' && copeModeId) props.copy_version = copeModeId;
            try {
                var newEdge = await GraphCRUD.createEdge(srcId, tgtId, relType, props);
                this.close();
                // 直接添加到画布，不刷新全页
                if (typeof _setEdges === 'function') {
                    _setEdges(function(prev) {
                        var flowEdge = { id: String(newEdge.id), source: String(srcId), target: String(tgtId), type: 'smoothstep', markerEnd: { type: 'arrowclosed', color: '#64748b' }, style: { stroke: '#64748b' }, data: { type: newEdge.type, props: newEdge.properties || {} } };
                        return prev.concat(flowEdge);
                    });
                }
            } catch(e) { alert('创建关系失败: ' + e.message); }
        },
        /** 边上插入节点 — 创建中间节点 + 上下端连线 + 删除原边 */
        insertNodeOnEdge: async function(afterInsertNode) {
            if (typeof selectedEdge === 'undefined' || !selectedEdge) { alert('请先选中一条边'); return; }
            var upperRel = document.getElementById('upperRelType')?.value?.trim() || 'R_CONTAINS';
            var lowerRel = document.getElementById('lowerRelType')?.value?.trim() || 'R_CONTAINS';
            var midLabel = document.getElementById('midLabel')?.value?.trim();
            var midName = document.getElementById('midName')?.value?.trim();
            var midCode = document.getElementById('midCode')?.value?.trim();
            if (!midName) { alert('请输入新节点名称'); return; }
            // 收集节点属性
            var props = {};
            if (midName) props.name = midName;
            if (midCode) props.code = midCode;
            document.querySelectorAll('#propRows .prop-key').forEach(function(inp) {
                var k = inp.value?.trim();
                var v = inp.closest('div')?.querySelector('.prop-val')?.value?.trim() || '';
                if (k) props[k] = v;
            });
            var midOntSel = document.getElementById('midOntType');
            if (midOntSel && midOntSel.value) props.ont_type = midOntSel.value;
            // 副本模式
            var edgeProps = {};
            if (typeof copeModeId !== 'undefined' && copeModeId) {
                edgeProps.copy_version = copeModeId;
                props.copy_version = copeModeId;
            }
            try {
                var newNode = await GraphCRUD.createNode(midLabel || 'Entity', props);
                var midId = newNode.id;
                await GraphCRUD.createEdge(selectedEdge.source, midId, upperRel, edgeProps);
                await GraphCRUD.createEdge(midId, selectedEdge.target, lowerRel, edgeProps);
                await GraphCRUD.deleteEdge(selectedEdge.id);
                this.close();
                if (afterInsertNode) afterInsertNode();
            } catch(e) { alert('插入节点失败: ' + e.message); }
        },

        /** 画布就地删除节点/边 — 调 GraphCanvas API+画布移除一步到位 */
        deleteFromCanvas: function(type, id, afterDelete) {
            var isNode = type === 'node';
            var label = isNode ? '节点' : '边';
            if (!confirm('确定删除该' + label + '？' + (isNode ? ' 将同时移除关联的边。' : ''))) return;
            var fn = isNode ? GraphCanvas.deleteNode : GraphCanvas.deleteEdge;
            fn.call(GraphCanvas, id).then(function() {
                GraphSidebar.close();
                if (afterDelete) afterDelete();
            }).catch(function(e) { alert('删除失败: ' + e.message); });
        },
    };
})();
