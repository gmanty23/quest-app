// §1 Evaluation Objectives + §2 Technical Evaluation of the Milestone 4 report (DECISIONS #150).
// Numbers come from numbers.json (written by make_figures.py from the committed result files), so the text matches the
// supplement. Writes M4_REPORT_S1_S2.docx (A4, Times New Roman 12 pt everywhere, brief §E) and s1_s2.md (reviewable text).
//
//   python docs/report/make_figures.py          # quest env, from backend/: figures + numbers.json
//   NODE_PATH=<dir with node_modules/docx> node docs/report/build_s1_s2.js      (npm install docx)
const fs = require("fs");
const path = require("path");
const D = require("docx");

const HERE = __dirname;
const N = JSON.parse(fs.readFileSync(path.join(HERE, "numbers.json"), "utf8"));
const pct = (x, d = 0) => `${(100 * Number(x)).toFixed(d)} %`;
const f2 = (x) => Number(x).toFixed(2);
const f3 = (x) => Number(x).toFixed(3);

// ---- the numbers the text uses -------------------------------------------------------------------------------------
const H = N.harness.arms, G = N.harness.grounding, DEC = N.harness.decline, TAGS = N.harness.tags;
const L = N.learners, DM = L.direct.means, PH = L.direct.p_holm;
const SPL = L.split.al_entropy;
const bandits = ["bandit", "al_none", "al_random", "al_entropy", "al_thompson", "bandit_pairs"];
const bMin = Math.min(...bandits.map((k) => DM[k])), bMax = Math.max(...bandits.map((k) => DM[k]));
const bSig = bandits.filter((k) => PH[k] < 0.05).length;
const splitDiffs = bandits.map((k) => L.split[k].diff);
const PC = N.place.app, PS = N.place.strict;
const J0 = N.j0;
const pcBefore = N.place_before.real_right;

// ---- text model: [kind, ...] blocks; inline **bold** and *italic* -------------------------------------------------
const B = [];
const h1 = (t) => B.push(["h1", t]);
const h2 = (t) => B.push(["h2", t]);
const p = (t) => B.push(["p", t]);
const bl = (items) => B.push(["ul", items]);
const tbl = (cap, widths, rows) => B.push(["table", cap, widths, rows]);
const fig = (file, w, h, cap) => B.push(["fig", file, w, h, cap]);
const brk = () => B.push(["break"]);

// =====================================================================================================================
h1("1. Evaluation Objectives");
p("Quest Companion is an in-situ travel companion. It proposes short real-world *quests* (a mission at a real place), learns the traveller's taste from every accept, decline and rating, and adapts to the moment (rain, social battery, tiredness, budget). It is designed to give three advantages over asking a general chatbot: **(A1) trustworthy suggestions** (real places, hard rules kept, checkable facts); **(A2) personalisation that improves with use** while staying visible and editable (interests the user can keep, drop or restore); **(A3) context-awareness that does not mistake the moment for taste** (\"not now, it is raining\" is not \"I dislike parks\").");
p("We evaluate the three technical decisions behind these advantages. **(D1) The card-writer harness:** Wikipedia research in the prompt, strict JSON schemas, and deterministic code checks after the LLM (map lookup, hard rules, distance). **(D2) Learning in explicit plug-in learners** (a contextual bandit over interests with probe strategies, LLM rankers, and *fusion* of both) instead of letting the LLM read the history. **(D3) The split of situational from taste declines:** the LLM classifies a free-text reason; code decides what is learned. Research questions:");
bl([
  "**RQ1 (D1, A1).** Compared with direct prompting of the same model, does the harness produce cards that name real places, keep hard rules and state checkable facts, and at what cost?",
  "**RQ2 (D2, A2).** Which learning method best predicts the cards a traveller accepts, and does an explicit learner beat a strong LLM given the raw history?",
  "**RQ3 (D3, A3).** Is the situational/taste split necessary, and can the LLM classify free-text reasons reliably?",
  "**RQ4 (all).** Does the whole app behave as intended in realistic end-to-end scenarios (context shift, learning loop, stress), and where does it fail?",
]);

