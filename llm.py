"""LLM client for the AI Nagar city simulation.

Providers (picked by env):
  - OpenCode Go (when OPENCODE_API_KEY is set):
      base  https://opencode.ai/inference/go/openai/v1  (OPENCODE_BASE_URL overrides)
      model deepseek-v4.1-flash                          (OPENCODE_MODEL overrides)
      headers: Authorization: Bearer <key>, x-opencode-session: ai-nagar-github-actions
  - FlyRouter free (default fallback): key in .key next to this file, model
    deepseek-v4.1-flash-1214-free via FLYROUTER_BASE / FLYROUTER_MODEL.
Never print the keys.
"""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
KEY_FILE = os.path.join(HERE, ".key")
BASES = [os.environ.get("FLYROUTER_BASE", "") or "https://us.flyrouter.ai/v1",
         "https://api.flyrouter.ai/v1"]
MODEL = os.environ.get("FLYROUTER_MODEL", "deepseek-v4.1-flash-1214-free")
OPENCODE_BASE = os.environ.get("OPENCODE_BASE_URL", "https://opencode.ai/inference/go/openai/v1")
OPENCODE_MODEL = os.environ.get("OPENCODE_MODEL", "deepseek-v4.1-flash")
_sem = threading.BoundedSemaphore(2)


def get_key():
    return open(KEY_FILE).read().strip()


def _profile():
    if os.environ.get("OPENCODE_API_KEY"):
        return {"key": os.environ["OPENCODE_API_KEY"], "model": OPENCODE_MODEL,
                "bases": [OPENCODE_BASE], "no_thinking": os.environ.get("LLM_THINKING", "") != "on",
                "headers": {"User-Agent": "ai-nagar-gh/1.0",
                            "x-opencode-session": "ai-nagar-github-actions"}}
    return {"key": get_key(), "model": MODEL, "bases": BASES,
            "headers": {"User-Agent": "ai-nagar-sim/1.0"}}


def _once(base, payload, prof, timeout=240):
    headers = {"Authorization": "Bearer " + prof["key"], "Content-Type": "application/json"}
    headers.update(prof["headers"])
    req = urllib.request.Request(
        base.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def chat(messages, temperature=0.8, max_tokens=900, max_wait=900, verbose=True):
    """Return the assistant text; keeps retrying temporary errors (429/5xx/network)."""
    prof = _profile()
    payload = {"model": prof["model"], "messages": messages,
               "temperature": temperature, "max_tokens": max_tokens}
    if prof.get("no_thinking"):
        payload["thinking"] = {"type": "disabled"}
    start = time.time()
    attempt = 0
    while time.time() - start < max_wait:
        attempt += 1
        base = prof["bases"][(attempt - 1) % len(prof["bases"])]
        try:
            with _sem:
                j = _once(base, payload, prof)
            msg = j["choices"][0]["message"]
            return (msg.get("content") or "").strip()
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "ignore")
            if e.code in (401, 403):
                raise RuntimeError("LLM auth %s: %s" % (e.code, body[:300]))
            if verbose:
                print("  [retry %d %s HTTP %s %s]" % (attempt, base.split("//")[1].split("/")[0], e.code, body[:90]), flush=True)
            time.sleep(min(20, 4 + attempt * 2))
        except Exception as e:
            if verbose:
                print("  [retry %d err %r]" % (attempt, e), flush=True)
            time.sleep(5)
    raise RuntimeError("LLM request timed out after %ss" % max_wait)


def parse_json(text):
    """Best-effort extraction of a JSON object/array from an LLM reply."""
    if not text:
        return None
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\s*", "", t)
        t = re.sub(r"\s*```\s*$", "", t)
    try:
        return json.loads(t)
    except Exception:
        pass
    # scan for a balanced {...} or [...]
    for i, ch in enumerate(t):
        if ch not in "{[":
            continue
        depth = 0
        in_str = False
        esc = False
        for j in range(i, len(t)):
            c = t[j]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
                continue
            if c == '"':
                in_str = True
            elif c in "{[":
                depth += 1
            elif c in "}]":
                depth -= 1
                if depth == 0:
                    cand = t[i:j + 1]
                    try:
                        return json.loads(cand)
                    except Exception:
                        break
    return None
