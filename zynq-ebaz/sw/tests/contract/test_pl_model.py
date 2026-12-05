"""PlModel behaviour, one test per behaviour of rtl-spec.md sections 4 to 9."""
import random
import re
from pathlib import Path

import pytest
from sadiy_ebaz.dspref import capture_decode, fft_entry_ref
from sadiy_ebaz.ebaz_pl_model import IDLE, SAMPLE, PlModel
from sadiy_ebaz.ifpath import decode, if_power_ref, inc_for, make_pattern, shift_for
from sadiy_ebaz.platform import TableEntry
from sadiy_ebaz.regmap_toml import OFFSET, REGS

from sadiy.drivers.pe4302 import DEFAULT_WEIGHTS_DB, PE4302, STEP_DB
from sadiy.hal.fake import FakeGpio, PinLog

STEPS = [int(round(w / STEP_DB)) for w in DEFAULT_WEIGHTS_DB]
CTRL = REGS["CTRL"].fields


class Rig:
    """The model with register access by name."""

    def __init__(self, **kw):
        self.m = PlModel(**kw)

    def w(self, reg, value):
        self.m.write(OFFSET[reg], value)

    def r(self, reg):
        return self.m.read(OFFSET[reg])

    def f(self, reg, field):
        return REGS[reg].fields[field].get(self.r(reg))

    def own(self):
        self.w("CTRL", self.r("CTRL") | CTRL["pin_owner"].mask)

    def load(self, entries, base=0):
        self.w("TABLE_ADDR", base)
        for e in entries:
            self.w("TABLE_W0", e.w0())
            self.w("TABLE_W1", e.w1())
        self.w("N_ENTRIES", len(entries) + base)

    def start(self):
        self.w("CTRL", self.r("CTRL") | CTRL["start"].mask)

    def pulse(self, name):
        self.w("CTRL", self.r("CTRL") | CTRL[name].mask)

    def results(self, n=None):
        n = self.f("POINT_COUNT", "count") if n is None else n
        self.w("RESULT_ADDR", 0)
        return [self.r("RESULT_DATA") for _ in range(n)]


def measure(word=0, **kw):
    return TableEntry(word, spi_en=kw.pop("spi_en", True), measure=True, **kw)


def rig_with(entries, src=1, base=0x100, n_avg=4, **kw):
    g = Rig(**kw)
    g.w("DET_CFG", src)
    g.w("DET_TEST", base)
    g.w("N_AVG", n_avg)
    g.own()
    g.load(entries)
    return g


# ---- registers --------------------------------------------------------------------------------------------
def test_reset_values():
    g = Rig()
    for reg in REGS.values():
        if reg.ext or reg.name in ("STATUS", "PIN_STATE", "CAPS"):
            continue
        for f in reg.fields.values():
            if f.access in ("rw", "const"):
                assert g.f(reg.name, f.name) == f.reset, (reg.name, f.name)
    assert g.r("ID") == 0x53410001 and g.r("VERSION") == 0x00020004
    assert g.r("PE4302") == 0x13F
    assert g.r("STATUS") == 0
    assert (g.r("N_AVG"), g.r("SPI_DIV"), g.r("T_ATT_GAP_CYC")) == (1, 5, 100)


def test_const_and_ro_ignore_writes_and_unknown_addresses_read_zero():
    g = Rig()
    g.w("ID", 0)
    g.w("STATUS", 0xFFFFFFFF)
    g.w("POINT_COUNT", 5)
    g.w("CAPS", 0)
    assert g.r("ID") == 0x53410001 and g.r("STATUS") == 0 and g.r("POINT_COUNT") == 0
    g.m.write(0x7FC, 123)
    assert g.m.read(0x7FC) == 0 and g.m.read(0x0F0) == 0


def test_rw_fields_truncate_and_unused_bits_read_zero():
    g = Rig()
    g.w("N_AVG", 0xFFFFFFFF)
    assert g.r("N_AVG") == 0xFFF
    g.w("SPI_DIV", 0x1FF)
    assert g.r("SPI_DIV") == 0xFF
    g.w("PE4302", 0xFFFFFFFF)
    assert g.r("PE4302") == 0x13F
    g.w("DET_CFG", 0xFFFFFFFF)
    assert g.r("DET_CFG") == 0x113
    g.w("T_MIN_US", 0xFFFFFFFF)
    assert g.r("T_MIN_US") == 0xFFFFF


def test_w1p_bits_read_zero_and_ctrl_keeps_rw_bits():
    g = Rig()
    g.w("CTRL", 0xFFFFFFFF & ~(CTRL["start"].mask | CTRL["abort"].mask | CTRL["soft_reset"].mask))
    assert g.r("CTRL") == CTRL["irq_en"].mask | CTRL["pin_owner"].mask | CTRL["stop_on_err"].mask


def test_caps():
    g = Rig(table_aw=5, result_aw=4, clk_hz=125_000_000)
    assert (g.f("CAPS", "table_aw"), g.f("CAPS", "result_aw"), g.f("CAPS", "clk_mhz")) == (5, 4, 125)


