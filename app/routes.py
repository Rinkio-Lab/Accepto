# app/routes.py
"""Flask 路由模块 — API 端点定义"""
import os
import io
import time
import logging
import mimetypes
import zipfile
from collections import defaultdict
from functools import lru_cache
from urllib.parse import quote, urlparse
from flask import jsonify, send_file, abort, request, render_template, current_app
from app.security import is_safe_path
from app.utils import get_file_list, get_local_ips
from app.attributes import get_attributes
from config import save_settings

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _package_version() -> str:
    """读取 pyproject.toml 里声明的版本号，失败返回空串

    不走 importlib.metadata：本项目通常以源码方式 `uv run`，
    dist-info 不一定存在，读 pyproject 更稳。
    """
    try:
        import tomllib
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent
        with open(root / 'pyproject.toml', 'rb') as f:
            return str(tomllib.load(f)['project']['version'])
    except Exception:
        return ''

# ---- SSE 目录变更监听 ----
# 单个连接最多存活 WATCH_MAX_TICKS * WATCH_INTERVAL_SECONDS 秒即结束，
# 由浏览器 EventSource 自动重连。这样长连接不会永久占住一个工作线程。
WATCH_INTERVAL_SECONDS = 5.0
WATCH_MAX_TICKS = 6


# ═══════════════════════════════════════════════════════════════════
# 路径解析
# ═══════════════════════════════════════════════════════════════════

def _resolve_path(share_roots: dict, request_path: str):
    """
    将虚拟请求路径解析为 (share_root, sub_path)

    支持多挂载点: /mount_name/subdir → (实际路径, /subdir)
    单 root（空键 ''）时直接使用；多 root 时从路径首段提取挂载名
    """
    if not share_roots:
        return None, None
    path = request_path.lstrip('/')
    if '' in share_roots and len(share_roots) == 1:
        return share_roots[''], request_path
    parts = path.split('/', 1)
    mount = parts[0]
    sub = '/' + parts[1] if len(parts) > 1 else '/'
    if mount in share_roots:
        return share_roots[mount], sub
    first_root = list(share_roots.values())[0]
    return first_root, request_path


def _share_roots() -> dict:
    """读取共享根映射（兼容只配置了 SHARE_ROOT_PATH 的旧调用方式）"""
    roots = current_app.config.get('SHARE_ROOTS') or {}
    if not roots:
        single = current_app.config.get('SHARE_ROOT_PATH')
        if single:
            roots = {'': single}
    return roots


def _resolve_target(request_path: str):
    """
    把虚拟请求路径解析为 (共享根, 子路径)

    越界、无法解析时直接 abort(403)，调用方不必重复做安全校验。
    """
    root, sub = _resolve_path(_share_roots(), request_path or '/')
    if not root or not is_safe_path(root, sub):
        logger.warning("路径访问被拒绝: path=%s, ip=%s", request_path, request.remote_addr)
        abort(403, description="路径访问被拒绝")
    return root, sub


def _is_mount_root(roots: dict, request_path: str) -> bool:
    """多挂载点时请求根目录，列表应展示挂载点，而不是某一个磁盘目录"""
    return len(roots) > 1 and '' not in roots and request_path in ('', '/')


def _mount_listing(roots: dict) -> dict:
    """构造根目录挂载点列表，字段与普通文件列表保持一致"""
    files = []
    for name, real_path in roots.items():
        try:
            modified = int(os.path.getmtime(real_path))
        except OSError:
            modified = 0
        files.append({
            'name': name,
            'is_dir': True,
            'size': 0,
            'modified': modified,
            'ext': None,
            'access_denied': False,
        })
    files.sort(key=lambda x: x['name'].lower())
    return {'current_path': '/', 'parent_path': '/', 'files': files}


# ═══════════════════════════════════════════════════════════════════
# 速率限制
# ═══════════════════════════════════════════════════════════════════

_rate_limit_store: dict[str, list[float]] = defaultdict(list)
RATE_LIMIT_WINDOW = 60   # 窗口时间（秒）
RATE_LIMIT_MAX = 100     # 每窗口最大请求数


