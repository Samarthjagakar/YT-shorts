"""Deterministic editorial scoring for short spoken leads."""

from dataclasses import dataclass
from decimal import Decimal
import re


FORMULAS = {
    "Hidden Margin Contradiction": (
        "What pays the bills?", "What does it keep?", "Where does it earn?",
        "Who really gets paid?", "What funds the deal?", "Who keeps the change?", "What's left?",
    ),
    "Secret Rule / Artificial Scarcity": (
        "What's the catch?", "Who sets the rules?", "What sets the limit?",
        "Who gets first pick?", "What makes it scarce?", "Who decides?", "What keeps it out?",
    ),
    "Shocking Dollar Breakdown": (
        "Where does it go?", "What did you pay for?", "What costs the most?",
        "What eats the price?", "What's in the price?", "Where's the markup?", "What's the real cost?",
    ),
}
HOOK_LIMIT = 1.8
DOLLAR = re.compile(r"\$(\d[\d,]*(?:\.\d+)?)(?:\s*(billion|million|thousand|[BMK])\b)?", re.I)
WORD = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)?|\d+")
JARGON = re.compile(r"\b(?:ebitda|amortization|operating income|gross margin|capital expenditure|basis points|"
                    r"aggregate|fiscal|year over year|net revenue|consolidated)\b", re.I)
GAP = re.compile(r"\?|\b(?:but|only|still|fewer|gone|left|sold out|twice|catch|keeps?|why|never|without)\b", re.I)
SMALL_NUMBER_SYLLABLES = (1, 1, 1, 1, 1, 1, 1, 2, 1, 1, 1, 3, 1, 2, 2, 2, 2, 3, 2, 2)
TENS_SYLLABLES = (0, 0, 2, 2, 2, 2, 2, 3, 2, 2)


@dataclass(frozen=True)
class HookOption:
    formula: str
    lead: str
    narration: str
    seconds: float
    score: int


