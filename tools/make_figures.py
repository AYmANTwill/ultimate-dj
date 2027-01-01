"""
Draw the diagrams of the documentation, as SVG files in docs/images/.

    python tools/make_figures.py

Most need nothing. Two are drawn from the local music library (the structure
of a real track, the map of moods): they are left as they are when it is
missing. Measured numbers come from the studies named beside them.
"""
from __future__ import annotations

import math
import os
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "docs" / "images"

INK, SOFT, FAINT, LINE = "#191919", "#5c5c5c", "#8a8a8a", "#dcdcdc"
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
VIOLET, RED, GREY, PALE = "#6a4ce2", "#ec4647", "#b9bccb", "#eef4fc"
PARTS = {"intro": BLUE, "groove": GREY, "break": AQUA, "build": YELLOW,
         "drop": RED, "outro": VIOLET}


def text(x, y, s, size=14, anchor="start", fill=INK, bold=False) -> str:
    weight = ' font-weight="600"' if bold else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" '
            f'text-anchor="{anchor}" fill="{fill}"{weight}>{escape(s)}</text>')


def rect(x, y, w, h, fill, r=4, stroke="none", opacity=1.0) -> str:
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
            f'rx="{r}" fill="{fill}" stroke="{stroke}" '
            f'fill-opacity="{opacity}"/>')


def line(x1, y1, x2, y2, stroke=LINE, width=1.0, dash="") -> str:
    dashed = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{stroke}" stroke-width="{width}"{dashed}/>')


def dot(x, y, r, fill, stroke="#ffffff") -> str:
    return (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="1.5"/>')


def arrow(x1, y1, x2, y2, stroke=SOFT) -> str:
    turn = math.atan2(y2 - y1, x2 - x1)
    tips = " ".join(f"{x2 + 8 * math.cos(turn + a):.1f},"
                    f"{y2 + 8 * math.sin(turn + a):.1f}"
                    for a in (math.pi * 0.85, 0, -math.pi * 0.85))
    return (line(x1, y1, x2, y2, stroke, 1.6)
            + f'<polygon points="{tips}" fill="{stroke}"/>')


def save(name: str, width: int, height: int, title: str,
         body: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} '
        f'{height}" role="img" aria-label="{escape(title)}" '
        'font-family="Segoe UI, Helvetica, Arial, sans-serif">'
        f'<rect width="{width}" height="{height}" rx="10" fill="#ffffff" '
        f'stroke="{LINE}"/>' + text(24, 34, title, 17, bold=True)
        + "".join(body) + "</svg>\n", encoding="utf-8", newline="\n")


# ── How music is built ───────────────────────────────────────────

def counting() -> None:
    body, left, width = [], 24, 812
    for i in range(16):
        x = left + i * width / 16
        first = i % 4 == 0
        body.append(rect(x, 62, width / 16 - 3, 40, BLUE if first else PALE))
        body.append(text(x + width / 32 - 1, 88, str(i % 4 + 1), 15, "middle",
                         "#ffffff" if first else INK, first))
    for i in range(4):
        x = left + i * width / 4
        body.append(line(x, 114, x + width / 4 - 3, 114, SOFT, 1.5))
        body.append(text(x + width / 8, 134, f"bar {i + 1}", 13, "middle",
                         SOFT))
    body.append(text(left, 168, "You count 1-2-3-4, again and again. Four beats"
                     " make a bar.", 14))
    for i in range(8):
        x = left + i * width / 8
        body.append(rect(x, 190, width / 8 - 3, 26,
                         ORANGE if i == 0 else "#fdeee6"))
        body.append(text(x + width / 16, 208, f"bar {i + 1}", 12, "middle",
                         "#ffffff" if i == 0 else SOFT, i == 0))
    body.append(text(left, 242, "Eight bars make a phrase. New sounds almost "
                     "always arrive on its first beat: that is where DJs act.",
                     14))
    save("counting", 860, 262, "Beats, bars and phrases", body)


