# References, verified citations and known corrections

## Sources
- **PURPLE** — Du et al., "Optimizing User Profiles via Contextual Bandits for Retrieval-Augmented LLM
  Personalization", ACL 2026. Idea: the most *relevant* profile records are not always the most *useful*;
  utility is non-monotonic (more records can hurt). Learns an ordered set of K records with a contextual
  bandit and the Plackett-Luce model (Eq. 3), rewarded by the log-likelihood of the reference response (Eq. 4).
  §5.5 tested K ∈ {5,10,15} on Tweet Paraphrasing with Phi-4-Mini: going beyond 5 "generally" degrades slightly
  (K = 5 is their default, not a proven optimum; smaller K not tested). Unnumbered Limitations section after §6:
  real feedback often takes "implicit or noisy forms (e.g., engagement signals)" — open problem.
  **We take:** small profile (K = 5), relevance ≠ utility, Plackett-Luce as a possible ablation.
  **We leave:** trained encoder, offline reward (needs reference answers).
- **T-POP** — Qu et al., "Test-Time Personalization with Online Preference Feedback", ICML 2026.
  Personalises a frozen LLM online at decoding time with a dueling bandit: exploitation arm vs exploration arm
  with an uncertainty bonus (Eq. 4); diagonal approximation of V (Appendix B); asynchronous background updates
  (§3.2); robustness to flipped preference labels (§5); 23.26 s per query (Table 13, Appendix C.6), attributed
  to embedding and reward-model passes. **We take:** exploit vs explore arm with an uncertainty bonus, diagonal V,
  background updates, noise test — moved from tokens to whole quest cards. **We leave:** token-level decoding,
  logits access, neural reward model, pairwise duels.
- **LinUCB** — Li, Chu, Langford, Schapire, "A Contextual-Bandit Approach to Personalized News Article
  Recommendation", WWW 2010 (arXiv 1003.0146). Item-level UCB bonus √(xᵀA⁻¹x). Ours is LinUCB-*inspired*
  (diagonal V, online logistic update instead of ridge regression).
- **Unit 6 notes** (Harnessing AI without model updates): §2.4 structured prompts, §2.5 templates, §3.2 lost in
  the middle, §3.3 context selection / compression / in-context learning / RAG, §4.2 hypothesis generation and
  verification via tool queries, §4.3 chain of thought, §4.4 self-consistency, §4.5 constrained decoding, §5.1
  evaluation pipelines, §5.2 TextGrad.
- **Unit 7 notes** (Model adaptation): §1.1 harnessing vs training, §1.3 failure diagnosis (hard constraints →
  deterministic validation layer with retries), §4.2 reward models (Bradley-Terry, sigmoid), §5.4 activation
  steering and user-facing sliders, §6.1 decision matrix, §6.4 HAI risks incl. loss of user control.

## Corrections to blueprint v4 (use these versions)
1. Step 6 rounding: see SKELETON_SPEC §6 for exact values.
2. Unit 7 never says a frozen LLM "outperforms" SFT/LoRA; it says diagnose first and pick the least complex
   reliable fix (§1.3, §6.1), and that training reduces user control (§6.4).
3. Call the uncertainty bonus "LinUCB-inspired".
4. K = 5 is PURPLE's default, not a proven optimum.
5. Unit 7 §5.4 sliders come from activation steering; we borrow only the idea of a live user control.
6. "< 3 s per board" is unmeasured; geocoding at 1 req/s adds time — measure and report.
7. In Rigid mode a suggested bubble needs 2 accepts to be promoted.

## Known design caveats (decided or to watch)
- Plackett-Luce with f = σ(θ) + ν/√v is nearly uniform (first-pick chances 14–18% in the example): if used as an
  ablation, use f = exp(θ/τ) or state it clearly.
- One quest gets two updates (accept, then rating); a 3★ rating lowers a bubble whose fit was > 50%.
- 2-bubble quests add only 0.25 to each bubble's v: favourites lose uncertainty slowly.
- Fit percentages are estimates from a small model, not calibrated probabilities.
- Nominatim: max 1 request/s, identifying User-Agent, no bulk; verifies existence and location only.
- Model availability: gemini-2.5-flash had announced retirement (Oct 2026); keep a fallback model in config.
