"""Environment-driven settings (see plan.md)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv()


def _env_bool(key: str, default: bool) -> bool:
    v = os.environ.get(key)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


def _env_int(key: str, default: int) -> int:
    v = os.environ.get(key)
    if v is None or not v.strip():
        return default
    return int(v)


def _env_float(key: str, default: float) -> float:
    v = os.environ.get(key)
    if v is None or not v.strip():
        return default
    return float(v)


def _env_json_dict(key: str, default: dict[str, Any]) -> dict[str, Any]:
    raw = os.environ.get(key, "").strip()
    if not raw:
        return dict(default)
    return json.loads(raw)


_ZAI_EXTRA_DEFAULT: dict[str, Any] = {
    "vlm_tools_enable": True,
    "vlm_web_search_enable": True,
    "vlm_website_mode": True,
}

_ZAI_FEATURES_DEFAULT: dict[str, Any] = {
    "image_generation": False,
    "web_search": False,
    "auto_web_search": False,
    "preview_mode": True,
    "flags": [],
    "vlm_tools_enable": True,
    "vlm_web_search_enable": True,
    "vlm_website_mode": True,
    "enable_thinking": True,
}

_ZAI_BG_DEFAULT: dict[str, Any] = {
    "title_generation": True,
    "tags_generation": True,
}


@dataclass(frozen=True)
class Settings:
    """Runtime configuration."""

    model_path: Path | None
    model_id_alias: str
    gateway_host: str
    gateway_port: int
    prefill_url: str | None
    decode_url: str | None
    kv_storage_dir: Path
    log_level: str
    log_inference: bool
    log_cache: bool
    log_decode_steps: bool
    max_tokens_cap: int
    # --- Z.ai upstream proxy (optional) ---
    zai_proxy_enabled: bool
    zai_upstream_url: str
    zai_bearer_token: str | None
    zai_user_id: str | None
    zai_chat_id: str | None
    zai_x_signature: str | None
    zai_signature_key_codepoints: str | None
    zai_signature_sorted_mode: str
    zai_signature_outer_key: str
    zai_signature_impl: str
    zai_cookie: str | None
    zai_x_fe_version: str
    zai_http_timeout_s: float
    zai_extra: dict[str, Any]
    zai_features: dict[str, Any]
    zai_background_tasks: dict[str, Any]
    zai_user_name: str
    zai_user_location: str
    zai_language: str
    zai_languages: str
    zai_timezone: str
    zai_timezone_offset: str
    zai_client_version: str
    zai_platform: str
    zai_user_agent: str
    zai_screen_width: str
    zai_screen_height: str
    zai_screen_resolution: str
    zai_viewport_height: str
    zai_viewport_width: str
    zai_viewport_size: str
    zai_color_depth: str
    zai_pixel_ratio: str
    zai_current_url: str
    zai_pathname: str
    zai_page_title: str
    zai_browser_name: str
    zai_os_name: str
    zai_model_list: str


@lru_cache
def get_settings() -> Settings:
    mp = os.environ.get("MODEL_PATH", "").strip()
    root = Path(os.environ.get("KV_STORAGE_DIR", "/tmp/testvllm_kv")).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    return Settings(
        model_path=Path(mp) if mp else None,
        model_id_alias=os.environ.get("MODEL_ID", "default").strip() or "default",
        gateway_host=os.environ.get("GATEWAY_HOST", "0.0.0.0").strip(),
        gateway_port=_env_int("GATEWAY_PORT", 8000),
        prefill_url=os.environ.get("PREFILL_URL", "").strip() or None,
        decode_url=os.environ.get("DECODE_URL", "").strip() or None,
        kv_storage_dir=root,
        log_level=os.environ.get("LOG_LEVEL", "INFO").strip().upper(),
        log_inference=_env_bool("LOG_INFERENCE", True),
        log_cache=_env_bool("LOG_CACHE", True),
        log_decode_steps=_env_bool("LOG_DECODE_STEPS", False),
        max_tokens_cap=_env_int("MAX_TOKENS_CAP", 4096),
        zai_proxy_enabled=_env_bool("ZAI_PROXY_ENABLED", False),
        zai_upstream_url=os.environ.get(
            "ZAI_UPSTREAM_URL", "https://chat.z.ai/api/v2/chat/completions"
        ).strip(),
        zai_bearer_token=os.environ.get("ZAI_BEARER_TOKEN", "").strip() or None,
        zai_user_id=os.environ.get("ZAI_USER_ID", "").strip() or None,
        zai_chat_id=os.environ.get("ZAI_CHAT_ID", "").strip() or None,
        zai_x_signature=os.environ.get("ZAI_X_SIGNATURE", "").strip() or None,
        zai_signature_key_codepoints=os.environ.get("ZAI_SIGNATURE_KEY_CODEPOINTS", "").strip()
        or None,
        zai_signature_sorted_mode=os.environ.get("ZAI_SIGNATURE_SORTED_MODE", "auto")
        .strip()
        .lower()
        or "auto",
        zai_signature_outer_key=os.environ.get("ZAI_SIGNATURE_OUTER_KEY", "auto")
        .strip()
        .lower()
        or "auto",
        zai_signature_impl=os.environ.get("ZAI_SIGNATURE_IMPL", "python").strip().lower()
        or "python",
        zai_cookie=os.environ.get("ZAI_COOKIE", "").strip() or None,
        zai_x_fe_version=os.environ.get("ZAI_X_FE_VERSION", "prod-fe-1.1.6").strip(),
        zai_http_timeout_s=_env_float("ZAI_HTTP_TIMEOUT_S", 600.0),
        zai_extra=_env_json_dict("ZAI_EXTRA_JSON", _ZAI_EXTRA_DEFAULT),
        zai_features=_env_json_dict("ZAI_FEATURES_JSON", _ZAI_FEATURES_DEFAULT),
        zai_background_tasks=_env_json_dict("ZAI_BACKGROUND_TASKS_JSON", _ZAI_BG_DEFAULT),
        zai_user_name=os.environ.get("ZAI_USER_NAME", "Guest").strip(),
        zai_user_location=os.environ.get("ZAI_USER_LOCATION", "Unknown").strip(),
        zai_language=os.environ.get("ZAI_LANGUAGE", "zh-CN").strip(),
        zai_languages=os.environ.get("ZAI_LANGUAGES", "zh-CN,en-US,zh,en").strip(),
        zai_timezone=os.environ.get("ZAI_TIMEZONE", "Asia/Shanghai").strip(),
        zai_timezone_offset=os.environ.get("ZAI_TIMEZONE_OFFSET", "-480").strip(),
        zai_client_version=os.environ.get("ZAI_CLIENT_VERSION", "0.0.1").strip(),
        zai_platform=os.environ.get("ZAI_PLATFORM", "web").strip(),
        zai_user_agent=os.environ.get(
            "ZAI_USER_AGENT",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        ).strip(),
        zai_screen_width=os.environ.get("ZAI_SCREEN_WIDTH", "1792").strip(),
        zai_screen_height=os.environ.get("ZAI_SCREEN_HEIGHT", "1120").strip(),
        zai_screen_resolution=os.environ.get("ZAI_SCREEN_RESOLUTION", "1792x1120").strip(),
        zai_viewport_height=os.environ.get("ZAI_VIEWPORT_HEIGHT", "339").strip(),
        zai_viewport_width=os.environ.get("ZAI_VIEWPORT_WIDTH", "1792").strip(),
        zai_viewport_size=os.environ.get("ZAI_VIEWPORT_SIZE", "1792x339").strip(),
        zai_color_depth=os.environ.get("ZAI_COLOR_DEPTH", "24").strip(),
        zai_pixel_ratio=os.environ.get("ZAI_PIXEL_RATIO", "2").strip(),
        zai_current_url=os.environ.get("ZAI_CURRENT_URL", "https://chat.z.ai/").strip(),
        zai_pathname=os.environ.get("ZAI_PATHNAME", "/").strip(),
        zai_page_title=os.environ.get(
            "ZAI_PAGE_TITLE", "Z.ai - Free AI Chatbot & Agent powered by GLM"
        ).strip(),
        zai_browser_name=os.environ.get("ZAI_BROWSER_NAME", "Chrome").strip(),
        zai_os_name=os.environ.get("ZAI_OS_NAME", "Mac OS").strip(),
        zai_model_list=os.environ.get("ZAI_MODEL_LIST", "GLM-5v-Turbo").strip(),
    )
