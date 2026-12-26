"""Probe FlyRouter free DeepSeek capacity; exit 0 when a call succeeds."""
import sys
import time
import urllib.error

import llm

def try_once():
    key = llm.get_key()
    payload = {"model": llm.MODEL, "messages": [{"role": "user", "content": "Reply with exactly one word: OK"}], "max_tokens": 20}
    for base in llm.BASES:
        try:
            j = llm._once(base, payload, key, timeout=90)
            txt = (j["choices"][0]["message"].get("content") or "").strip()
            return True, base, txt
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "ignore")[:160]
            last = "HTTP %s %s" % (e.code, body)
        except Exception as e:
            last = repr(e)
    return False, None, last

deadline = time.time() + 1800
n = 0
while time.time() < deadline:
    n += 1
    ok, base, info = try_once()
    if ok:
        print("FREE_OK after %d probes via %s: %s" % (n, base, info), flush=True)
        sys.exit(0)
    print("probe %d: %s" % (n, str(info)[:150]), flush=True)
    time.sleep(12)
print("NO_FREE_CAPACITY after %d probes" % n, flush=True)
sys.exit(1)