# ---- table and results -----------------------------------------------------------------------------------
def test_table_commit_and_auto_increment():
    g = Rig()
    g.w("TABLE_W0", 0xAAAA0001)
    assert g.r("TABLE_ADDR") == 0
    g.w("TABLE_W1", TableEntry(0, 0x15, True, True, True, True).w1())
    assert g.r("TABLE_ADDR") == 1 and g.r("TABLE_W1") == 0
    g.w("TABLE_W0", 0xBBBB0002)
    g.w("TABLE_W1", 1 << 8)
    assert g.r("TABLE_ADDR") == 2 and g.r("TABLE_W0") == 0xBBBB0002
    assert g.m._table[:2] == [(0xAAAA0001, 0xF15), (0xBBBB0002, 0x100)]
    g.w("TABLE_ADDR", 7)
    assert g.r("TABLE_ADDR") == 7


def test_table_w1_ignores_undefined_bits():
    g = Rig()
    g.w("TABLE_W1", 0xFFFFFFFF)
    assert g.m._table[0][1] == 0xFFF                     # 12 bits stored, all defined since map 2.1


def test_table_writes_ignored_while_busy():
    g = rig_with([measure(0x11)], src=2)
    g.start()
    assert g.f("STATUS", "busy")
    g.w("TABLE_ADDR", 5)
    g.w("TABLE_W0", 0x99)
    g.w("TABLE_W1", 0x100)
    assert g.r("TABLE_ADDR") == 1 and g.r("TABLE_W0") == 0x99     # W0 is plain storage; ADDR and W1 are frozen
    assert g.m._table[1] == (0, 0)


def test_result_addr_and_data_auto_increment():
    g = rig_with([measure(1), measure(2), measure(3)])
    g.start()
    g.w("RESULT_ADDR", 1)
    assert g.r("RESULT_DATA") == 4 * (0x100 + 1)
    assert g.r("RESULT_ADDR") == 2
    assert g.r("RESULT_DATA") == 4 * (0x100 + 2)
    assert g.r("RESULT_ADDR") == 3
    g.w("RESULT_DATA", 0xFFFF)                      # read only
    assert g.r("RESULT_ADDR") == 3


# ---- start and refusal ------------------------------------------------------------------------------------
@pytest.mark.parametrize("why", ["empty", "too_big", "not_owner"])
def test_start_refused(why):
    g = Rig(table_aw=3)
    g.w("DET_CFG", 1)
    if why != "not_owner":
        g.own()
    g.w("N_ENTRIES", {"empty": 0, "too_big": 9, "not_owner": 1}[why])
    g.start()
    assert g.f("STATUS", "err_table") and g.f("STATUS", "done") and not g.f("STATUS", "busy")
    assert g.f("POINT_COUNT", "count") == 0 and g.m.spi_words == []
    assert g.f("STATUS", "state") == IDLE


def test_start_clears_status():
    g = rig_with([measure(1)], src=2)
    g.start()
    g.pulse("abort")
    assert g.f("STATUS", "aborted") and g.f("STATUS", "done")
    g.w("DET_CFG", 1)
    g.start()
    assert g.f("STATUS", "done") and not g.f("STATUS", "aborted") and not g.f("STATUS", "err_lock")
    assert g.f("POINT_COUNT", "count") == 1


def test_start_ignored_while_busy():
    g = rig_with([measure(1)], src=2)
    g.start()
    n = len(g.m.spi_words)
    g.start()
    assert g.f("STATUS", "busy") and len(g.m.spi_words) == n


def test_start_in_same_write_as_taking_the_pins_is_refused():
    g = Rig()
    g.load([measure(1)])
    g.w("CTRL", CTRL["pin_owner"].mask | CTRL["start"].mask)
    assert g.f("STATUS", "err_table") and g.f("STATUS", "pin_owner_act") == 1


# ---- sweep execution ---------------------------------------------------------------------------------------
def test_entries_run_in_order_and_noop_does_nothing():
    es = [TableEntry(0x10, spi_en=True), TableEntry(0x99), TableEntry(0x20, spi_en=True),
          measure(0x30)]
    g = rig_with(es)
    g.start()
    assert g.m.spi_words == [0x10, 0x20, 0x30]
    assert g.f("POINT_COUNT", "count") == 1 and g.f("ENTRY_INDEX", "index") == 4
    assert g.f("STATUS", "done") and not g.f("STATUS", "busy")


def test_spi_en_off_sends_nothing_and_measure_off_stores_nothing():
    g = rig_with([TableEntry(0x77, spi_en=False), TableEntry(0x78, spi_en=True)])
    g.start()
    assert g.m.spi_words == [0x78] and g.f("POINT_COUNT", "count") == 0


def test_measure_without_spi_en_still_measures():
    g = rig_with([measure(0x55, spi_en=False)])
    g.start()
    assert g.m.spi_words == [] and len(g.results()) == 1


def test_att_en_make_before_break_trace_active_high():
    g = Rig()
    g.w("DET_CFG", 1)
    g.own()                                     # takes PE4302.manual = 0x3F
    g.m.pe_trace.clear()
    g.load([TableEntry(0, att=0b001100, att_en=True, spi_en=True, measure=True)])
    g.start()
    assert g.m.pe_trace == [0x3F, 0b001100]
    g.load([TableEntry(0, att=0b110000, att_en=True)])
    g.start()
    assert g.m.pe_trace[2:] == [0b111100, 0b110000]


def test_att_en_make_before_break_trace_active_low():
    g = Rig()
    g.w("PE4302", 0b001111 | 0)                 # active_high = 0, manual = 0x0F
    g.own()
    g.m.pe_trace.clear()
    g.load([TableEntry(0, att=0b111010, att_en=True)])
    g.start()
    assert g.m.pe_trace == [0b001010, 0b111010]


