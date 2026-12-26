"""Regenerate character profiles that fell back to defaults (one citizen per call)."""
import json
import os
import sys

import llm
import seed
from roster import ROSTER

HERE = os.path.dirname(os.path.abspath(__file__))
CHARS_FILE = os.path.join(HERE, "characters.json")

DEF = "Quiet, practical and observant."


def main():
    doc = json.load(open(CHARS_FILE))
    cs = doc["citizens"]
    want = [c["id"] for c in cs if c.get("personality") == DEF or not c.get("relationships")]
    if len(sys.argv) > 1:
        want = sys.argv[1:]
    print("regenerating:", want, flush=True)
    for cid in want:
        c = next(x for x in cs if x["id"] == cid)
        rt = next(r for r in ROSTER if r[0] == cid)
        for attempt in range(4):
            txt = seed.ask_batch([rt])
            data = llm.parse_json(txt)
            if isinstance(data, dict):
                data = data.get("citizens") or data.get("characters") or [data]
            if isinstance(data, list) and data and isinstance(data[0], dict) and data[0].get("id") == cid:
                p = data[0]
                g = p.get("goals") or {}
                c["personality"] = p.get("personality") or c["personality"]
                c["goals"] = {"short": g.get("short") or c["goals"]["short"], "long": g.get("long") or c["goals"]["long"]}
                c["money"] = int(p.get("money") or c["money"])
                c["daily_income"] = int(p.get("daily_income") or c["daily_income"])
                c["influence"] = int(p.get("influence") or c["influence"])
                c["mood"] = p.get("mood") or c["mood"]
                c["core_memory"] = p.get("core_memory") or c["core_memory"]
                c["relationships"] = p.get("relationships") or c["relationships"]
                print(cid, "OK attempt", attempt + 1, c["personality"][:80], flush=True)
                break
            print(cid, "attempt", attempt + 1, "parse miss", flush=True)
        json.dump(doc, open(CHARS_FILE, "w"), ensure_ascii=False, indent=1)
    left = [c["id"] for c in cs if c.get("personality") == DEF or not c.get("relationships")]
    print("still default:", left)


if __name__ == "__main__":
    main()
