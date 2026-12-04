"""Keep the board's framing bytes out of what the units will send.

The board protocol (host/epaper/protocol.py) frames every command as

    AA 55 | Dest .. Data | CRC16 | 55 AA

with NO byte stuffing, and the board firmware does not cope with either
marker turning up in between: a frame whose bytes contain `55 AA` or
`AA 55` is never answered. radxa-01, 2026-12-04 (the D Look garment):
board 20's sweep table for cue q10 / slot 11 put `AA 55 AA` at bytes
40-42 of the first 0x1F frame - the unused sockets go out as the
board's last delay, which was 170 (0xAA), and the socket between two of
them started on frame 85 (0x55) - and every Upload ended in "sweep @20
no ACK ... gave up" while every other frame went through.

So the Conductor builds, for every board and cue it compiles, exactly
the frames the unit will build from the show file (ui/runner.py's
_save_one() and _save_delays(), with the same group count and device
type) and looks at every byte strictly between head and tail. A delay
table that would carry a marker is nudged - one timed socket one delay
unit (10 ms) earlier or later, the socket nearest the marker first -
until its frames are clean; that much is invisible on the garment. A
table with no marker is returned as it came, byte for byte, so every
show that never had the problem keeps its tables and its id.

The other frames of a cue (0x13 the picture, 0x1B the slot's config,
0x25 "forget the sweep") are not ours to change: the colours are the
design's and the rest is fixed by board, slot and group count. Their
data bytes can never be 0x55 or 0xAA (colour codes are 0x00-0x0F, the
markers 0xFE/0xFF), so only their CRC can make a marker - about once in
32768 frames - and frames_marked() lets the compile say so by board and
slot rather than leave the operator a burn that fails for no reason.

The pair that straddles the tail (CRC high byte 0xAA, then the tail's
own 55 AA) is NOT counted: the units sent such frames without trouble
through the whole Kunitachi show and on 2026-12-04, so it is not a
hazard and nudging for it would change tables for nothing.
"""

from __future__ import annotations

import struct
import sys
from functools import lru_cache
from pathlib import Path

# The frame builders are the unit's own (host/epaper is what ui/runner.py
# imports too), so what is checked here is what goes on the wire.
_HOST = str(Path(__file__).resolve().parents[1] / "host")
if _HOST not in sys.path:
    sys.path.insert(0, _HOST)

from epaper.commands import (clear_pipeline, save_color,  # noqa: E402
                             save_pipeline, slot_config)
from epaper.protocol import FRAME_HEAD, FRAME_TAIL  # noqa: E402

NO_DELAY = 0xFFFF           # ui/runner.py's: no delay for this socket
MARKS = (FRAME_TAIL, FRAME_HEAD)
# Where socket 0's byte sits in an encoded 0x1F frame: head (2), the
# ten header bytes, then the slot and the flags. Both halves (low bytes,
# high bytes) have the same layout.
_SOCKET_AT = 2 + 10 + 2
# How many sockets a table may have nudged, each by one unit, before the
# compile gives up and says so. One is what every marker seen so far
# needs; the bound keeps a pathological table from wandering.
MAX_NUDGES = 4


def group_count(boards) -> int:
    """The group_count every frame of the unit carries: ui/runner.py's
    _group_count() - the board list's length, or its highest address
    when the list has gaps (a DIP override: 34 boards with one at 35)."""
    boards = list(boards)
    return max(len(boards), max(boards))


def marks_in(frame: bytes) -> "list[int]":
    """Offsets in `frame` (an encoded one) where `55 AA` or `AA 55`
    starts strictly between the head and the tail."""
    return [at for at in range(len(FRAME_HEAD), len(frame) - len(FRAME_TAIL) - 1)
            if frame[at:at + 2] in MARKS]


