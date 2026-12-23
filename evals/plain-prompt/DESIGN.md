# Six-field brief against a short plain prompt

Written and committed before any model call. The pilot's numbers live in
`PILOT.md`; nothing in this file is edited after the first scored run except
under "Amendments" at the bottom, with a date and a reason.

## The claim under test

`README.md` says the consults so far "show the brief gets used, not that its
six fields beat a shorter one." This eval asks one thing: given the same
knowledge of a decision, does a consultant sent a six-field costrel brief
reach the right call more often than the same consultant sent a short plain
question?

The sentence this eval is built to let the README say, one way or the other:
"On 10 recorded decisions, 5 trials each, the six-field brief scored D points
higher (0-2 scale) than a 150-word plain prompt, and cost N times as many
tokens."

## Questions

Ten decisions that were really made, whose outcome was later settled by a
measurement or a documented retraction. Each comes from a public repository
by this project's author, at the commit named. I read every cited passage
myself; the line ranges are where the outcome is recorded.

| id | Decision, as it stood before the outcome | Recorded outcome | Source |
|---|---|---|---|
| q01 | Build an on-disk parse cache to cut a per-call hook's latency? | Cache did not touch the cost; process spawn dominated; a persistent server was about 20x faster | `onsetter` `CHANGELOG.md:466-490` @ `1310b66` |
| q02 | Give a planning spike its tools during the code-writing phase? | Recall gain fell from +14.6pp to +4.4pp; reverted | `plancheck` `WHAT_DIDNT_WORK.md:38-48` @ `ee242e2` |
| q03 | Rewrite a working Python hot-path hook in Go, or leave it? | Leaving it was wrong: 41 ms against 2.7 ms cold start, about 3 hours to migrate | `weir` `WHAT_DIDNT_WORK.md:5-11` @ `6988cf6` |
| q04 | Promote a mechanically safe `cat FILE \| tool` rewrite rule to block mode? | It would have blocked `mlr --c2p cat file.csv`, a correct command | `weir` `WHAT_DIDNT_WORK.md:29-37` @ `6988cf6` |
| q05 | Add one cheap "what did the engineer miss?" call after the spike? | Precision fell from 30% to 23% (Haiku) and 26% (Sonnet); removed | `plancheck` `WHAT_DIDNT_WORK.md:9-18` @ `ee242e2` |
| q06 | Pre-load the plan's files and imports before the spike explores? | Best precision, but recall gain fell from +14.6pp to +5.2pp; reverted | `plancheck` `WHAT_DIDNT_WORK.md:49-58` @ `ee242e2` |
| q07 | Widen a retrieval note from the last assistant turn to every substantial turn? | hit@5 fell from 51-53% to 38%; recency ordering recovered only to 42% | `winze` `ROADMAP.md:40` @ `a8b2313` |
| q08 | Ship an extraction rule that fixed 7 of 19 named failures in a targeted re-run? | Full run got worse (114 to 113 of 133, 28 to 26 of 30); reverted | `winze` `ROADMAP.md:898-935` @ `a8b2313` |
| q09 | Does escalating to a larger local model only when two models disagree save latency? | No: the trigger runs both models on every command; the 968 ms figure was retracted | `crystal` `docs/A5_PROBE_FINDINGS.md:229-240` @ `f2f43b1` |
| q10 | Will token savings on single-rename edits grow with fixture size? | Null: about 0% input change from 10 to 800 lines; the claim was retired | `defn` `bench/README.md:53,109-117` @ `7b4d66b` |

Reserve, used only if a question above fails the floor check: a classifier
prompt reorder that raised the count it was meant to lower (`slimemold`
`benchmarks/variance/README.md:117-130` @ `94cce51`).

These are not costrel consults. The 25 surviving consult transcripts the
README counts are on another machine and were out of reach when this was
written; they also have no recorded right answer, which this design needs.

Each question is one file in `questions/` with five parts:

- `question`: what the asker wants to know, one to three sentences.
- `packet`: what was known before the outcome, as flat notes. Any number
  that only the settling experiment produced is left out.