// =====================================================================================================================
h1("2. Technical Evaluation");
h2("2.1 Evaluation Tasks & Test Cases");
p("We evaluate three tasks (Table 1). The 15 test cases (6 from the team's first draft, 9 added) were fixed before the runs; Appendix A lists each with its input, expected output and result. The cases, inputs (e.g. place names, decline reasons) and the simulator were drafted with an AI assistant and checked by us; labels were written before the runs. Real runs are logged and cached, so every number can be rebuilt (supplement).");
tbl("Table 1. The three evaluated tasks.", [1500, 2700, 2700, 2738], [
  ["Task", "Input", "Expected output", "Test cases (App. A)"],
  ["**T1 Write cards** (LLM: GPT-5.6 Terra writes 12 cards; code keeps 6)", "5 interests, place, situation (rain, social battery 1–5, budget, distance), research sources", "Real, findable places; no hard rule broken; specific facts backed by a source", "8 frozen cases × 3 runs (typical, niche tastes, rain + battery 1, tired ≤ 1 km, budget, Tokyo); 52 place names (#1, 6–11)"],
  ["**T2 Learn the taste** (pick 3 exploit + 2 probe cards a board)", "History of accepts, declines and reasons", "High hit rate; hidden loves found; recovery after a taste change", "Simulated travellers with a hidden taste, 25 boards, 15 conditions; 40 free-text reasons (#4, 12–15)"],
  ["**T3 Whole app** (real API, real models)", "Scripted traveller stories", "Rules kept, gentle learning, no repeats, recovery", "S1 context shift, S2 learning loop, S3 stress; 3 runs each (#2, 3, 5)"],
]);

h2("2.2 Comparison Baselines");
p("For each decision we chose the strongest realistic alternative and ablations that isolate each component (Table 2). All approaches used the same frozen cases and facts; writers used the same model; learners played the same travellers and seeds.");
tbl("Table 2. Baselines and why we chose them.", [4500, 900, 4238], [
  ["Baseline", "Task", "Why / what we learn"],
  ["**Direct prompt**: same model and facts, one plain prompt, no research, no code checks", "T1, T3", "What a chatbot gives; the same model isolates the harness"],
  ["**Ablations**: prompt before the code checks; no research; place check off or one strict lookup", "T1", "Which component makes the difference"],
  ["**Direct-prompting learner**: GPT-5.6 Terra or Gemini Flash reads the whole history and scores the cards", "T2", "Strongest LLM-only alternative"],
  ["**Few-shot** and **chain-of-thought** rankers", "T2", "Other prompting strategies"],
  ["**Random board**, **static prior**, **oracle** (knows the hidden taste)", "T2", "Floor and ceiling (scores 0–100)"],
  ["**No split** (situational declines taught as dislikes); **keyword rule** for reasons", "T2", "Ablation of D3"],
]);

h2("2.3 Evaluation Metrics");
p(`Table 3 defines each metric. Cards are labelled by an **LLM judge** of another model family than the writer (Gemini 3.8 Flash, temperature 0, blind to the arm; rubric in Appendix B). To check the judge, one team member labelled 24 cards blind: on *works in rain* they agreed on ${pct(J0.indoor.agree_judge)} (Cohen's κ ${f2(J0.indoor.kappa_judge)}), so we trust it; on *social level* only ${pct(J0.social.agree_judge)} (κ ${f2(J0.social.kappa_judge)}), so social-level results are the judge's reading, not ground truth. Cost and interest labels were not human-checked.`);
tbl("Table 3. Metrics.", [2000, 5038, 2600], [
  ["Metric", "Definition", "Measured by"],
  ["Place found", "Card's place found by the map in the city", "Code (Photon / Nominatim)"],
  ["Rule violations", "Cards on the 3 rule cases breaking rain → indoor, social battery, budget or ≤ 1 km", "Code (distance); judge"],
  ["Grounding", "A card's factual claims stated by a research source (else unsupported or false)", "Judge with the sources"],
  ["Right spot", "Kept place ≤ 0.6 km from its hand-checked position", "Code vs labels"],
  ["Hit rate", "Shown cards the simulated traveller accepts, boards 6–25", "Simulator; Wilcoxon + Holm, bootstrap CI"],
  ["Taste τ; loves avoided", "Kendall τ of learned vs hidden taste; true loves that end \"avoided\"", "Simulator"],
  ["Reason accuracy", "Situational / taste label equals the label written before", "40 reasons × 3 runs"],
  ["Checks; cost", "17 pass/fail scenario checks written before; USD and seconds a board", "App state, judge, usage log"],
]);

