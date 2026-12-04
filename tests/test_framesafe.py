"""conductor/framesafe.py: no delay table may put the bus's framing bytes
(55 AA / AA 55) inside a frame the unit sends.

radxa-01, 2026-12-04 (the D Look garment): board 20's table for cue q10
/ slot 11 made `AA 55 AA` at bytes 40-42 of the first 0x1F frame, and
the board never answered it - "sweep @20 no ACK ... gave up" on every
Upload while everything else went through.
"""

from __future__ import annotations

import random
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from conductor import framesafe, sequence, showfile
from conductor.framesafe import (MAX_NUDGES, NO_DELAY, group_count, marks_in,
                                 safe_table, sweep_frames)
from tests.test_showfile import P1, cue, workspace

# radxa-01's ~/.epaper/show.json, cue q10, board 20 (slot 11): 42 timed
# sockets, the last at 170 (0xAA) - which every unused socket is sent as -
# and socket 27 at 85 (0x55) between two unused ones.
BOARD20_Q10 = bytes.fromhex(
    "ffff009b0086007200a6009e007400760079008100760077ffff0092007affff"
    "007f0060ffff005f0060ffff00520075ffffffffffff0055ffffffff004c0080"
    "ffff0074ffffffff004dffff005b0081ffffffff0077006bffff005c00760095"
    "ffff007e0097ffff0087008b00790098009400740095009400aaffffffffffff")
DLOOK_BOARDS = list(range(1, 35))       # that unit's list: 34 boards
DEV = showfile.NUMBER_BRAND


def values(table: bytes) -> "list[int]":
    return list(struct.unpack(">64H", table))


def all_marks(table, board, slot, groups) -> "list[int]":
    return [at for frame in sweep_frames(board, slot, values(table), groups, DEV)
            for at in marks_in(frame)]


def test_the_board_20_table_carried_the_marker_where_the_unit_saw_it():
    groups = group_count(DLOOK_BOARDS)
    assert groups == 34
    low, high = sweep_frames(20, 11, values(BOARD20_Q10), groups, DEV)
    assert len(low) == 82
    assert low[40:43] == b"\xaa\x55\xaa"
    assert marks_in(low) == [40, 41] and marks_in(high) == []


def test_the_board_20_table_is_nudged_one_socket_by_one_unit_and_is_clean():
    for groups in (34, 35):         # 35: the same garment with a DIP-35 board
        table, clean = safe_table(BOARD20_Q10, 20, 11, groups, DEV)
        assert clean
        assert all_marks(table, 20, 11, groups) == []
        before, after = values(BOARD20_Q10), values(table)
        changed = [s for s in range(64) if before[s] != after[s]]
        assert changed == [27]                  # the 0x55 between two 0xAA
        assert (before[27], after[27]) == (85, 86)
        # The unused sockets and the board's last delay are untouched.
        assert max(v for v in after if v != NO_DELAY) == 170


def test_the_group_count_follows_a_gapped_board_list():
    assert group_count(range(1, 35)) == 34
    assert group_count(list(range(1, 34)) + [35]) == 35   # a DIP override


def test_a_table_without_a_marker_comes_back_as_the_same_bytes():
    rng = random.Random(7)
    seen = 0
    for _ in range(300):
        table = struct.pack(">64H", *[NO_DELAY] + [
            rng.choice([NO_DELAY, rng.randrange(0, 600)]) for _ in range(62)]
            + [NO_DELAY])
        board, slot = rng.randrange(1, 36), rng.randrange(1, 19)
        if all_marks(table, board, slot, 35):
            continue
        seen += 1
        assert safe_table(table, board, slot, 35, DEV)[0] is table
    assert seen > 250
    assert safe_table(showfile.NO_SWEEP_TABLE, 4, 3, 16, DEV) == (
        showfile.NO_SWEEP_TABLE, True)


def test_random_tables_never_leave_a_marker_in_a_sweep_frame():
    # Delays of a sweep up to 10 s, biased towards low bytes 0x55 / 0xAA
    # so the markers come up far more often than in a real show (about a
    # quarter of the tables); every table that had one must come out
    # clean, with at most MAX_NUDGES timed sockets moved by one unit and
    # nothing else touched.
    rng = random.Random(20261204)
    pick = [0x55, 0xAA, 0x54, 0x56, 0xA9, 0xAB, 0x155, 0x1AA, 0x255, 0x2AA]
    marked = 0
    for _ in range(2000):
        raw = [NO_DELAY] * 64
        for socket in range(1, 63):
            roll = rng.random()
            if roll < 0.15:
                raw[socket] = rng.choice(pick)
            elif roll < 0.8:
                raw[socket] = rng.randrange(0, 1000)
        table = struct.pack(">64H", *raw)
        board, slot = rng.randrange(1, 36), rng.randrange(1, 19)
        groups = rng.choice([board, 34, 35, 40])
        groups = max(groups, board)
        marked += bool(all_marks(table, board, slot, groups))
        out, clean = safe_table(table, board, slot, groups, DEV)
        assert clean, (table.hex(), board, slot, groups)
        assert all_marks(out, board, slot, groups) == []
        diff = [(a, b) for a, b in zip(raw, values(out)) if a != b]
        assert len(diff) <= MAX_NUDGES
        assert all(abs(a - b) == 1 and NO_DELAY not in (a, b) for a, b in diff)
    assert marked > 500


def test_the_compile_nudges_a_marked_table_and_leaves_the_others(tmp_path, monkeypatch):
    # Every board of the swept Top gets today's board-20 table; the
    # compiled file must carry tables whose frames are clean at the
    # cue's own slot and the unit's group count, each at most a value or
    # two off the original.
    ws = workspace(tmp_path)
    monkeypatch.setattr(showfile, "compile_delays",
                        lambda look_map, *a, ids=None, **k: {
                            ids[no]: BOARD20_Q10 for no in look_map.board_nos})
    ws.set_timeline(60, [cue("a", "Look20-Top", 0, P1),
                         cue("c", "Look20-Top", 20, P1, transition="custom",
                             sequence="top_down", span_s=2.0)], refresh=1.0)
    shows, problems = ws.compile_show()
    assert problems == []
    show = shows["radxa-02"]
    groups = group_count(show["boards"])
    swept = show["cues"][1]
    nudged = 0
    for address, hexed in swept["delays"].items():
        table = bytes.fromhex(hexed)
        if table == showfile.NO_SWEEP_TABLE:
            continue
        assert all_marks(table, int(address), swept["slot"], groups) == []
        diff = [s for s, (a, b) in enumerate(zip(values(BOARD20_Q10),
                                                 values(table))) if a != b]
        assert len(diff) <= MAX_NUDGES
        nudged += bool(diff)
    assert nudged        # the marker's bytes do not depend on board or slot


def test_a_manual_cue_gets_the_same_guard(tmp_path, monkeypatch):
    ws = workspace(tmp_path)
    ws.set_transition(P1, "top_down", 2.0)
    monkeypatch.setattr(sequence, "compile_delays",
                        lambda look_map, *a, ids=None, **k: {
                            ids[no]: BOARD20_Q10 for no in look_map.board_nos})
    payloads, problems = ws.compile_units({"Look20-Top": P1}, "m")
    assert problems == []
    payload = payloads["radxa-02"]
    groups = group_count(int(a) for a in payload["boards"])
    assert payload["delays"]
    for address, hexed in payload["delays"].items():
        table = bytes.fromhex(hexed)
        assert all_marks(table, int(address), 19, groups) == []
        assert table != BOARD20_Q10
