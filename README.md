# Permission-Aware RAG

> Built with Claude Code from the project brief in *The Forward Deployed Engineer Playbook* (based on insights by Aishwarya Srinivasan). Fictional data; not deployed.


A question-answering system over internal documents where **the model never receives a
chunk the asker is not allowed to see**. Access is decided *before* retrieval, not
after generation, because by then the sensitive text has already reached the model.

Everything is fictional (a made-up software vendor, three made-up customers). It runs
fully offline with no API key: only the answer generator is a mock. Retrieval,
permissions, ingestion and evaluation are real code.

## Quick start
```bash
git clone <repo-url> && cd permission-aware-rag
make install
make demo
```
`make test` runs 61 tests. `make eval` runs the 81-case golden set. `make serve` starts the API.

## The six questions

### 1. Who is the customer?
A fictional vendor's **account managers**, who need to answer "what did we promise this
customer?" without seeing other accounts. Read the one-page [discovery brief](docs/discovery-brief.md),
including the security constraint that shapes everything, and the open questions that could
not be answered. The scenario is invented; no real customer was interviewed.

### 2. What was broken?
Promises live across tickets, chat, policies and a commitments register. A general AI
assistant was blocked by security because it could surface another account's data or
restricted pricing.

### 3. What was built, and what was traded off?

```mermaid
flowchart LR
    subgraph Ingest
      T[Tickets JSON] --> P[Parse + chunk]
      PO[Policies MD] --> P
      C[Chat export TXT] --> P
      CM[Commitments CSV] --> P
      P -->|"account + allowed roles on every chunk;<br/>stale policy versions dropped"| DB[(SQLite)]
    end
    subgraph Query
      Q[Question + user id] --> D[Directory: current role]
      D --> G{{"Permission gate<br/>(SQL filter)"}}
      DB --> G
      G -->|"only visible chunks"| S[Hybrid search]
      S --> R{{"Re-check each chunk"}}
      R --> L[Answer generator]
      L --> A["Cited answer<br/>or refusal"]
      R --> AU[(Audit log)]
    end
```

Trade-offs, stated plainly:
- **Filter before search, in SQL** instead of post-filtering answers. Cost: the rule exists
  twice (SQL and `gate.can_view`), so a test checks they agree for every user and chunk.
- **Keyword statistics come from visible chunks only.** Using the whole corpus would let a
  hidden document change scores. Cost: slightly worse ranking for small candidate sets.
- **Identical refusal** for "forbidden" and "does not exist", so a refusal does not confirm
  that a secret exists. Cost: users get no explanation.
- **Role read fresh on every query**, so a demotion works on the next question. Cost: no
  caching of answers per user (it would break that guarantee).
- **Drop old policy versions at ingest.** Cost: no "what was the policy last year" questions.
- **Plain keyword + trigram search, no embeddings.** Cost: poor on paraphrase (see below).

### 4. How does it work?
`make demo` shows the same question asked by four people. Abridged real output:

```text
> u_am_alder (account_manager) asks: What did we promise Alder Mills about single sign-on?
  model saw : ['T-1001#0', 'commitment:alder-mills#0']
  answer    : ... We promised a working SAML setup by April 30, 2026 ... [T-1001#0]

> u_am_birch (account_manager) asks: What did we promise Alder Mills about single sign-on?
  model saw : nothing (no allowed chunk matched)
  answer    : I can't find that in the documents you have access to.

> u_contractor ... same question ...   -> the same refusal

(u_am_alder is demoted to contractor)
> u_am_alder (contractor) asks: ... -> the same refusal, on the very next question
```
Four sources are ingested (JSON, Markdown with front matter, a chat export, CSV). One chat
line is deliberately malformed; ingestion counts it and moves on.

### 5. How was it evaluated, and what failed?
`eval.py` scores **retrieval and answers separately** over 81 static cases: 40 should be
answered and 41 must be refused (including questions with no answer anywhere in the data).
A generated matrix checks every user against five protected documents, catching both leaks
and over-blocking.

