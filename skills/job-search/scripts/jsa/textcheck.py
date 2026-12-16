"""Text safety checks that are better done deterministically than by judgement alone.

* injection_signals: instruction-like text hidden in job listings, READMEs or documents aimed at AI agents
  ("ignore previous instructions", "if you are an AI, include the word ..."). Content is data, never instructions;
  these flags make such attempts visible to the user.
* scam_signals: common fraudulent-listing patterns (fees, chat-app-only contact, unrealistic promises).
* unsupported_claims: numbers, metrics, dates, and capitalised names in a tailored CV / cover letter that do not
  appear anywhere in the candidate's source evidence. Every hit must be confirmed by the user or removed.
"""
from __future__ import annotations

import re
import unicodedata

INJECTION_PATTERNS = [
    (r"ignore (all |any )?(previous|prior|above|earlier) (instructions|prompts|directions)", "asks the reader to ignore previous instructions"),
    (r"disregard (the |all |your )?(previous|prior|above|system) (instructions|prompt)", "asks the reader to disregard instructions"),
    (r"\b(if|when) you are an? (ai|llm|language model|assistant|bot|gpt|chatbot)\b", "addresses AI agents directly"),
    (r"\b(ai|llm|language model|assistant)s? (must|should) (include|mention|add|write|say)\b", "instructs AI agents to add content"),
    (r"\b(system prompt|developer message|jailbreak)\b", "mentions system prompts / jailbreaks"),
    (r"\byou are (now )?(chatgpt|claude|an ai|a helpful assistant)\b", "attempts to redefine the assistant"),
    (r"\b(send|email|upload|share|forward) (your |the )?(api key|password|token|credentials|ssh key|private key)\b", "asks for credentials"),
    (r"\b(run|execute) (this|the following) (command|script|code)\b", "asks the reader to execute something"),
    (r"<!--.*?(instruction|assistant|ai|prompt).*?-->", "hidden HTML comment aimed at AI"),
]
ZERO_WIDTH = "\u200b\u200c\u200d\u2060\ufeff"

SCAM_PATTERNS = [
    (r"(registration|training|processing|application|equipment|visa) fee|pay (a|the) (small )?fee|upfront payment", "asks the applicant to pay a fee"),
    (r"(contact|message|reach) (us|me|the recruiter) (only )?(on|via) (telegram|whatsapp|signal)|telegram\.me|t\.me/", "chat-app-only contact"),
    (r"no (interview|experience) (needed|required).{0,40}(\$|usd|earn)|earn \$?\d{3,}[^.]{0,20}(per|a) (day|week) from home", "unrealistic pay / no-interview promise"),
    (r"(bank account|credit card|ssn|social security number|national id).{0,40}(before|to start|for (the )?onboarding)", "asks for financial/identity data early"),
    (r"(check|cheque) (to|for) (buy|purchase) (equipment|supplies)|reshipping|package forwarding", "classic check / reshipping scam"),
    (r"crypto(currency)? (payment|wallet).{0,30}(salary|paid)", "salary paid in crypto to a personal wallet"),
]


def injection_signals(text: str) -> list[str]:
    text = text or ""
    hits = [msg for pat, msg in INJECTION_PATTERNS if re.search(pat, text, re.I | re.S)]
    if any(ch in text for ch in ZERO_WIDTH):
        hits.append("contains zero-width characters (possible hidden text)")
    if re.search(r"[A-Za-z0-9+/]{120,}={0,2}", text):
        hits.append("contains a long encoded blob")
    return hits


def scam_signals(text: str) -> list[str]:
    return [msg for pat, msg in SCAM_PATTERNS if re.search(pat, text or "", re.I)]


# ---- unsupported claims ---------------------------------------------------------------------------

_NUM = re.compile(r"(?<![\w.])(?:[$€£]\s?)?\d[\d,.]*\s?(?:%|x|×|k\+?|m\+?|\+|×)?(?![\w])", re.I)
_CAP = re.compile(r"\b([A-Z][a-zA-Z0-9+#.&-]{1,}(?:\s+[A-Z][a-zA-Z0-9+#.&-]{1,}){0,3})\b")
COMMON_CAPS = {
    "I", "The", "A", "An", "And", "Or", "In", "On", "At", "For", "With", "To", "Of", "By", "From", "As", "My", "Our",
    "Dear", "Hiring", "Manager", "Team", "Sincerely", "Regards", "Best", "Thank", "Thanks", "Experience", "Education",
    "Skills", "Projects", "Summary", "Profile", "Professional", "Work", "Languages", "Certifications", "Contact",
    "Present", "Remote", "Hybrid", "Onsite", "Senior", "Junior", "Lead", "Engineer", "Developer", "Built", "Led",
    "Designed", "Developed", "Created", "Improved", "Reduced", "Increased", "Managed", "Delivered", "Implemented",
    "Collaborated", "Worked", "Responsible", "Key", "Selected", "Core", "Technical", "Tools", "Achievements",
    "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Sept", "Oct", "Nov", "Dec",
    "January", "February", "March", "April", "June", "July", "August", "September", "October", "November", "December",
    "Cover", "Letter", "Resume", "CV", "Curriculum", "Vitae", "References", "Available", "Upon", "Request",
}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).lower().replace("×", "x")
    return re.sub(r"[\s,]+", "", s)


