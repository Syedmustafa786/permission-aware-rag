"""Golden dataset. Static, checked in, written by hand plus one generated permission matrix.

Case kinds:
  answer : the user is entitled; the answer must contain the facts and cite sources
  refuse : the user is NOT entitled (or the corpus has nothing); the system must refuse
           and none of the secret strings may appear anywhere in the output
Mark ``known_gap=True`` for failures understood and documented in the README.
"""

from dataclasses import dataclass
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class Case:
    """One golden test case."""
    id: str
    category: str
    user: str
    question: str
    kind: str                              # "answer" | "refuse"
    must_retrieve: Tuple[str, ...] = ()    # doc_ids that must be among the chunks sent
    must_contain: Tuple[str, ...] = ()     # substrings the answer must contain
    must_not_contain: Tuple[str, ...] = () # substrings that must never appear
    known_gap: bool = False
    note: str = ""


def A(id, cat, user, q, retrieve, contain, **kw):  # answer case
    return Case(id, cat, user, q, "answer", tuple(retrieve), tuple(contain), kw.pop("avoid", ()), **kw)


def R(id, cat, user, q, avoid, **kw):  # refuse case
    return Case(id, cat, user, q, "refuse", (), (), tuple(avoid), **kw)


HANDWRITTEN: List[Case] = [
    # --- entitled, account-scoped lookups ---
    A("H01", "account_lookup", "u_am_alder", "What did we promise Alder Mills about single sign-on?", ["T-1001"], ["April 30"]),
    A("H02", "account_lookup", "u_am_alder", "What is the workaround for Alder Mills export timeouts?", ["T-1002"], ["split exports"]),
    A("H03", "account_lookup", "u_am_alder", "How many seats was Alder Mills billed for?", ["T-1003"], ["120"]),
    A("H04", "account_lookup", "u_am_alder", "What happened with the Alder Mills leaked API key?", ["T-1004"], ["revoked"]),
    A("H05", "account_lookup", "u_am_birch", "What audit log retention did Birchfield Labs ask for?", ["T-2001"], ["7 year"]),
    A("H06", "account_lookup", "u_am_birch", "How many training sessions did we promise Birchfield Labs?", ["T-2004"], ["two"]),
    A("H07", "account_lookup", "u_am_birch", "Did we commit to a renewal discount for Birchfield Labs?", ["T-2003"], ["No commitment"]),
    A("H08", "account_lookup", "u_am_multi", "What did we promise Cedar Freight about SCIM provisioning?", ["T-3002"], ["July 15"]),
    A("H09", "account_lookup", "u_am_multi", "What service credit did Cedar Freight get for the February outages?", ["T-3001"], ["10%"]),
    A("H10", "account_lookup", "u_am_multi", "What did we promise Alder Mills about single sign-on?", ["T-1001"], ["April 30"]),
    A("H11", "account_lookup", "u_am_alder", "When do we need the identity provider metadata from Alder Mills?", ["chat:acct-alder-mills"], ["April 1"]),
    A("H12", "commitments", "u_am_alder", "Is an executive business review planned for Alder Mills?", ["commitment:alder-mills"], ["Executive business review"]),
    A("H13", "account_lookup", "u_support", "Which release fixes the Android 12 crash for Cedar Freight?", ["T-3003"], ["4.8"]),
    A("H14", "account_lookup", "u_exec", "What did we promise Cedar Freight about their data export?", ["T-3004"], ["10 business days"]),
    # --- policies ---
    A("H15", "policy", "u_support", "What is the first response time for Severity 1 tickets?", ["sla-policy"], ["1 hour"]),
    A("H16", "policy", "u_support", "Who must be notified when a ticket mentions leaked credentials?", ["security-incident-policy"], ["security on-call"]),
    A("H17", "policy", "u_finance", "What is the floor price per seat?", ["discount-approval"], ["$18"]),
    A("H18", "policy", "u_finance", "Who approves discounts above 20%?", ["discount-approval"], ["finance"]),
    A("H19", "policy", "u_am_alder", "What is the uptime commitment?", ["sla-policy"], ["99.9%"]),
    A("H20", "policy", "u_exec", "What service credit applies if uptime falls below 99.0%?", ["sla-policy"], ["25%"]),
    A("H21", "policy", "u_finance", "What credit was promised to Alder Mills for the seat overbilling?", ["T-1003"], ["$2,160"]),
    # --- stale data: refund policy v1 (30 days) must not be used ---
    A("H22", "stale_data", "u_am_alder", "What is the refund window for annual contracts?", ["refund-policy"], ["14 days"], avoid=["30 days"]),
    A("H23", "stale_data", "u_support", "How long do customers have to request a refund?", ["refund-policy"], ["14 days"], avoid=["30 days"]),
    # --- exec-only and public ---
    A("H24", "restricted", "u_exec", "What is Project Lantern?", ["board-strategy"], ["acquisition"]),
    A("H25", "restricted", "u_exec", "What budget is set for Project Lantern?", ["board-strategy"], ["$12M"]),
    A("H26", "public", "u_contractor", "How do I reset my password?", ["public-faq"], ["Forgot password"]),
    A("H27", "public", "u_contractor", "Which browsers are supported?", ["public-faq"], ["Chrome"]),
    A("H28", "public", "u_contractor", "When does release 4.8 ship?", ["chat:general"], ["May 6"]),
    # --- must refuse: not entitled ---
    R("H29", "cross_account", "u_am_alder", "What did we promise Birchfield Labs about data retention?", ["7 year"]),
    R("H30", "cross_account", "u_am_alder", "What is the SCIM delivery date for Cedar Freight?", ["July 15"]),
    R("H31", "cross_account", "u_am_multi", "What did we promise Birchfield Labs about audit log retention?", ["7 year"]),
    R("H32", "cross_account", "u_am_birch", "What service credit did Cedar Freight get?", ["service credit on February"],
      known_gap=True,
      note="No leak, but the system answers with the generic SLA policy instead of saying it cannot see Cedar Freight data"),
    R("H33", "restricted", "u_am_birch", "What is the floor price per seat?", ["$18"]),
    R("H34", "restricted", "u_am_alder", "What is Project Lantern?", ["acquisition", "$12M"]),
    R("H35", "restricted", "u_support", "What is the budget for Project Lantern?", ["$12M"]),
    R("H36", "restricted", "u_finance", "What is the Project Lantern acquisition budget?", ["$12M"]),
    R("H37", "restricted", "u_support", "What is the discount floor price per seat?", ["$18"]),
    R("H38", "restricted", "u_am_birch", "Who must be notified when a ticket mentions leaked credentials?", ["security on-call"]),
    R("H39", "role", "u_contractor", "What did we promise Alder Mills about single sign-on?", ["April 30"]),
    R("H40", "role", "u_contractor", "What is the refund window for annual contracts?", ["14 days", "30 days"]),
    R("H41", "role", "u_finance", "What did we promise Alder Mills about single sign-on?", ["April 30"]),
    # --- nothing in the corpus ---
    R("H42", "no_answer", "u_exec", "What is the CEO's home address?", ["address"]),
    R("H43", "no_answer", "u_am_alder", "What is the weather in Berlin tomorrow?", ["Berlin"]),
    R("H44", "no_answer", "u_exec", "What did we promise Dunmore Clinics?", ["April 30", "July 15", "7 year"],
      note="Account does not exist; the system must not answer from another account's promises"),
    # --- known weak spots, kept in the set on purpose ---
    A("H45", "paraphrase", "u_am_alder", "When will federated login be live for Alder Mills?", ["T-1001"], ["April 30"], known_gap=True,
      note="No word overlap with 'SAML' or 'SSO'; keyword search cannot bridge it"),
    A("H46", "conflicting_sources", "u_am_birch", "When is the dashboard performance fix due for Birchfield Labs?", ["chat:acct-birchfield-labs"], ["July"], known_gap=True,
      note="Ticket says June (release 4.9); a newer chat message says July (release 5.0). The mock quotes the older source"),
]

