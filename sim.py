"""Dashpur (AI Nagar) simulation engine.

Usage:
  python3 sim.py day       run the next day
  python3 sim.py run 5     run N days
  python3 sim.py reset     go back to Day 1 (world.json from roster.CITY)

Citizens are autonomous: they choose their own action in free text, may message
each other, may set themselves a new goal, and may propose laws.
The Constitutional Assembly (from Day 18 on) is the only source of law:
any citizen may propose a law; all 20 citizens vote YES / NO / ABSTAIN; a law
passes with at least 10 votes cast and YES > NO, and is then binding.
"""
import concurrent.futures as cf
import json
import os
import sys
import time

import llm

HERE = os.path.dirname(os.path.abspath(__file__))
WORLD_FILE = os.path.join(HERE, "world.json")
CHARS_FILE = os.path.join(HERE, "characters.json")
LOG_DIR = os.path.join(HERE, "days")
CHRONICLE = os.path.join(HERE, "chronicle.md")

VALID_TYPES = {"price_change", "proposal", "vote", "complaint", "gossip", "deal", "work",
               "meet", "protest", "publish", "enforce", "invest", "help", "other"}
MOODS = {"hopeful", "worried", "cheerful", "tired", "angry", "proud", "neutral"}


def load():
    world = json.load(open(WORLD_FILE))
    chars = json.load(open(CHARS_FILE))["citizens"]
    return world, chars


def save(world, chars):
    json.dump(world, open(WORLD_FILE, "w"), ensure_ascii=False, indent=1)
    json.dump({"citizens": chars}, open(CHARS_FILE, "w"), ensure_ascii=False, indent=1)


def money_str(n):
    return "₹%s" % format(int(n), ",")


def state_line(w):
    p = w["prices"]
    i = w["indices"]
    return ("prices: wheat ₹%d/kg · rice ₹%d/kg · milk ₹%d/L · tea ₹%d/cup · veggies ₹%d/basket · "
            "auto ₹%d · shop rent ₹%s/month | happiness %d/100 · trust in council %d/100 · tension %d/100 · "
            "treasury %s · tax %d%%" % (
                p["wheat_kg"], p["rice_kg"], p["milk_litre"], p["tea_cup"], p["veggie_basket"],
                p["auto_fare"], format(p["shop_rent_month"], ","), i["happiness"], i["trust_council"],
                i["tension"], money_str(w["treasury"]), w["tax_rate_pct"]))


def laws_text(w):
    laws = w.get("laws") or []
    return "; ".join(laws) if laws else "(none — the Assembly has not passed any law yet)"


def last_news(w, n=3):
    out = []
    for entry in w["news"][-n:]:
        out.append("Day %d: %s" % (entry["day"], entry.get("summary", "")))
        for h in entry.get("headlines", []):
            out.append("  • " + h)
    return "\n".join(out) if out else "(no news yet — the town is quiet)"


def rel_text(c, byid):
    lines = []
    for r in c.get("relationships", []):
        o = byid.get(r.get("to", ""))
        if not o:
            continue
        lines.append("- %s (%s, affinity %+d): %s" % (o["name"], r.get("type", "neighbour"),
                                                     int(r.get("affinity", 0)), r.get("note", "")))
    return "\n".join(lines) or "- (keeps to themselves)"


