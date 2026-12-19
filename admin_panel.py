#!/usr/bin/env python3
"""admin_panel.py — LAN File Server 桌面管理后台（启动器）

定位：纯 GUI 启动器 + 日志查看器，与服务器逻辑完全解耦。
- 不导入 Flask / app 包，不持有服务器实例
- 启动时以子进程方式调用 run.py，停止时结束该子进程
- 端口、目录、开关全部通过 run.py 的命令行参数传递
"""

import os
import re
import sys
import socket
import subprocess
import threading
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

PROJECT_ROOT = Path(__file__).resolve().parent
RUN_SCRIPT = PROJECT_ROOT / 'run.py'
APP_VERSION = '0.3.0'

# ---------- 主题色板（Catppuccin Mocha 改编）----------
COLORS = {
    "bg":           "#1e1e2e",
    "bg_surface":   "#28283a",
    "bg_card":      "#313244",
    "bg_hover":     "#45475a",
    "bg_input":     "#1e1e2e",
    "border":       "#45475a",
    "text":         "#cdd6f4",
    "text_sub":     "#a6adc8",
    "text_muted":   "#6c7086",
    "accent":       "#89b4fa",
    "accent_hover": "#b4d0fb",
    "green":        "#a6e3a1",
    "red":          "#f38ba8",
    "yellow":       "#f9e2af",
    "orange":       "#fab387",
    "blue":         "#89b4fa",
    "purple":       "#cba6f7",
}

# Werkzeug / 终端输出可能带 ANSI 颜色码，转发到 GUI 前清除
_ANSI_ESCAPE_RE = re.compile(r'\x1b\[[0-9;]*m')


def get_local_ips():
    """获取本机非回环 IPv4（本地实现，不依赖 app 包）"""
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            ip = str(info[4][0])
            if ':' not in ip and not ip.startswith('127.'):
                ips.add(ip)
    except Exception:
        pass
    return sorted(ips) or ['127.0.0.1']


