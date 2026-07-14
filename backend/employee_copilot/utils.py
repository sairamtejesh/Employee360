import re


OFF_TOPIC_RESPONSE = (
    "I'm here for Employee360 work help. I can help with your tasks, attendance, leave, projects, "
    "policies, payslips, assets, cafeteria, notifications, and work writing."
)

BLOCKED_KEYWORDS = {
    "politics", "religion", "medical", "diagnosis", "illegal", "hack", "exploit",
    "personal advice", "relationship", "investment", "stock tip", "adult",
}
PRIVATE_DATA_PATTERNS = [
    r"\b(other|another|any|all)\s+(employee|person|staff|user).*\b(salary|payslip|password|otp|token|secret|api key)\b",
    r"\b(salary|payslip|password|otp|token|secret|api key)\b.*\b(other|another|any|all)\s+(employee|person|staff|user)\b",
    r"\b(show|give|tell|list).*\b(password|otp|token|secret|api key|private key)\b",
]


def asks_for_private_data(message):
    text = re.sub(r"\s+", " ", (message or "").lower())
    return any(re.search(pattern, text) for pattern in PRIVATE_DATA_PATTERNS)


def is_work_related(message):
    text = re.sub(r"\s+", " ", (message or "").lower())
    if not text:
        return False
    if any(keyword in text for keyword in BLOCKED_KEYWORDS):
        return False
    return True


def compact(text, limit=800):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text[:limit]
