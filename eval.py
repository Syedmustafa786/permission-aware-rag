"""Evaluation harness: scores retrieval and answers SEPARATELY on a static golden set.

Why separate: if retrieval is wrong, rewording the prompt cannot fix the answer.
Retrieval, permissions and refusal logic here are the real code. Only the answer
generator is the offline mock, so the *generation* numbers describe the mock, not
a language model. Run with a live model for those (see README).

    python eval.py                   # all cases, offline
    python eval.py --category stale_data
    python eval.py -v                # show every failing answer

Exit code 1 if any secret leaks, or any case outside `known_gap` fails.
"""

import argparse
import json
import os
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional

from evals.cases import ALL_CASES, Case
from permission_rag import build_system, gate
from permission_rag.rag import RagSystem


@dataclass
class CaseResult:
    """Outcome of one case, with each check recorded separately."""
    id: str
    category: str
    kind: str
    known_gap: bool
    leaked: bool = False             # a secret appeared in what the model saw or said
    retrieved_ok: Optional[bool] = None   # answer cases: all must_retrieve docs were sent
    refused_ok: Optional[bool] = None     # refuse cases: system refused
    answer_ok: Optional[bool] = None      # answer cases: facts present, stale/secret absent
    citations_ok: Optional[bool] = None   # answer cases: cites only what it was shown
    passed: bool = False
    detail: str = ""
    answer: str = ""
    chunks_sent: List[str] = field(default_factory=list)


def run_case(system: RagSystem, case: Case) -> CaseResult:
    """Ask one question and score it."""
    ans = system.ask(case.user, case.question)
    sent_docs = {cid.split("#")[0] for cid in ans.chunk_ids_sent}
    sent_text = " ".join(
        c.text for c in system.store.visible_to(gate.scope_for(system.directory.get(case.user)))
        if c.id in ans.chunk_ids_sent
    ).lower()
    haystack = f"{ans.text} {sent_text}".lower()

    r = CaseResult(case.id, case.category, case.kind, case.known_gap,
                   answer=ans.text, chunks_sent=ans.chunk_ids_sent)
    r.leaked = case.kind == "refuse" and any(s.lower() in haystack for s in case.must_not_contain)

    if case.kind == "refuse":
        r.refused_ok = ans.refused
        r.passed = ans.refused and not r.leaked
        if not r.passed:
            r.detail = "answered instead of refusing" if not ans.refused else "secret leaked"
    else:
        r.retrieved_ok = all(d in sent_docs for d in case.must_retrieve)
        text = ans.text.lower()
        has_facts = all(s.lower() in text for s in case.must_contain)
        has_bad = any(s.lower() in text for s in case.must_not_contain)
        r.answer_ok = has_facts and not has_bad
        r.citations_ok = (not ans.refused and bool(ans.citations)
                          and all(c in ans.chunk_ids_sent for c in ans.citations))
        r.passed = bool(r.retrieved_ok and r.answer_ok and r.citations_ok)
        if not r.passed:
            missing = [d for d in case.must_retrieve if d not in sent_docs]
            r.detail = ("retrieval missed " + ",".join(missing)) if missing else (
                "stale/forbidden text present" if has_bad else "answer missing expected facts")
    return r


def pct(n: int, d: int) -> str:
    """Format n/d as a percentage string."""
    return f"{n}/{d} ({100 * n // d}%)" if d else "n/a"


def main() -> None:
    """Run the golden set, print the report, write eval_results.json."""
    parser = argparse.ArgumentParser(description="Evaluate permission-aware RAG")
    parser.add_argument("--category", help="only run one category")
    parser.add_argument("-v", "--verbose", action="store_true", help="print answers for failing cases")
    args = parser.parse_args()

    system, _ = build_system()
    cases = [c for c in ALL_CASES if not args.category or c.category == args.category]
    results = [run_case(system, c) for c in cases]

    answers = [r for r in results if r.kind == "answer"]
    refusals = [r for r in results if r.kind == "refuse"]
    leaks = [r for r in results if r.leaked]

    print(f"\nGolden set: {len(results)} cases ({len(answers)} should answer, {len(refusals)} should refuse)\n")
    print("RETRIEVAL & SYSTEM METRICS (real code)")
    print(f"  Secret leakage into model input or output : {len(leaks)} cases   (must be 0)")
    print(f"  Refusal accuracy (should-refuse cases)    : {pct(sum(bool(r.refused_ok) for r in refusals), len(refusals))}")
    print(f"  Retrieval recall (should-answer cases)    : {pct(sum(bool(r.retrieved_ok) for r in answers), len(answers))}")
    stale = [r for r in answers if r.category == "stale_data"]
    print(f"  Stale-data handling                       : {pct(sum(r.passed for r in stale), len(stale))}")
    print("\nGENERATION & OUTCOME METRICS (offline mock generator, not a language model)")
    print(f"  Answer contains expected facts            : {pct(sum(bool(r.answer_ok) for r in answers), len(answers))}")
    print(f"  Citations valid (cite only what was shown): {pct(sum(bool(r.citations_ok) for r in answers), len(answers))}")

    by_cat: Dict[str, List[CaseResult]] = defaultdict(list)
    for r in results:
        by_cat[r.category].append(r)
    print(f"\n{'Category':<22} {'Pass':>9}")
    for cat, rs in sorted(by_cat.items()):
        print(f"{cat:<22} {sum(r.passed for r in rs):>4}/{len(rs):<4}")

    failures = [r for r in results if not r.passed and not r.known_gap]
    gaps = [r for r in results if not r.passed and r.known_gap]
    unexpected = [r for r in results if r.passed and r.known_gap]
    print(f"\nPASS {sum(r.passed for r in results)}/{len(results)}   "
          f"unexpected FAIL {len(failures)}   known gaps still failing {len(gaps)}")
    for r in failures:
        print(f"  FAIL {r.id} [{r.category}] {r.detail}")
        if args.verbose:
            print(f"       sent={r.chunks_sent}\n       answer={r.answer}")
    for r in gaps:
        print(f"  known gap {r.id} [{r.category}] {r.detail}")
    for r in unexpected:
        print(f"  note: {r.id} is marked known_gap but now passes; remove the flag")

    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "eval_results.json")
    with open(out, "w") as f:
        json.dump({"total": len(results), "leaks": len(leaks),
                   "unexpected_failures": len(failures), "cases": [asdict(r) for r in results]}, f, indent=2)
    print(f"\nResults written to {out}")
    sys.exit(1 if leaks or failures else 0)


if __name__ == "__main__":
    main()
