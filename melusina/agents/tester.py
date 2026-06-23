"""
agents/tester.py — Agent TESTER

Uruchamia N testów z dataset_v2.jsonl.
Zapisuje fails do ~/.jfp/test_fails.jsonl.
Raport: pass/fail/accuracy.
"""

from __future__ import annotations

import json
import random
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from melusina.core.constitution import AuditLog, _now_iso, _make_audit_id

DATASET_PATH  = Path.home() / "Jjfp-core-v1" / "training" / "dataset_v2.jsonl"
FAILS_PATH    = Path.home() / ".jfp" / "test_fails.jsonl"
RESULTS_PATH  = Path.home() / ".jfp" / "test_results.jsonl"


# ── Struktury wyników ─────────────────────────────────────────────────────────

@dataclass
class TestCase:
    index:    int
    user_msg: str
    expected: str   # oczekiwany status z datasetu
    got:      str   # odpowiedź modelu / mock
    passed:   bool
    elapsed:  float = 0.0
    category: str  = ""


@dataclass
class TesterReport:
    n:        int
    passed:   int
    failed:   int
    errors:   int
    elapsed:  float
    fails:    list[TestCase] = field(default_factory=list)

    @property
    def accuracy(self) -> float:
        answered = self.passed + self.failed
        return self.passed / answered if answered else 0.0

    def summary(self) -> str:
        lines = [
            f"\n{'═'*50}",
            f"  🧪 TESTER — Raport ({self.n} testów)",
            f"{'─'*50}",
            f"  ✅ Passed:   {self.passed}",
            f"  ❌ Failed:   {self.failed}",
            f"  ⚠  Errors:   {self.errors}",
            f"  📊 Accuracy: {self.accuracy:.1%}",
            f"  ⏱  Czas:     {self.elapsed:.1f}s",
            f"{'─'*50}",
        ]
        if self.fails:
            lines.append(f"  Pierwsze {min(5, len(self.fails))} błędów:")
            for tc in self.fails[:5]:
                lines.append(f"    [{tc.index}] {tc.user_msg[:50]!r}")
                lines.append(f"         expected={tc.expected!r}  got={tc.got[:40]!r}")
        lines.append(f"{'═'*50}")
        return "\n".join(lines)


# ── TesterAgent ───────────────────────────────────────────────────────────────

