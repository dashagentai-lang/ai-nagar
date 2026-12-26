"""Seed Dashpur: write world.json and generate 20 citizen profiles via FlyRouter."""
import json
import os

import llm
from roster import CITY, ROSTER

HERE = os.path.dirname(os.path.abspath(__file__))
WORLD_FILE = os.path.join(HERE, "world.json")
CHARS_FILE = os.path.join(HERE, "characters.json")

SYSTEM = ("You are a novelist creating characters for Dashpur, a small Indian market town, "
          "for a social simulation. Write vivid, specific, conflicted people. "
          "Reply ONLY with a JSON array — no markdown, no commentary.")


def roster_text():
    return "\n".join("%s | %s | %d | %s" % c for c in ROSTER)


def ask_batch(batch):
    names = "\n".join("%s | %s | %d | %s" % c for c in batch)
    user = f"""TOWN: Dashpur — small Indian market town on the highway. Wheat ₹32/kg, rice ₹45/kg, milk ₹58/L, tea ₹15/cup, veggies ₹100/basket, auto fare ₹40, shop rent ₹4000/month. Average daily labour wage ₹450.

CITIZENS IN THIS BATCH:
{names}

For EACH of these {len(batch)} citizens write a character profile.
Rules:
- personality: 2-3 sentences, specific quirks, habits, contradictions (not generic).
- goals.short: a concrete goal for this week. goals.long: a dream for this year.
- money: cash in hand in rupees (shopkeeper ~8000, wholesaler ~30000, doctor ~20000, teacher ~4000, student ~800, pensioner ~3000).
- daily_income: typical daily earnings in rupees.
- influence: 1-10 standing in town (council chairperson 9, priest 7, journalist 5, student 2...).
- mood: one word (hopeful, worried, cheerful, tired, angry, proud, neutral).
- core_memory: 2 short vivid memories from their past.
- relationships: 4-6 entries: {{"to":"cXX","type":"supplier|rival|friend|family|customer|landlord|debtor|voter|colleague","affinity":-5..5,"note":"short"}} using IDs from the FULL roster below.
- Return ONLY a JSON array, one object per citizen, ids exactly as given:
[{{"id":"c01","personality":"...","goals":{{"short":"...","long":"..."}},"money":8000,"daily_income":650,"influence":5,"mood":"hopeful","core_memory":["...","..."],"relationships":[{{"to":"c02","type":"supplier","affinity":2,"note":"..."}}]}}]

FULL ROSTER (for relationships):
{roster_text()}
"""
    return llm.chat([{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
                    temperature=0.95, max_tokens=3500, max_wait=1200)


def main():
    json.dump(CITY, open(WORLD_FILE, "w"), ensure_ascii=False, indent=1)
    print("wrote world.json", flush=True)
    out = {}
    batches = [ROSTER[i:i + 5] for i in range(0, len(ROSTER), 5)]
    for bi, batch in enumerate(batches):
        ids = [c[0] for c in batch]
        for attempt in range(3):
            txt = ask_batch(batch)
            data = llm.parse_json(txt)
            if isinstance(data, dict):
                data = data.get("citizens") or data.get("characters") or list(data.values())
            if isinstance(data, list):
                for item in data:
                    if isinstance(item, dict) and item.get("id") in ids:
                        out.setdefault(item["id"], item)
            missing = [i for i in ids if i not in out]
            print("batch %d attempt %d -> have %d, missing %s" % (bi + 1, attempt + 1, len(out), missing), flush=True)
            if not missing:
                break
    citizens = []
    for cid, name, age, prof in ROSTER:
        p = out.get(cid, {})
        goals = p.get("goals") or {}
        citizens.append({
            "id": cid, "name": name, "age": age, "profession": prof,
            "personality": p.get("personality") or "Quiet, practical and observant.",
            "goals": {"short": goals.get("short") or "Get through the week comfortably",
                      "long": goals.get("long") or "A better life for the family"},
            "money": int(p.get("money") or 5000),
            "daily_income": int(p.get("daily_income") or 500),
            "influence": int(p.get("influence") or 4),
            "mood": p.get("mood") or "neutral",
            "core_memory": p.get("core_memory") or [],
            "relationships": p.get("relationships") or [],
            "memories": [],
        })
    json.dump({"citizens": citizens}, open(CHARS_FILE, "w"), ensure_ascii=False, indent=1)
    print("saved characters.json:", len(citizens), flush=True)


if __name__ == "__main__":
    main()
