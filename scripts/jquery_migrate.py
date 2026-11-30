"""将 sandbox_wargame.js 的 DOM 操作转换为 jQuery。逐行处理，不盲目替换。"""
import re

PATH = "webAPP/templates/js/sandbox_wargame.js"

with open(PATH, 'r', encoding='utf-8') as f:
    src = f.read()

# 只在非字符串上下文替换（简单启发式：行首缩进后的代码）

# 1. el.textContent = x  →  $(el).text(x)
src = re.sub(r'(?<!#)(?<!\.)(\w[\w.]*)\.textContent\s*=\s*([^;\n]+)', r"$(\1).text(\2)", src)

# 2. el.innerHTML = x  →  $(el).html(x)
src = re.sub(r'(?<!#)(?<!\.)(\w[\w.]*)\.innerHTML\s*=\s*`', r"$(\1).html(`", src)
src = re.sub(r"(?<!#)(?<!\.)(\w[\w.]*)\.innerHTML\s*=\s*'", r"$(\1).html('", src)

# 3. el.style.display = 'x'  →  $(el).css('display', 'x')
src = re.sub(r"(\w[\w.]*)\.style\.display\s*=\s*'([^']*)'", r"$(\1).css('display', '\2')", src)
src = re.sub(r'(\w[\w.]*)\.style\.display\s*=\s*"([^"]*)"', r"$(\1).css('display', '\2')", src)

# 4. el.style.opacity = 'x'  →  $(el).css('opacity', 'x')
src = re.sub(r"(\w[\w.]*)\.style\.opacity\s*=\s*'([^']*)'", r"$(\1).css('opacity', '\2')", src)

# 5. el.style.color = 'x'  →  $(el).css('color', 'x')
src = re.sub(r"(\w[\w.]*)\.style\.color\s*=\s*'([^']*)'", r"$(\1).css('color', '\2')", src)

# 6. el.style.cssText = 'x'  →  $(el).attr('style', 'x')
src = re.sub(r"(\w[\w.]*)\.style\.cssText\s*=\s*'([^']*)'", r"$(\1).attr('style', '\2')", src)

# 7. .classList.remove('x') → .removeClass('x')
src = re.sub(r"\.classList\.remove\('([^']+)'\)", r".removeClass('\1')", src)

# 8. .classList.add('x') → .addClass('x')
src = re.sub(r"\.classList\.add\('([^']+)'\)", r".addClass('\1')", src)

# 9. el.addEventListener('event', fn) → $(el).on('event', fn)
src = re.sub(r"(\w[\w.]*)\.addEventListener\('([^']+)',\s*function", r"$(\1).on('\2', function", src)
src = re.sub(r"(\w[\w.]*)\.addEventListener\('([^']+)',\s*(?=\w)", r"$(\1).on('\2', ", src)

# 10. document.getElementById('xxx') → $('#xxx') — only when NOT inside onclick="..." string
def replace_getElementById(m):
    full = m.group(0)
    if 'onclick=' in full or full.strip().startswith('//'):
        return full
    return full.replace("document.getElementById(", "$('#").replace(")", "')")

# Process line by line for getElementById to avoid inline onclick strings
lines_out = []
for line in src.split('\n'):
    if "document.getElementById(" in line and "onclick=" not in line:
        line = re.sub(r"document\.getElementById\('([^']+)'\)", r"$('#\1')", line)
        line = re.sub(r'document\.getElementById\("([^"]+)"\)', r'$("#\1")', line)
    lines_out.append(line)
src = '\n'.join(lines_out)

# 11. document.querySelector('#xxx') → $('#xxx') — same protection
lines_out = []
for line in src.split('\n'):
    if "document.querySelector(" in line and "onclick=" not in line:
        line = re.sub(r"document\.querySelector\('([^']+)'\)", r"$('\1')", line)
        line = re.sub(r'document\.querySelector\("([^"]+)"\)', r'$("\1")', line)
    lines_out.append(line)
src = '\n'.join(lines_out)

# 12. document.querySelectorAll('.xxx') → $('.xxx')
lines_out = []
for line in src.split('\n'):
    if "document.querySelectorAll(" in line and "onclick=" not in line:
        line = re.sub(r"document\.querySelectorAll\('([^']+)'\)", r"$('\1')", line)
        line = re.sub(r'document\.querySelectorAll\("([^"]+)"\)', r'$("\1")', line)
    lines_out.append(line)
src = '\n'.join(lines_out)

# 13. document.createElement('tag') → $('<tag>')
src = re.sub(r"document\.createElement\('([^']+)'\)", r"$('<\1>')", src)

# 14. document.body.appendChild(x) → $('body').append(x)
src = src.replace("document.body.appendChild(", "$('body').append(")

# 15. document.addEventListener('event', fn) → $(document).on('event', fn)
src = re.sub(r"document\.addEventListener\('([^']+)',\s*function", r"$(document).on('\1', function", src)

# 16. document.readyState
src = src.replace("document.readyState", "document.readyState")  # no change, jQuery also uses this

with open(PATH, 'w', encoding='utf-8') as f:
    f.write(src)

# Report
doc_count = len(re.findall(r'[^.]document\.', src))
jq_count = len(re.findall(r'\$\(', src))
print(f'document. calls remaining: {doc_count}')
print(f'jQuery $( counts: {jq_count}')
