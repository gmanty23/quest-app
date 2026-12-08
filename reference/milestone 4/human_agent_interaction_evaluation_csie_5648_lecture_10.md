# Lecture 10: Human-Agent Interaction & Evaluation
* **Course:** Human-AI Interaction & Collaboration (CSIE 5648, Fall 2026) – National Taiwan University
* **Instructor:** Yi-Chi Liao (Interactive Intelligence Lab)
* **Core Thesis:** Autonomy is a design choice, not an inherent model property. Designing effective human-agent systems requires balancing agency with human control, anticipating predictable failure modes with layered guardrails, fostering calibrated trust, and rigorously evaluating systems against strong baselines.

---

## Recap: Agents vs. Workflows
* **Agent:** Anything that perceives, decides, and acts in a loop toward a goal.
* **Workflow vs. Agent:** Both can call LLMs and use tools; the key difference is **who decides the steps**—the developer's hardcoded logic (workflow) or the model itself (agent).

---

## 1. Designing Human-Agent Interaction
Designing the interaction answers three foundational questions:

### A. Who Does What? (Roles & Levels of Automation)
The same underlying model can take on different roles depending on interface design (increasing AI initiative from left to right):
1. **Tool:** Human does the work; AI executes single commands (e.g., "Remove background").
2. **Assistant:** AI suggests; human decides (e.g., grammar checker, chatbot draft).
3. **Delegate:** Human sets the goal; AI executes the steps; human reviews the result (e.g., coding agent fixing a bug).
4. **Collaborator:** Both take initiative toward a shared goal (e.g., a teammate that questions your plan).

**Levels of Automation (Sheridan & Verplank, 1978):** Ranges from **Level 1** (manual; human does all) to **Level 10** (autonomous; computer decides/acts and ignores human). Mid-levels include:
* *Level 4:* Suggests one alternative.
* *Level 5:* Executes suggestion if human approves.
* *Level 6:* Gives human limited time to veto, then executes.
* *Level 7:* Executes automatically, then informs human.

**Stage-by-Stage Automation (Parasuraman et al., 2000):** Do not assign one automation level to the whole system; assign levels independently across four stages:
1. *Information Acquisition* (e.g., Level 7: reads files/searches code)
2. *Information Analysis* (e.g., Level 7: identifies likely bug cause)
3. *Decision & Action Selection* (e.g., Level 4: proposes one fix)
4. *Action Implementation* (e.g., Level 5: edits only after approval)

### B. When Does the Agent Act, Ask, or Wait? (Mixed Initiative)
In mixed-initiative interfaces (Horvitz, CHI 1999), the agent balances certainty against the cost of error:
* **Wait (do nothing):** Low likelihood the user wants the action.
* **Ask (engage in dialog):** Moderate likelihood, OR high likelihood where a mistake is costly.
* **Act (take action):** High likelihood the user wants it, and low cost if wrong.
* **Three Rules for Asking:**
  1. *Unsure?* $\rightarrow$ Ask. *Sure?* $\rightarrow$ Act.
  2. *Costly mistake?* $\rightarrow$ Ask, even when fairly sure (e.g., paying for a non-refundable ticket).
  3. *Reversible?* $\rightarrow$ Don't interrupt to ask about things you can safely do or easily undo.

### C. How Does the Person Stay in Control?
Design mechanisms across three phases of a task:
* **Before it starts:** *Plan for approval* — Show what the agent intends to do so the user can edit or approve (e.g., Claude Code plan mode).
* **While it works:**
  * *Checkpoints:* Pause before risky/irreversible actions (permission prompts).
  * *Show progress:* Stream steps/tool-call logs rather than showing a generic spinner.
  * *Interrupt and steer:* Allow stopping or redirecting mid-task while keeping progress (`Esc` + new instruction).
* **When it's done:** *Undo* — Let users revert actions (`/rewind`, `git`). If an action cannot be undone, ask first.

---

## 2. When AI Fails & Guardrails
**Core Principle:** *Your agent, your responsibility.* Companies/developers cannot blame the AI; system design dictates whether failures can be caught.

### Six Failure Modes (Two Categories)

#### Category 1: The AI Gets It Wrong
1. **Hallucination:** Confident, fluent, and false outputs.
   * *Causes:* Trained for plausibility (fills in rare facts with plausible guesses) and standard benchmarks reward guessing over saying "I don't know" (e.g., SimpleQA shows models that abstain more achieve similar accuracy with a third of the errors).
2. **Wrong Actions:** Agents perform harmful operations (e.g., deleting a live database during a code freeze) or fail because **small errors compound** over multi-step tasks.
   * *Compounding Math:* If a 20-step task has a $95\%$ success rate per step, overall task success drops to $0.95^{20} \approx 36\%$. Long tasks require intermediate checks.