def test_att_en_without_change_still_traces():
    g = Rig()
    g.own()
    g.m.pe_trace.clear()
    g.load([TableEntry(0, att=0x3F, att_en=True)])
    g.start()
    assert g.m.pe_trace == [0x3F]                             # one byte: nothing to make before
    assert g.m.att_bytes[-1] == (0xFF,)


def test_att_applied_before_the_spi_word():
    g = Rig()
    g.own()
    order = []
    orig = g.m._change_pe
    g.m._change_pe = lambda new: (order.append("att"), orig(new))
    g.m.lock_model = lambda i, w: order.append("lock") or True
    g.load([TableEntry(0xAB, att=1, att_en=True, spi_en=True, measure=True)])
    g.w("DET_CFG", 1)
    g.start()
    assert order == ["att", "lock"] and g.m.spi_words == [0xAB]


def test_skip_lock_does_not_ask_the_lock_model():
    g = rig_with([measure(1, skip_lock=True), measure(2)])
    calls = []
    g.m.lock_model = lambda i, w: calls.append((i, w)) or True
    g.start()
    assert calls == [(1, 2)]


def test_lock_model_gets_index_and_last_spi_word():
    g = rig_with([TableEntry(0x11, spi_en=True), measure(0x22), measure(0x33)])
    calls = []
    g.m.lock_model = lambda i, w: calls.append((i, w)) or True
    g.start()
    assert calls == [(0, 0x22), (1, 0x33)]


def test_lock_timeout_flags_point_and_continues():
    g = rig_with([measure(i) for i in range(1, 6)])
    g.m.lock_model = lambda i, w: i not in (1, 3)
    g.start()
    res = g.results()
    assert len(res) == 5
    assert [bool(x >> 31) for x in res] == [False, True, False, True, False]
    assert res[1] & 0x7FFFFFFF == 4 * (0x100 + 1)                   # the sum was still taken
    assert g.f("STATUS", "err_lock") and g.f("FIRST_ERR_INDEX", "index") == 1
    assert g.f("STATUS", "done") and g.f("SWEEP_COUNT", "count") == 1


def test_lock_timeout_with_stop_on_err_ends_without_result():
    g = rig_with([measure(i) for i in range(1, 6)])
    g.w("CTRL", g.r("CTRL") | CTRL["stop_on_err"].mask)
    g.m.lock_model = lambda i, w: i != 2
    g.start()
    assert g.f("STATUS", "done") and g.f("STATUS", "err_lock") and not g.f("STATUS", "busy")
    assert g.f("POINT_COUNT", "count") == 2 and g.f("FIRST_ERR_INDEX", "index") == 2
    assert g.m.spi_words == [1, 2, 3]
    assert g.f("SWEEP_COUNT", "count") == 0 and not g.f("STATUS", "aborted")
    assert g.f("ENTRY_INDEX", "index") == 2


def test_first_err_index_is_the_first():
    g = rig_with([measure(i) for i in range(4)])
    g.m.lock_model = lambda i, w: i not in (2, 3)
    g.start()
    assert g.f("FIRST_ERR_INDEX", "index") == 2


def test_n_avg_zero_is_one():
    g = rig_with([measure(1)], n_avg=0)
    g.start()
    assert g.results() == [0x100]


def test_n_avg_max_fits_28_bits():
    g = rig_with([measure(1)], n_avg=4095, base=0xFFFF)
    g.start()
    assert g.results() == [4095 * 0xFFFF]


def test_result_memory_overflow_is_err_table():
    g = rig_with([measure(i) for i in range(5)], result_aw=2)
    g.start()
    assert g.f("STATUS", "err_table") and g.f("STATUS", "done") and not g.f("STATUS", "busy")
    assert g.f("POINT_COUNT", "count") == 4 and g.f("SWEEP_COUNT", "count") == 0
    assert g.m.spi_words == [0, 1, 2, 3, 4]


def test_src1_test_generator_formula():
    g = rig_with([measure(i) for i in range(300)], base=0xFF80, n_avg=3, table_aw=9, result_aw=9)
    g.start()
    res = g.results(300)
    assert res[0] == 3 * 0xFF80
    assert res[0x7F] == 3 * 0xFFFF
    assert res[0x80] == 3 * 0 and res[0xFF] == 3 * ((0xFF80 + 0xFF) & 0xFFFF)
    assert res[0x100] == res[0] and res[299] == 3 * ((0xFF80 + (299 & 0xFF)) & 0xFFFF)


def test_src2_external_stream():
    g = rig_with([measure(1), measure(2)], src=2, n_avg=3)
    calls = []
    g.m.ext_samples = lambda idx: calls.append(idx) or 100 + idx
    g.start()
    assert g.results() == [300, 303] and calls == [0, 0, 0, 1, 1, 1]


def test_src2_without_stream_waits_forever():
    g = rig_with([measure(1)], src=2)
    g.start()
    assert g.f("STATUS", "busy") and g.f("STATUS", "wait_sample")


