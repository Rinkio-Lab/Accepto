# CLAUDE.md

本文件是 Claude Code 在本仓库工作时的行为指南。**开始任务前先读本文件**；修改代码前先读「文档索引」中对应的文档。

---

## 项目概览

Accepto（局域网文件中心 / LAN File Hub）：基于 Python/Flask 的轻量只读文件共享工具。启动后，同一局域网内的任何设备可通过浏览器浏览、搜索、下载、预览共享目录中的文件。

- **技术栈**：Python 3.12+ / Flask >=3.1.2 / questionary（CLI 交互）/ uv（包管理）
- **入口**：`run.py`（交互式选择共享根目录后启动 Flask 开发服务器）
- **核心模块**：`app/` — routes（路由）/ security（路径安全）/ utils（文件列表）/ templates（前端 SPA）
- **语言约定**：代码注释、文档、Git 提交消息一律使用**中文**

---

## 常用命令

```bash
uv sync                                       # 安装依赖（uv.lock 锁定版本）
uv run run.py                                 # 启动服务（交互式选择目录）
uv run python scripts/gen_devlog.py           # 生成/更新今日开发日志
```

---

## 文档索引（先读后改）

| 文档 | 用途 | 何时必读 |
|------|------|----------|
| [docs/requirements.md](docs/requirements.md) | 功能需求（FR/NFR 编号）+ 追溯表 | 新增/修改功能时 |
| [docs/technical-spec.md](docs/technical-spec.md) | 架构、模块职责、API 规范、安全设计 | 修改后端代码时 |
| [docs/design-standards.md](docs/design-standards.md) | 代码风格、命名规范、Git 提交规范、前端约定 | 写任何代码前 |
| [docs/workflow.md](docs/workflow.md) | 环境搭建、开发循环、手动验证清单、安全回归用例 | 每次开发前 |
| [docs/known-issues.md](docs/known-issues.md) | 14 项已知问题（S/B/H 编号）+ 修复建议 | 修改 security/routes/index.html 前必读 |
| [devlog/README.md](devlog/README.md) | 日志机制说明 + 自动化工具用法 | 写日志前 |
| [devlog/BACKLOG.md](devlog/BACKLOG.md) | 主 TODO 清单（状态追踪） | 每次开发前查 TODO |

---

## 工作规范（强制）

### 1. BACKLOG 驱动开发
从 [devlog/BACKLOG.md](devlog/BACKLOG.md) 领取 TODO → 更新状态为「进行中」→ 完成后更新为「已完成」并在当日日志记录。不得跳过 BACKLOG 直接修改。

### 2. 每日日志
在 `devlog/YYYY-MM-DD.md` 中记录：
- 今日主题、完成项（标注涉及文件 + 关联 TODO 编号）
- 进行中/待办项
- 技术决策与问题记录

使用 `uv run python scripts/gen_devlog.py` 自动追加 Git 提交记录。

### 3. Git 提交规范
```
type(scope): 中文主题
```
- type ∈ `feat` / `fix` / `docs` / `refactor` / `security` / `test` / `chore`
- scope 可选（如 `routes`、`security`、`ui`）
- 详细说明另起一行（如需要）

### 4. 中文注释
代码注释与 docstring 一律使用中文。变量/函数名使用英文。

### 5. 安全纪律 🔴
涉及以下文件/模块的任何改动：
- `app/security.py`
- 任何路径处理逻辑
- `app/templates/index.html` 中的渲染/事件绑定

**必须**：
1. 先读 [docs/technical-spec.md](docs/technical-spec.md) 第 5 节「安全设计」
2. 先读 [docs/known-issues.md](docs/known-issues.md) S-01~S-03
3. 改完后**手动执行** [docs/workflow.md](docs/workflow.md) 第 4 节「安全回归用例」

### 6. 手动验证（H-01：无自动化测试）
改动后必须按 [docs/workflow.md](docs/workflow.md) 第 3 节「手动验证清单」逐条验证：
- 基本功能正常（浏览/搜索/排序/下载/预览）
- 错误场景正确（403/404）
- 若是安全修复，追加执行安全回归用例

### 7. 文档同步
功能/API/架构变更 → 同步更新 docs/ 受影响的文档（触发条件表见 [docs/workflow.md](docs/workflow.md) 第 6 节）。

---

## 已知问题摘要

> 详见 [docs/known-issues.md](docs/known-issues.md) | 追踪状态见 [devlog/BACKLOG.md](devlog/BACKLOG.md)

| 类别 | 编号 | 简述 | 位置 | 优先级 |
|------|------|------|------|--------|
| **安全** | S-01 | 路径遍历前缀绕过（`startswith` 缺分隔符） | `security.py:13` | 🔴 高 |
| **安全** | S-02 | 未解析符号链接/Junction（`abspath` 非 `realpath`） | `security.py:13` | 🟡 中 |
| **安全** | S-03 | XSS 文件名属性注入（onclick 未转义双引号） | `index.html:484-485,512` | 🔴 高 |
| **安全** | S-04 | 无认证与速率限制 | 全局 | 🟢 低 |
| **缺陷** | B-01 | `run.py` 硬编码端口（应使用 `Config.PORT`） | `run.py:53` | 🟡 中 |
| **缺陷** | B-02 | Flask<2.0 死代码（`pyproject.toml` 要求 >=3.1） | `routes.py:43-50` | 🟢 低 |
| **缺陷** | B-03 | `PermissionError` 静默返回空列表 | `utils.py:27-28` | 🟡 中 |
| **健康** | H-01~07 | 无测试/CI/日志、README 过期、无 LICENSE 等 | 全局 | 各异 |

---

## 关键文件

| 文件 | 说明 |
|------|------|
| `run.py` | CLI 入口（含 B-01：硬编码端口） |
| `config.py` | 配置类（`PORT` 未被 `run.py` 使用） |
| `app/__init__.py` | 应用工厂 `create_app(share_root)` |
| `app/routes.py` | 全部 API 路由（含 B-02：死代码） |
| `app/security.py` | 路径安全校验（含 S-01/S-02：遍历绕过 + 符号链接） |
| `app/utils.py` | 文件列表获取与排序（含 B-03：静默 PermissionError） |
| `app/templates/index.html` | 前端 SPA 界面（含 S-03：XSS 属性注入） |
| `scripts/gen_devlog.py` | 每日日志自动生成脚本 |
| `devlog/BACKLOG.md` | 主 TODO 清单（每次开发前查阅） |
| `docs/known-issues.md` | 已知问题详情与修复建议 |
