"""
core/constitution.py — read/write ~/.jfp/constitution.jfp

Format: JSONL, każda linia to reguła:
  {"section": "BEHAVIOR", "key": "RULE_001", "value": "...",
   "class": "ALPHA|BETA|GAMMA", "source": "explicit|implicit|domain",
   "timestamp": "...", "audit_id": "JFP-..."}
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

# Domyślna ścieżka — można nadpisać przez env JFP_CONSTITUTION_PATH
DEFAULT_PATH = Path.home() / ".jfp" / "constitution.jfp"
AUDIT_LOG_PATH = Path.home() / ".jfp" / "audit.jsonl"

RULE_CLASSES = {
    "ALPHA": "🔴 hard constraint",
    "BETA":  "🟡 strong preference",
    "GAMMA": "🟢 domain knowledge",
}
SOURCE_ICONS = {
    "explicit": "📢",
    "implicit": "↩",
    "domain":   "📚",
}


class Rule:
    """Pojedyncza reguła JFP."""

    def __init__(
        self,
        section: str,
        key: str,
        value: str,
        cls: str = "BETA",
        source: str = "explicit",
        timestamp: str | None = None,
        audit_id: str | None = None,
    ):
        self.section   = section
        self.key       = key
        self.value     = value
        self.cls       = cls
        self.source    = source
        self.timestamp = timestamp or _now_iso()
        self.audit_id  = audit_id or _make_audit_id()

    def to_dict(self) -> dict:
        return {
            "section":   self.section,
            "key":       self.key,
            "value":     self.value,
            "class":     self.cls,
            "source":    self.source,
            "timestamp": self.timestamp,
            "audit_id":  self.audit_id,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Rule":
        return cls(
            section   = d.get("section", "BEHAVIOR"),
            key       = d.get("key", "RULE_???"),
            value     = d.get("value", ""),
            cls       = d.get("class", "BETA"),
            source    = d.get("source", "explicit"),
            timestamp = d.get("timestamp"),
            audit_id  = d.get("audit_id"),
        )

    def __repr__(self) -> str:
        return f"Rule({self.key}, {self.cls}, {self.value[:40]!r})"


class Constitution:
    """
    Interfejs do ~/.jfp/constitution.jfp.
    Wszystkie operacje są idempotentne i thread-safe (append-only).
    """

    def __init__(self, path: Path = DEFAULT_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    # ── Read ──────────────────────────────────────────────────────────────

    def load(self) -> list[Rule]:
        """Wczytaj wszystkie reguły z pliku."""
        if not self.path.exists():
            return []
        rules = []
        with open(self.path, encoding="utf-8") as f:
            for lineno, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    rules.append(Rule.from_dict(json.loads(line)))
                except json.JSONDecodeError as e:
                    # Nie przerywaj — pomiń uszkodzoną linię
                    pass
        return rules

    def iter_rules(self) -> Iterator[Rule]:
        """Generator — reguły jedna po drugiej (memory-efficient)."""
        if not self.path.exists():
            return
        with open(self.path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        yield Rule.from_dict(json.loads(line))
                    except json.JSONDecodeError:
                        pass

    def next_key(self) -> str:
        """Zwróć następny wolny klucz RULE_NNN."""
        nums = []
        for rule in self.iter_rules():
            import re
            m = re.match(r"RULE_(\d+)", rule.key)
            if m:
                nums.append(int(m.group(1)))
        nxt = max(nums) + 1 if nums else 1
        return f"RULE_{nxt:03d}"

    def count(self) -> int:
        return sum(1 for _ in self.iter_rules())

    def exists(self) -> bool:
        return self.path.exists() and self.path.stat().st_size > 0

    # ── Write ─────────────────────────────────────────────────────────────

    def append(self, rule: Rule) -> None:
        """Dopisz regułę na końcu pliku (append-only)."""
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rule.to_dict(), ensure_ascii=False) + "\n")

    def add(
        self,
        value: str,
        section: str = "BEHAVIOR",
        cls: str = "BETA",
        source: str = "explicit",
    ) -> Rule:
        """Skrót: utwórz i zapisz regułę, zwróć ją."""
        rule = Rule(
            section=section,
            key=self.next_key(),
            value=value,
            cls=cls,
            source=source,
        )
        self.append(rule)
        return rule

    # ── Display ───────────────────────────────────────────────────────────

    def format_text(self) -> str:
        """Sformatowany tekst do wyświetlenia w terminalu."""
        rules = self.load()
        if not rules:
            return "(Brak reguł — constitution.jfp jest pusta)"
        lines = [f"📜 constitution.jfp  [{len(rules)} reguł]\n{'─'*50}"]
        for r in rules:
            cls_label = RULE_CLASSES.get(r.cls, r.cls)
            src_icon  = SOURCE_ICONS.get(r.source, "❓")
            lines.append(
                f"  {cls_label}  {src_icon}  [{r.key}] `{r.section}`\n"
                f"    {r.value}\n"
                f"    {r.audit_id} · {r.timestamp}"
            )
        return "\n".join(lines)

    def format_json(self) -> str:
        """Zwróć surowy JSONL."""
        if not self.path.exists():
            return ""
        return self.path.read_text(encoding="utf-8")


# ── Audit Log ─────────────────────────────────────────────────────────────────

class AuditLog:
    """Append-only log zdarzeń JFP w ~/.jfp/audit.jsonl."""

    def __init__(self, path: Path = AUDIT_LOG_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, event: str, data: dict | None = None) -> str:
        """Zapisz zdarzenie, zwróć audit_id."""
        aid = _make_audit_id()
        entry = {
            "audit_id":  aid,
            "timestamp": _now_iso(),
            "event":     event,
            **(data or {}),
        }
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return aid

    def load(self, last_n: int = 50) -> list[dict]:
        if not self.path.exists():
            return []
        entries = []
        with open(self.path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        entries.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
        return entries[-last_n:]

    def format_text(self, last_n: int = 20) -> str:
        entries = self.load(last_n)
        if not entries:
            return "(Brak historii — audit.jsonl jest pusty)"
        lines = [f"🔍 Audit Log  [ostatnie {len(entries)} zdarzeń]\n{'─'*50}"]
        for e in reversed(entries):
            lines.append(
                f"  {e.get('audit_id','?')} · {e.get('timestamp','?')}\n"
                f"  [{e.get('event','?')}]  {_fmt_extra(e)}"
            )
        return "\n".join(lines)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def _make_audit_id() -> str:
    ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    return f"JFP-{ms}"

def _fmt_extra(entry: dict) -> str:
    skip = {"audit_id", "timestamp", "event"}
    parts = [f"{k}={v!r}" for k, v in entry.items() if k not in skip]
    return "  ".join(parts[:3])
