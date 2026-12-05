import logging

class _Ansi:
    RESET = "\033[0m"
    YELLOW = "\033[33m"
    GREEN = "\033[32m"
    RED = "\033[31m"
    GRAY = "\033[90m"


class ColorLevelFormatter(logging.Formatter):
    LEVEL_COLORS = {
        logging.DEBUG: _Ansi.GRAY,
        logging.INFO: _Ansi.GREEN,
        logging.WARNING: _Ansi.YELLOW,
        logging.ERROR: _Ansi.RED,
        logging.CRITICAL: _Ansi.RED,
    }
    def format(self, record: logging.LogRecord) -> str:
        original_level_name = record.levelname

        try:
            color = self.LEVEL_COLORS.get(record.levelno, _Ansi.RESET)
            record.levelname = (
                f"{color}{original_level_name}{_Ansi.RESET}"
            )
            return super().format(record)
        finally:
            record.levelname = original_level_name

def configure_logging():
    handler = logging.StreamHandler()
    handler.setFormatter(
        ColorLevelFormatter(
            "%(asctime)s | %(levelname)-17s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    logging.basicConfig(
        level = logging.INFO,
        handlers=[handler]
    )