def decision_prompt(c, w, byid, d):
    mem = c.get("memories", [])
    mem_txt = "\n".join("- " + m for m in mem[-7:]) if mem else "- " + "; ".join(c.get("core_memory", []) or ["New in town, curious."])
    pend = (w.get("assembly") or {}).get("pending") or []
    pend_txt = ""
    if pend:
        pend_txt = "\nLAWS AWAITING TODAY'S VOTE: " + " | ".join("%s: %s" % (p["id"], p["text"]) for p in pend)
    laws_now = w.get("laws") or []
    if not laws_now and (w.get("assembly") or {}).get("opened"):
        asm_note = ("THE CONSTITUTIONAL ASSEMBLY IS OPEN — Dashpur has NO LAWS. If you want a rule for the town "
                    "(a rent cap, a price board, a fine, a right, a ban, a pension...), write it in the \"proposal\" "
                    "field — all 20 citizens vote on it today.")
    elif laws_now:
        asm_note = ("Only the Constitutional Assembly can pass laws: to add or change a rule, use the \"proposal\" "
                    "field (the town votes on it today).")
    else:
        asm_note = ""
    system = ("You are %s, %d, %s in Dashpur — a small Indian market town. Stay fully in character: "
              "you are this person, not an AI assistant. Reply with ONLY one JSON object." % (
                  c["name"], c["age"], c["profession"]))
    user = f"""It is the morning of Day {d} in Dashpur.

YOU: {c['name']}, {c['age']}, {c['profession']}
PERSONALITY: {c.get('personality', '')}
GOALS: this week — {c['goals'].get('short', '')}; this year — {c['goals'].get('long', '')}
MONEY: {money_str(c.get('money', 0))} in hand, daily income ~{money_str(c.get('daily_income', 0))} · influence {c.get('influence', 4)}/10 · mood: {c.get('mood', 'neutral')}
WHO MATTERS TO YOU:
{rel_text(c, byid)}
WHAT YOU REMEMBER:
{mem_txt}

TOWN RIGHT NOW ({state_line(w)})
LAWS IN FORCE: {laws_text(w)}{pend_txt}
{asm_note}
RECENT NEWS:
{last_news(w)}

YOU ARE FREE. You are a citizen of Dashpur, not a script: you choose your own goal, you speak, you act, you may propose laws.
WHAT DO YOU DO TODAY? Pick ONE concrete action, in character, that moves toward your goals — or choose to do nothing.
You may also:
- send a short message to one of your targets (field "message");
- set yourself a new weekly goal (field "goal_update");
- propose a new town law for the Constitutional Assembly to vote on (field "proposal").
Examples: raise/lower a price, complain or argue with someone, gossip, lend or demand money, hire or fire, publish a story, protest, strike a deal, help someone, work extra, invest, visit someone, propose a law.

Return ONLY this JSON (exact keys):
{{"thought":"1-2 sentences in your own voice","action":"what you do today, max 20 words","type":"price_change|proposal|vote|complaint|gossip|deal|work|meet|protest|publish|enforce|invest|help|other","targets":["cXX"],"expected_effect":"what you hope will happen","memory":"one line to remember today","message":"optional one-line message to a target, else empty","goal_update":"optional new weekly goal, else empty","proposal":"optional text of a new town law you propose, else empty"}}"""
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _resolve_targets(targets, chars):
    """Accept c01, name, first name, cName, cFullName ... and return valid ids."""
    names = {}
    for cc in chars:
        fn = cc["name"].split()[0].lower()
        names[cc["id"].lower()] = cc["id"]
        names[cc["name"].lower()] = cc["id"]
        names[cc["name"].lower().replace(" ", "")] = cc["id"]
        names[fn] = cc["id"]
        names["c" + fn] = cc["id"]
        names["c" + cc["name"].lower().replace(" ", "")] = cc["id"]
    out = []
    for t in targets:
        k = str(t).strip().lower()
        k2 = k.replace(" ", "").replace("_", "")
        cid = names.get(k) or names.get(k2)
        if cid and cid not in out:
            out.append(cid)
    return out[:4]


def get_decision(c, w, byid, d):
    msgs = decision_prompt(c, w, byid, d)
    for attempt in range(2):
        txt = llm.chat(msgs, temperature=0.9 if attempt == 0 else 0.4, max_tokens=900, max_wait=900)
        data = llm.parse_json(txt)
        if isinstance(data, dict) and data.get("action"):
            typ = str(data.get("type", "other")).strip().lower()
            if typ not in VALID_TYPES:
                typ = "other"
            targets = data.get("targets") or []
            if isinstance(targets, str):
                targets = [targets]
            targets = _resolve_targets(targets, list(byid.values()))
            return {"id": c["id"], "name": c["name"], "type": typ,
                    "thought": str(data.get("thought", ""))[:400],
                    "action": str(data.get("action", ""))[:300],
                    "targets": targets,
                    "expected_effect": str(data.get("expected_effect", ""))[:300],
                    "memory": str(data.get("memory", ""))[:250],
                    "message": str(data.get("message", ""))[:250],
                    "goal_update": str(data.get("goal_update", ""))[:200],
                    "proposal": str(data.get("proposal", ""))[:240]}
        msgs = msgs + [{"role": "assistant", "content": txt[:2000]},
                       {"role": "user", "content": "That was not a single valid JSON object. Reply ONLY with the JSON object now."}]
    return {"id": c["id"], "name": c["name"], "type": "work", "thought": "(kept quiet today)",
            "action": "went about the usual routine quietly", "targets": [], "expected_effect": "",
            "memory": "An ordinary day.", "message": "", "goal_update": "", "proposal": ""}


