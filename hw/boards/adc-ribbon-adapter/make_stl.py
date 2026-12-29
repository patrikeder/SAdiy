#!/usr/bin/env python3
"""Write adc_ribbon_adapter.stl: the adapter board with simplified connector and part bodies.

Needs KiCad's pcbnew and numpy. Bodies are boxes with nominal catalogue sizes, not vendor
models, for checking the fit in the enclosure. Units mm; origin at J1 pin 1, z = 0 is the
underside of the board, +y points towards J1 row 1.
"""

from pathlib import Path

import numpy as np
import pcbnew

HERE = Path(__file__).resolve().parent
PCB = 1.6
PIN = 0.32  # half width of a 0.64 mm square pin
TAIL = PCB + 2.0  # solder tail above the underside

board = pcbnew.LoadBoard(str(HERE / "adc_ribbon_adapter.kicad_pcb"))
parts = {f.GetReference(): f for f in board.GetFootprints()}
origin = parts["J1"].FindPadByNumber("1").GetPosition()


def xy(point):
    return (round(pcbnew.ToMM(point.x - origin.x), 3), round(-pcbnew.ToMM(point.y - origin.y), 3))


def pins(ref):
    return [xy(p.GetPosition()) for p in parts[ref].Pads() if p.GetNumber()]


ops = []  # (filled, x0, x1, y0, y1, z0, z1), applied in order


def box(x0, x1, y0, y1, z0, z1, filled=True):
    ops.append((filled, x0, x1, y0, y1, z0, z1))


edges = board.GetBoardEdgesBoundingBox()
(left, top) = xy(edges.GetOrigin())
(right, bottom) = xy(edges.GetEnd())
box(left, right, bottom, top, 0, PCB)

# J1: 2x24 socket below the board
px, py = zip(*pins("J1"))
box(min(px) - 1.27, max(px) + 1.27, min(py) - 1.27, max(py) + 1.27, -8.5, 0.05)
for x, y in pins("J1"):
    box(x - PIN, x + PIN, y - PIN, y + PIN, 0, TAIL)

# J2, J4, J5: right-angle box headers below the board, mating face towards +x
for ref in ("J2", "J4", "J5"):
    px, py = zip(*pins(ref))
    x0, y0, y1 = min(px), min(py), max(py)
    box(x0 + 4.38, x0 + 13.28, y0 - 5.08, y1 + 5.08, -8.85, 0.05)
    box(x0 + 6.8, x0 + 13.28, y0 - 3.9, y1 + 3.9, -7.65, -1.25, filled=False)
    for x, y in pins(ref):
        z = -5.72 if abs(x - x0) < 0.1 else -3.18
        box(x - PIN, x + PIN, y - PIN, y + PIN, z - PIN, TAIL)
        box(x - PIN, x0 + 11.5, y - PIN, y + PIN, z - PIN, z + PIN)

# J6: right-angle 1x4 pin header below the board
px, py = zip(*pins("J6"))
x0 = min(px)
box(x0 + 1.5, x0 + 4.04, min(py) - 1.27, max(py) + 1.27, -2.54, 0.05)
for x, y in pins("J6"):
    box(x - PIN, x + PIN, y - PIN, y + PIN, -1.27 - PIN, TAIL)
    box(x - PIN, x0 + 10.04, y - PIN, y + PIN, -1.27 - PIN, -1.27 + PIN)

# 0805 parts on top (J3 is optional and left out)
for ref, footprint in parts.items():
    if ref[0] in "RC":
        x, y = xy(footprint.GetPosition())
        box(x - 1.0, x + 1.0, y - 0.625, y + 0.625, PCB - 0.05, PCB + 0.6)

# exact union of the boxes on the grid spanned by all their faces
grid = [np.unique(np.round([v for op in ops for v in op[1 + 2 * a : 3 + 2 * a]], 3)) for a in range(3)]
full = np.zeros([len(g) - 1 for g in grid], bool)
for filled, *c in ops:
    full[tuple(slice(*np.searchsorted(grid[a], np.round(c[2 * a : 2 * a + 2], 3))) for a in range(3))] = filled

triangles = []
padded = np.pad(full, 1)
for axis in range(3):
    u, v = (axis + 1) % 3, (axis + 2) % 3
    for side in (0, 1):
        exposed = padded & ~np.roll(padded, 1 if side == 0 else -1, axis)
        for cell in np.argwhere(exposed) - 1:
            corners = []
            for du, dv in ((0, 0), (1, 0), (1, 1), (0, 1)):
                p = [0.0] * 3
                p[axis] = grid[axis][cell[axis] + side]
                p[u] = grid[u][cell[u] + du]
                p[v] = grid[v][cell[v] + dv]
                corners.append(p)
            if side == 0:
                corners.reverse()
            triangles += [(corners[0], corners[1], corners[2]), (corners[0], corners[2], corners[3])]

tri = np.array(triangles, "<f4")
normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
normal /= np.linalg.norm(normal, axis=1)[:, None]
record = np.zeros(len(tri), [("n", "<f4", 3), ("v", "<f4", (3, 3)), ("attr", "<u2")])
record["n"], record["v"] = normal, tri
with open(HERE / "adc_ribbon_adapter.stl", "wb") as out:
    out.write(b"SAdiy EBAZ adapter".ljust(80, b"\0"))
    out.write(np.uint32(len(tri)).tobytes())
    out.write(record.tobytes())

# every edge of a closed, consistently oriented surface is used once in each direction
directed = {}
for t in tri.round(3).tolist():
    for a, b in ((0, 1), (1, 2), (2, 0)):
        key = (tuple(t[a]), tuple(t[b]))
        directed[key] = directed.get(key, 0) + 1
bad = sum(n != directed.get((b, a), 0) for (a, b), n in directed.items())
low, high = tri.reshape(-1, 3).min(0), tri.reshape(-1, 3).max(0)
print(f"{len(tri)} triangles, size {np.round(high - low, 2)}, z {low[2]:.2f}..{high[2]:.2f}, open edges {bad}")
