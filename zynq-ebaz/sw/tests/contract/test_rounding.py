"""The down-converter must not add a DC offset to I and Q (register map 2.5). Rounding down at the mixer product and at
the output shift did, and the swept floor then stopped at about -61 dBm at the ADC input however low the noise was."""
import random

import pytest
from sadiy_ebaz import ifpath

FS_HZ = 50e6


def exact_outputs(pattern, nco_inc, r, shift, n):
    """The same filter without any reduction of the word length: (I, Q) as floats in output steps."""
    i = [0, 0, 0]
    q = [0, 0, 0]
    di = [0, 0, 0]
    dq = [0, 0, 0]
    ph, out = 0, []
    for k in range(1, n * r + 1):
        x = pattern[(k - 1) % len(pattern)]
        a = (ph >> (32 - ifpath.ROM_BITS)) & (ifpath.ROM_SIZE - 1)
        ph = (ph + nco_inc) & 0xFFFF_FFFF
        i = [i[0] + x * ifpath._ROM[(a + ifpath.ROM_SIZE // 4) & (ifpath.ROM_SIZE - 1)], i[1] + i[0], i[2] + i[1]]
        q = [q[0] + x * ifpath._ROM[a], q[1] + q[0], q[2] + q[1]]
        if k % r:
            continue
        y = []
        for v, d in ((i[2], di), (q[2], dq)):
            for j in range(3):
                v, d[j] = v - d[j], v
            y.append(v / 2 ** (15 + shift))
        out.append(tuple(y))
    return out


@pytest.mark.parametrize("r, shift", [(4, 4), (64, 16), (1000, 28)])
def test_low_noise_has_no_offset(r, shift):
    # AD9226 at about 1 count rms, idling 7.3 counts above mid scale
    rng = random.Random(1)
    n = max(200, 40000 // r)
    pattern = [(round(2048 + 7.3 + rng.gauss(0.0, 1.0)) - 2048) << 4 for _ in range((n + 1) * r)]
    inc = ifpath.inc_for(10.7e6, FS_HZ)
    outputs = ifpath.iq_outputs(pattern, inc, r, shift)
    got = [next(outputs) for _ in range(n)]
    want = exact_outputs(pattern, inc, r, shift, n)
    for part in (0, 1):
        errors = [g[part] - w[part] for g, w in zip(got, want)][4:]         # after the filter has filled
        assert abs(sum(errors) / len(errors)) < 0.1                         # rounding down: about 0.5 (1 + gain)
        assert max(abs(e) for e in errors) <= 0.5 * (1 + r ** 3 / 2 ** shift)     # half a step at each place
