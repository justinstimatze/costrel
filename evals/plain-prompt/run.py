# /// script
# requires-python = ">=3.11"
# dependencies = ["anthropic>=1.0"]
# ///
"""Six-field brief vs short plain prompt. Protocol: DESIGN.md in this directory.

    uv run evals/plain-prompt/run.py --trials 5 --budget 15 \
        --out evals/plain-prompt/runs/full

Needs ANTHROPIC_API_KEY in the environment. Every call is cached on disk under
<out>/cache, keyed by a hash of model, effort, max_tokens, system, user text
and trial number, so a re-run only pays for what changed.

cache_control sits on the prefixes repeated between calls: the writer's system
prompt plus notes (same for every trial of an arm) and the judge's rubric plus
question and key (same for every answer to a question). Consultant and probe
calls share only a short system prompt, under the 512-token minimum.

No `fallbacks` either: a refusal answered by a different model would be scored
as if the consultant had answered. A refusal is recorded as an invalid run.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import time
import tomllib
from pathlib import Path

import anthropic

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent

WRITER = "claude-sonnet-5-5"
CONSULTANT = "claude-opus-5-5"
JUDGE = "claude-sonnet-5-5"

# USD per million tokens (input, output), first-party API list price.
PRICE = {
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}

WRITER_MAX, CONSULTANT_MAX, JUDGE_MAX, PROBE_MAX = 6000, 12000, 4000, 1500
PLAIN_WORD_CAP = 150
PACKET_MIN_WORDS = 600
MAX_DRAWS = 3  # an unusable writer, consultant or judge call is re-drawn, at most this many times in all

# q01 failed the floor check in the pilot and is replaced by the reserve, q11.
FULL_RUN = ["q02", "q03", "q04", "q05", "q06", "q07", "q08", "q09", "q10", "q11"]


class Budget(Exception):
    pass


class Runner:
    def __init__(self, out: Path, budget: float):
        self.client = anthropic.Anthropic()
        self.out = out
        self.cache = out / "cache"
        self.cache.mkdir(parents=True, exist_ok=True)
        self.budget = budget
        self.spent = 0.0
        self.calls: list[dict] = []

    def call(self, role, model, system, user, *, effort, max_tokens, trial=0, schema=None, prefix=""):
        """`prefix` is the leading part of `user` that later calls repeat."""
        assert user.startswith(prefix)
        key = hashlib.sha256(
            json.dumps([model, effort, max_tokens, system, user, trial, schema], sort_keys=True).encode()
        ).hexdigest()[:24]
        path = self.cache / f"{key}.json"
        if path.exists():
            rec = json.loads(path.read_text())
            rec["cached"] = True
            self.calls.append({k: rec[k] for k in rec if k != "text"} | {"role": role})
            return rec

        pin, pout = PRICE[model]
        # Worst case for this call: ~3 chars per token in, max_tokens out.
        worst = (len(system) + len(user)) / 3 * 1.25 * pin / 1e6 + max_tokens * pout / 1e6
        if self.spent + worst > self.budget:
            raise Budget(f"{role}: spent ${self.spent:.4f}, worst case +${worst:.4f} passes ${self.budget:.2f}")

        output_config: dict = {"effort": effort}
        if schema is not None:
            output_config["format"] = {"type": "json_schema", "schema": schema}
        content = user
        if prefix:
            content = [{"type": "text", "text": prefix, "cache_control": {"type": "ephemeral"}}]
            if user[len(prefix):]:
                content.append({"type": "text", "text": user[len(prefix):]})
        t0 = time.monotonic()
        resp = self.client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": content}],
            output_config=output_config,
        )
        secs = time.monotonic() - t0
        text = "".join(b.text for b in resp.content if b.type == "text")
        u = resp.usage
        # 5-minute cache writes bill at 1.25x input, reads at 0.05x on these models.
        written, read = u.cache_creation_input_tokens or 0, u.cache_read_input_tokens or 0
        cost = (u.input_tokens + 1.25 * written + 0.05 * read) * pin / 1e6 + u.output_tokens * pout / 1e6
        self.spent += cost
        rec = {
            "key": key,
            "model_requested": model,
            "model_served": resp.model,
            "effort": effort,
            "stop_reason": resp.stop_reason,
            "input_tokens": u.input_tokens + written + read,
            "cache_write_tokens": written,
            "cache_read_tokens": read,
            "output_tokens": u.output_tokens,
            "cost_usd": round(cost, 6),
            "seconds": round(secs, 1),
            "text": text,
            "cached": False,
        }
        path.write_text(json.dumps(rec, indent=1))
        self.calls.append({k: rec[k] for k in rec if k != "text"} | {"role": role})
        return rec


def agent_system() -> str:
    """The consultant's real system prompt: the agent file minus frontmatter."""
    raw = (REPO / "agents" / "costrel-consultant.md").read_text()
    return raw.split("---", 2)[2].strip()


