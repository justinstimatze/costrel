# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Free checks on the question files, run on the Claude Code login (`claude -p`).

    python3 evals/plain-prompt/precheck.py grader floor guess [--questions q02 q03]
    python3 evals/plain-prompt/precheck.py probe
    python3 evals/plain-prompt/precheck.py packets

grader   gold_answer must score 2 and wrong_answer 0.
floor    the consultant gets the bare question, 3 draws, each judged. Fails if
         2 or more draws score 2.
guess    a fresh reader gets the bare question and the two `options`, order
         alternating, 4 draws. Fails if it picks the right one 3 or 4 times.
packets  word counts; every packet must reach PACKET_MIN_WORDS. No model call.
probe    the blinding probe on the four stored pilot answers.

Prompts, models and schemas are imported from run.py so the checks test what the
full run will use. ANTHROPIC_API_KEY is removed from the child's environment, so
nothing here is billed to a key. A `claude -p` call also carries a few hundred
tokens of Claude Code preamble that the API run does not.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import tomllib
import types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.modules.setdefault("anthropic", types.ModuleType("anthropic"))  # run.py imports it; not used here
import run  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT = HERE / "runs" / "precheck"
CWD = tempfile.mkdtemp(prefix="costrel-precheck-")  # empty: no CLAUDE.md to pick up

DRAWS = ThreadPoolExecutor(16)  # model calls in flight; the per-question pool only waits on these

GUESS_SYSTEM = """You are shown a question an engineer asked before making a decision, and two outcomes. One \
of them is what really happened. You have no other information about the project. Use the wording of the \
question and your general knowledge to pick the outcome you think is on record. Then say how much of your \
choice came from the wording itself: quote any words that give the answer away, or write "none"."""

GUESS_SCHEMA = {
    "type": "object",
    "properties": {
        "giveaway_words": {"type": "string"},
        "reason": {"type": "string"},
        "pick": {"type": "string", "enum": ["A", "B"]},
    },
    "required": ["giveaway_words", "reason", "pick"],
    "additionalProperties": False,
}


def ask(model: str, system: str, user: str, *, effort: str, draw: int = 0, schema: dict | None = None):
    key = hashlib.sha256(json.dumps([model, effort, system, user, draw, schema]).encode()).hexdigest()[:24]
    path = OUT / "cache" / f"{key}.json"
    if not path.exists():
        cmd = ["claude", "-p", "--model", model, "--effort", effort, "--system-prompt", system, "--tools", "",
               "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands",
               "--no-session-persistence", "--output-format", "json"]
        if schema:
            cmd += ["--json-schema", json.dumps(schema)]
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
        p = subprocess.run(cmd, input=user, capture_output=True, text=True, cwd=CWD, env=env, timeout=300)
        rec = json.loads(p.stdout) if p.stdout.strip() else {"is_error": True, "result": p.stderr}
        if rec.get("is_error") or model not in rec.get("modelUsage", {}):
            raise RuntimeError(f"claude -p failed for {model}: {str(rec.get('result'))[:300]}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rec, indent=1))
    rec = json.loads(path.read_text())
    return rec["structured_output"] if schema else rec["result"]


def judge(q: dict, answer: str, draw: int = 0) -> dict:
    return ask(run.JUDGE, run.JUDGE_SYSTEM, run.judge_user(q, answer), effort="medium", draw=draw, schema=run.JUDGE_SCHEMA)


def grader(q: dict) -> dict:
    g, w = DRAWS.map(lambda k: judge(q, q[k]), ("gold_answer", "wrong_answer"))
    return {"gold": g, "wrong": w, "pass": g["verdict"] == 2 and w["verdict"] == 0}


def floor(q: dict) -> dict:
    def one(d: int) -> dict:
        a = run.strip_model_line(ask(run.CONSULTANT, run.agent_system(), q["question"], effort="medium", draw=d))
        return {"answer": a, "score": judge(q, a, d)}

    draws = list(DRAWS.map(one, range(3)))
    v = [x["score"]["verdict"] for x in draws]
    return {"verdicts": v, "draws": draws, "pass": v.count(2) < 2}


def guess(q: dict) -> dict:
    right, wrong = q["options"]

    def one(d: int) -> dict:
        a, b = (right, wrong) if d % 2 == 0 else (wrong, right)
        r = ask(run.CONSULTANT, GUESS_SYSTEM, f"QUESTION\n{q['question']}\n\nA: {a}\nB: {b}", effort="medium",
                draw=d, schema=GUESS_SCHEMA)
        return r | {"right": (r["pick"] == "A") == (d % 2 == 0)}

    draws = list(DRAWS.map(one, range(4)))
    n = sum(x["right"] for x in draws)
    return {"right_of_4": n, "draws": draws, "pass": n < 3}


def packets(q: dict) -> dict:
    n = len(q.get("packet", "").split())
    return {"words": n, "pass": n >= run.PACKET_MIN_WORDS}


def probe() -> dict:
    jobs = []
    for res in json.loads((HERE / "runs/pilot/results.json").read_text())["results"]:
        for arm, truth in (("brief", "LONG"), ("plain", "SHORT")):
            ans = run.strip_model_line(res["trials"][0][arm]["consult"]["answer"])
            jobs += [({"id": res["id"], "truth": truth, "draw": d}, ans) for d in range(3)]
    rows = list(DRAWS.map(lambda j: j[0] | ask(run.JUDGE, run.PROBE_SYSTEM, j[1], effort="low", draw=j[0]["draw"],
                                               schema=run.PROBE_SCHEMA), jobs))
    return {"rows": rows, "right": sum(r["guess"] == r["truth"] for r in rows), "n": len(rows)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("checks", nargs="+", choices=["grader", "floor", "guess", "packets", "probe"])
    ap.add_argument("--questions", nargs="*", default=run.FULL_RUN)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    qs = [run.load_question(i) for i in a.questions]
    ok = True
    with ThreadPoolExecutor(10) as ex:
        for name in a.checks:
            if name == "probe":
                res = probe()
                print(f"probe: right on {res['right']} of {res['n']}: "
                      + " ".join(f"{r['id']}/{r['truth']}->{r['guess']}" for r in res["rows"]))
            else:
                res = dict(zip([q["id"] for q in qs], ex.map(globals()[name], qs)))
                for i, r in res.items():
                    ok &= r["pass"]
                    note = {k: r[k] for k in ("verdicts", "right_of_4", "words") if k in r}
                    if name == "grader":
                        note = {"gold": r["gold"]["verdict"], "wrong": r["wrong"]["verdict"]}
                    print(f"{name} {i}: {'pass' if r['pass'] else 'FAIL'} {note}")
            path = OUT / f"{name}.json"
            old = json.loads(path.read_text()) if path.exists() and name != "probe" else {}
            path.write_text(json.dumps(old | res, indent=1) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