def camelot() -> None:
    cx, cy, body = 215, 250, []
    for ring, (inner, outer, letter) in enumerate(((95, 142, "A"),
                                                   (145, 192, "B"))):
        for n in range(1, 13):
            a0 = math.radians(n * 30 - 105)
            a1 = math.radians(n * 30 - 75)
            name = f"{n}{letter}"
            near = name in ("8B", "7A", "9A")
            fill = BLUE if name == "8A" else "#9dc8f7" if near else "#f1f1f3"
            points = [(outer, a0), (outer, a1), (inner, a1), (inner, a0)]
            (x0, y0), (x1, y1), (x2, y2), (x3, y3) = [
                (cx + r * math.cos(a), cy + r * math.sin(a))
                for r, a in points]
            body.append(
                f'<path d="M{x0:.1f},{y0:.1f} A{outer},{outer} 0 0 1 '
                f'{x1:.1f},{y1:.1f} L{x2:.1f},{y2:.1f} A{inner},{inner} 0 0 0 '
                f'{x3:.1f},{y3:.1f} Z" fill="{fill}" stroke="#ffffff" '
                'stroke-width="2"/>')
            middle, r = (a0 + a1) / 2, (inner + outer) / 2
            body.append(text(cx + r * math.cos(middle),
                             cy + r * math.sin(middle) + 5, name, 13, "middle",
                             "#ffffff" if name == "8A" else INK,
                             name == "8A" or near))
    x = 455
    for y, fill, head, tail in (
            (150, BLUE, "The track playing: 8A", "its key is A minor"),
            (215, "#9dc8f7", "Its friends: 7A, 9A and 8B",
             "one step around the wheel, or across it"),
            (280, "#f1f1f3", "The others",
             "may sound wrong together, or exciting")):
        body += [rect(x, y - 15, 22, 22, fill, 4, LINE),
                 text(x + 34, y, head, 15, bold=True),
                 text(x + 34, y + 20, tail, 13, fill=SOFT)]
    body += [text(x, 345, "The app treats the wheel as advice, never as a", 13,
                  fill=SOFT),
             text(x, 363, "rule: good DJs break it on purpose.", 13,
                  fill=SOFT)]
    save("camelot-wheel", 860, 462, "The Camelot wheel: which keys go "
         "together", body)


def three_against_four() -> None:
    body, left, width = [], 150, 680
    for row, (y, beats, loops, fill, pale, name, tempo) in enumerate((
            (70, 3, 4, BLUE, PALE, "Track A", "120 BPM"),
            (132, 4, 4, ORANGE, "#fdeee6", "Track B", "160 BPM"))):
        body += [text(24, y + 20, name, 15, bold=True),
                 text(24, y + 38, tempo, 13, fill=SOFT)]
        for loop in range(loops):
            for beat in range(beats):
                x = left + width * (loop + beat / beats) / loops
                body.append(rect(x, y, width / loops / beats - 3, 44,
                                 fill if beat == 0 else pale))
                body.append(text(x + width / loops / beats / 2 - 1, y + 28,
                                 str(beat + 1), 14, "middle",
                                 "#ffffff" if beat == 0 else INK, beat == 0))
    for loop in range(5):
        x = left + width * loop / 4 - 1.5
        body.append(line(x, 60, x, 188, INK, 1.2, "3 4"))
    body += [text(left, 214, "3 beats at 120 last exactly as long as 4 beats "
                  "at 160: 1.5 seconds.", 14),
             text(left, 236, "Loop three beats of A, and B fits inside. The "
                  "room speeds up by a third without a break.", 14, fill=SOFT)]
    save("three-against-four", 860, 258,
         "Changing tempo with a loop of 3 beats against 4", body)