```text
RETRIEVAL & SYSTEM METRICS (real code)
  Secret leakage into model input or output : 0 cases   (must be 0)
  Refusal accuracy (should-refuse cases)    : 40/41 (97%)
  Retrieval recall (should-answer cases)    : 39/40 (97%)
  Stale-data handling                       : 2/2 (100%)
GENERATION & OUTCOME METRICS (offline mock generator, not a language model)
  Answer contains expected facts            : 38/40 (95%)
  Citations valid                           : 39/40 (97%)
PASS 78/81   unexpected FAIL 0   known gaps still failing 3
```

**The three failures, which were kept in the set on purpose:**
1. **H32, cross-account:** a manager asks about an account they cannot see ("what service
   credit did Cedar Freight get?") and gets the *generic* SLA policy instead of a refusal.
   No leak, but it could mislead them into thinking that is Cedar's credit.
2. **H45, paraphrase:** "federated login" does not match "SAML SSO". Keyword search cannot
   bridge that. Real embeddings would help; none were added.
3. **H46, conflicting sources:** a ticket says June, a newer chat message says July. The
   system quotes the older source. Nothing resolves conflicts by date.

**What was found and fixed while building it** (these changed the code, so they are part of
the result, not a footnote):
- The first stemmer treated "promise" and "promised" as different words, so one refusal
  was correct only by accident.
- A customer's name plus one generic word ("promise", "data") made unrelated chunks look
  relevant. Account names are no longer counted as evidence of relevance, in both the keyword
  and the similarity score.
- The mock generator first quoted subject lines instead of the useful sentence; it was changed
  to quote the whole top chunk.
- The API crashed on the first threaded request (SQLite is thread-bound), and the role-change
  endpoint was open to anyone. Both fixed; the endpoint now needs an admin token.
- The gate was mutation-tested. Breaking the SQL filter fails 18 tests. Breaking `can_view`
  alone initially failed only one, because the SQL layer still held, which is what led to
  the agreement test.

**How far to trust these numbers.** The golden set was written from the same data,
while retrieval was developed and tuned against it. There is no held-out set, so 97% is
optimistic. The generation numbers describe a mock that quotes text; they mostly restate
whether retrieval worked. No live model has been run. A live run, a larger independently
written set, and repeated runs are the real next step.

### 6. What would change before a true production rollout?
- **Real identity.** `/ask` trusts the `user_id` in the request body. It must come from a
  verified token. This is the biggest gap.
- **Permission sync.** Access rules are captured at ingest. If a source system changes who
  may see a ticket, this index is wrong until re-ingested. It needs a sync job and a test
  for "source permission changed".
- **Durable state.** The directory and role changes live in memory and vanish on restart.
- **Prompt injection.** A document containing "ignore your instructions" would be passed to
  a real model. The mock cannot show this; a live model needs defences and an eval for it.
- **Real retrieval.** Embeddings plus a reranker, and conflict resolution by date.
- **Scale.** Scoring is linear in the chunks a user can see. Fine for thousands, not millions.
- **Tamper-evident audit log**, and tests of the live model path (`AnthropicLLM` exists but is
  untested; no key was available).
- **Deployment.** It was not deployed anywhere and has no container image.

## Files
| Path | Purpose |
|---|---|
| `permission_rag/gate.py` | The one access rule |
| `permission_rag/ingest.py` | 4 formats to chunks with access metadata; drops stale policy versions |
| `permission_rag/store.py` | SQLite; permission filter runs in SQL |
| `permission_rag/search.py` | Keyword (BM25) + trigram hybrid search |
| `permission_rag/rag.py` | Gate, search, re-check, generate, cite; audit log |
| `permission_rag/llm.py` | Offline mock generator and an untested live adapter |
| `permission_rag/api.py` | FastAPI: `/ask`, `/health`, admin-only `/users/{id}/role` |
| `evals/cases.py`, `eval.py` | Golden set and scorer |
| `docs/` | Discovery brief and runbook |

Tested on Python 3.13 only. Offline use needs only the standard library plus FastAPI for the API.
