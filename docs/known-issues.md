# 已知问题清单

> 最后更新：2026-08-01 | 审计日期：2026-08-01 | 已修复：14/14 ✅

本文档记录项目审计发现的全部已知问题。每条问题对应 `devlog/BACKLOG.md` 中的 TODO 条目。

---

## 安全问题（S）

| 编号 | TODO | 标题 | 位置 | 优先级 | 状态 |
|------|------|------|------|--------|------|
| S-01 | TODO-001 | 路径遍历前缀绕过 | `app/security.py:13` | 🔴 高 | ✅ 已完成 (2026-08-01) |
| S-02 | TODO-002 | 未解析符号链接 | `app/security.py:13` | 🟡 中 | ✅ 已完成 (2026-08-01) |
| S-03 | TODO-003 | XSS：文件名属性注入 | `app/templates/index.html` | 🔴 高 | ✅ 已完成 (2026-08-01) |
| S-04 | TODO-004 | 无认证与速率限制 | 全局 | 🟢 低 | ✅ 已完成 (2026-08-01) |

### S-01：路径遍历前缀绕过

- **位置**：`app/security.py` 第 13 行
- **根因**：`full_path.startswith(share_root)` 未在 `share_root` 后追加路径分隔符
- **影响**：攻击者可访问与共享根目录名称共享前缀的兄弟目录。例如共享 `C:\shared` 时，请求 `..\shared_private\file` 可绕过检查读取 `C:\shared_private\file`
- **复现**：
  1. 创建 `C:\shared`（共享根）和 `C:\shared_private`（含敏感文件）
  2. 访问 `http://server:5000/api/download?path=../shared_private/secret.txt`
  3. 预期 403，实际返回文件内容
- **修复建议**：
  ```python
  # 方案一：追加分隔符
  return full_path == share_root or full_path.startswith(share_root + os.sep)
  # 方案二：使用 commonpath（更稳健）
  return os.path.commonpath([share_root, full_path]) == share_root
  ```
- **回归用例**：见 [workflow.md](workflow.md) 第 4 节

### S-02：未解析符号链接/Junction

- **位置**：`app/security.py` 第 13 行
- **根因**：使用 `os.path.abspath()` 而非 `os.path.realpath()`
- **影响**：共享目录内的符号链接（Linux）或 Junction（Windows）指向根外时，`send_file` 会跟随链接读取任意文件
- **修复建议**：将 `os.path.abspath` 替换为 `os.path.realpath`
- **回归用例**：见 [workflow.md](workflow.md) 第 4 节

### S-03：XSS — 文件名属性注入

- **位置**：`app/templates/index.html`
  - 第 484 行：目录卡片 `onclick` 属性插入文件名（仅转义单引号）
  - 第 485 行：文件卡片 `onclick` 属性插入 `ext`（**完全未转义**）
  - 第 512 行：面包屑 `onclick` 属性插入路径（仅转义单引号）
- **影响**：创建含 `"` 的文件名（如 `test");alert(1)//`），用户浏览该目录时触发 XSS
- **修复建议**：
  1. 将 `onclick="loadFiles('...')"` 改为 `data-path` 属性 + `addEventListener('click', ...)`
  2. 或者至少对插入属性值的所有变量额外执行 `replace(/"/g, '&quot;')`
- **回归用例**：见 [workflow.md](workflow.md) 第 4 节

### S-04：无认证与速率限制

- **位置**：全局
- **影响**：局域网内任何设备可无限制访问全部共享文件，无审计追踪
- **修复建议**：可选的简单密码认证（Bearer token 或 Basic Auth）；Flask-Limiter 添加速率限制
- **优先级说明**：低——当前设计明确仅限受信局域网，但可作为增强特性

---

## 代码缺陷（B）

| 编号 | TODO | 标题 | 位置 | 优先级 | 状态 |
|------|------|------|------|--------|------|
| B-01 | TODO-005 | run.py 硬编码端口 | `run.py:53` | 🟡 中 | ✅ 已完成 (2026-08-01) |
| B-02 | TODO-006 | Flask<2.0 死代码 | `app/routes.py:43-50` | 🟢 低 | ✅ 已完成 (2026-08-01) |
| B-03 | TODO-007 | PermissionError 静默处理 | `app/utils.py:27-28` | 🟡 中 | ✅ 已完成 (2026-08-01) |

