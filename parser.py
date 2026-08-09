"""
parser.py
---------
Turns a plain-English message like "1.5k myntra shirt" into a structured
transaction dict: {amount, category, note, type}.

Everything that decides HOW a message is read lives in this one file:
  - AMOUNT_PATTERN   : how numbers/currency shorthand are recognised
  - INCOME_KEYWORDS   : words that flip a message to type="income"
  - CATEGORIES        : category -> list of keywords (edit freely!)
  - FILLER_WORDS      : words stripped out when building the note

No external dependencies. Pure string/regex logic so it's easy to unit test.
"""

import re

# ---------------------------------------------------------------------------
# 1. CATEGORY KEYWORDS -- edit this dict to teach the bot new merchants/words.
#    Keys are category names (must match config.json "budgets" keys).
#    Values are lowercase keywords/substrings matched against the message.
#    First category with a hit wins; list order = tie-break priority.
# ---------------------------------------------------------------------------
CATEGORIES = {
    "travel": [
        "ola", "uber", "metro", "auto", "rickshaw", "cab", "taxi", "petrol",
        "diesel", "fuel", "flight", "irctc", "train", "bus", "toll", "parking",
        "rapido", "fastag",
    ],
    "food": [
        "swiggy", "zomato", "chai", "coffee", "restaurant", "dinner", "lunch",
        "breakfast", "snack", "starbucks", "dominos", "pizza", "burger",
        "cafe", "food", "eating", "eat out", "biryani", "tea",
    ],
    "groceries": [
        "blinkit", "zepto", "bigbasket", "instamart", "grocery", "groceries",
        "vegetables", "veggies", "milk", "supermarket", "dmart", "kirana",
    ],
    "clothes": [
        "myntra", "ajio", "shirt", "jeans", "clothes", "clothing", "shoes",
        "footwear", "apparel", "dress", "tshirt", "t-shirt", "zara", "h&m",
    ],
    "rent": [
        "rent", "landlord", "lease", "maintenance", "society",
    ],
    "bills": [
        "electricity", "recharge", "wifi", "broadband", "mobile bill",
        "water bill", "gas bill", "dth", "internet", "phone bill", "emi",
        "insurance premium",
    ],
    "luxuries": [
        "netflix", "prime video", "hotstar", "gym", "movie", "spotify",
        "pvr", "inox", "bar", "pub", "alcohol", "shopping spree", "salon",
        "spa", "subscription",
    ],
    "investments": [
        "sip", "etf", "stocks", "mutual fund", "mf", "nps", "ppf", "rd",
        "fd", "gold", "crypto", "bitcoin", "shares", "invest",
    ],
    "health": [
        "doctor", "medicine", "pharmacy", "hospital", "medical", "clinic",
        "checkup", "dentist", "apollo", "diagnostic", "lab test",
    ],
    "education": [
        "course", "udemy", "coursera", "tuition", "books", "fees", "exam",
        "school", "college", "class",
    ],
    # "other" is the fallback and needs no keywords.
}

# ---------------------------------------------------------------------------
# 2. INCOME KEYWORDS -- if any appear, type="income" instead of "expense".
# ---------------------------------------------------------------------------
INCOME_KEYWORDS = [
    "salary", "refund", "cashback", "received", "credited", "credit",
    "bonus", "interest", "dividend", "payout", "income", "reimbursement",
    "got paid", "freelance payment",
]

# ---------------------------------------------------------------------------
# 3. FILLER WORDS -- stripped out (whole-word) when building the note.
# ---------------------------------------------------------------------------
FILLER_WORDS = [
    "rs", "rs.", "inr", "spent", "spend", "paid", "pay", "on", "for", "got",
    "of", "the", "a", "an", "at", "to", "from", "with", "via",
]

# ---------------------------------------------------------------------------
# Amount parsing
# ---------------------------------------------------------------------------
# Matches things like: 500 | 1,250 | 1.5k | 2l | 2L | rs 500 | ₹500 | 500rs
_NUM = r"(\d[\d,]*(?:\.\d+)?)"
_AMOUNT_RE = re.compile(
    rf"(?:rs\.?|inr|₹)?\s*{_NUM}\s*(k|l|lac|lacs|lakh|lakhs)?\s*(?:rs\.?|inr|₹)?",
    re.IGNORECASE,
)

_MULTIPLIERS = {
    "k": 1_000,
    "l": 100_000,
    "lac": 100_000,
    "lacs": 100_000,
    "lakh": 100_000,
    "lakhs": 100_000,
}


def _find_amount(message: str):
    """Return (amount: float, span: (start, end)) for the best amount match,
    or (None, None) if nothing numeric is found."""
    best = None
    for m in _AMOUNT_RE.finditer(message):
        num_str = m.group(1)
        if not num_str:
            continue
        suffix = (m.group(2) or "").lower()
        try:
            value = float(num_str.replace(",", ""))
        except ValueError:
            continue
        if suffix in _MULTIPLIERS:
            value *= _MULTIPLIERS[suffix]
        # Prefer the longest raw match (so "1.5k" beats a stray "1")
        span = m.span()
        length = span[1] - span[0]
        if best is None or length > best[2]:
            best = (value, span, length)
    if best is None:
        return None, None
    return best[0], best[1]


def _detect_category(lowered: str) -> str:
    for category, keywords in CATEGORIES.items():
        for kw in keywords:
            if kw in lowered:
                return category
    return "other"


def _detect_type(lowered: str) -> str:
    for kw in INCOME_KEYWORDS:
        if kw in lowered:
            return "income"
    return "expense"


def _build_note(message: str, amount_span, matched_category_keyword=None) -> str:
    """Note = original message minus the amount substring and filler words."""
    text = message
    if amount_span:
        start, end = amount_span
        text = text[:start] + " " + text[end:]

    # Remove currency symbols/leftover tokens
    text = text.replace("₹", " ")

    # Tokenize, drop filler words (case-insensitive, whole-word).
    tokens = re.findall(r"[A-Za-z0-9']+", text)
    filler_set = {w.lower().rstrip(".") for w in FILLER_WORDS}
    kept = [t for t in tokens if t.lower().rstrip(".") not in filler_set]

    note = " ".join(kept).strip()
    return note if note else message.strip()


def parse_message(message: str) -> dict:
    """
    Parse a free-text message into a transaction dict:
        {"amount": float, "category": str, "note": str, "type": str}

    Returns amount=None if no numeric amount could be found (caller should
    treat this as a parse failure and ask the user to rephrase).
    """
    lowered = message.lower()
    amount, span = _find_amount(message)
    category = _detect_category(lowered)
    txn_type = _detect_type(lowered)
    if txn_type == "income":
        # Income doesn't belong in a spending category bucket.
        category = "income"
    note = _build_note(message, span)

    return {
        "amount": amount,
        "category": category,
        "note": note,
        "type": txn_type,
    }


if __name__ == "__main__":
    # Quick manual smoke test when running `python parser.py` directly.
    samples = [
        "spent 500 on ola",
        "swiggy 420 dinner",
        "1.5k myntra shirt",
        "got salary 75000",
        "2l invested in fd",
        "rs 200 chai",
        "₹1,250 for electricity bill",
        "500rs petrol",
        "received cashback 150",
        "3k rent",
    ]
    for s in samples:
        print(f"{s!r:40} -> {parse_message(s)}")