def _check_rate_limit() -> bool:
    """检查当前请求 IP 是否超出速率限制，返回 True 表示被限制"""
    ip = request.remote_addr or '127.0.0.1'
    now = time.time()
    _rate_limit_store[ip] = [t for t in _rate_limit_store[ip] if now - t < RATE_LIMIT_WINDOW]
    if len(_rate_limit_store[ip]) >= RATE_LIMIT_MAX:
        return True
    _rate_limit_store[ip].append(now)
    return False


# ═══════════════════════════════════════════════════════════════════
# /files/ 目录列表辅助
# ═══════════════════════════════════════════════════════════════════

def escape_html_path(s: str) -> str:
    """转义路径中的 HTML 特殊字符（防止 XSS）"""
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def format_size_html(size: int) -> str:
    """格式化文件大小为可读字符串"""
    if size == 0:
        return '0 B'
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size < 1024:
            return f'{size:.1f} {unit}'
        size /= 1024
    return f'{size:.1f} PB'


def format_mtime_html(timestamp: float) -> str:
    """格式化 Unix 时间戳为可读日期字符串"""
    from datetime import datetime
    return datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d %H:%M')


_DIRECTORY_HTML_STYLE = (
    '<style>body{font-family:monospace;background:#0d1117;color:#e6edf3;padding:20px;}'
    'a{color:#58a6ff;text-decoration:none;}a:hover{text-decoration:underline;}'
    'ul{list-style:none;padding:0;}li{padding:4px 0;border-bottom:1px solid #30363d;}'
    '.size{color:#8b949e;float:right;}</style></head><body>'
)


def _render_directory_html(subpath: str, items: list[str], full_path: str) -> str:
    """
    生成 Apache 风格的目录列表 HTML（用于 /files/ 直链浏览）

    参数:
        subpath: 相对于 /files/ 的虚拟路径（如 '' 或 'subdir'）
        items: 已排序的目录条目名称列表
        full_path: 磁盘上的绝对路径
    """
    # 构建 HTML 头部
    html = '<!DOCTYPE html>\n<html><head><meta charset="utf-8"><title>'
    html += 'Index of /files/' + escape_html_path(subpath) + '</title>'
    html += _DIRECTORY_HTML_STYLE
    html += '<h1>📁 Index of /files/' + escape_html_path(subpath) + '</h1><ul>'

    # 返回上级目录链接（根目录则跳过）
    if subpath:
        parent = '/files/' + ('/'.join(subpath.split('/')[:-1]) if '/' in subpath else '')
        html += '<li>📂 <a href="' + parent + '">../</a></li>'

    # 逐条目渲染：图标 + 链接 + 修改时间 + 文件大小
    for item in items:
        item_path = full_path + os.sep + item
        is_dir = os.path.isdir(item_path)
        # 获取元数据（OSError 表示竞争条件：文件在 listdir 后被删除）
        try:
            size = os.path.getsize(item_path) if not is_dir else 0
            mtime = os.path.getmtime(item_path)
        except OSError:
            size = 0
            mtime = 0
        # URL 编码文件名（保留 '/' 用于路径拼接）
        href = (subpath + '/' if subpath else '') + quote(item, safe='/')
        icon = '📁' if is_dir else '📄'
        size_str = format_size_html(size) if not is_dir else '-'
        mtime_str = format_mtime_html(mtime)
        html += f'<li>{icon} <a href="{escape_html_path(href)}">{escape_html_path(item)}</a>'
        html += f'<span class="size">{mtime_str}  {size_str}</span></li>'

    html += '</ul></body></html>'
    return html


# ═══════════════════════════════════════════════════════════════════
# ZIP 辅助
# ═══════════════════════════════════════════════════════════════════

