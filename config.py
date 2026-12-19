# config.py
import json
from pathlib import Path


class Config:
    HOST = '0.0.0.0'                       # 默认监听地址（所有接口）
    PORT = 5000                             # 默认监听端口
    DEFAULT_LANG = 'zh'                     # 默认界面语言
    MAX_TEXT_PREVIEW_SIZE = 1024 * 1024     # 文本预览上限 1MB
    MAX_UPLOAD_SIZE = 500 * 1024 * 1024     # 上传文件上限 500MB
    SETTINGS_FILE = Path(__file__).resolve().parent / 'server_config.json'  # 持久化配置文件
    # 共享根目录不由配置文件硬编码，由 CLI 动态传入


# 持久化字段白名单（读配置时只取已知键，向前兼容旧格式）
_SETTINGS_KEYS = ('host', 'port', 'default_lang', 'allow_upload', 'max_upload_size_mb', 'last_dirs')


def load_settings() -> dict:
    """读取持久化的服务器配置。文件不存在或损坏时返回空 dict"""
    try:
        data = json.loads(Config.SETTINGS_FILE.read_text(encoding='utf-8'))
        return {k: data[k] for k in _SETTINGS_KEYS if k in data}
    except (OSError, ValueError, TypeError):
        return {}


def save_settings(settings: dict) -> None:
    """合并写入配置（先读后写，保留文件中已有的未知字段）"""
    try:
        if Config.SETTINGS_FILE.exists():
            data = json.loads(Config.SETTINGS_FILE.read_text(encoding='utf-8'))
        else:
            data = {}
    except (OSError, ValueError, TypeError):
        data = {}
    data.update(settings)
    Config.SETTINGS_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding='utf-8'
    )