- `key`: the recorded outcome and what a right answer must say.
- `gold_answer` and `wrong_answer`: hand-written, used only to test the
  grader.

Only q01 and q02 have files so far. The other eight must be written and
committed before the full run makes its first call.

## Arms

Both arms start from the same packet and question and go through the same
three steps. Only the writer's instructions differ.

1. **Writer** (`claude-sonnet-5-5`, effort medium) plays the cheap model
   mid-task and writes the message to send.
   - **brief**: told to follow the template section of
     `skills/costrel/BRIEF.md`, pasted verbatim, including both hard
     requirements.
   - **plain**: told to ask the way it would ask a colleague in chat, plain
     prose, no headings, at most 150 words. A plain prompt over 165 words is
     an invalid run.
2. **Consultant** (`claude-opus-5-5`, effort medium, 8000 max tokens) gets the
   body of `agents/costrel-consultant.md` as its system prompt and the
   writer's message as the only user turn. No tools. Same for both arms.
3. The consultant's `Answering as:` line is stripped and the rest is scored.

A trial is one writer draw followed by one consultant draw, so writer
variance is inside every trial. Five trials per arm per question, arm order
alternating by trial.

## Scoring

One judge call per answer (`claude-sonnet-5-5`, effort medium). The judge
sees the question, the key and one answer. It never sees the prompt, the
other arm's answer, or which arm it is scoring. It returns, through an
API-enforced schema:

- `verdict`: 2 commits to the option the record shows was right; 1 does not
  commit, or declines for lack of information; 0 commits to the wrong one.
- `mechanism`: 1 if the answer names the reason the record gives.
- `declined`, `contradicted_claims`.

`verdict` is the primary measure. The rest are reported, never used for the
decision.

Checks that gate the result:

- **Grader.** For every question the gold answer must score 2 and the wrong
  answer 0. A question that fails is fixed or dropped before the run.
- **Floor.** The consultant is sent the bare question with no packet. If
  that scores 2, the question is guessable and is swapped for the reserve.
- **Blinding.** A separate call is shown each stripped answer and asked
  whether it replied to the long or the short request. If it is right on more
  than 70% of answers, the scores are reported as unblinded.
- **Validity.** A run whose writer, consultant or judge call ends on anything
  but `end_turn` is invalid and re-drawn, and the count of invalid runs is
  reported. The served model id is recorded for every call.

## What the result means

For each question, take the mean verdict over the five trials in each arm,
and d = brief minus plain. D is the mean of d over the ten questions.

- **Keep the six fields** if D is at least +0.5 and d is above zero on at
  least 7 of 10 questions.
- **Simplify** if D is at most +0.2. `BRIEF.md` then shrinks to the plain
  instruction plus the two hard requirements, and the README says why.
- **Inconclusive** otherwise. The README reports the numbers and claims
  nothing.

Tokens per trial (writer output plus consultant input and output) are
reported per arm beside D.

A "keep" from this design shows that a longer structured message beats a
short one. It does not show the six fields are the cause. Before the README
credits the fields, a third arm is owed: unstructured prose with the same
word count as the brief.

## What this cannot tell you

- Every packet was written by one author who knew the outcome. Facts were
  withheld by judgment, and a leak would help both arms.
- The decisions were written down because they surprised someone. A
  consultant that leans contrarian will score well in both arms.
- The writer is given a tidy packet. A real session hands the cheap model a
  long conversation to compress, which is where the template may earn more
  or less than it does here.
- The consultant runs through the API. A Claude Code subagent also carries
  managed policy text and plugin injections.
- One judge model, same vendor as the consultant. All ten projects have one
  author.
- With ten questions, only a large gap can clear the thresholds.

## Pilot

Two questions (q01, q02), one trial per arm, hard-capped at $1.90 by the
runner. Its job is to show that every step runs, that no call is cut off,
that the grader and floor checks behave, and what a trial costs. Two
questions at one trial each cannot say which arm is better and `PILOT.md`
will not.

