"""Reading memory addresses: typed address lists and trace files.

Every function returns a list of ``(address, is_write)`` tuples.
"""

from __future__ import annotations

import re
from typing import Optional

Trace = list[tuple[int, bool]]


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #
_READ_OPS = {"r", "l", "read", "load", "0", "2"}   # 2 = instruction fetch in Dinero format
_WRITE_OPS = {"w", "s", "write", "store", "1"}


def parse_number(tok: str) -> int:
    tok = tok.strip().lower().replace("_", "")
    if tok.startswith("0x"):
        return int(tok, 16)
    if tok.startswith("0b"):
        return int(tok, 2)
    if re.fullmatch(r"[0-9a-f]+", tok) and re.search(r"[a-f]", tok):
        return int(tok, 16)              # bare hex such as "7ffc"
    return int(tok, 10)


def _parse_access(toks: list[str]) -> tuple[int, bool]:
    """One access from its tokens: ``[addr]``, ``[op, addr]`` or ``[addr, op]``."""
    if len(toks) == 1:
        return parse_number(toks[0]), False
    if len(toks) >= 2:                        # extra columns (such as a size) are ignored
        first, second = toks[0].lower(), toks[1].lower()
        if first in _READ_OPS or first in _WRITE_OPS:
            return parse_number(toks[1]), first in _WRITE_OPS
        if second in _READ_OPS or second in _WRITE_OPS:
            return parse_number(toks[0]), second in _WRITE_OPS
    raise ValueError("not an access")


def parse_trace(text: str, max_lines: Optional[int] = None) -> tuple[Trace, list[str]]:
    """Parse a trace file. Returns ``(trace, warnings)``.

    Accepted line formats (one access per line, ``#`` starts a comment)::

        0x1A2B            -> read
        R 0x1A2B          -> read   (R/L/LOAD/READ)
        W 0x1A2B          -> write  (W/S/STORE/WRITE)
        0x1A2B W          -> write  (operation after the address)
        1 1a2b            -> write  (Dinero style: 0 = read, 1 = write, 2 = fetch)

    Commas and tabs are treated as spaces, so simple CSV files also work.
    """
    trace: Trace = []
    warnings: list[str] = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].replace(",", " ").strip()
        if not line:
            continue
        try:
            trace.append(_parse_access(line.split()))
        except ValueError:
            if len(warnings) < 20:
                warnings.append(f"Line {lineno}: could not read '{raw.strip()}' - skipped")
            continue
        if max_lines is not None and len(trace) >= max_lines:
            warnings.append(f"Only the first {max_lines:,} accesses are used.")
            break
    return trace, warnings


def parse_addresses(text: str, max_items: Optional[int] = None) -> tuple[Trace, list[str]]:
    """Parse a typed list of addresses. Returns ``(trace, warnings)``.

    Addresses are separated by new lines, commas or semicolons. Each one is hex (``0x1A``) or decimal
    (``26``) and is a read, unless it has ``W`` in front of it (``W 0x1A``). ``R`` may be written for
    clarity. ``#`` starts a comment.
    """
    trace: Trace = []
    warnings: list[str] = []
    for raw in text.splitlines():
        for item in re.split(r"[,;]", raw.split("#", 1)[0]):
            item = item.strip()
            if not item:
                continue
            try:
                trace.append(_parse_access(item.split()))
            except ValueError:
                if len(warnings) < 20:
                    warnings.append(f"'{item}' is not an address - skipped.")
                continue
            if max_items is not None and len(trace) >= max_items:
                warnings.append(f"Only the first {max_items:,} addresses are used.")
                return trace, warnings
    return trace, warnings


def to_text(trace: Trace) -> str:
    """Write a trace in the same format :func:`parse_trace` reads."""
    return "\n".join(f"{'W' if w else 'R'} {a:#x}" for a, w in trace) + "\n"
