"""The compiler's and linker's messages, as students should read them: their
own files by relative path, the source line with a caret, and nothing about
pedagog's build folders, commands or the machine."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

# More than this many errors and warnings are summarized, not listed.
MAX_SHOWN: Final = 25


@dataclass(frozen=True)
class Location:
    file: str
    line: int
    column: int
    end: int | None = None


@dataclass(frozen=True)
class Diagnostic:
    kind: str
    message: str
    location: Location | None
    option: str | None = None
    children: tuple[Diagnostic, ...] = field(default_factory=tuple)


def _location(raw: dict[str, Any]) -> Location | None:
    for loc in raw.get("locations") or ():
        caret = loc.get("caret") or {}
        finish = loc.get("finish") or {}
        if "file" in caret and "line" in caret:
            end = finish.get("column") if finish.get("line") == caret["line"] else None
            return Location(str(caret["file"]), int(caret["line"]), int(caret.get("column", 1)), end)
    return None


def _diagnostic(raw: dict[str, Any]) -> Diagnostic:
    return Diagnostic(
        kind=str(raw.get("kind", "error")),
        message=str(raw.get("message", "")),
        location=_location(raw),
        option=raw.get("option"),
        children=tuple(_diagnostic(c) for c in raw.get("children") or () if isinstance(c, dict)),
    )


def parse(stderr: str) -> tuple[list[Diagnostic], list[str]]:
    """gcc's ``-fdiagnostics-format=json`` output (one array, pretty-printed
    or not), and any plain lines around it (the driver's own)."""
    diagnostics: list[Diagnostic] = []
    plain: list[str] = []
    decoder = json.JSONDecoder()
    text = stderr
    while text:
        start = text.find("[")
        line_start = text.rfind("\n", 0, start) + 1 if start >= 0 else -1
        if start < 0 or text[line_start:start].strip():
            plain.extend(ln for ln in text.splitlines() if ln.strip())
            break
        plain.extend(ln for ln in text[:start].splitlines() if ln.strip())
        try:
            raw, end = decoder.raw_decode(text, start)
        except ValueError:
            plain.extend(ln for ln in text[start:].splitlines() if ln.strip())
            break
        if isinstance(raw, list):
            diagnostics.extend(_diagnostic(d) for d in raw if isinstance(d, dict))
        text = text[end:]
    return diagnostics, plain


def _source_line(root: Path, loc: Location) -> str | None:
    path = root / loc.file
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for number, text in enumerate(f, 1):
                if number == loc.line:
                    return text.rstrip("\n").expandtabs(1)
    except OSError:
        return None
    return None


def render(d: Diagnostic, root: Path, shown: Location | None = None) -> list[str]:
    """``file:line:col: kind: message``, the line, and a caret under it (not
    again for a note at the place already shown)."""
    loc = d.location
    head = f"{loc.file}:{loc.line}:{loc.column}: " if loc else ""
    option = f" [{d.option}]" if d.option else ""
    lines = [f"{head}{d.kind}: {d.message}{option}"]
    same = shown is not None and loc is not None and (loc.file, loc.line, loc.column) == (
        shown.file, shown.line, shown.column)
    source = _source_line(root, loc) if loc and not same else None
    if loc is not None and source is not None:
        gutter = " " * len(str(loc.line))
        width = max((loc.end or loc.column) - loc.column + 1, 1)
        lines.append(f"  {loc.line} | {source}")
        lines.append(f"  {gutter} | {' ' * (loc.column - 1)}^{'~' * (width - 1)}")
    for child in d.children:
        lines.extend(render(child, root, loc))
    return lines


def render_all(diagnostics: list[Diagnostic], root: Path) -> str:
    shown = diagnostics[:MAX_SHOWN]
    blocks = ["\n".join(render(d, root)) for d in shown]
    if len(diagnostics) > len(shown):
        blocks.append(f"... and {len(diagnostics) - len(shown)} more")
    return "\n".join(blocks)


_LD_PREFIX = re.compile(r"^(?:\S*/)?(?:ld|ld\.bfd|ld\.gold|collect2)(?:\.\w+)?: ")
_UNDEFINED = re.compile(r"undefined reference to [`'](?P<name>.+)'$")
_SECTION = re.compile(r":\(\.[\w.]+\+0x[0-9a-f]+\)")


def linker(stderr: str, objects: dict[str, str], code: str) -> str:
    """The linker's complaint without its paths and sections: objects by their
    source file, and a hint for the common case."""
    out: list[str] = []
    undefined: list[str] = []
    for line in stderr.splitlines():
        if not line.strip() or line.startswith("collect2:"):
            continue
        line = _LD_PREFIX.sub("", line)
        for obj, source in objects.items():
            line = line.replace(obj, source)
        line = line.replace(code.rstrip("/") + "/", "")
        line = _SECTION.sub("", line)
        found = _UNDEFINED.search(line)
        if found:
            name = found["name"]
            line = line[: found.start()] + f"error: undefined reference to `{name}`"
            if name not in undefined:
                undefined.append(name)
        out.append(line)
    if undefined:
        names = ", ".join(f"`{n}`" for n in undefined)
        out.append(
            f"  = help: {names} {'is' if len(undefined) == 1 else 'are'} used but never defined: "
            "check the spelling and the parameters, and that the file defining it was submitted"
        )
    return "\n".join(out)
