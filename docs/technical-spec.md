# 技术规范

> 最后更新：2026-08-01 | 版本：v0.1.0

---

## 1. 技术栈

| 组件 | 版本 | 用途 |
|------|------|------|
| Python | >=3.12 | 运行时（`.python-version` = 3.12） |
| Flask | >=3.1.2 | Web 框架（app factory + Jinja2 模板） |
| Werkzeug | 3.1.5 | WSGI 工具包（`send_file`、`abort`） |
| Jinja2 | 3.1.6 | 模板引擎 |
| questionary | >=2.1.1 | CLI 交互式提示（路径选择、确认） |
| prompt-toolkit | 3.0.52 | questionary 底层终端交互 |
| click | 8.3.1 | Flask CLI 依赖 |
| uv | 0.11.29 | Python 包管理器（`uv.lock` 锁定依赖） |

前端无框架依赖：纯 HTML + Vanilla JavaScript + Font Awesome 6 CDN。

### 前端模块结构（2026-08-01 拆分）

```
app/
├── templates/
│   └── index.html          ← 页面骨架 + 引用（~200 行）
├── static/
│   ├── css/
│   │   └── main.css        ← 全部样式（~530 行）
│   ├── js/
│   │   ├── i18n/
│   │   │   ├── zh.js       ← 中文翻译表（window.I18N_ZH）
│   │   │   ├── en.js       ← 英文翻译表（window.I18N_EN）
│   │   │   └── ja.js       ← 日文翻译表（window.I18N_JA）
│   │   ├── i18n.js         ← 国际化运行时（合并语言包、t()、语言切换）
│   │   ├── utils.js        ← 工具函数（格式化、转义、防抖等）
│   │   └── app.js          ← 主应用逻辑（状态、路由、渲染、事件）
│   └── vendor/             ← 第三方库（marked、highlight、fontawesome）
```

**JS 加载顺序**：语言包 → i18n.js → utils.js → app.js（依赖链不可颠倒）

**服务端变量传递**：通过 `window.SERVER_CONFIG` 全局变量注入，替代原先 Jinja2 `{% if %}` 和 `{{ }}` 内联模板标签。

---

## 2. 架构总览

```
run.py (CLI 入口)
  │
  ├─ questionary 交互 ──→ 共享根目录路径
  │
  └─ create_app(share_root) ──→ Flask 实例
        │
        ├─ Config 加载 (config.py)
        ├─ SHARE_ROOT_PATH 存入 app.config
        │
        └─ routes.init_app(app)
              │
              ├─ GET /             → index.html (SPA)
              ├─ GET /api/list     → utils.get_file_list()
              ├─ GET /api/tree     → 目录树（懒加载）
              ├─ GET /api/download → send_file(as_attachment=True)
              └─ GET /api/preview  → send_file(conditional=True)
                    │
                    └─ security.is_safe_path() — 所有 /api/* 调用
```

**数据流**：
1. 浏览器发起请求 → Flask 路由 → `is_safe_path()` 校验 → 文件系统操作 → JSON/文件响应
2. 前端 SPA 通过 `fetch()` 调用 API，不刷新页面

---

## 3. 模块职责

### 3.1 `run.py` — CLI 入口

- **职责**：交互式启动流程
- **关键函数**：
  - `get_local_ips()` — 获取本机非回环 IPv4 地址
  - `main()` — 风险提示 → 路径选择 → 启动 Flask
- **端口配置**：通过 `Config.PORT` 读取（B-01 已于 2026-08-01 修复）

### 3.2 `config.py` — 配置类

```python
class Config:
    PORT = 5000                          # 监听端口
    MAX_TEXT_PREVIEW_SIZE = 1024 * 1024  # 文本预览上限 1MB
```

- **加载方式**：`app.config.from_object(Config)`
- **运行时注入**：`app.config['SHARE_ROOT_PATH']`（由 CLI 动态传入，不硬编码）

### 3.3 `app/__init__.py` — 应用工厂

- **职责**：`create_app(share_root)` 创建并配置 Flask 实例
- **模式**：App Factory，避免循环导入
- **路由注册**：`routes.init_app(app)`（延迟导入）

### 3.4 `app/routes.py` — 路由层

| 端点 | 方法 | 参数 | 响应 | 错误 |
|------|------|------|------|------|
| `/` | GET | — | HTML 页面 | — |
| `/api/list` | GET | `path` (默认 `/`) | JSON 目录列表 | 403 / 404 |
| `/api/tree` | GET | `path` (默认 `/`) | JSON 目录树（仅目录） | 403 / 404 |
| `/api/download` | GET | `path` | 文件附件下载 | 403 / 404 |
| `/api/preview` | GET | `path` | 内联文件 | 403 / 404 / 413 |

- **已知问题**：B-02 — Flask<2.0 `except TypeError` 分支为死代码

### 3.5 `app/security.py` — 路径安全