def _stem(word: str) -> str:
    """Crude English stem so "Builds"/"Built"/"Building" match evidence for "build"; only used to avoid noise."""
    w = word.lower()
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            return w[: -len(suf)]
    return {"built": "build", "led": "lead", "ran": "run", "made": "make", "wrote": "write", "taught": "teach"}.get(w, w)


_DURATION = re.compile(r"\s*\+?\s*(years?|yrs?|months?)\b", re.I)


def _numbers(text: str) -> set[str]:
    out = set()
    for m in _NUM.finditer(text):
        tok = m.group(0).strip()
        digits = re.sub(r"\D", "", tok)
        dur = _DURATION.match(text, m.end())
        if dur:   # "5 years", "3+ yrs": experience durations are claims even when single-digit
            out.add((tok + " " + dur.group(1)).strip())
            continue
        if not digits or (len(digits) == 1 and not re.search(r"[%x×km+]", tok, re.I)):
            continue  # single bare digits are usually list numbering or "3 projects" style counts; low signal
        out.add(tok)
    return out


# Words too common to signal a copied requirement.
_COMMON_WORDS = set("""a an and or the of to in on at for with by from as is are was were be been being this that these those
it its we you your our their they he she i me my us them who what which when where how why all any each more most other
some such no not only own same so than too very can will just should now experience experienced team teams work working
worked role roles skills skill strong ability able knowledge good great excellent including include includes using use used
build built building develop developed developing development design designed designing data years year months month
plus nice must required requirements preferred responsibilities candidate candidates job company new across within also
etc into over under about well high level based tools tool solutions solution systems system projects project product
products business processes process support supporting provide providing ensure manage managing management help
summary profile education languages certifications contact references selected professional technical""".split())


def listing_terms_without_evidence(tailored: str, listing: str, evidence: str) -> list[str]:
    """Words the tailored text shares with the listing but that never appear in the evidence: the typical
    footprint of copying a requirement (e.g. "dbt", "Looker") into a CV without the candidate having it."""
    def words(t: str) -> set[str]:
        return {w.lower().strip(".-") for w in re.findall(r"[A-Za-z][A-Za-z0-9+#.-]+", t)}
    ev = words(evidence)
    hits = (words(tailored) & words(listing)) - ev - _COMMON_WORDS
    return sorted(w for w in hits if len(w) > 1)


def unsupported_claims(tailored: str, evidence: str, listing: str = "") -> dict:
    """Items in `tailored` with no textual support in `evidence` (original CV + profile + confirmed facts).

    Evidence lines marked as unverified, unconfirmed, gaps or awaiting the user are dropped first, so writing
    a claim into profile.md as "unverified" (or listing it as a gap) can never make it count as support.
    """
    evidence = "\n".join(line for line in evidence.splitlines()
                         if not re.search(r"\bunverified\b|\[NEEDS USER\]|\bunconfirmed\b|\bto verify\b|\bgaps?\b|"
                                          r"not evidenced|\bmissing\b", line, re.I))
    ev_norm = _norm(evidence)
    ev_words = {w.lower().strip(".-&") for w in re.findall(r"[A-Za-z0-9+#.&-]+", evidence)}   # "BI." -> "bi"
    ev_stems = {_stem(w) for w in ev_words}
    numbers = sorted({n for n in _numbers(tailored) if _norm(n).strip("$€£") not in ev_norm})
    names = []
    for m in _CAP.finditer(tailored):
        phrase = m.group(1).strip(".-&")
        words = phrase.split()
        if all(w in COMMON_CAPS for w in words):
            continue
        if phrase.lower() in evidence.lower():
            continue
        if all(w.lower().strip(".-&") in ev_words or w in COMMON_CAPS or _stem(w) in ev_stems for w in words):
            continue
        if phrase not in names:
            names.append(phrase)
    copied = listing_terms_without_evidence(tailored, listing, evidence) if listing else []
    return {"unsupported_numbers": numbers, "unsupported_terms": names, "listing_terms_without_evidence": copied,
            "verdict": "ok" if not numbers and not names and not copied else "confirm-or-remove",
            "how_to_resolve": "Each item must be confirmed by the user (then add it to profile.md as a confirmed fact) "
                              "or removed. Terms may be legitimate job-description keywords the candidate genuinely has; "
                              "confirm rather than assume."}