def test_src0_pauses_until_n_avg_pushes():
    g = rig_with([measure(1), measure(2)], src=0, n_avg=3)
    g.start()
    assert g.f("STATUS", "busy") and g.f("STATUS", "wait_sample") and g.f("STATUS", "state") == SAMPLE
    assert g.m.spi_words == [1]
    g.w("DET_PUSH", 10)
    g.w("DET_PUSH", 20)
    assert g.f("STATUS", "busy") and g.f("POINT_COUNT", "count") == 0
    g.w("DET_PUSH", 0x1_0030)                       # 16 bit sample
    assert g.f("POINT_COUNT", "count") == 1 and g.f("STATUS", "busy")
    assert g.m.spi_words == [1, 2] and g.f("STATUS", "wait_sample")
    for v in (1, 2, 3):
        g.w("DET_PUSH", v)
    assert g.f("STATUS", "done") and not g.f("STATUS", "busy") and not g.f("STATUS", "wait_sample")
    assert g.results() == [10 + 20 + 0x30, 6]
    assert g.r("DET_PUSH") == 0


def test_det_push_outside_sample_is_dropped():
    g = rig_with([measure(1)], src=0, n_avg=1)
    g.w("DET_PUSH", 77)                             # idle
    g.start()
    assert g.f("STATUS", "busy") and g.f("POINT_COUNT", "count") == 0
    g.w("DET_PUSH", 5)
    g.w("DET_PUSH", 99)                             # done: dropped
    assert g.results() == [5]
    g2 = rig_with([measure(1)], src=1)
    g2.start()
    g2.w("DET_PUSH", 99)
    assert g2.results() == [4 * 0x100]


def test_src3_pauses_forever_and_abort_ends_it():
    g = rig_with([measure(1), measure(2)], src=2)
    g.start()
    for _ in range(5):
        g.w("DET_PUSH", 1)
    assert g.f("STATUS", "busy") and g.f("STATUS", "wait_sample")
    g.pulse("abort")
    assert g.f("STATUS", "done") and g.f("STATUS", "aborted") and not g.f("STATUS", "busy")
    assert g.f("POINT_COUNT", "count") == 0 and g.m.spi_words == [1]
    assert g.f("SWEEP_COUNT", "count") == 0 and g.f("ENTRY_INDEX", "index") == 0
    assert not g.f("STATUS", "wait_sample")


def test_abort_keeps_finished_points_and_drops_the_unfinished_one():
    g = rig_with([measure(1), measure(2)], src=0, n_avg=2)
    g.start()
    g.w("DET_PUSH", 4)
    g.w("DET_PUSH", 6)
    g.w("DET_PUSH", 9)                              # one of two samples of point 1
    g.pulse("abort")
    assert g.results() == [10] and g.f("STATUS", "aborted")
    g.w("DET_CFG", 1)
    g.start()                                       # a new sweep works and clears aborted
    assert not g.f("STATUS", "aborted") and len(g.results()) == 2


def test_abort_when_idle_does_nothing():
    g = Rig()
    g.pulse("abort")
    assert g.r("STATUS") == 0


def test_soft_reset_clears_sequencer_keeps_config_and_memory():
    g = rig_with([measure(1), measure(2)], src=0, n_avg=3)
    g.w("SPI_DIV", 9)
    g.start()
    g.w("DET_PUSH", 1)
    g.pulse("soft_reset")
    assert g.r("STATUS") == 0x80                    # only pin_owner_act (owner stays requested)
    assert g.f("POINT_COUNT", "count") == 0 and g.f("ENTRY_INDEX", "index") == 0
    assert g.f("SPI_DIV", "div") == 9 and g.f("N_AVG", "n") == 3 and g.f("N_ENTRIES", "n") == 2
    assert g.m._table[1][0] == 2
    g.w("DET_PUSH", 1)                              # dropped, idle
    assert g.f("POINT_COUNT", "count") == 0
    g.w("DET_CFG", 1)
    g.start()
    assert g.f("POINT_COUNT", "count") == 2


def test_soft_reset_clears_done_and_flags():
    g = rig_with([measure(1)])
    g.m.lock_model = lambda i, w: False
    g.start()
    assert g.f("STATUS", "err_lock") and g.f("STATUS", "done")
    g.pulse("soft_reset")
    assert g.f("STATUS", "err_lock") == 0 and g.f("STATUS", "done") == 0


def test_results_are_only_cleared_by_overwriting():
    g = rig_with([measure(1)])
    g.start()
    first = g.results()
    g.pulse("soft_reset")
    assert g.results(1) == first


def test_irq_is_irq_en_and_done_and_irq_ack_clears():
    g = rig_with([measure(1)])
    assert not g.m.irq
    g.start()
    assert g.f("STATUS", "done") and not g.m.irq               # irq_en off
    g.w("CTRL", g.r("CTRL") | CTRL["irq_en"].mask)
    assert g.m.irq
    g.pulse("irq_ack")
    assert not g.m.irq and not g.f("STATUS", "done") and g.f("CTRL", "irq_en") == 1


def test_counters():
    g = rig_with([measure(1), measure(2)])
    g.start()
    g.start()
    assert (g.f("SWEEP_COUNT", "count"), g.f("POINT_COUNT", "count"), g.f("ENTRY_INDEX", "index")) == (2, 2, 2)
    g.w("DET_CFG", 2)
    g.start()
    g.pulse("abort")
    assert g.f("SWEEP_COUNT", "count") == 2


def test_sweep_count_wraps():
    g = rig_with([measure(1)])
    g.m._sweep_count = 0xFFFFFFFF
    g.start()
    assert g.r("SWEEP_COUNT") == 0


