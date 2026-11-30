/**
 * 推理边卡片共享渲染 — 前后端统一格式
 * 格式见 REASON_CARD_INFO.md: {source, relation, target, status, blocked_by}
 * status: "02"=通过, "04"=阻断（同 copy_data_status_const）
 *
 * 用法:
 *   ReasonerCards.render(containerEl, edgeCards, metaEl, logs)
 *   ReasonerCards.renderFromResult(reasonerResultStr, metaEl)
 */
var ReasonerCards = {
    PASSED: "02",
    BLOCKED: "04",

    _labels: {
        snowflake_id: "SF", name: "名称", ontoL_description: "说明",
        ontoL_impact_oneself: "自检", ontoL_impacted_by: "影响",
        ontoL_precondition_msg: "前置", ontoL_execution_msg: "执行",
        ontoL_copy_state: "状态", copy_version: "副本",
        rel_type: "类型", relation_name: "中文名",
        ontoL_condition_msg: "条件",
    },

    _row: function(k, v, color) {
        var s = String(v||""); if (!s) return "";
        if (s.length > 120) s = s.substring(0,120)+"...";
        return '<div class="cr-row"><span class="cr-k" style="color:'+(color||"var(--text-dim)")+';">'
            + escHtml(this._labels[k]||k) + '</span>: ' + escHtml(s) + '</div>';
    },

    /** 渲染单条边卡片 */
    card: function(ec) {
        var s = ec.source||{}, r = ec.relation||{}, t = ec.target||{};
        var ok = ec.status !== this.BLOCKED;
        var border = ok ? "rgba(16,185,129,0.35)" : "rgba(239,68,68,0.45)";
        var hd = ok ? "#10b981" : "#ef4444";
        var badge = ok ? "✓ 通过" : ("✕ 阻断"+(ec.blocked_by?" ("+escHtml(ec.blocked_by)+")":""));

        var h = '<div class="icard" style="border-color:'+border+'">';
        h += '<div class="icard-hd" style="color:'+hd+'">🔗 '
            + escHtml(s.name||"?")+' → '+escHtml(r.rel_type||r.name||"?")+' → '+escHtml(t.name||"?")
            + ' <span style="font-weight:400;font-size:0.65rem;opacity:0.8;">'+badge+'</span></div>';

        // 源节点
        h += '<div class="cr-sec cr-sec-src"><div class="cr-sec-hd">📦 源: '+escHtml(s.name||"?")+'</div>';
        for (var k in this._labels) { if (k in {rel_type:1,relation_name:1,ontoL_condition_msg:1}) continue; h += this._row(k, s[k], "#f59e0b"); }
        h += '</div>';

        // 边
        h += '<div class="cr-sec cr-sec-rel"><div class="cr-sec-hd">🔗 '+escHtml(r.rel_type||r.name||"?")+'</div>';
        h += this._row("rel_type", r["rel_type"], "#10b981");
        h += this._row("relation_name", r["relation_name"], "#10b981");
        h += this._row("ontoL_description", r["ontoL_description"], "#10b981");
        h += this._row("ontoL_impacted_by", r["ontoL_impacted_by"], "#10b981");
        h += this._row("ontoL_condition_msg", r["ontoL_condition_msg"], "#10b981");
        h += this._row("ontoL_execution_msg", r["ontoL_execution_msg"], "#10b981");
        h += this._row("ontoL_copy_state", r["ontoL_copy_state"], "#10b981");
        h += '</div>';

        // 目标
        h += '<div class="cr-sec cr-sec-tgt"><div class="cr-sec-hd">📦 目标: '+escHtml(t.name||"?")+'</div>';
        for (var k2 in this._labels) { if (k2 in {rel_type:1,relation_name:1,ontoL_condition_msg:1}) continue; h += this._row(k2, t[k2], "#60a5fa"); }
        h += '</div>';

        h += '<details style="margin-top:0.3rem;"><summary style="font-size:0.65rem;color:var(--text-dim);">📋 原始JSON</summary>'
            + '<pre style="font-size:0.6rem;max-height:120px;overflow:auto;">'+escHtml(JSON.stringify(ec,null,2))+'</pre></details>';
        return h+'</div>';
    },

    /** 渲染推理日志行列表 → HTML 字符串 */
    _logsHtml: function(logs) {
        if (!logs || !logs.length) return '<div class="rp-empty">无推理日志</div>';
        var h = '<div class="cr-log" style="font-family:monospace;font-size:0.62rem;line-height:1.55;">';
        // 遍历每条日志，按内容语义着色（错误红/成功绿/步骤标题琥珀/链接蓝/默认灰）
        for (var i = 0; i < logs.length; i++) {
            var l = String(logs[i] || "");
            var color = /[⚠失败阻断不通过]/.test(l) ? "#f87171"
                : /[✅通过完成]/.test(l) ? "#4ade80"
                : /═/.test(l) ? "#f59e0b"
                : /^[📏🔗📐]/.test(l) ? "#60a5fa"
                : "var(--text-dim)";
            var bold = /═/.test(l) ? "font-weight:700;" : "";
            h += '<div class="cr-log-line" style="padding:0.08rem 0;color:'+color+';'+bold+'word-break:break-all;white-space:pre-wrap;border-bottom:1px solid rgba(255,255,255,0.03);">'
                + '<span style="opacity:0.4;margin-right:0.35rem;">'+i+'</span>'
                + escHtml(l) + '</div>';
        }
        return h + '</div>';
    },

    /** 批量渲染 edgeCards → container（含推理日志，与卡片并列切换展示） */
    render: function(containerEl, edgeCards, metaEl, logs) {
        var html = "", passed = 0, blocked = 0;
        for (var i = 0; i < edgeCards.length; i++) {
            if (edgeCards[i].status === this.BLOCKED) blocked++; else passed++;
            html += this.card(edgeCards[i]);
        }
        if (metaEl) $(metaEl).text(edgeCards.length+" 条推理链"+(blocked?" / 通过"+passed+" / 阻断"+blocked:""));

        logs = logs || [];
        var cardsHtml = html || '<div class="rp-empty">无推理结果</div>';

        // 有推理日志时顶部加「卡片/日志」切换栏，默认展示卡片；无日志时只渲染卡片
        if (logs.length) {
            var tabStyle = 'flex:1;padding:0.3rem 0.5rem;font-size:0.68rem;border-radius:6px;'
                + 'border:1px solid var(--border);background:var(--bg-card);color:var(--text);cursor:pointer;';
            $(containerEl).html(
                '<div class="cr-tabs" style="display:flex;gap:0.4rem;margin-bottom:0.5rem;flex-shrink:0;">'
                + '<button type="button" class="cr-tab cr-tab-cards cr-tab-active" style="'+tabStyle+'border-color:var(--accent);color:var(--accent);">📇 卡片 '+edgeCards.length+'</button>'
                + '<button type="button" class="cr-tab cr-tab-logs" style="'+tabStyle+'">📋 日志 '+logs.length+'</button>'
                + '</div>'
                + '<div class="cr-pane cr-pane-cards">'+cardsHtml+'</div>'
                + '<div class="cr-pane cr-pane-logs" style="display:none;">'+this._logsHtml(logs)+'</div>');

            // 切换栏点击事件 — 卡片/日志互斥展示
            var $cont = $(containerEl);
            $cont.off('click.crTab', '.cr-tab').on('click.crTab', '.cr-tab', function() {
                var showLogs = $(this).hasClass('cr-tab-logs');
                $cont.find('.cr-tab').removeClass('cr-tab-active')
                    .css({borderColor:'var(--border)', color:'var(--text)'});
                $(this).addClass('cr-tab-active')
                    .css({borderColor:'var(--accent)', color:'var(--accent)'});
                $cont.find('.cr-pane-cards').toggle(!showLogs);
                $cont.find('.cr-pane-logs').toggle(showLogs);
            });
        } else {
            $(containerEl).html(cardsHtml);
        }
    },

    /** 从 call_reasoner 返回的 JSON 字符串直接渲染到 #inferCards */
    renderFromResult: function(rawStr) {
        var data;
        try { data = JSON.parse(rawStr); } catch(e) {
            $('#inferCards').html('<div class="rp-empty" style="color:#ef4444;">JSON 解析失败</div>');
            return;
        }
        var edgeCards = data.edge_cards || [];
        var logs = data.log || [];
        this.render(document.getElementById('inferCards'), edgeCards, document.getElementById('inferMeta'), logs);
    }
};