def _track(body, y, parts, scale, x0, fill_text="#ffffff") -> None:
    x = x0
    for label, bars in parts:
        body.append(rect(x, y, bars * scale - 2, 34, PARTS[label]))
        if bars * scale > 44:
            body.append(text(x + bars * scale / 2 - 1, y + 22, label, 13,
                             "middle", INK if label in ("groove", "build")
                             else fill_text, True))
        x += bars * scale


def alignment() -> None:
    body, scale, x0 = [], 7.4, 110
    a = [("drop", 32), ("break", 16), ("drop", 16)]
    b = [("intro", 16), ("drop", 32)]
    for top, shift, verdict, why, fill in (
            (62, 8, "Phrases match, parts do not",
             "B drops while A is still in its own drop: the two fight.",
             RED),
            (212, 32, "Parts match too",
             "B drops exactly where A's break ends: the energy is handed over.",
             AQUA)):
        body += [dot(32, top + 2, 7, fill),
                 text(48, top + 7, verdict, 15, bold=True),
                 text(24, top + 41, "Track A", 13, fill=SOFT),
                 text(24, top + 81, "Track B", 13, fill=SOFT)]
        _track(body, top + 20, a, scale, x0)
        _track(body, top + 60, b, scale, x0 + shift * scale)
        drop = x0 + (shift + 16) * scale - 1
        body += [line(drop, top + 14, drop, top + 104, INK, 1.4, "3 4"),
                 text(x0, top + 120, why, 13, fill=SOFT)]
    save("lining-up-parts", 860, 350,
         "Lining up two tracks: the beats are not enough", body)


def bass_swap() -> None:
    body, x0, x1 = [], 120, 830
    for y, name, fill, first in ((70, "Track A", BLUE, True),
                                 (168, "Track B", ORANGE, False)):
        body += [text(24, y + 22, name, 15, bold=True),
                 text(24, y + 52, "bass", 13, fill=SOFT)]
        a, b, mid = 300, 640, 470
        melody = ([(x0, 0), (b, 0), (b + 70, 26)] if first
                  else [(a, 26), (a + 70, 0), (x1, 0)])
        top = " ".join(f"{x},{y + d}" for x, d in melody)
        body.append(f'<polygon points="{melody[0][0]},{y + 30} {top} '
                    f'{melody[-1][0]},{y + 30}" fill="{fill}" '
                    'fill-opacity="0.28"/>')
        body.append(rect(x0 if first else mid, y + 38,
                         (mid - x0) if first else (x1 - mid), 20, fill))
    body += [line(470, 58, 470, 240, INK, 1.4, "3 4"),
             text(470, 262, "the swap, on the first beat of a phrase", 13,
                  "middle"),
             text(120, 290, "Both melodies overlap, but only one bass plays at "
                  "a time: two basses together turn to mud.", 14, fill=SOFT)]
    save("bass-swap", 860, 312, "The most common transition: the bass swap",
         body)


# ── How machines learn ───────────────────────────────────────────

