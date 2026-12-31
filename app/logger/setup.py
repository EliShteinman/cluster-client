import logging
import sys
from logging.handlers import RotatingFileHandler

from app.config.logging import FileSettings, HandlerSettings, LoggingSettings
from app.consts import FAILURE_LOGGER, TEXT_ENCODING
from app.logger.formatters import build_formatter
from app.logger.quiet import QuietRequestFilter

_installed: list[tuple[logging.Logger, logging.Handler]] = []


def configure_logging(*, settings: LoggingSettings) -> None:
    reset_logging()
    root: logging.Logger = logging.getLogger()
    failures: logging.Logger = logging.getLogger(name=FAILURE_LOGGER)
    root.setLevel(level=settings.level)
    if settings.console.enabled:
        install(logger=root, handler=logging.StreamHandler(stream=sys.stdout), settings=settings.console)
    if settings.file.enabled:
        install(logger=root, handler=file_handler(settings=settings.file), settings=settings.file)
    if settings.failure_file.enabled:
        install(
            logger=failures,
            handler=file_handler(settings=settings.failure_file),
            settings=settings.failure_file,
        )


def reset_logging() -> None:
    for logger, handler in _installed:
        logger.removeHandler(hdlr=handler)
        handler.close()
    _installed.clear()


def file_handler(*, settings: FileSettings) -> logging.Handler:
    settings.path.parent.mkdir(parents=True, exist_ok=True)
    return RotatingFileHandler(
        filename=settings.path,
        maxBytes=settings.max_bytes,
        backupCount=settings.backup_count,
        encoding=TEXT_ENCODING,
    )


def install(*, logger: logging.Logger, handler: logging.Handler, settings: HandlerSettings) -> None:
    handler.setLevel(level=settings.level)
    handler.setFormatter(fmt=build_formatter(log_format=settings.format))
    handler.addFilter(filter=QuietRequestFilter())
    logger.addHandler(hdlr=handler)
    _installed.append((logger, handler))
