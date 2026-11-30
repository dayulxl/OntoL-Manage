# 组件 & 插件引入规范

> **定位**：定义项目中新增第三方组件/插件/依赖时的选型标准、引入方式、信创兼容性要求。
>
> **总则**：本项目最终部署于**离线内网信创环境**，以下硬性约束不可突破。

**版本**: 1.1.0 | **更新**: 2026-07-18

---

## 1. 核心原则

| # | 原则 | 说明 |
|---|------|------|
| **内网优先** | 项目必须能在**无互联网连接**的局域网内完整构建、启动、运行。所有资源自托管，零外网依赖 |
| **零构建** | 不引入 npm/webpack/vite 等前端构建工具链，第三方 JS/CSS 直接放原始/压缩文件 |
| **纯 Python** | 后端依赖优先选纯 Python wheel（无 C 扩展），避免平台相关的编译依赖 |
| **自包含** | 整个项目 git clone 后 `poetry install` + 启动命令即可运行，不需要额外手动步骤 |
| **信创兼容** | 必须能在 Linux aarch64（鲲鹏/飞腾）+ loongarch64（龙芯）上运行 |
| **架构贴合** | 前端走 `webAPP/templates/components/`，后端走 Poetry，不另起炉灶 |

---

## 2. 内网环境约束（← 第一性约束）

### 2.1 什么是内网环境

```
┌─ 外网（不可达）─────────────────────┐  ┌─ 内网（运行环境）─────────────┐
│  unpkg.com  ·  cdnjs.com            │  │                               │
│  pypi.org   ·  api.openai.com       │  │  麒麟 V10 + 鲲鹏 920           │
│  google.com ·  huggingface.co       │  │  仅局域网互通，无互联网出口    │
│  ...                                │  │                               │
└─────────────────────────────────────┘  └───────────────────────────────┘
```

部署到内网后，以下行为**全部不可用**：

| 行为 | 影响 |
|------|------|
| 浏览器请求 CDN（js/css/字体/图标） | 页面白屏 / 样式丢失 |
| Python `pip install` 从 PyPI 下载 | 新依赖装不上 |
| LLM 调 OpenAI/DeepSeek/Anthropic 外网 API | 对话/推理/上传全部挂掉 |
| 代码中 `requests.get("https://...")` 任何外网 URL | 超时 / 报错 |
| 前端 fetch 任何 `https://` 外部地址 | 功能不可用 |

### 2.2 内网硬性要求

| # | 要求 | 检查方式 |
|---|------|----------|
| ① | **全部静态资源本地化** — JS/CSS/字体/图标/svg 必须在 `webAPP/` 目录内，不走 CDN URL | `grep -r "https://" webAPP/templates/` 无输出 |
| ② | **Python 依赖离线可装** — 部署包内附全部 `.whl`，或 `poetry install` 能从本地目录安装 | `pip download -r requirements.txt -d ./wheels/` 无报错 |
| ③ | **LLM 直连内网服务** — 外网 API 不可用，必须指向内网部署的 llama.cpp / vLLM / OLLAMA 等本地服务 | `.env` 中 `CUSTOM_LLM_BASE_URL` 指向内网地址 |
| ④ | **无运行时外网调用** — 代码中不得出现对公网 IP/域名的硬编码请求 | `grep -r "https://api\|https://cdn\|requests\.get\|httpx\.get\|fetch(" **/*.py` |
| ⑤ | **配置不泄露外网凭证** — `.env` / `.env.example` 中不出现真实外网 API Key | Key 字段为空或占位符 `sk-...` |

### 2.3 离线部署包结构（目标形态）

```
ontol-admin-platform-v1.0-offline/
├── source/                    # git clone 的源码
├── wheels/                    # pip download 全部 .whl（含 aarch64）
├── ontol.db                   # 本体模型数据库（含种子数据）
├── nginx.conf                 # 内网反向代理配置（如需要）
├── install.sh                 # 一键安装：创建 venv → pip install wheels/ → 启动
└── README.md                  # 部署说明
```

---

## 3. 信创环境基线

### 3.1 目标平台