def cooccurrence() -> None:
    body = []
    sets = (("Set 1", "A B C"), ("Set 2", "A B D"), ("Set 3", "B A C"))
    for i, (name, tracks) in enumerate(sets):
        y = 76 + i * 50
        body.append(text(24, y + 20, name, 14, bold=True))
        for j, track in enumerate(tracks.split()):
            body += [rect(84 + j * 52, y, 44, 30, PALE, 6, "#9dc8f7"),
                     text(106 + j * 52, y + 20, track, 14, "middle",
                          bold=True)]
    body += [arrow(262, 138, 318, 138), text(290, 126, "count", 13, "middle",
                                             SOFT)]
    counts = {"AB": 3, "AC": 2, "AD": 1, "BC": 2, "BD": 1, "CD": 0}
    shade = {0: "#ffffff", 1: "#cce3fd", 2: "#84b9f3", 3: BLUE}
    names, cell, x0, y0 = "ABCD", 40, 372, 78
    for i, a in enumerate(names):
        body += [text(x0 + i * cell + 20, y0 - 8, a, 14, "middle", bold=True),
                 text(x0 - 14, y0 + i * cell + 25, a, 14, "middle",
                      bold=True)]
        for j, b in enumerate(names):
            n = counts.get("".join(sorted(a + b)))
            fill = "#f1f1f3" if a == b else shade[n]
            body.append(rect(x0 + j * cell, y0 + i * cell, cell - 2, cell - 2,
                             fill, 3, LINE))
            if a != b:
                body.append(text(x0 + j * cell + 19, y0 + i * cell + 25,
                                 str(n), 14, "middle",
                                 "#ffffff" if n == 3 else INK))
    x = 572
    for y, s, strong in ((92, "How to read it", True),
                         (116, "A and B share 3 sets.", False),
                         (136, "C and D never meet.", False),
                         (172, "What it cannot tell", True),
                         (196, "Why A goes with B, or what", False),
                         (216, "to do with a track no DJ has", False),
                         (236, "played yet.", False)):
        body.append(text(x, y, s, 14, fill=INK if strong else SOFT,
                         bold=strong))
    save("co-occurrence", 860, 262,
         "Co-occurrence: counting which tracks share the same sets", body)


def train_test() -> None:
    body, x0 = [], 24
    for i in range(20):
        test = i >= 15
        body.append(rect(x0 + i * 40.6, 62, 36, 46, ORANGE if test else BLUE,
                         6))
        body.append(text(x0 + i * 40.6 + 18, 91, str(i + 1), 13, "middle",
                         "#ffffff", True))
    body += [line(24, 122, 630, 122, BLUE, 2), line(634, 122, 832, 122,
                                                    ORANGE, 2),
             text(327, 144, "sets the model learns from", 14, "middle"),
             text(733, 144, "sets it is judged on", 14, "middle"),
             text(24, 178, "The model never sees the orange sets while "
                  "learning. A good score there means it understood "
                  "something;", 14, fill=SOFT),
             text(24, 198, "a good score on the blue ones only could mean it "
                  "learned them by heart.", 14, fill=SOFT)]
    save("train-and-test", 860, 220,
         "Learning on some sets, judging on others", body)


def the_question() -> None:
    body = [text(24, 66, "The DJ has just played:", 14, fill=SOFT)]
    for i in range(6):
        body.append(rect(24 + i * 46, 78, 40, 30, PALE, 6, "#9dc8f7"))
    body += [arrow(306, 93, 352, 93),
             text(372, 66, "Which of these 31 came next?", 14,
                  fill=SOFT)]
    for i in range(31):
        x, y = 372 + i % 11 * 42, 78 + i // 11 * 38
        real = i == 17
        body.append(rect(x, y, 36, 30, ORANGE if real else "#f1f1f3", 6, LINE))
        if real:
            body.append(text(x + 18, y + 21, "✓", 15, "middle", "#ffffff",
                             True))
    body += [text(24, 222, "One is the track really played. The 30 others have "
                  "the same style and almost the same tempo, so the easy", 14,
                  fill=SOFT),
             text(24, 242, "clues are gone. Score = how often the real one is "
                  "ranked above another. Pure chance gives 50%.", 14,
                  fill=SOFT)]
    save("the-question", 860, 264, "The question we ask the machine", body)


def _bars(name, title, rows, unit, top, baseline=None, note="") -> None:
    """Horizontal bars; rows = [(label, value, highlighted)]."""
    body, x0, x1 = [], 250, 780
    scale = (x1 - x0) / top
    for i, (label, value, strong) in enumerate(rows):
        y = 62 + i * 38
        body += [text(x0 - 12, y + 18, label, 14, "end", bold=strong),
                 rect(x0, y, value * scale, 24, BLUE if strong else "#9dc8f7"),
                 text(x0 + value * scale + 8, y + 18, f"{value:g}{unit}", 14,
                      bold=strong)]
    bottom = 62 + len(rows) * 38
    body.append(line(x0, 54, x0, bottom, SOFT, 1))
    if baseline is not None:
        x = x0 + baseline[0] * scale
        body += [line(x, 54, x, bottom + 2, INK, 1.4, "3 4"),
                 text(x, bottom + 18, baseline[1], 13, "middle")]
        bottom += 20
    lines = note.split("\n") if note else []
    for i, s in enumerate(lines):
        body.append(text(24, bottom + 24 + i * 20, s, 13, fill=SOFT))
    save(name, 860, bottom + 22 + 20 * len(lines), title, body)


