"""Constants of the IF path that the swept mode (`offload_sweep`) and the FFT mode (`fft_plan`) share."""

GRID_TOL_HZ = 1.0                # how exactly the points of a group have to be evenly spaced
FULL_SCALE_STREAM = 32768        # peak of a full-scale tone in stream units ((code - 2048) << 4)
MIN_LEVEL_DBM = -150.0           # what a point with a power sum of zero reads
CIC3_WIDTH = 0.523               # full 3 dB width of the 3-stage CIC is this times fs / R
AUTO_R_MAX = 1000                # 26 kHz at 50 MS/s: narrower, and the LO's frequency error (reference, FRAC
                                 # rounding) can put the signal outside the filter; also 160 us per point at N_AVG 4