def _collect_zip_entries(zf: zipfile.ZipFile, prefix: str) -> list[dict]:
    """
    收集 ZIP 内指定路径下的直接子项，返回排序后的条目列表

    参数:
        zf: 已打开的 ZipFile 对象
        prefix: ZIP 内部路径前缀（空字符串表示根目录）
    返回:
        目录优先 + 名称不区分大小写排序的条目列表
    """
    entries: dict[str, dict] = {}
    for info in zf.infolist():
        name = info.filename.rstrip('/')
        if not name:
            continue
        # 过滤：仅保留 prefix 下的直接子项
        if prefix and not name.startswith(prefix + '/'):
            continue
        if name == prefix:
            continue  # 跳过自身
        # 提取相对于 prefix 的第一级名称
        rel = name[len(prefix) + 1:] if prefix else name
        first_part = rel.split('/')[0]
        if first_part in entries:
            continue  # 已收集，跳过
        # 判断是否为目录（路径含 '/' 或 ZIP 标记为目录）
        is_dir = '/' in rel or info.is_dir()
        entries[first_part] = {
            'name': first_part,
            'is_dir': is_dir,
            'size': info.file_size if not is_dir else 0,
            'compressed_size': info.compress_size,
            'path': (prefix + '/' + first_part).lstrip('/') if prefix else first_part
        }
    # 排序：目录在前，同类型按名称小写排序
    return sorted(entries.values(), key=lambda x: (not x['is_dir'], x['name'].lower()))


# ═══════════════════════════════════════════════════════════════════
# 中间件
# ═══════════════════════════════════════════════════════════════════

def _check_api_rate_limit():
    """对所有 /api/ 路径执行速率限制检查"""
    if request.path.startswith('/api/') and _check_rate_limit():
        abort(429, description="请求过于频繁，请稍后再试")


# ═══════════════════════════════════════════════════════════════════
# 错误处理器
# ═══════════════════════════════════════════════════════════════════

def _handle_403(e):
    """路径越界或无权限访问"""
    return jsonify({"error": str(e.description)}), 403


def _handle_404(e):
    """资源不存在"""
    return jsonify({"error": str(e.description)}), 404


def _handle_413(e):
    """请求体或文件过大"""
    return jsonify({"error": str(e.description)}), 413


def _handle_429(e):
    """请求过于频繁"""
    return jsonify({"error": str(e.description)}), 429


# ═══════════════════════════════════════════════════════════════════
# 路由处理函数 — 主页
# ═══════════════════════════════════════════════════════════════════

def route_index():
    """主页 — 渲染 SPA 骨架"""
    app = current_app
    return render_template('index.html',
                           allow_upload=app.config.get('ALLOW_UPLOAD', False),
                           default_lang=app.config.get('DEFAULT_LANG', 'zh'))


# ═══════════════════════════════════════════════════════════════════
# 路由处理函数 — 文件浏览
# ═══════════════════════════════════════════════════════════════════

def route_list():
    """返回指定路径下的文件/目录列表（JSON）"""
    roots = _share_roots()
    raw_path = request.args.get('path', '/')
    # 多挂载点：根目录展示挂载点本身，与 /api/tree 保持一致
    if _is_mount_root(roots, raw_path):
        return jsonify(_mount_listing(roots))

    share_root, path = _resolve_target(raw_path)
    data = get_file_list(share_root, path)
    if data is None:
        logger.info("目录不存在: path=%s", path)
        abort(404, description="目录不存在或无法访问")
    return jsonify(data)


def route_download():
    """强制下载指定文件（Content-Disposition: attachment）"""
    raw_path = request.args.get('path', '')
    if not raw_path:
        abort(403, description="路径访问被拒绝")
    share_root, path = _resolve_target(raw_path)
    full_path = os.path.join(share_root, path.lstrip('/'))
    if not os.path.isfile(full_path):
        logger.info("下载文件不存在: path=%s", path)
        abort(404, description="文件不存在")
    return send_file(full_path, as_attachment=True,
                     download_name=os.path.basename(full_path), conditional=True)


def route_preview():
    """
    文件内联预览

    安全策略：
    - HTML/SVG/XHTML → 强制以 text/plain 下载（防 XSS）
    - 文本文件 > 1MB → 拒绝预览
    """
    raw_path = request.args.get('path', '')
    if not raw_path:
        abort(403, description="路径访问被拒绝")
    share_root, path = _resolve_target(raw_path)
    full_path = os.path.join(share_root, path.lstrip('/'))
    if not os.path.isfile(full_path):
        abort(404, description="文件不存在")

    mime_type, _ = mimetypes.guess_type(full_path)
    if not mime_type:
        mime_type = 'application/octet-stream'

    # 阻止可执行 MIME 类型内联渲染
    dangerous_mimes = {'text/html', 'image/svg+xml', 'application/xhtml+xml'}
    if mime_type in dangerous_mimes:
        return send_file(full_path, mimetype='text/plain',
                         as_attachment=True, download_name=os.path.basename(full_path))

    # 大文本文件限制
    if mime_type.startswith('text/') and os.path.getsize(full_path) > current_app.config['MAX_TEXT_PREVIEW_SIZE']:
        abort(413, description="文本文件超过1MB，请下载后查看")

    return send_file(full_path, mimetype=mime_type, as_attachment=False, conditional=True)


