# app/__init__.py
"""Flask 应用工厂模块"""
import logging
from flask import Flask
from config import Config


def _configure_app(app: Flask, share_roots, allow_upload: bool,
                   host: str | None, port: int | None, use_ssl: bool,
                   default_lang: str):
    """
    配置 Flask 应用实例

    设置共享目录、上传开关、监听参数、语言等配置项。
    兼容旧接口：share_roots 为字符串时自动转换为 {'': path}。
    """
    # 共享目录配置（兼容旧接口的单路径字符串）
    if isinstance(share_roots, str):
        app.config['SHARE_ROOT_PATH'] = share_roots
        app.config['SHARE_ROOTS'] = {'': share_roots}
    else:
        app.config['SHARE_ROOTS'] = share_roots
        # 取第一个作为默认 SHARE_ROOT_PATH（向后兼容大多数路由）
        app.config['SHARE_ROOT_PATH'] = list(share_roots.values())[0] if share_roots else ''

    # 上传播件
    app.config['ALLOW_UPLOAD'] = allow_upload
    if allow_upload:
        app.config['MAX_CONTENT_LENGTH'] = Config.MAX_UPLOAD_SIZE

    # 监听参数（供 /api/server-info 等路由使用）
    app.config['HOST'] = host or Config.HOST
    app.config['PORT'] = port or Config.PORT
    app.config['PROTO'] = 'https' if use_ssl else 'http'
    app.config['SETTINGS_FILE'] = Config.SETTINGS_FILE
    app.config['DEFAULT_LANG'] = default_lang


def _setup_logging(app: Flask):
    """配置应用日志：Info 级别输出到控制台"""
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(
        '[%(levelname)s] %(name)s: %(message)s'
    ))
    app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)
    app.logger.propagate = False  # 避免日志重复输出

    # 配置根 logger 供各模块使用
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if not root.handlers:
        root.addHandler(logging.StreamHandler())


def create_app(share_roots, allow_upload: bool = False,
               host: str | None = None, port: int | None = None, use_ssl: bool = False,
               default_lang: str = 'zh'):
    """
    应用工厂：接收共享根目录映射，配置 Flask 实例并注册路由

    share_roots: dict {虚拟挂载名: 实际路径} 或单一路径字符串（兼容旧接口）
    host/port: 服务器监听配置（可选，用于 /api/server-info 等路由）
    default_lang: 默认界面语言（zh/en/ja）
    """
    app = Flask(__name__)
    app.config.from_object(Config)

    # 应用配置
    _configure_app(app, share_roots, allow_upload, host, port, use_ssl, default_lang)

    # 日志系统
    _setup_logging(app)

    # 注册路由（延迟导入避免循环依赖）
    from app import routes
    routes.init_app(app)

    return app