h2("2.4 Results & Discussion");
p(`**RQ1: the harness (Fig. 1).** 8 cases × 3 runs × 3 arms. The harness shows only places the map finds (${pct(H.harness.found_rate)}); with the direct prompt ${pct(1 - H.direct.found_rate)} of cards point to a place we cannot locate. On the rule cases, shown cards break a hard rule ${pct(H.harness.violation_rate_rules)} of the time against ${pct(H.direct.violation_rate_rules)} for the direct prompt: code removes every outdoor card in rain and every card beyond 1 km (the direct prompt sent the tired traveller too far on 20 % of its cards). Research also helps the prompt itself: without it the prompt broke a rule on ${pct(H.noresearch_raw.violation_rate_rules)} of rule-case cards. Claims backed by a source rise from ${pct(G.direct.supported_of_claims)} to ${pct(G.harness.supported_of_claims)}, with 0 false claims (direct: ${G.direct.wrong}). The remaining 4 % are \"too social for battery 1\", where the writer's tag and the judge disagree (κ ${f2(TAGS.social.kappa)}). The harness does **not** change personalisation (off-interest cards 3–6 % in every arm) or headline sights (36–42 %), and it is the expensive option: the direct prompt is 3× cheaper ($${f3(H.direct.usd_per_board)} vs $${f3(H.harness.usd_per_board)} a board) and 2.4× faster (${Math.round(H.direct.latency_s)} s vs ${Math.round(H.harness.latency_s)} s).`);
fig("fig1_harness.png", 6.7, 2.5, "Figure 1. Card writer: direct prompt vs our prompt without research, before the code checks, and the app harness (shown cards). Rule violations: 3 rule cases. Facts: share of claims stated by a research source (judge).");
p(`The place check (52 names written before the run) keeps all 29 real names, ${PC.real_right} at the right spot (precision of exact places ${pct(PC.precision_exact)}); this test found a cache bug that had placed every Chinese name on one mailbox (${pcBefore}/29 before the fix). Its weakness is the reverse case: **11 of 12 invented names** are kept at an approximate, labelled position.`);
p(`**RQ2: learners (Fig. 2).** On the same 15 trips, every bandit beats direct prompting by ${f2(bMin - L.direct.mean)}–${f2(bMax - L.direct.mean)} in hit rate (${bSig} of 6 significant after Holm) and fusion by ${f2(DM.fusion - L.direct.mean)} (p = ${f3(PH.fusion)}). A strong LLM given the raw history (${f2(L.direct.mean)}) is no better than the static prior (${f2(DM.static)}), nor are few-shot or chain of thought; so the gain comes from the explicit memory of the bandit, not from model capacity. Fusion is the best recommender (${f2(DM.fusion)}, oracle ${f2(DM.oracle)}; on 40 trips ${f2(L.power_clean.mean)} vs ${f2(Math.min(...bandits.map((k) => L.power_clean.means[k])))}–${f2(Math.max(...bandits.map((k) => L.power_clean.means[k])))}) and finds a hidden love fastest (2.74 boards vs 2.92 for UCB), but under taste drift it is within ±0.01 of the bandits, costs $0.002 and ~3 s a board, and gives the same top 3 on only 65 % of repeated calls. Over six equally weighted criteria there is **no single winner**: the bandit with entropy probes leads with P(win) ${f2(L.weights.p_win)}, so it is the default; fusion is the choice when accuracy matters more than price.`);
fig("fig2_learners.png", 6.7, 3.4, "Figure 2. Hit rate of each learner minus direct prompting (GPT-5.6 Terra) on the same 15 simulated trips (boards 6–25), paired 95 % CI. Right of 0 = better. Blue: our learners.");
p(`**RQ3: the split (Fig. 3).** When half the declines are situational (1,025 trips per bandit), teaching them as dislikes lowers the hit rate by ${(100 * SPL.diff).toFixed(1)} points (95 % CI ${(100 * SPL.diff_ci[0]).toFixed(1)}–${(100 * SPL.diff_ci[1]).toFixed(1)}, p < 0.001; all six bandits ${(100 * Math.min(...splitDiffs)).toFixed(1)}–${(100 * Math.max(...splitDiffs)).toFixed(1)}), halves how well the learned taste ranks the true one (τ ${f2(SPL.tau_split)} → ${f2(SPL.tau_nosplit)}) and ends with ${pct(SPL.loves_avoided_nosplit)} of true loves marked \"avoided\" (${pct(SPL.loves_avoided_split)} with the split). The LLM labelled all 40 free-text reasons correctly in 3 of 3 runs, including typos, four other languages and mixed reasons; a keyword rule taught ${pct(DEC.keyword.situational_taught_as_taste)} of situational reasons as dislikes.`);
fig("fig3_split.png", 6.7, 1.75, "Figure 3. Simulated storm condition, default learner (bandit, entropy probes), with vs without the situational/taste split. The other five bandits are within 0.01.");
p("**RQ4: whole app (Table 4).** 12 of 17 checks pass in every run. The direct prompt did better on two S1 checks (below).");
tbl("Table 4. Scenario checks through the real app (3 runs each; the direct prompt was told the same S1 story).", [6700, 1600, 1338], [
  ["Check", "App", "Direct"],
  ["S1 rain: 0 outdoor cards; outdoor cards back after", "3/3; 3/3", "3/3; 3/3"],
  ["S1 abandoning a mission for dinner changes no interest", "3/3", "–"],
  ["S1 typed \"I don't like hiking\" removes hiking cards", "0/3 (fixed: 1/1)", "3/3"],
  ["S1 \"dinner in an hour\" gives short cards", "0/3", "mostly"],
  ["S2 5★ + \"more hidden food stalls\": θ 0.80 → 0.98, food interest suggested, next board 4/6 not food", "3/3", "–"],
  ["S3 30 declines: 0 repeated places, 6 cards a board, headline sights 9/18 → 2–5/12", "3/3", "–"],
  ["S3 after restore: ≥ 4/6 cards on restored / new interests", "1/3", "–"],
]);

