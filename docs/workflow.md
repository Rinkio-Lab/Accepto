# 执行步骤与工作流

> 最后更新：2026-08-01 | 版本：v0.1.0

---

## 1. 环境搭建

```bash
# 1. 获取项目代码（下载 ZIP 或复制文件夹）
cd FileServer

# 2. 安装 Python 3.12+（推荐 uv 管理）
# 安装 uv: https://docs.astral.sh/uv/

# 3. 同步依赖（uv.lock 锁定版本）
uv sync

# 4. 启动服务
uv run run.py
```

---

## 2. 日常开发循环

```
┌─────────────────────────────────────────────────┐
│  1. 阅读 devlog/BACKLOG.md，领取 TODO            │
│  2. 将 TODO 状态更新为「进行中」                   │
│  3. 阅读相关 docs/ 文档（见触发条件表）            │
│  4. 编写/修改代码                                 │
│  5. 按「手动验证清单」验证                         │
│  6. 更新 devlog/YYYY-MM-DD.md                    │
│  7. 更新 BACKLOG.md 状态（如适用）                 │
│  8. 同步受影响 docs/（见 design-standards.md）    │
└─────────────────────────────────────────────────┘
```

---

## 3. 手动验证清单

> ⚠️ 当前无自动化测试（H-01），以下手动步骤**每次改动后必须执行**。

### 3.1 基本功能验证

```bash
# 1. 启动服务
uv run run.py
# 选择一个含文件和子目录的测试目录

# 2. 浏览器验证
# 打开 http://127.0.0.1:5000/
# - 文件列表正常显示
# - 面包屑导航可点击
# - 搜索框可过滤
# - 排序切换正常
# - 点击文件夹可进入子目录
# - 点击文件可预览/下载

# 3. API 验证（curl 或浏览器）
# 列表
curl "http://127.0.0.1:5000/api/list?path=/"
# 下载
curl -O "http://127.0.0.1:5000/api/download?path=<文件名>"
# 预览（文本）
curl "http://127.0.0.1:5000/api/preview?path=<文本文件名>"
```

### 3.2 错误场景验证

```bash
# 404 — 不存在的路径
curl "http://127.0.0.1:5000/api/list?path=/nonexistent"

# 403 — 路径穿越（正常拒绝）
curl "http://127.0.0.1:5000/api/download?path=../../../etc/passwd"
```

---

## 4. 安全回归用例

> 🔴 **修复 S-01/S-02/S-03 后必须逐条验证**。

### 4.1 路径穿越（S-01 相关）

```bash
# 测试 1：标准 ../ 穿越
curl "http://127.0.0.1:5000/api/download?path=../../../Windows/System32/config/SAM"
# 预期：403

# 测试 2：前缀兄弟目录（Windows）
# 准备：共享 C:\shared，同级创建 C:\shared_test\secret.txt
curl "http://127.0.0.1:5000/api/download?path=../shared_test/secret.txt"
# 预期（修复后）：403
# 当前（有漏洞）：200 返回文件

# 测试 3：URL 编码绕过
curl "http://127.0.0.1:5000/api/download?path=%2e%2e%2f%2e%2e%2fetc%2fpasswd"
# 预期：403

# 测试 4：双重编码绕过
curl "http://127.0.0.1:5000/api/download?path=%252e%252e%252fetc%252fpasswd"
# 预期：403 或 404
```

### 4.2 符号链接/Junction（S-02 相关）

```bash
# Windows (管理员权限)
mklink /D C:\shared\link_outside C:\outside
# 访问 http://127.0.0.1:5000/api/list?path=/link_outside
# 预期（修复后）：403
# 当前（有漏洞）：可列出外部目录

# Linux
ln -s /etc ./shared/link_etc
# 访问 http://127.0.0.1:5000/api/list?path=/link_etc
# 预期（修复后）：403
```

### 4.3 XSS 文件名注入（S-03 相关）

```bash
# 在共享目录中创建测试文件（文件名含特殊字符）
# Windows:
echo test > "shared\x\"onclick=\"alert(1)\".txt"
echo test > "shared\test\");alert(1)//.txt"

# 浏览器打开 http://127.0.0.1:5000/
# 预期（修复后）：文件名被安全转义，不弹窗
# 当前（有漏洞）：弹窗 alert(1)
```

---

## 5. 日志与提交流程

### 5.1 每日日志

```bash
# 自动生成/更新今日日志
uv run python scripts/gen_devlog.py

# 指定日期
uv run python scripts/gen_devlog.py --date 2026-08-02
```

**工作原理**：
1. 检查 `devlog/YYYY-MM-DD.md` 是否存在 → 不存在则从 TEMPLATE.md 创建
2. 日志内容需手动填写（完成项、待办项、决策记录等）

### 5.2 日志维护

```bash
# 生成/更新今日日志（创建模板 + 保留已有内容）
uv run python scripts/gen_devlog.py

# 指定日期
uv run python scripts/gen_devlog.py --date 2026-08-02
```

日志文件为手动维护的 Markdown，`gen_devlog.py` 仅负责创建模板（如不存在）。

---

## 6. 文档更新触发条件表

| 变更类型 | 须更新的文档 |
|----------|-------------|
| 新增/修改功能需求 | `docs/requirements.md`（FR 编号、追溯表） |
| 修改后端模块接口 | `docs/technical-spec.md`（模块职责、API 规范） |
| 安全相关修复 | `docs/known-issues.md`（更新状态）+ 执行回归用例 |
| 新增代码规范约定 | `docs/design-standards.md` |
| 流程/环境变更 | `docs/workflow.md`（本文档） |
| 任意代码变更 | `devlog/YYYY-MM-DD.md` + `devlog/BACKLOG.md` |
| 新文件/模块 | `CLAUDE.md` 关键文件表（如适用） |