| 维度 | 覆盖范围 |
|------|----------|
| **CPU** | 鲲鹏 920 (ARMv8-a)、飞腾 S2500 (ARMv8-a)、龙芯 3A5000/6000 (LoongArch64)、申威 1621 (SW64) |
| **OS** | 银河麒麟 V10 (Kylin Linux)、统信 UOS (Deepin-based)、中标麒麟 (NeoKylin) |
| **Python** | 3.11+（信创 OS 自带或 yum/apt 安装） |
| **浏览器** | Chromium 信创版（龙芯/飞腾定制）、Firefox ESR |

### 3.2 硬性禁止

| 禁止 | 原因 |
|------|------|
| **x86-only 二进制包** | 鲲鹏/龙芯等 ARM/LoongArch 无法运行 |
| **glibc 版本绑定** | 信创 OS 的 glibc 版本可能较旧（Kylin V10 基于 Ubuntu 20.04，glibc 2.27） |
| **仅 Windows/macOS wheel** | 必须提供 `manylinux_*_aarch64` 或纯 Python wheel |
| **AVX/AVX2/AVX-512 指令依赖** | 国产 CPU 可能不支持 |
| **CUDA-only GPU 依赖** | 信创服务器多配备国产 GPU（华为昇腾/寒武纪），CUDA 不可用 |

---

## 4. 前端组件引入规范

### 4.1 目录结构

```
webAPP/templates/components/
├── <component-name>/           # 每个组件一个独立目录
│   ├── <component>.min.js      # JS 主体（minified，单文件）
│   ├── <component>.min.css     # CSS 样式（如有，minified，单文件）
│   └── README.md               # [可选] 记录版本、来源、引入日期
```

### 4.2 选型标准

| 标准 | 要求 |
|------|------|
| **分发格式** | 提供 ESM / IIFE / UMD 格式的独立 `.js`/`.css` 文件（不需要构建工具即可使用） |
| **体积** | JS 本体 ≤ 200KB（minified），CSS ≤ 100KB |
| **依赖** | 零外部依赖或依赖已有组件（如 Alpine.js、Pico.css），不引入新的传递依赖 |
| **无构建工具** | 不需要 npm install / webpack / rollup / babel，直接 `<script src="...">` 可用 |
| **浏览器兼容** | 支持 ES2019+（信创 Chromium 版本基线），不依赖 cutting-edge API |
| **License** | MIT / Apache 2.0 / BSD — 允许商用 + 内部分发 |

### 4.3 引入步骤

1. **下载**：联网端从 unpkg / jsdelivr / GitHub Releases 下载 `.min.js` 和 `.min.css`
2. **放置**：在 `webAPP/templates/components/<component-name>/` 下创建目录，放入文件
3. **注册**：`gateway/app.py` 已全局挂载 `StaticFiles(directory="webAPP/templates/components")`，新目录**自动生效，无需改代码**
4. **引用**：模板中使用 `{{ url_for('static-components', path='<component-name>/<file>') }}`

```html
<!-- ✅ 标准引用方式 — 内网可用 -->
<link rel="stylesheet" href="{{ url_for('static-components', path='picocss/pico.min.css') }}">
<script src="{{ url_for('static-components', path='alpine/alpinejs.min.js') }}"></script>
```

```html
<!-- ❌ 禁止 — CDN 外链，内网直接挂掉 -->
<script src="https://unpkg.com/react@18/umd/react.production.min.js"></script>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/xxx/dist/xxx.min.css">
```

### 4.4 禁止事项

| 禁止 | 原因 |
|------|------|
| ❌ 在当前项目中执行 `npm install` | 没有 package.json，不走 npm 生态 |
| ❌ 引入需要 SASS/LESS/PostCSS 编译的 CSS 框架 | 无构建工具链 |
| ❌ 引入依赖 TypeScript 编译的 JS 库 | 应直接用编译产物 |
| ❌ 把组件文件放在 `webAPP/static/` 下 | 业务静态资源与工具框架必须分离 |
| ❌ 从 CDN/外网加载任何资源（JS/CSS/字体/图标/favicon） | 内网不可用 |

### 4.5 已有组件清单

