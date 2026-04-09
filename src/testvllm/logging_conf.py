"""Hierarchical logging: testvllm.inference, testvllm.cache, testvllm.api."""

from __future__ import annotations

import logging
import sys

from testvllm.config import get_settings


def setup_logging() -> None:
    s = get_settings()
    level = getattr(logging, s.log_level, logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
        stream=sys.stdout,
        force=True,
    )
    for name in ("testvllm.inference", "testvllm.cache", "testvllm.api"):
        logging.getLogger(name).setLevel(level)


def get_inference_logger() -> logging.Logger:
    return logging.getLogger("testvllm.inference")


def get_cache_logger() -> logging.Logger:
    return logging.getLogger("testvllm.cache")


def get_api_logger() -> logging.Logger:
    return logging.getLogger("testvllm.api")
