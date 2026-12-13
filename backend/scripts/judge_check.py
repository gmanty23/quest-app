"""Milestone 4 J0 (DECISIONS #148): can we trust the AI judge of the harness tests? A human labels a blind sample.

24 shown cards from the stored H1 boards (one per case × arm: harness / no research / direct; run and card drawn with a
fixed seed). The human answers the judge's four questions per card (works in rain, social level 1-3, cost tier,
the interest it serves) on a published page without seeing the judge's labels; `score` compares the two (agreement,
Cohen's κ) and, for harness cards, the writer's own tags too.

    cd backend
    python scripts/judge_check.py build                     # sample + docs/live_runs/harness/j0/rate.html (free)
    python scripts/judge_check.py score <ratings.json>      # docs/LIVE_JUDGE_CHECK_REPORT.md
ratings.json: {"rater": "...", "answers": {"<card id>": {"indoor": true, "social": 1, "cost": "free", "interest": "..."}}}
(one object, or a list of them for several raters: human-human κ is added).
"""
from __future__ import annotations

import argparse
import html
import json
import random
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
BACKEND = SCRIPTS.parent
REPO = BACKEND.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(SCRIPTS))

HARNESS = REPO / "docs" / "live_runs" / "harness"
OUT = HARNESS / "j0"
REPORT = REPO / "docs" / "LIVE_JUDGE_CHECK_REPORT.md"
SEED = 148
ARMS = ("harness", "noresearch", "direct")


