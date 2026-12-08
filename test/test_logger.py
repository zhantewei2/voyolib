import contextlib
import logging
import tempfile
from pathlib import Path

from voyo.utils.logger.logger import init_logger, configure_framework_loggers, LogRule


@contextlib.contextmanager
def temp_logdir():
    """临时日志目录，退出时关闭 handler 释放文件句柄。"""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)
        logging.shutdown()
        logging.getLogger().handlers.clear()


def test_init_logger():
    with temp_logdir() as tmpdir:
        log_dir = tmpdir / "logs"
        init_logger(log_dir=log_dir, max_bytes=1024, backup_count=3)

        root = logging.getLogger()
        assert root.level == logging.INFO
        assert len(root.handlers) == 3

        logger = logging.getLogger("test.logger")
        logger.info("hello info")
        logger.warning("hello warning")

        info_log = log_dir / "info" / "app.log"
        warning_log = log_dir / "warning" / "warning.log"
        assert info_log.exists()
        assert warning_log.exists()

        info_content = info_log.read_text()
        assert "hello info" in info_content
        assert "hello warning" in info_content

        warning_content = warning_log.read_text()
        assert "hello warning" in warning_content
        assert "hello info" not in warning_content

    print("test_init_logger passed")


def test_init_logger_rules():
    with temp_logdir() as tmpdir:
        log_dir = tmpdir / "logs"
        init_logger(log_dir=log_dir)

        model_logger = init_logger(rule=LogRule("voyo.model"))
        assert model_logger is logging.getLogger("voyo.model")

        model_logger.info("model only")
        logging.getLogger("voyo.model.openai").info("model child")
        logging.getLogger("voyo.db.pg").info("global only")

        model_log = log_dir / "info" / "model.log"
        model_warning = log_dir / "warning" / "model.warning.log"
        app_log = log_dir / "info" / "app.log"
        assert model_log.exists()
        assert model_warning.exists()

        model_content = model_log.read_text()
        assert "model only" in model_content
        assert "model child" in model_content
        assert "global only" not in model_content

        app_content = app_log.read_text()
        assert "global only" in app_content
        assert "model only" not in app_content

        # 重复调用不产生重复输出
        init_logger(rule=LogRule("voyo.model"))
        model_logger.info("once")
        assert model_log.read_text().count("once") == 1

    print("test_init_logger_rules passed")


def test_configure_framework_loggers():
    with temp_logdir() as tmpdir:
        init_logger(log_dir=tmpdir / "logs")
        configure_framework_loggers(level=logging.DEBUG)

        for name in ("uvicorn", "uvicorn.access", "uvicorn.error", "fastapi"):
            logger = logging.getLogger(name)
            assert logger.propagate is False
            assert logger.level == logging.DEBUG
            assert len(logger.handlers) == 3

    print("test_configure_framework_loggers passed")


def test_size_rollover():
    from voyo.utils.logger.timed_size_rotating_handler import TimedAndSizeRotatingFileHandler

    with temp_logdir() as tmpdir:
        log_file = tmpdir / "app.log"
        handler = TimedAndSizeRotatingFileHandler(
            filename=log_file,
            when="midnight",
            max_bytes=200,
            backupCount=5,
            encoding="utf-8",
        )
        handler.setFormatter(logging.Formatter("%(message)s"))

        logger = logging.getLogger("test.rollover")
        logger.handlers.clear()
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False

        for i in range(20):
            logger.info("x" * 50)

        handler.close()
        rotated = list(tmpdir.glob("app*.log"))
        assert len(rotated) > 1, f"expected rollover, got {rotated}"

    print("test_size_rollover passed")


if __name__ == "__main__":
    test_init_logger()
    test_init_logger_rules()
    test_configure_framework_loggers()
    test_size_rollover()
    print("\nAll tests passed.")