| 组件 | 目录 | 用途 |
|------|------|------|
| Alpine.js 3.x | `alpine/` | 轻量响应式框架（15KB，替代 Vue/React 简单场景） |
| Pico.css 2.x | `picocss/` | 轻量 classless CSS 框架 |
| js-treeview | `treeview/` | 树形导航组件 |
| Frappe Charts 1.x | `FrappeCharts/` | 图表库（柱状/饼/折线） |
| ReactFlow 11.x | `reactFlow/` | 图编辑器（152KB，含 react + react-dom） |

---

## 5. Python 后端依赖引入规范

### 5.1 选型标准

| 标准 | 要求 |
|------|------|
| **安装方式** | 通过 Poetry 管理，不直接 `pip install` |
| **轮子类型** | 优先 **纯 Python wheel**（`py3-none-any`） |
| **C 扩展** | 如有 C 扩展，必须确认提供了 `manylinux_*_aarch64` / `manylinux_*_loongarch64` wheel |
| **信创验证** | 确认能在 `pip install` 下直接装，不需要系统级 `yum install` 额外依赖 |
| **Python 版本** | 支持 Python 3.11+ |
| **License** | MIT / Apache 2.0 / BSD / PSF |

### 5.2 引入步骤

```bash
# 1. 添加依赖
poetry add <package-name>

# 2. 验证 wheel 类型（必须是纯 Python 或有 aarch64 wheel）
pip download <package-name> --no-deps --dest /tmp/check 2>&1
ls /tmp/check/*.whl  # 检查文件名含 "py3-none-any" 或 "manylinux.*aarch64"

# 3. 提交（poetry.lock 必须随代码提交，内网部署全靠它）
git add pyproject.toml poetry.lock
```

### 5.3 信创兼容性快速检查

```bash
# 检查某个包是否提供 aarch64 wheel
pip download <package-name> --only-binary=:all: --platform manylinux2014_aarch64 --python-version 311 --dest /tmp/check 2>&1
```

| 结果 | 判定 |
|------|------|
| 下载成功，有 `.whl` | ✅ 信创 ARM 可用 |
| 报 `No matching distribution` | ⚠️ 无 aarch64 wheel，需进一步检查 |
| 有 sdist 但 `setup.py` 含 C 扩展 | ❌ 不满足要求 |

### 5.4 已知信创可用/不可用

| 状态 | 包名 | 说明 |
|------|------|------|
| ✅ 可用 | `pydantic`, `fastapi`, `uvicorn`, `httpx`, `jinja2` | 纯 Python，全平台 |
| ✅ 可用 | `neo4j`, `structlog`, `pyyaml` | 纯 Python |
| ✅ 可用 | `redis` (redis-py), `celery` | 纯 Python |
| ✅ 可用 | `langchain`, `langgraph` 系列 | 纯 Python |
| ✅ 可用 | `aiofiles`, `python-dotenv`, `pydantic-settings` | 纯 Python |
| ⚠️ 部分 | `oracledb` (python-oracledb) | thin 模式无需 Instant Client；x86_64/aarch64 有 wheel，loongarch64 无（thin_impl 是 Cython C 扩展，需源码编译） |
| ❌ 不可用 | `numpy`, `scipy` | 无官方 aarch64 wheel，需从源码编译 |
| ❌ 不可用 | `tensorflow`, `pytorch` | 体积大 + CUDA 依赖 |

### 5.5 禁止事项

| 禁止 | 原因 |
|------|------|
| ❌ `pip install <随机包>` 不经 Poetry | 破坏 lock 一致性 |
| ❌ 引入需要 GCC/g++ 编译的 sdist | 信创环境可能没有完整编译工具链 |
| ❌ 引入仅 x86_64 wheel 的包 | 信创 ARM 无法安装 |
| ❌ `pip install <git-url>` 或 `-e .` | 版本不可控，离线不可用 |
| ❌ 引入依赖 glibc ≥ 2.29 的包 | Kylin V10 基线是 glibc 2.27 |

---

## 6. 架构贴合规则

### 6.1 配置目录统一原则

所有配置文件集中在根目录 `config/` 下，不散落各处：

