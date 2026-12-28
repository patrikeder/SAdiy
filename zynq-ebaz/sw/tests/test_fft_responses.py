"""`pl_fft_check.py` tells the signal's skirt, images and spurs apart (`fft_responses.py`), on the PL model. No board.

The pins act as a mixer with several signals: each gives an IF at |LO - signal|, so its images come by themselves. A
spur of the FFT mode is a signal that is only there while that mode is on."""
import math
import random
import sys
from pathlib import Path

import pytest
from sadiy_ebaz.platforms.ebaz_pl import EbazPlPlatform, engine_on

from sadiy import config

from test_channels import ChannelMixer
from test_point_groups import AD, FS_HZ, Mixer, lo_of

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import pl_channel_check  # noqa: E402
import pl_fft_check  # noqa: E402
from fft_responses import IMAGE, SKIRT, SPUR, UNASSIGNED, classify, hann_envelope_db  # noqa: E402

SOURCE = 100e6
DF, STEP = 24.4e3, 10e3
UNKNOWN = 122.1e6                      # its image is inside a 4 MHz span around SOURCE
_rng = random.Random(1)
NOISE = [_rng.gauss(0.0, 1.0) for _ in range(1 << 16)]                    # one ADC count rms, about as on the board


class Scene(Mixer):
    """`signals`: (Hz, amplitude). `fft_only`: the same, while the FFT mode is on. `if_only`: (IF Hz, amplitude), a
    fixed frequency at the ADC, whatever the LO, while the FFT mode is on. `low_side_gain`: factor for LO < SOURCE."""

    def __init__(self, signals, fft_only=(), if_only=(), low_side_gain=1.0, **kw):
        super().__init__(**kw)
        self.signals, self.fft_only, self.if_only = list(signals), list(fft_only), list(if_only)
        self.low_side_gain = low_side_gain
        self._tones = []

    def _pins(self, n):
        key = (len(self.m.spi_words), bool(self.m._rw[("FFT", "enable")]))
        if self._seen[0] != key:
            words = self.m.spi_words
            lo = lo_of(words) if {0, 1, 4} <= {w & 7 for w in words} else 0.0
            rf = self.signals + (self.fft_only if key[1] else [])
            gain = self.low_side_gain if lo < SOURCE else 1.0
            tones = [(abs(lo - f), a * gain) for f, a in rf] + (self.if_only if key[1] else [])
            self._seen = (key, 0.0)
            # the chain's 30 MHz low-pass; what is left above folds back at the ADC
            self._tones = [(2 * math.pi * f / FS_HZ, a if f < 30e6 else 0.02 * a) for f, a in tones]
        noise = NOISE[(n + 7919 * len(self.m.spi_words)) & 0xFFFF]             # other noise at every LO setting
        return int(round(2048 + noise + sum(a * math.sin(w * n + 0.3) for w, a in self._tones))), False


def check(mix, span=(4e6, 401), injection="high"):
    cfg = config.load()
    cfg["rf"]["injection"] = injection
    cfg["ad9226"] = {**cfg["ad9226"], **AD, "cic_r": "auto"}
    cfg["sweep"]["averages"] = 4                      # with one frame, single noise peaks reach 10 dB over the floor
    plat = EbazPlPlatform(mix.m.read, mix.m.write, detector="ad9226", poll_s=0.0)
    engine = engine_on(plat, cfg, sleep=lambda s: None)
    row = pl_fft_check.check_sweeps(engine, cfg, SOURCE, 0.0, 1, spans=(span,))[0]
    lines = []
    pl_fft_check.report([], [row], lines.append)
    assert sum(row["counts"].values()) == row["higher"]                   # nothing is dropped
    return row, lines


def of_kind(row, kind):
    return [(r, f) for r, f, _fft, _swept in row["responses"] if r.kind == kind]


def test_a_clean_signal_has_only_a_skirt():
    row, _lines = check(Scene([(SOURCE, 900)]))
    assert row["counts"][SKIRT] == row["higher"] > 10


def test_the_image_of_the_signal_is_named_and_filter_aliases_are_not_hidden():
    row, lines = check(Scene([(SOURCE, 200)]), span=(50e6, 1001))         # about 70 dB over the floor, as on the board
    images = of_kind(row, IMAGE)
    assert [r.known for r, _f in images] == [True]
    # not 2 IF below: inside an LO setting the image runs the other way
    assert images[0][1] == pytest.approx(SOURCE - 21.4e6, abs=3e6) and abs(images[0][1] - (SOURCE - 21.4e6)) > 100e3
    assert row["counts"][SKIRT] > 0 and any(line.strip().startswith("image of the signal: ") for line in lines)
    # the signal at an IF of about 23 MHz aliases through the FFT's filter (12.5 MS/s): neither skirt nor image
    assert any(abs(f - 113.6e6) < 0.2e6 for _r, f in of_kind(row, SPUR) + of_kind(row, UNASSIGNED))


@pytest.mark.parametrize("injection, unknown", [("high", UNKNOWN), ("low", 2 * SOURCE - UNKNOWN)])
def test_an_unknown_image_is_traced_to_its_signal(injection, unknown):
    row, lines = check(Scene([(SOURCE, 900), (unknown, 60)]), injection=injection)
    images = of_kind(row, IMAGE)
    assert len(images) == 1 and not images[0][0].known
    assert images[0][0].source_hz == pytest.approx(unknown, abs=30e3)
    assert row["counts"][SPUR] == row["counts"][UNASSIGNED] == 0
    assert any(f"image of a signal at {images[0][0].source_hz / 1e6:.3f} MHz" in line for line in lines)