p("**Failure cases.** (1) *A correct AI answer dropped by code:* the LLM read \"I don't like hiking\" correctly, but the route ignored it, so hiking stayed while the direct prompt dropped it (found by S1, fixed, re-run: 0 hiking cards). (2) *No time-window constraint:* a free-text time limit is only a soft hint and our time estimate is never below 63 min, so a chatbot handles \"I have an hour\" better. (3) *Invented places kept as approximate* (above): the soft check keeps 7 real places the map misses, at the price of passing on hallucinations. (4) *Unsourced facts:* 73 % of the harness's claims are not traceable to the research (unsupported, not false). (5) *Unreliable AI rankers:* the same prompt gives the same top 3 on only 60–70 % of repeats. (6) *LLM-simulated travellers are agreeable* (they accepted the random board more than the oracle's), so we dropped that test: LLM-as-user results need anchors before they are trusted.");
p("**Limitations.** The learner results come from simulated travellers whose taste follows our own model, which may favour bandit-like learners; they rank methods, they do not predict real acceptance. The AI learners played 15–40 trips (cost). One LLM judge labelled the cards, human-checked only on rain and social level (24 cards, one rater). Each harness case and scenario ran 3 times; most cases are in Taipei (one in Tokyo). The cases reflect our own (AI-assisted) idea of typical use; the user study (§3) tests it with people.");

