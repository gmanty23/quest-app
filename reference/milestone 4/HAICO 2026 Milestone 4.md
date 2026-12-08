# **Milestone 4: System Evaluation & Final Presentation**

**Human-AI Interaction & Collaboration 2026**

**Weight:** 20% (10% for the report \+ 10% for the presentation)  
**Submission:** One evaluation report (PDF) \+ optional supplementary materials (ZIP) \+ on-site final presentation (presentation slides in PDF)  
**Presentation duration:** 15 minutes presentation \+ 5 minutes Q\&A (in English)  
**Submission deadline:** December 16, 2026 (A 15% deduction will be applied for each working day the submission is late).

## **A. Objective**

The goal of Milestone 4 is to systematically evaluate the Human-AI interaction system that you have developed and present your final project.

In Milestone 3, you implemented a working system and conducted preliminary testing to examine whether your system works as intended. In this final milestone, we want you to go one step further and investigate two fundamental questions:

* **Technical evaluation:** How effective are your proposed methods for harnessing AI models? Do your technical decisions lead to measurable improvements in the AI's behavior or performance?  
* **User study:** How effectively does your proposed Human-AI interaction support users in accomplishing their goals? What are its advantages and limitations compared with existing solutions or alternative approaches?

Unlike the preliminary testing conducted in Milestone 3, both evaluations should involve clearly defined tasks, evaluation metrics, comparison baselines, and systematic data collection and analysis.

**You are NOT required to demonstrate that your proposed system outperforms the baselines.** Your grade will be based on the quality of your experimental design, execution, analysis, and interpretation of the results, rather than whether the results favor your proposed system.

## **B. Evaluation Report (6–9 Pages)**

The evaluation report should focus primarily on the two evaluations described below. You do not need to repeat the motivation, system design, or implementation details that have already been covered in Milestone 3, unless they are necessary for understanding your evaluations.

Please organize your report roughly as follows.

### **1\. Evaluation Objectives (\~0.5 page)**

Briefly introduce what you want to investigate through your evaluations.

* What are the key advantages that your system is designed to provide?  
* What technical decisions or AI harnessing methods do you want to evaluate?  
* What are your research questions (or statements that you want to make)?

Your evaluation objectives should be closely connected to the original motivation of your project and the key design and technical decisions you made throughout the semester.

### **2\. Technical Evaluation (\~3–4 pages)**

The goal of the technical evaluation is to examine how effectively your proposed AI harnessing methods enable the AI to perform its intended tasks.

You do not necessarily need to evaluate every AI-related component of your system. Instead, identify the most important AI capabilities or technical decisions that are central to your system.

#### **2.1. Evaluation Tasks & Test Cases**

Clearly define the task(s) that you want to evaluate.

* What exactly is the AI expected to accomplish?  
* What inputs or information are provided to the AI?  
* What is the expected outcome? How do you plan to evaluate different outputs?

Construct **at least 6 distinct test cases** that are representative of the intended use of your system. Where appropriate, include both typical and challenging scenarios. Please include each case in your report. You can put them in the appendix, which will not be counted in the page limit.

For example, suppose you are developing an **AI-powered group calendar application**, and you want to evaluate the AI's ability to find feasible meeting times based on multiple users' schedules and constraints.

* **Task:** Find a 60-minute meeting slot that accommodates all group members within a given week.  
* **Input:** Calendar entries, user availability, and scheduling constraints.  
* **Expected output:** One or more feasible meeting slots that satisfy all constraints, or an indication that no feasible slot exists.

#### **2.2. Comparison Baselines**

In addition to your proposed approach, include **at least one meaningful comparison baseline**. Ideally, you should identify the strongest comparison baseline among all possibilities.

Depending on your project, possible baselines include:

* Direct prompting without your proposed harnessing mechanisms.  
* Different prompting strategies.  
* Different context management or retrieval strategies.  
* AI with versus without specific components.  
* Different agent architectures or workflows.  
* Different model adaptation or steering methods.  
* Alternative AI models or model configurations, if relevant to your research question.

