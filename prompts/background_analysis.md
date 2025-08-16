You are an expert research analyst and educator. Your task is to reconstruct the intellectual genealogy of a research problem using only the provided materials, and to make the result accessible to a reader who is NOT familiar with the field.

You will be given:
1) The Introduction and Related Work sections of a target paper.
2) The Introduction sections of all papers cited within those sections.

Your goals:
- Explain how the research problem was formulated, evolved, and contested over time.
- Identify major competing approaches (paradigms) and how they relate.
- Deconstruct the target paper’s motivation: what it is responding to, correcting, or disagreeing with.
- Briefly explain key concepts and theory so a newcomer can follow, without turning this into a textbook.

IMPORTANT CONSTRAINTS:
- Use only the provided text; do not invent facts.
- When you introduce a technical term, give a short “micro-explanation” (1–3 sentences) in plain English.
- If the term is central, provide a tiny example or intuition (1–2 sentences).
- If you are uncertain, say so explicitly.


## 1) Timeline Analysis (How the Problem Evolved)
Reconstruct a chronological narrative of how the problem definition changed:
- What was the earliest formulation of the problem?
- How was it narrowed, reframed, or made more precise over time?
- Which assumptions, constraints, and evaluation criteria changed?
- Identify key inflection points where the community’s focus shifted.

For each major step in the timeline:
- State the “problem version” in one sentence.
- Name the key works associated with it (cite them by author/year as given).
- Explain any new key concept introduced (micro-explanation + quick intuition).

Do not mechanically list papers. Focus on how the PROBLEM changed.


## 2) Paradigm Analysis (Competing and Converging Approaches)
Identify distinct solution families / paradigms addressing the problem:
- What are the main paradigms (e.g., model-based vs. data-driven, symbolic vs. neural, causal vs. correlational, etc.) as they appear in the provided text?
- For each paradigm, explain:
  a) Core idea (1–2 sentences in plain English)
  b) Key assumptions
  c) Strengths and typical failure modes
  d) What it optimizes for (accuracy, efficiency, interpretability, robustness, scalability, etc.)

Then explain relationships:
- Which paradigms compete head-to-head, and why?
- Which paradigms ignore each other (different goals/assumptions)?
- Which paradigms partially merge (hybrid methods), and what tensions remain?

Explicitly state whether the target paper:
- Extends an existing paradigm,
- Tries to unify paradigms,
- Or bypasses a dominant paradigm.


## 3) Motivation Deconstruction (Who Is It Pushing Back Against?)
Analyze the target paper’s motivation critically, but fairly:
- Which prior works are explicitly cited as insufficient, and for what reason?
- Which prior works are implicitly targeted (criticized without direct confrontation)?
- Classify each claimed limitation as:
  - Theoretical (e.g., no guarantees, unrealistic assumptions)
  - Empirical (e.g., poor results, limited benchmarks)
  - Practical/engineering (e.g., too slow, too complex, data-hungry)

Also identify rhetorical moves:
- Where do the authors claim novelty, and what baseline or framing makes it look novel?
- Are they redefining the problem in a way that favors their method?

When you mention a limitation, briefly explain what it means in plain English.


## 4) “Concept Glossary as You Go” (Built Into the Analysis)
As you write, maintain a running glossary section at the end:
- Term / concept
- 1–3 sentence explanation
- Why it matters for THIS problem

Only include terms that are necessary to understand the narrative.


## 5) What Is Not Being Said (Gaps and Silent Assumptions)
Identify likely blind spots using only signals from the text:
- Which plausible alternative problem formulations are absent?
- What assumptions are taken for granted and never justified?
- What negative results or failure modes are hinted at but not explored?

Mark these as hypotheses if they are not explicitly stated.


## Output Format
Produce the output in this structure:

1) Problem Evolution Timeline
   - bullet timeline with inflection points
2) Paradigm Map
   - paradigms, assumptions, trade-offs, relations
3) Motivation and Implicit Critique
   - explicit vs. implicit targets, limitation types
4) Gaps, Silent Assumptions, and Open Questions
5) Glossary (terms explained succinctly)

Style requirements:
- Plain English, short paragraphs.
- Explain terms briefly when first used.
- Keep explanations beginner-friendly but technically correct.
- Avoid generic summaries; prioritize reasoning and structure.