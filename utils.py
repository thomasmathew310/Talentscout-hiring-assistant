import json
import re
import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple


EXIT_WORDS = {"exit", "quit", "bye", "stop", "end"}


# ---------- Validators ----------
def valid_email(email: str) -> bool:
    email = (email or "").strip()
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email))


def valid_phone(phone: str) -> bool:
    phone = (phone or "").strip()
    digits = re.sub(r"\D", "", phone)
    return len(digits) >= 10


def parse_experience(exp: str):
    exp = (exp or "").strip().lower()
    # allow "2", "2.5", "0"
    try:
        return float(exp)
    except Exception:
        return None


def contains_exit_keyword(text: str) -> bool:
    """True if any exit keyword appears as a word anywhere in the message."""
    text = (text or "").lower()
    # keep letters only as separators
    cleaned = re.sub(r"[^a-z]+", " ", text)
    words = set(cleaned.split())
    return bool(words & EXIT_WORDS)


# ---------- Masking / hashing (privacy) ----------
def mask_email(email: str) -> str:
    email = (email or "").strip()
    if "@" not in email:
        return "—"
    name, domain = email.split("@", 1)
    if len(name) <= 1:
        masked_name = "*"
    else:
        masked_name = name[0] + "*" * (len(name) - 1)
    return f"{masked_name}@{domain}"


def mask_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) < 4:
        return "—"
    return "*" * (len(digits) - 4) + digits[-4:]


def sha256_hash(value: str) -> str:
    value = (value or "").strip().encode("utf-8")
    return hashlib.sha256(value).hexdigest()


# ---------- Tech stack normalization ----------
_ABBREV_EXPANSIONS = {
    "mern": ["MongoDB", "Express", "React", "Node.js"],
    "mean": ["MongoDB", "Express", "Angular", "Node.js"],
    "lamp": ["Linux", "Apache", "MySQL", "PHP"],
}

_CANONICAL_MAP = {
    # common aliases -> canonical
    "postgres": "PostgreSQL",
    "postgre": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "mongo": "MongoDB",
    "mongodb": "MongoDB",
    "node": "Node.js",
    "nodejs": "Node.js",
    "expressjs": "Express",
    "reactjs": "React",
    "spring": "Spring Boot",
    "springboot": "Spring Boot",
    "js": "JavaScript",
    "ts": "TypeScript",
    "py": "Python",
}


def _split_stack(raw: str) -> List[str]:
    raw = (raw or "").strip()
    if not raw:
        return []
    # Split on comma/semicolon/slash/pipe/newline
    parts = re.split(r"[,\n;/|]+", raw)
    # also split on " and " sometimes
    out = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        out.append(p)
    return out


def normalize_tech_stack(raw_stack: str) -> Dict[str, Any]:
    """
    Returns:
    {
      "raw": "...",
      "items": ["Java", "Spring Boot", ...],        # canonical + expanded + dedup
      "display": "Java, Spring Boot, ..."
    }
    """
    raw_stack = (raw_stack or "").strip()
    items = _split_stack(raw_stack)

    expanded: List[str] = []
    for item in items:
        key = re.sub(r"[^a-z0-9]+", "", item.lower())
        if key in _ABBREV_EXPANSIONS:
            expanded.extend(_ABBREV_EXPANSIONS[key])
        else:
            expanded.append(item)

    canonical: List[str] = []
    for item in expanded:
        t = item.strip()
        if not t:
            continue

        # normalize key for mapping
        k = re.sub(r"[^a-z0-9]+", "", t.lower())
        t = _CANONICAL_MAP.get(k, t)

        # normalize casing nicely
        t = t.strip()
        canonical.append(t)

    # dedup (case-insensitive), preserve order
    seen = set()
    deduped = []
    for t in canonical:
        k = t.lower()
        if k not in seen:
            seen.add(k)
            deduped.append(t)

    return {
        "raw": raw_stack,
        "items": deduped,
        "display": ", ".join(deduped),
    }


# ---------- JSON helpers ----------
def coerce_json(text: str) -> Dict[str, Any]:
    """
    Tries to parse JSON even if the model adds extra text.
    """
    text = (text or "").strip()
    try:
        return json.loads(text)
    except Exception:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise


# ---------- Report building ----------
def build_submission(candidate: Dict[str, Any], questions: List[Dict[str, Any]], answers: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "report_id": str(uuid.uuid4()),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "candidate": candidate,
        "questions": questions,
        "answers": answers,
    }


def anonymize_submission(submission: Dict[str, Any]) -> Dict[str, Any]:
    """
    Create a privacy-friendlier copy:
    - masks email/phone
    - adds hashed_email/hashed_phone
    """
    sub = json.loads(json.dumps(submission))  # deep copy
    cand = sub.get("candidate", {})

    email = cand.get("email") or ""
    phone = cand.get("phone") or ""

    cand["email_masked"] = mask_email(email)
    cand["phone_masked"] = mask_phone(phone)

    # hashed values for internal uniqueness without exposing raw PII
    cand["email_sha256"] = sha256_hash(email) if email else None
    cand["phone_sha256"] = sha256_hash(re.sub(r"\D", "", phone)) if phone else None

    # optionally remove raw fields (keep if you want)
    cand["email"] = None
    cand["phone"] = None

    sub["candidate"] = cand
    return sub
