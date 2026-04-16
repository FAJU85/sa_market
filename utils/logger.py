"""
Centralized logging configuration and system health utilities.
"""
import logging
import sys
from datetime import datetime
from typing import Optional

import psutil


def setup_logging(level: str = "INFO") -> logging.Logger:
    """
    Configure centralized logging for the application.
    
    Args:
        level: Log level string (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    
    Returns:
        Configured logger instance
    """
    # Create root logger with app name
    logger = logging.getLogger("tadawul_signals")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    
    # Clear existing handlers
    if logger.handlers:
        logger.handlers.clear()
    
    # Create console handler with formatter
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(getattr(logging, level.upper(), logging.INFO))
    
    # Create detailed formatter
    formatter = logging.Formatter(
        fmt=(
            "%(asctime)s | %(levelname)-8s | "
            "%(name)s:%(funcName)s:%(lineno)d | "
            "%(message)s"
        ),
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    console_handler.setFormatter(formatter)
    
    # Add handler to logger
    logger.addHandler(console_handler)
    
    # Prevent log propagation to root logger
    logger.propagate = False
    
    return logger


def get_logger(name: Optional[str] = None, level: str = "INFO") -> logging.Logger:
    """
    Get a logger instance with the specified name.
    
    Args:
        name: Logger name (usually __name__ of the calling module)
        level: Log level string
    
    Returns:
        Logger instance
    """
    if name is None:
        return setup_logging(level)
    
    # Check if logger already exists
    logger = logging.getLogger(name)
    
    # If logger has no handlers, it hasn't been configured yet
    if not logger.handlers:
        base_logger = setup_logging(level)
        logger.setLevel(base_logger.level)
        
        # Copy handlers from base logger
        for handler in base_logger.handlers:
            logger.addHandler(handler)
    
    return logger


def check_system_health() -> dict:
    """
    Check system health metrics using psutil.
    
    Returns:
        Dictionary containing health metrics
    """
    try:
        # Get process info
        process = psutil.Process()
        
        # Memory usage in MB
        memory_info = process.memory_info()
        memory_mb = round(memory_info.rss / 1024 / 1024, 2)
        
        # CPU usage percentage
        cpu_percent = round(process.cpu_percent(interval=0.1), 2)
        
        # System uptime in seconds
        boot_time = psutil.boot_time()
        uptime_seconds = round(datetime.utcnow().timestamp() - boot_time, 2)
        
        # System-wide metrics
        system_memory = psutil.virtual_memory()
        system_memory_percent = system_memory.percent
        
        # Disk usage
        disk_usage = psutil.disk_usage("/")
        disk_percent = disk_usage.percent
        
        return {
            "status": "healthy",
            "process_memory_mb": memory_mb,
            "process_cpu_percent": cpu_percent,
            "system_memory_percent": system_memory_percent,
            "disk_usage_percent": disk_percent,
            "uptime_seconds": uptime_seconds,
            "timestamp": datetime.utcnow().isoformat()
        }
    
    except Exception as e:
        return {
            "status": "degraded",
            "error": str(e),
            "timestamp": datetime.utcnow().isoformat()
        }


def format_bytes(bytes_value: int) -> str:
    """Format bytes to human-readable string."""
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if bytes_value < 1024.0:
            return f"{bytes_value:.2f} {unit}"
        bytes_value /= 1024.0
    return f"{bytes_value:.2f} PB"