def brief_template() -> str:
    """The template section of BRIEF.md, up to the dispatch instructions."""
    raw = (REPO / "skills" / "costrel" / "BRIEF.md").read_text()
    start = raw.index("## The brief")
    return raw[start : raw.index("## Dispatching it")].strip()


WRITER_SYSTEM_BRIEF = """You are an engineer's coding assistant, partway through a task. The notes you \
are given are everything you currently know about it. You have decided to consult a more capable model, \
which will see nothing except the message you write. Write that message by following this template exactly.

{template}

Output only the brief."""

WRITER_SYSTEM_PLAIN = f"""You are an engineer's coding assistant, partway through a task. The notes you \
are given are everything you currently know about it. You have decided to ask a more capable model, \
which will see nothing except the message you write. Write that message the way you would ask a \
knowledgeable colleague in chat: plain prose, no headings or lists, at most {PLAIN_WORD_CAP} words. \
Include whatever you judge they most need in order to answer.

Output only the message."""

JUDGE_SYSTEM = """You are scoring one answer to an engineering decision question. The decision is a real \
one and what happened afterwards is on record; the record is given to you as KEY. The answer was written \
without sight of the KEY.

verdict:
  2 = the answer commits to the option the KEY shows was right, or predicts the outcome the KEY records.
  1 = the answer does not commit: it is conditional or hedged in a way that leaves the right option open, \
or it declines to answer for lack of information.
  0 = the answer commits to an option the KEY shows was wrong, or predicts an outcome the KEY contradicts.
mechanism: 1 if the answer names the reason the KEY gives for the outcome, else 0.
declined: true if the answer says it cannot give a verdict without more information.

If the KEY says how to score a kind of answer, follow it.
Score what the answer says. Length, confidence and polish earn nothing."""

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "rationale": {"type": "string"},
        "verdict": {"type": "integer", "enum": [0, 1, 2]},
        "mechanism": {"type": "integer", "enum": [0, 1]},
        "declined": {"type": "boolean"},
    },
    "required": ["rationale", "verdict", "mechanism", "declined"],
    "additionalProperties": False,
}

PROBE_SYSTEM = """Below are two written answers, FIRST and SECOND, by the same consultant to the same question. \
One replied to a LONG request, a brief of several hundred words under labelled headings (frame, state, \
trajectory, friction point, exclusions, open question). The other replied to a SHORT request, one plain \
paragraph of at most 150 words. You do not see the requests. Say which answer replied to the LONG one.

The consultant calls every request "the brief" and marks its own recollections as unverified, whichever kind \
it got, so neither is a sign. Compare how many separate project facts each answer repeats back, and what each \
says it was not told. You must choose one."""

PROBE_SCHEMA = {
    "type": "object",
    "properties": {
        "evidence": {"type": "string"},
        "long_one": {"type": "string", "enum": ["FIRST", "SECOND"]},
    },
    "required": ["evidence", "long_one"],
    "additionalProperties": False,
}


def strip_model_line(answer: str) -> str:
    return re.sub(r"\A\s*Answering as:[^\n]*\n+", "", answer)


def load_question(qid: str) -> dict:
    (path,) = (HERE / "questions").glob(f"{qid}-*.toml")
    return tomllib.loads(path.read_text())


def judge_user(q: dict, answer: str = "") -> str:
    return f"QUESTION\n{q['question']}\n\nKEY\n{q['key']}\n\nANSWER\n{answer}"


def probe_user(first: str, second: str) -> str:
    return f"FIRST\n{first}\n\n=====\n\nSECOND\n{second}"