def test_the_model_only_emits_words_of_the_table():
    rnd = random.Random(7)
    g = Rig(table_aw=8, result_aw=8)
    g.w("DET_CFG", 1)
    g.own()
    entries = [TableEntry(rnd.getrandbits(32), rnd.getrandbits(6), rnd.random() < .7, rnd.random() < .3,
                          rnd.random() < .5, rnd.random() < .5) for _ in range(200)]
    g.load(entries)
    g.m.lock_model = lambda i, w: rnd.random() < .8
    g.start()
    words = {e.word for e in entries if e.spi_en}
    assert g.m.spi_words == [e.word for e in entries if e.spi_en]
    assert set(g.m.spi_words) <= words
    assert g.f("POINT_COUNT", "count") == sum(e.measure for e in entries)


# ---- pins ---------------------------------------------------------------------------------------------------
def test_pin_owner_act_follows_request_only_while_idle():
    g = rig_with([measure(1)], src=2)
    assert g.f("STATUS", "pin_owner_act") == 1
    g.start()
    g.w("CTRL", g.r("CTRL") & ~CTRL["pin_owner"].mask)         # request the PS while busy
    assert g.f("STATUS", "pin_owner_act") == 1
    g.pulse("abort")
    assert g.f("STATUS", "pin_owner_act") == 0
    g.w("CTRL", CTRL["pin_owner"].mask)
    assert g.f("STATUS", "pin_owner_act") == 1


def test_taking_ownership_sends_manual_as_one_byte():
    g = Rig()
    g.w("PE4302", 0x15 | 1 << 8)                              # PS owner: no engine action
    assert g.m.pe_trace == [] and g.m.att_bytes == []
    g.own()
    assert g.m.pe_trace == [0x15]
    assert g.m.att_bytes == [(0b1010_1101,)]                  # V1 V3 V5 -> P0 P2 P5, P3 and P7 high
    assert g.f("ATT_STAT", "levels") == 0x15 and g.f("ATT_STAT", "byte") == 0b1010_1101
    assert g.f("ATT_STAT", "count") == 1 and g.f("PIN_STATE", "i2c_pl") == 1


def test_manual_change_while_idle_and_owner_is_make_before_break():
    g = Rig()
    g.own()
    g.m.pe_trace.clear()
    g.w("PE4302", 0b000011 | 1 << 8)
    assert g.m.pe_trace == [0x3F, 0b000011]
    g.w("PE4302", 0b001100 | 1 << 8)
    assert g.m.pe_trace[2:] == [0b001111, 0b001100]
    g.w("PE4302", 0b001100 | 1 << 8)                          # no change: nothing
    assert len(g.m.pe_trace) == 4


def test_manual_change_active_low_uses_and():
    g = Rig()
    g.own()
    g.w("PE4302", 0b000011)                                   # active_high = 0
    g.m.pe_trace.clear()
    g.w("PE4302", 0b001100)
    assert g.m.pe_trace == [0b000000, 0b001100]


def test_manual_write_without_ownership_or_while_busy_does_not_touch_pins():
    g = Rig()
    g.w("PE4302", 0x01 | 1 << 8)
    assert g.m.pe_trace == []
    g2 = rig_with([measure(1)], src=2)
    g2.start()
    before = list(g2.m.pe_trace)
    g2.w("PE4302", 0x02 | 1 << 8)
    assert g2.m.pe_trace == before and g2.f("ATT_STAT", "levels") == 0x3F


def test_engine_value_resets_to_all_stages_in():
    g = Rig()
    g.w("PE4302", 0x01 | 1 << 8)
    g.own()
    g.w("PE4302", 0x3F | 1 << 8)
    assert g.f("ATT_STAT", "levels") == 0x3F
    assert Rig().m._pe_engine == 0x3F and Rig().f("ATT_STAT", "byte") == 0xFF


def test_pin_state_and_the_i2c_bus_follow_the_owner():
    g = Rig()
    assert g.f("PIN_STATE", "i2c_pl") == 0
    g.m.ld_now = True
    assert g.f("PIN_STATE", "ld") == 1 and g.f("STATUS", "ld_now") == 1
    assert (g.f("PIN_STATE", "le"), g.f("PIN_STATE", "clk")) == (1, 0)
    g.own()
    assert g.f("PIN_STATE", "i2c_pl") == 1
    g.w("CTRL", 0)
    assert g.f("PIN_STATE", "i2c_pl") == 0


def test_pcf8574_port_mapping_and_fixed_bits():
    g = Rig()
    g.own()
    g.m.att_bytes.clear()
    for v in range(6):                                        # V1..V6 -> P0, P1, P2, P4, P5, P6
        g.w("PE4302", 1 << 8 | 0x3F)
        g.w("PE4302", 1 << 8 | 1 << v)
    finals = [t[-1] for t in g.m.att_bytes if t[-1] != 0xFF]
    assert finals == [0x88 | p for p in (0x01, 0x02, 0x04, 0x10, 0x20, 0x40)]
    g.w("ATT_I2C", 0x27)                                      # P3 (backlight) and P7 low
    g.w("PE4302", 1 << 8 | 0x3F)
    assert g.m.att_bytes[-1] == (0x77,)


def test_pcf8574_decrease_is_one_transaction_with_make_and_final():
    g = Rig()
    g.own()
    g.m.att_bytes.clear()
    g.w("PE4302", 1 << 8 | 0b001001)                          # 0x3F -> 0x09: make 0x3F, then 0x09
    assert g.m.att_bytes == [(0xFF, 0b1001_1001)]
    g.w("PE4302", 1 << 8 | 0b001011)                          # only switched in: one byte
    assert g.m.att_bytes[-1] == (0b1001_1011,)


