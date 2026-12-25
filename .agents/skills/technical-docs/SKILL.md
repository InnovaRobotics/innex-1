---
name: technical-docs
description: Write and rewrite clear, accurate, timeless documentation for INNEX-1, including subsystem explainers, architecture overviews, reference pages and glossaries. Use when drafting or editing docs in docs/, README.md, ONBOARDING.md, CONTRIBUTING.md or package READMEs.
argument-hint: "[file-or-topic]"
triggers:
  - user
  - model
---

# Technical documentation

Write for a new student on the team who can program, has not used ROS and is new to robotics. Explain each robotics or ROS idea the first time a page needs it. Don't explain programming.

Approved examples on the repo: `docs/system/localisation.md` (teaching) and `docs/interfaces/localisation.md` (reference). See [worked examples](references/worked-examples.md) for annotated extracts from `docs/system/localisation.md`.

## One job per page

Pick the job before you write:

- Teaching page (`docs/system/*.md`, `docs/system-design.md`): explain how a part works and why. Target under about 1,200 words, though a clear 1,300-word page beats a cryptic 900-word one.
- Walkthrough (`docs/drive-one-metre.md`): build one small thing in steps. Each step runs and shows a result, and the text explains the code after the reader has seen it work. Run every step before you commit.
- Reference page (`docs/interfaces/*.md`, `docs/hardware-software-icd.md`, `firmware/teensy_drive/PROTOCOL.md`): list exact topics, messages, QoS, limits, pins and bytes. Split by topic.
- How-to page (`ONBOARDING.md`, `docs/setup-*.md`, `docs/jetson.md`, `docs/router.md`): numbered steps. Leave commands, safety warnings and conditions exact.
- Glossary (`docs/glossary.md`): one to three sentences per entry, keeping the heading and `<!-- subtitle: ... -->` line.

Docs are timeless. Describe what exists in code and config today, with no status banners, plans, history, ticket numbers, sign-off tables or "currently". Keep rulebook years (they're versions) and keep estimates labelled as estimates. Designs with no code move to Linear.

## Voice

British English. Contractions ("don't", "can't", "it's"). "You" for the reader. Plain words, active voice, present tense. No em or en dashes, emojis, exclamation marks, bold labels at the start of list items, or curly quotes. Avoid "should" (use must, can or might), "simply", "just", "easy", "let's", "please note" and "ensure". Use connected paragraphs for explanations, numbered steps for procedures, and tables for lookup facts.

## Ten rules

1. Keep the "because". Cut filler, repeats and side detail, never the sentence that explains why one thing leads to the next.
2. Start from something that happens on the rover, with real numbers. Name the idea after the reader has met it. Give the formula last.
3. Put the node, sensor or person in the subject and what it does in the verb.
4. Prefer verbs to "-tion" nouns. Cut trailing "-ing" clauses, stacked clauses and three-item lists added for rhythm.
5. Use contractions and vary sentence length. Don't end a section with a summary closer.
6. Avoid human thoughts or feelings for machines ("knows", "has no idea", "thinks", "sees", "remembers", "wants", "says", "decides") and lively verbs or figures of speech; use the ordinary verb instead (write "the `seq` counter increases by one every frame", not "the `seq` counter climbs by one"). Keep ordinary idioms ("listens on port 8765", "detects", "stores") and literal verbs.
   - Omit build status from design and subsystem docs. Don't write about which code exists or doesn't exist or draw dashed boxes for unbuilt packages; only an empty package's own `README.md` gets one plain sentence saying it contains no nodes.
   - Say it outright. Avoid clever lines, proverbs or figures of speech that leave the reader to work out what happens. Test each sentence: could a new student say what happens, to what and why?
   - Explain the cause of what a figure shows: what the marks are, what caused the pattern and what changes it.
   - When you name a method (such as VGICP), explain in plain words what it does. A link is an extra, never the explanation.
   - Show a picture of an unfamiliar physical object (such as an AprilTag) on the page that explains it.
7. Teaching pages link to the code and the reference page. The reference page owns the exact values.
8. State every fact in one place and link to it from everywhere else.
9. Don't add a fact that isn't in the code or the existing page. If you verify a new fact in code, note it.
10. Check audits and summaries against the code and URDF before repeating numbers.

## Figures

Hand-written SVG only. Animated or interactive figures only where movement teaches something, with a still SVG or small GIF fallback for GitHub. Openly licensed photos need a credit line with author, licence and source link.

Embed each figure as a standalone Markdown image line followed by an italic caption on the next line:

```markdown
![What it shows and the key relationship](../images/name.svg)
*Short caption for the reader.*
```

Style: flat `#141414` background, `#f5f5f5` for the main subject, `#c8c8c8` and `#969696` for secondary marks, thin lines, dashes for predictions, diagonal hatching for zones. No accent colours, gradients, glow, frames, titles or figure numbers inside the image. Plus Jakarta Sans with a system sans-serif fallback, sentence case, at most eight short labels.

## Workflow

1. Check code, config, URDF and launch files before editing prose. Fix wrong facts first.
2. Check incoming links with `git grep -n "<page>.md"` before renaming headings or moving files.
3. Keep safety warnings, commands, numbers, units, conditions and code blocks exact.
4. Read the page as a new student and fix any jump, missing "because" or unexplained word.
5. Build the site (`node site/build.mjs`) and run `./scripts/verify.sh --docs` before committing.