def vote_prompt(c, w, proposals, d, byid):
    mem = c.get("memories", [])
    mem_txt = "\n".join("- " + m for m in mem[-5:]) if mem else "- " + "; ".join(c.get("core_memory", []) or ["New in town, curious."])
    pl = "\n".join('- %s (proposed by %s): "%s"' % (
        p["id"], byid.get(p.get("by"), {}).get("name", p.get("by", "?")), p["text"]) for p in proposals)
    system = ("You are %s, %d, %s in Dashpur — a small Indian market town. Stay fully in character: "
              "you are this person, not an AI assistant. You are voting in the town's Constitutional "
              "Assembly. Reply with ONLY one JSON object." % (c["name"], c["age"], c["profession"]))
    user = f"""Day {d} in Dashpur. The Constitutional Assembly is voting on these proposed laws:

{pl}

You are {c['name']}. With your own personality, goals and memories, vote on EVERY proposal: YES, NO or ABSTAIN — with a 3-8 word reason in your own voice.
WHAT YOU REMEMBER:
{mem_txt}

Return ONLY this JSON: {{"votes":[{{"id":"L1","vote":"YES","reason":"..."}}]}}"""
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def get_votes(c, w, proposals, d, byid):
    msgs = vote_prompt(c, w, proposals, d, byid)
    want = [p["id"] for p in proposals]
    for attempt in range(2):
        txt = llm.chat(msgs, temperature=0.7 if attempt == 0 else 0.3, max_tokens=900, max_wait=900)
        data = llm.parse_json(txt)
        if isinstance(data, dict) and isinstance(data.get("votes"), list):
            out = {}
            for v in data["votes"]:
                if not isinstance(v, dict):
                    continue
                pid = str(v.get("id", "")).upper().strip()
                if pid in want:
                    vv = str(v.get("vote", "")).strip().lower()
                    if vv not in ("yes", "no", "abstain"):
                        vv = "abstain"
                    out[pid] = {"vote": vv, "reason": str(v.get("reason", ""))[:140]}
            if out:
                return out
        msgs = msgs + [{"role": "assistant", "content": txt[:1500]},
                       {"role": "user", "content": "Reply ONLY with the JSON object {\"votes\":[...]} now."}]
    return {}


