"""Autonomous driver: advances Dashpur one day every AUTO_INTERVAL_MIN minutes (max MAX_DAY)."""
import datetime
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "auto_loop.log")
INTERVAL = float(os.environ.get("AUTO_INTERVAL_MIN", "30")) * 60
MAX_DAY = int(os.environ.get("MAX_DAY", "50"))
ENV = dict(os.environ, FLYROUTER_BASE=os.environ.get("FLYROUTER_BASE", "https://api.flyrouter.ai/v1"))


def p(*a):
    line = "[%s] %s" % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), " ".join(str(x) for x in a))
    print(line, flush=True)
    open(LOG, "a", encoding="utf-8").write(line + "\n")


def day():
    return json.load(open(os.path.join(HERE, "world.json")))["day"]


p("auto loop start: interval", INTERVAL / 60, "min, max day", MAX_DAY)
while True:
    d = day()
    if d >= MAX_DAY:
        p("Day %d reached — stopping auto loop." % d)
        break
    p("Starting Day %d ..." % (d + 1))
    try:
        r = subprocess.run([sys.executable, "sim.py", "run", "1"], cwd=HERE, env=ENV,
                           capture_output=True, text=True, timeout=1800)
        ok = day() == d + 1
        tail = (r.stdout or "")[-500:].replace("\n", " | ")
        err = (r.stderr or "")[-300:].replace("\n", " | ")
        p("run rc=%s advanced=%s %s %s" % (r.returncode, ok, tail, err))
        if not ok:
            p("Day did not advance; retrying after 10 min.")
            time.sleep(600)
            continue
    except Exception as e:
        p("run crashed:", repr(e))
        time.sleep(600)
        continue
    p("Sleeping %.0f min..." % (INTERVAL / 60))
    time.sleep(INTERVAL)