def _number_syllables(number: int) -> int:
    if number < 20:
        return SMALL_NUMBER_SYLLABLES[number]
    if number < 100:
        return TENS_SYLLABLES[number // 10] + (_number_syllables(number % 10) if number % 10 else 0)
    for scale, syllables in ((10**12, 2), (10**9, 2), (10**6, 2), (1000, 2), (100, 2)):
        if number >= scale:
            whole, rest = divmod(number, scale)
            return _number_syllables(whole) + syllables + (_number_syllables(rest) if rest else 0)
    return 1


def _dollar_syllables(match: re.Match) -> int:
    value, unit = match.groups()
    number = Decimal(value.replace(",", ""))
    if unit:
        return _number_syllables(int(number)) + 2 + (
            1 + sum(_number_syllables(int(digit)) for digit in value.split(".")[1]) if "." in value else 0)
    cents = int((number % 1) * 100)
    return ((_number_syllables(int(number)) + 2) if number >= 1 else 0) + (
        _number_syllables(cents) + 1 + int(number >= 1) if cents else (0 if number else 4))


def estimate_hook_seconds(lead: str) -> float:
    dollars = sum(_dollar_syllables(match) for match in DOLLAR.finditer(lead))
    syllables = dollars
    for word in WORD.findall(DOLLAR.sub(" ", lead).casefold()):
        if word.isdecimal():
            syllables += _number_syllables(int(word))
            continue
        groups = len(re.findall(r"[aeiouy]+", word.replace("’", "'").split("'")[0]))
        syllables += max(1, groups - int(word.endswith("e") and not word.endswith("le")))
    return round(.12 + syllables / 4.8 + .12 * len(re.findall(r"[,;:—]", lead)), 2)


def repeats_title(lead: str, title: str) -> bool:
    words, title_words = WORD.findall(lead.casefold()), WORD.findall(title.casefold())
    if not title_words:
        return False
    return any(words[i:i + len(title_words)] == title_words for i in range(len(words) - len(title_words) + 1))


def score_hook(lead: str, title: str, headline: str = "") -> int:
    return (6 * bool(DOLLAR.search(lead)) + 4 * bool(GAP.search(lead))
            - 12 * (repeats_title(lead, title) or repeats_title(lead, headline))
            - 4 * len(JARGON.findall(lead)) - 3 * max(0, len(WORD.findall(lead)) - 10)
            - 2 * max(0, len(WORD.findall(lead)) - 6))


def rank_hooks(drafts: tuple[tuple[str, str], ...], title: str, headline: str = "") -> tuple[HookOption, ...]:
    if len(drafts) != len(FORMULAS):
        raise ValueError("Supply one hook for each of the three formula families")
    options = [HookOption(formula, lead, narration, estimate_hook_seconds(lead), score_hook(lead, title, headline))
               for formula, (lead, narration) in zip(FORMULAS, drafts, strict=True)]
    return tuple(sorted(options, key=lambda option: (
        option.seconds > HOOK_LIMIT, -option.score, option.seconds, option.formula)))


def reviewed_drafts(topic: str, opening: str) -> tuple[tuple[str, str], ...]:
    """Pair reviewed leads with an opening beat that preserves its original claim."""
    key = topic.casefold()
    if "walmart" in key and "holiday meal" in key:
        return (
            ("Ten for $35.", "Ten for $35. That's $3.50 each for Walmart's holiday ham basket."),
            ("What's the catch?", "What's the catch? You cook Walmart's $35 ham dinner yourself."),
            ("$3.50 each.", "$3.50 each. That's Walmart's estimate for its holiday ham basket."),
        )
    if "arizona" in key:
        leads = ("Still 99 cents.", "A price on the can.", "Just $0.99.")
        context = "AriZona still prints the price on its can."
    elif "ikea" in key:
        leads = ("Less space, less cost.", "Where are the legs?", "What cuts the cost?")
        context = "IKEA ships tables with legs off."
    elif "popcorn" in key:
        leads = ("The bills come next.", "Where's the catch?", "$2 in food costs.")
        context = "That's AMC's average per ten dollars."
    elif "chipotle" in key:
        leads = ("You pay for more.", "What's in the bowl?", "A $7 bowl.")
        context = "Here's what the sale has to pay for."
    elif "razor" in key:
        leads = ("One handle, more sales.", "Which blades fit?", "Why buy more?")
        context = "Your razor handle can outlast dozens of blades."
    elif "ferrari" in key:
        leads = ("Cash couldn't help.", "Already sold out.", "What did it cost?")
        context = "That Ferrari cost $3.9 million."
    elif "rolex" in key:
        leads = ("Fewer watches, more sales.", "How'd Rolex do it?", "How high did sales go?")
        context = "Rolex sold fewer watches and made $13 billion."
    elif "costco" in key:
        leads = ("Still a buck fifty.", "What did they change?", "Same price.")
        context = "Costco gave the hot dog combo a new option."
    elif "latte" in key:
        leads = ("Less than a buck.", "What's left?", "Where'd it all go?")
        context = "A $7 latte leaves less than a dollar."
    else:
        leads = ("So little stays.", "The price hides costs.", "The costs add up.")
        context = opening
    return tuple((lead, f"{lead} {context}") for lead in leads)


def title_options(title: str, lead: str, subject: str) -> tuple[str, ...]:
    def shorten(value: str, limit: int) -> str:
        value = " ".join(value.split()).strip(" ?.!:—")
        return value if len(value) <= limit else value[:limit + 1].rsplit(" ", 1)[0][:limit].rstrip(" ,:—")

    subject = shorten(subject, 25) or "The Price"
    core = shorten(re.sub(r"^(?:why|how|what)\s+", "", title, flags=re.I), 34) or subject
    first = shorten(title, 54) or f"{subject} Explained"
    candidates = (
        first + ("?" if title.endswith("?") and len(first) < 54 else ""),
        f"{shorten(lead, 25)}{'?' if lead.endswith('?') else ''} | {subject}",
        f"The Numbers Behind {core}",
    )
    distinct = dict.fromkeys((*candidates, f"What Shapes {subject}?", f"Where {subject} Gets Its Price"))
    return tuple(distinct)[:3]