def test_skirt_image_and_spur_in_one_sweep():
    row, lines = check(Scene([(SOURCE, 900), (UNKNOWN, 60)], fft_only=[(101.2e6, 40)]))
    spurs, images = of_kind(row, SPUR), of_kind(row, IMAGE)
    assert len(spurs) == 1 and spurs[0][1] == pytest.approx(101.2e6, abs=30e3)
    assert len(images) == 1 and images[0][0].source_hz == pytest.approx(UNKNOWN, abs=30e3)
    assert row["counts"][SKIRT] > 0 and row["counts"][UNASSIGNED] == 0
    assert sum("SPUR: 101." in line for line in lines) == 1


def test_a_response_that_only_moves_with_the_lo_is_not_called_an_image():
    """A fixed frequency at the ADC is gone at its place with the LO on the other side, as an image is."""
    row, lines = check(Scene([(SOURCE, 900)], if_only=[(9.8e6, 60)]))
    strongest = [r for r in row["responses"] if r[0].kind != SKIRT][0]
    assert strongest[0].kind == UNASSIGNED and strongest[2] > -20 and row["counts"][IMAGE] == 0
    assert any("NOT ASSIGNED" in line and "no such signal there" in line for line in lines)


def test_without_a_working_other_side_nothing_is_called_a_spur():
    row, _lines = check(Scene([(SOURCE, 900), (UNKNOWN, 60)], fft_only=[(101.2e6, 40)], low_side_gain=0.01))
    images, open_ = of_kind(row, IMAGE), of_kind(row, UNASSIGNED)
    assert row["counts"][SPUR] == 0 and len(images) == len(open_) == 1
    assert images[0][0].source_hz == pytest.approx(UNKNOWN, abs=30e3)     # its signal is found all the same
    assert open_[0][1] == pytest.approx(101.2e6, abs=30e3)
    assert all("cannot be compared" in r.note for r, _f in images + open_)


# ---- the sorting alone ------------------------------------------------------------------------------------------
def sort(peaks, other=None, signal_at=None, n=401, verify=lambda f: (None, "nothing asked")):
    """One LO setting in the middle of 98 .. 102 MHz; `peaks` {point: level} on a floor of -80, the signal at -10."""
    f = [98e6 + k * STEP for k in range(n)]
    levels = [-80.0] * n
    levels[200] = -10.0
    for k, level in peaks.items():
        levels[k] = level
    lo = [signal_at or 110.7e6] * n
    return classify(f, lo, levels, other or levels, sorted(peaks), 200, df_hz=DF, step_hz=STEP, verify=verify)


def test_the_window_envelope():
    assert hann_envelope_db(0.0) == hann_envelope_db(1.0) == 0.0
    assert hann_envelope_db(2.5) == pytest.approx(-32.3, abs=0.5) and hann_envelope_db(10.0) < -69


def test_a_spur_above_the_skirt_is_not_swallowed():
    assert [r.kind for r in sort({215: -60.0})] == [SKIRT]
    assert [r.kind for r in sort({215: -30.0})] == [SPUR]                 # 150 kHz off: the window is 45 dB down


def test_a_spur_at_the_place_of_the_signals_image_stays_a_spur():
    lo = (SOURCE + 98.5e6) / 2                                           # the image of 100 MHz falls on 98.5 MHz
    gone = [-80.0] * 401
    assert [(r.kind, r.known) for r in sort({50: -10.0}, gone, lo)] == [(IMAGE, True)]
    assert [r.kind for r in sort({50: -10.0}, None, lo)] == [SPUR]        # still there with the LO on the other side
    assert [r.kind for r in sort({50: -40.0}, gone, lo)] == [UNASSIGNED]  # an image would be as strong as the signal


def test_a_signal_of_another_level_does_not_explain_an_image():
    gone = [-80.0] * 401
    for level, kind in ((-32.0, IMAGE), (-60.0, UNASSIGNED)):
        found = sort({50: -30.0}, gone, verify=lambda f, level=level: ((f, level), ""))
        assert [r.kind for r in found] == [kind] and found[0].source_hz == pytest.approx(122.9e6)


def test_no_reading_with_the_other_side_is_said():
    found = sort({50: -30.0, 300: -40.0}, [None] * 401)
    assert [r.kind for r in found] == [UNASSIGNED] * 2 and all("other side" in r.note for r in found)


# ---- pl_channel_check.py ----------------------------------------------------------------------------------------
def test_the_channel_check_does_not_count_skirt_or_images():
    """Both of its sweeps use the same filter and the same LO settings, so skirt and images cancel out."""
    class ChannelScene(ChannelMixer):
        def __init__(self, only_with_channels=()):
            super().__init__()
            scene = Scene([(SOURCE, 900), (UNKNOWN, 60)])
            scene.m = self.m
            plain = scene.signals

            def pins(n):
                many = self.m._rw[("DDC", "n_ch")] > 1
                scene.signals = plain + list(only_with_channels) if many else plain
                scene._seen = (None, 0.0) if many != getattr(scene, "many", None) else scene._seen
                scene.many = many
                return scene._pins(n)

            self.m.fe_pins = pins

    def row(mix):
        cfg = config.load()
        cfg["ad9226"] = {**cfg["ad9226"], **AD, "cic_r": "auto"}
        plat = EbazPlPlatform(mix.m.read, mix.m.write, detector="ad9226", poll_s=0.0)
        engine = engine_on(plat, cfg, sleep=lambda s: None)
        return pl_channel_check.check_sweeps(engine, cfg, SOURCE, 4, 0.0, 1, spans=((4e6, 41),))[0]

    assert row(ChannelScene())["spurs"] == 0
    assert row(ChannelScene([(101.2e6, 60)]))["spurs"] > 0