```
config/
├── .env                       # 环境变量（敏感信息，.gitignore）
├── .env.example               # 环境变量模板（版本控制，不含真实密钥）
├── settings.py                # Pydantic Settings 类（字段定义 + 默认值）
├── models.yaml                # LLM/Embedding/Vision 等 7 种模型注册表
└── mcp_servers.json           # MCP 服务器列表（可选）
```

**规则**：
- 新增配置项一律放 `config/`，禁止在其他目录另行建配置
- `config/.env` 已在 `.gitignore` 中，禁止提交真实密钥
- `config/*.py` / `config/*.yaml` / `config/*.json`（不含密钥）正常提交版本控制

### 6.2 前端组件与架构的对应

```
用户请求
  │
  ▼
gateway/app.py                           ← StaticFiles 统一挂载 /static/tool
  │
  ▼
Jinja2 模板 (webAPP/templates/)
  │  {{ url_for('static-components', path='xxx/yyy.min.js') }}
  │  <script src="/static/components/xxx/yyy.min.js">
  ▼
webAPP/templates/components/<component>/                 ← 所有第三方前端组件在此
  ├── alpine/alpinejs.min.js
  ├── picocss/pico.min.css
  ├── FrappeCharts/frappe-charts.min.js
  ├── reactFlow/reactflow.min.js
  └── treeview/js-treeview.js
```

### 6.2 后端组件与架构的对应

```
gateway/routes/<domain>_routes.py        ← 路由层：只做参数解析 + 调用
  │
  ▼
business/<domain>/<domain>_service.py    ← 业务层：使用第三方库做业务编排
  │  (在这里 import 新引入的 Python 包)
  │
  ▼
infrastructure/db/ 或 infrastructure/graph/  ← 基础设施层：不直接依赖第三方业务库
```

### 6.3 新增组件完整清单

| # | 检查项 | 说明 |
|---|--------|------|
| 1 | 确定类型 | 前端 JS/CSS → §4；Python 包 → §5 |
| 2 | 放到正确目录 | 前端：`webAPP/templates/components/<name>/`；后端：poetry add |
| 3 | 不需要改 app.py | 全局挂载已覆盖 |
| 4 | 内网可用 | **无 CDN 外链 / 无 PyPI 运行时下载 / 无外网 API 调用** |
| 5 | 遵循架构分层 | 第三方库在 service 层使用，不污染路由层和基础设施层 |
| 6 | 验证信创 | 前端：ES2019+；后端：纯 Python 或 aarch64 wheel |
| 7 | 更新清单 | 更新本文档 §4.5（前端）或 §5.4（后端） |

---

## 7. 快速检测命令

```bash
# ── 前端：扫描是否有 CDN 外链 ──
grep -r "https://.*\.js\|https://.*\.css\|https://.*\.woff" webAPP/templates/

# ── 后端：扫描是否有硬编码外网请求 ──
grep -rn "requests\.get\|httpx\.get\|https://api\.\|https://cdn\." business/ gateway/ --include="*.py"

# ── 检查前端组件目录结构 ──
ls -R webAPP/templates/components/

# ── 列出所有含 C 扩展的运行时依赖 ──
python -c "
import importlib.metadata as m
for d in m.distributions():
    if d.files and any('.so' in str(f) or '.pyd' in str(f) for f in d.files):
        print(d.metadata['Name'])
"
```

---

## 8. 检查清单（新增组件前必查）

| # | 检查项 | 通过标准 |
|---|--------|----------|
| 1 | **内网可用？** | 无 CDN 外链，无 PyPI 运行时下载，无外网 API 硬编码 |
| 2 | 是否不走 npm/webpack？ | 组件以 `.js`/`.css` 文件直接引入 |
| 3 | 是否放在 `webAPP/templates/components/`（前端）或 `pyproject.toml`（后端）？ | 位置正确 |
| 4 | 是否不修改 `app.py`？ | 前端全局挂载已覆盖 |
| 5 | 是否能在 Linux ARM64 上运行？ | 纯 Python 或有 aarch64 wheel |
| 6 | 是否不依赖 C 扩展的 sdist 编译？ | 无 C 编译依赖 |
| 7 | License 是否兼容？ | MIT/Apache2/BSD 可商用 |
