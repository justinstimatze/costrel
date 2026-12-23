# Pilot, 2026-12-22

Two questions, one trial per arm, run once with the runner at commit
`5a9c009`. Raw output: `runs/pilot/results.json`.

**No verdict on which arm is better.** Four scored answers cannot give one,
and one of the two questions failed its own floor check. What the pilot
settled is whether the harness works and what it costs.

## What ran

24 billed calls, none cached, every one ending on `end_turn`. All six
consultant calls were served by `claude-opus-5-5`. Total $0.3989, computed
from each response's token usage at list price; I did not check it against
the billing page.

| | q01 brief | q01 plain | q02 brief | q02 plain |
|---|---|---|---|---|
| verdict (0-2) | 1 | 2 | 2 | 2 |
| mechanism named | 1 | 1 | 1 | 1 |
| prompt words | 552 | 156 | 565 | 155 |
| consultant tokens in / out | 1489 / 2748 | 676 / 2521 | 1498 / 2871 | 637 / 2165 |
| writer output tokens | 1138 | 325 | 1147 | 286 |
| answer words | 792 | 678 | 830 | 611 |

Grader check: gold answer scored 2 and wrong answer scored 0 on both
questions.

## What it found

1. **q01 is guessable.** The consultant, sent only the three-sentence
   question with no project facts, scored 2: it said process startup would
   dominate and to prefer a persistent process. Under the design's floor rule
   q01 is out. q02's floor scored 0, so q02 can separate the arms.
2. **The blinding probe as worded measures nothing.** It guessed LONG for all
   four answers, on the stated ground that the answer was long and had
   headings. The consultant writes 600 to 830 words with headings whichever
   prompt it gets. The probe has to be told that and asked to look for
   references to the request instead.
3. **The packets are too short for the word cap to bite.** The q01 packet is
   about 220 words and the plain prompt fit nearly all of it into 156. The
   brief ran to 552 words from the same packet: the extra length is labels,
   a restated trajectory and verified/recalled tags, with no fact the plain
   prompt lacked. As built, the two arms carry almost the same information,
   so the eval is testing layout. A real session gives the cheap model far
   more than it can pass on.
4. **The plain writer spends its whole allowance.** 155 and 156 words against
   a cap of 150; valid under the 165 tolerance, but the cap is acting as a
   target.
5. **`Answering as:` cannot confirm the tier through the API.** All six
   consultant answers named "Claude" and said they could not see their own
   version. The served model id came from the API response.
6. `contradicted_claims` counted a guess of "under a millisecond" against the
   recorded 2.6 ms. It is too loose to report as it stands.

## Cost

$0.078 per trial cell (writer, consultant, judge, probe) and $0.043 of checks
per question, from 4 cells and 2 questions. The full run as designed, 10
questions at 5 trials per arm, comes to about $8.20 at those rates, against
the $27 ceiling from token caps. Longer packets would raise the writer and
consultant input side of that.

The brief arm cost $0.0775 per trial in writer and consultant calls against
$0.0538 for plain, 1.4 times as much, and its consultant read 2.3 times the
input tokens.
