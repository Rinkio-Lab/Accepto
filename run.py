#!/usr/bin/env python3
# run.py — LAN File Server 启动入口
"""支持 CLI 参数模式和交互式模式两种启动方式

设计要点：
- Flask / questionary 均为延迟导入，--version 等轻量命令不再付出两秒导入成本
- 端口占用检测在 Windows 上不使用 SO_REUSEADDR（否则会误判可用并起出两个监听进程）
- 服务器使用多线程模式，避免一个长连接堵死整个服务
"""
import sys
import os
import json
import socket
import signal
import time
import webbrowser
import argparse
import urllib.request
from pathlib import Path
from config import Config, load_settings, save_settings

__version__ = "0.3.0"


# ═══════════════════════════════════════════════════════════════════
# 依赖辅助
# ═══════════════════════════════════════════════════════════════════

def show_qr_code(url: str):
    """在终端打印 ASCII 二维码（失败时静默降级）"""
    try:
        import qrcode
        qr = qrcode.QRCode(border=1)
        qr.add_data(url)
        qr.make(fit=True)
        qr.print_ascii(invert=True)
    except Exception:
        pass  # 二维码失败不影响启动


# ═══════════════════════════════════════════════════════════════════
# 端口检测
# ═══════════════════════════════════════════════════════════════════

