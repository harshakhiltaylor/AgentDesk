"""
app_pages.py
------------
Finds app pages in a reply that the feature docs do not mention, such as "Settings > API Usage".
The model invents these when it wants to give a next step.
"""
import re

_NAME = r"[A-Z][\w&'-]*(?: (?:&|[A-Z][\w'-]*)){0,3}"
_PATH = re.compile(rf"{_NAME}(?:[ \t]*(?:→|->|›|»|>)[ \t]*{_NAME})+")
_PAGE = re.compile(rf"({_NAME}) (?:page|tab|menu|section|screen|option|button)\b")
_ACTION = re.compile(rf"\b(?:[Cc]lick|[Ss]elect|[Cc]hoose|[Tt]ap|[Oo]pen|[Vv]isit|[Gg]o to|[Nn]avigate to)(?: on)?"
                     rf"(?: (?:the|your|our))? ({_NAME})")
_PLACE = re.compile(r"\badmin (?:console|panel|portal|area)\b|\b(?:account|profile|user|gear|menu) icon\b|\b(?:upper|top|bottom|lower)[- ](?:right|left)\b", re.I)
_SEPARATOR = re.compile(r"→|->|›|»|>")
_MARKS = re.compile(r"[*_`\"“”‘’]|(?<!\w)'|'(?!\w)")     # bold, italic and quotes, not apostrophes

# A numbered list, with the blank and indented lines between its steps
_STEPS = re.compile(r"^\d+[.)] .*\n(?:(?:[ \t]*\n)*(?:\d+[.)] |[ \t]+\S).*\n)*", re.M)
ASK_US = "Please reply to this message and our team will help you with this."

# Words around a page name, and the plans ("Starter → Pro" is not a page)
_IGNORED = set("a an the this that these our your in on to go open click select choose tap set visit see check "
               "account log starter pro enterprise".split())


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def invented_pages(text: str, docs: list[dict], query: str = "") -> list[str]:
    """Pages named in `text` whose words are not all in one feature's setup steps, or in the query."""
    plain = _MARKS.sub("", text)
    known = [_words(d["setup"]) | _words(d["name"]) for d in docs] + [_words(query)]
    found = [m.group(0) for m in _PATH.finditer(plain)] + [m.group(1) for r in (_PAGE, _ACTION) for m in r.finditer(plain)] \
        + [m.group(0) for m in _PLACE.finditer(plain)]
    return [page for page in dict.fromkeys(found)
            if not any(_words(_SEPARATOR.sub(" ", page)) - _IGNORED <= words for words in known)]


def without_invented_pages(text: str, docs: list[dict], query: str = "") -> str:
    """Cuts sentences that name an invented page. Numbered steps with one are replaced as a whole."""
    def replace_steps(match):
        steps = match.group(0)
        return f"{ASK_US}\n" if invented_pages(steps, docs, query) else steps

    def cut(line):
        marker, body = re.match(r"(\s*(?:\d+[.)]\s+|[-*•]\s+)?)(.*)", line).groups()
        kept = [s for s in re.split(r"(?<=[.!?])\s+", body) if not invented_pages(s, docs, query)]
        return marker + " ".join(kept) if kept else None

    lines = [cut(line) for line in _STEPS.sub(replace_steps, text + "\n").split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(line for line in lines if line is not None)).strip()
