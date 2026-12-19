#!/usr/bin/env python3
"""gen_devlog.py — 生成每日开发日志模板

用法：
    uv run python scripts/gen_devlog.py              # 生成今日日志
    uv run python scripts/gen_devlog.py --date 2026-08-02  # 指定日期
"""
import argparse
import sys
from datetime import datetime
from pathlib import Path

# Windows 控制台 UTF-8 编码支持
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore


def get_repo_root() -> Path:
    """定位项目根目录（脚本所在目录的父目录）"""
    return Path(__file__).resolve().parent.parent


def create_from_template(template_path: Path, log_path: Path, date_str: str) -> None:
    """从模板创建日志文件，替换日期占位符"""
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()
    content = content.replace("YYYY-MM-DD", date_str)
    with open(log_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def main():
    parser = argparse.ArgumentParser(
        description="生成每日开发日志模板（纯手动维护，不依赖 git）"
    )
    parser.add_argument(
        "--date", type=str, default=None,
        help="目标日期 (YYYY-MM-DD)，默认今天"
    )
    args = parser.parse_args()

    repo_root = get_repo_root()
    devlog_dir = repo_root / "devlog"
    template_path = devlog_dir / "TEMPLATE.md"

    if not devlog_dir.exists():
        print(f"错误：devlog 目录不存在 ({devlog_dir})")
        sys.exit(1)

    if not template_path.exists():
        print(f"错误：TEMPLATE.md 不存在 ({template_path})")
        sys.exit(1)

    if args.date:
        try:
            target_date = datetime.strptime(args.date, "%Y-%m-%d")
        except ValueError:
            print(f"错误：日期格式无效 '{args.date}'，应为 YYYY-MM-DD")
            sys.exit(1)
    else:
        target_date = datetime.now()

    date_str = target_date.strftime("%Y-%m-%d")
    log_path = devlog_dir / f"{date_str}.md"

    if not log_path.exists():
        create_from_template(template_path, log_path, date_str)
        print(f"已创建日志文件：{log_path}")
    else:
        print(f"日志文件已存在：{log_path}")

    print(f"\n日志文件：{log_path}")
    print("请手动填写「今日主题」「今日完成」等章节。")


if __name__ == "__main__":
    main()
