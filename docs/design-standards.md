# 设计规范

> 最后更新：2026-08-01 | 版本：v0.1.0

---

## 1. 代码风格

### 1.1 Python

- 严格遵循 [PEP 8](https://peps.python.org/pep-0008/)
- 缩进：4 空格
- 行宽：不超过 120 字符（非强制，建议 100 以内）
- 导入顺序：标准库 → 第三方库 → 项目内部模块，每组间空一行
- 使用类型注解（已有 `share_root: str`、`-> bool` 等先例）

### 1.2 注释与文档字符串

- **注释和 docstring 一律使用中文**
- 模块级 docstring 描述模块职责
- 函数 docstring 描述参数、返回值、副作用
- 复杂逻辑添加行内注释解释"为什么"而非"是什么"

```python
def is_safe_path(share_root: str, request_path: str) -> bool:
    """
    校验请求路径是否位于共享根目录下
    share_root: 绝对路径字符串（无尾随斜杠）
    request_path: 已解码的请求路径，以 '/' 开头
    """
```

### 1.3 HTML/JavaScript

- 缩进：4 空格（与 Python 保持一致）
- 函数命名：camelCase（与 DOM API 约定一致）
- 避免内联 `onclick` 属性——优先使用 `addEventListener`（见第 5 节）
- 所有用户输入在插入 DOM 前必须转义

### 1.4 前端模块组织

- **`app/templates/index.html`**：仅页面骨架 + 外部引用，不含内联 `<style>` 或大段 `<script>`
- **`app/static/css/main.css`**：全部样式，按功能区块用注释分隔
- **`app/static/js/i18n/`**：语言翻译表（`window.I18N_XX`），**添加新语言只需在此目录新增文件**
- **`app/static/js/i18n.js`**：翻译运行时（`t()`、`toggleLang()`、`applyLanguage()`）
- **`app/static/js/utils.js`**：纯工具函数，无 DOM 依赖、无副作用
- **`app/static/js/app.js`**：主应用逻辑（状态、路由、渲染、事件绑定、初始化）
- **加载顺序**：语言包 → i18n.js → utils.js → app.js（必须严格保持）
- **服务端变量**：通过 `window.SERVER_CONFIG` 全局变量传递，避免 JS 文件中混入 Jinja2 标签

---

## 2. 命名规范

| 类型 | 规范 | 示例 |
|------|------|------|
| Python 函数 | snake_case | `get_file_list()`, `is_safe_path()` |
| Python 变量 | snake_case | `share_root`, `full_path` |
| Python 常量 | UPPER_SNAKE_CASE | `PORT`, `MAX_TEXT_PREVIEW_SIZE` |
| Python 类 | PascalCase | `Config` |
| JavaScript 函数 | camelCase | `loadFiles()`, `escapeHtml()` |
| JavaScript 变量 | camelCase | `currentPath`, `sortBy` |
| URL 路由 | kebab-case 或名词 | `/api/list`, `/api/download` |
| Git 分支 | kebab-case | `fix-path-traversal`, `feat-upload` |

---

## 3. Git 提交规范

### 3.1 提交消息格式

```
type(scope): 中文主题

可选的详细描述（多行）
```

**type 取值**：

| type | 说明 | 示例 |
|------|------|------|
| `feat` | 新功能 | `feat(routes): 添加上传接口` |
| `fix` | 缺陷修复 | `fix(security): 修复路径穿越前缀绕过` |
| `docs` | 文档变更 | `docs: 初始化项目文档体系` |
| `refactor` | 重构（无功能变化） | `refactor(app): 提取文件列表排序逻辑` |
| `security` | 安全修复 | `security: 使用 realpath 防止符号链接逃逸` |
| `test` | 测试 | `test: 添加路径安全校验单元测试` |
| `chore` | 杂项（依赖更新、配置） | `chore: 更新 Flask 至 3.2` |

### 3.2 分支策略

- 小项目，**master 直推**（改动小而可回滚时）
- 较大改动或实验性功能：从 master 创建 `feat-xxx` 或 `fix-xxx` 分支
- 完成后合并回 master

---

## 4. 前端规范

### 4.1 技术原则

- 无框架依赖——纯 HTML + Vanilla JavaScript
- 无构建步骤——直接由 Flask 渲染静态模板
- CSS 内联于 `<style>` 标签——避免额外 HTTP 请求
- 图标库 Font Awesome 通过 CDN 引入（已知局限：纯离线 LAN 无法加载）

### 4.2 安全编码

> ⚠️ **已知缺陷 S-03**：当前使用内联 `onclick` 属性且未完整转义——待迁移至 `addEventListener` 模式。

- 文本节点：使用 `escapeHtml()` → `textContent` 或 `innerHTML`（已转义后）
- 属性值：额外转义双引号 `"` → `&quot;`
- URL 参数：使用 `encodeURIComponent` 编码**且仅编码一次**（当前已正确实现）
- 新增交互绑定：**必须使用 `addEventListener`**，禁止新增内联事件属性

### 4.3 函数组织

- 每个功能块用注释分隔
- 全局状态变量集中在文件顶部
- API 请求统一错误处理

---

## 5. 测试规范（计划中）

> ⚠️ **当前状态 H-01**：无自动化测试。

### 5.1 目标框架

- **测试框架**：pytest
- **Flask 测试**：`app.test_client()`  fixtures
- **测试目录**：`tests/`（尚未创建）
- **命名规则**：`test_<模块名>.py`

### 5.2 最低覆盖目标

- `app/security.py` — **100%**（路径穿越安全关键）
- `app/routes.py` — 每个端点至少覆盖正常 + 403/404 路径
- `app/utils.py` — 正常目录 + 空目录 + PermissionError 场景

---

## 6. 文档义务

| 变更类型 | 须同步的文档 |
|----------|-------------|
| 新增/修改功能 | `docs/requirements.md`（FR 编号、追溯表） |
| 修改后端架构 | `docs/technical-spec.md`（模块职责、API 规范） |
| 安全相关修改 | `docs/technical-spec.md` + `docs/workflow.md`（回归用例） |
| 修复已知问题 | `docs/known-issues.md`（更新状态）+ `devlog/BACKLOG.md`（更新 TODO 状态） |
| 任何代码变更 | `devlog/YYYY-MM-DD.md`（当日日志） |

---

## 7. 项目语言约定

- 代码注释与 docstring：**中文**
- 文档：**中文**
- Git 提交消息主题：**中文**
- 变量/函数名：**英文**（遵循命名规范）
- 面向用户的界面文字：**中文**