# ═══════════════════════════════════════════════════════════════════
# 路由处理函数 — 目录探索
# ═══════════════════════════════════════════════════════════════════

def route_tree():
    """
    返回目录树结构（懒加载，支持多挂载点）

    前端每次展开一级时请求此端点。
    多挂载点时根节点返回所有挂载点的根目录列表。
    """
    share_roots = _share_roots()
    path = request.args.get('path', '/')
    include_files = request.args.get('files') == '1'

    # 多 root 根节点 → 列出所有挂载点
    if _is_mount_root(share_roots, path):
        children = []
        for name, real_path in share_roots.items():
            try:
                # 检查挂载点是否有子目录（决定展开箭头）
                has_children = os.path.isdir(real_path) and any(
                    os.path.isdir(os.path.join(real_path, sub)) for sub in os.listdir(real_path))
            except PermissionError:
                has_children = False
            children.append({
                'name': name, 'path': '/' + name,
                'is_dir': True, 'has_children': has_children
            })
        return jsonify({'path': '/', 'children': sorted(children, key=lambda x: x['name'].lower())})

    # 解析挂载名 → 实际磁盘路径
    share_root, sub_path = _resolve_target(path)

    target_dir = os.path.join(share_root, sub_path.lstrip('/'))
    if not os.path.isdir(target_dir):
        abort(404, description="目录不存在")

    # 收集子目录（默认仅目录；files=1 时连同文件一起返回，目录排在文件前）
    dir_children = []
    file_children = []
    try:
        for item in sorted(os.listdir(target_dir), key=lambda x: x.lower()):
            full_item = os.path.join(target_dir, item)
            child_path = path.rstrip('/') + '/' + item
            if os.path.isdir(full_item):
                # 预检子目录是否有下级目录（决定展开箭头显示）
                try:
                    has_children = any(
                        os.path.isdir(os.path.join(full_item, sub)) for sub in os.listdir(full_item))
                except PermissionError:
                    has_children = False
                dir_children.append({
                    'name': item, 'path': child_path,
                    'is_dir': True, 'has_children': has_children,
                    'attrs': get_attributes(full_item, item),
                })
            elif include_files:
                try:
                    size = os.path.getsize(full_item)
                except OSError:
                    size = 0
                file_children.append({
                    'name': item, 'path': child_path,
                    'is_dir': False, 'has_children': False,
                    'ext': os.path.splitext(item)[1].lstrip('.').lower(),
                    'size': size,
                    'attrs': get_attributes(full_item, item),
                })
    except PermissionError:
        # 整个目录不可读
        logger.warning("目录树无权限: path=%s", path)
        return jsonify({'path': path, 'children': [], 'access_denied': True})

    return jsonify({'path': path, 'children': dir_children + file_children})


def route_dirsize():
    """计算目录直接子项的大小统计"""
    raw_path = request.args.get('path', '/')
    share_root, path = _resolve_target(raw_path)

    target_dir = os.path.join(share_root, path.lstrip('/'))
    if not os.path.isdir(target_dir):
        abort(404, description="目录不存在")

    total_size, file_count, dir_count = 0, 0, 0
    try:
        for item in os.listdir(target_dir):
            full = os.path.join(target_dir, item)
            try:
                if os.path.isdir(full):
                    dir_count += 1
                else:
                    total_size += os.path.getsize(full)
                    file_count += 1
            except (PermissionError, FileNotFoundError):
                pass
    except PermissionError:
        return jsonify({"error": "无权限访问", "access_denied": True}), 403

    return jsonify({"path": path, "size": total_size,
                    "file_count": file_count, "dir_count": dir_count})


# ═══════════════════════════════════════════════════════════════════
# 路由处理函数 — 直链 /files/ 与 SSE
# ═══════════════════════════════════════════════════════════════════