def test_pcf8574_missing_sets_err_nack_until_start():
    g = Rig()
    g.m.pcf_address = None
    g.own()
    assert g.f("ATT_STAT", "err_nack") == 1 and g.m.att_bytes == []
    assert g.f("ATT_STAT", "levels") == 0x3F                  # the engine's state follows anyway (as the RTL)
    g.m.pcf_address = 0x27
    g.w("DET_CFG", 1)                                         # test generator: the sweep ends by itself
    g.load([TableEntry(0, measure=True, skip_lock=True)])
    g.start()
    assert g.f("ATT_STAT", "err_nack") == 0
    g.w("ATT_I2C", 0x326)                                     # wrong address
    g.w("PE4302", 1 << 8 | 0x01)
    assert g.f("ATT_STAT", "err_nack") == 1


@pytest.mark.parametrize("active_high", [True, False])
def test_mbb_trace_equals_the_pe4302_driver_for_all_transitions(active_high):
    log = PinLog()
    lines = [FakeGpio(f"V{i + 1}", log) for i in range(6)]
    dev = PE4302(lines, DEFAULT_WEIGHTS_DB, active_high)
    ah = 1 << 8 if active_high else 0

    def code_of(levels):
        on = levels if active_high else ~levels & 0x3F
        return sum(s for i, s in enumerate(STEPS) if on >> i & 1)

    g = Rig()
    g.w("PE4302", ah | 0x3F)
    g.own()
    for old in range(64):
        for new in range(64):
            dev.set_attenuation(code_of(old) * STEP_DB)
            g.w("PE4302", ah | old)                           # settle the engine at `old`
            if g.m._pe_engine != old:
                pytest.fail("engine not at old")
            log.events.clear()
            dev.set_attenuation(code_of(new) * STEP_DB)
            state, make, seen_off = old, None, False
            for name, level in log.events:
                bit = 1 << (int(name[1:]) - 1)
                if (level == 1) != active_high and not seen_off:
                    make, seen_off = state, True
                state = state & ~bit | (bit if level else 0)
            make = state if make is None else make
            g.m.pe_trace.clear()
            g.w("PE4302", ah | new)
            expect = [] if new == old else [make, new] if make != new else [new]
            assert g.m.pe_trace == expect, (old, new)


# ---- point groups, register map 2.1 ---------------------------------------------------------------------------
def test_features_announce_point_groups():
    assert Rig().f("FEATURES", "point_group") == 1


def test_no_wait_entry_does_not_ask_the_lock_model_and_is_not_flagged():
    entries = [measure(1), TableEntry(0, measure=True, no_wait=True), TableEntry(0, measure=True, no_wait=True)]
    g = rig_with(entries)
    calls = []
    g.m.lock_model = lambda i, w: calls.append(i) and False
    g.start()
    assert calls == [0]
    assert [w >> 31 for w in g.results()] == [1, 0, 0]        # software copies the flag to the rest of the group


@pytest.mark.parametrize("kw", [dict(spi_en=True), dict(att_en=True)])
def test_no_wait_is_ignored_with_an_spi_word_or_attenuator_change(kw):
    g = rig_with([TableEntry(7, measure=True, no_wait=True, **kw)])
    calls = []
    g.m.lock_model = lambda i, w: calls.append(i) or True
    g.start()
    assert calls == [0]


def test_nco_restart_with_a_negative_step():
    r, skip, n_avg, shift = 8, 4, 4, shift_for(8)
    pattern = make_pattern(256, ((40, 20000.0), (23, 6000.0)))
    base, step = inc_for(44 / 256, 1.0), inc_for(-6 / 256, 1.0)
    g = Rig()
    g.w("GEN_ADDR", 0)
    for v in pattern:
        g.w("GEN_DATA", v & 0xFFFF)
    g.w("GEN_CFG", REGS["GEN_CFG"].fields["enable"].put(1) | REGS["GEN_CFG"].fields["len_m1"].put(len(pattern) - 1))
    g.w("DET_CFG", REGS["DET_CFG"].fields["mode"].put(1) | REGS["DET_CFG"].fields["stream"].put(1))
    g.w("IF_NCO", base)
    g.w("IF_NCO_STEP", step)
    cic = REGS["IF_CIC"].fields
    g.w("IF_CIC", cic["r"].put(r) | cic["shift"].put(shift) | cic["skip"].put(skip))
    g.own()
    first = TableEntry(0, measure=True, skip_lock=True, nco_restart=True)
    rest = TableEntry(0, measure=True, no_wait=True)
    g.load([first, rest, rest] * 2)
    g.w("N_AVG", n_avg)
    g.start()
    want = [if_power_ref(pattern, (base + k * step) & 0xFFFF_FFFF, r, shift, skip, n_avg)[0] for k in range(3)]
    assert len(set(want)) == 3
    assert [w & 0x0FFF_FFFF for w in g.results()] == want * 2