```python
def is_safe_path(share_root: str, request_path: str) -> bool:
    relative = request_path.lstrip('/')
    full_path = os.path.abspath(os.path.join(share_root, relative))
    return full_path.startswith(share_root)
```

- **已知问题**：
  - S-01 — `startswith()` 缺分隔符导致前缀兄弟目录绕过
  - S-02 — 使用 `abspath` 而非 `realpath`，符号链接可逃逸

### 3.6 `app/utils.py` — 文件列表

- **关键函数**：`get_file_list(share_root, relative_path) -> dict | None`
- **返回结构**：
  ```json
  {
    "current_path": "/subdir",
    "parent_path": "/",
    "files": [
      { "name": "...", "is_dir": false, "size": 1234, "modified": 1699123456, "ext": "pdf" }
    ]
  }
  ```
- **排序规则**：目录优先 → 同类型按名称升序（不区分大小写）
- **已知问题**：B-03 — `PermissionError` 静默捕获，返回空列表

### 3.7 `app/templates/index.html` — 前端 SPA

- **大小**：约 584 行（HTML + CSS + JS）
- **主要函数**：`loadFiles()` / `renderBreadcrumb()` / `escapeHtml()` / `previewFile()` / `sortFiles()` / `filterFiles()`
- **已知问题**：S-03 — onclick 属性注入 XSS

---

## 4. API 规范

### 4.1 `path` 参数语义

- `path` 为**虚拟路径**，以 `/` 开头（如 `/docs/readme.txt`）
- 前端经过**恰好一次** `encodeURIComponent` 编码
- 后端 Flask 自动 URL 解码
- 所有路径操作前统一 `lstrip('/')` 去除前导斜杠

### 4.2 响应格式

**成功 — `/api/list`**：
```json
{
  "current_path": "/",
  "parent_path": "/",
  "files": [
    { "name": "报告.pdf", "is_dir": false, "size": 2048576, "modified": 1699123456, "ext": "pdf" },
    { "name": "文档", "is_dir": true, "size": 0, "modified": 1699123456, "ext": null }
  ]
}
```

**错误 — 所有 /api/**：
```json
{ "error": "描述信息" }
```

### 4.3 HTTP 状态码约定

| 状态码 | 含义 | 触发条件 |
|--------|------|----------|
| 200 | 成功 | 正常请求 |
| 403 | 路径访问被拒绝 | `is_safe_path()` 返回 False |
| 404 | 目录/文件不存在 | 路径非目录或文件 |
| 413 | 文本文件超限 | 文本文件 > `MAX_TEXT_PREVIEW_SIZE` |

### 4.4 `/api/tree` — 目录树（懒加载）

**请求**：`GET /api/tree?path={encoded_path}`

**成功响应**：
```json
{
  "path": "/",
  "children": [
    { "name": "Documents", "path": "/Documents", "is_dir": true, "has_children": true },
    { "name": "Pictures", "path": "/Pictures", "is_dir": true, "has_children": false }
  ]
}
```
- 仅返回直接子目录（不含文件）
- `has_children` 指示该目录下是否还有子目录（用于显示展开箭头）
- 权限不足时返回 `"access_denied": true`

---

## 5. 安全设计

### 5.1 路径校验目标算法（已实现）

```python
def is_safe_path(share_root: str, request_path: str) -> bool:
    if not share_root:
        return False
    relative = request_path.lstrip('/')
    full_path = os.path.realpath(os.path.join(share_root, relative))
    share_real = os.path.realpath(share_root)
    return full_path == share_real or full_path.startswith(share_real + os.sep)
```

### 5.2 前端 XSS 防护约定

- 文本内容：`escapeHtml(str)` → `textContent` 设置
- URL 参数：`encodeURIComponent` 恰好一次
- **禁止新增** `onclick` / `onerror` 等内联事件属性
- 现有内联事件 → 逐步迁移至 `addEventListener` + `data-*` 属性

### 5.3 HTTP 明文传输

- 仅限**受信局域网**使用
- **禁止**直接暴露在公网 IP
- 未来可选自签名 TLS（`ssl_context='adhoc'`）

---

## 6. 配置规范

| 配置项 | 默认值 | 来源 | 说明 |
|--------|--------|------|------|
| `PORT` | 5000 | `config.py` | ⚠️ 当前未被 `run.py` 使用（B-01） |
| `MAX_TEXT_PREVIEW_SIZE` | 1MB | `config.py` | 文本文件预览上限 |
| `SHARE_ROOT_PATH` | — | CLI 动态注入 | 共享根目录绝对路径 |

---

## 7. 运行时行为

1. `run.py` → 打印横幅 + 风险警告
2. 用户确认 → `questionary` 选择目录 → 验证路径
3. `create_app(share_root)` → 注册路由
4. `app.run(host='0.0.0.0', port=5000, threaded=False)` → Flask 开发服务器
5. `Ctrl+C` → `KeyboardInterrupt` → 优雅退出

> **注意**：`threaded=False` 表示单线程处理请求。适合低并发局域网场景，高并发需改用生产 WSGI（gunicorn/waitress）。
