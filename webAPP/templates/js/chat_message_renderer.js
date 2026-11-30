(function (global) {
    'use strict';

    function escapeHtml(value) {
        return String(value == null ? '' : value).replace(/&/g, '&amp;').replace(/</g, '&lt;')
            .replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    }

    function splitTableRow(line) {
        var trimmed = line.trim();
        if (trimmed.startsWith('|')) trimmed = trimmed.slice(1);
        if (trimmed.endsWith('|')) trimmed = trimmed.slice(0, -1);
        return trimmed.split('|').map(function (cell) { return cell.trim(); });
    }

    function isTableSeparator(line) {
        return /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line);
    }

    function render(source) {
        var blocks = [];
        var inlines = [];
        var text = escapeHtml(source).replace(/```([\w+-]*)\n?([\s\S]*?)```/g, function (_, language, code) {
            var label = language ? language.toLowerCase() : 'text';
            blocks.push('<div class="ai-md-code-block"><div class="ai-md-code-header"><span>' + label +
                '</span><button type="button" class="ai-md-copy" aria-label="复制代码">复制</button></div><pre><code>' +
                code.replace(/^\n|\n$/g, '') + '</code></pre></div>');
            return '\u0000B' + (blocks.length - 1) + '\u0000';
        });

        function inline(value) {
            value = value.replace(/`([^`\n]+)`/g, function (_, code) {
                inlines.push('<code>' + code + '</code>');
                return '\u0000I' + (inlines.length - 1) + '\u0000';
            });
            value = value.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,
                '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
            return value.replace(/(\*\*|__)(.+?)\1/g, '<strong>$2</strong>')
                .replace(/(\*|_)([^*_\n]+?)\1/g, '<em>$2</em>').replace(/~~(.+?)~~/g, '<s>$1</s>');
        }

        var output = [], paragraph = [], listType = '', lines = text.split('\n');
        function flushParagraph() {
            if (paragraph.length) { output.push('<p>' + paragraph.map(inline).join('<br>') + '</p>'); paragraph = []; }
        }
        function closeList() {
            if (listType) { output.push('</' + listType + '>'); listType = ''; }
        }

        for (var index = 0; index < lines.length; index += 1) {
            var line = lines[index], heading = line.match(/^(#{1,6})\s+(.+)$/);
            var unordered = line.match(/^\s*[-*+]\s+(.+)$/), ordered = line.match(/^\s*\d+[.)]\s+(.+)$/), quote = line.match(/^>\s?(.*)$/);
            if (/^\u0000B\d+\u0000$/.test(line)) {
                flushParagraph(); closeList(); output.push(line);
            } else if (index + 1 < lines.length && line.includes('|') && isTableSeparator(lines[index + 1])) {
                flushParagraph(); closeList();
                var headers = splitTableRow(line), rows = [];
                index += 2;
                while (index < lines.length && lines[index].includes('|') && lines[index].trim()) { rows.push(splitTableRow(lines[index])); index += 1; }
                index -= 1;
                output.push('<div class="ai-md-table-wrap"><table><thead><tr>' + headers.map(function (cell) { return '<th>' + inline(cell) + '</th>'; }).join('') +
                    '</tr></thead><tbody>' + rows.map(function (row) { return '<tr>' + headers.map(function (_, cellIndex) { return '<td>' + inline(row[cellIndex] || '') + '</td>'; }).join('') + '</tr>'; }).join('') + '</tbody></table></div>');
            } else if (heading) {
                flushParagraph(); closeList(); var level = Math.min(heading[1].length + 1, 6); output.push('<h' + level + '>' + inline(heading[2]) + '</h' + level + '>');
            } else if (/^\s*((\*|_|-)\s*){3,}$/.test(line)) {
                flushParagraph(); closeList(); output.push('<hr>');
            } else if (unordered || ordered) {
                flushParagraph(); var nextList = unordered ? 'ul' : 'ol';
                if (listType !== nextList) { closeList(); listType = nextList; output.push('<' + listType + '>'); }
                output.push('<li>' + inline((unordered || ordered)[1]) + '</li>');
            } else if (quote) {
                flushParagraph(); closeList(); output.push('<blockquote>' + inline(quote[1]) + '</blockquote>');
            } else if (!line.trim()) {
                flushParagraph(); closeList();
            } else {
                closeList(); paragraph.push(line);
            }
        }
        flushParagraph(); closeList();
        return output.join('').replace(/\u0000([BI])(\d+)\u0000/g, function (_, kind, tokenIndex) {
            return (kind === 'B' ? blocks : inlines)[Number(tokenIndex)] || '';
        });
    }

    function installStyles() {
        if (document.getElementById('aiMarkdownStyles')) return;
        var style = document.createElement('style');
        style.id = 'aiMarkdownStyles';
        style.textContent = '.ai-markdown,.msg .content.ai-markdown{white-space:normal;word-break:break-word}.ai-markdown>*:first-child{margin-top:0}.ai-markdown>*:last-child{margin-bottom:0}.ai-markdown p{margin:.5rem 0}.ai-markdown h2,.ai-markdown h3,.ai-markdown h4,.ai-markdown h5,.ai-markdown h6{margin:.95rem 0 .4rem;line-height:1.4;color:inherit}.ai-markdown h2{font-size:1.12rem}.ai-markdown h3{font-size:1.02rem}.ai-markdown h4,.ai-markdown h5,.ai-markdown h6{font-size:.95rem}.ai-markdown ul,.ai-markdown ol{margin:.5rem 0;padding-left:1.4rem}.ai-markdown li+li{margin-top:.22rem}.ai-markdown blockquote{margin:.65rem 0;padding:.3rem .75rem;border-left:3px solid var(--accent,#2563eb);color:var(--text-dim,#64748b);background:rgba(37,99,235,.06)}.ai-markdown code{padding:.1rem .3rem;border-radius:3px;color:#9d174d;background:#fdf2f8;font-family:Consolas,monospace;font-size:.85em}.ai-markdown a{color:var(--accent,#2563eb);text-decoration:underline}.ai-markdown hr{margin:.85rem 0;border:0;border-top:1px solid var(--border,#dbe3ee)}.ai-md-code-block{margin:.7rem 0;overflow:hidden;border:1px solid var(--border,#334155);border-radius:6px;background:#172033}.ai-md-code-header{display:flex;align-items:center;justify-content:space-between;padding:.3rem .55rem;color:#aebbd0;background:#202b40;font-family:Consolas,monospace;font-size:.7rem}.ai-md-copy{padding:.18rem .4rem;color:#dce7f8;background:transparent;border:1px solid #53627c;border-radius:3px;cursor:pointer;font:inherit}.ai-md-copy:hover{background:#334155}.ai-md-code-block pre{margin:0;padding:.75rem;overflow:auto;color:#e2e8f0;background:transparent;line-height:1.55}.ai-md-code-block pre code{padding:0;color:inherit;background:transparent}.ai-md-table-wrap{max-width:100%;margin:.7rem 0;overflow:auto;border:1px solid var(--border,#dbe3ee);border-radius:5px}.ai-md-table-wrap table{width:100%;border-collapse:collapse;font-size:.88em}.ai-md-table-wrap th,.ai-md-table-wrap td{padding:.45rem .6rem;text-align:left;vertical-align:top;border-bottom:1px solid var(--border,#dbe3ee)}.ai-md-table-wrap th{font-weight:600;background:rgba(37,99,235,.06)}.ai-md-table-wrap tr:last-child td{border-bottom:0}';
        document.head.appendChild(style);
    }

    document.addEventListener('click', function (event) {
        var button = event.target.closest('.ai-md-copy');
        if (!button || !navigator.clipboard) return;
        var code = button.closest('.ai-md-code-block').querySelector('code');
        navigator.clipboard.writeText(code ? code.textContent : '').then(function () {
            button.textContent = '已复制';
            setTimeout(function () { button.textContent = '复制'; }, 1500);
        });
    });

    installStyles();
    global.ChatMessageRenderer = { render: render, escapeHtml: escapeHtml };
}(window));