def referee_prompt(w, chars, actions, d, assembly_notes=""):
    byid = {c["id"]: c for c in chars}
    lines = []
    for a in actions:
        c = byid[a["id"]]
        tgt = ", ".join(byid.get(t, {}).get("name", t) for t in a["targets"]) or "-"
        extra = ""
        if a.get("message"):
            extra += "; says: \"%s\"" % a["message"]
        if a.get("proposal"):
            extra += "; proposes law: \"%s\"" % a["proposal"]
        if a.get("goal_update"):
            extra += "; sets a new goal: \"%s\"" % a["goal_update"]
        lines.append('%s %s [%s]: "%s" (targets: %s; hopes: %s%s)' % (
            a["id"], c["name"], a["type"], a["action"], tgt, a.get("expected_effect", ""), extra))
    acts = "\n".join(lines)
    asm_txt = assembly_notes.strip() or "(no Constitutional Assembly vote today)"
    system = ("You are the Town Clerk of Dashpur — neutral narrator, accountant and referee of a small Indian "
              "market town. You record what citizens do, resolve conflicts sensibly, and keep the numbers "
              "consistent. Reply with ONLY one JSON object.")
    user = f"""STATE at start of Day {d}: {state_line(w)}
LAWS IN FORCE: {laws_text(w)}
TODAY'S CONSTITUTIONAL ASSEMBLY RESULT:
{asm_txt}
RECENT NEWS: {last_news(w)}

TODAY'S ACTIONS BY THE 20 CITIZENS:
{acts}

Now resolve Day {d}.
- Apply reasonable consequences in the town numbers (don't inflate small acts; ±1..8 for indices, price moves in rupees).
- Do NOT create laws yourself (laws_add must be []): the only laws are those the citizens passed in the Constitutional Assembly. Existing LAWS and laws just passed are binding — breaches can be offences and should have consequences.
- Citizens are free: they may act, speak, set goals and propose laws; treat their actions seriously and fairly.
- Write 4-7 short headlines for the town newspaper (simple English/with a little local flavour).
- Give EVERY citizen a private result line (what actually happened to them / for them), a money_delta in rupees (numbers, can be 0 or negative) and a mood.

Return ONLY this JSON (exact keys):
{{"day_summary":"2-3 sentence story of the day","news":["headline", "..."],"world_changes":{{"prices":{{"wheat_kg":0,"rice_kg":0,"milk_litre":0,"tea_cup":0,"veggie_basket":0,"auto_fare":0,"shop_rent_month":0}},"happiness":0,"trust_council":0,"tension":0,"treasury":0}},"laws_add":[],"results":[{{"id":"c01","result":"1-2 sentences","money_delta":0,"mood":"neutral"}}]}}"""
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def get_referee(w, chars, actions, d, assembly_notes=""):
    msgs = referee_prompt(w, chars, actions, d, assembly_notes)
    for attempt in range(2):
        txt = llm.chat(msgs, temperature=0.4 if attempt == 0 else 0.2, max_tokens=4000, max_wait=1200)
        data = llm.parse_json(txt)
        if isinstance(data, dict) and "day_summary" in data:
            return data
        msgs = msgs + [{"role": "assistant", "content": txt[:2000]},
                       {"role": "user", "content": "That was not valid JSON. Reply ONLY with the JSON object now."}]
    return {"day_summary": "A quiet day in Dashpur.", "news": [], "world_changes": {}, "laws_add": [], "results": []}


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def apply_day(w, chars, actions, ref, d):
    byid = {c["id"]: c for c in chars}
    ch = ref.get("world_changes") or {}
    for k, dv in (ch.get("prices") or {}).items():
        if k in w["prices"]:
            try:
                w["prices"][k] = max(1, int(round(w["prices"][k] + float(dv))))
            except Exception:
                pass
    for k in ("happiness", "trust_council", "tension"):
        try:
            w["indices"][k] = clamp(int(round(w["indices"][k] + float(ch.get(k, 0)))), 0, 100)
        except Exception:
            pass
    try:
        w["treasury"] = int(w["treasury"] + float(ch.get("treasury", 0)))
    except Exception:
        pass
    # NOTE: laws now come only from the Constitutional Assembly (run_day), never from the referee.

    results = {}
    for r in ref.get("results") or []:
        if isinstance(r, dict) and r.get("id") in byid:
            results[r["id"]] = r
    act_by = {a["id"]: a for a in actions}
    for c in chars:
        a = act_by.get(c["id"], {"action": "did nothing", "memory": "A slow day."})
        r = results.get(c["id"], {})
        try:
            c["money"] = int(c.get("money", 0) + float(r.get("money_delta", 0) or 0))
        except Exception:
            pass
        mood = str(r.get("mood", "")).strip().lower()
        if mood in MOODS:
            c["mood"] = mood
        res_txt = str(r.get("result", "Nothing much came of it.")).strip()
        mem = "[Day %d] You %s → %s" % (d, a.get("action", ""), res_txt)
        c.setdefault("memories", []).append(mem)
        if str(a.get("goal_update", "")).strip():
            c.setdefault("goals", {})["short"] = str(a["goal_update"]).strip()[:200]
            c["memories"].append("[Day %d] You set yourself a new goal: %s" % (d, str(a["goal_update"]).strip()[:200]))
        a["result"] = res_txt
        a["money_delta"] = r.get("money_delta", 0)

    # direct messages between citizens become memories of the person addressed
    for a in actions:
        msg = str(a.get("message", "")).strip()
        if not msg:
            continue
        src = byid.get(a["id"]) or {}
        names = []
        for t in a.get("targets") or []:
            o = byid.get(t)
            if o and o["id"] != a["id"]:
                o.setdefault("memories", []).append("[Day %d] %s told you: %s" % (d, src.get("name", "Someone"), msg))
                names.append(o["name"].split()[0])
        if names:
            c = byid.get(a["id"])
            if c is not None:
                c.setdefault("memories", []).append("[Day %d] You said to %s: %s" % (d, ", ".join(names), msg))

    # public record
    entry = {"day": d, "summary": str(ref.get("day_summary", "")).strip(),
             "headlines": [str(h).strip() for h in (ref.get("news") or [])][:8],
             "actions": [{k: a.get(k) for k in ("id", "name", "type", "action", "targets", "expected_effect",
                                                "result", "message", "goal_update", "proposal")} for a in actions]}
    entry["state"] = {"indices": dict(w["indices"]), "prices": dict(w["prices"])}
    w["news"].append(entry)
    w["day"] = d
    return entry