def check_port_available(host: str, port: int) -> bool:
    """
    检测端口是否可用（尝试绑定）

    注意：Windows 上 SO_REUSEADDR 允许绑定到已被占用的端口，
    会让两个服务器实例同时监听同一端口，必须改用 SO_EXCLUSIVEADDRUSE。
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if os.name == 'nt' and hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def find_available_port(host: str, start_port: int, max_attempts: int = 100) -> int | None:
    """从指定端口开始查找第一个可用端口"""
    for port in range(start_port, start_port + max_attempts):
        if check_port_available(host, port):
            return port
    return None


def is_our_instance(port: int, timeout: float = 0.8) -> bool:
    """判断占用该端口的服务是否是本程序（避免重复启动出两个实例）"""
    try:
        url = f'http://127.0.0.1:{port}/api/server-info'
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        return isinstance(data, dict) and 'local_ips' in data and 'default_lang' in data
    except Exception:
        return False


# ═══════════════════════════════════════════════════════════════════
# 命令行参数
# ═══════════════════════════════════════════════════════════════════

def parse_args():
    """解析命令行参数（按功能分组）"""
    parser = argparse.ArgumentParser(
        description='局域网文件共享服务器 — 在浏览器中浏览、搜索、下载、预览共享目录中的文件'
    )

    # ---- 启动配置 ----
    parser.add_argument(
        '-p', '--port', type=int, default=None,
        help=f'监听端口（默认: {Config.PORT}）'
    )
    parser.add_argument(
        '--host', type=str, default=None,
        help='绑定地址（默认: 0.0.0.0）'
    )
    parser.add_argument(
        '--ssl', action='store_true',
        help='启用 HTTPS（自签名证书）'
    )
    parser.add_argument(
        '--ip', type=str, default=None,
        help='用于二维码与提示的网卡地址（默认自动挑选最像局域网的地址）'
    )

    # ---- 共享目录 ----
    parser.add_argument(
        '-d', '--dir', type=str, action='append', default=None,
        help='共享根目录路径（可重复使用共享多个目录，不指定则复用上次目录或进入交互式选择）'
    )
    parser.add_argument(
        '--no-confirm', action='store_true',
        help='跳过 HTTP 明文传输风险确认'
    )

    # ---- 功能开关 ----
    parser.add_argument(
        '-o', '--open', action='store_true',
        help='启动后自动打开默认浏览器'
    )
    parser.add_argument(
        '--allow-upload', action='store_true',
        help='启用文件上传功能（默认关闭）'
    )

    # ---- 显示选项 ----
    parser.add_argument(
        '--qr', action='store_true', default=True,
        help='显示终端二维码（默认开启）'
    )
    parser.add_argument(
        '--no-qr', action='store_true',
        help='不显示二维码'
    )
    parser.add_argument(
        '-v', '--version', action='version',
        version=f'LAN File Server v{__version__}',
        help='显示版本号'
    )

    return parser.parse_args()


# ═══════════════════════════════════════════════════════════════════
# 启动决策
# ═══════════════════════════════════════════════════════════════════

def interactive_main(default_dir: str | None = None) -> str:
    """交互式模式：引导用户确认风险并选择共享目录（questionary 延迟导入）"""
    import questionary

    print("\n" + "=" * 50)
    print("局域网文件共享服务器 (LAN File Server)")
    print("=" * 50)
    print("\n⚠️  警告：\n1. 当前服务使用 HTTP 明文传输\n2. 局域网内其他设备可以访问\n3. 请勿共享敏感文件\n4. 请仅在受信局域网内使用\n")
    if not questionary.confirm("我理解风险并愿意开启共享？").ask():
        print("用户取消，退出。")
        sys.exit(0)

    while True:
        root_input = questionary.path(
            "请输入要共享的根目录绝对路径：",
            only_directories=True,
            default=default_dir or str(Path.cwd())
        ).ask()
        if not root_input:
            print("未输入路径，退出。")
            sys.exit(0)
        try:
            p = Path(root_input).expanduser().resolve()
            if p.is_dir():
                return str(p)
            print("❌ 路径无效或不是目录，请重新输入。")
        except Exception:
            print("❌ 路径解析失败，请重新输入。")


def _resolve_port(args, persisted: dict) -> int:
    """
    确定监听端口

    优先级: CLI --port > 持久化配置 > Config.PORT 默认值
    端口被占用时：若已存在本程序实例则提示后退出，否则自动查找相邻可用端口
    """
    port = args.port if args.port is not None else persisted.get('port') or Config.PORT
    host = args.host or persisted.get('host') or Config.HOST

    if check_port_available(host, port):
        return port

    if is_our_instance(port):
        print(f"ℹ️  本服务已在端口 {port} 运行，无需重复启动。")
        print(f"   本机访问：http://127.0.0.1:{port}/")
        sys.exit(0)

    if args.port:
        # CLI 显式指定端口被占用 → 报错退出
        print(f"❌ 端口 {port} 已被其他程序占用，请使用 --port 指定其他端口。")
        sys.exit(1)

    # 自动查找可用端口
    alt_port = find_available_port(host, port + 1)
    if alt_port:
        print(f"⚠️  端口 {port} 已被占用，自动切换为端口 {alt_port}。")
        return alt_port

    print(f"❌ 端口 {port} 及后续 100 个端口均被占用，无法启动。")
    sys.exit(1)


def _resolve_share_roots(args, persisted: dict) -> dict:
    """
    确定共享目录映射

    优先级: CLI -d > 上次使用的目录 > 交互式选择
    CLI 模式: 每个目录映射为 {目录名: 绝对路径}
    单目录:  映射为 {'': 路径}（可直接挂在根路径）
    """
    # ---- CLI 指定目录 ----
    if args.dir:
        dirs = []
        for d in args.dir:
            p = Path(d).expanduser().resolve()
            if not p.is_dir():
                print(f"❌ 指定的共享目录不存在: {d}")
                sys.exit(1)
            dirs.append(str(p))
        return _build_share_roots(dirs)

    # ---- 复用上次目录（--no-confirm 时不再询问）----
    last_dirs = [d for d in (persisted.get('last_dirs') or []) if isinstance(d, str) and os.path.isdir(d)]
    if last_dirs and args.no_confirm:
        print(f"\n♻️  复用上次共享目录（{len(last_dirs)} 个），如需更换请加 -d 参数。")
        return _build_share_roots(last_dirs)

    if args.no_confirm:
        print("❌ --no-confirm 需要能在上次目录或 -d 参数中找到共享目录")
        sys.exit(1)

    # ---- 交互式模式 ----
    default_dir = last_dirs[0] if last_dirs else None
    return {'': interactive_main(default_dir)}


def _build_share_roots(dirs: list[str]) -> dict:
    """把目录列表转换为 {挂载名: 绝对路径}，右键项自动去重命名"""
    if len(dirs) == 1:
        return {'': dirs[0]}

    share_roots: dict[str, str] = {}
    for d in dirs:
        name = Path(d).name or d  # 盘符根目录（H:\）的 name 为空，回退为盘符本身
        orig_name = name
        counter = 1
        while name in share_roots:
            name = f"{orig_name}_{counter}"
            counter += 1
        share_roots[name] = d

    print(f"\n✅ 共享目录 ({len(share_roots)} 个):")
    for k, v in share_roots.items():
        print(f"   /{k} → {v}")
    return share_roots


def _remember_dirs(share_roots: dict) -> None:
    """记住本次共享目录，下次启动可复用"""
    try:
        save_settings({'last_dirs': list(share_roots.values())})
    except OSError:
        pass  # 记忆失败不影响启动


# ═══════════════════════════════════════════════════════════════════
# 主入口
# ═══════════════════════════════════════════════════════════════════

def main():
    """
    主入口：解析参数 → 确定端口/目录 → 创建应用 → 启动服务

    流程：
    1. 解析 CLI 参数
    2. 加载持久化配置
    3. 确定监听端口（含占用检测与自动切换）
    4. 确定共享目录
    5. 显示访问地址与二维码
    6. 创建 Flask 应用并启动（多线程）
    """
    started_at = time.perf_counter()
    args = parse_args()

    # 加载持久化配置（优先级低于 CLI 参数）
    persisted = load_settings()
    host = args.host or persisted.get('host') or Config.HOST
    allow_upload = args.allow_upload or bool(persisted.get('allow_upload', False))
    default_lang = persisted.get('default_lang') or Config.DEFAULT_LANG

    # 确定端口与共享目录
    port = _resolve_port(args, persisted)
    share_roots = _resolve_share_roots(args, persisted)
    _remember_dirs(share_roots)

    # 显示访问地址（get_local_ips 已按「最可能是局域网地址」排序）
    from app.utils import get_local_ips

    proto = 'https' if args.ssl else 'http'
    ips = get_local_ips()
    primary_ip = args.ip or ips[0]
    if args.ip and args.ip not in ips:
        print(f"⚠️  指定的 --ip {args.ip} 不在本机网卡地址中，仍按该地址生成二维码。")

    print(f"\n🌐 服务启动后，您可以通过以下地址访问：")
    for ip in ips:
        mark = '   ← 二维码使用该地址' if ip == primary_ip else ''
        print(f"   {proto}://{ip}:{port}/{mark}")

    # 终端二维码（默认显示）
    if args.qr and not args.no_qr:
        qr_url = f"{proto}://{primary_ip}:{port}/"
        print(f"\n📱 二维码（{qr_url}）：")
        print("   手机需与本机在同一局域网；若扫不开，可用 --ip 指定正确的网卡地址。")
        show_qr_code(qr_url)

    # 创建 Flask 应用实例（延迟导入，缩短 --version 等命令的响应时间）
    from app import create_app

    app = create_app(share_roots, allow_upload=allow_upload,
                     host=host, port=port, use_ssl=args.ssl,
                     default_lang=default_lang)
    # 终端二维码用的地址，供 /api/server-info 保持一致
    app.config['PRIMARY_IP'] = primary_ip

    # 优雅关闭处理器
    def shutdown_handler(signum, frame):
        print("\n\n🛑 收到关闭信号，正在停止服务...")
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown_handler)
    signal.signal(signal.SIGTERM, shutdown_handler)

    # 自动打开浏览器
    if args.open:
        url = f"{proto}://127.0.0.1:{port}/"
        print(f"🌐 正在打开浏览器: {url}")
        webbrowser.open(url)

    print(f"\n⏳ 正在启动服务器（就绪耗时 {time.perf_counter() - started_at:.2f}s）...")
    print("按 Ctrl+C 停止服务。\n")

    # 多线程：避免单个请求（含 SSE 长连接）阻塞其他访问
    ssl_ctx = 'adhoc' if args.ssl else None
    app.run(host=host, port=port, threaded=True,
            use_reloader=False, ssl_context=ssl_ctx)


if __name__ == '__main__':
    main()
