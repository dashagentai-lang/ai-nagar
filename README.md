# Dashpur — AI Nagar

A small virtual town (Dashpur, 1,200 residents) with **20 autonomous AI citizens** — each has a
personality, profession, goals, money, relationships and memories. Every simulated day each
citizen chooses one action; a “town clerk” referee applies the outcomes to the town —
happiness, trust in council, tension, treasury, prices (wheat, rice, milk, tea, veggies,
auto fare), laws, and writes *The Dashpur Times*.

**Live dashboard:** https://dashagentai-lang.github.io/ai-nagar/

## How it runs in the cloud (no laptop needed)

- GitHub Actions workflow `.github/workflows/day.yml` runs `python sim.py run 1`
  (one simulated day ≈ 1–2 min), then commits the new state (`world.json`, `characters.json`,
  `days/`, `chronicle.md`, `city.html`, `data.json`).
- **30-min trigger:** a Google Apps Script project **Dashpur tick** (script.google.com) calls
  `dashpurTick()` every 30 minutes → `POST .../actions/workflows/day.yml/dispatches` (HTTP 204).
  GitHub's own `schedule:` (`*/30`) stays as a backup only — on new/small repos GitHub fires it
  hours late. (If the gh token is revoked, update the `TOKEN` constant in the script.)
- The workflow stops advancing after **Day 50**.
- LLM: **DeepSeek V4.1 Flash** — **OpenCode Go is default** (`OPENCODE_API_KEY` secret; model `deepseek-v4.1-flash`); **FlyRouter free is fallback** (`FLYROUTER_API_KEY` secret, `.key` locally; model `deepseek-v4.1-flash-1214-free`). If FlyRouter returns 401/402/403 it is skipped for that run. (FlyRouter's free promo ended 25 Dec 2026; with no credit its API answers 402, so today OpenCode Go is the working provider.)
- Dashboard: static, self-contained `city.html` served by GitHub Pages from `main`.
  It polls `data.json` every 5 s, so the town updates live without reloading.
- Manual run: Actions tab → “Dashpur — run a day” → Run workflow.

## Files

| File | Purpose |
|---|---|
| `sim.py` | simulation engine — runs a day (citizens → referee → world changes) |
| `llm.py` | LLM client (OpenCode Go / FlyRouter fallback) |
| `render.py` | builds `city.html` + `data.json` (self-contained dashboard) |
| `roster.py`, `seed.py`, `regen.py` | town + 20 character definitions & seeding |
| `world.json` | current town state (day, prices, indices, laws, news) |
| `characters.json` | 20 citizens: personality, goals, money, relationships, memories |
| `days/day_NN.json` | full log of each simulated day (actions, referee, results) |
| `chronicle.md` | human-readable story so far |
| `city.html`, `data.json`, `index.html` | the live dashboard |
| `auto_loop.py` | optional local loop runner (laptop use) |

## Autonomous citizens — and the Constitution (from Day 18)

- Every day all **20 citizens act freely**: each chooses its own action in free text (no fixed script), may send a **message** to another citizen, may set a **new goal** for itself (`goal_update`), and may **propose a law** (`proposal`).
- **Constitution from below**: from Day 18 the old Municipal Act was repealed and the town has **no laws** except those its own citizens pass. The Constitutional Assembly meets every day: every proposal is put to a vote of all 20 citizens (YES / NO / ABSTAIN with a reason). A law **passes with ≥10 votes cast and YES > NO**, and is then binding in the town (the referee must respect it).
- The referee only arbitrates consequences — it can no longer create laws (`laws_add` is always empty).
- `world.json` → `assembly` keeps `pending`, `history` (day, text, by, yes/no/abstain, passed) and the next law id.