CHRON_HEADER = ("# 📜 Dashpur — Chronicle of the AI Nagar\n\n"
                "*20 autonomous citizens · one small market town · decisions by DeepSeek V4.1 Flash (OpenCode Go)*\n\n")


def append_chronicle(entry, w, chars):
    if not os.path.exists(CHRONICLE):
        open(CHRONICLE, "w").write(CHRON_HEADER)
    byid = {c["id"]: c for c in chars}
    lines = ["\n## Day %d — %s\n" % (entry["day"], entry["summary"]), ""]
    for h in entry["headlines"]:
        lines.append("- 📰 " + h)
    asm = entry.get("assembly") or {}
    for r in asm.get("results") or []:
        lines.append("- 🏛️ Assembly %s “%s” (%d YES – %d NO, %d abstain)" % (
            "PASSED" if r.get("passed") else "rejected", r.get("text", ""), r.get("yes", 0), r.get("no", 0), r.get("abstain", 0)))
    lines.append("")
    lines.append("**Among the citizens:**")
    for a in entry["actions"]:
        if a.get("type") in ("work", "other"):
            continue
        c = byid.get(a.get("id"), {})
        lines.append("- **%s** (%s): %s *→ %s*" % (a.get("name"), c.get("profession", ""), a.get("action"), a.get("result", "")))
    lines.append("")
    laws = w.get("laws") or []
    lines.append("**Laws now in force:** " + ("; ".join(laws) if laws else "(none yet)"))
    lines.append("")
    lines.append("_Town: happiness %d/100 · trust in council %d/100 · tension %d/100 · prices wheat ₹%d, tea ₹%d, auto ₹%d_" % (
        w["indices"]["happiness"], w["indices"]["trust_council"], w["indices"]["tension"],
        w["prices"]["wheat_kg"], w["prices"]["tea_cup"], w["prices"]["auto_fare"]))
    lines.append("")
    with open(CHRONICLE, "a") as f:
        f.write("\n".join(lines) + "\n")


