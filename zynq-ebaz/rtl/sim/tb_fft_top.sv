// FFT mode through sadiy_top (register map 2.4, rtl-spec.md section 8g), with a result memory of 128 words.
// Vector scenarios fftt0..7 (from the PL model): window, wrapping window, all bins, Hann, point group with an NCO
// step, several frames, saturation, logn limited to 2 and 12, R = 1 and R = 4. Directed: result memory exactly full
// and full in the middle of an entry; abort and soft reset while sampling and at every clock around the start of the
// stored words, never leaving a part of an entry; unlocked on every word; FFT off again gives the channel words of
// before; the video path ignores FFT.
`timescale 1ns / 1ps
module tb_fft_top;
  localparam logic [11:0] CTRL = 12'h008, STATUS = 12'h00C, N_ENTRIES = 12'h010, N_AVG = 12'h014, T_MIN = 12'h020,
    T_STABLE = 12'h024, T_TIMEOUT = 12'h028, T_SETTLE = 12'h02C, DET_CFG = 12'h038, DET_TEST = 12'h03C,
    FIRST_ERR = 12'h044, POINT_COUNT = 12'h048, SWEEP_COUNT = 12'h04C, TABLE_ADDR = 12'h060, TABLE_W0 = 12'h064,
    TABLE_W1 = 12'h068, RESULT_ADDR = 12'h070, RESULT_DATA = 12'h074, CAPS = 12'h078, FEATURES = 12'h07C,
    GEN_CFG = 12'h0A0, GEN_ADDR = 12'h0A4, GEN_DATA = 12'h0A8, IF_NCO = 12'h0B0, IF_NCO_STEP = 12'h0B4,
    IF_CIC = 12'h0B8, DDC = 12'h0E0, DDC_CH_STEP = 12'h0E4, FFT = 12'h0E8, FFT_BINS = 12'h0EC;
  localparam logic [31:0] C_START = 32'h01, C_ABORT = 32'h02, C_SRST = 32'h04, C_OWNER = 32'h10;
  localparam logic [31:0] S_BUSY = 32'h01, S_DONE = 32'h02, S_ERR_LOCK = 32'h04, S_ABORTED = 32'h08,
    S_ERR_TABLE = 32'h40;
  localparam logic [31:0] W1_MEASURE = 32'h400, W1_SKIP_LOCK = 32'h800;
  localparam int RESULTS = 128;
  localparam logic [3:0] ST_SAMPLE = 4'd7, ST_STORE = 4'd8;

  logic clk = 0, resetn = 0;
  always #5 clk = ~clk;

  logic [11:0] awaddr = '0, araddr = '0;
  logic [31:0] wdata = '0, rdata;
  logic awvalid = 0, wvalid = 0, bready = 0, arvalid = 0, rready = 0;
  logic awready, wready, bvalid, arready, rvalid;
  logic ld = 1;

  sadiy_top #(.TABLE_AW(4), .RESULT_AW(7)) dut (
    .clk, .resetn,
    .s_axil_awaddr(awaddr), .s_axil_awvalid(awvalid), .s_axil_awready(awready),
    .s_axil_wdata(wdata), .s_axil_wstrb(4'hF), .s_axil_wvalid(wvalid), .s_axil_wready(wready),
    .s_axil_bresp(), .s_axil_bvalid(bvalid), .s_axil_bready(bready),
    .s_axil_araddr(araddr), .s_axil_arvalid(arvalid), .s_axil_arready(arready),
    .s_axil_rdata(rdata), .s_axil_rresp(), .s_axil_rvalid(rvalid), .s_axil_rready(rready),
    .irq(),
    .emio_adf_clk(1'b0), .emio_adf_dat(1'b0), .emio_adf_le(1'b1),
    .emio_ce_o(1'b0), .emio_ce_t(1'b1), .emio_scl_o(1'b0), .emio_scl_t(1'b1), .emio_sda_o(1'b0), .emio_sda_t(1'b1),
    .emio_scl_i(), .emio_sda_i(),
    .adf4351_clk(), .adf4351_dat(), .adf4351_le(), .adf4351_ld(ld),
    .adf4351_ce_o(), .adf4351_ce_t(), .adf4351_ce_i(1'b1),
    .i2c_scl_o(), .i2c_scl_t(), .i2c_scl_i(1'b1), .i2c_sda_o(), .i2c_sda_t(), .i2c_sda_i(1'b1),
    .det_ext_valid(1'b0), .det_ext_data(16'd0), .det_ext_ovr(1'b0),
    .adc_clk(), .adc_d(12'h800), .adc_otr(1'b0)
  );

  task automatic fail(input string why);
    $display("TB FAIL: %s (time %0t)", why, $time);
    $finish;
  endtask

  task automatic wr(input logic [11:0] a, input logic [31:0] d);
    @(posedge clk); awaddr <= a; wdata <= d; awvalid <= 1; wvalid <= 1; bready <= 1;
    fork
      begin do @(posedge clk); while (!awready); awvalid <= 0; end
      begin do @(posedge clk); while (!wready);  wvalid  <= 0; end
    join
    while (!bvalid) @(posedge clk);
    @(posedge clk); bready <= 0;
  endtask

  task automatic rd(input logic [11:0] a, output logic [31:0] d);
    @(posedge clk); araddr <= a; arvalid <= 1; rready <= 1;
    do @(posedge clk); while (!arready);
    arvalid <= 0;
    while (!rvalid) @(posedge clk);
    d = rdata;
    @(posedge clk); rready <= 0;
  endtask

  task automatic expect_reg(input logic [11:0] a, input logic [31:0] want, input string what);
    logic [31:0] d;
    rd(a, d);
    if (d !== want) fail($sformatf("%s: read %08x, expected %08x", what, d, want));
  endtask

  task automatic expect_status(input logic [31:0] want, input string what);
    logic [31:0] d;
    rd(STATUS, d);
    d &= S_BUSY | S_DONE | S_ERR_LOCK | S_ABORTED | S_ERR_TABLE;
    if (d !== want) fail($sformatf("%s: status %02x, expected %02x", what, d, want));
  endtask

  task automatic wait_idle();
    logic [31:0] d;
    for (int i = 0; i < 400000; i++) begin
      rd(STATUS, d);
      if ((d & (S_BUSY | S_DONE)) === S_DONE) return;
    end
    fail("sweep does not end");
  endtask

  task automatic table_of(input int n, input logic [31:0] w1);
    wr(TABLE_ADDR, 0);
    for (int i = 0; i < n; i++) begin wr(TABLE_W0, 0); wr(TABLE_W1, w1); end
    wr(N_ENTRIES, n);
  endtask

  task automatic sweep();
    wr(CTRL, C_OWNER | C_START); wait_idle();
  endtask

  // ---- the vector scenarios ----
  logic [15:0] pat [0:255];
  logic [31:0] meta [0:13];
  logic [31:0] vout [0:RESULTS-1];
  logic [11:0] flags [0:15];

  task automatic setup(input int k);
    $readmemh($sformatf("vectors/fftt%0d_pattern.hex", k), pat);
    $readmemh($sformatf("vectors/fftt%0d_meta.hex", k), meta);
    $readmemh($sformatf("vectors/fftt%0d_result.hex", k), vout);
    $readmemh($sformatf("vectors/fftt%0d_flags.hex", k), flags);
    wr(GEN_CFG, 0);
    wr(GEN_ADDR, 0);
    for (int i = 0; i < int'(meta[0]); i++) wr(GEN_DATA, {16'd0, pat[i]});
    wr(GEN_CFG, 32'h8000_0000 | 32'h4000_0000 | ((meta[0] - 1) << 16) | 1);
    wr(DET_CFG, 32'h110);                                  // IF path, generator
    wr(IF_CIC, (meta[3] << 24) | (meta[2] << 16) | meta[1]);
    wr(N_AVG, meta[4]);
    wr(IF_NCO, meta[5]);
    wr(IF_NCO_STEP, meta[6]);
    wr(FFT, 32'h1 | (meta[9] << 1) | (meta[8] << 4));
    wr(FFT_BINS, (meta[11] << 16) | meta[10]);
    wr(TABLE_ADDR, 0);
    for (int i = 0; i < int'(meta[7]); i++) begin wr(TABLE_W0, 0); wr(TABLE_W1, {20'd0, flags[i]}); end
    wr(N_ENTRIES, meta[7]);
  endtask

  task automatic expect_vectors(input int first, input int count, input int per, input logic [31:0] flag,
                                input string what);
    wr(RESULT_ADDR, first);
    for (int i = 0; i < count; i++)
      expect_reg(RESULT_DATA, vout[(first + i) % per] | flag, $sformatf("%s: word %0d", what, first + i));
  endtask

  task automatic scenario(input int k);
    string what;
    what = $sformatf("scenario %0d", k);
    setup(k);
    sweep();
    expect_status(S_DONE, what);
    expect_reg(POINT_COUNT, meta[12], what);
    expect_vectors(0, int'(meta[12]), int'(meta[12]), 0, what);
    $display("%s: %0d words", what, meta[12]);
  endtask

  // one clock of CTRL.abort or soft_reset: `delay` clocks after sampling starts (early) or after the first word
  task automatic hit(input int delay, input bit early, input bit by_reset);
    wr(CTRL, C_OWNER | C_START);
    wait (dut.u_seq.state_o == ST_SAMPLE);
    if (!early) wait (dut.det_done == 1'b1);
    repeat (delay) @(posedge clk);
    @(negedge clk);
    if (by_reset) force dut.ctrl_soft_reset = 1'b1; else force dut.ctrl_abort = 1'b1;
    @(negedge clk);
    if (by_reset) release dut.ctrl_soft_reset; else release dut.ctrl_abort;
    repeat (60) @(posedge clk);
  endtask

  logic [31:0] d, per;
  logic [31:0] ch_word [0:2];
  int whole = 0, none = 0, sample_clk;

  initial begin
    repeat (5) @(posedge clk);
    resetn <= 1;
    repeat (5) @(posedge clk);
    wr(CTRL, C_OWNER);
    wr(T_MIN, 1); wr(T_SETTLE, 1); wr(T_STABLE, 1); wr(T_TIMEOUT, 4);
    expect_reg(CAPS, {16'd100, 8'd7, 8'd4}, "CAPS");
    expect_reg(FEATURES, 32'h1D, "FEATURES");
    expect_reg(FFT, 32'h0000_0C80, "FFT after reset: off, logn 8, logn_max 12");

    for (int k = 0; k < 8; k++) scenario(k);

    // result memory: exactly full, then full in the middle of the third entry (50 words each)
    setup(1);                                             // 64 words per entry
    table_of(2, W1_MEASURE | W1_SKIP_LOCK); wr(IF_NCO_STEP, 0);
    sweep();
    expect_status(S_DONE, "exactly full");
    expect_reg(POINT_COUNT, RESULTS, "exactly full");
    expect_vectors(0, RESULTS, 64, 0, "exactly full");
    wr(FFT_BINS, 50 << 16);                               // bins 0 .. 49
    table_of(4, W1_MEASURE | W1_SKIP_LOCK);
    rd(SWEEP_COUNT, d);
    sweep();
    expect_status(S_DONE | S_ERR_TABLE, "result memory full");
    expect_reg(POINT_COUNT, RESULTS, "result memory full");
    expect_reg(SWEEP_COUNT, d, "a refused sweep is not counted");
    wr(RESULT_ADDR, 0);
    for (int i = 0; i < RESULTS; i++) expect_reg(RESULT_DATA, vout[i % 50], $sformatf("full: word %0d", i));

    // abort and soft reset: scenario 2 (20 words per entry), two entries
    setup(2);
    per = 20;
    //   while sampling (loading, computing, reading out): nothing is stored, the next sweep is clean. The delays
    //   spread over the first entry's sampling, measured here (it depends on the FFT's speed)
    wr(CTRL, C_OWNER | C_START);
    wait (dut.u_seq.state_o == ST_SAMPLE);
    sample_clk = 0;
    while (dut.det_done !== 1'b1) begin @(posedge clk); sample_clk++; end
    wait_idle();
    if (sample_clk < 2000) fail($sformatf("sampling of an entry only %0d clocks", sample_clk));
    for (int delay = 5; delay < sample_clk - 5; delay += (sample_clk - 10) / 8) begin
      hit(delay, 1'b1, 1'b0);
      rd(POINT_COUNT, d);
      if (d !== 0 && d !== per) fail($sformatf("early abort %0d: %0d words", delay, d));
      if (d === 0) none++;
      sweep();
      expect_status(S_DONE, "after an early abort");
      expect_reg(POINT_COUNT, 2 * per, "after an early abort");
      expect_vectors(0, 2 * per, per, 0, "after an early abort");
    end
    if (none == 0) fail("no abort hit the sampling");
    none = 0;
    //   around the first stored word: none of the entry's words or all of them
    for (int delay = 0; delay < 6; delay++) begin
      hit(delay, 1'b0, 1'b0);
      expect_status(S_DONE | S_ABORTED, $sformatf("abort %0d", delay));
      rd(POINT_COUNT, d);
      if (d !== 0 && d !== per) fail($sformatf("abort %0d: %0d words, a part of an entry", delay, d));
      if (d === per) begin expect_vectors(0, int'(per), int'(per), 0, "aborted"); whole++; end else none++;
    end
    if (whole == 0) fail($sformatf("abort window not covered: %0d whole, %0d none", whole, none));
    //   far into the words (beyond what a 4-bit word counter would reach)
    hit(17, 1'b0, 1'b0);
    expect_reg(POINT_COUNT, per, "abort at word 17");
    //   soft reset in the middle of the words
    for (int delay = 1; delay < 19; delay += 4) begin
      hit(delay, 1'b0, 1'b1);
      expect_status(0, "soft reset");
      expect_reg(POINT_COUNT, 0, "soft reset");
      sweep();
      expect_status(S_DONE, "after soft reset");
      expect_reg(POINT_COUNT, 2 * per, "after soft reset");
      expect_vectors(0, 2 * per, per, 0, "after soft reset");
    end

    // lock lost for the second entry: all its words are flagged, FIRST_ERR_INDEX is its first word
    table_of(2, W1_MEASURE);
    ld = 1;
    wr(CTRL, C_OWNER | C_START);
    wait (dut.u_seq.state_o == ST_STORE);
    ld = 0;
    wait_idle();
    ld = 1;
    expect_status(S_DONE | S_ERR_LOCK, "unlocked");
    expect_reg(FIRST_ERR, per, "FIRST_ERR_INDEX");
    expect_vectors(0, int'(per), int'(per), 0, "locked entry");
    expect_vectors(int'(per), int'(per), int'(per), 32'h8000_0000, "unlocked entry");

    // FFT off again: the channel words of before it was on
    wr(FFT, 32'h80);
    wr(IF_NCO_STEP, 0);
    wr(N_AVG, 3);
    wr(DDC, 3); wr(DDC_CH_STEP, 32'h0300_0000);
    table_of(1, W1_MEASURE | W1_SKIP_LOCK);
    sweep();
    expect_reg(POINT_COUNT, 3, "channels before FFT");
    wr(RESULT_ADDR, 0);
    for (int c = 0; c < 3; c++) rd(RESULT_DATA, ch_word[c]);
    if (ch_word[0] === ch_word[1] || ch_word[1] === ch_word[2]) fail("channel words do not differ");
    wr(FFT, 32'h41); wr(FFT_BINS, 5 << 16);
    sweep();
    expect_reg(POINT_COUNT, 5, "FFT with DDC.n_ch = 3: one word per bin");
    wr(FFT, 32'h40);
    sweep();
    expect_reg(POINT_COUNT, 3, "channels after FFT");
    wr(RESULT_ADDR, 0);
    for (int c = 0; c < 3; c++) expect_reg(RESULT_DATA, ch_word[c], $sformatf("channel %0d after FFT", c));

    // the video path does not see FFT: one word per entry
    wr(FFT, 32'h41);
    wr(DET_CFG, 32'h001); wr(DET_TEST, 16'h0100);
    table_of(2, W1_MEASURE | W1_SKIP_LOCK);
    sweep();
    expect_status(S_DONE, "video path");
    expect_reg(POINT_COUNT, 2, "video path with FFT.enable");
    wr(RESULT_ADDR, 0);
    expect_reg(RESULT_DATA, 3 * 32'h100, "video word 0");
    expect_reg(RESULT_DATA, 3 * 32'h101, "video word 1");

    $display("TB PASS");
    $finish;
  end

  initial begin #200ms; fail("global timeout"); end
endmodule