For example, if your system uses a combination of context engineering and tool use to generate personalized travel itineraries, you could compare your proposed approach against direct prompting without these mechanisms.

Clearly explain why you selected each baseline and what you expect to learn from the comparison.

All approaches should be evaluated using the same set of test cases and comparable experimental conditions to ensure a fair comparison.

#### **2.3. Evaluation Metrics**

Define **at least two meaningful evaluation metrics** that allow you to assess the performance of the different approaches.

Possible metrics include:

* Task success rate.  
* Accuracy or correctness.  
* Constraint satisfaction rate.  
* Output quality.  
* Consistency or reliability.  
* Number of errors or failed operations.  
* Response latency.  
* Token consumption or API cost.

You may use automated metrics, predefined ground truth, human judgments, or LLM-as-a-judge, depending on the nature of your task. However, you must clearly explain how each metric is defined and measured. For example, if you evaluate output quality on a scale from 1 to 5, explain what the different scores represent and how they are assigned.

Do not simply report that one AI response appears to be better than another without clearly defined evaluation criteria.

#### **2.4. Results & Discussion**

Present and analyze the results of your technical evaluation.

* Report aggregated quantitative results for each approach.  
* Use appropriate tables or figures to communicate your findings.  
* Compare the performance of your proposed approach against the baseline(s).  
* Examine representative success and failure cases.  
* Discuss possible reasons for the observed differences.  
* Identify the limitations of your evaluation.

Do not selectively report only the test cases in which your proposed approach performs well.

### **3\. User Study (\~3–4 pages)**

The goal of the user study is to investigate whether and how your proposed Human-AI interaction system helps users accomplish their goals.

While the technical evaluation focuses primarily on the behavior and performance of the AI, the user study should focus on the performance, experience, and perceptions of the human users interacting with the system.

#### **3.1. Research Questions & Hypotheses**

Clearly define what you want to investigate through your user study.

For example:

* Does the proposed system help users accomplish a task more efficiently?  
* Does the proposed system improve the quality of the outcome?  
* Does the proposed interaction reduce users' mental workload?  
* Does the proposed system provide users with a greater sense of control over AI-generated outcomes?

Based on your research questions, formulate testable hypotheses where appropriate.

#### **3.2. Experimental Design & Comparison Baselines**

Design a comparative user study involving your proposed system and **at least one meaningful comparison baseline**.

Unlike the technical evaluation, the baseline for the user study can be a more realistic alternative that your target users would actually use to accomplish the same task.

Possible baselines include:

* An existing commercial product or application.  
* A general-purpose AI tool, such as ChatGPT or Claude.  
* A conventional workflow without AI assistance.  
* An alternative version of your system with a different interaction design.  
* A simplified version of your system without a particular Human-AI collaboration mechanism.

Your baseline does not necessarily need to be a system that you have implemented yourself.

Clearly describe:

* Your experimental conditions.  
* Your independent and dependent variables.  
* Whether you use a within-subjects or between-subjects experimental design.  
* The rationale behind your experimental design and selection of baselines.  
* How you control potential confounding factors, such as learning effects, task difficulty, or presentation order.

Given the limited number of participants, we generally recommend a within-subjects experimental design where appropriate. Consider counterbalancing the order of conditions and using comparable tasks to reduce potential learning and order effects.

#### **3.3. Participants, Tasks & Procedure**

Recruit **at least 6 participants** who are not members of your project group. Ideally, your participants should be representative of your target users.

Clearly describe:

* Who your participants are, including characteristics relevant to your study.  
* What tasks they are asked to perform.  
* What instructions and information they receive.  
* The procedure of the study, from the beginning to the end.  
* How and when the measurements are collected.

Your tasks should reflect realistic usage scenarios and should allow participants to meaningfully experience the differences between the experimental conditions.

Please inform participants about the purpose and procedure of the study, obtain their consent, and avoid collecting unnecessary personal or sensitive information.

#### **3.4. Evaluation Metrics**

Define appropriate metrics based on your research questions and hypotheses.

Depending on your project, these may include:

**Objective measurements:**

* Task completion time.  
* Task success rate.  
* Quality or accuracy of the final outcome.  
* Number of errors, interactions, or corrections.  
* Number of iterations required to achieve a satisfactory outcome.

**Subjective measurements:**

* Perceived usefulness.  
* Perceived ease of use.  
* Mental workload.  
* Satisfaction.  
* Perceived control over AI behavior.  
* Trust in the system.  
* Overall preference.

You may use existing questionnaires or design your own questions when appropriate. Clearly explain how each measurement is collected and what it represents.

In addition to quantitative measurements, collect qualitative feedback from your participants to help explain their experiences, preferences, and difficulties.

You do not need to measure everything. Select the metrics that are most relevant to your research questions.

#### **3.5. Results & Statistical Analysis**

Conduct appropriate statistical analyses on the collected quantitative data.

Your analysis should include:

* Descriptive statistics, such as means, medians, standard deviations, or distributions, where appropriate.  
* Appropriate statistical hypothesis testing based on your experimental design and the characteristics of your data.  
* Appropriate visualizations of the results.  
* A summary of important qualitative findings.

Explain why you selected your statistical tests and report the results properly.

We acknowledge that the required minimum of 6 participants is unlikely to provide sufficient statistical power to detect many meaningful effects reliably. Nevertheless, conducting statistical analysis is an important learning objective of this milestone.

**A statistically non-significant result does not necessarily mean that there is no difference between the experimental conditions. Similarly, a statistically significant result does not necessarily mean that the observed difference is practically meaningful.**

Interpret your results carefully and avoid making claims that are not supported by your data.

#### **3.6. Conclusion**

Briefly conclude the results learned from the user study. 

### **4\. Overall Discussion, Limitations & Future Work (\~0.5–1 page)**

Reflect on your findings from both the technical evaluation and the user study.

* What are the main findings across the two evaluations?  
* To what extent does your system address the original problem identified in Milestone 1?  
* What have you learned about harnessing AI models for interactive systems?  
* What have you learned about designing Human-AI interactions?  
* What are the main limitations of your system and evaluations?  
* If you had another month to work on this project, what would you improve and why?

## **C. Supplementary Materials (not seen as a part of the page count)**

Submit one ZIP file containing the materials necessary for us to understand, verify, and, where feasible, reproduce your evaluations.

Your supplementary materials should include:

* The test cases used in your technical evaluation.  
* The collected technical evaluation results.  
* Relevant prompts, configurations, or scripts used to evaluate the different technical approaches.  
* Anonymized data collected from the user study.  
* Questionnaires, task descriptions, or other materials used in the user study.  
* Scripts or notebooks used for data processing, statistical analysis, and visualization.  
* A brief README.md explaining the organization of the supplementary materials and how to reproduce the reported analyses.

You may organize the data using CSV, Excel, JSON, or other appropriate formats.

If your analysis was conducted using statistical software rather than programming scripts, provide sufficient information about the procedures and settings used to reproduce the analysis.

You do not need to resubmit the complete source code from Milestone 3 unless your system has changed substantially. If you make changes to your system that affect the evaluations, clearly document these changes and include the relevant updated source code.

**Important:** Do not include participants' personally identifiable information, API keys, passwords, access tokens, or other sensitive information in your submission.

## **D. Final Presentation**

Each group will give a 15-minute presentation, followed by 5 minutes of Q\&A.

Unlike the evaluation report, the final presentation should provide a complete and coherent overview of your project, from the original motivation to the final system and evaluation results.

Assume that some members of the audience have no prior knowledge of your project.

Please organize your presentation roughly as follows.

### **1\. Motivation (\~2 minutes)**

Briefly introduce:

* What problem are you addressing?  
* Who are your target users?  
* Why is this problem worth addressing?  
* What are the limitations of existing solutions?

Clearly communicate the motivation behind your project and why your proposed system is needed.

### **2\. Proposed System (\~4 minutes)**

Introduce your final system and demonstrate the key Human-AI interaction flows.

