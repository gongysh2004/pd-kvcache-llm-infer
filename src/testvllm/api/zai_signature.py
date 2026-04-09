"""Replicate chat.z.ai X-Signature (frontend prod-fe H2PYgXeH.js, FA/Gs)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import unicodedata

# 5 * 60 * 1000 — same as Math.floor(ts / (5*60*1e3)) in the web client
SLOT_MS = 5 * 60 * 1000

# Inner HMAC key: K(234, "OxHC") in H2PYgXeH.js (js-sha256 uses key as UTF-8 bytes).
# If the site updates the bundle and signatures fail, refresh from the same K() call.
DEFAULT_INNER_KEY_CODEPOINTS: tuple[int, ...] = (
    13,
    214,
    124,
    240,
    166,
    235,
    135,
    221,
)


def inner_hmac_key_bytes(codepoints: tuple[int, ...]) -> bytes:
    """Match JavaScript: UTF-8 encode string of one char per code unit."""
    return "".join(chr(c) for c in codepoints).encode("utf-8")


def normalize_signature_prompt(text: str) -> str:
    """Match browser input: trim + NFC (common for CJK)."""
    return unicodedata.normalize("NFC", (text or "").strip())


def sorted_payload_for_signature(timestamp: str, request_id: str, user_id: str) -> str:
    """
    Same as Object.entries({timestamp, requestId, user_id}).sort(by key)
    .join(',') in JS — i.e. flat list joined: k1,v1,k2,v2,k3,v3.
    """
    o = {
        "timestamp": timestamp,
        "requestId": request_id,
        "user_id": user_id,
    }
    parts: list[str] = []
    for k, v in sorted(o.items(), key=lambda kv: kv[0]):
        parts.append(k)
        parts.append(str(v))
    return ",".join(parts)


def sorted_payload_all_query_params(q: dict[str, str], *, exclude: frozenset[str]) -> str:
    """
    Alternate hypothesis: server signs all query keys (except e.g. signature_timestamp),
    sorted alphabetically by key, as k1,v1,k2,v2,...
    """
    items = sorted(
        ((k, str(v)) for k, v in q.items() if k not in exclude),
        key=lambda kv: kv[0],
    )
    parts: list[str] = []
    for k, v in items:
        parts.append(k)
        parts.append(v)
    return ",".join(parts)


def compute_x_signature(
    *,
    sorted_payload: str,
    signature_prompt: str,
    timestamp_ms_str: str,
    inner_key_codepoints: tuple[int, ...] = DEFAULT_INNER_KEY_CODEPOINTS,
    outer_key_mode: str = "hex",
) -> str:
    """
    signature = hex( HMAC_SHA256( hex(HMAC_SHA256(key, slot)), message ) )
    where message = sorted_payload + '|' + b64utf8(signature_prompt) + '|' + timestamp_ms_str
    and slot = str(floor(Number(timestamp) / SLOT_MS)).
    """
    key_inner = inner_hmac_key_bytes(inner_key_codepoints)
    ts_int = int(timestamp_ms_str)
    slot = str(ts_int // SLOT_MS)
    inner_hex = hmac.new(key_inner, slot.encode("utf-8"), hashlib.sha256).hexdigest()
    if outer_key_mode == "binary":
        outer_key = bytes.fromhex(inner_hex)
    elif outer_key_mode == "hex":
        outer_key = inner_hex.encode("ascii")
    else:
        raise ValueError(f"outer_key_mode must be 'hex' or 'binary', got {outer_key_mode!r}")

    b64_prompt = base64.b64encode(signature_prompt.encode("utf-8")).decode("ascii")
    d = f"{sorted_payload}|{b64_prompt}|{timestamp_ms_str}"

    return hmac.new(outer_key, d.encode("utf-8"), hashlib.sha256).hexdigest()


def parse_codepoints_env(raw: str | None) -> tuple[int, ...] | None:
    if not raw or not raw.strip():
        return None
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    return tuple(int(p) for p in parts)
