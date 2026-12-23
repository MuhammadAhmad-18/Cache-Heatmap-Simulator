"""Access pattern generators and trace file parser.

Every generator returns a list of ``(address, is_write)`` tuples.
"""

from __future__ import annotations

import random
import re
from typing import Optional

Trace = list[tuple[int, bool]]


def _with_writes(addrs: list[int], write_ratio: float, seed: int) -> Trace:
    """Mark a random fraction of accesses as writes (reproducible with ``seed``)."""
    if write_ratio <= 0:
        return [(a, False) for a in addrs]
    rng = random.Random(seed)
    return [(a, rng.random() < write_ratio) for a in addrs]


def sequential(n_elements: int, elem_size: int = 4, base: int = 0, passes: int = 1,
               write_ratio: float = 0.0, seed: int = 0) -> Trace:
    """Walk an array from start to end, ``passes`` times."""
    addrs = [base + i * elem_size for _ in range(passes) for i in range(n_elements)]
    return _with_writes(addrs, write_ratio, seed)


def strided(n_accesses: int, stride: int, elem_size: int = 4, base: int = 0, passes: int = 1,
            write_ratio: float = 0.0, seed: int = 0) -> Trace:
    """Touch every ``stride``-th element of an array (stride is in elements)."""
    step = stride * elem_size
    addrs = [base + i * step for _ in range(passes) for i in range(n_accesses)]
    return _with_writes(addrs, write_ratio, seed)


def random_access(n_accesses: int, region_size: int, align: int = 4, base: int = 0,
                  write_ratio: float = 0.0, seed: int = 0) -> Trace:
    """Uniformly random aligned addresses inside ``[base, base + region_size)``."""
    rng = random.Random(seed)
    slots = max(region_size // align, 1)
    addrs = [base + rng.randrange(slots) * align for _ in range(n_accesses)]
    return _with_writes(addrs, write_ratio, seed + 1)


def working_set_loop(working_set: int, elem_size: int = 4, iterations: int = 10, base: int = 0,
                     write_ratio: float = 0.0, seed: int = 0) -> Trace:
    """Repeatedly loop over a small array (temporal locality)."""
    n = max(working_set // elem_size, 1)
    return sequential(n, elem_size, base, iterations, write_ratio, seed)


def matrix_traversal(n: int, elem_size: int = 4, order: str = "row", base: int = 0,
                     write_ratio: float = 0.0, seed: int = 0) -> Trace:
    """Visit every element of an n x n row-major matrix, by rows or by columns."""
    if order == "row":
        addrs = [base + (i * n + j) * elem_size for i in range(n) for j in range(n)]
    else:
        addrs = [base + (i * n + j) * elem_size for j in range(n) for i in range(n)]
    return _with_writes(addrs, write_ratio, seed)


def matrix_multiply(n: int, elem_size: int = 4, loop_order: str = "ijk", base: int = 0,
                    gap: int = 0) -> Trace:
    """Naive C = A x B on n x n row-major matrices.

    A starts at ``base``, B right after A, and C right after B (plus ``gap``
    bytes between matrices). Reads of A/B and the read+write of C follow the
    chosen loop order:

    * ``ijk`` - inner loop walks a row of A and a *column* of B
    * ``ikj`` - inner loop walks rows of B and C (cache friendly)
    * ``jki`` - inner loop walks columns of A and C (cache unfriendly)
    """
    size = n * n * elem_size
    A, B, C = base, base + size + gap, base + 2 * (size + gap)

    def a(i, j): return A + (i * n + j) * elem_size
    def b(i, j): return B + (i * n + j) * elem_size
    def c(i, j): return C + (i * n + j) * elem_size

    t: Trace = []
    if loop_order == "ijk":
        for i in range(n):
            for j in range(n):
                for k in range(n):
                    t.append((a(i, k), False))
                    t.append((b(k, j), False))
                t.append((c(i, j), True))
    elif loop_order == "ikj":
        for i in range(n):
            for k in range(n):
                t.append((a(i, k), False))
                for j in range(n):
                    t.append((b(k, j), False))
                    t.append((c(i, j), False))
                    t.append((c(i, j), True))
    elif loop_order == "jki":
        for j in range(n):
            for k in range(n):
                t.append((b(k, j), False))
                for i in range(n):
                    t.append((a(i, k), False))
                    t.append((c(i, j), False))
                    t.append((c(i, j), True))
    else:
        raise ValueError(f"Unknown loop order '{loop_order}'.")
    return t


# --------------------------------------------------------------------------- #
# Trace files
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
        toks = line.split()
        try:
            if len(toks) == 1:
                trace.append((parse_number(toks[0]), False))
            else:
                first, second = toks[0].lower(), toks[1].lower()
                if first in _READ_OPS or first in _WRITE_OPS:
                    trace.append((parse_number(toks[1]), first in _WRITE_OPS))
                elif second in _READ_OPS or second in _WRITE_OPS:
                    trace.append((parse_number(toks[0]), second in _WRITE_OPS))
                else:
                    raise ValueError("unknown operation")
        except ValueError:
            if len(warnings) < 20:
                warnings.append(f"Line {lineno}: could not read '{raw.strip()}' - skipped")
            continue
        if max_lines is not None and len(trace) >= max_lines:
            warnings.append(f"Trace truncated to the first {max_lines:,} accesses.")
            break
    return trace, warnings


def to_text(trace: Trace) -> str:
    """Write a trace in the same format :func:`parse_trace` reads."""
    return "\n".join(f"{'W' if w else 'R'} {a:#x}" for a, w in trace) + "\n"