// ---- appendix ------------------------------------------------------------------------------------------------------
brk();
h1("Appendix A. Test cases (not counted in the page limit)");
const A = JSON.parse(fs.readFileSync(path.join(HERE, "appendix_cases.json"), "utf8"));
tbl("Table A1. All 15 test cases (1–6 from the team's first draft, 7–15 added).", [500, 1900, 2000, 2000, 3238],
  [["#", "Case (kind)", "Input", "Expected output", "Result"], ...A.map((r) => [String(r[0]), r[1], r[2], r[3], r[4]])]);
h1("Appendix B. Judge rubric and human check");
p("The judge (prompt `harness_judge.v2`) sees each card with its place, the traveller's situation and interests, and returns: **indoor** (mostly indoors or under a roof, so it works in heavy rain); **social level** on the app's Social Battery scale (1 = Observer: alone and quiet, paying or ordering by pointing included; 2 = Explorer: some interaction, e.g. asking a vendor, a tasting at a counter; 3 = Connector: talking to strangers, performing, joining a group), \"too social\" when above the traveller's battery; **cost** (free; budget < 10 USD; mid 10–40 USD; high > 40 USD); **interest served** (the one interest the card really serves, or none when the link is only nominal). Grounding (`harness_grounding.v1`) labels each factual claim *supported*, *unsupported* or *contradicted* by the research sources shown to the writer.");
tbl("Table B1. Human check of the judge (one team member, 24 cards, one per case × arm, blind).", [3200, 2200, 1800, 2438], [
  ["Label", "Agreement", "Cohen's κ", "Use in the report"],
  ["Works in rain", pct(J0.indoor.agree_judge), f2(J0.indoor.kappa_judge), "Trusted (the judge is the stricter one)"],
  ["Social level", `${pct(J0.social.agree_judge)} (96 % within one step)`, f2(J0.social.kappa_judge), "The judge's reading, not ground truth"],
  ["Cost tier, interest", "not checked", "–", "The rater lacked local knowledge"],
]);