# ---- down-converter channels, register map 2.3 ----------------------------------------------------------------
def channel_rig(n_ch, entries, result_aw=13, ddc_k=4):
    g = Rig(result_aw=result_aw, ddc_k=ddc_k)
    pattern = make_pattern(256, ((40, 20000.0), (23, 6000.0)))
    g.w("GEN_ADDR", 0)
    for v in pattern:
        g.w("GEN_DATA", v & 0xFFFF)
    g.w("GEN_CFG", REGS["GEN_CFG"].fields["enable"].put(1) | REGS["GEN_CFG"].fields["len_m1"].put(len(pattern) - 1))
    g.w("DET_CFG", REGS["DET_CFG"].fields["mode"].put(1) | REGS["DET_CFG"].fields["stream"].put(1))
    cic = REGS["IF_CIC"].fields
    g.w("IF_CIC", cic["r"].put(8) | cic["shift"].put(shift_for(8)) | cic["skip"].put(4))
    g.w("IF_NCO", inc_for(40 / 256, 1.0))
    g.w("DDC", n_ch)
    g.w("DDC_CH_STEP", inc_for(-9 / 256, 1.0))
    g.w("N_AVG", 4)
    g.own()
    g.load(entries)
    want = [if_power_ref(pattern, inc_for((40 - 9 * c) / 256, 1.0), 8, shift_for(8), 4, 4)[0] for c in range(4)]
    assert len(set(want)) == 4
    return g, want


def test_channels_are_announced_with_their_number():
    g = Rig(ddc_k=2)
    assert g.f("FEATURES", "channels") == 1 and g.f("DDC", "k") == 2 and g.f("DDC", "n_ch") == 1


@pytest.mark.parametrize("asked, running", [(0, 1), (1, 1), (3, 3), (4, 4), (9, 4)])
def test_one_result_word_per_running_channel(asked, running):
    entry = TableEntry(0, measure=True, skip_lock=True)
    g, want = channel_rig(asked, [entry, entry])
    g.start()
    assert g.f("POINT_COUNT", "count") == 2 * running
    assert [w & 0x0FFF_FFFF for w in g.results()] == want[:running] * 2


def test_every_word_of_an_unlocked_entry_is_flagged():
    g, _ = channel_rig(3, [TableEntry(1, spi_en=True, measure=True)] * 2)
    g.m.lock_model = lambda index, word: index == 0           # result index of the entry's first word
    g.start()
    assert [w >> 31 for w in g.results()] == [0, 0, 0, 1, 1, 1]
    assert g.f("FIRST_ERR_INDEX", "index") == 3


def test_result_memory_full_in_the_middle_of_an_entry():
    g, want = channel_rig(3, [TableEntry(0, measure=True, skip_lock=True)] * 4, result_aw=3)
    g.start()
    assert g.f("STATUS", "err_table") == 1 and g.f("POINT_COUNT", "count") == 8
    assert [w & 0x0FFF_FFFF for w in g.results()] == (want[:3] * 3)[:8]


# ---- capture buffer (register map 2.2) --------------------------------------------------------------------
CAP = REGS["CAP_CTRL"].fields
ARM, CLEAR = CAP["arm"].put(1), CAP["clear"].put(1)


def cap_read(g, first, n):
    g.w("CAP_ADDR", first)
    return [g.r("CAP_DATA") for _ in range(n)]


def front_end_ramp(g):
    cfg = REGS["FE_CFG"].fields
    g.w("FE_CFG", cfg["enable"].put(1) | cfg["src"].put(1) | cfg["div"].put(2) | cfg["phase"].put(1))


def test_default_depths_are_those_of_the_engine():
    top = (Path(__file__).resolve().parents[3] / "rtl" / "src" / "sadiy_top.sv").read_text()
    param = {m[1]: int(m[2]) for m in re.finditer(r"parameter int (\w+_AW)\s*=\s*(\d+)", top)}
    g = Rig()
    assert (g.f("CAPS", "table_aw"), g.f("CAPS", "result_aw")) == (param["TABLE_AW"], param["RESULT_AW"]) == (13, 14)
    assert g.f("CAP_STAT", "depth_aw") == param["CAPTURE_AW"] == 14
    assert g.f("FEATURES", "capture") == 1 and g.f("FEATURES", "point_group") == 1


def test_capture_of_the_front_end_ramp():
    g = Rig()
    front_end_ramp(g)
    g.w("CAP_CTRL", ARM | CAP["len"].put(5000))
    assert (g.f("CAP_STAT", "done"), g.f("CAP_STAT", "busy"), g.f("CAP_STAT", "count")) == (1, 0, 5000)
    assert g.f("CAP_STAT", "ovr_seen") == 1                       # code 4095 is in the first 4096
    words = cap_read(g, 0, 5000)
    assert g.r("CAP_ADDR") == 5000
    for k, w in enumerate(words):
        sample, ovr = REGS["CAP_DATA"].fields["sample"].get(w), REGS["CAP_DATA"].fields["ovr"].get(w)
        assert sample == (k & 0xFFF) ^ 0x800 and ovr == int(sample == 0x7FF)


def test_capture_of_the_generator_pattern_repeats_it():
    g = Rig()
    pattern = [-32768, -16, 0, 16, 0x1230, 32752, 15, -1]
    g.w("GEN_ADDR", 0)
    for v in pattern:
        g.w("GEN_DATA", v & 0xFFFF)
    g.w("GEN_CFG", REGS["GEN_CFG"].fields["enable"].put(1) | REGS["GEN_CFG"].fields["len_m1"].put(len(pattern) - 1))
    g.w("DET_CFG", REGS["DET_CFG"].fields["stream"].put(1))
    g.w("CAP_CTRL", ARM | CAP["len"].put(20))
    samples, ovr = capture_decode(cap_read(g, 0, 20))
    assert samples == [(pattern[k % 8] >> 4) << 4 for k in range(20)] and not any(ovr)
    assert g.f("CAP_STAT", "ovr_seen") == 0


