"""LLM client for the AI Nagar city simulation.

Providers, in order (first = default, next = fallback):
  1. FlyRouter free (default) — key from FLYROUTER_API_KEY env, else ~/ai-city/.key;
     model deepseek-v4.1-flash-1214-free via FLYROUTER_BASE / FLYROUTER_MODEL.
     Bases: https://us.flyrouter.ai/v1 then https://api.flyrouter.ai/v1.
     If FlyRouter rejects the key (401/403) or asks for credit (402, e.g. the
     free promo has ended), it is skipped for the rest of the process and the
     request falls through to OpenCode Go.
  2. OpenCode Go (fallback, when OPENCODE_API_KEY is set):
      base  https://opencode.ai/inference/go/openai/v1  (OPENCODE_BASE_URL overrides)
      model deepseek-v4.1-flash                          (OPENCODE_MODEL overrides)
      headers: Authorization: Bearer <key>, x-opencode-session: ai-nagar-github-actions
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
_fly_dead = False  # set True after FlyRouter answers 401/402/403 so later calls skip it


def get_key():
    """FlyRouter key: FLYROUTER_API_KEY env wins, else the .key file next to this file."""
    k = os.environ.get("FLYROUTER_API_KEY", "").strip()
    if k:
        return k
    try:
        return open(KEY_FILE).read().strip()
    except OSError:
        return ""


def _profiles():
    """Ordered provider profiles: FlyRouter first (default), OpenCode Go second (fallback)."""
    profiles = []
    if not _fly_dead:
        key = get_key()
        if key:
            profiles.append({"name": "flyrouter", "key": key, "model": MODEL, "bases": BASES,
                             "no_thinking": False,
                             "headers": {"User-Agent": "ai-nagar-sim/1.0"}})
    if os.environ.get("OPENCODE_API_KEY"):
        profiles.append({"name": "opencode", "key": os.environ["OPENCODE_API_KEY"],
                         "model": OPENCODE_MODEL, "bases": [OPENCODE_BASE],
                         "no_thinking": os.environ.get("LLM_THINKING", "") != "on",
                         "headers": {"User-Agent": "ai-nagar-gh/1.0",
                                     "x-opencode-session": "ai-nagar-github-actions"}})
    if not profiles:
        raise RuntimeError("No LLM credentials: set FLYROUTER_API_KEY (or ~/ai-city/.key) "
                           "or OPENCODE_API_KEY")
    return profiles


def _profile():
    """First (default) profile — kept for backwards compatibility."""
    return _profiles()[0]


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
    """Return the assistant text.

    Tries FlyRouter first (all bases), then OpenCode Go, keeping retries for
    temporary errors (429/5xx/network) until max_wait. A FlyRouter 401/403 marks
    it dead for this process and moves on to OpenCode Go immediately.
    """
    global _fly_dead
    start = time.time()
    attempt = 0
    last_err = "no attempt made"
    while time.time() - start < max_wait:
        try:
            profiles = _profiles()
        except RuntimeError:
            if last_err != "no attempt made":
                raise RuntimeError("LLM unavailable: %s" % last_err)
            raise
        for prof in profiles:
            payload = {"model": prof["model"], "messages": messages,
                       "temperature": temperature, "max_tokens": max_tokens}
            if prof.get("no_thinking"):
                payload["thinking"] = {"type": "disabled"}
            for base in prof["bases"]:
                attempt += 1
                host = base.split("//")[1].split("/")[0]
                try:
                    with _sem:
                        j = _once(base, payload, prof)
                    msg = j["choices"][0]["message"]
                    return (msg.get("content") or "").strip()
                except urllib.error.HTTPError as e:
                    body = e.read().decode("utf-8", "ignore")
                    last_err = "HTTP %s: %s" % (e.code, body[:200])
                    if e.code in (401, 403) or (prof["name"] == "flyrouter" and e.code == 402):
                        if prof["name"] == "flyrouter":
                            _fly_dead = True
                            if verbose:
                                print("  [flyrouter HTTP %s — skipping it, trying fallback]" % e.code,
                                      flush=True)
                            break  # no point trying FlyRouter's other base with the same key
                        if verbose:
                            print("  [%s auth %s: %s]" % (prof["name"], e.code, body[:90]), flush=True)
                        break
                    if verbose:
                        print("  [retry %d %s HTTP %s %s]" %
                              (attempt, host, e.code, body[:90]), flush=True)
                except Exception as e:
                    last_err = repr(e)
                    if verbose:
                        print("  [retry %d %s err %r]" % (attempt, host, e), flush=True)
        # one full pass over every profile failed — brief pause, then retry
        if time.time() - start < max_wait:
            time.sleep(min(20, 4 + attempt))
    raise RuntimeError("LLM request timed out after %ss (last: %s)" % (max_wait, last_err))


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