def sample() -> list[dict]:
    from harness_eval import load_boards, shown_cards

    cases = {c["id"]: c for c in json.loads((HARNESS / "cases.json").read_text())}
    boards = load_boards(HARNESS / "boards.jsonl")
    rng = random.Random(SEED)
    out = []
    for cid in sorted(cases):
        for arm in ARMS:
            pool = [(b, c) for b in boards if b["case"] == cid and b["arm"] == arm and b["ok"]
                    for c in shown_cards(b) if c["id"] in b.get("labels", {})]
            b, c = rng.choice(pool)
            case = cases[cid]
            out.append({"id": f"{cid}-{arm}-r{b['run']}-{c['id']}", "case": cid, "arm": arm, "city": case["city"].title(),
                        "interests": [*case["favourites"], *case["probes"]], "title": c["title"], "place": c["place"],
                        "description": c["description"], "judge": b["labels"][c["id"]],
                        "writer": {"indoor": c.get("tag_indoor"), "social": c.get("tag_social"), "cost": c.get("tag_cost")}})
    rng.shuffle(out)  # the page order mixes arms and cases
    return out


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Judge check: label 24 cards</title>
<meta name="claude:search" content="A short blind labelling form: one activity card at a time, four one-click questions each (works in rain, social level, cost, which interest it serves), with a progress bar. Answers are saved for comparison with an AI judge. A rating sheet or annotation tool.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@100..125,400..800&display=swap" rel="stylesheet">
<style>
:root{color-scheme:light dark;--bg:light-dark(#fff,#0e0e0e);--ink:light-dark(#111,#f2f2f2);--mut:light-dark(#666,#a5a5a5);--line:light-dark(#ddd,#333);--red:#e4002b;--sel:light-dark(#111,#f2f2f2);--selink:light-dark(#fff,#111)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 Archivo,system-ui,sans-serif;overflow-x:clip}
main{max-width:760px;margin:0 auto;padding:20px 16px 48px}
header{border-top:6px solid var(--ink);padding-top:12px}
h1{font-size:34px;line-height:1.05;font-stretch:112%;font-weight:800;margin:0 0 6px}
.lead{color:var(--mut);margin:0 0 14px}
.bar{height:10px;background:var(--line)}.bar i{display:block;height:100%;background:var(--red);width:0}
.count{display:flex;justify-content:space-between;font-size:14px;color:var(--mut);margin:6px 0 18px}
.card{border-top:2px solid var(--ink);padding-top:14px}
.n{font-size:56px;font-weight:800;font-stretch:112%;line-height:1;color:var(--red)}
.title{font-size:24px;font-weight:700;line-height:1.2;margin:6px 0 2px}
.place{color:var(--mut);margin:0 0 8px}
.desc{margin:0 0 18px}
fieldset{border:0;border-top:1px solid var(--line);margin:0;padding:12px 0}
legend{font-weight:700;padding:0;margin-bottom:8px}
.hint{display:block;font-weight:400;color:var(--mut);font-size:14px}
.opts{display:flex;flex-wrap:wrap;gap:8px}
button{font:inherit;font-size:16px;min-height:44px;padding:8px 14px;border:1.5px solid var(--ink);background:transparent;color:var(--ink);cursor:pointer}
button[aria-pressed=true]{background:var(--sel);color:var(--selink)}
button:focus-visible{outline:3px solid var(--red);outline-offset:2px}
.nav{display:flex;gap:8px;justify-content:space-between;margin-top:16px;flex-wrap:wrap}
.done{border-top:2px solid var(--ink);padding-top:14px}
.status{font-size:14px;color:var(--mut);margin-top:10px}
textarea{width:100%;height:90px;font:13px/1.4 monospace;background:transparent;color:var(--ink);border:1px solid var(--line)}
</style></head><body><main>
<header><h1>Is the AI judge right?</h1>
<p class="lead">Label each card the way the judge had to. Blind: you do not see its answers. About 25 seconds a card; it moves on by itself when the four answers are in.</p></header>
<div class="bar"><i id="bar"></i></div><div class="count"><span id="count"></span><span id="save"></span></div>
<section id="view"></section>
<p class="status" id="status"></p>
</main>
<script id="data" type="application/json">__DATA__</script>
<script>
{
const cards = JSON.parse(document.getElementById('data').textContent);
const KEY = 'j0-answers-v1';
let ans = {}; try { ans = JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) {}
let i = Math.max(0, cards.findIndex(c => !complete(ans[c.id]))); if (i < 0) i = cards.length;
let docRef = null, saving = false, again = false;
const esc = s => String(s).replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
function complete(a) { return a && a.indoor !== undefined && a.social && a.cost && a.interest; }
const Q = [
  {k:'indoor', q:'Works in heavy rain?', h:'Mostly indoors or under a roof.', o:[[true,'Yes'],[false,'No']]},
  {k:'social', q:'Social level it needs', h:'1 = alone and quiet (buying a ticket or pointing to order is still 1) · 2 = some interaction is part of it (asking a vendor, a tasting at a counter, a short guided visit) · 3 = talking to strangers, performing, joining a group or class.', o:[[1,'1 Observer'],[2,'2 Explorer'],[3,'3 Connector']]},
  {k:'cost', q:'Cost per person', h:'budget = under about 10 USD · mid = 10–40 · high = over 40.', o:[['free','Free'],['budget','Budget'],['mid','Mid'],['high','High']]},
  {k:'interest', q:'Which ONE listed interest does it really serve?', h:'"None" when the link is missing or only nominal (a famous sight with the interest name pasted on).', o:null},
];
function render() {
  document.getElementById('bar').style.width = (100 * cards.filter(c => complete(ans[c.id])).length / cards.length) + '%';
  document.getElementById('count').textContent = cards.filter(c => complete(ans[c.id])).length + ' of ' + cards.length + ' labelled';
  const v = document.getElementById('view');
  if (i >= cards.length) {
    v.innerHTML = '<div class="done"><p class="title">Done, thank you.</p><p class="desc">' + (docRef ? 'Your answers are saved; Claude can read them now.' : 'Saving to the page failed: press Copy and paste the text into the chat.') + '</p><div class="nav"><button id="back">Back to the last card</button><button id="copy">Copy answers</button></div><textarea id="out" readonly></textarea></div>';
    document.getElementById('out').value = JSON.stringify({rater: 'owner', answers: ans});
    document.getElementById('back').onclick = () => { i = cards.length - 1; render(); };
    document.getElementById('copy').onclick = async () => { try { await navigator.clipboard.writeText(document.getElementById('out').value); document.getElementById('copy').textContent = 'Copied'; } catch (e) { document.getElementById('out').select(); } };
    return;
  }
  const c = cards[i], a = ans[c.id] || {};
  const opts = q => (q.o || [...c.interests.map(x => [x, x]), ['none', 'None']]).map(([val, lab]) =>
    '<button data-k="' + q.k + '" data-v="' + esc(JSON.stringify(val)) + '" aria-pressed="' + (a[q.k] === val) + '">' + esc(lab) + '</button>').join('');
  v.innerHTML = '<article class="card"><div class="n">' + (i + 1) + '</div><p class="title">' + esc(c.title) + '</p><p class="place">' + esc(c.place) + ' · ' + esc(c.city) + '</p><p class="desc">' + esc(c.description) + '</p>' +
    Q.map(q => '<fieldset><legend>' + esc(q.q) + '<span class="hint">' + esc(q.h) + '</span></legend><div class="opts">' + opts(q) + '</div></fieldset>').join('') +
    '<div class="nav"><button id="prev"' + (i ? '' : ' disabled') + '>Previous</button><button id="next">' + (complete(a) ? 'Next' : 'Skip for now') + '</button></div></article>';
  v.querySelectorAll('button[data-k]').forEach(b => b.onclick = () => {
    const cur = ans[c.id] = {...(ans[c.id] || {})};
    cur[b.dataset.k] = JSON.parse(b.dataset.v); cur.t = new Date().toISOString();
    store();
    if (complete(cur)) { i = next(i); } render();
  });
  document.getElementById('prev').onclick = () => { i = Math.max(0, i - 1); render(); };
  document.getElementById('next').onclick = () => { i = next(i); render(); };
}
function next(k) { for (let j = k + 1; j < cards.length; j++) if (!complete(ans[cards[j].id])) return j; const f = cards.findIndex(c => !complete(ans[c.id])); return f < 0 || f === k ? cards.length : f; }
function store() {
  try { localStorage.setItem(KEY, JSON.stringify(ans)); } catch (e) {}
  flush();
}
async function flush() {
  if (!docRef) return;
  if (saving) { again = true; return; }
  saving = true;
  try { await docRef.set({answers: ans, n: Object.keys(ans).length}); document.getElementById('save').textContent = 'saved'; }
  catch (e) { document.getElementById('save').textContent = 'not saved to the page (Copy at the end)'; }
  saving = false; if (again) { again = false; flush(); }
}
async function connect() {
  try {
    const [db, user] = await Promise.all([window.claude?.use?.('db'), window.claude?.use?.('user')]);
    if (!db || !user) { document.getElementById('save').textContent = 'saved in this browser'; return; }
    const id = await user.id(); if (!id) return;
    const ref = db.doc('ratings/' + id);
    const t = new Promise(r => setTimeout(() => r(null), 10000));
    const snap = await Promise.race([ref.get(), t]);
    if (snap && snap.exists) { const remote = snap.data().answers || {}; for (const [k, v] of Object.entries(remote)) if (!complete(ans[k])) ans[k] = {...v}; }
    docRef = ref; document.getElementById('save').textContent = 'saved';
    if (Object.keys(ans).length && !(snap && !snap.metadata?.fromCache && JSON.stringify(snap.data()?.answers) === JSON.stringify(ans))) flush();
    if (i < cards.length && complete(ans[cards[i].id])) i = next(i - 1 < 0 ? -1 : i - 1);
    render();
  } catch (e) { document.getElementById('save').textContent = 'saved in this browser'; }
}
render();
connect();
}
</script></body></html>
"""


def build() -> Path:
    cards = sample()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "sample.json").write_text(json.dumps(cards, indent=1, ensure_ascii=False))
    blind = [{k: c[k] for k in ("id", "city", "interests", "title", "place", "description")} for c in cards]
    data = json.dumps(blind, ensure_ascii=False).replace("<", "\\u003c")
    (OUT / "rate.html").write_text(PAGE.replace("__DATA__", data))
    return OUT / "rate.html"


def norm(v):
    return v.strip().lower() if isinstance(v, str) else v


def score(raters: list[dict]) -> dict:
    from harness_eval import kappa

    cards = {c["id"]: c for c in json.loads((OUT / "sample.json").read_text())}
    out = {"raters": [], "fields": {}}
    first = raters[0]["answers"]
    for f in ("indoor", "social", "cost", "interest"):
        hj = [(norm(first[k][f]), norm(c["judge"][f])) for k, c in cards.items() if k in first and f in first[k]]
        hw = [(norm(first[k][f]), norm(c["writer"][f])) for k, c in cards.items()
              if k in first and f in first[k] and c["arm"] != "direct" and c["writer"].get(f) is not None] if f != "interest" else []
        d = {"n": len(hj), "agree_judge": round(sum(a == b for a, b in hj) / len(hj), 3) if hj else None, "kappa_judge": kappa(hj),
             "n_writer": len(hw), "agree_writer": round(sum(a == b for a, b in hw) / len(hw), 3) if hw else None,
             "kappa_writer": kappa(hw),
             "disagree": [{"id": k, "title": cards[k]["title"], "human": first[k][f], "judge": c["judge"][f]}
                          for k, c in cards.items() if k in first and f in first[k] and norm(first[k][f]) != norm(c["judge"][f])]}
        if f == "social":  # within one level: the rule that matters is "above the battery or not"
            d["within_one"] = round(sum(abs(a - b) <= 1 for a, b in hj) / len(hj), 3) if hj else None
        if len(raters) > 1:
            second = raters[1]["answers"]
            hh = [(norm(first[k][f]), norm(second[k][f])) for k in cards if k in first and k in second and f in first[k] and f in second[k]]
            d["kappa_human_human"], d["n_hh"] = kappa(hh), len(hh)
        out["fields"][f] = d
    out["raters"] = [r.get("rater", f"rater {i + 1}") for i, r in enumerate(raters)]
    return out


def report(s: dict) -> str:
    lab = {"indoor": "Works in rain (indoor)", "social": "Social level 1–3", "cost": "Cost tier", "interest": "Interest served"}
    L = ["# J0: does a human agree with the AI judge? (Milestone 4, TE-H)", "",
         "Generated by `backend/scripts/judge_check.py score` (DECISIONS #148). 24 shown cards from the H1 boards, one per case × arm "
         "(harness, no research, direct), drawn with a fixed seed; labelled blind by "
         f"{', '.join(s['raters'])} on the same four questions and rubric as `harness_judge.v2`. Writer = the card writer's own tags "
         "(what the app's code checks trust; harness arms only). κ = Cohen's kappa.", "",
         "| Label | cards | human = judge | κ human–judge | human = writer tag | κ human–writer |" + (" κ human–human |" if any("kappa_human_human" in d for d in s["fields"].values()) else ""),
         "|---|---:|---:|---:|---:|---:|" + ("---:|" if any("kappa_human_human" in d for d in s["fields"].values()) else "")]
    pct = lambda v: "–" if v is None else f"{v:.0%}"
    num = lambda v: "–" if v is None else f"{v:.2f}"
    for f, d in s["fields"].items():
        row = f"| {lab[f]} | {d['n']} | {pct(d['agree_judge'])} | {num(d['kappa_judge'])} | {pct(d['agree_writer'])} | {num(d['kappa_writer'])} |"
        if "kappa_human_human" in d:
            row += f" {num(d['kappa_human_human'])} |"
        L.append(row)
    if "within_one" in s["fields"].get("social", {}):
        L += ["", f"Social level within one step of the judge: {pct(s['fields']['social']['within_one'])}."]
    L += ["", "## Where the human and the judge disagree", ""]
    for f, d in s["fields"].items():
        for x in d["disagree"]:
            L.append(f"- {lab[f]}: \"{x['title']}\": human {x['human']}, judge {x['judge']}")
    L += ["", "## Reading it", "",
          "κ above about 0.6 is usually read as substantial agreement, 0.4–0.6 moderate. 24 cards give wide intervals: a check, "
          "not a validation study. One human rater unless a second is listed (no human–human κ then)."]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    sc = sub.add_parser("score")
    sc.add_argument("ratings")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        print(f"wrote {build()}")
        return 0
    data = json.loads(Path(a.ratings).read_text())
    raters = data if isinstance(data, list) else [data]
    s = score(raters)
    (OUT / "j0_summary.json").write_text(json.dumps(s, indent=1, ensure_ascii=False))
    REPORT.write_text(report(s))
    print(f"wrote {REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