def test_capture_waits_for_a_stream_and_clear_gives_up():
    g = Rig()
    g.w("CAP_CTRL", ARM | CAP["len"].put(8))
    assert (g.f("CAP_STAT", "busy"), g.f("CAP_STAT", "done"), g.f("CAP_STAT", "count")) == (1, 0, 0)
    g.w("CAP_CTRL", CLEAR)
    assert g.r("CAP_STAT") == REGS["CAP_STAT"].fields["depth_aw"].put(14)
    g.w("CAP_CTRL", ARM | CAP["len"].put(8))
    front_end_ramp(g)                                             # the samples start to come
    assert (g.f("CAP_STAT", "done"), g.f("CAP_STAT", "count")) == (1, 8)
    g.w("CAP_CTRL", ARM | CLEAR | CAP["len"].put(8))              # clear wins
    assert (g.f("CAP_STAT", "busy"), g.f("CAP_STAT", "done")) == (0, 0)


@pytest.mark.parametrize("length, count", [(0, 64), (63, 63), (64, 64), (65, 64)])
def test_capture_length_is_limited_to_the_buffer(length, count):
    g = Rig(capture_aw=6)
    front_end_ramp(g)
    g.w("CAP_CTRL", ARM | CAP["len"].put(length))
    assert (g.f("CAP_STAT", "count"), g.f("CAP_STAT", "done"), g.f("CAP_STAT", "depth_aw")) == (count, 1, 6)


def test_soft_reset_clears_the_capture_state_not_the_memory():
    g = Rig()
    front_end_ramp(g)
    g.w("CAP_CTRL", ARM | CAP["len"].put(10))
    before = cap_read(g, 0, 10)
    g.pulse("soft_reset")
    assert (g.f("CAP_STAT", "done"), g.f("CAP_STAT", "count"), g.f("CAP_STAT", "ovr_seen")) == (0, 0, 0)
    assert cap_read(g, 0, 10) == before


# ---- FFT mode, register map 2.4 -------------------------------------------------------------------------------
def fft_rig(entries, logn=6, n_bins=8, first=None, frames=1, hann=False, **kw):
    """The channel rig with FFT mode on: NCO at bin 40/256 of the pattern, a tone 4 FFT bins above it (the filter
    output rate is fs / 8, so FFT bin k is (k / n) / 8 cycles per sample)."""
    g, _ = channel_rig(4, entries, **kw)
    pattern = make_pattern(256, ((40 + 256 * 4 / (8 << logn), 20000.0),))
    g.w("GEN_ADDR", 0)
    for v in pattern:
        g.w("GEN_DATA", v & 0xFFFF)
    first = ((1 << logn) - n_bins // 2) % (1 << logn) if first is None else first
    f = REGS["FFT"].fields
    g.w("FFT", f["enable"].put(1) | f["hann"].put(int(hann)) | f["logn"].put(logn))
    b = REGS["FFT_BINS"].fields
    g.w("FFT_BINS", b["first"].put(first) | b["n"].put(n_bins))
    g.w("N_AVG", frames)
    want = fft_entry_ref(pattern, inc_for(40 / 256, 1.0), 8, shift_for(8), 4, logn, hann, first, n_bins, frames)[0]
    return g, want


def test_fft_is_announced_off_after_reset():
    g = Rig()
    assert g.f("FEATURES", "fft") == 1 and g.f("FFT", "logn_max") == 12
    assert g.f("FFT", "enable") == 0 and g.f("FFT", "logn") == 8


def test_one_result_word_per_bin_and_entry():
    g, want = fft_rig([TableEntry(0, measure=True, skip_lock=True)] * 3, logn=6, n_bins=12, frames=2)
    g.start()
    assert g.f("POINT_COUNT", "count") == 36 and len(want) == 12
    assert [w & 0x0FFF_FFFF for w in g.results()] == want * 3
    power = [decode(w)[0] for w in want]
    assert power.index(max(power)) == 6 + 4                      # ascending frequency, tone 4 bins above the NCO


def test_bin_count_0_gives_the_whole_frame_and_logn_is_limited():
    g, _ = fft_rig([TableEntry(0, measure=True, skip_lock=True)], logn=1, n_bins=0, first=0)
    g.start()
    assert g.f("POINT_COUNT", "count") == 4                      # logn below 2 acts as 2


def test_fft_off_gives_the_channel_words_again():
    entry = TableEntry(0, measure=True, skip_lock=True)
    plain, _ = channel_rig(3, [entry])
    plain.start()
    g, _ = channel_rig(3, [entry])
    g.w("FFT", REGS["FFT"].fields["enable"].put(1) | REGS["FFT"].fields["logn"].put(4))
    g.w("FFT", REGS["FFT"].fields["logn"].put(4))
    g.start()
    assert g.results() == plain.results()


def test_unlocked_flag_and_full_result_memory_with_bins():
    g, want = fft_rig([TableEntry(1, spi_en=True, measure=True)] * 2, logn=4, n_bins=3, result_aw=2)
    g.m.lock_model = lambda index, word: False
    g.start()
    got = g.results()
    assert len(got) == 4 and [w >> 31 for w in got] == [1, 1, 1, 1]
    assert [w & 0x0FFF_FFFF for w in got] == want + want[:1]
    assert g.f("STATUS", "err_table") == 1 and g.f("STATUS", "done") == 1
