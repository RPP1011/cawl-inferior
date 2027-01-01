"""Pixel-only readers for named markers and flat-color square grids."""
import csv
from io import StringIO
import os
import re
import subprocess

import cv2
import numpy as np


def lines(rgb):
    """Use local Tesseract to group sparse words into text lines with pixel bounds."""
    ok, png = cv2.imencode(".png", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
    if not ok:
        raise ValueError("Cannot encode diagram.")
    proc = subprocess.run(["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "11", "tsv"],
                          input=png.tobytes(), capture_output=True, check=True, timeout=30,
                          env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    groups = {}
    for word in csv.DictReader(StringIO(proc.stdout.decode()), delimiter="\t", quoting=csv.QUOTE_NONE):
        if word["level"] == "5" and word["text"]:
            key = tuple(word[k] for k in ("block_num", "par_num", "line_num"))
            groups.setdefault(key, []).append(word)
    for words in groups.values():
        left = min(int(w["left"]) for w in words)
        top = min(int(w["top"]) for w in words)
        right = max(int(w["left"])+int(w["width"]) for w in words)
        bottom = max(int(w["top"])+int(w["height"]) for w in words)
        name = " ".join(w["text"] for w in words).replace("’", "'").strip()
        if name and len(name) <= 80 and re.search(r"\w", name) and name.lower() not in {
                "a", "an", "the", "some", "his", "their", "her", "my", "our", "this", "that"}:
            yield name, (left, top, right, bottom)


def labels(rgb):
    items = [dict(concept=name, position=[(l+r)/2, (t+b)/2])
             for name, (l, t, r, b) in lines(rgb)]
    return dict(origin="ocr", instances=items[:64], truncated=len(items) > 64)


def markers(rgb):
    """Match colored marker components to nearby printed labels above them."""
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    mask = (hsv[:, :, 1] > 20).astype("uint8")
    _, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    components = [(int(x), int(y), int(w), int(h)) for x, y, w, h, area in stats[1:]
                  if area >= 100 and min(w, h) >= 8]
    # Limit OCR to dark neutral lettering. Color shapes otherwise resemble letters.
    text = np.where((hsv[:, :, 1] < 16) & (hsv[:, :, 2] < 160), 0, 255).astype("uint8")
    words = list(lines(cv2.cvtColor(text, cv2.COLOR_GRAY2RGB)))
    candidates = []
    for i, (x, y, w, h) in enumerate(components):
        for j, (_, (l, t, r, b)) in enumerate(words):
            if x-w <= l <= x+w and -0.25*h <= y-b <= h and r-l >= 0.5*w:
                candidates.append((abs(x-l)+abs(y-b), i, j))
    used, assigned = set(), {}
    for _, i, j in sorted(candidates):
        if j not in used and i not in assigned:
            assigned[i] = j
            used.add(j)
    items = []
    for i, (x, y, w, h) in enumerate(components):
        label = words[assigned[i]][0] if i in assigned else f"unlabeled_{i+1}"
        items.append(dict(concept=label, position=[x+w/2, y+h/2]))
    return dict(origin="markers", instances=items)


def blocks(rgb):
    """Read a rectangular board with dark outer walls and at least one single-cell color."""
    colors = {"black": (0, 0, 0), "white": (255, 255, 255), "red": (255, 0, 0),
              "green": (0, 255, 0), "blue": (0, 0, 255), "yellow": (255, 255, 0)}
    view = cv2.resize(rgb, (384, 384), interpolation=cv2.INTER_NEAREST)
    x, y, w, h = cv2.boundingRect(cv2.inRange(view, (0, 0, 0), (32, 32, 32)))
    pitches = []
    for tint in list(colors.values())[2:]:
        left, top, width, height = cv2.boundingRect(cv2.inRange(view, tint, tint))
        if min(width, height) > 1 and abs(width-height) <= 2:
            pitches.append((width+height)/2)
    if not pitches:
        return dict(origin="blocks", instances=[])
    pitch = min(pitches)
    cols, rows = round(w/pitch), round(h/pitch)
    items = []
    if 0 < rows*cols <= 64:
        for j in range(rows):
            for i in range(cols):
                point = view[int(y+(j+.5)*h/rows), int(x+(i+.5)*w/cols)].astype(int)
                color = min(colors, key=lambda c: np.sum((point-colors[c])**2))
                items.append(dict(concept=color+" block", color=color, position=[i, j]))
    return dict(origin="blocks", instances=items)
