"""Scripted walkthrough: the same question, different users, then a role change."""

from .system import build_system

QUESTION = "What did we promise Alder Mills about single sign-on?"


def show(system, user_id: str, question: str) -> None:
    """Ask and print the answer plus exactly what the model was shown."""
    a = system.ask(user_id, question)
    print(f"\n> {user_id} ({system.directory.get(user_id).role}) asks: {question}")
    print(f"  model saw : {a.chunk_ids_sent or 'nothing (no allowed chunk matched)'}")
    print(f"  answer    : {a.text}")


def main() -> None:
    """Run the demo."""
    system, report = build_system()
    print(f"Ingested {report.chunks} chunks from {len(report.files)} files "
          f"(dropped stale: {report.superseded}; skipped bad chat lines: {report.skipped_lines})")
    print("Mode: offline mock generator (no API key needed)")

    print("\n== 1. Same question, different people ==")
    for user in ("u_am_alder", "u_am_birch", "u_contractor"):
        show(system, user, QUESTION)

    print("\n== 2. A secret the exec may see and nobody else may ==")
    show(system, "u_exec", "What budget is set for Project Lantern?")
    show(system, "u_support", "What budget is set for Project Lantern?")

    print("\n== 3. Stale data: refund policy v1 (30 days) was superseded by v2 (14 days) ==")
    show(system, "u_support", "How long do customers have to request a refund?")

    print("\n== 4. Role change takes effect on the very next question ==")
    system.directory.set_role("u_am_alder", "contractor")
    print("  (u_am_alder was just demoted to contractor)")
    show(system, "u_am_alder", QUESTION)

    print(f"\nAudit log holds {len(system.audit.entries)} entries: one per question, listing exactly which chunks reached the model.")


if __name__ == "__main__":
    main()
