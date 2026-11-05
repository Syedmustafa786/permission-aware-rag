# Discovery brief: permission-aware knowledge for account managers

> **This is a fictional scenario.** The company (Quillstack), its customers and its
> people are invented. No real customer was interviewed. The constraints below are
> plausible, not observed. Treat the brief as a design exercise.

## Customer
Quillstack sells workflow analytics software to mid-size companies. Its **account
managers** (AMs) each own 2 to 5 customer accounts. They work from support tickets,
policy documents, chat exports and a commitments register.

## The problem
An AM walking into a renewal call needs one answer fast: **"What did we promise this
customer?"** Today that means searching four systems. They have tried a general AI
assistant, and the security team blocked it.

## The constraint that makes this hard
Security's position, in plain words:
1. An AM must never see another AM's accounts. Not in an answer, not in a citation.
2. Finance pricing floors and the board's strategy notes must stay with their owners.
3. When an AM is reassigned, access must end **immediately**, not at the next sync.
4. "We filter the answer afterwards" is not acceptable. If a restricted chunk
   reaches the model, that is already a disclosure.
5. Only SQLite or Postgres is approved. No new vector database this year.

## What success looks like
- AMs get a cited answer in seconds for questions about their own accounts.
- Security can prove, from a log, exactly which chunks each model call received.
- Outdated policy text never appears in an answer.

## Out of scope for this build
Single sign-on integration, syncing permissions from the source systems, scale beyond
thousands of documents, and any customer-facing use.

## Open questions I could not answer without a real customer
- How fast must a role change take effect? (I assumed: the next query.)
- Who owns the permission mapping when a source system changes its own access rules?
- Is a refusal that does not explain itself acceptable to AMs, or will they ask for a reason?
