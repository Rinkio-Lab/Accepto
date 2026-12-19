# app/attributes.py
"""文件属性探测模块（跨平台）

统一暴露三个前端关心的属性：
- hidden   隐藏（Windows 的「隐藏」属性 / Unix 以 . 开头的文件）
- system   系统文件（Windows 的「系统」属性，如 desktop.ini；Unix 无此概念恒为 False）
- readonly 只读（Windows 的「只读」属性 / Unix 无写权限）

Windows 走 ctypes 的 GetFileAttributesW（一次系统调用，开销与 os.stat 同量级），
其他平台用 os.stat + 文件名规则兜底，避免引入额外依赖。
"""
import ctypes
import logging
import os
import stat
import sys

logger = logging.getLogger(__name__)

IS_WINDOWS = sys.platform == 'win32'

# Win32 文件属性位
FILE_ATTRIBUTE_READONLY = 0x0001
FILE_ATTRIBUTE_HIDDEN = 0x0002
FILE_ATTRIBUTE_SYSTEM = 0x0004

if IS_WINDOWS:
    _GetFileAttributesW = ctypes.windll.kernel32.GetFileAttributesW
    _GetFileAttributesW.argtypes = [ctypes.c_wchar_p]
    _GetFileAttributesW.restype = ctypes.c_uint32
    INVALID_FILE_ATTRIBUTES = 0xFFFFFFFF


def _windows_attributes(path: str) -> dict:
    """读取 Windows 文件属性位"""
    raw = _GetFileAttributesW(path)
    if raw == INVALID_FILE_ATTRIBUTES:
        # 读不到（无权限/路径过长）时退化为「无属性」，不影响列表展示
        return {'hidden': False, 'system': False, 'readonly': False}
    return {
        'hidden': bool(raw & FILE_ATTRIBUTE_HIDDEN),
        'system': bool(raw & FILE_ATTRIBUTE_SYSTEM),
        'readonly': bool(raw & FILE_ATTRIBUTE_READONLY),
    }


def _posix_attributes(path: str, name: str) -> dict:
    """Unix/macOS：点文件视为隐藏，无系统文件概念"""
    hidden = name.startswith('.')
    readonly = False
    try:
        st = os.stat(path)
        readonly = not bool(st.st_mode & stat.S_IWUSR)
    except OSError:
        pass
    return {'hidden': hidden, 'system': False, 'readonly': readonly}


def get_attributes(path: str, name: str | None = None) -> dict:
    """
    返回 {'hidden': bool, 'system': bool, 'readonly': bool}

    path: 条目的完整路径
    name: 条目名（Unix 下用于判断点文件，省略则从 path 取）
    """
    if name is None:
        name = os.path.basename(path.rstrip('\\/')) or path
    try:
        if IS_WINDOWS:
            return _windows_attributes(path)
        return _posix_attributes(path, name)
    except Exception as exc:  # 属性探测绝不能让列表接口 500
        logger.debug("读取文件属性失败 %s: %s", path, exc)
        return {'hidden': False, 'system': False, 'readonly': False}
