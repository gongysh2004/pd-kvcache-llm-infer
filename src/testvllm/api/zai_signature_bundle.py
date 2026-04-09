"""Compute Z.ai X-Signature by executing frontend bundle in Node."""

import json
import os
import subprocess
import tempfile
from functools import lru_cache

import httpx
from fastapi import HTTPException

_DEFAULT_CHUNK_CANDIDATES = (
    "Dz5kiKQJ.js",  # prod-fe-1.1.6 (observed)
    "H2PYgXeH.js",  # prod-fe-1.1.5 (observed)
)


def _chunk_candidates_for_version(fe_version: str) -> tuple[str, ...]:
    v = fe_version.strip()
    if v.startswith("prod-fe-1.1.6"):
        return ("Dz5kiKQJ.js",)
    if v.startswith("prod-fe-1.1.5"):
        return ("H2PYgXeH.js",)
    return _DEFAULT_CHUNK_CANDIDATES


@lru_cache
def _node_script() -> str:
    # Node script: load bundle chunk, extract the obfuscated K/Ee/Js region (with rotation IIFE),
    # set minimal browser globals, then compute signature using exported Js.
    return r"""
const fs = require('fs');
const crypto = require('crypto');

function btoaPolyfill(str) {
  return Buffer.from(str, 'binary').toString('base64');
}

function extractRegion(src) {
  // Identify the exported signature function.
  let fnName = null;
  let iFn = src.indexOf('Js=(n,e,t)=>');
  if (iFn >= 0) {
    fnName = 'Js';
  } else {
    const iSig = src.indexOf('signature:');
    if (iSig < 0) throw new Error('signature marker not found');
    // Prefer matching the function assignment that encloses the signature return.
    const win = src.slice(Math.max(0, iSig - 4000), Math.min(src.length, iSig + 200));
    const re = /([A-Za-z_$][A-Za-z0-9_$]*)=\([^)]*\)=>\{/g;
    let m = null;
    let last = null;
    while ((m = re.exec(win)) !== null) last = m;
    if (!last) throw new Error('signature function name not found');
    fnName = last[1];
    iFn = src.lastIndexOf(`${fnName}=`, iSig);
    if (iFn < 0) iFn = src.lastIndexOf(`${fnName} =`, iSig);
    if (iFn < 0) throw new Error('signature function definition not found');
  }

  // Choose a start point that avoids huge top-level side effects but still includes
  // the obfuscation table + rotation IIFE + helpers used by the signature function.
  let i0 = 0;
  if (fnName === 'Js') {
    const iCall = src.lastIndexOf(')(Ee', iFn);
    if (iCall > 0) {
      const iIife = src.lastIndexOf('(function', iCall);
      if (iIife > 0) i0 = iIife;
    }
  }
  if (i0 === 0) {
    // Fallback: start after ESM `import ...;` so eval() can parse it.
    let cursor = 0;
    while (true) {
      const iImport = src.indexOf('import', cursor);
      if (iImport < 0 || iImport >= iFn) break;
      const semi = src.indexOf(';', iImport);
      if (semi < 0) break;
      i0 = semi + 1;
      cursor = i0;
    }
  }

  // Find end of signature function by scanning braces from first '{' after the arrow.
  const braceStart = src.indexOf('{', iFn);
  if (braceStart < 0) throw new Error('Js brace start not found');
  let brace = 0, inStr = false, esc = false, quote = '';
  let end = -1;
  for (let i = braceStart; i < src.length; i++) {
    const ch = src[i];
    if (inStr) {
      if (esc) { esc = false; continue; }
      if (ch === '\\\\') { esc = true; continue; }
      if (ch === quote) { inStr = false; continue; }
      continue;
    }
    if (ch === '\"' || ch === '\'') { inStr = true; quote = ch; continue; }
    if (ch === '{') brace++;
    else if (ch === '}') {
      brace--;
      if (brace === 0) { end = i + 1; break; }
    }
  }
  if (end < 0) throw new Error('Js end not found');

  // Include trailing semicolon if present.
  let end2 = end;
  if (src[end2] === ';') end2++;

  return { region: src.slice(i0, end2), fnName };
}

function main() {
  const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
  const { chunkPath, sortedPayload, signaturePrompt, timestampMs } = payload;

  const src = fs.readFileSync(chunkPath, 'utf8');
  const { region, fnName } = extractRegion(src);

  // Minimal browser-like globals used in the region.
  global.TextEncoder = global.TextEncoder || require('util').TextEncoder;
  global.btoa = global.btoa || btoaPolyfill;

  // Provide Ke as a shape-compatible HMAC provider for obfuscated property access.
  function hmacHex(key, msg) {
    return crypto.createHmac('sha256', String(key)).update(String(msg), 'utf8').digest('hex');
  }
  global.Ke = new Proxy({}, {
    get(_t, prop) {
      if (prop === 'sha256') {
        return new Proxy({}, { get: () => (k, m) => hmacHex(k, m) });
      }
      // Ke[obf1][obf2](E,d)[obf3]()
      return new Proxy({}, {
        get: () => (k, m) => new Proxy({}, { get: () => () => hmacHex(k, m) }),
      });
    }
  });

  // Some code paths reference ee/isMobile; safe defaults.
  global.ee = { isMobile: false, isTablet: false, browserName: 'Chrome', osName: 'Mac OS' };

  // Eval region and explicitly export the signature function.
  eval(region + `\n;globalThis.__zaiSigFn = ${fnName};`);

  const fn = globalThis.__zaiSigFn;
  if (typeof fn !== 'function') throw new Error(`${fnName} not exported after eval`);
  const out = fn(sortedPayload, signaturePrompt, String(timestampMs));
  process.stdout.write(JSON.stringify(out));
}

main();
"""


