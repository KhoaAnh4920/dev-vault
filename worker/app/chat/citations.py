import re

REF = r"(?:item|vault):\d{1,15}"
MARKER = re.compile(rf" ?\[\[\s*({REF}(?:\s*,\s*{REF})*)\s*\]\]")
NAME_PREFIX = r"(?:i|it|ite|item|v|va|vau|vaul|vault)"
HELD = re.compile(rf"(?: ?\[(?:\[\s*(?:{NAME_PREFIX}|(?:item|vault):[\d\s,:a-z]*\]?)?)?| )\Z")
MAX_HELD = 200


class CitationFilter:
    def __init__(self) -> None:
        self.refs: list[str] = []
        self._buffer = ""

    def _record(self, match: re.Match[str]) -> str:
        self.refs.extend(ref for ref in re.findall(REF, match.group(1)) if ref not in self.refs)
        return ""

    def feed(self, chunk: str) -> str:
        self._buffer = MARKER.sub(self._record, self._buffer + chunk)
        held = HELD.search(self._buffer)
        cut = held.start() if held and len(self._buffer) - held.start() <= MAX_HELD else len(self._buffer)
        ready, self._buffer = self._buffer[:cut], self._buffer[cut:]
        return ready

    def flush(self) -> str:
        rest, self._buffer = self._buffer, ""
        return rest