### B-01：硬编码端口

- **位置**：`run.py` 第 53 行 — `port = 5000`
- **影响**：README 指引用户修改 `config.py` 的 `Config.PORT`，但此值**从未被读取**
- **修复建议**：从 `config.Config.PORT` 读取端口值

### B-02：Flask<2.0 死代码

- **位置**：`app/routes.py` 第 43-50 行 — `except TypeError` 分支
- **影响**：`pyproject.toml` 要求 `flask>=3.1.2`，该 `try/except` 分支永不可达，增加维护负担
- **修复建议**：删除 `try/except` 包装，只保留 Flask>=2.0 路径

### B-03：PermissionError 静默处理

- **位置**：`app/utils.py` 第 27-28 行 — `except PermissionError: pass`
- **影响**：无权限访问的子目录在界面显示为"空目录"，造成误导
- **修复建议**：记录警告日志并返回特殊标记（如 `"access_denied": true`），前端显示 🔒 图标

---

## 项目健康（H）

| 编号 | TODO | 标题 | 位置 | 优先级 | 状态 |
|------|------|------|------|--------|------|
| H-01 | TODO-008 | 无自动化测试 | 全局 | 🟡 中 | ✅ 已完成 (2026-08-01) |
| H-02 | TODO-009 | 无 CI/CD | 全局 | 🟢 低 | ✅ 已完成 (2026-08-01) |
| H-03 | TODO-010 | 无日志系统 | 全局 | 🟡 中 | ✅ 已完成 (2026-08-01) |
| H-04 | TODO-011 | README 过期引用 | `README.md` | 🟡 中 | ✅ 已完成 (2026-08-01) |
| H-05 | TODO-012 | pyproject.toml 占位描述 | `pyproject.toml:4` | 🟢 低 | ✅ 已完成 (2026-08-01) |
| H-06 | TODO-013 | single_file_ver.py 删除未提交 | 工作树 | 🟡 中 | ✅ 已完成 (2026-08-01) |
| H-07 | TODO-014 | 无 LICENSE 文件 | 仓库根 | 🟡 中 | ✅ 已完成 (2026-08-01) |

### H-01：无自动化测试

- **影响**：安全关键代码（`security.py`）未经测试覆盖，重构或修改有风险
- **建议**：优先为 `is_safe_path()` 编写 pytest 单元测试

### H-02：无 CI/CD

- **影响**：无法自动验证代码变更
- **建议**：配置 GitHub Actions 运行 pytest + 代码风格检查

### H-03：无日志系统

- **影响**：无法追踪访问记录、排查运行时问题
- **建议**：引入 `logging` 模块替换 `print()`，记录请求和错误

### H-04：README 过期引用

- **影响**：README 多处与实际代码不一致
  - 第 3 行：Flask 1.x/2.x 徽章 → 应为 3.x
  - 第 4 行：Python 3.6+ 徽章 → 应为 3.12+
  - 第 53 行：`single_file_ver.py` 已被删除
  - 第 110 行：`requirements.txt` 不存在（已改用 `pyproject.toml`）
  - 第 5 行：LICENSE 文件不存在

### H-05：pyproject.toml 占位描述

- **位置**：`pyproject.toml` 第 4 行 — `description = "Add your description here"`
- **建议**：更新为项目描述

### H-06：single_file_ver.py 删除未提交

- **影响**：`git status` 显示未提交的删除，README 仍引用该文件
- **建议**：提交删除或还原文件并更新文档

### H-07：无 LICENSE 文件

- **影响**：README 声称 MIT 协议但无实际 LICENSE 文件
- **建议**：添加 MIT LICENSE 文件

---

## 问题统计

| 类别 | 高 | 中 | 低 | 合计 |
|------|-----|-----|-----|------|
| 安全 | 0 | 0 | 0 | 4 (4 已修复) |
| 缺陷 | 0 | 0 | 0 | 3 (3 已修复) |
| 健康 | 0 | 0 | 0 | 7 (7 已修复) |
| **合计** | **0** | **0** | **0** | **14 (14 全部修复)** |