def what_guides_a_dj() -> None:
    # 35 224 transitions of 7 378 sets, judged on sets never seen (2027-01-01).
    _bars("what-guides-a-dj", "What guides the next track, across thousands "
          "of sets",
          [("key", 51.8, False), ("energy", 55.0, False),
           ("tempo", 55.7, False), ("mood", 64.4, True),
           ("everything together", 65.2, True)], "%", 75,
          (50, "pure chance"),
          "How often the track really played is ranked above another of the "
          "same style and tempo.\nTempo looks weak because the others were "
          "chosen with almost the same tempo.")


def top_ten() -> None:
    # 561 transitions of one DJ, on later sets never seen (2026-12-31).
    _bars("top-ten", "Is the track really played next in the first ten "
          "suggestions?",
          [("picked at random", 1, False), ("closest tempo", 15, False),
           ("former hand-written score", 18, False),
           ("learned from the DJ's own sets", 48.5, True)], "%", 60, None,
          "561 transitions of one DJ, among 1,549 tracks. The former score was "
          "measured on 45 of them only.")


def how_many_examples() -> None:
    points = ((500, 64.7), (1500, 65.1), (5000, 65.3), (15000, 65.3),
              (26599, 65.2))
    body, x0, x1, y0, y1 = [], 90, 800, 240, 70
    sx = lambda n: x0 + (math.log10(n) - math.log10(400)) / (  # noqa: E731
        math.log10(32000) - math.log10(400)) * (x1 - x0)
    sy = lambda v: y0 - (v - 50) / 20 * (y0 - y1)              # noqa: E731
    for v in (50, 55, 60, 65, 70):
        body += [line(x0, sy(v), x1, sy(v), SOFT if v == 50 else LINE,
                      1.4 if v == 50 else 1, "3 4" if v == 50 else ""),
                 text(x0 - 10, sy(v) + 5, f"{v}%", 13, "end", SOFT)]
    body.append(text(x1, sy(50) - 8, "pure chance", 13, "end", SOFT))
    body.append('<polyline fill="none" stroke="' + BLUE
                + '" stroke-width="2" points="'
                + " ".join(f"{sx(n):.1f},{sy(v):.1f}" for n, v in points)
                + '"/>')
    for n, v in points:
        body += [dot(sx(n), sy(v), 5, BLUE),
                 text(sx(n), sy(v) - 14, f"{v:g}%", 13, "middle", bold=True),
                 text(sx(n), y0 + 22, f"{n:,}", 13, "middle",
                      SOFT)]
    body += [text((x0 + x1) / 2, y0 + 44, "transitions learned from", 13,
                  "middle", SOFT),
             text(24, 314, "About 1,500 are enough. More of the same data "
                  "teaches nothing new: we need the reasons, not more "
                  "examples.", 14, fill=SOFT)]
    save("how-many-examples", 860, 334, "How many examples does it need?",
         body)


# ── Drawn from the local library ─────────────────────────────────