def route_serve_files(subpath=''):
    """
    HTTP 直链服务：目录返回 HTML 列表，文件流式返回

    兼容播放器（Kodi 等）：文件不设 Content-Disposition: attachment
    """
    virtual_path = '/' + subpath if subpath else '/'
    share_root, sub_path = _resolve_target(virtual_path)

    full_path = os.path.join(share_root, sub_path.lstrip('/'))
    if not os.path.exists(full_path):
        abort(404, description="路径不存在")

    # 目录 → Apache 风格 HTML 列表
    if os.path.isdir(full_path):
        try:
            items = sorted(os.listdir(full_path), key=lambda x: x.lower())
        except PermissionError:
            abort(403, description="无权限访问")
        html = _render_directory_html(subpath, items, full_path)
        return html, 200, {'Content-Type': 'text/html; charset=utf-8'}

    # 文件 → 流式内联返回
    if not os.path.isfile(full_path):
        abort(404, description="文件不存在")
    mime_type, _ = mimetypes.guess_type(full_path)
    return send_file(full_path, mimetype=mime_type or 'application/octet-stream',
                     as_attachment=False, conditional=True)


def route_watch():
    """
    SSE 端点：定期比对目录 mtime，变更时推送通知

    有界流：最多推送 WATCH_MAX_TICKS 次后正常结束（约 30 秒），
    浏览器端 EventSource 会自动重连，避免单个连接永久占用工作线程
    （原实现是 while True，配合单线程服务器会把整个服务堵死）。
    """
    raw_path = request.args.get('path', '/')
    share_root, path = _resolve_target(raw_path)

    target_dir = os.path.join(share_root, path.lstrip('/'))
    if not os.path.isdir(target_dir):
        abort(404)

    def generate():
        last_mtime = None
        try:
            last_mtime = os.path.getmtime(target_dir)
        except OSError:
            pass
        yield 'data: {"connected": true}\n\n'

        for _ in range(WATCH_MAX_TICKS):
            time.sleep(WATCH_INTERVAL_SECONDS)
            try:
                current_mtime = os.path.getmtime(target_dir)
            except OSError:
                continue
            if last_mtime is not None and current_mtime != last_mtime:
                yield 'data: {"changed": true}\n\n'
                last_mtime = current_mtime
            else:
                yield 'data: {"changed": false}\n\n'

        # 正常收尾：提示前端流已结束，EventSource 会自行重连
        yield 'data: {"reconnect": true}\n\n'

    return current_app.response_class(
        generate(), mimetype='text/event-stream',
        headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'}
    )


# ═══════════════════════════════════════════════════════════════════
# 路由处理函数 — 文件上传
# ═══════════════════════════════════════════════════════════════════

def route_upload():
    """
    文件上传端点

    安全措施：
    - 拒绝路径遍历字符（.. / \\）
    - 拒绝可执行扩展名黑名单
    - 同名文件自动追加序号
    """
    share_root, target_path = _resolve_target(request.args.get('path', '/'))


    target_dir = os.path.join(share_root, target_path.lstrip('/'))
    if not os.path.isdir(target_dir):
        abort(404, description="目标目录不存在")

    if 'file' not in request.files:
        abort(400, description="未选择文件")

    uploaded = request.files['file']
    if not uploaded.filename:
        abort(400, description="文件名为空")

    filename = uploaded.filename
    # 拒绝路径遍历
    if '..' in filename or '/' in filename or '\\' in filename:
        abort(400, description="文件名包含非法字符")

    # 扩展名黑名单
    dangerous_exts = {'.exe', '.bat', '.cmd', '.sh', '.com', '.dll', '.sys', '.msi', '.scr'}
    ext = os.path.splitext(filename)[1].lower()
    if ext in dangerous_exts:
        abort(400, description=f"禁止上传 {ext} 类型文件")

    # 同名策略：追加序号
    dest = os.path.join(target_dir, filename)
    if os.path.exists(dest):
        base, e = os.path.splitext(filename)
        counter = 1
        while os.path.exists(os.path.join(target_dir, f"{base}_{counter}{e}")):
            counter += 1
        dest = os.path.join(target_dir, f"{base}_{counter}{e}")

    try:
        uploaded.save(dest)
        logger.info("文件上传成功: %s -> %s", filename, dest)
        return jsonify({"ok": True, "saved_as": os.path.basename(dest)})
    except Exception as e:
        logger.error("文件上传失败: %s", e)
        abort(500, description="文件保存失败")


