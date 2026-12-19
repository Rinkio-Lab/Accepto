# app/utils.py
"""文件列表获取、排序与网卡地址选择模块"""
import os
import socket
import logging
import ipaddress
from pathlib import Path

from app.attributes import get_attributes

logger = logging.getLogger(__name__)


def _ip_priority(ip: str) -> int:
    """
    给本机 IPv4 地址打分，分数越小越可能是手机能访问到的局域网地址

    打分依据（从可信到不可信）：
    - 192.168/16、10/8、172.16/12：典型家用/办公局域网
    - 198.18.0.0/15：WSL2 / Hyper-V / 网络基准测试保留段，手机永远访问不到
    - 100.64.0.0/10：运营商级 NAT（Tailscale 等虚拟组网）
    - 其余（各类 VPN 虚拟网卡）排在私网之后
    """
    try:
        addr = ipaddress.IPv4Address(ip)
    except ValueError:
        return 90

    if addr.is_loopback:
        return 99
    if addr.is_link_local:
        return 80  # 169.254.x.x，DHCP 失败时的自分配地址
    if addr in ipaddress.IPv4Network('198.18.0.0/15'):
        return 70
    if addr in ipaddress.IPv4Network('100.64.0.0/10'):
        return 60
    if addr in ipaddress.IPv4Network('192.168.0.0/16'):
        return 0
    if addr in ipaddress.IPv4Network('10.0.0.0/8'):
        return 10
    if addr in ipaddress.IPv4Network('172.16.0.0/12'):
        return 15
    return 40  # 其他（VPN 虚拟网卡、公网地址等）


def rank_local_ips(ips) -> list[str]:
    """按「最可能是真实局域网地址」排序，同分时按地址字符串排序保证稳定"""
    return sorted(ips, key=lambda ip: (_ip_priority(ip), ip))


def get_local_ips() -> list[str]:
    """
    获取本机所有非回环 IPv4 地址，并按可用性排序（首个最适合给手机扫码）

    通过主机名 DNS 解析获取所有网卡 IP，
    过滤 IPv6 和回环地址。失败时回退到 ['127.0.0.1']
    """
    ips: set[str] = set()
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None):
            ip: str = str(info[4][0])
            if ':' not in ip and not ip.startswith('127.'):
                ips.add(ip)
    except Exception:
        pass
    return rank_local_ips(ips) or ['127.0.0.1']


def get_access_urls(host: str, port: int, proto: str = 'http') -> list[str]:
    """
    生成所有可访问地址列表

    绑定 0.0.0.0 时返回每个本机 IP 的 URL；
    绑定特定 IP 时仅返回该 IP 的 URL
    """
    ips = [host] if host not in ('0.0.0.0', '::') else get_local_ips()
    return [f"{proto}://{ip}:{port}/" for ip in ips]


def _build_entry(target_dir: str, item: str) -> dict | None:
    """
    为目录条目构建 API 响应字典

    target_dir: 父目录的绝对路径
    item: 条目名称
    返回: 条目信息字典，或 None（权限不足/文件已删除）
    """
    full_item = os.path.join(target_dir, item)
    try:
        stat_result = os.stat(full_item)
        is_dir = os.path.isdir(full_item)
        return {
            'name': item,
            'is_dir': is_dir,
            'size': 0 if is_dir else stat_result.st_size,
            'modified': int(stat_result.st_mtime),
            'ext': None if is_dir else Path(item).suffix.lower().lstrip('.'),
            'access_denied': False,
            # 隐藏 / 系统 / 只读属性，供前端按偏好筛选与标注
            'attrs': get_attributes(full_item, item),
        }
    except PermissionError:
        logger.warning("权限不足，跳过条目: %s", full_item)
        return None
    except FileNotFoundError:
        # 竞争条件：文件在 os.listdir 后立即被删除
        logger.debug("条目已不存在（可能被删除）: %s", full_item)
        return None


def get_file_list(share_root: str, relative_path: str):
    """
    获取指定虚拟路径下的文件/目录列表

    share_root: 共享根目录的绝对路径
    relative_path: 以 '/' 开头的虚拟路径（如 /subdir）
    返回: dict {current_path, parent_path, files} 或 None（目标不是目录）
    """
    target_dir = os.path.join(share_root, relative_path.lstrip('/'))
    if not os.path.isdir(target_dir):
        return None

    entries = []
    try:
        for item in os.listdir(target_dir):
            entry = _build_entry(target_dir, item)
            if entry is not None:
                entries.append(entry)
    except PermissionError:
        # 整个目录不可读 — 返回标记供前端显示 🔒 图标
        logger.warning("目录无读取权限: %s", target_dir)
        return {
            'current_path': relative_path,
            'parent_path': _get_parent_path(relative_path),
            'files': [],
            'access_denied': True
        }

    # 排序：目录优先，同类型按名称不区分大小写
    entries.sort(key=lambda x: (not x['is_dir'], x['name'].lower()))

    return {
        'current_path': relative_path,
        'parent_path': _get_parent_path(relative_path),
        'files': entries
    }


def _get_parent_path(relative_path: str) -> str:
    """计算父路径，根目录的父路径为 '/'"""
    if relative_path == '/':
        return '/'
    parent = str(Path(relative_path).parent).replace('\\', '/')
    return '/' + parent.lstrip('/')