// =====================================================================================================================
// ---- rendering -----------------------------------------------------------------------------------------------------
const FONT = "Times New Roman";
const SZ = 24; // 12 pt everywhere (brief §E)
function runs(text, base = {}) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(new D.TextRun({ text: text.slice(last, m.index), font: FONT, size: SZ, ...base }));
    const t = m[0];
    if (t.startsWith("**")) out.push(new D.TextRun({ text: t.slice(2, -2), bold: true, font: FONT, size: SZ, ...base }));
    else if (t.startsWith("`")) out.push(new D.TextRun({ text: t.slice(1, -1), font: FONT, size: SZ, ...base }));
    else out.push(new D.TextRun({ text: t.slice(1, -1), italics: true, font: FONT, size: SZ, ...base }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(new D.TextRun({ text: text.slice(last), font: FONT, size: SZ, ...base }));
  return out;
}
const PW = 9638; // A4 width 11906 − 2 × 1134 (2 cm margins)
const border = { style: D.BorderStyle.SINGLE, size: 4, color: "999999" };
const borders = { top: border, bottom: border, left: border, right: border };
function table(widths, rows) {
  return new D.Table({
    width: { size: PW, type: D.WidthType.DXA }, columnWidths: widths,
    rows: rows.map((r, i) => new D.TableRow({
      tableHeader: i === 0, cantSplit: true,
      children: r.map((c, j) => new D.TableCell({
        borders, width: { size: widths[j], type: D.WidthType.DXA },
        shading: i === 0 ? { fill: "E8E8E8", type: D.ShadingType.CLEAR, color: "auto" } : undefined,
        margins: { top: 30, bottom: 30, left: 70, right: 70 },
        children: [new D.Paragraph({ spacing: { before: 0, after: 0, line: 240 }, children: runs(c, i === 0 ? { bold: true } : {}) })],
      })),
    })),
  });
}
const cap = (t, keepNext = false) => new D.Paragraph({ keepNext, spacing: { before: 60, after: 160 }, children: runs(t, { italics: true }) });
const children = [];
for (const b of B) {
  if (b[0] === "h1") children.push(new D.Paragraph({ heading: D.HeadingLevel.HEADING_1, children: [new D.TextRun({ text: b[1] })] }));
  else if (b[0] === "h2") children.push(new D.Paragraph({ heading: D.HeadingLevel.HEADING_2, children: [new D.TextRun({ text: b[1] })] }));
  else if (b[0] === "p") children.push(new D.Paragraph({ alignment: D.AlignmentType.JUSTIFIED, spacing: { after: 100 }, children: runs(b[1]) }));
  else if (b[0] === "ul") for (const it of b[1]) children.push(new D.Paragraph({ numbering: { reference: "bul", level: 0 }, spacing: { after: 40 }, alignment: D.AlignmentType.JUSTIFIED, children: runs(it) }));
  else if (b[0] === "table") { children.push(cap(b[1], true)); children.push(table(b[2], b[3])); children.push(new D.Paragraph({ spacing: { after: 80 }, children: [] })); }
  else if (b[0] === "fig") {
    const wpx = 640, hpx = Math.round((wpx * b[3]) / b[2]); // 640 px ≈ 6.67 in at 96 dpi = the text width
    children.push(new D.Paragraph({ keepNext: true, alignment: D.AlignmentType.CENTER, spacing: { before: 80, after: 0 },
      children: [new D.ImageRun({ type: "png", data: fs.readFileSync(path.join(HERE, "figures", b[1])), transformation: { width: wpx, height: hpx },
        altText: { title: b[4].split(".")[0], description: b[4], name: b[1] } })] }));
    children.push(cap(b[4]));
  } else if (b[0] === "break") children.push(new D.Paragraph({ children: [new D.PageBreak()] }));
}
const doc = new D.Document({
  creator: "Quest Companion team", title: "Milestone 4 report: §1 Evaluation Objectives and §2 Technical Evaluation",
  styles: {
    default: { document: { run: { font: FONT, size: SZ } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: 28, bold: true }, paragraph: { spacing: { before: 200, after: 100 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: 24, bold: true }, paragraph: { spacing: { before: 140, after: 60 }, keepNext: true, outlineLevel: 1 } },
    ],
  },
  numbering: { config: [{ reference: "bul", levels: [{ level: 0, format: D.LevelFormat.BULLET, text: "•", alignment: D.AlignmentType.LEFT, style: { paragraph: { indent: { left: 400, hanging: 260 } } } }] }] },
  sections: [{ properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1134, bottom: 1134, left: 1134, right: 1134 } } }, children }],
});
D.Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync(path.join(HERE, "M4_REPORT_S1_S2.docx"), buf);
  // the same text as Markdown, for review in git
  const md = [];
  for (const b of B) {
    if (b[0] === "h1") md.push(`# ${b[1]}`);
    else if (b[0] === "h2") md.push(`## ${b[1]}`);
    else if (b[0] === "p") md.push(b[1]);
    else if (b[0] === "ul") md.push(b[1].map((x) => `- ${x}`).join("\n"));
    else if (b[0] === "table") md.push(`*${b[1]}*\n\n` + b[3].map((r, i) => `| ${r.join(" | ")} |` + (i === 0 ? `\n|${r.map(() => "---").join("|")}|` : "")).join("\n"));
    else if (b[0] === "fig") md.push(`![${b[4]}](figures/${b[1]})\n\n*${b[4]}*`);
  }
  fs.writeFileSync(path.join(HERE, "s1_s2.md"), "<!-- generated by build_s1_s2.js: edit the script, not this file -->\n\n" + md.join("\n\n") + "\n");
  const words = B.filter((b) => ["p", "ul"].includes(b[0]) && true).map((b) => (Array.isArray(b[1]) ? b[1].join(" ") : b[1])).join(" ").split(/\s+/).length;
  console.log("wrote M4_REPORT_S1_S2.docx and s1_s2.md; body words incl. appendix text:", words);
});
