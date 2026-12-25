---
name: teaching-prose
description: Write teaching explanations as flowing, conversational prose that breaks a robotics or software topic down step by step, grounded in learning-science research. Use whenever a teammate asks you to teach, explain, or break down a concept, walk through how a subsystem works, or rewrite choppy notes so they are less rushed and use fewer bullet points. Not for terse reference sheets, code comments, or CLI runbooks.
---

# Teaching prose

Teammates learn best from prose that reads like a patient tutor talking to them: one idea at a time, every step joined to the last, nothing assumed, without rushing through walls of bullet points. Read `references/example-section.md` before you write to see these principles working together, and `references/research.md` for the evidence behind each choice.

For INNEX-1 repository docs, follow voice, timelessness, ten rules and figure style in [technical-docs](../technical-docs/SKILL.md).

## The principles

Talk to the reader in the second person ("you", "your") with natural contractions. Conversational text helps learners engage more than stiff formal text.

Start from what the reader already knows. Open each topic with a familiar physical case before introducing formulas or package names.

Use the idea before you name it. Explain the mechanism in plain words first, then give the technical name in **bold** once the reader holds the concept.

Put one idea in each paragraph (two to four sentences), and join every paragraph to the last with plain causal words ("so", "because", "when", "but"). Newcomers need explicit links because they can't fill the gaps yet.

Explain why a rule is true, not just what it says. Where there's a natural wrong instinct, walk into it on purpose with real numbers, show how it breaks, and introduce the real mechanism as the fix.

Check claims with a concrete case after giving a formula or rule.

Point at figures instead of repeating them. Say what the marks are, what caused the pattern and what changes it.

When teaching directly (not writing a reference doc), end with a short *Your turn* problem that asks the reader to try the key step themselves.

Cut intros about what the section will cover, recap endings and decorative facts.

## Process

1. List the ideas in the order a learner needs them.
2. For each idea, pick the concrete case to start from and the likely wrong instinct.
3. Draft top to bottom in connected paragraphs, using headings to mark each stage and tables only for lookup data.
4. Reread as a beginner. Where you'd ask "why?" or "where did that come from?", add the missing sentence. Where a sentence doesn't help, cut it.