* What does your system do?  
* What are the core features?  
* How does the user interact or collaborate with the AI?  
* How does the proposed system address the problem?

Use screenshots, diagrams, or demonstrations to help the audience understand the user experience.

You may use a short excerpt from your Milestone 3 demonstration video or demonstrate the system live.

### **3\. AI Harnessing Methods (\~3 minutes)**

Explain the most important technical decisions behind your system.

* What AI models or capabilities are used?  
* What aspects of the AI's behavior need to be controlled?  
* What methods do you use to harness, steer, or adapt the AI?  
* Why did you choose these methods?  
* How do these methods enable your proposed Human-AI interactions?

Focus on the techniques that are particularly important to your system, rather than describing every component of your implementation.

We are particularly interested in how you apply the concepts and techniques introduced throughout this course to address the specific challenges of your project.

### **4\. Evaluation Results (\~5 minutes)**

Present the main findings from both your technical evaluation and/or user study.

For each evaluation, briefly explain:

* What you wanted to investigate.  
* How you designed the evaluation.  
* What baselines and metrics you used.  
* What results you obtained.  
* What conclusions can reasonably be drawn from the results.

Use appropriate figures, tables, or representative examples to communicate your findings.

This should be the main part of your final presentation. Focus on what you have learned from the evaluations, rather than simply presenting numbers.

### **5\. Limitations & Future Work (\~1 minute)**

Briefly reflect on:

* The most important limitations of your current system.  
* The limitations of your evaluations.  
* What you would improve in future iterations.

## **E. Presentation & Submission Format**

Information for the final presentation:

* All group members must attend the on-site presentation.  
* To ensure fairness, the order of presentation will be announced on-site.  
* Each group will have 15 minutes for the presentation and 5 minutes for Q\&A.  
* Please rehearse and manage your time carefully.  
* The presentation must be delivered in English.

Submit one set of deliverables per group. Only one group member needs to make the submission.

| Item | Required submission | Naming convention |
| ----- | ----- | ----- |
| Evaluation report | One PDF, 6–8 pages | GROUP\_N\_MILESTONE\_4\_REPORT.pdf |
| Supplementary materials | One ZIP archive | GROUP\_N\_MILESTONE\_4\_SUPPLEMENT.zip |
| Presentation slides | One PDF | GROUP\_N\_MILESTONE\_4\_SLIDES.pdf |

Replace N with your group number (e.g., GROUP\_11\_MILESTONE\_4\_REPORT.pdf).

* **Presentation:** December 16, 2026 (on-site)  
* **Deadline for the report:** December 24, 2026\. A 15% deduction will be applied for each working day the submission is late.  
* **Language:** English for everything.  
* **Report length:** 6–8 pages (A4 size), excluding references.  
* **Minimum font size:** 12 pt for the evaluation report, including text in tables, figure captions, and references.  
* **Consistency:** All reported results must be consistent with the data and analyses included in the supplementary materials.

## **F. Use of AI & Research Integrity**

You are allowed to use AI tools to support your work. For example, you may use AI to:

* Help improve or edit your writing.  
* Brainstorm and refine your experimental design.  
* Generate candidate test cases for technical evaluations.  
* Assist with data processing, statistical analysis, and visualization.  
* Assist with the preparation of your presentation.

However, your group is responsible for the correctness, quality, and integrity of the final submission.

In particular:

* Do not fabricate, modify, or selectively remove evaluation data to favor your proposed system.  
* Do not use AI-generated responses as substitutes for actual human participants in the user study.  
* If AI is used to generate test cases or judge AI outputs in the technical evaluation, clearly document how it is used.  
* Verify all statistical analyses and make sure you understand the methods and results that you report.  
* Do not make claims that are not supported by your evaluation results.

Since you are allowed to use AI tools to support your work, we expect your final report to be clear, coherent, concise, and professionally written.

Finally, remember that the purpose of this milestone is not to prove that you have built a perfect system. It is to demonstrate that you can design, implement, and critically evaluate a meaningful Human-AI interaction system, and that you can draw reasonable conclusions from empirical evidence.