def real_structure() -> bool:
    import numpy as np

    from app.engine import library, waveform
    track = next((t for t in library.all_tracks(library.get_connection())
                  if "If U Need It" in (t["title"] or "")), None)
    peaks = waveform.cached(track["path"]) if track else None
    if peaks is None:
        return False
    sections = library.get_sections(track)
    length, body, x0, width = float(track["duration"]), [], 24, 812
    peaks = np.abs(np.asarray(peaks, dtype=float)).ravel()
    bars = 270
    edges = np.linspace(0, len(peaks), bars + 1)
    levels = [float(peaks[int(a):max(int(a) + 1, int(b))].max())
              for a, b in zip(edges, edges[1:])]
    top = max(levels)
    for i, level in enumerate(levels):
        at = (i + 0.5) / bars * length
        label = next((s["label"] for s in sections
                      if s["start"] <= at < s["end"]), "outro")
        h = max(2.0, 108 * level / top)
        body.append(rect(x0 + i * width / bars, 158 - h / 2, 2, h,
                         PARTS[label], 1))
    meaning = {"intro": "drums only", "drop": "full energy",
               "break": "the kick stops", "outro": "empties"}
    for s in sections:
        x = x0 + s["start"] / length * width
        w = (s["end"] - s["start"]) / length * width
        body.append(rect(x, 58, w - 2, 28, PARTS[s["label"]]))
        if w > 50:
            body += [text(x + w / 2, 77, s["label"], 14, "middle", "#ffffff",
                          True),
                     text(x + w / 2, 236, meaning.get(s["label"], ""), 13,
                          "middle", SOFT),
                     text(x + w / 2, 254, f"{s['bars']} bars", 13, "middle",
                          SOFT)]
    save("track-structure", 860, 276,
         "A real track, as the app reads it", body)
    return True


def mood_map() -> bool:
    import numpy as np

    from app.engine import library, mood
    groups = (("hard techno", BLUE, ("NIKOLINA", "SHRANZ_Radio_001")),
              ("UK / speed garage", ORANGE, ("SPEEDY GARAGE", "UK DJ SET")),
              ("latin house", AQUA, ("Latino House",)))
    rng, vectors, owners = np.random.default_rng(0), [], []
    tracks = library.all_tracks(library.get_connection())
    for g, (_, _, folders) in enumerate(groups):
        found = [v for t in tracks
                 if os.path.basename(os.path.dirname(t["path"])) in folders
                 and (v := mood.unpack(t.get("mood_vec"))) is not None]
        for i in rng.permutation(len(found))[:90]:
            vectors.append(found[i])
            owners.append(g)
    if len(vectors) < 100:
        return False
    x = np.stack(vectors)
    x = x - x.mean(axis=0)
    flat = x @ np.linalg.svd(x, full_matrices=False)[2][:2].T
    low, high = np.percentile(flat, [1, 99], axis=0)
    flat = np.clip((flat - low) / (high - low), 0, 1)
    body = [dot(40 + 520 * a, 340 - 270 * b, 5, groups[g][1])
            for (a, b), g in zip(flat, owners)]
    for i, (name, fill, _) in enumerate(groups):
        body += [dot(606, 96 + i * 30, 6, fill),
                 text(622, 101 + i * 30, name, 14, bold=True)]
    for i, s in enumerate(("Each dot is a real track.", "The machine only heard"
                           " the sound:", "it was never told the style.",
                           "Neighbours sound alike.")):
        body.append(text(600, 210 + i * 21, s, 14, fill=SOFT))
    save("mood-map", 860, 366, "Turning sound into a place on a map", body)
    return True