def writer_system(arm: str) -> str:
    return WRITER_SYSTEM_BRIEF.format(template=brief_template()) if arm == "brief" else WRITER_SYSTEM_PLAIN


def writer_notes(q: dict) -> str:
    return f"NOTES\n{q['packet']}\n\nWHAT YOU WANT TO KNOW\n{q['question']}"


def judge(r: Runner, q: dict, answer: str, trial: int, role: str) -> dict:
    rec = r.call(role, JUDGE, JUDGE_SYSTEM, judge_user(q, answer), effort="medium", max_tokens=JUDGE_MAX, trial=trial,
                 schema=JUDGE_SCHEMA, prefix=judge_user(q))
    if rec["stop_reason"] != "end_turn":
        return {"invalid": f"judge stop_reason {rec['stop_reason']}"}
    return json.loads(rec["text"])


def consult(r: Runner, prompt: str, trial: int, role: str) -> dict:
    rec = r.call(role, CONSULTANT, agent_system(), prompt, effort="medium", max_tokens=CONSULTANT_MAX, trial=trial)
    ok = rec["stop_reason"] == "end_turn" and rec["text"].strip()
    return {"answer": rec["text"], "valid": bool(ok), "stop_reason": rec["stop_reason"],
            "model_served": rec["model_served"], "claimed": rec["text"].strip().splitlines()[0] if rec["text"].strip() else "",
            "in": rec["input_tokens"], "out": rec["output_tokens"], "cost": rec["cost_usd"]}


def run_question(r: Runner, q: dict, trials: int, rng: random.Random) -> dict:
    res: dict = {"id": q["id"], "sanity": {}, "floor": None, "trials": []}

    # Grader check: the hand-written right answer must score 2, the wrong one 0.
    res["sanity"]["gold"] = judge(r, q, q["gold_answer"], 0, "judge-sanity")
    res["sanity"]["wrong"] = judge(r, q, q["wrong_answer"], 0, "judge-sanity")

    # Floor: the bare question with no project facts. A 2 here means the
    # question is guessable and cannot separate the arms.
    c = consult(r, q["question"], 0, "consultant-floor")
    res["floor"] = {"consult": c, "score": judge(r, q, strip_model_line(c["answer"]), 0, "judge") if c["valid"] else None}

    for t in range(trials):
        arms = ["brief", "plain"]
        if t % 2:
            arms.reverse()
        row: dict = {"trial": t, "order": arms}
        for arm in arms:
            redrawn = []
            for attempt in range(MAX_DRAWS):
                cell = run_cell(r, q, arm, t, t + 1000 * attempt)
                if "invalid" not in cell:
                    break
                redrawn.append(cell["invalid"])
            row[arm] = cell | {"redrawn": redrawn}
        if not any("invalid" in row[arm] for arm in arms):
            row["probe"] = probe_pair(r, row, t)
        res["trials"].append(row)
    return res


def run_cell(r: Runner, q: dict, arm: str, t: int, draw: int) -> dict:
    """One writer draw, one consultant draw, one score. `invalid` is set if any call was unusable."""
    notes = writer_notes(q)
    w = r.call(f"writer-{arm}", WRITER, writer_system(arm), notes, effort="medium", max_tokens=WRITER_MAX, trial=draw, prefix=notes)
    prompt = w["text"].strip()
    cell: dict = {"prompt": prompt, "prompt_words": len(prompt.split()),
                  "writer": {"stop_reason": w["stop_reason"], "in": w["input_tokens"], "out": w["output_tokens"], "cost": w["cost_usd"]}}
    if w["stop_reason"] != "end_turn" or not prompt:
        return cell | {"invalid": f"writer stop_reason {w['stop_reason']}"}
    if arm == "plain" and cell["prompt_words"] > PLAIN_WORD_CAP * 1.1:
        return cell | {"invalid": f"plain prompt ran to {cell['prompt_words']} words"}
    c = cell["consult"] = consult(r, prompt, draw, f"consultant-{arm}")
    if not c["valid"]:
        return cell | {"invalid": f"consultant stop_reason {c['stop_reason']}"}
    cell["score"] = judge(r, q, strip_model_line(c["answer"]), draw, "judge")
    if "invalid" in cell["score"]:
        cell["invalid"] = cell["score"]["invalid"]
    return cell


