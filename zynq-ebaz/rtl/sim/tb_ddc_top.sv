// Down-converter channels through sadiy_top (register map 2.3, rtl-spec.md section 8f): what the vector scenarios
// of tb_if cannot reach. The reference is the engine itself with one channel (checked against Python in tb_if):
// channel c of a multi-channel sweep must be the word of a 1-channel sweep at IF_NCO + c * DDC_CH_STEP.
// The result memory is made small (8 words). Checked: word order and POINT_COUNT; a full memory in the middle of
// an entry's words; abort and soft reset at every clock around the storing, never leaving a part of an entry;
// unlocked on every word of an entry and FIRST_ERR_INDEX at its first word.
`timescale 1ns / 1ps
module tb_ddc_top;
  localparam logic [11:0] CTRL = 12'h008, STATUS = 12'h00C, N_ENTRIES = 12'h010, N_AVG = 12'h014, T_MIN = 12'h020,
    T_STABLE = 12'h024, T_TIMEOUT = 12'h028, T_SETTLE = 12'h02C, DET_CFG = 12'h038, FIRST_ERR = 12'h040 + 12'h004,
    POINT_COUNT = 12'h048, SWEEP_COUNT = 12'h04C, TABLE_ADDR = 12'h060, TABLE_W0 = 12'h064, TABLE_W1 = 12'h068,
    RESULT_ADDR = 12'h070, RESULT_DATA = 12'h074, CAPS = 12'h078, GEN_CFG = 12'h0A0, GEN_ADDR = 12'h0A4,
    GEN_DATA = 12'h0A8, IF_NCO = 12'h0B0, IF_NCO_STEP = 12'h0B4, IF_CIC = 12'h0B8, DDC = 12'h0E0,
    DDC_CH_STEP = 12'h0E4;
  localparam logic [31:0] C_START = 32'h01, C_ABORT = 32'h02, C_SRST = 32'h04, C_OWNER = 32'h10;
  localparam logic [31:0] S_BUSY = 32'h01, S_DONE = 32'h02, S_ERR_LOCK = 32'h04, S_ABORTED = 32'h08,
    S_ERR_TABLE = 32'h40;
  localparam logic [31:0] W1_MEASURE = 32'h400, W1_SKIP_LOCK = 32'h800;
  localparam int RESULTS = 8;
  localparam logic [31:0] BASE = 32'h2000_0000, STEP = 32'h0300_0000;     // tone at BASE, channels 3 / 64 fs apart
  localparam logic [3:0]  ST_SAMPLE = 4'd7, ST_STORE = 4'd8;

  logic clk = 0, resetn = 0;
  always #5 clk = ~clk;

  logic [11:0] awaddr = '0, araddr = '0;
  logic [31:0] wdata = '0, rdata;
  logic awvalid = 0, wvalid = 0, bready = 0, arvalid = 0, rready = 0;
  logic awready, wready, bvalid, arready, rvalid;
  logic ld = 1;

  sadiy_top #(.TABLE_AW(4), .RESULT_AW(3), .DDC_K(4)) dut (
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
    for (int i = 0; i < 20000; i++) begin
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

  logic [31:0] ref_word [0:3];
  logic [31:0] d;

  task automatic expect_results(input int first, input int count, input int n_ch, input logic [31:0] flag,
                                input string what);
    wr(RESULT_ADDR, first);
    for (int i = 0; i < count; i++)
      expect_reg(RESULT_DATA, ref_word[(first + i) % n_ch] | flag, $sformatf("%s: word %0d", what, first + i));
  endtask

  // one clock of CTRL.abort or soft_reset, `delay` clocks after the engine finished sampling entry 0
  task automatic hit_store(input int delay, input bit by_reset);
    wr(CTRL, C_OWNER | C_START);
    wait (dut.u_seq.state_o == ST_SAMPLE);
    wait (dut.det_done == 1'b1);
    repeat (delay) @(posedge clk);
    @(negedge clk);
    if (by_reset) force dut.ctrl_soft_reset = 1'b1; else force dut.ctrl_abort = 1'b1;
    @(negedge clk);
    if (by_reset) release dut.ctrl_soft_reset; else release dut.ctrl_abort;
    repeat (20) @(posedge clk);
  endtask

  int seen_partial_attempts = 0, whole = 0, none = 0;

  initial begin
    repeat (5) @(posedge clk);
    resetn <= 1;
    repeat (5) @(posedge clk);
    wr(CTRL, C_OWNER);
    wr(T_MIN, 1); wr(T_SETTLE, 1); wr(T_STABLE, 1); wr(T_TIMEOUT, 4);
    expect_reg(CAPS, {16'd100, 8'd3, 8'd4}, "CAPS");

    // the stream: one tone at BASE (8 / 64 fs) plus a weaker one, so that every channel reads something else
    wr(GEN_ADDR, 0);
    for (int i = 0; i < 64; i++)
      wr(GEN_DATA, {16'd0, 16'($rtoi(12000.0 * $cos(6.283185307 * 8.0 * i / 64.0)
                                    + 3000.0 * $cos(6.283185307 * 13.0 * i / 64.0)))});
    wr(GEN_CFG, 32'h8000_0000 | 32'h4000_0000 | (63 << 16) | 1);
    wr(DET_CFG, 32'h110);                                  // IF path, generator
    wr(IF_CIC, (4 << 24) | (8 << 16) | 8);
    wr(N_AVG, 3);
    wr(IF_NCO_STEP, 0);
    table_of(1, W1_MEASURE | W1_SKIP_LOCK);

    // reference words, one channel at a time
    wr(DDC, 1);
    for (int c = 0; c < 4; c++) begin
      wr(IF_NCO, BASE + c * STEP);
      wr(CTRL, C_OWNER | C_START); wait_idle();
      expect_reg(POINT_COUNT, 1, "one channel");
      wr(RESULT_ADDR, 0); rd(RESULT_DATA, ref_word[c]);
    end
    for (int c = 1; c < 4; c++)
      if (ref_word[c] === ref_word[c-1]) fail("reference words do not differ: the test would see no mix-up");
    wr(IF_NCO, BASE); wr(DDC_CH_STEP, STEP);

    // 1. two entries of 3 channels: order and count
    wr(DDC, 3); table_of(2, W1_MEASURE | W1_SKIP_LOCK);
    wr(CTRL, C_OWNER | C_START); wait_idle();
    expect_status(S_DONE, "3 channels");
    expect_reg(POINT_COUNT, 6, "3 channels, 2 entries");
    expect_results(0, 6, 3, 0, "3 channels");

    // 2. the memory holds 8 words: the third entry of 3 channels stops after 2 words
    table_of(4, W1_MEASURE | W1_SKIP_LOCK);
    rd(SWEEP_COUNT, d);
    wr(CTRL, C_OWNER | C_START); wait_idle();
    expect_status(S_DONE | S_ERR_TABLE, "result memory full");
    expect_reg(POINT_COUNT, RESULTS, "result memory full");
    expect_reg(SWEEP_COUNT, d, "a refused sweep is not counted");
    expect_results(0, 6, 3, 0, "result memory full");
    wr(RESULT_ADDR, 6);
    expect_reg(RESULT_DATA, ref_word[0], "word 6"); expect_reg(RESULT_DATA, ref_word[1], "word 7");
    //    exactly full is not an error
    wr(DDC, 4); table_of(2, W1_MEASURE | W1_SKIP_LOCK);
    wr(CTRL, C_OWNER | C_START); wait_idle();
    expect_status(S_DONE, "exactly full");
    expect_reg(POINT_COUNT, RESULTS, "exactly full");
    expect_results(0, 8, 4, 0, "exactly full");

    // 3. abort at every clock around the storing of entry 0 (2 entries of 4 channels): none of its words or all 4
    for (int delay = 0; delay < 9; delay++) begin
      hit_store(delay, 1'b0);
      expect_status(S_DONE | S_ABORTED, $sformatf("abort %0d", delay));
      rd(POINT_COUNT, d);
      if (d !== 0 && d !== 4) fail($sformatf("abort %0d: %0d words, a part of an entry", delay, d));
      if (d == 4) begin expect_results(0, 4, 4, 0, "aborted"); whole++; end else none++;
    end
    if (whole == 0 || none == 0) fail($sformatf("abort window not covered: %0d whole, %0d none", whole, none));
    //    soft reset in the middle of the words, then a clean sweep
    for (int delay = 1; delay < 5; delay++) begin
      hit_store(delay, 1'b1);
      expect_status(0, "soft reset");
      expect_reg(POINT_COUNT, 0, "soft reset");
      wr(CTRL, C_OWNER | C_START); wait_idle();
      expect_status(S_DONE, "after soft reset");
      expect_reg(POINT_COUNT, RESULTS, "after soft reset");
      expect_results(0, 8, 4, 0, "after soft reset");
    end

    // 4. lock lost for the second entry: all its words are flagged, FIRST_ERR_INDEX is its first word
    wr(DDC, 3); table_of(2, W1_MEASURE);
    ld = 1;
    wr(CTRL, C_OWNER | C_START);
    wait (dut.u_seq.state_o == ST_STORE);
    ld = 0;
    wait_idle();
    expect_status(S_DONE | S_ERR_LOCK, "unlocked");
    expect_reg(FIRST_ERR, 3, "FIRST_ERR_INDEX");
    expect_results(0, 3, 3, 0, "locked entry");
    expect_results(3, 3, 3, 32'h8000_0000, "unlocked entry");

    $display("TB PASS");
    $finish;
  end

  initial begin #50ms; fail("global timeout"); end
endmodule
