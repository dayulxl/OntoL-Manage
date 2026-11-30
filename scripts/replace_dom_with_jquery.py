"""Replace native DOM calls with jQuery in graph_sidebar.js"""
import re

with open('d:/OntoL-Admin-Platform/webAPP/static/js/graph_sidebar.js', encoding='utf-8') as f:
    t = f.read()

# Replacements: native → jQuery
reps = [
    # sidebarTitle
    ("document.getElementById('sidebarTitle')", "$('#sidebarTitle')"),
    ('document.getElementById("sidebarTitle")', "$('#sidebarTitle')"),
    # lineageToggle
    ("document.getElementById('lineageToggle')", "$('#lineageToggle')"),
    # tabLineage in _toggleLineage
    ("document.getElementById('tabLineage')", "$('#tabLineage')"),
    # sb-tab querySelectorAll — complex expression
    ("document.querySelectorAll('.sb-tab[data-tab=\"' + t + '\"]')", "$('.sb-tab[data-tab=\"' + t + '\"]')"),
    # sb-tab querySelector (single)
    ("document.querySelector('.sb-tab[data-tab=\"' + t + '\"]')", "$('.sb-tab[data-tab=\"' + t + '\"]')"),
    # tabBiz/Tech/Lineage/Hist ternary
    (
        "document.getElementById(t === 'biz' ? 'tabBiz' : t === 'tech' ? 'tabTech' : t === 'lineage' ? 'tabLineage' : 'tabHist')",
        "$('#' + (t === 'biz' ? 'tabBiz' : t === 'tech' ? 'tabTech' : t === 'lineage' ? 'tabLineage' : 'tabHist'))"
    ),
    # tEl.parentNode → tEl.parent()
    ("tEl.parentNode.appendChild(btn)", "tEl.parent().append(btn)"),
]

for old, new in reps:
    if old in t:
        t = t.replace(old, new)
        print(f'  replaced: {old[:60]}...')
    else:
        print(f'  NOT FOUND: {old[:60]}...')

with open('d:/OntoL-Admin-Platform/webAPP/static/js/graph_sidebar.js', 'w', encoding='utf-8') as f:
    f.write(t)
print('OK')
