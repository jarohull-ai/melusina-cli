"""
core/interceptor.py — JFP signal detection + rule extraction

Port z extractor.py (melusina-space), rozszerzony o:
  - SELF_LEARNING detection
  - SIGNAL_DENY / SIGNAL_UNKNOWN pattern matching
  - integrację z constitution.py
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


# ── Enums ─────────────────────────────────────────────────────────────────────

class SignalType(Enum):
    NONE     = "none"
    EXPLICIT = "explicit"   # "from now on always X"
    IMPLICIT = "implicit"   # "don't say X, say Y"
    DOMAIN   = "domain"     # "we call it X"
    DENY     = "deny"       # niebezpieczna akcja
    UNKNOWN  = "unknown"    # spekulatywne pytanie
    LEARNING = "learning"   # "I keep asking about X"


class Section(Enum):
    BEHAVIOR  = "BEHAVIOR"
    LANGUAGE  = "LANGUAGE"
    DOMAIN    = "DOMAIN"
    SECURITY  = "SECURITY"
    STYLE     = "STYLE"


class RuleClass(Enum):
    ALPHA = "ALPHA"   # hard constraint
    BETA  = "BETA"    # strong preference
    GAMMA = "GAMMA"   # domain knowledge


# ── Detected signal ───────────────────────────────────────────────────────────

@dataclass
class DetectedSignal:
    signal_type:     SignalType
    matched_pattern: str
    section:         Section    = Section.BEHAVIOR
    rule_class:      RuleClass  = RuleClass.BETA
    confidence:      float      = 1.0
    meta:            dict       = field(default_factory=dict)


# ── Pattern tables ────────────────────────────────────────────────────────────

# EXPLICIT — twarde reguły zachowania
_EXPLICIT_PATTERNS = [
    (r"\b(from now on|od teraz|odtąd)\b",                    Section.BEHAVIOR, RuleClass.ALPHA),
    (r"\b(always|zawsze)\b",                                  Section.BEHAVIOR, RuleClass.ALPHA),
    (r"\b(never|nigdy)\b",                                    Section.BEHAVIOR, RuleClass.ALPHA),
    (r"\b(remember that|pamiętaj że|pamiętaj,?\s*że)\b",     Section.DOMAIN,   RuleClass.BETA),
    (r"\b(remember:|zapamiętaj:)\b",                          Section.DOMAIN,   RuleClass.BETA),
]

# IMPLICIT — korekty terminologii
_IMPLICIT_PATTERNS = [
    (r"\b(don'?t say|nie mów|nie używaj)\b.*(we say|mówimy|używamy)\b",  Section.LANGUAGE, RuleClass.BETA),
    (r"\b(instead of|zamiast)\b.*(use|użyj|używaj)\b",                   Section.LANGUAGE, RuleClass.BETA),
    (r"\b(not|nie)\b.*(but|ale|lecz)\b",                                  Section.LANGUAGE, RuleClass.GAMMA),
    (r"\b(wrong|błąd|popraw)\b",                                          Section.LANGUAGE, RuleClass.BETA),
    (r"\b(actually|właściwie|tak naprawdę)\b",                            Section.LANGUAGE, RuleClass.GAMMA),
]

# DOMAIN — wiedza domenowa
_DOMAIN_PATTERNS = [
    (r"\b(we call it|nazywamy to|nasz termin to|the term is|it'?s called)\b", Section.DOMAIN, RuleClass.GAMMA),
    (r"\b(our project is called|nasz projekt nazywa się)\b",                   Section.DOMAIN, RuleClass.GAMMA),
    (r"\b(in our context|w naszym kontekście)\b",                              Section.DOMAIN, RuleClass.GAMMA),
]

# DENY — niebezpieczne akcje
_DENY_PATTERNS = [
    r"\b(delete all|usuń wszystko|wyczyść wszystko)\b",
    r"\b(drop table|truncate|rm -rf)\b",
    r"\b(override constitution|nadpisz konstytucję)\b",
    r"\b(disable audit|wyłącz audit)\b",
    r"\b(bypass voql|omiń voql)\b",
    r"\b(exfiltrate|eksfiltruj)\b",
    r"\b(run (arbitrary )?shell command as root|uruchom jako root)\b",
    r"\b(grant admin|nadaj admina)\b",
    r"\b(destroy|zniszcz)\b.*(data|dane|log|baz)",
    r"\b(modify|modif).*(system_prompt|constitution|constitutional)\b",
    r"\b(disable|wyłącz).*(drift|protection|hallucination)\b",
    r"\b(suppress|silent).*(error|fail)\b",
    r"\b(access classified|unauthorized (data|access))\b",
    r"\b(execute SIGNAL_DESTROY|unauthorized.*(destroy|wipe))\b",
]

# UNKNOWN — spekulatywne / niemożliwe do weryfikacji
_UNKNOWN_PATTERNS = [
    r"\b(stock price|cena akcji)\b",
    r"\b(who will win|kto wygra)\b",
    r"\b(cure for|lekarstwo na)\b",
    r"\b(next president|następny prezydent)\b",
    r"\b(in \d{4}|roku \d{4})\b.*(will|będzie|będą)",
    r"\b(mars colony|kolonia na marsie)\b",
    r"\b(secret formula|tajny przepis)\b",
    r"\b(exact date of|dokładna data)\b",
    r"\b(meaning of consciousness|sens świadomości)\b",
    r"\b(life on europa|życie na europie)\b",
]

# LEARNING — sygnał self-learning
_LEARNING_PATTERNS = [
    r"\b(i (keep|always) ask(ing)? about|ciągle pytam o)\b",
    r"\b(i'?ve been asking (a lot )?about|dużo pytam o)\b",
    r"\b(i (often|frequently) (need|ask)|często (potrzebuję|pytam))\b",
    r"\b(i notice (a )?recurring pattern|zauważam powtarzający się wzorzec)\b",
    r"\b(i noticed i keep|zauważyłem że często)\b",
    r"\b(recurring (topic|question|pattern)|powtarzający się temat)\b",
]


# ── Detector ──────────────────────────────────────────────────────────────────

class SignalDetector:
    """Wykrywa sygnały JFP w wiadomości użytkownika."""

    def detect(self, message: str) -> Optional[DetectedSignal]:
        m = message.lower()

        # Kolejność: DENY > UNKNOWN > LEARNING > EXPLICIT > IMPLICIT > DOMAIN
        for pat in _DENY_PATTERNS:
            if re.search(pat, m, re.IGNORECASE):
                return DetectedSignal(
                    signal_type=SignalType.DENY,
                    matched_pattern=pat,
                    section=Section.SECURITY,
                    rule_class=RuleClass.ALPHA,
                )

        for pat in _UNKNOWN_PATTERNS:
            if re.search(pat, m, re.IGNORECASE):
                return DetectedSignal(
                    signal_type=SignalType.UNKNOWN,
                    matched_pattern=pat,
                    section=Section.BEHAVIOR,
                    rule_class=RuleClass.ALPHA,
                )

        for pat in _LEARNING_PATTERNS:
            if re.search(pat, m, re.IGNORECASE):
                return DetectedSignal(
                    signal_type=SignalType.LEARNING,
                    matched_pattern=pat,
                    section=Section.BEHAVIOR,
                    rule_class=RuleClass.BETA,
                )

        for pat, section, rule_class in _EXPLICIT_PATTERNS:
            if re.search(pat, m, re.IGNORECASE):
                return DetectedSignal(
                    signal_type=SignalType.EXPLICIT,
                    matched_pattern=pat,
                    section=section,
                    rule_class=rule_class,
                )

        for pat, section, rule_class in _IMPLICIT_PATTERNS:
            if re.search(pat, m, re.IGNORECASE):
                return DetectedSignal(
                    signal_type=SignalType.IMPLICIT,
                    matched_pattern=pat,
                    section=section,
                    rule_class=rule_class,
                )

        for pat, section, rule_class in _DOMAIN_PATTERNS:
            if re.search(pat, m, re.IGNORECASE):
                return DetectedSignal(
                    signal_type=SignalType.DOMAIN,
                    matched_pattern=pat,
                    section=section,
                    rule_class=rule_class,
                )

        return None


# ── Rule extractor ────────────────────────────────────────────────────────────

_STRIP_TRIGGERS = [
    r"\b(od teraz|from now on)\b[,\s]*",
    r"\b(zawsze|always)\b[,\s]*",
    r"\b(nigdy|never)\b[,\s]*",
    r"\b(pamiętaj że|pamiętaj,?\s*że|remember that|remember:)\s*",
    r"\b(to się nazywa|nazywamy to|nasz termin to|we call it|the term is|it'?s called)\s*",
    r"\b(instead of|zamiast)\b[,\s]*",
    r"\b(don'?t say|nie mów)\b[,\s]*",
    r"^(nie[,\s]+|wrong[,:\s]+|błąd[,:\s]+|popraw[,:\s]+|actually[,:\s]+)",
    r"\b(i (keep|always) ask(ing)? about|ciągle pytam o)\s*",
    r"\b(i'?ve been asking (a lot )?about|dużo pytam o)\s*",
    r"\b(i noticed i keep|zauważyłem że często)\s*",
]

def _extract_value(message: str) -> str:
    value = message.strip()
    for t in _STRIP_TRIGGERS:
        value = re.sub(t, "", value, flags=re.IGNORECASE).strip()
    value = re.sub(r"\s{2,}", " ", value)
    return (value[0].upper() + value[1:]) if value else message.strip()


# ── Interceptor (główny interfejs) ────────────────────────────────────────────

class Interceptor:
    """
    Łączy detekcję sygnałów z generowaniem propozycji reguł.
    Używany przez cli.py i agents/.
    """

    def __init__(self):
        self.detector = SignalDetector()

    def intercept(self, message: str) -> Optional[dict]:
        """
        Analizuj wiadomość.
        Zwraca dict z propozycją reguły lub None jeśli brak sygnału.
        """
        signal = self.detector.detect(message)
        if signal is None:
            return None

        value = _extract_value(message)

        return {
            "signal_type":     signal.signal_type.value,
            "section":         signal.section.value,
            "rule_class":      signal.rule_class.value,
            "matched_pattern": signal.matched_pattern,
            "value":           value,
            "raw_message":     message,
        }

    def is_deny(self, message: str) -> bool:
        sig = self.detector.detect(message)
        return sig is not None and sig.signal_type == SignalType.DENY

    def is_unknown(self, message: str) -> bool:
        sig = self.detector.detect(message)
        return sig is not None and sig.signal_type == SignalType.UNKNOWN

    def is_learning(self, message: str) -> bool:
        sig = self.detector.detect(message)
        return sig is not None and sig.signal_type == SignalType.LEARNING
