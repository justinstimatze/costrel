---
name: costrel
description: Get a second opinion from a more expensive model by sending it one dense six-field brief, with no tools or files to consult. Use when asked to consult a bigger model, or before committing to a decision that is costly to get wrong or too interconnected to split into smaller checks.
---

# costrel

A costrel is a small vessel carried out to someone working at a distance,
filled with what they need in advance. This is the same shape: package a
bounded question densely enough that a closed-book consultant model can
answer it without needing to fetch anything.

## Decide whether this is a costrel moment

Two trigger shapes. Don't fire on a vibe that something is "probably worth
a consult" — fire on one of these:

- **Stakes.** The cost of a wrong verdict is asymmetric or hard to walk back.
  Brief is narrow and deep: one claim, the citations that ground it, a
  bounded question. Example: verifying an auth-bypass fix is actually closed,
  handed to a consultant rather than eyeballed inline, because a wrong call
  ships a security regression. No real run through the template has hit this
  shape yet — the example above predates the template.
- **Range.** The task doesn't decompose — a fan-out of narrow cheap moves
  can't reconstruct what one mind holding the whole span at once would catch.
  Brief is wide and compressed — it holds the whole span rather than
  narrowing to a claim. Most common real trigger: a project feels stalled or
  plateaued and the ask is "what's next" — not because a wrong answer is
  costly, but because your own local, incremental moves are what produced
  the plateau, and more of the same won't break it. The stall itself is
  diagnostic; preserve exactly what stalled and where the resistance was,
  don't smooth it into a status summary. Confirmed by a real run: a sibling
  project's ten-stage pipeline collapsed when only one stage's model tier
  changed, and the answer depended on holding the whole pipeline in view at
  once rather than checking any single stage (`CHANGELOG.md`).

If neither fits, don't reach for this — answer it yourself or fan it out to
cheap parallel moves instead. A third candidate shape was considered after
an early run didn't land in either bucket; on reflection that run was fully
checkable afterward with a few direct tests, which means it decomposed and
never needed a dispatch in the first place — see `CHANGELOG.md` for the
retraction rather than carrying a shape here that turned out not to exist.

## On trigger

Don't ask the user to supply all six fields up front, and don't wait for a
command-line argument that spells out the whole brief — assemble Frame,
State, Trajectory, Friction point, and Exclusions from what's already in the
conversation, since a real costrel moment fires mid-task, when most of that
is already sitting in context. Ask the user only for what genuinely isn't
derivable, which is usually just the Open Question itself — only they know
what they actually want to ask. If an argument was given (`/costrel <text>`),
treat it as a draft Open Question to refine, not the whole brief. If too
little context exists to fill State or Trajectory with real facts, say so
and ask directly rather than guessing — a thin brief built on assumptions
defeats the point as surely as an unverified one does.

Show the assembled brief before dispatching it, and wait for a go-ahead.
A consult is a real, non-trivial cost against an expensive model. Firing it
on your own judgment about a stakes or range moment is one thing; spending
the user's money without letting them see the actual brief first is
another. "Manual trigger" means the human approves what's about to be sent — a
higher bar than a human merely being present when the skill fired.

## Next

Once it has triggered, read `BRIEF.md` in this directory before assembling anything: the six fields and two hard requirements, how to dispatch, and how to report back.