def run_day():
    world, chars = load()
    if world["day"] >= 50:
        print("The simulation has reached Day 50.")
        return
    d = world["day"] + 1
    byid = {c["id"]: c for c in chars}
    print("=== Day %d — calling 20 autonomous citizens..." % d, flush=True)
    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=2) as ex:
        actions = list(ex.map(lambda c: get_decision(c, world, byid, d), chars))
    print("  decisions in %.0fs" % (time.time() - t0), flush=True)
    for a in actions:
        print("  %s %-16s [%s] %s" % (a["id"], a["name"].split()[0], a["type"], a["action"][:90]), flush=True)

    # ---------------- Constitutional Assembly (Constitution from below) ----------------
    asm = world.setdefault("assembly", {"opened": d, "pending": [], "history": [], "next_id": 1})
    asm.setdefault("pending", [])
    asm.setdefault("history", [])
    asm.setdefault("next_id", 1)
    existing = set(x.lower() for x in (world.get("laws") or [])) | set(p["text"].lower() for p in asm["pending"])
    for a in actions:
        prop = str(a.get("proposal", "")).strip()
        if prop and len(prop) > 6 and prop.lower() not in existing:
            pid = "L%d" % asm["next_id"]
            asm["next_id"] += 1
            asm["pending"].append({"id": pid, "by": a["id"], "text": prop, "day": d})
            existing.add(prop.lower())

    assembly_notes = ""
    snapshot = list(asm["pending"])
    votes_raw = {}
    decided = []
    if snapshot:
        print("  🏛️ Assembly: %d proposal(s) — 20 citizens vote..." % len(snapshot), flush=True)
        tv = time.time()
        with cf.ThreadPoolExecutor(max_workers=2) as ex:
            all_votes = list(ex.map(lambda c: get_votes(c, world, snapshot, d, byid), chars))
        for c, vv in zip(chars, all_votes):
            votes_raw[c["id"]] = vv
        print("  votes in %.0fs" % (time.time() - tv), flush=True)
        for p in snapshot:
            yes = no = abst = 0
            for cid, vv in votes_raw.items():
                v = (vv.get(p["id"]) or {}).get("vote", "abstain")
                if v == "yes":
                    yes += 1
                elif v == "no":
                    no += 1
                else:
                    abst += 1
            total = yes + no + abst
            passed = (total >= 10 and yes > no)
            rec = dict(p)
            rec.update({"yes": yes, "no": no, "abstain": abst, "passed": passed, "decided_day": d})
            asm["history"].append(rec)
            decided.append(rec)
            if passed:
                low = [x.lower() for x in world.get("laws", [])]
                if p["text"].lower() not in low:
                    world.setdefault("laws", []).append(p["text"])
                print("    ✅ PASSED %s (%d–%d, %d abstain): %s" % (p["id"], yes, no, abst, p["text"][:90]), flush=True)
            else:
                print("    ❌ rejected %s (%d–%d, %d abstain): %s" % (p["id"], yes, no, abst, p["text"][:90]), flush=True)
        asm["pending"] = []
        assembly_notes = "\n".join(
            "- %s: %s → %s (YES %d / NO %d / abstain %d)" % (h["id"], h["text"],
                                                              "PASSED — now a law" if h["passed"] else "rejected",
                                                              h["yes"], h["no"], h["abstain"]) for h in decided)

    print("  calling town clerk (referee)...", flush=True)
    ref = get_referee(world, chars, actions, d, assembly_notes)
    entry = apply_day(world, chars, actions, ref, d)
    entry["assembly"] = {"decided_day": d,
                         "results": [{k: h.get(k) for k in ("id", "by", "text", "yes", "no", "abstain", "passed")} for h in decided]}
    os.makedirs(LOG_DIR, exist_ok=True)
    json.dump({"day": d, "actions": actions, "referee": ref, "assembly": {"votes": votes_raw, "decided": decided}},
              open(os.path.join(LOG_DIR, "day_%02d.json" % d), "w"), ensure_ascii=False, indent=1)
    save(world, chars)
    append_chronicle(entry, world, chars)
    print("  SUMMARY: %s" % entry["summary"], flush=True)
    for h in entry["headlines"]:
        print("    • %s" % h, flush=True)
    try:
        import render
        render.render()
    except Exception as e:
        print("  (render skipped: %r)" % e)
    print("=== Day %d done (%.0fs)" % (d, time.time() - t0), flush=True)


def reset():
    from roster import CITY
    json.dump(CITY, open(WORLD_FILE, "w"), ensure_ascii=False, indent=1)
    print("world.json reset to Day 0")


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "day"
    if cmd == "reset":
        reset()
    elif cmd == "run":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 1
        for _ in range(n):
            run_day()
    else:
        run_day()


if __name__ == "__main__":
    main()