# ---------- 服务器子进程 ----------
class ServerProcess:
    """
    run.py 子进程封装

    管理面板不参与任何服务器逻辑：只拼命令行、收集输出、终止进程。
    """

    def __init__(self, on_log, on_exit):
        self._on_log = on_log          # 回调：一行日志
        self._on_exit = on_exit        # 回调：退出码
        self._proc = None
        self._reader = None
        self.started_at = None
        self.command = []

    @staticmethod
    def python_executable() -> str:
        """优先使用项目虚拟环境里的解释器，保证依赖齐全"""
        candidates = [
            PROJECT_ROOT / '.venv' / 'Scripts' / 'python.exe',
            PROJECT_ROOT / '.venv' / 'bin' / 'python',
        ]
        for c in candidates:
            if c.is_file():
                return str(c)
        return sys.executable

    def build_command(self, dirs, port, host, ssl, upload, qr, open_browser) -> list[str]:
        """把界面选项翻译成 run.py 的命令行参数"""
        cmd = [
            self.python_executable(), '-u', str(RUN_SCRIPT),
            '--port', str(port), '--host', host, '--no-confirm',
        ]
        for d in dirs:
            cmd += ['-d', d]
        if ssl:
            cmd.append('--ssl')
        if upload:
            cmd.append('--allow-upload')
        cmd.append('--qr' if qr else '--no-qr')
        if open_browser:
            cmd.append('--open')
        return cmd

    def start(self, dirs, port, host, ssl, upload, qr, open_browser) -> bool:
        if self.is_running():
            return False

        self.command = self.build_command(dirs, port, host, ssl, upload, qr, open_browser)
        env = dict(os.environ)
        # 管道模式下强制 UTF-8，避免 Windows 默认 cp936 输出中文乱码
        env['PYTHONUTF8'] = '1'
        env['PYTHONIOENCODING'] = 'utf-8'

        self._proc = subprocess.Popen(
            self.command,
            cwd=str(PROJECT_ROOT),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding='utf-8',
            errors='replace',
            bufsize=1,
            env=env,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        self.started_at = datetime.now()
        self._reader = threading.Thread(target=self._pump, daemon=True)
        self._reader.start()
        return True

    def _pump(self):
        """持续读取子进程输出，进程结束后上报退出码"""
        proc = self._proc
        if proc is None or proc.stdout is None:
            return
        try:
            for line in proc.stdout:
                self._on_log(_ANSI_ESCAPE_RE.sub('', line.rstrip()))
        except Exception:
            pass
        code = proc.wait()
        self._on_exit(code)

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def stop(self, timeout: float = 5.0) -> None:
        """
        结束服务器进程

        uv 创建的 .venv\\Scripts\\python.exe 是重定向器，真正的解释器是它的子进程；
        只终止重定向器会留下仍在监听的孤儿进程，因此 Windows 上按进程树结束。
        """
        proc = self._proc
        self._proc = None
        if proc is None or proc.poll() is not None:
            return

        if os.name == 'nt':
            subprocess.run(
                ['taskkill', '/PID', str(proc.pid), '/T', '/F'],
                capture_output=True,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
        else:
            proc.terminate()

        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                pass


# ---------- GUI 组件 ----------
class ScrollableLog(tk.Frame):
    """可滚动的日志区域"""
    def __init__(self, parent, **kw):
        super().__init__(parent, bg=COLORS["bg_card"], **kw)
        self.text = tk.Text(
            self, wrap=tk.WORD, bg=COLORS["bg_input"], fg=COLORS["text"],
            insertbackground=COLORS["text"], relief=tk.FLAT,
            font=("Cascadia Code", 10), padx=12, pady=8,
            state=tk.DISABLED, borderwidth=0
        )
        scrollbar = ttk.Scrollbar(self, orient=tk.VERTICAL, command=self.text.yview)
        self.text.configure(yscrollcommand=scrollbar.set)
        self.text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def log(self, msg, tag=None):
        self.text.configure(state=tk.NORMAL)
        if tag:
            self.text.insert(tk.END, msg + "\n", tag)
        else:
            self.text.insert(tk.END, msg + "\n")
        self.text.see(tk.END)
        self.text.configure(state=tk.DISABLED)


class ToggleSwitch(tk.Canvas):
    """自定义开关组件（替代 Checkbutton，更现代）"""
    def __init__(self, parent, command=None, default=False, **kw):
        w = kw.pop('width', 44)
        h = kw.pop('height', 24)
        bg = kw.pop('bg', COLORS["bg_card"])
        super().__init__(parent, width=w, height=h, bg=bg, highlightthickness=0, **kw)
        self.command = command
        self.state = default
        self.bind("<Button-1>", self._toggle)
        self._draw()

    def _draw(self):
        self.delete("all")
        w, h = 44, 24
        if self.state:
            self.create_rounded_rect(0, 0, w, h, 12, fill=COLORS["green"])
            self.create_oval(w - 20, 2, w - 4, h - 2, fill="#ffffff", outline="")
        else:
            self.create_rounded_rect(0, 0, w, h, 12, fill=COLORS["border"])
            self.create_oval(4, 2, 20, h - 2, fill=COLORS["text_sub"], outline="")

    def create_rounded_rect(self, x1, y1, x2, y2, r, **kw):
        """画圆角矩形"""
        self.create_arc(x1, y1, x1 + 2 * r, y1 + 2 * r, start=90, extent=90, style=tk.PIESLICE, outline="", **kw)
        self.create_arc(x2 - 2 * r, y1, x2, y1 + 2 * r, start=0, extent=90, style=tk.PIESLICE, outline="", **kw)
        self.create_arc(x1, y2 - 2 * r, x1 + 2 * r, y2, start=180, extent=90, style=tk.PIESLICE, outline="", **kw)
        self.create_arc(x2 - 2 * r, y2 - 2 * r, x2, y2, start=270, extent=90, style=tk.PIESLICE, outline="", **kw)
        self.create_rectangle(x1 + r, y1, x2 - r, y2, outline="", **kw)
        self.create_rectangle(x1, y1 + r, x2, y2 - r, outline="", **kw)

    def _toggle(self, event=None):
        self.state = not self.state
        self._draw()
        if self.command:
            self.command(self.state)

    def get(self):
        return self.state

    def set(self, val):
        self.state = bool(val)
        self._draw()


class Card(tk.Frame):
    """卡片容器"""
    def __init__(self, parent, title="", **kw):
        super().__init__(parent, bg=COLORS["bg_card"], **kw)
        self.configure(highlightbackground=COLORS["border"], highlightthickness=1)
        # 圆角效果通过 pad 模拟
        inner = tk.Frame(self, bg=COLORS["bg_card"])
        inner.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)
        if title:
            header = tk.Frame(inner, bg=COLORS["bg_card"])
            header.pack(fill=tk.X, padx=16, pady=(12, 0))
            tk.Label(header, text=title, font=("Segoe UI", 12, "bold"),
                    fg=COLORS["text"], bg=COLORS["bg_card"]).pack(side=tk.LEFT)
            tk.Frame(inner, bg=COLORS["border"], height=1).pack(fill=tk.X, padx=16, pady=(8, 0))
        self.inner = inner


class StatusDot(tk.Canvas):
    """状态指示灯"""
    def __init__(self, parent, size=10, **kw):
        super().__init__(parent, width=size, height=size, bg=COLORS["bg"], highlightthickness=0, **kw)
        self.size = size
        self._color = COLORS["red"]
        self._draw()

    def _draw(self):
        self.delete("all")
        self.create_oval(1, 1, self.size - 1, self.size - 1, fill=self._color, outline="")

    def set(self, color):
        self._color = color
        self._draw()


# ---------- 主窗口 ----------
class AdminPanel(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("LAN File Server · 启动器")
        self.geometry("920x700")
        self.minsize(780, 520)
        self.configure(bg=COLORS["bg"])

        # 设置 ttk 主题色
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TButton", font=("Segoe UI", 10), borderwidth=0, relief=tk.FLAT)
        style.configure("TLabel", background=COLORS["bg_card"], foreground=COLORS["text"])
        style.configure("TFrame", background=COLORS["bg_card"])

        # 服务器子进程（唯一与 run.py 的耦合点：命令行参数）
        self.server = ServerProcess(self._log_async, self._on_server_exit)
        self.last_port = 5000

        # 状态变量
        self.port_var = tk.IntVar(value=5000)
        self.host_var = tk.StringVar(value="0.0.0.0")
        self.qr_var = True
        self.open_browser_var = False

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._update_status_loop()

    # ---------- UI 构建 ----------
    def _build_ui(self):
        # 标题栏
        titlebar = tk.Frame(self, bg=COLORS["bg_surface"], height=52)
        titlebar.pack(fill=tk.X)
        titlebar.pack_propagate(False)
        tk.Label(titlebar, text="📁  LAN File Server", font=("Segoe UI", 16, "bold"),
                fg=COLORS["text"], bg=COLORS["bg_surface"]).pack(side=tk.LEFT, padx=20, pady=10)
        self.status_dot = StatusDot(titlebar, size=12)
        self.status_dot.pack(side=tk.LEFT, padx=(0, 8))
        self.status_label = tk.Label(titlebar, text="已停止", font=("Segoe UI", 11),
                                      fg=COLORS["text_sub"], bg=COLORS["bg_surface"])
        self.status_label.pack(side=tk.LEFT)
        tk.Label(titlebar, text=f"v{APP_VERSION} · 启动器", font=("Segoe UI", 9),
                fg=COLORS["text_muted"], bg=COLORS["bg_surface"]).pack(side=tk.RIGHT, padx=20)

        # 主布局：左侧控制面板 + 右侧信息
        main = tk.Frame(self, bg=COLORS["bg"])
        main.pack(fill=tk.BOTH, expand=True, padx=12, pady=(8, 0))

        left = tk.Frame(main, bg=COLORS["bg"], width=340)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 8))
        left.pack_propagate(False)

        right = tk.Frame(main, bg=COLORS["bg"])
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # ---- 左侧面板 ----
        # 服务器控制卡片
        ctrl_card = Card(left, title="🎮 服务器控制")
        ctrl_card.pack(fill=tk.X, pady=(0, 8))

        ctrl_btns = tk.Frame(ctrl_card.inner, bg=COLORS["bg_card"])
        ctrl_btns.pack(fill=tk.X, padx=16, pady=12)

        self.btn_start = self._make_btn(ctrl_btns, "▶  启动服务器", COLORS["green"], self._start_server)
        self.btn_start.pack(fill=tk.X, pady=(0, 6))

        self.btn_stop = self._make_btn(ctrl_btns, "⏹  停止服务器", COLORS["red"], self._stop_server)
        self.btn_stop.pack(fill=tk.X, pady=(0, 6))
        self.btn_stop.configure(state=tk.DISABLED)

        self.btn_restart = self._make_btn(ctrl_btns, "🔄  重启服务器", COLORS["orange"], self._restart_server)
        self.btn_restart.pack(fill=tk.X)
        self.btn_restart.configure(state=tk.DISABLED)

        # 共享目录卡片
        dir_card = Card(left, title="📂 共享目录")
        dir_card.pack(fill=tk.X, pady=(0, 8))

        dir_frame = tk.Frame(dir_card.inner, bg=COLORS["bg_card"])
        dir_frame.pack(fill=tk.X, padx=16, pady=12)

        self.dir_listbox = tk.Listbox(dir_frame, bg=COLORS["bg_input"], fg=COLORS["text"],
                                       selectbackground=COLORS["accent"], selectforeground=COLORS["bg"],
                                       relief=tk.FLAT, height=3, font=("Segoe UI", 10),
                                       borderwidth=0, highlightthickness=0)
        self.dir_listbox.pack(fill=tk.X)

        dir_btns = tk.Frame(dir_frame, bg=COLORS["bg_card"])
        dir_btns.pack(fill=tk.X, pady=(8, 0))
        self._make_small_btn(dir_btns, "＋ 添加", COLORS["blue"], self._add_dir).pack(side=tk.LEFT, padx=(0, 4))
        self._make_small_btn(dir_btns, "✕ 移除", COLORS["red"], self._remove_dir).pack(side=tk.LEFT)

        # 功能开关卡片
        feat_card = Card(left, title="⚙️  功能开关")
        feat_card.pack(fill=tk.X, pady=(0, 8))

        feat_frame = tk.Frame(feat_card.inner, bg=COLORS["bg_card"])
        feat_frame.pack(fill=tk.X, padx=16, pady=12)

        self.toggles = {}
        toggles_def = [
            ("ssl",    "🔒 HTTPS 加密",      False,             COLORS["purple"]),
            ("upload", "📤 文件上传",         False,             COLORS["blue"]),
            ("qr",     "📱 终端二维码",       True,              COLORS["yellow"]),
            ("open",   "🌐 自动打开浏览器",   False,             COLORS["green"]),
        ]
        for key, label, default, color in toggles_def:
            row = tk.Frame(feat_frame, bg=COLORS["bg_card"])
            row.pack(fill=tk.X, pady=4)
            icn = tk.Label(row, text=label, font=("Segoe UI", 10),
                          fg=COLORS["text_sub"], bg=COLORS["bg_card"], anchor=tk.W)
            icn.pack(side=tk.LEFT)
            ts = ToggleSwitch(row, default=default, bg=COLORS["bg_card"])
            ts.pack(side=tk.RIGHT)
            self.toggles[key] = ts

        # 端口设置
        port_row = tk.Frame(feat_frame, bg=COLORS["bg_card"])
        port_row.pack(fill=tk.X, pady=(8, 0))
        tk.Label(port_row, text="🔌 端口", font=("Segoe UI", 10),
                fg=COLORS["text_sub"], bg=COLORS["bg_card"]).pack(side=tk.LEFT)
        port_entry = tk.Entry(port_row, textvariable=self.port_var, bg=COLORS["bg_input"],
                              fg=COLORS["text"], insertbackground=COLORS["text"],
                              relief=tk.FLAT, font=("Segoe UI", 11), width=8,
                              borderwidth=0, highlightthickness=1, highlightbackground=COLORS["border"])
        port_entry.pack(side=tk.RIGHT)

        # ---- 右侧面板 ----
        # 状态信息卡片
        info_card = Card(right, title="📊 服务器状态")
        info_card.pack(fill=tk.X, pady=(0, 8))

        self.info_frame = tk.Frame(info_card.inner, bg=COLORS["bg_card"])
        self.info_frame.pack(fill=tk.X, padx=16, pady=12)

        self.info_labels = {}
        info_items = [
            ("ip",      "🌐 访问地址",  "—"),
            ("port",    "🔌 监听端口",  "—"),
            ("dirs",    "📂 共享目录",  "—"),
            ("uptime",  "⏱️  运行时间",  "—"),
        ]
        for key, label, default in info_items:
            row = tk.Frame(self.info_frame, bg=COLORS["bg_card"])
            row.pack(fill=tk.X, pady=3)
            tk.Label(row, text=label, font=("Segoe UI", 10),
                    fg=COLORS["text_muted"], bg=COLORS["bg_card"], width=14, anchor=tk.W).pack(side=tk.LEFT)
            val = tk.Label(row, text=default, font=("Segoe UI", 10, "bold"),
                          fg=COLORS["text"], bg=COLORS["bg_card"], anchor=tk.W)
            val.pack(side=tk.LEFT)
            self.info_labels[key] = val

        # 日志卡片
        log_card = Card(right, title="📋 运行日志")
        log_card.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        log_frame = tk.Frame(log_card.inner, bg=COLORS["bg_card"])
        log_frame.pack(fill=tk.BOTH, expand=True, padx=16, pady=12)

        self.log_area = ScrollableLog(log_frame)
        self.log_area.pack(fill=tk.BOTH, expand=True)
        self.log_area.text.tag_config("error", foreground=COLORS["red"])
        self.log_area.text.tag_config("success", foreground=COLORS["green"])
        self.log_area.text.tag_config("warn", foreground=COLORS["yellow"])

        # 底部按钮
        bottom = tk.Frame(log_card.inner, bg=COLORS["bg_card"])
        bottom.pack(fill=tk.X, padx=16, pady=(4, 12))
        self._make_small_btn(bottom, "🗑 清空日志", COLORS["text_muted"], lambda: self._clear_log()).pack(side=tk.RIGHT)

    # ---------- 控件工厂 ----------
    def _make_btn(self, parent, text, color, command):
        btn = tk.Button(parent, text=text, command=command,
                       bg=color, fg="#ffffff", activebackground=color,
                       font=("Segoe UI", 11, "bold"), relief=tk.FLAT,
                       cursor="hand2", padx=14, pady=8, borderwidth=0)
        btn.bind("<Enter>", lambda e: btn.configure(bg=self._lighten(color)))
        btn.bind("<Leave>", lambda e: btn.configure(bg=color))
        return btn

    def _make_small_btn(self, parent, text, color, command):
        btn = tk.Button(parent, text=text, command=command,
                       bg=COLORS["bg_hover"], fg=color, activebackground=COLORS["border"],
                       font=("Segoe UI", 9), relief=tk.FLAT,
                       cursor="hand2", padx=10, pady=4, borderwidth=0)
        return btn

    def _lighten(self, hex_color):
        """颜色变亮 15%"""
        hex_color = hex_color.lstrip('#')
        r, g, b = int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16)
        r = min(255, r + 35); g = min(255, g + 35); b = min(255, b + 35)
        return f'#{r:02x}{g:02x}{b:02x}'

    # ---------- 日志 ----------
    def _log(self, msg, tag=None):
        self.log_area.log(msg, tag)

    def _log_async(self, msg, tag=None):
        """子进程读取线程 → 主线程"""
        self.after(0, lambda: self._log(msg, tag))

    def _clear_log(self):
        self.log_area.text.configure(state=tk.NORMAL)
        self.log_area.text.delete("1.0", tk.END)
        self.log_area.text.configure(state=tk.DISABLED)

    # ---------- 服务器操作（全部通过 run.py 子进程）----------
    def _start_server(self):
        dirs = list(self.dir_listbox.get(0, tk.END))
        if not dirs:
            messagebox.showwarning("未选择目录", "请先添加至少一个共享目录。")
            return

        for d in dirs:
            if not os.path.isdir(d):
                messagebox.showerror("目录不存在", f"共享目录不存在:\n{d}")
                return

        if self.server.is_running():
            messagebox.showinfo("已在运行", "服务器正在运行中。请先停止再重新启动。")
            return

        try:
            port = int(self.port_var.get())
        except (tk.TclError, ValueError):
            messagebox.showerror("端口无效", "端口必须是 1-65535 之间的整数。")
            return
        if not (1 <= port <= 65535):
            messagebox.showerror("端口无效", "端口必须是 1-65535 之间的整数。")
            return

        host = self.host_var.get() or '0.0.0.0'
        self.last_port = port

        self._log(f"[{datetime.now().strftime('%H:%M:%S')}] ⏳ 正在启动 run.py 子进程...")
        self._set_server_state("starting")

        try:
            started = self.server.start(
                dirs=dirs, port=port, host=host,
                ssl=self.toggles["ssl"].get(),
                upload=self.toggles["upload"].get(),
                qr=self.toggles["qr"].get(),
                open_browser=self.toggles["open"].get(),
            )
        except Exception as e:
            self._log(f"❌ 启动失败: {e}", "error")
            self._set_server_state("stopped")
            return

        if not started:
            self._log("❌ 子进程启动失败（可能已在运行）", "error")
            self._set_server_state("stopped")
            return

        self._log("$ " + " ".join(self.server.command))
        self._set_server_state("running")

    def _stop_server(self):
        if not self.server.is_running():
            self._set_server_state("stopped")
            return
        self._log(f"[{datetime.now().strftime('%H:%M:%S')}] ⏹ 正在停止服务器...")
        self.server.stop()
        self._set_server_state("stopped")
        self._log(f"[{datetime.now().strftime('%H:%M:%S')}] 服务器已停止", "warn")

    def _restart_server(self):
        self._stop_server()
        self.after(400, self._start_server)

    def _on_server_exit(self, code):
        """子进程退出（读取线程回调，切回主线程）"""
        def handle():
            self._log(f"[{datetime.now().strftime('%H:%M:%S')}] 子进程已退出（code={code}）",
                      "warn" if code == 0 else "error")
            self._set_server_state("stopped")
        self.after(0, handle)

    def _on_close(self):
        if self.server.is_running():
            if not messagebox.askyesno("退出", "服务器正在运行，退出将停止服务。确定退出吗？"):
                return
            self.server.stop()
        self.destroy()

    def _set_server_state(self, state):
        """更新 UI 状态"""
        if state == "running":
            self.status_dot.set(COLORS["green"])
            self.status_label.configure(text="运行中", fg=COLORS["green"])
            self.btn_start.configure(state=tk.DISABLED)
            self.btn_stop.configure(state=tk.NORMAL)
            self.btn_restart.configure(state=tk.NORMAL)
        elif state == "starting":
            self.status_dot.set(COLORS["yellow"])
            self.status_label.configure(text="启动中...", fg=COLORS["yellow"])
            self.btn_start.configure(state=tk.DISABLED)
        else:
            self.status_dot.set(COLORS["red"])
            self.status_label.configure(text="已停止", fg=COLORS["red"])
            self.btn_start.configure(state=tk.NORMAL)
            self.btn_stop.configure(state=tk.DISABLED)
            self.btn_restart.configure(state=tk.DISABLED)

    def _add_dir(self):
        path = filedialog.askdirectory(title="选择共享目录")
        if path:
            self.dir_listbox.insert(tk.END, path)

    def _remove_dir(self):
        sel = self.dir_listbox.curselection()
        if sel:
            self.dir_listbox.delete(sel[0])

    # ---------- 状态更新循环 ----------
    def _update_status_loop(self):
        """每秒刷新状态面板（状态以子进程是否存活为准）"""
        running = self.server.is_running()
        if running and self.server.started_at:
            elapsed = datetime.now() - self.server.started_at
            hours, rem = divmod(int(elapsed.total_seconds()), 3600)
            mins, secs = divmod(rem, 60)
            self.info_labels["uptime"].configure(text=f"{hours:02d}:{mins:02d}:{secs:02d}")
            self.info_labels["port"].configure(text=str(self.last_port))
            proto = "https" if self.toggles["ssl"].get() else "http"
            ip_str = ", ".join(f"{proto}://{ip}:{self.last_port}" for ip in get_local_ips()[:3])
            self.info_labels["ip"].configure(text=ip_str or "—")
            dirs = list(self.dir_listbox.get(0, tk.END))
            self.info_labels["dirs"].configure(text=f"{len(dirs)} 个目录" if dirs else "—")
            if self.status_label.cget("text") != "运行中":
                self._set_server_state("running")
        else:
            self.info_labels["uptime"].configure(text="—")
            self.info_labels["port"].configure(text="—")
            self.info_labels["ip"].configure(text="—")
            self.info_labels["dirs"].configure(text="—")
            if self.status_label.cget("text") != "已停止":
                self._set_server_state("stopped")
        self.after(1000, self._update_status_loop)


def main():
    app = AdminPanel()
    app.mainloop()


if __name__ == '__main__':
    main()
