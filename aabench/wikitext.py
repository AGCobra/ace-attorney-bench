"""Just enough of a wikitext parser to turn the wiki's transcripts into plain dialogue.

Only the constructs the transcripts actually use are handled: {{templates}} (Color, tt, NavBox,
...), [[links]] and [[File:...]] images (used for "Objection!" style shouts), bold/italics and a
handful of HTML tags.
"""

from __future__ import annotations

import html
import re


def find_close(text: str, start: int, open_: str = "{{", close: str = "}}") -> int:
    """Index just past the `close` that balances the `open_` at text[start]."""
    depth, i = 0, start
    while i < len(text):
        if text.startswith(open_, i):
            depth += 1
            i += len(open_)
        elif text.startswith(close, i):
            depth -= 1
            i += len(close)
            if depth == 0:
                return i
        else:
            i += 1
    return len(text)


def split_params(inner: str) -> list[str]:
    """Split template contents on top-level '|' (ignoring pipes inside nested {{}} / [[]])."""
    parts, depth_t, depth_l, cur, i = [], 0, 0, [], 0
    while i < len(inner):
        two = inner[i:i + 2]
        if two == "{{":
            depth_t += 1; cur.append(two); i += 2; continue
        if two == "}}" and depth_t:
            depth_t -= 1; cur.append(two); i += 2; continue
        if two == "[[":
            depth_l += 1; cur.append(two); i += 2; continue
        if two == "]]" and depth_l:
            depth_l -= 1; cur.append(two); i += 2; continue
        if inner[i] == "|" and not depth_t and not depth_l:
            parts.append("".join(cur)); cur = []; i += 1; continue
        cur.append(inner[i]); i += 1
    parts.append("".join(cur))
    return parts


def template_name(tpl: str) -> str:
    """Name of a '{{Name|...}}' string, normalized to lower case."""
    return split_params(tpl[2:-2])[0].strip().lower()


def named_params(tpl: str) -> dict[str, str]:
    out = {}
    for part in split_params(tpl[2:-2])[1:]:
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip().lower()] = v.strip()
    return out


# Shout images -> the words they show. Checked in order against the lower-cased file name.
SHOUTS = [
    ("hold it", "Hold it!"), ("holdit", "Hold it!"), ("matta", "Hold it!"),
    ("objection", "Objection!"), ("igiari", "Objection!"),
    ("take that", "Take that!"), ("takethat", "Take that!"), ("kurae", "Take that!"),
    ("not so fast", "Not so fast!"), ("notsofast", "Not so fast!"), ("tyotto", "Not so fast!"),
    ("gotcha", "Gotcha!"), ("got it", "Got it!"), ("koreda", "Got it!"),
    ("eureka", "Eureka!"), ("overruled", "Overruled!"), ("silence", "Silence!"),
    ("'scuse me", "'Scuse me!"), ("satorha", "Satorha!"), ("that's enough", "That's enough!"),
    ("such insolence", "Such insolence!"), ("shutup", "Shut up!"), ("shut up", "Shut up!"),
    ("kokoda", "Over here!"), ("yes ryunosuke", "Yes!"),
]


def _file(target: str) -> str:
    name = target.split("|", 1)[0].split(":", 1)[1].lower()
    for key, words in SHOUTS:
        if key in name:
            return words
    return ""


def _render_template(tpl: str) -> str:
    name = template_name(tpl)
    params = split_params(tpl[2:-2])
    if name == "color" and len(params) >= 3:
        return clean_inline("|".join(params[2:]))
    if name == "tt" and len(params) >= 2:
        if params[1].strip() in ("*", "!", "†", "‡", "?", "**"):
            return ""  # a footnote marker pointing at an editor's note
        return clean_inline(params[1])  # current-release text; params[2] is the old-text note
    if name == "!":
        return "|"
    if name == "=":
        return "="
    return ""  # tabs, nav templates, etc. carry no dialogue


# HTML tags the wiki uses. Only these are stripped: a bare "<" or ">" is real text
# (e.g. a camera timestamp shown as "< 12/25 00:15 >").
HTML_TAG = re.compile(r"(?i)</?(?:span|div|center|small|big|sup|sub|b|i|u|s|p|font|nowiki|poem|abbr|code|tt|del|"
                      r"ins|strike|blockquote|ruby|rb|rt|rp|references|noinclude|includeonly|onlyinclude|em|strong|"
                      r"mark|q|cite|gallery|section|table|tr|td|th|ul|ol|li|dl|dd|dt|hr)\b[^<>]*>")
# Editors' footnotes (<ref>...</ref>) are wiki commentary, not game text.
REF = re.compile(r"(?is)<ref\b[^<>]*/>|<ref\b[^<>]*>.*?</ref>")


# Editors' "[sic]" flags a typo in the game's own script; the game text has no "[sic]".
SIC = re.compile(r"(?i) ?(?:''\[sic\]''|\[sic\])")


def clean_inline(text: str) -> str:
    """Strip wiki markup from a run of text, keeping line breaks."""
    text = SIC.sub("", REF.sub("", text))
    out, i = [], 0
    while i < len(text):
        if text.startswith("{{", i):
            j = find_close(text, i)
            out.append(_render_template(text[i:j]))
            i = j
        elif text.startswith("[[", i):
            j = find_close(text, i, "[[", "]]")
            target = text[i + 2:j - 2]
            if re.match(r"(?i)(file|image):", target):
                out.append(_file(target))
            elif re.match(r"(?i)category:", target):
                pass
            else:
                out.append(clean_inline(target.split("|", 1)[-1]))
            i = j
        else:
            out.append(text[i])
            i += 1
    s = "".join(out)
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?s)<!--.*?-->", "", s)
    s = HTML_TAG.sub("", s)
    s = re.sub(r"'''''|'''|''", "", s)
    s = html.unescape(s).replace("\xa0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    s = "\n".join(line.strip() for line in s.split("\n"))
    return s.strip()
