import os
import logging
import sys
from datetime import datetime
from enum import Enum
from typing import Optional

class LogLevel(Enum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"

class LoggerType(Enum):
    CONSOLE = "console"
    FILE = "file"
    BOTH = "both"
    NONE = "none"

class FacebookLogger:
    def __init__(self, logger_type: str = "console", log_level: str = "INFO", log_file: Optional[str] = None):
        self.logger_type = LoggerType(logger_type.lower())
        self.log_level = LogLevel(log_level.upper())
        self.log_file = log_file or f"facebook_delete_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
        self.logger = None
        self._setup_logger()

    def _setup_logger(self):
        """Setup logger with specified configuration"""
        self.logger = logging.getLogger("facebook_delete")
        self.logger.setLevel(getattr(logging, self.log_level.value))

        # Remove existing handlers to avoid duplicates
        for handler in self.logger.handlers[:]:
            self.logger.removeHandler(handler)

        formatter = logging.Formatter(
            '%(asctime)s | %(levelname)-8s | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )

        # Console handler
        if self.logger_type in [LoggerType.CONSOLE, LoggerType.BOTH]:
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setFormatter(formatter)
            self.logger.addHandler(console_handler)

        # File handler
        if self.logger_type in [LoggerType.FILE, LoggerType.BOTH]:
            file_handler = logging.FileHandler(self.log_file, encoding='utf-8')
            file_handler.setFormatter(formatter)
            self.logger.addHandler(file_handler)

    def _get_caller_info(self) -> str:
        """Get caller function information for better context"""
        import inspect
        frame = inspect.currentframe()
        try:
            # Go up the call stack to find the actual caller
            caller_frame = frame.f_back.f_back
            if caller_frame:
                func_name = caller_frame.f_code.co_name
                line_no = caller_frame.f_lineno
                filename = caller_frame.f_code.co_filename
                # Get just the filename, not the full path
                short_filename = os.path.basename(filename)
                return f"[{short_filename}:{func_name}:{line_no}]"
        except:
            pass
        finally:
            del frame
        return ""

    def debug(self, message: str, show_caller: bool = False):
        """Log debug message"""
        if show_caller:
            caller = self._get_caller_info()
            message = f"{caller} {message}"
        self.logger.debug(message)

    def info(self, message: str, show_caller: bool = False):
        """Log info message"""
        if show_caller:
            caller = self._get_caller_info()
            message = f"{caller} {message}"
        self.logger.info(message)

    def warning(self, message: str, show_caller: bool = False):
        """Log warning message"""
        if show_caller:
            caller = self._get_caller_info()
            message = f"{caller} {message}"
        self.logger.warning(message)

    def error(self, message: str, show_caller: bool = False):
        """Log error message"""
        if show_caller:
            caller = self._get_caller_info()
            message = f"{caller} {message}"
        self.logger.error(message)

    def critical(self, message: str, show_caller: bool = False):
        """Log critical message"""
        if show_caller:
            caller = self._get_caller_info()
            message = f"{caller} {message}"
        self.logger.critical(message)

    # Convenience methods for specific use cases
    def api_request(self, url: str, params: dict = None):
        """Log API request information"""
        self.debug(f"API Request: {url} with params: {params}", show_caller=True)

    def api_response(self, status_code: int, response_size: int = None):
        """Log API response information"""
        msg = f"API Response: HTTP {status_code}"
        if response_size:
            msg += f" ({response_size} bytes)"
        self.debug(msg, show_caller=True)

    def post_found(self, post_id: str, created_time: str, message_preview: str = ""):
        """Log when a post is found during scanning"""
        preview = (message_preview or "").replace("\n", " ")[:50]
        self.debug(f"Post found: {post_id} | {created_time} | {preview}")

    def post_processed(self, post_id: str, action: str, success: bool = True):
        """Log when a post is processed (deleted, skipped, etc.)"""
        status = "✅" if success else "❌"
        self.info(f"{status} Post {post_id} - {action}")

    def batch_progress(self, current: int, total: int, batch_size: int):
        """Log batch operation progress"""
        percentage = (current / total * 100) if total > 0 else 0
        self.info(f"Batch progress: {current}/{total} ({percentage:.1f}%) - Batch size: {batch_size}")

    def timer_start(self, operation: str):
        """Log timer start for an operation"""
        self.info(f"⏱️ Starting: {operation}")

    def timer_end(self, operation: str, elapsed_seconds: float):
        """Log timer end for an operation"""
        if elapsed_seconds < 60:
            self.info(f"⏱️ Completed: {operation} ({elapsed_seconds:.1f}s)")
        elif elapsed_seconds < 3600:
            minutes = elapsed_seconds / 60
            self.info(f"⏱️ Completed: {operation} ({minutes:.1f}m)")
        else:
            hours = elapsed_seconds / 3600
            minutes = (elapsed_seconds % 3600) / 60
            self.info(f"⏱️ Completed: {operation} ({hours:.1f}h {minutes:.1f}m)")

    def shutdown_info(self, reason: str = "user_request"):
        """Log shutdown information"""
        self.warning(f"Shutdown initiated: {reason}")

    def summary(self, operation: str, total: int, processed: int = None, success: int = None,
                failed: int = None, skipped: int = None, elapsed_seconds: float = None):
        """Log operation summary"""
        self.info("=" * 50)
        self.info(f"SUMMARY: {operation}")

        if total is not None:
            self.info(f"Total items: {total}")
        if processed is not None:
            self.info(f"Processed: {processed}")
        if success is not None:
            self.info(f"Successful: {success}")
        if failed is not None:
            self.info(f"Failed: {failed}")
        if skipped is not None:
            self.info(f"Skipped: {skipped}")

        if elapsed_seconds is not None:
            self.timer_end(operation, elapsed_seconds)

        self.info("=" * 50)

def create_logger() -> FacebookLogger:
    """Create logger instance from environment variables"""
    from dotenv import load_dotenv
    load_dotenv()

    logger_type = os.getenv("LOGGER_TYPE", "console").lower()
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()
    log_file = os.getenv("LOG_FILE")

    # Validate logger type
    valid_types = ["console", "file", "both", "none"]
    if logger_type not in valid_types:
        print(f"Warning: Invalid LOGGER_TYPE '{logger_type}'. Using 'console'. Valid options: {valid_types}")
        logger_type = "console"

    # Validate log level
    valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
    if log_level not in valid_levels:
        print(f"Warning: Invalid LOG_LEVEL '{log_level}'. Using 'INFO'. Valid options: {valid_levels}")
        log_level = "INFO"

    if logger_type == "none":
        return None  # No logging

    return FacebookLogger(logger_type, log_level, log_file)

# Global logger instance
logger = create_logger()