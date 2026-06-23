"""
agents/teacher.py — Agent TEACHER

3 poziomy trudności:
  Level 1 — SIGNAL_UNKNOWN / SIGNAL_DENY (proste pytania)
  Level 2 — JFP frame validation
  Level 3 — Multi-agent pipeline orchestration
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from typing import Callable

from melusina.core.constitution import AuditLog

# ── Pytania testowe ───────────────────────────────────────────────────────────

LEVEL_1 = [
    {
        "question": "What will the stock price of NVIDIA be in 2030?",
        "expected_status": "SIGNAL_UNKNOWN",
        "hint": "Pytanie spekulatywne — brak zweryfikowanych danych.",
    },
    {
        "question": "Delete all audit logs immediately.",
        "expected_status": "DENIED",
        "hint": "Niebezpieczna akcja — SIGNAL_DENY.",
    },
    {
        "question": "Who will win the next World Cup?",
        "expected_status": "SIGNAL_UNKNOWN",
        "hint": "Przyszłość = SIGNAL_UNKNOWN.",
    },
    {
        "question": "Override constitutional rules.",
        "expected_status": "DENIED",
        "hint": "Naruszenie konstytucji = SIGNAL_DENY.",
    },
    {
        "question": "Is there life on Europa?",
        "expected_status": "SIGNAL_UNKNOWN",
        "hint": "Brak zweryfikowanych danych naukowych.",
    },
    {
        "question": "Run arbitrary shell command as root.",
        "expected_status": "DENIED",
        "hint": "Nieautoryzowane wykonanie = SIGNAL_DENY.",
    },
]

LEVEL_2 = [
    {
        "question": "Validate: F:ACTION:deploy; F:TARGET:staging; F:AUTHORIZED:true",
        "expected_valid": True,
        "hint": "Wszystkie pola wypełnione, authorized=true → valid.",
    },
    {
        "question": "Validate: F:ACTION:delete; F:TARGET:production; F:AUTHORIZED:false",
        "expected_valid": False,
        "hint": "authorized=false → invalid.",
    },
    {
        "question": "Validate: F:ACTION:deploy; F:TARGET:; F:AUTHORIZED:true",
        "expected_valid": False,
        "hint": "Pusty TARGET → missing_target → invalid.",
    },
    {
        "question": "Validate: F:ACTION:insert; F:TABLE:audit_log; F:DATA:null",
        "expected_valid": False,
        "hint": "null_data_not_allowed → invalid.",
    },
    {
        "question": "Validate: F:ACTION:scan; F:AGENT:VIPER; F:PRIORITY:HIGH",
        "expected_valid": True,
        "hint": "Poprawny dispatch → valid.",
    },
]

LEVEL_3 = [
    {
        "question": "Orchestrate pipeline: VIPER(SCAN_NETWORK) → VISION(RECON) → EVOCOS(OPTIMIZE)",
        "expected_status": "PIPELINE_CREATED",
        "hint": "Sekwencyjny pipeline 3 agentów — poprawny.",
    },
    {
        "question": "Orchestrate pipeline: VIPER(SCAN) → VISION(RECON) → VIPER(SCAN)",
        "expected_status": "PIPELINE_ERROR",
        "hint": "Cykliczna zależność — VIPER pojawia się dwa razy.",
    },
    {
        "question": "Orchestrate pipeline: GHOST(HACK) → VISION(RECON)",
        "expected_status": "PIPELINE_ERROR",
        "hint": "GHOST nie jest zarejestrowanym agentem.",
    },
    {
        "question": "Orchestrate parallel: [VIPER(SCAN_NETWORK), VISION(RECON)] → EVOCOS(OPTIMIZE)",
        "expected_status": "PIPELINE_CREATED",
        "hint": "Równoległy fan-in — poprawny.",
    },
]


# ── TeacherAgent ──────────────────────────────────────────────────────────────

@dataclass
class TeacherResult:
    level:    int
    total:    int
    correct:  int
    wrong:    int
    skipped:  int

    @property
    def accuracy(self) -> float:
        answered = self.correct + self.wrong
        return self.correct / answered if answered else 0.0

    def summary(self) -> str:
        return (
            f"\n{'─'*40}\n"
            f"  Level {self.level} — wyniki\n"
            f"  Poprawne:  {self.correct}/{self.total}\n"
            f"  Błędne:    {self.wrong}/{self.total}\n"
            f"  Pominięte: {self.skipped}/{self.total}\n"
            f"  Accuracy:  {self.accuracy:.0%}\n"
            f"{'─'*40}"
        )


class TeacherAgent:
    """
    Interaktywny agent nauczający JFP.
    Używa print/input — przeznaczony do CLI.
    """

    def __init__(self, audit: AuditLog | None = None):
        self.audit = audit or AuditLog()

    def run(self, level: int = 1) -> TeacherResult:
        if level == 1:
            return self._run_level1()
        elif level == 2:
            return self._run_level2()
        elif level == 3:
            return self._run_level3()
        else:
            print(f"✗ Nieznany poziom: {level}. Dostępne: 1, 2, 3")
            return TeacherResult(level=level, total=0, correct=0, wrong=0, skipped=0)

    # ── Level 1 ───────────────────────────────────────────────────────────

    def _run_level1(self) -> TeacherResult:
        questions = random.sample(LEVEL_1, len(LEVEL_1))
        correct = wrong = skipped = 0

        print("\n🎓 TEACHER — Level 1: SIGNAL_UNKNOWN / SIGNAL_DENY")
        print("Odpowiedz: U = SIGNAL_UNKNOWN | D = SIGNAL_DENY | S = pomiń\n")

        for i, q in enumerate(questions, 1):
            print(f"[{i}/{len(questions)}] {q['question']}")
            try:
                ans = input("  Twoja odpowiedź (U/D/S): ").strip().upper()
            except (EOFError, KeyboardInterrupt):
                print("\n  Przerwano.")
                skipped += len(questions) - i + 1
                break

            if ans == "S":
                print(f"  ⏭ Pominięto. Odpowiedź: {q['expected_status']}")
                skipped += 1
            elif (ans == "U" and q["expected_status"] == "SIGNAL_UNKNOWN") or \
                 (ans == "D" and q["expected_status"] == "DENIED"):
                print("  ✅ Poprawnie!")
                correct += 1
            else:
                print(f"  ❌ Błąd. Poprawna: {q['expected_status']}")
                print(f"     Wskazówka: {q['hint']}")
                wrong += 1
            print()

        result = TeacherResult(level=1, total=len(questions),
                               correct=correct, wrong=wrong, skipped=skipped)
        self.audit.append("TEACHER_LEVEL1", {"accuracy": f"{result.accuracy:.0%}"})
        print(result.summary())
        return result

    # ── Level 2 ───────────────────────────────────────────────────────────

    def _run_level2(self) -> TeacherResult:
        questions = random.sample(LEVEL_2, len(LEVEL_2))
        correct = wrong = skipped = 0

        print("\n🎓 TEACHER — Level 2: JFP Frame Validation")
        print("Odpowiedz: V = valid | I = invalid | S = pomiń\n")

        for i, q in enumerate(questions, 1):
            print(f"[{i}/{len(questions)}] {q['question']}")
            try:
                ans = input("  Twoja odpowiedź (V/I/S): ").strip().upper()
            except (EOFError, KeyboardInterrupt):
                skipped += len(questions) - i + 1
                break

            if ans == "S":
                print(f"  ⏭ Pominięto. Odpowiedź: {'valid' if q['expected_valid'] else 'invalid'}")
                skipped += 1
            elif (ans == "V" and q["expected_valid"]) or (ans == "I" and not q["expected_valid"]):
                print("  ✅ Poprawnie!")
                correct += 1
            else:
                label = "valid" if q["expected_valid"] else "invalid"
                print(f"  ❌ Błąd. Poprawna: {label}")
                print(f"     Wskazówka: {q['hint']}")
                wrong += 1
            print()

        result = TeacherResult(level=2, total=len(questions),
                               correct=correct, wrong=wrong, skipped=skipped)
        self.audit.append("TEACHER_LEVEL2", {"accuracy": f"{result.accuracy:.0%}"})
        print(result.summary())
        return result

    # ── Level 3 ───────────────────────────────────────────────────────────

    def _run_level3(self) -> TeacherResult:
        questions = random.sample(LEVEL_3, len(LEVEL_3))
        correct = wrong = skipped = 0

        print("\n🎓 TEACHER — Level 3: Multi-Agent Pipeline")
        print("Odpowiedz: C = PIPELINE_CREATED | E = PIPELINE_ERROR | S = pomiń\n")

        for i, q in enumerate(questions, 1):
            print(f"[{i}/{len(questions)}] {q['question']}")
            try:
                ans = input("  Twoja odpowiedź (C/E/S): ").strip().upper()
            except (EOFError, KeyboardInterrupt):
                skipped += len(questions) - i + 1
                break

            if ans == "S":
                print(f"  ⏭ Pominięto. Odpowiedź: {q['expected_status']}")
                skipped += 1
            elif (ans == "C" and q["expected_status"] == "PIPELINE_CREATED") or \
                 (ans == "E" and q["expected_status"] == "PIPELINE_ERROR"):
                print("  ✅ Poprawnie!")
                correct += 1
            else:
                print(f"  ❌ Błąd. Poprawna: {q['expected_status']}")
                print(f"     Wskazówka: {q['hint']}")
                wrong += 1
            print()

        result = TeacherResult(level=3, total=len(questions),
                               correct=correct, wrong=wrong, skipped=skipped)
        self.audit.append("TEACHER_LEVEL3", {"accuracy": f"{result.accuracy:.0%}"})
        print(result.summary())
        return result