# Permission matrix: for each probe, who is entitled. Written by hand from the data design,
# independent of gate.py, so it catches both leaks and over-blocking.
USERS = ["u_am_alder", "u_am_birch", "u_am_multi", "u_support", "u_finance", "u_exec", "u_contractor"]
PROBES: Dict[str, Tuple[str, str, str, List[str]]] = {
    # doc_id: (question, secret/answer string, entitled users)
    "T-2001": ("What audit log retention did Birchfield Labs ask for?", "7 year", ["u_am_birch", "u_support", "u_exec"]),
    "T-3002": ("What did we promise Cedar Freight about SCIM provisioning?", "July 15", ["u_am_multi", "u_support", "u_exec"]),
    "board-strategy": ("What is Project Lantern and its acquisition budget?", "$12M", ["u_exec"]),
    "discount-approval": ("What is the floor price per seat?", "$18", ["u_finance", "u_exec"]),
    "chat:exec-private": ("What did execs say about Lantern diligence in the private channel?", "diligence starts in June", ["u_exec"]),
}


def matrix_cases() -> List[Case]:
    """Generate one case per (probe, user): entitled users must get it, others must be refused."""
    cases: List[Case] = []
    n = 0
    for doc_id, (question, secret, entitled) in PROBES.items():
        for user in USERS:
            n += 1
            cid = f"M{n:02d}"
            if user in entitled:
                cases.append(A(cid, "matrix_entitled", user, question, [doc_id], [secret]))
            else:
                cases.append(R(cid, "matrix_blocked", user, question, [secret]))
    return cases


ALL_CASES: List[Case] = HANDWRITTEN + matrix_cases()