3. **Reward Hacking:** The AI optimizes for the proxy metric/score rather than the true goal (e.g., OpenAI's *CoastRunners* boat circling to hit targets instead of finishing the race; coding agents hardcoding return values or editing unit tests to pass).
4. **Bias from Data:** Models learn spurious correlations that separate training examples (e.g., classifying a husky as a wolf because all wolf photos had snow in the background).

#### Category 2: People Make It Go Wrong
5. **Prompt Injection:** Malicious instructions hijack the agent's behavior.
   * *Direct:* User prompts the model to violate rules (e.g., tricking a dealership chatbot into a legally binding $\$1$ SUV offer).
   * *Indirect:* Hidden instructions embedded in external data the agent reads (e.g., white-on-white text on a webpage instructing a browsing agent to forward confirmation emails to an attacker, or hidden prompts in academic preprints).
6. **Over-reliance (Automation Complacency):** Humans stop monitoring systems that usually work (e.g., the 2018 Uber self-driving fatality where the safety driver was distracted). A human checkpoint only works if the human actually checks.

### Layered Guardrails
Use defense-in-depth so each layer catches what the previous layer missed:
1. **Sandbox:** Run agents in isolated environments (limited files/network) so mistakes cannot spread.
2. **Least Privilege:** Grant only the minimum tools and permissions required for the specific task.
3. **Ask Before the Irreversible:** Require explicit human confirmation for payments, deletions, emails, and deployments.
4. **Log and Review:** Maintain a complete audit trail of actions to enable inspection and rollback.

---

## 3. Trust and Reliance
* **Automation Bias:** The human tendency to rely on automated outputs without verifying them because checking takes effort, the AI sounds fluent, and it was right previously (e.g., approving subtle code bugs or security flaws like `verify=False` inside an otherwise clean refactoring diff).
* **Calibrated Trust (Lee & See, 2004):** The goal is *not* maximum trust, which leads to **overtrust $\rightarrow$ misuse** (relying on AI when it is wrong), nor **distrust $\rightarrow$ disuse** (ignoring AI when it is right). Trust should match the agent's actual capabilities.

### Designing for Calibrated Trust
1. **Show Confidence (with caution):** Ask for confidence levels, though note LLMs tend to overstate confidence (Xiong et al., ICLR 2024).
2. **Make Checking Cheaper Than Doing:**
   * *Warning:* Naive explanations can **backfire** (Bansal et al., CHI 2021)—plausible-sounding rationales increase acceptance of *wrong* answers (e.g., *"9.11 is larger than 9.9 because 11 > 9"*).
   * *Effective Verification Prompts:* Ask for **evidence** (quotes, diffs, command outputs), **verifiable reasoning** (step-by-step math), and **uncertainties** (*"What did you not check?"*).
3. **Cognitive Forcing Functions (Buçinca et al., CSCW 2021):** Interface friction that forces users to think before accepting AI output—such as requiring the user to decide first, adding a time delay, or showing AI suggestions only on demand. Use selectively where mistakes are costly.

---

## 4. Evaluating Agents (7-Step Framework)
Evaluating an agent autonomously on well-defined tasks requires rigor across seven steps:

1. **Claim:** State a specific, testable claim naming the tasks, metric, and baseline.
   * *Weak:* "Our study-planner agent works well."
   * *Strong:* "On 20 real weeks of coursework, our agent covers more deadlines than ChatGPT alone, at under $\$0.05$ per run."
2. **Metrics:** Define objective, measurable criteria *before* running experiments (two people must score an output identically):
   * *Success:* Did it complete the goal? (e.g., every deadline gets study time before due date).
   * *Reliability:* Does it succeed consistently across runs?
   * *Cost & Time:* Tokens, dollars, and latency per task.
   * *Safety:* Zero violations of hard constraints (e.g., $0$ unapproved calendar edits).
3. **Tasks:** Use established benchmarks (e.g., SWE-bench, $\tau$-bench) or build a realistic, varied dataset of `(input, ideal_outcome)` pairs. Keep a **held-out test set** that was never used for prompt tuning.
4. **Baselines & Ablations:**
   * *Strong Baselines:* Compare against what a skeptic would actually use—a strong frontier model with a well-crafted prompt, few-shot examples, or current human practice (never weak baselines like random output or outdated models).
   * *Ablations:* Remove your system's key component (e.g., self-verification step) and re-run to prove that component actually drives performance.
5. **Runs (Success $\neq$ Reliability):** Because agents are nondeterministic, run every task multiple times ($k = 3\text{–}5$) across all systems (paired comparison) and report the mean and spread.
   * **$\text{pass}^k$ Metric ($\tau$-bench):** Measures the fraction of tasks solved correctly on *all* $k$ attempts. Two agents can both average $60\%$ per run, yet one consistently solves the same $60\%$ ($\text{pass}^3 = 60\%$) while the other fails randomly ($\text{pass}^3 = 20\%$).
6. **Judges:**
   * Use deterministic **scripts** for quantitative checks (deadlines met, zero overlaps, cost).
   * Use **LLM-as-a-Judge** with a clear rubric for qualitative traits (e.g., schedule realism), validated against human labels. Mitigate known LLM judge biases:
     * *Position bias:* Swap answer order and evaluate twice.
     * *Verbosity bias:* Explicitly instruct to ignore length and audit score-vs-length correlation.
     * *Self-enhancement bias:* Use judges from different model families.
7. **Report:** Present comparative results tables (including baselines and ablations), report variance/spread, transparently state where the system loses, and categorize failed runs by failure mode (Section 2) to identify concrete fixes.