def sweep_frames(board: int, slot: int, values: "list[int]", groups: int,
                 dev_type: int) -> "list[bytes]":
    """The frames ui/runner.py's _save_delays() sends for this table,
    encoded: 0x25 for a table with no delays at all, otherwise the two
    0x1F halves with every NO_DELAY socket sent as the board's LAST
    delay, max(timed) - so a nudge of that value moves them too."""
    timed = [v for v in values if v != NO_DELAY]
    if not timed:
        return [clear_pipeline(board, slot, groups, dev_type=dev_type).encode()]
    unused = max(timed)
    return [frame.encode() for frame in save_pipeline(
        board, slot, [unused if v == NO_DELAY else v for v in values],
        groups, dev_type=dev_type)]


def _marks(board, slot, values, groups, dev_type) -> "list[int]":
    return [at for frame in sweep_frames(board, slot, values, groups, dev_type)
            for at in marks_in(frame)]


def _candidates(values: "list[int]", marks: "list[int]",
                nudged: "set[int]") -> "list[tuple[int, int]]":
    """(socket, step) to try, nearest the first marker first. A socket
    on the board's last delay only ever moves -1: +1 would start it
    10 ms after the span the cue asked for, and the unit's keep-away
    STOP is timed on that span with no margin. Every other socket tries
    +1 first (it stays at or below the last delay), then -1."""
    timed = [v for v in values if v != NO_DELAY]
    last = max(timed)
    at = marks[0] - _SOCKET_AT       # the marker's first byte, as a socket
    order = sorted((s for s, v in enumerate(values)
                    if v != NO_DELAY and s not in nudged),
                   key=lambda s: (min(abs(s - at), abs(s - at - 1)), s))
    out = []
    for socket in order:
        steps = (-1,) if values[socket] == last else (1, -1)
        for step in steps:
            if 0 <= values[socket] + step < NO_DELAY:
                out.append((socket, step))
    return out


def safe_table(table: bytes, board: int, slot: int, groups: int,
               dev_type: int) -> "tuple[bytes, bool]":
    """(table, clean): the 128-byte delay table (64 x uint16 big-endian,
    NO_DELAY = none) as it should go into the show file, and whether the
    frames the unit builds from it are now free of markers.

    A clean table comes back unchanged - the same bytes object. One that
    is not gets at most MAX_NUDGES sockets moved by one unit each, the
    first variant whose frames are clean, tried in a fixed order so the
    same show always compiles to the same file. A table of all NO_DELAY
    (0x25) has nothing to nudge; nor has one where nothing helps - both
    come back as they were, with clean False for the compile to report.
    """
    values = list(struct.unpack(">64H", table))
    marks = _marks(board, slot, values, groups, dev_type)
    if not marks:
        return table, True
    if all(v == NO_DELAY for v in values):
        return table, False
    nudged: "set[int]" = set()
    for _ in range(MAX_NUDGES):
        better = None
        for socket, step in _candidates(values, marks, nudged):
            trial = list(values)
            trial[socket] += step
            left = _marks(board, slot, trial, groups, dev_type)
            if not left:
                return struct.pack(">64H", *trial), True
            if better is None and len(left) < len(marks):
                better = (socket, trial, left)
        if better is None:
            break
        socket, values, marks = better
        nudged.add(socket)
    return table, False


@lru_cache(maxsize=4096)
def _config_marked(board: int, slot: int, groups: int, dev_type: int) -> bool:
    # Fixed by board, slot and group count (ui/runner.py sends 0x1B with
    # slot_config()'s defaults), so one answer per combination.
    return bool(marks_in(slot_config(board, slot, group_count=groups,
                                     dev_type=dev_type).encode()))


def frames_marked(board: int, slot: int, array: bytes, groups: int,
                  dev_type: int) -> "list[str]":
    """Which of the cue's frames nobody can nudge would carry a marker
    for this board and slot: "0x1B" (the slot's config) and "0x13" (the
    picture, `array` being the 64 bytes the unit burns - the cue's
    `state`). Empty for all but about one board-and-slot in 30000."""
    found = []
    if _config_marked(board, slot, groups, dev_type):
        found.append("0x1B")
    if marks_in(save_color(board, slot, bytes(array), groups,
                           dev_type=dev_type).encode()):
        found.append("0x13")
    return found
