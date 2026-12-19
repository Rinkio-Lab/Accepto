# 📁 Accepto

[![Flask](https://img.shields.io/badge/Flask-3.x-blue)](https://flask.palletsprojects.com/)
[![Python](https://img.shields.io/badge/Python-3.12%2B-green)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

**Accepto：局域网文件中心（LAN File Hub）** —— 一款轻量、安全、开箱即用的局域网文件服务工具。  
**无需配置**，启动后同一局域网内的任何设备（手机、电脑、平板）均可通过浏览器访问、下载、预览文件。  
完美解决团队临时文件交换、跨设备传文件的痛点。

---

## ✨ 功能特性

- ✅ **即启即用** – 命令行交互选择共享目录，自动打印访问地址
- ✅ **递归浏览** – 完整目录树，支持面包屑导航
- ✅ **智能预览** – 文本、图片、音视频文件直接在线查看（文本超1MB自动拒绝）
- ✅ **HTML 网页预览** – `.html` 可在预览框内直接渲染（相对 css/js/img 正常加载），可一键切「渲染 / 源码」或在**新标签页**打开；Markdown 渲染表格与代码
- ✅ **目录树** – 默认展开根节点第一层，逐级展开无层数限制；可在「界面偏好」里选择是否显示文件，树内点文件即预览
- ✅ **强制下载** – 任意文件均可下载，保留原始文件名
- ✅ **实时搜索** – 前端即时过滤文件/文件夹
- ✅ **灵活排序** – 按名称、大小、时间升序/降序
- ✅ **Windows 资源管理器风格** – Ribbon 工具栏 + 目录树侧边栏 + 详情列表/图标网格双视图
- ✅ **URL 路径持久化** – Hash 路由 (#/path)，刷新不丢位置；切换目录**不写入浏览器历史**，前进/后退用工具栏按钮或 `Alt+← / Alt+→`
- ✅ **深浅主题** – 深色/浅色/跟随系统，一键切换，localStorage 持久化
- ✅ **安全隔离** – `realpath` + 分隔符精确匹配，防路径穿越与符号链接逃逸
- ✅ **跨平台** – Windows / Linux / macOS 全支持
- ✅ **文件图标库** – 内置 [dmhendricks/file-icon-vectors](https://github.com/dmhendricks/file-icon-vectors)（vivid / classic / square-o 三套 + Font Awesome 兜底），设置里随时切换，完全离线
- ✅ **文件属性识别** – 读取 Windows 隐藏/系统/只读属性（POSIX 按点文件与权限位推断）；隐藏文件灰显 + `(*)` + tooltip，系统文件带 `SYS` 徽标，两类都能在设置里统一开关
- ✅ **可扩展设置中心** – 折叠态是设置项列表，展开后变「左侧分类导航 + 右侧内容」（宽约 2/3 屏），为后续设置项留好结构
- ✅ **移动端适配** – 响应式布局，触控友好，侧边栏滑入/滑出
- ✅ **模块化** – 清晰项目结构，易于维护和扩展

---

## 📦 快速安装

### 1. 获取代码
下载 ZIP 压缩包并解压，或将项目文件夹复制到本地。

### 2. 安装依赖
```bash
uv sync
```
*使用`uv`管理Python环境，请先安装`uv`*

> ⚠️ 改过 `pyproject.toml` 的 `version` 或依赖后，`uv.lock` 会失效，`uv run` 会尝试联网重新解析依赖。
> 此时联网执行 `uv sync`（或 `uv lock`）重新生成即可，**不要手改 `uv.lock`**（它是自动生成文件）。
> 想完全绕开 uv 打开管理面板：`.venv\Scripts\python admin_panel.py`

---

## 🚀 启动服务

```bash
uv run run.py
```

启动过程：
1. 阅读风险提示并确认（输入 `y`）
2. 选择要共享的**根目录**（支持 Tab 补全、拖拽，默认值为上次使用的目录）
3. 服务启动后自动显示本机局域网访问地址

### 推荐：带参数的快速启动

```bash
# 共享 H 盘，跳过确认与二维码（约 1 秒就绪）
uv run run.py -d H:/ --no-confirm --no-qr

# 共享多个目录（根目录下按目录名分挂载点）
uv run run.py -d D:/Download -d E:/Media --no-confirm

# 启动后自动打开浏览器，并开启上传
uv run run.py -d H:/ --no-confirm --open --allow-upload
```

首次使用 `-d` 指定的目录会被记住（写入 `server_config.json` 的 `last_dirs`），
之后执行 `uv run run.py --no-confirm` 即复用上次目录，不必重复输入。

> 管理面板 `admin_panel.py` 只是一个启动器：它通过命令行参数调用 `run.py`，自身不承载服务器逻辑，
> 因此 GUI 与 CLI 的行为、端口和配置完全一致。日常更推荐直接用 CLI。

### 二维码 / 访问地址该用哪个 IP

启动时会列出本机所有非回环 IPv4，**第一个就是终端二维码与网页二维码默认指向的地址**，行尾标有 `← 二维码使用该地址`。
排序规则由 `app/utils.py:rank_local_ips` 决定，从可信到不可信依次为：

| 优先级 | 网段 | 说明 |
| --- | --- | --- |
| 最优先 | `192.168/16`、`10/8`、`172.16/12` | 家用/办公局域网，手机通常就在这段 |
| 次之 | 其他地址 | 各类 VPN / 虚拟网卡 |
| 靠后 | `100.64/10` | 运营商级 NAT、Tailscale 等 |
| 靠后 | `198.18/15` | WSL2 / Hyper-V / 网络基准测试保留段，手机永远连不上 |
| 最后 | `169.254/16` | DHCP 失败时的自分配地址 |

如果自动挑错了（比如笔记本同时接了 VPN），用 `--ip` 手动指定：

```bash
uv run run.py -d H:/ --no-confirm --ip 192.168.1.201
```

网页端「服务器信息 → 访问地址」列表里，当前二维码对应的那一条会高亮并带二维码图标，点其它地址即可切换。

示例输出：
```
==================================================
**Accepto：局域网文件中心（LAN File Hub）**
==================================================

⚠️  警告：
1. 当前服务使用 HTTP 明文传输
2. 局域网内其他设备可以访问
3. 请勿共享敏感文件
4. 请仅在受信局域网内使用

我理解风险并愿意开启共享？ Yes
请输入要共享的根目录绝对路径： /home/user/shared

✅ 共享根目录: /home/user/shared

🌐 服务启动后，您可以通过以下地址访问：
   http://192.168.1.100:5000/   ← 二维码使用该地址
   http://10.0.0.2:5000/

⏳ 正在启动 Flask 开发服务器...
按 Ctrl+C 停止服务。
```

---

## 🌐 访问与使用

- **局域网内**：在浏览器输入上述任意地址（如 `http://192.168.1.100:5000/`）
- **本机访问**：也可打开 `http://127.0.0.1:5000/`

**界面操作**：
- 点击文件夹图标或卡片进入子目录
- 点击面包屑导航快速跳转
- 右上角搜索框实时过滤
- 下拉菜单切换排序方式
- 工具栏切换详情列表/图标网格视图
- 左侧目录树快速导航，支持展开/折叠
- 键盘快捷键：Backspace 返回、F5 刷新、Ctrl+F 搜索、Alt+←/→ 应用内前进后退
- 文件卡片上的「下载」按钮直接保存文件
- 点击文件打开预览模态框（支持文本/图片/音视频）
- 点击「复制链接」一键分享当前目录

---

## 📂 项目结构

```
lan-file-server/
├── app/                      # 应用核心包
│   ├── __init__.py          # 应用工厂
│   ├── routes.py            # API 路由（列表/下载/预览/目录树）
│   ├── security.py          # 路径安全校验（realpath + 分隔符）
│   ├── utils.py             # 文件列表获取、排序
│   └── templates/
│       └── index.html       # Windows 资源管理器风格前端界面
├── docs/                     # 项目文档
│   ├── requirements.md      # 需求文档
│   ├── technical-spec.md    # 技术规范
│   ├── design-standards.md  # 设计规范
│   ├── workflow.md          # 执行步骤
│   └── known-issues.md      # 已知问题清单
├── devlog/                   # 开发日志
│   ├── BACKLOG.md           # TODO 清单
│   └── YYYY-MM-DD.md        # 每日日志
├── scripts/
│   └── gen_devlog.py        # 日志自动生成
├── config.py                # 配置文件（端口、预览大小限制、持久化设置）
├── run.py                   # 命令行启动入口
├── admin_panel.py           # 桌面启动器（tkinter，调用 run.py 子进程）
└── pyproject.toml           # 项目元数据与依赖
```

---

## 📡 API 接口文档

所有接口均接受 `GET` 请求，参数 `path` 为**虚拟路径**（以 `/` 开头，经 `encodeURIComponent` 编码）。

### 1. 获取目录列表
`GET /api/list?path={encoded_path}`  
响应 JSON：
```json
{
  "current_path": "/",
  "parent_path": "/",
  "files": [
    {
      "name": "报告.pdf",
      "is_dir": false,
      "size": 2048576,
      "modified": 1699123456,
      "ext": "pdf"
    }
  ]
}
```

### 2. 下载文件
`GET /api/download?path={encoded_path}`  
强制下载附件，文件名由服务器决定。

### 3. 预览文件
`GET /api/preview?path={encoded_path}`  
- 文本：返回纯文本（`text/plain`）
- 图片、音视频：内联响应，浏览器直接渲染/播放
- 其他类型：返回 `application/octet-stream` 并提示下载

### 4. 目录树
`GET /api/tree?path={encoded_path}`  
返回指定路径下的直接子目录（仅目录，不含文件），支持懒加载：
```json
{
  "path": "/Documents",
  "children": [
    { "name": "Reports", "path": "/Documents/Reports", "is_dir": true, "has_children": true }
  ]
}
```

---

## ⚠️ 安全注意事项

1. **仅限受信局域网** – 服务使用 HTTP 明文传输，**禁止**直接暴露在公网。
2. **路径校验** – 所有请求路径都会与共享根目录进行绝对路径比较，防止越权访问。已知边界情况详见 [docs/known-issues.md](docs/known-issues.md)。
3. **预览限制** – 文本文件超过 **1MB** 时会拒绝预览，防止内存溢出。
4. **敏感文件** – 请勿共享包含密码、密钥、个人隐私的目录。

---

## 📚 文档与开发日志

- **[docs/](docs/)** — 需求文档、技术规范、设计规范、工作流、已知问题清单
- **[devlog/](devlog/)** — 每日开发日志与 TODO 追踪
- **[CLAUDE.md](CLAUDE.md)** — Claude Code 工作指南


### 自定义配置
修改 `config.py` 可调整端口和预览大小限制：
```python
class Config:
    PORT = 8000                         # 服务端口
    MAX_TEXT_PREVIEW_SIZE = 2 * 1024 * 1024  # 文本预览上限 (2MB)
```

### 开发指南
开发规范、工作流、API 文档等详见 **[docs/](docs/)** 目录。
- 需求与功能：[docs/requirements.md](docs/requirements.md)
- 技术规范：[docs/technical-spec.md](docs/technical-spec.md)
- 设计规范：[docs/design-standards.md](docs/design-standards.md)
- 开发工作流：[docs/workflow.md](docs/workflow.md)
- 已知问题：[docs/known-issues.md](docs/known-issues.md)

---

## 📦 CDN 依赖（已本地化）

项目为实现完全离线可用，已将以下 CDN 资源下载到 `app/static/vendor/` 目录。

| 库 | 版本 | 本地路径 | 原 CDN URL | 更新方法 |
|----|------|---------|------------|----------|
| Font Awesome | 6.0.0-beta3 | `vendor/fontawesome-6.0.0-beta3/` | `cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0-beta3/` | 下载新版 CSS + webfonts，替换目录 |
| highlight.js | 11.9.0 | `vendor/highlight-11.9.0/` | `cdnjs.cloudflare.com/ajax/libs/highlight.js/11.9.0/` | 替换 JS + 主题 CSS 文件 |
| marked.js | 12.0.0 | `vendor/marked-12.0.0/` | `cdnjs.cloudflare.com/ajax/libs/marked/12.0.0/` | 替换 marked.min.js |
| File Icon Vectors | 1.0.0 | `vendor/file-icon-vectors/` | `registry.npmmirror.com/file-icon-vectors/-/file-icon-vectors-1.0.0.tgz` | 解包后取 `dist/file-icon-vectors.min.css` 与 `icons/{classic,vivid,square-o}` |

**更新方法**：下载新版文件 → 替换 `app/static/vendor/<lib>-<version>/` 目录 → 修改 `app/templates/index.html` 中的引用路径（版本号）。

---

## 📄 许可证

本项目采用 MIT 许可证，详情参见 [LICENSE](LICENSE) 文件。

---

## ❤️ 致谢

- [Flask](https://flask.palletsprojects.com/) – 轻量级 Web 框架
- [Font Awesome](https://fontawesome.com/) – 免费图标库
- [questionary](https://questionary.readthedocs.io/) – 优雅的命令行交互

---

*让文件共享像呼吸一样自然 🌬️*