# ═══════════════════════════════════════════════════════════════════
# 路由处理函数 — ZIP 压缩包
# ═══════════════════════════════════════════════════════════════════

def route_zip():
    """浏览 ZIP 压缩包内部文件列表（支持 inner 参数进入子目录）"""
    raw_path = request.args.get('path', '')
    inner_path = request.args.get('inner', '')

    if not raw_path:
        abort(403, description="路径访问被拒绝")
    share_root, path = _resolve_target(raw_path)

    full_path = os.path.join(share_root, path.lstrip('/'))
    if not os.path.isfile(full_path):
        abort(404, description="文件不存在")

    try:
        with zipfile.ZipFile(full_path, 'r') as zf:
            prefix = inner_path.lstrip('/') if inner_path else ''
            children = _collect_zip_entries(zf, prefix)
            return jsonify({'path': path, 'inner_path': prefix, 'children': children})
    except zipfile.BadZipFile:
        abort(400, description="不是有效的 ZIP 文件")
    except PermissionError:
        abort(403, description="文件无权限访问")


def route_zip_download():
    """从 ZIP 中提取单个文件下载（含 ZIP 炸弹防护：100MB 上限）"""
    raw_path = request.args.get('path', '')
    inner = request.args.get('inner', '')

    if not raw_path or not inner:
        abort(403, description="路径访问被拒绝")
    share_root, path = _resolve_target(raw_path)

    full_path = os.path.join(share_root, path.lstrip('/'))
    if not os.path.isfile(full_path):
        abort(404, description="文件不存在")

    try:
        with zipfile.ZipFile(full_path, 'r') as zf:
            for info in zf.infolist():
                if info.filename.rstrip('/') == inner and not info.is_dir():
                    MAX_ZIP_EXTRACT = 100 * 1024 * 1024
                    if info.file_size > MAX_ZIP_EXTRACT:
                        abort(413, description="ZIP 内文件过大（超过100MB），请解压后访问")
                    data = zf.open(info).read()
                    mime_type, _ = mimetypes.guess_type(os.path.basename(inner))
                    return send_file(
                        io.BytesIO(data),
                        mimetype=mime_type or 'application/octet-stream',
                        as_attachment=True, download_name=os.path.basename(inner))
            abort(404, description="ZIP 内文件不存在")
    except zipfile.BadZipFile:
        abort(400, description="不是有效的 ZIP 文件")


# ═══════════════════════════════════════════════════════════════════
# 路由处理函数 — 服务器信息与配置
# ═══════════════════════════════════════════════════════════════════

def route_server_info():
    """返回监听配置、本机 IP 访问地址列表、二维码 URL"""
    host = current_app.config['HOST']
    port = current_app.config['PORT']
    proto = current_app.config['PROTO']

    ips = get_local_ips() if host in ('0.0.0.0', '::') else ([host] if host else ['127.0.0.1'])
    access_urls = [f"{proto}://{ip}:{port}/" for ip in ips]

    lan_ips = [ip for ip in ips if not ip.startswith('127.')]
    # PRIMARY_IP 由 run.py 按 --ip 或排序结果写入，保证与终端二维码一致
    qr_ip = current_app.config.get('PRIMARY_IP') or (lan_ips or ips)[0]

    return jsonify({
        'host': host, 'port': port, 'proto': proto,
        'version': _package_version(),
        'local_ips': ips, 'access_urls': access_urls,
        'qr_url': f"{proto}://{qr_ip}:{port}/",
        'allow_upload': current_app.config.get('ALLOW_UPLOAD', False),
        'default_lang': current_app.config.get('DEFAULT_LANG', 'zh'),
    })


