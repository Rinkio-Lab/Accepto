# app/security.py
"""路径安全校验模块 — 防止目录遍历与符号链接逃逸攻击"""
import os
import logging

logger = logging.getLogger(__name__)


def _normalize(path: str) -> str:
    """
    归一化路径用于比较

    realpath 解析符号链接/Junction 与 ..，normpath 去掉末尾分隔符
    （盘符根目录 H:/ 会保留为 H:\\，由 commonpath 统一处理），
    normcase 在 Windows 上统一大小写与分隔符。
    """
    return os.path.normcase(os.path.normpath(os.path.realpath(path)))


def is_safe_path(share_root: str, request_path: str) -> bool:
    """
    校验请求路径是否位于共享根目录下

    share_root: 绝对路径字符串（如 C:\\shared 或 H:/）
    request_path: 已解码的请求路径，以 '/' 开头（如 /subdir/file.txt）
    返回: True 表示路径安全，False 表示路径越界

    使用 os.path.commonpath 而非字符串前缀匹配，
    避免盘符根目录（H:/ → H:\\）拼接出 H:\\\\ 导致全部误判为越界。
    """
    if not share_root:
        return False

    share_real = _normalize(share_root)
    full_path = _normalize(os.path.join(share_root, request_path.lstrip('/')))

    try:
        safe = os.path.commonpath([share_real, full_path]) == share_real
    except ValueError:
        # 不同盘符/不同驱动器，commonpath 直接抛错
        safe = False

    if not safe:
        logger.warning(
            "路径越界请求被拒绝: request_path=%s, resolved=%s, share_root=%s",
            request_path, full_path, share_real
        )

    return safe


def is_safe_path_multi(share_roots: dict, request_path: str, virtual_root: str = '') -> bool:
    """
    多根目录版本的路径校验

    request_path 格式: /mount_name/subdir/file.txt 或 /subdir/file.txt（默认 root）
    从请求路径中提取虚拟挂载名，映射到实际路径进行校验。

    注意：路由层已改用 app.routes._resolve_target，本函数保留给外部调用与测试。
    """
    if not share_roots:
        return False

    # 解析请求路径的挂载部分
    path = request_path.lstrip('/')
    if not path:
        # 根目录请求
        return True

    # 尝试匹配挂载点
    parts = path.split('/', 1)
    mount_name = parts[0]
    sub_path = '/' + parts[1] if len(parts) > 1 else '/'

    # 如果挂载名匹配某个 root
    if mount_name in share_roots and mount_name:
        return is_safe_path(share_roots[mount_name], sub_path)

    # 如果只有一个默认 root（空字符串键），回退到原始逻辑
    if '' in share_roots:
        return is_safe_path(share_roots[''], request_path)

    return False