# Klangkuenstler, Outworld Secret Rave, 2024: loudness of two tracks read from
# the recording with their originals beside it, every 5 s from 450 s on.
_REAL_SWAP = {
    "a_low": (0.0, 0.0, 0.0, 0.66, 0.42, 0.62, 0.84, 0.37, 0.19, 0.83, 0.32,
        0.32, 0.37, 0.97, 0.96, 0.97, 0.98, 0.43, 1.0, 0.99, 0.78, 1.0, 0.31,
        0.99, 0.98, 0.54, 0.99, 0.77, 0.36, 0.29, 0.29, 0.64, 0.46, 0.51, 0.5,
        0.24, 0.04, 0.0, 0.55, 0.55, 0.55, 0.53, 0.13, 0.08, 0.0, 0.0, 0.0),
    "a_top": (0.0, 0.0, 0.0, 0.0, 0.26, 0.73, 1.14, 1.2, 1.2, 1.2, 1.2, 1.2,
        1.2, 1.15, 1.15, 1.15, 1.15, 1.18, 1.12, 1.06, 1.0, 0.91, 0.94, 0.79,
        0.78, 0.73, 0.7, 0.65, 0.58, 0.65, 0.54, 0.58, 0.6, 0.69, 0.68, 0.64,
        0.47, 0.16, 0.27, 0.24, 0.23, 0.25, 0.52, 0.22, 0.0, 0.0, 0.0),
    "b_low": (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.01, 0.0, 0.05, 0.1,
        0.2, 0.0, 0.0, 0.0, 0.0, 0.09, 0.0, 0.0, 0.16, 0.0, 0.11, 0.02, 0.06,
        0.27, 0.06, 0.15, 0.14, 0.11, 0.86, 0.77, 0.94, 0.95, 0.95, 0.98,
        0.37, 0.69, 1.01, 1.0, 0.99, 1.01, 1.03, 1.03, 1.01, 0.45, 0.96),
    "b_top": (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.08, 0.12, 0.09, 0.11, 0.11,
        0.1, 0.26, 0.27, 0.3, 0.33, 0.33, 0.43, 0.68, 0.77, 0.83, 0.8, 0.97,
        0.89, 0.89, 0.93, 0.94, 0.9, 0.87, 1.0, 0.83, 0.87, 0.89, 0.87, 0.81,
        0.83, 1.02, 1.0, 0.98, 1.0, 1.01, 1.02, 0.95, 0.94, 0.96, 0.97),
}


def real_swap() -> None:
    """One transition of a real set, measured (docs/ETUDE_SETS.md)."""
    x0, x1, first, step, swap = 120, 740, 450, 5, 599

    def x(t): return x0 + (t - first) / 230 * (x1 - x0)
    body = []
    lanes = (("Track A", "leaving", "a", 62), ("Track B", "arriving", "b", 192))
    for name, role, key, top in lanes:
        base = top + 92
        body += [text(20, top + 44, name, 15, bold=True),
                 text(20, top + 62, role, 12, fill=SOFT),
                 line(x0, base, x1, base)]
        for band, color in (("top", BLUE), ("low", RED)):
            points = " ".join(
                f"{x(first + i * step):.1f},{base - 72 * v:.1f}"
                for i, v in enumerate(_REAL_SWAP[f"{key}_{band}"]))
            body.append(f'<polyline points="{points}" fill="none" '
                        f'stroke="{color}" stroke-width="2.5"/>')
    body += [line(x(swap), 54, x(swap), 290, INK, 1.4, "5 4"),
             text(x(swap) + 6, 60, "B's drop", 13, bold=True)]
    for minute in (8, 9, 10, 11):
        body.append(text(x(60 * minute), 306, f"{minute} min", 12, "middle",
                         SOFT))
    body += [rect(x0, 322, 14, 4, RED, 2), text(x0 + 20, 328, "bass", 13),
             rect(x0 + 74, 322, 14, 4, BLUE, 2),
             text(x0 + 94, 328, "mids and highs", 13)]
    save("real-swap", 760, 344, "A real transition, read from the sound",
         body)


def main() -> None:
    for draw in (counting, camelot, three_against_four, alignment, bass_swap,
                 cooccurrence, train_test, the_question, what_guides_a_dj,
                 top_ten, how_many_examples, real_swap):
        draw()
    for draw in (real_structure, mood_map):
        try:
            done = draw()
        except Exception as e:
            done = False
            print(f"{draw.__name__}: {e}")
        if not done:
            print(f"{draw.__name__}: no local library, figure left as it is")
    print(f"{len(list(OUT.glob('*.svg')))} figures in {OUT}")


if __name__ == "__main__":
    main()
