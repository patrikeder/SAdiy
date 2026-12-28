"""What the extra responses of an FFT sweep are: used by `pl_fft_check.py`, no hardware access in here.

A point that reads much higher with the FFT than swept is not always a spur. `classify` sorts such points into

  skirt       the signal itself, seen through the FFT's window. The limit is the envelope of the Hann window at the
              point's distance from the signal, so a response that stands above it is not swallowed. One below it cannot
              be told from the skirt.
  image       a signal on the other side of the LO. A point at f read with the LO at `lo` also answers to a signal at
              2 * lo - f. (All points of an LO setting share its LO, so the image is not simply 2 IF away.)
  spur        still there, at the same frequency, when the LO is on the other side: neither skirt nor image.
  unassigned  everything else, with the reason.

An image has to pass two tests, because each alone can be wrong. It must be gone with the LO on the other side; so are
other responses that depend on the LO (a fixed frequency at the IF, a spur of the synthesiser), so "gone" alone is not
enough. And there must be a signal where the image comes from: the known one, or one that `verify` finds.
About 65 dB below a strong signal the NCO's own spurs (phase truncation, on the PL model) can still pose as either."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

KEEP_DB = 6.0                          # with the LO on the other side: down by less than this = still there
LEVEL_DB = 6.0                         # an image and the signal it comes from read the same within this
MASK_MARGIN_DB = 3.0                   # above the window's envelope (its scalloping is 1.42 dB)

SKIRT, IMAGE, SPUR, UNASSIGNED = "skirt", "image", "spur", "unassigned"

# frequency -> ((frequency, level) of what is there with both LO sides, "") or (None, why it cannot be measured)
Verify = Callable[[float], Tuple[Optional[Tuple[float, float]], str]]


@dataclass
class Response:
    kind: str
    point: int                          # its strongest point
    points: List[int] = field(default_factory=list)
    source_hz: Optional[float] = None   # image: the signal it comes from; unassigned: where that would have to be
    source_dbm: Optional[float] = None
    known: bool = False                 # image of the known signal
    note: str = ""


def hann_envelope_db(bins: float) -> float:
    """Upper envelope of the Hann window's response `bins` away from a tone, relative to its peak (0 or below)."""
    if bins <= 1.0:
        return 0.0
    return min(0.0, -20.0 * math.log10(math.pi * bins * (bins * bins - 1.0)))


def classify(f_hz: Sequence[float], lo_hz: Sequence[float], levels: Sequence[float], other: Sequence[Optional[float]],
             candidates: Sequence[int], signal: int, *, df_hz: float, step_hz: float, verify: Verify,
             other_note: str = "not measured with the LO on the other side") -> List[Response]:
    """`levels` are the FFT sweep's, `other` the same points with the LO on the other side (None: no usable reading),
    `lo_hz` the LO each point was read with, `signal` the point of the known signal. Every candidate ends up in exactly
    one response; the strongest come first."""
    slack = max(step_hz, df_hz)         # how far a tone can be from the point that shows it, for two of them

    def under(offset_hz: float, level: float, peak: float) -> bool:
        return level <= peak + MASK_MARGIN_DB + hann_envelope_db(max(0.0, abs(offset_hz) - slack) / df_hz)

    def stays(k: int) -> Optional[bool]:
        if other[k] is None:
            return None
        # what the signal's own skirt explains on the other side does not count
        near = [other[j] for j in range(max(0, k - 1), min(len(other), k + 2))
                if other[j] is not None and not under(f_hz[j] - f0, other[j], p0)]
        return bool(near) and max(near) > levels[k] - KEEP_DB

    def mirror(k: int) -> float:
        return 2.0 * lo_hz[k] - f_hz[k]

    f0, p0 = f_hz[signal], levels[signal]
    left = sorted(candidates, key=lambda k: -levels[k])
    skirt = [k for k in left if under(f_hz[k] - f0, levels[k], p0)]
    found = [Response(SKIRT, skirt[0], skirt)] if skirt else []
    left = [k for k in left if k not in set(skirt)]
    while left:
        k = left[0]
        kept, source = stays(k), mirror(k)
        if kept:
            r = Response(SPUR, k)
        elif under(source - f0, levels[k], p0) and (abs(source - f0) > slack or levels[k] > p0 - LEVEL_DB):
            r = Response(IMAGE, k, source_hz=f0, source_dbm=p0, known=True, note=other_note if kept is None else "")
        else:
            there, why = verify(source)
            if there is not None and abs(there[1] - levels[k]) <= LEVEL_DB:
                r = Response(IMAGE, k, source_hz=there[0], source_dbm=there[1], note=other_note if kept is None else "")
            else:
                if there is not None:
                    why = f"no such signal there ({there[1]:.1f} dBm)"
                lead = other_note if kept is None else "gone with the LO on the other side"
                r = Response(UNASSIGNED, k, source_hz=source, note=f"{lead}; {why}")
        # its own skirt goes with it: along the RF axis, for an image along the axis of the signal it comes from (which
        # also joins the images that one signal leaves in several LO settings)
        for j in left:
            if r.kind == IMAGE:
                same = stays(j) is not True and under(mirror(j) - source, levels[j], levels[k])
            else:
                same = under(f_hz[j] - f_hz[k], levels[j], levels[k]) and (r.kind == SPUR or stays(j) is not True)
            if same:
                r.points.append(j)
        taken = set(r.points)
        left = [j for j in left if j not in taken]
        found.append(r)
    return found
