"""Markdown that arrives while it is typed (pure logic, no Qt): what is settled and what is still being written.

The answer is shown while it is typed. Rendering all of it again at every step makes what is already written jump: a
line that is only `##` is a paragraph until the title comes (and its height changes), a fence that is opening is an
empty box, a list can turn loose... The text is split in *units* (blocks apart by blank lines; the items of a list, and
a fenced code, are one unit) and only the last one is still open:

- `split` gives the settled part (units that have a later unit after them: nothing will change them) and the open one.
  The settled part is rendered once per unit and kept; the open one is what is rendered at each step.
- `hold_back` hides from the open unit what cannot be drawn well yet: a last line that is only the mark of something
  (`##`, `-`, `1.`, `>`), a fence being opened or one that may be closing the code, until the text that gives it its
  shape arrives. And it closes the inline code and the link that are still open, so that they are drawn from the start
  as they will be.
"""

import re

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_LIST = re.compile(r"^\s*(?:[-*+]|\d{1,9}[.)])\s")
_QUOTE = re.compile(r"^\s*>")
_ONLY_A_MARK = re.compile(r"^\s*(?:#{1,6}|[-*+]|\d{1,9}[.)]?|>+|`{1,2}|~{1,2}|\|)\s*$")
_CLOSING_FENCE = re.compile(r"^ {0,3}[`~]+\s*$")
_FENCE_OPENING = re.compile(r"^ {0,3}(?:`{3,}|~{3,})[^\s]*$")
_OPEN_LINK = re.compile(r"(?<!!)\[[^\[\]]*\]\([^()\s]*$")  # a link whose address is being written (not an image)


def _kind(line: str) -> str:
    if _LIST.match(line) or (line[:1] in " \t" and line.strip()):
        return "list"  # an item or what hangs from it (indented)
    if _QUOTE.match(line):
        return "quote"
    return "text"


def split(text: str) -> tuple[str, str]:
    """(settled, open): `settled + open == text`. The open part is the last unit; the settled ones are final."""
    start = 0  # where the last unit starts
    fence = ""  # the mark that closes the fenced code we are in
    offset = 0
    blank_before = False
    seen_text = False
    kind_now = ""
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if fence:
            if stripped.startswith(fence):
                fence = ""
            offset += len(line)
            continue
        if not stripped:
            blank_before = seen_text or blank_before
            offset += len(line)
            continue
        opened = _FENCE.match(line)
        kind = "code" if opened else _kind(line)
        if seen_text and blank_before and not (kind == kind_now and kind in ("list", "quote")):
            start = offset  # a new unit begins here: the one before is settled
        if not seen_text:
            start = 0
        seen_text = True
        blank_before = False
        kind_now = kind
        if opened:
            fence = opened.group(1)[0] * len(opened.group(1))
        offset += len(line)
    return text[:start], text[start:]


def hold_back(open_unit: str) -> str:
    """The open unit as it can be drawn now: without a last line, still being written, that is only a mark, and with
    the inline code or the link of that line closed."""
    if not open_unit or open_unit.endswith("\n"):
        return open_unit
    cut = open_unit.rfind("\n") + 1
    last = open_unit[cut:]
    inside_fence = _inside_fence(open_unit[:cut])
    if inside_fence:
        # code: every character is what it is, except a line of only fence marks: it can be the one that closes the code
        return open_unit[:cut] if _CLOSING_FENCE.match(last) else open_unit
    if _ONLY_A_MARK.match(last) or _FENCE_OPENING.match(last):
        return open_unit[:cut]
    # Inline code and links still open: drawn as written, the backtick and the wider font of the code, or the whole
    # address of the link, can take more lines than when they close, and everything below would jump.
    if last.count("`") % 2 and "``" not in last:
        return open_unit[:-1] if last.endswith("`") else open_unit + "`"
    if _OPEN_LINK.search(last):
        return open_unit + ")"
    return open_unit


def _inside_fence(text: str) -> bool:
    fence = ""
    for line in text.splitlines():
        if fence:
            if line.strip().startswith(fence):
                fence = ""
            continue
        opened = _FENCE.match(line)
        if opened:
            fence = opened.group(1)[0] * len(opened.group(1))
    return bool(fence)
