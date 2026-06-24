"""Console + file logging for the secret_santa package."""
import logging
from pathlib import Path


def configure_logging(log_path: Path, verbose: bool = False) -> None:
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    logger = logging.getLogger("secret_santa")
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    for handler in (logging.FileHandler(log_path, encoding="utf-8"), logging.StreamHandler()):
        handler.setFormatter(formatter)
        logger.addHandler(handler)