def route_qr():
    """生成指定 URL 的二维码 SVG 图片"""
    url = request.args.get('url', '')
    if len(url) > 512 or urlparse(url).scheme not in ('http', 'https'):
        abort(400, description="二维码 URL 无效")

    import qrcode
    from qrcode.image.svg import SvgPathImage
    qr = qrcode.QRCode(border=1, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(image_factory=SvgPathImage)

    buf = io.BytesIO()
    img.save(buf)
    return current_app.response_class(
        buf.getvalue(), mimetype='image/svg+xml',
        headers={'Cache-Control': 'no-cache'})


def route_server_config():
    """
    保存服务器监听配置到持久化文件（重启后生效）

    校验规则：
    - 端口: 1-65535 整数
    - 监听地址: 0.0.0.0/:: 或本机 IP
    - 语言: zh/en/ja
    - 上传大小: 1-2048 MB
    """
    data = request.get_json(silent=True) or {}
    port = data.get('port')
    host = data.get('host')
    default_lang = data.get('default_lang')
    allow_upload = data.get('allow_upload')
    max_upload_size_mb = data.get('max_upload_size_mb')

    # ---- 字段校验 ----
    if not isinstance(port, int) or not (1 <= port <= 65535):
        abort(400, description="端口无效（必须为 1-65535 的整数）")

    # 监听地址：允许全接口或本机具体 IP
    valid_hosts = {'0.0.0.0', '::'} | set(get_local_ips())
    if host not in valid_hosts:
        abort(400, description="监听地址无效（请选择所有接口或本机 IP）")

    # 可选字段校验
    if default_lang is not None and default_lang not in ('zh', 'en', 'ja'):
        abort(400, description="语言无效（zh/en/ja）")
    if allow_upload is not None and not isinstance(allow_upload, bool):
        abort(400, description="上传开关必须为布尔值")
    if max_upload_size_mb is not None:
        if not isinstance(max_upload_size_mb, int) or not (1 <= max_upload_size_mb <= 2048):
            abort(400, description="上传大小上限无效（1-2048 MB）")

    # ---- 构建并保存 ----
    # 仅保存非 None 字段，避免覆盖文件中已有的其他设置
    settings = {'host': host, 'port': port}
    for k in ('default_lang', 'allow_upload', 'max_upload_size_mb'):
        if data.get(k) is not None:
            settings[k] = data[k]

    try:
        save_settings(settings)
    except OSError:
        logger.error("持久化配置写入失败: %s", settings)
        abort(500, description="配置保存失败")

    logger.info("服务器配置已保存（重启生效）: %s", settings)
    return jsonify({'ok': True, 'restart_required': True, **settings})


# ═══════════════════════════════════════════════════════════════════
# 主入口 — 路由注册
# ═══════════════════════════════════════════════════════════════════

def init_app(app):
    """
    绑定所有路由与中间件到 Flask 实例

    所有路由处理函数均为模块级函数（而非闭包），
    通过 app.add_url_rule / register_error_handler 注册。
    这确保每个处理函数可独立测试，且工具能正确分析复杂度。
    """
    # ---- 中间件 ----
    app.before_request(_check_api_rate_limit)

    # ---- 错误处理器（JSON 格式）----
    app.register_error_handler(403, _handle_403)
    app.register_error_handler(404, _handle_404)
    app.register_error_handler(413, _handle_413)
    app.register_error_handler(429, _handle_429)

    # ---- 核心路由 ----
    app.add_url_rule('/', 'index', route_index)
    app.add_url_rule('/api/list', 'api_list', route_list)
    app.add_url_rule('/api/download', 'api_download', route_download)
    app.add_url_rule('/api/preview', 'api_preview', route_preview)
    app.add_url_rule('/api/tree', 'api_tree', route_tree)
    app.add_url_rule('/api/dirsize', 'api_dirsize', route_dirsize)
    app.add_url_rule('/files/', 'serve_files_root', route_serve_files, defaults={'subpath': ''})
    app.add_url_rule('/files/<path:subpath>', 'serve_files', route_serve_files)
    app.add_url_rule('/api/watch', 'api_watch', route_watch)

    # ---- 文件上传（条件启用）----
    if app.config.get('ALLOW_UPLOAD'):
        app.add_url_rule('/api/upload', 'api_upload', route_upload, methods=['POST'])

    # ---- ZIP 压缩包 ----
    app.add_url_rule('/api/zip', 'api_zip', route_zip)
    app.add_url_rule('/api/zip-download', 'api_zip_download', route_zip_download)

    # ---- 服务器信息与配置 ----
    app.add_url_rule('/api/server-info', 'api_server_info', route_server_info)
    app.add_url_rule('/api/qr', 'api_qr', route_qr)
    app.add_url_rule('/api/server-config', 'api_server_config', route_server_config, methods=['POST'])