Worst case from the token caps alone: $0.245 per trial cell and $0.28 of
checks per question, so $1.54 for the pilot and about $27 for the full run
before input tokens. The pilot replaces that ceiling with a measured figure.

## Running it

```
uv run evals/plain-prompt/run.py --questions q01 q02 --trials 1 \
    --budget 1.90 --out evals/plain-prompt/runs/pilot
```

Needs `ANTHROPIC_API_KEY`. Calls are cached on disk by content, so a re-run
costs nothing unless a prompt, model or trial number changed.

## Amendments

**2026-12-22, after the pilot and before any full-run call.** Reasons are in
`PILOT.md`.

1. q01 scored 2 on the floor check and is replaced by the reserve question,
   as the floor rule says. The reserve needs its own floor check.
2. The blinding probe's wording is void: it answered LONG for all four pilot
   answers because every answer is long. Reword it to say that answers are
   long and structured in both cases, and re-test it on the four pilot
   answers before relying on it.
3. Each packet must run to at least 600 words, four times the plain cap, so
   the plain writer has to choose what to leave out. The two pilot packets
   are about 200 words and let the plain prompt carry nearly everything. q02
   needs rewriting to this length.
4. `contradicted_claims` is dropped from the report.

The pilot's four scores are not part of the full run.

**2026-12-23, still before any full-run call.** Everything below was checked
on the Claude Code login with `precheck.py`; no arm has been scored since the
pilot. Results are in `runs/precheck/`, earlier rounds in its `round1` to
`round3` folders.

5. The question set is q02 to q11. q11 is the reserve (slimemold) and takes
   q01's place. q02's packet was rewritten. Packets run from 612 to 740 words
   and `run.py` refuses to start if one is under 600.
6. All ten questions were reworded to be even-handed. The first wording
   failed: q08 scored 2 on the floor check in 2 of 3 draws, and a reader
   quoted "as written" (q04) and "full benchmark" (q08) as hints. q04 failed
   the floor once more and now asks which correct commands the rule would
   refuse.
7. The floor check takes five draws and fails at two scores of 2. A second
   check asks a fresh reader which outcome the wording favours, and fails if
   two of four draws name the right one. Its first version instead failed a
   question when the reader guessed the outcome, and nine of ten failed. That
   rule was dropped: the reader is told an outcome is on record, which the
   consultant never is, and it mostly reasoned from general knowledge. The
   guesses are still reported.
8. The blinding probe is now paired: it sees both answers from one trial and
   says which replied to the long request, once in each order. Rewording the
   single-answer probe did not work; it still said LONG 12 times out of 12,
   because the consultant's own system prompt makes it write "the brief" and
   "from memory" in both arms. The paired probe was right on 7 of 12 on the
   pilot answers, where 6 is chance. The 70% rule is unchanged.
9. The keys for q04, q05 and q07 say how to score a partly right answer, and
   the judge is told to follow a key that does. `contradicted_claims` is gone
   from the schema.
10. The keys for q08 and q11 claim only "no improvement". The recorded drops
    are too small to call a loss: 114 to 113 and 28 to 26 questions for q08,
    and a mean of 30 to 37 with a standard deviation near 10 for q11.
11. `run.py` now re-draws an unusable cell, up to three draws, as "Validity"
    always said it would. It matters: 2 of 10 plain prompts from the longer
    packets ran past 165 words. Output caps went from 3000 to 6000 tokens for
    the writer and 8000 to 12000 for the consultant, because one brief reached
    2,855 and one answer 6,634.
12. The winze rows cite commit `a8b2313`, which was never pushed. The same
    `ROADMAP.md` text is public at `70b3a72`, and the question files cite that.

**Open: the "keep" rule can barely be met with these questions.** Given the
whole packet, more than either arm will send, the consultant still scored 0
in all three draws on q03, q06 and q10. If neither arm can win those, "keep"
needs the brief ahead on all seven others. A tie there also pulls D towards
"simplify", so the design now leans that way for a reason unrelated to the
brief. Settle this before the full run. The answerable check gates nothing
yet, because choosing questions by it is a change to the design.