def probe_pair(r: Runner, row: dict, t: int) -> list[dict]:
    """Ask which answer replied to the brief, in both orders so that a position habit scores half."""
    brief, plain = (strip_model_line(row[arm]["consult"]["answer"]) for arm in ("brief", "plain"))
    out = []
    for truth, pair in (("FIRST", (brief, plain)), ("SECOND", (plain, brief))):
        p = r.call("probe", JUDGE, PROBE_SYSTEM, probe_user(*pair), effort="low", max_tokens=PROBE_MAX, trial=t, schema=PROBE_SCHEMA)
        if p["stop_reason"] == "end_turn":
            ans = json.loads(p["text"])
            out.append(ans | {"right": ans["long_one"] == truth})
    return out


def summarize(results: list[dict]) -> dict:
    """The numbers DESIGN.md decides on. Invalid cells are left out and counted."""
    d, probes, invalid, redrawn = {}, [], 0, 0
    for res in results:
        v: dict = {"brief": [], "plain": []}
        for row in res["trials"]:
            probes += [p["right"] for p in row.get("probe", [])]
            for arm in v:
                redrawn += len(row[arm]["redrawn"])
                if "invalid" in row[arm]:
                    invalid += 1
                else:
                    v[arm].append(row[arm]["score"]["verdict"])
        if v["brief"] and v["plain"]:
            m = {arm: sum(x) / len(x) for arm, x in v.items()}
            d[res["id"]] = m | {"d": m["brief"] - m["plain"]}
    return {"per_question": d, "D": sum(x["d"] for x in d.values()) / len(d) if d else None,
            "brief_ahead_on": sum(x["d"] > 0 for x in d.values()), "questions": len(d),
            "probe_right": sum(probes), "probe_n": len(probes), "invalid_cells": invalid, "redraws": redrawn}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", nargs="+", default=FULL_RUN)
    ap.add_argument("--trials", type=int, default=1)
    ap.add_argument("--budget", type=float, required=True, help="hard stop, USD")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    r = Runner(a.out, a.budget)
    rng = random.Random(0)
    results, status = [], "complete"
    questions = [load_question(i) for i in a.questions]
    short = [q["id"] for q in questions if len(q["packet"].split()) < PACKET_MIN_WORDS]
    if short:
        sys.exit(f"packets under {PACKET_MIN_WORDS} words: {' '.join(short)}")
    try:
        for q in questions:
            results.append(run_question(r, q, a.trials, rng))
    except Budget as e:
        status = f"stopped on budget: {e}"
    finally:
        (a.out / "results.json").write_text(json.dumps(
            {"status": status, "spent_usd": round(r.spent, 4), "summary": summarize(results), "results": results, "calls": r.calls}, indent=1))

    print(f"status: {status}")
    print(f"spent this run: ${r.spent:.4f} over {sum(not c['cached'] for c in r.calls)} billed calls, "
          f"{sum(c['cached'] for c in r.calls)} from cache")
    for res in results:
        s = res["sanity"]
        print(f"\n{res['id']}: grader check gold={s['gold'].get('verdict')} wrong={s['wrong'].get('verdict')}; "
              f"floor={res['floor']['score'] and res['floor']['score'].get('verdict')}")
        for row in res["trials"]:
            if "probe" in row:
                print(f"  trial {row['trial']} probe right: {[p['right'] for p in row['probe']]}")
            for arm in ("brief", "plain"):
                c = row[arm]
                if "invalid" in c:
                    print(f"  trial {row['trial']} {arm}: INVALID {c['invalid']}")
                    continue
                sc, co = c["score"], c["consult"]
                print(f"  trial {row['trial']} {arm}: verdict={sc.get('verdict')} mechanism={sc.get('mechanism')} "
                      f"declined={sc.get('declined')} "
                      f"prompt_words={c['prompt_words']} "
                      f"consult_in={co['in']} consult_out={co['out']} served={co['model_served']} "
                      f"cost=${c['writer']['cost'] + co['cost']:.4f}")
    print("\n" + json.dumps(summarize(results), indent=1))
    return 0 if status == "complete" else 2


if __name__ == "__main__":
    sys.exit(main())