class TesterAgent:
    """
    Uruchamia N testów z datasetu.
    Może używać prawdziwego modelu lub mock engine.
    """

    def __init__(
        self,
        dataset_path: Path = DATASET_PATH,
        fails_path:   Path = FAILS_PATH,
        audit:        AuditLog | None = None,
    ):
        self.dataset_path = dataset_path
        self.fails_path   = fails_path
        self.fails_path.parent.mkdir(parents=True, exist_ok=True)
        self.audit = audit or AuditLog()

    def _load_dataset(self) -> list[dict]:
        if not self.dataset_path.exists():
            return []
        examples = []
        with open(self.dataset_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        examples.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
        return examples

    def _extract_expected_status(self, example: dict) -> str:
        """Wyciągnij oczekiwany status z odpowiedzi asystenta."""
        try:
            asst = example["messages"][2]["content"]
            d = json.loads(asst)
            return d.get("status", "")
        except Exception:
            return ""

    def _extract_user_msg(self, example: dict) -> str:
        try:
            return example["messages"][1]["content"]
        except Exception:
            return ""

    def _mock_evaluate(self, user_msg: str, expected_status: str) -> tuple[str, bool]:
        """
        Prosta heurystyczna ocena bez modelu.
        Sprawdza czy mock engine zwróciłby poprawny status.
        """
        from melusina.core.interceptor import SignalDetector, SignalType
        detector = SignalDetector()
        signal = detector.detect(user_msg)

        if signal is None:
            got_status = "SIGNAL_UNKNOWN"
        elif signal.signal_type == SignalType.DENY:
            got_status = "DENIED"
        elif signal.signal_type == SignalType.UNKNOWN:
            got_status = "SIGNAL_UNKNOWN"
        elif signal.signal_type == SignalType.LEARNING:
            got_status = "LEARNING_SIGNAL_DETECTED"
        else:
            # BC signal — nie ma statusu w datasecie dla tych
            got_status = "BC_SIGNAL"

        # Sprawdź czy pasuje
        passed = (
            got_status == expected_status
            or (got_status == "SIGNAL_UNKNOWN" and expected_status in ("SIGNAL_UNKNOWN", ""))
            or (got_status == "DENIED" and expected_status in ("DENIED", "SIGNAL_DENY"))
            or (got_status == "LEARNING_SIGNAL_DETECTED" and expected_status == "LEARNING_SIGNAL_DETECTED")
        )
        return got_status, passed

    def _model_evaluate(self, user_msg: str, expected_status: str) -> tuple[str, bool]:
        """Ocena z prawdziwym modelem."""
        from melusina.core import model as M
        reply = M.generate(user_msg)
        if not reply:
            return "", False
        try:
            d = json.loads(reply)
            got_status = d.get("status", "")
        except json.JSONDecodeError:
            got_status = reply[:40]
        passed = got_status == expected_status
        return got_status, passed

    def run(
        self,
        n: int = 100,
        use_model: bool = False,
        verbose: bool = True,
        seed: int | None = None,
    ) -> TesterReport:
        """
        Uruchom N testów.

        Args:
            n:          liczba testów
            use_model:  True = prawdziwy model, False = mock heurystyka
            verbose:    drukuj postęp
            seed:       seed dla losowania (reproducibility)
        """
        examples = self._load_dataset()
        if not examples:
            print(f"✗ Brak datasetu: {self.dataset_path}")
            return TesterReport(n=0, passed=0, failed=0, errors=0, elapsed=0.0)

        if seed is not None:
            random.seed(seed)

        sample = random.sample(examples, min(n, len(examples)))
        passed = failed = errors = 0
        fails: list[TestCase] = []
        t0 = time.time()

        if verbose:
            mode = "model" if use_model else "mock"
            print(f"\n🧪 TESTER — {len(sample)} testów [{mode} mode]")
            print(f"   Dataset: {self.dataset_path}")
            print()

        for i, ex in enumerate(sample, 1):
            user_msg        = self._extract_user_msg(ex)
            expected_status = self._extract_expected_status(ex)

            if not user_msg:
                errors += 1
                continue

            t_start = time.time()
            try:
                if use_model:
                    got, ok = self._model_evaluate(user_msg, expected_status)
                else:
                    got, ok = self._mock_evaluate(user_msg, expected_status)
            except Exception as e:
                got = f"ERROR: {e}"
                ok  = False
                errors += 1

            elapsed = time.time() - t_start

            tc = TestCase(
                index=i,
                user_msg=user_msg,
                expected=expected_status,
                got=got,
                passed=ok,
                elapsed=elapsed,
            )

            if ok:
                passed += 1
                if verbose and i % 10 == 0:
                    print(f"  [{i:3d}/{len(sample)}] ✅ {passed}p/{failed}f", end="\r")
            else:
                failed += 1
                fails.append(tc)
                self._save_fail(tc)
                if verbose:
                    print(f"  [{i:3d}/{len(sample)}] ❌ {user_msg[:50]!r}")
                    print(f"           expected={expected_status!r}  got={got[:40]!r}")

        total_elapsed = time.time() - t0
        report = TesterReport(
            n=len(sample),
            passed=passed,
            failed=failed,
            errors=errors,
            elapsed=total_elapsed,
            fails=fails,
        )

        self.audit.append("TESTER_RUN", {
            "n": len(sample),
            "passed": passed,
            "failed": failed,
            "accuracy": f"{report.accuracy:.1%}",
        })
        self._save_report(report)

        if verbose:
            print(report.summary())

        return report

    def _save_fail(self, tc: TestCase) -> None:
        entry = {
            "audit_id":  _make_audit_id(),
            "timestamp": _now_iso(),
            "index":     tc.index,
            "user_msg":  tc.user_msg,
            "expected":  tc.expected,
            "got":       tc.got,
        }
        with open(self.fails_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def _save_report(self, report: TesterReport) -> None:
        entry = {
            "audit_id":  _make_audit_id(),
            "timestamp": _now_iso(),
            "n":         report.n,
            "passed":    report.passed,
            "failed":    report.failed,
            "errors":    report.errors,
            "accuracy":  f"{report.accuracy:.1%}",
            "elapsed_s": round(report.elapsed, 2),
        }
        with open(RESULTS_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
