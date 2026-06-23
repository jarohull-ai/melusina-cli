"""
agents/explorer.py — Agent EXPLORER

TODO: Autonomiczny agent eksplorujący przestrzeń możliwych pytań JFP.
      Generuje nowe przykłady treningowe na podstawie słabych punktów modelu.

Planowane funkcje:
  - Analiza test_fails.jsonl → identyfikacja słabych kategorii
  - Generowanie nowych pytań w słabych obszarach
  - Auto-augmentacja datasetu
  - Raport: "model słaby w X, Y, Z"
"""

from __future__ import annotations

from melusina.core.constitution import AuditLog


class ExplorerAgent:
    """
    Agent EXPLORER — stub.
    Pełna implementacja w następnej iteracji.
    """

    def __init__(self, audit: AuditLog | None = None):
        self.audit = audit or AuditLog()

    def run(self) -> None:
        print("\n🔭 EXPLORER — Agent eksploracji (stub)")
        print("   Status: TODO — implementacja w następnej iteracji")
        print()
        print("   Planowane funkcje:")
        print("   → Analiza ~/.jfp/test_fails.jsonl")
        print("   → Identyfikacja słabych kategorii modelu")
        print("   → Auto-generowanie nowych przykładów treningowych")
        print("   → Raport słabych punktów")
        print()
        self.audit.append("EXPLORER_RUN", {"status": "stub"})