@lru_cache
def _chunk_url(fe_version: str, filename: str) -> str:
    v = fe_version.strip()
    return f"https://z-cdn.chatglm.cn/z-ai/frontend/{v}/_app/immutable/chunks/{filename}"


async def compute_x_signature_via_bundle(
    *,
    fe_version: str,
    sorted_payload: str,
    signature_prompt: str,
    timestamp_ms_str: str,
    http_timeout_s: float = 15.0,
) -> str:
    # The 1.1.5 build's chunk includes large top-level side effects and multiple ESM imports,
    # making partial eval brittle. Our Python implementation is stable for 1.1.5.
    if fe_version.strip().startswith("prod-fe-1.1.5"):
        raise HTTPException(
            status_code=503,
            detail=(
                "bundle signature not supported for prod-fe-1.1.5; "
                "use ZAI_SIGNATURE_IMPL=python or auto"
            ),
        )
    # Download chunk to a temp file (cached by OS; lru_cache at URL level is fine).
    timeout = httpx.Timeout(http_timeout_s)
    last_err: str | None = None

    errs: list[str] = []

    async with httpx.AsyncClient(timeout=timeout) as client:
        for fn in _chunk_candidates_for_version(fe_version):
            url = _chunk_url(fe_version, fn)
            try:
                r = await client.get(url)
                if r.status_code >= 400:
                    last_err = f"{fn} HTTP {r.status_code}"
                    errs.append(last_err)
                    continue
                data = r.text
            except Exception as e:  # noqa: BLE001
                last_err = f"{fn} download error: {e}"
                errs.append(last_err)
                continue

            with tempfile.NamedTemporaryFile("w", delete=False, suffix=f"-{fn}") as f:
                f.write(data)
                chunk_path = f.name

            node_in = {
                "chunkPath": chunk_path,
                "sortedPayload": sorted_payload,
                "signaturePrompt": signature_prompt,
                "timestampMs": int(timestamp_ms_str),
            }
            try:
                p = subprocess.run(
                    ["node", "-e", _node_script()],
                    input=json.dumps(node_in),
                    text=True,
                    capture_output=True,
                    env={**os.environ},
                    timeout=5.0,
                    check=False,
                )
            except Exception as e:  # noqa: BLE001
                last_err = f"node exec error: {e}"
                errs.append(last_err)
                continue
            if p.returncode != 0:
                last_err = (p.stderr or p.stdout or "").strip()[:2000] or (
                    f"node exit {p.returncode}"
                )
                errs.append(last_err)
                continue
            try:
                out = json.loads(p.stdout)
            except json.JSONDecodeError:
                last_err = (p.stdout or "").strip()[:2000] or "node returned non-JSON"
                errs.append(last_err)
                continue
            sig = out.get("signature")
            if isinstance(sig, str) and sig:
                return sig
            last_err = f"node output missing signature: {out!r}"
            errs.append(last_err)

    detail = " | ".join(errs[-3:]) if errs else (last_err or "unknown")
    raise HTTPException(status_code=503, detail=f"bundle signature failed: {detail}")

