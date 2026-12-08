"""Turn raw HTML into short readable text for the LLM (stdlib only)."""
import re
from html.parser import HTMLParser

_SKIP_TAGS = {"script", "style", "noscript", "svg", "template", "head"}


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self.title = ""
        self._skip_depth = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        elif tag in _SKIP_TAGS:
            self._skip_depth += 1
        if tag == "a":
            # keep mailto: addresses, they are often the only contact info
            for name, value in attrs:
                if name == "href" and value and value.lower().startswith("mailto:"):
                    self.parts.append(value[7:].split("?")[0])

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag in _SKIP_TAGS and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip_depth:
            self.parts.append(data)


def html_to_text(html: str, max_chars: int | None = None) -> tuple[str, str]:
    """Return (title, text). Text is whitespace-collapsed and optionally truncated."""
    parser = _TextExtractor()
    parser.feed(html or "")
    text = re.sub(r"\s+", " ", " ".join(parser.parts)).strip()
    if max_chars is not None:
        text = text[:max_chars]
    return parser.title.strip(), text
