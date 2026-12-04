import logging
from dataclasses import dataclass
from pathlib import Path

from .timed_size_rotating_handler import TimedAndSizeRotatingFileHandler

DEFAULT_LOG_DIR = Path.cwd() / "logs"
DEFAULT_MAX_BYTES = 10 * 1024 * 1024  # 10MB
DEFAULT_BACKUP_COUNT = 30
DEFAULT_WARNING_BACKUP_COUNT = 60
DEFAULT_INTERVAL = "midnight"
DEFAULT_LEVEL = logging.INFO

_formatter = logging.Formatter(
    "[%(asctime)s] [%(levelname)s] [%(filename)s:%(lineno)d] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


@dataclass(frozen=True)
class _Conf:
    """root 与独立规则共用的输出目录与 rotate 规则。"""
    log_dir: Path = DEFAULT_LOG_DIR
    max_bytes: int = DEFAULT_MAX_BYTES
    backup_count: int = DEFAULT_BACKUP_COUNT
    warning_backup_count: int = DEFAULT_WARNING_BACKUP_COUNT
    interval: str = DEFAULT_INTERVAL


_conf = _Conf()


@dataclass
class LogRule:
    """独立日志规则：name 前缀的日志写入自己的文件，与全局 app.log 分流。"""
    name: str                       # logger 名前缀，如 "voyo.model"
    filename: str = ""              # info 文件名，缺省取 name 末段
    warning_filename: str = ""      # warning 文件名，缺省 <stem>.warning.log
    level: int = DEFAULT_LEVEL
    console: bool = False
    propagate: bool = False         # False: 不再写入全局 app.log

    def __post_init__(self) -> None:
        stem = self.name.rsplit(".", 1)[-1]
        self.filename = self.filename or f"{stem}.log"
        self.warning_filename = self.warning_filename or f"{stem}.warning.log"


def _file_handler(path: Path, backup_count: int, level: int, conf: _Conf) -> logging.Handler:
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = TimedAndSizeRotatingFileHandler(
        filename=path,
        when=conf.interval,
        backupCount=backup_count,
        max_bytes=conf.max_bytes,
        encoding="utf-8",
    )
    handler.setLevel(level)
    return handler


def _build_handlers(conf: _Conf, info_name: str, warning_name: str, *,
                    console: bool) -> list[logging.Handler]:
    """构建 console + info 文件 + warning 文件三件套 handler。"""
    handlers: list[logging.Handler] = [logging.StreamHandler()] if console else []
    handlers.append(_file_handler(conf.log_dir / "info" / info_name,
                                 conf.backup_count, logging.INFO, conf))
    handlers.append(_file_handler(conf.log_dir / "warning" / warning_name,
                                 conf.warning_backup_count, logging.WARNING, conf))
    for handler in handlers:
        handler.setFormatter(_formatter)
    return handlers


def _attach(logger: logging.Logger, handlers, level: int, propagate: bool, *,
            close_old: bool = False) -> None:
    """挂载 handler 并设 level/propagate；close_old 释放旧 handler 的文件句柄。"""
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)
        if close_old:
            handler.close()
    for handler in handlers:
        logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = propagate


def configure_framework_loggers(level: int = DEFAULT_LEVEL) -> None:
    root = logging.getLogger()
    for name in ("uvicorn", "uvicorn.access", "uvicorn.error", "fastapi"):
        _attach(logging.getLogger(name), root.handlers, level, propagate=False)


def init_logger(
    log_dir: Path | str = DEFAULT_LOG_DIR,
    max_bytes: int = DEFAULT_MAX_BYTES,
    backup_count: int = DEFAULT_BACKUP_COUNT,
    warning_backup_count: int = DEFAULT_WARNING_BACKUP_COUNT,
    interval: str = DEFAULT_INTERVAL,
    level: int = DEFAULT_LEVEL,
    rule: LogRule | None = None,
) -> logging.Logger | None:
    """rule 为 None: 初始化全局 root 日志；否则按规则创建独立 logger 并返回。

    独立 logger 复用全局的 log_dir 与 rotate 规则，需在全局初始化之后调用。
    """
    global _conf
    if rule is not None:
        logger = logging.getLogger(rule.name)
        _attach(
            logger,
            _build_handlers(_conf, rule.filename, rule.warning_filename, console=rule.console),
            rule.level,
            rule.propagate,
            close_old=True,
        )
        return logger

    _conf = _Conf(Path(log_dir), max_bytes, backup_count, warning_backup_count, interval)
    logging.basicConfig(
        level=level,
        handlers=_build_handlers(_conf, "app.log", "warning.log", console=True),
        force=True,
    )
    configure_framework_loggers(level)
    return None
