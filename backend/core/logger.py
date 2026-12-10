from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

_SECRET_PATTERNS = [
    re.compile(r"(BOT_TOKEN\s*=\s*)(\S+)", re.IGNORECASE),
    re.compile(r"(MYSQL_PASSWORD\s*=\s*)(\S+)", re.IGNORECASE),
    re.compile(r"(mysql\+\w+://[^:]+:)([^@]+)(@)", re.IGNORECASE),
    re.compile(r"(Authorization:\s*Bot\s+)(\S+)", re.IGNORECASE),
]


class SecretRedactingFilter(logging.Filter):


    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            msg = record.msg
            for pattern in _SECRET_PATTERNS:
                if pattern.groups == 3:
                    msg = pattern.sub(r"\1***\3", msg)
                else:
                    msg = pattern.sub(r"\1***", msg)
            record.msg = msg
        return True


def setup_logging(level: str = "INFO", log_dir: str | Path = "logs") -> logging.Logger:

    numeric_level = getattr(logging, level.upper(), logging.INFO)
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    redact_filter = SecretRedactingFilter()

    console_handler = logging.StreamHandler()
    console_handler.setLevel(numeric_level)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(redact_filter)

    file_handler = RotatingFileHandler(
        filename=log_path / "bot.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setLevel(numeric_level)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(redact_filter)

    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)
    root_logger.handlers.clear()
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)


    logging.getLogger("disnake.gateway").setLevel(logging.WARNING)
    logging.getLogger("disnake.http").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("googleapiclient.discovery").setLevel(logging.WARNING)

    return logging.getLogger("tournament_bot")
