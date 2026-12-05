// The capture buffer through sadiy_top and its AXI-lite interface (docs/rtl-spec.md section 8e, register map 2.2).
// The module itself against its Python reference is tb_dsp_capture; here: FEATURES / CAPS / CAP_STAT, the stream
// selection (det_ext port, sample generator, ADC front end), len, the whole buffer, CAP_ADDR / CAP_DATA with
// auto-increment, reading while busy, clear, soft reset, no stream, and a sweep beside a capture (same results).
`timescale 1ns / 1ps
module tb_cap;
  localparam logic [11:0] CTRL = 12'h008, STATUS = 12'h00C, N_ENTRIES = 12'h010, N_AVG = 12'h014,
    DET_CFG = 12'h038, POINT_COUNT = 12'h048, TABLE_ADDR = 12'h060, TABLE_W0 = 12'h064, TABLE_W1 = 12'h068,
    RESULT_ADDR = 12'h070, RESULT_DATA = 12'h074, CAPS = 12'h078, FEATURES = 12'h07C,
    GEN_CFG = 12'h0A0, GEN_ADDR = 12'h0A4, GEN_DATA = 12'h0A8, IF_NCO = 12'h0B0, IF_NCO_STEP = 12'h0B4,
    IF_CIC = 12'h0B8, FE_CFG = 12'h0C0, CAP_CTRL = 12'h0D0, CAP_STAT = 12'h0D4, CAP_ADDR = 12'h0D8,
    CAP_DATA = 12'h0DC;
  localparam logic [31:0] C_START = 32'h01, C_SRST = 32'h04, C_OWNER = 32'h10, S_BUSY = 32'h01, S_DONE = 32'h02;
  localparam logic [31:0] ARM = 32'h1, CLEAR = 32'h2, ST_BUSY = 32'h1, ST_DONE = 32'h2, ST_OVR = 32'h4;
  localparam logic [31:0] DEPTH_FIELD = 32'h0000_0E00;          // CAP_STAT.depth_aw = 14
  localparam int DEPTH = 16384, NPAT = 100;

  logic clk = 0, resetn = 0;
  always #5 clk = ~clk;

  logic [11:0] awaddr = '0, araddr = '0;
  logic [31:0] wdata = '0, rdata;
  logic awvalid = 0, wvalid = 0, bready = 0, arvalid = 0, rready = 0;
  logic awready, wready, bvalid, arready, rvalid;
  logic [1:0] bresp, rresp;
  logic ext_valid = 0, ext_ovr = 0;
  logic [15:0] ext_data = '0;

  sadiy_top dut (
    .clk, .resetn,
    .s_axil_awaddr(awaddr), .s_axil_awvalid(awvalid), .s_axil_awready(awready),
    .s_axil_wdata(wdata), .s_axil_wstrb(4'hF), .s_axil_wvalid(wvalid), .s_axil_wready(wready),
    .s_axil_bresp(bresp), .s_axil_bvalid(bvalid), .s_axil_bready(bready),
    .s_axil_araddr(araddr), .s_axil_arvalid(arvalid), .s_axil_arready(arready),
    .s_axil_rdata(rdata), .s_axil_rresp(rresp), .s_axil_rvalid(rvalid), .s_axil_rready(rready),
    .irq(),
    .emio_adf_clk(1'b0), .emio_adf_dat(1'b0), .emio_adf_le(1'b1),
    .adf4351_clk(), .adf4351_dat(), .adf4351_le(), .adf4351_ld(1'b1),
    .emio_ce_o(1'b0), .emio_ce_t(1'b1), .emio_scl_o(1'b0), .emio_scl_t(1'b1), .emio_sda_o(1'b0), .emio_sda_t(1'b1),
    .emio_scl_i(), .emio_sda_i(),
    .adf4351_ce_o(), .adf4351_ce_t(), .adf4351_ce_i(1'b1),
    .i2c_scl_o(), .i2c_scl_t(), .i2c_scl_i(1'b1), .i2c_sda_o(), .i2c_sda_t(), .i2c_sda_i(1'b1),
    .det_ext_valid(ext_valid), .det_ext_data(ext_data), .det_ext_ovr(ext_ovr),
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

  task automatic arm(input int len);
    wr(CAP_CTRL, ARM | (len << 16));
  endtask

  function automatic logic [31:0] stat(input int count, input logic [31:0] flags);
    return (count << 16) | DEPTH_FIELD | flags;
  endfunction

  // ---- the det_ext port: sample k of a run, over-range on every 97th from 40 on ----
  function automatic logic [15:0] ext_sample(input int run, input int k);
    return 16'(run * 4096 + k * 1237 + (k >> 5) + 9);
  endfunction
  function automatic bit ext_over(input int k);
    return k % 97 == 40;
  endfunction
  function automatic logic [31:0] word_of(input int run, input int k);
    logic [15:0] v;
    v = ext_sample(run, k);
    return {19'd0, ext_over(k), v[15:4]};
  endfunction

  // drives samples first .. first+n-1, one every `every` clocks
  task automatic drive(input int run, input int first, input int n, input int every);
    for (int k = first; k < first + n; k++) begin
      @(posedge clk); ext_valid <= 1; ext_data <= ext_sample(run, k); ext_ovr <= ext_over(k);
      if (every > 1) begin
        @(posedge clk); ext_valid <= 0; ext_data <= 16'hDEAD; ext_ovr <= 1;     // junk without valid
        repeat (every - 2) @(posedge clk);
      end
    end
    @(posedge clk); ext_valid <= 0; ext_ovr <= 0;
  endtask

  task automatic check_words(input int run, input int first, input int n, input string what);
    wr(CAP_ADDR, first);
    for (int k = first; k < first + n; k++) expect_reg(CAP_DATA, word_of(run, k), $sformatf("%s word %0d", what, k));
    expect_reg(CAP_ADDR, first + n, {what, ": CAP_ADDR after the reads"});
  endtask

  task automatic run_sweep(output logic [31:0] r0, output logic [31:0] r1, output logic [31:0] r2);
    logic [31:0] d;
    wr(CTRL, C_OWNER | C_START);
    for (int i = 0; ; i++) begin
      rd(STATUS, d);
      if ((d & (S_DONE | S_BUSY)) === S_DONE) break;
      if (i > 100000) fail("the sweep does not end");
    end
    expect_reg(POINT_COUNT, 3, "POINT_COUNT");
    wr(RESULT_ADDR, 0);
    rd(RESULT_DATA, r0); rd(RESULT_DATA, r1); rd(RESULT_DATA, r2);
  endtask

  // pattern of the sample generator: 100 values whose upper 12 bits are all different
  function automatic logic [15:0] pattern(input int k);
    return 16'((k * 37 % NPAT) * 640 - 32000);
  endfunction

  logic [31:0] d, a0, a1, a2, b0, b1, b2;
  int p, prev;

  initial begin
    repeat (5) @(posedge clk); resetn = 1; repeat (5) @(posedge clk);

    // ---- identity
    expect_reg(CAPS, {16'd100, 8'd13, 8'd13}, "CAPS");
    expect_reg(FEATURES, 32'h15, "FEATURES");
    expect_reg(CAP_STAT, stat(0, 0), "CAP_STAT after reset");
    expect_reg(CAP_CTRL, 0, "CAP_CTRL after reset");

    // ---- nothing delivers samples: stays busy; clear gives up
    arm(10);
    repeat (200) @(posedge clk);
    expect_reg(CAP_STAT, stat(0, ST_BUSY), "armed without a stream");
    expect_reg(CAP_CTRL, 10 << 16, "CAP_CTRL: len stored, pulses read 0");
    wr(CAP_CTRL, CLEAR);
    expect_reg(CAP_STAT, stat(0, 0), "after clear");
    wr(CAP_CTRL, ARM | CLEAR | (10 << 16));
    expect_reg(CAP_STAT, stat(0, 0), "clear wins over arm");

    // ---- det_ext port, exact samples; reading while busy; samples after the end are not stored
    drive(1, 0, 5, 1);                                       // before arm: not taken
    arm(150);
    drive(1, 0, 60, 3);
    expect_reg(CAP_STAT, stat(60, ST_BUSY | ST_OVR), "after 60 of 150");
    check_words(1, 0, 60, "while busy");
    drive(1, 60, 120, 1);                                    // 90 more are taken, 30 are not
    expect_reg(CAP_STAT, stat(150, ST_DONE | ST_OVR), "150 taken");
    check_words(1, 0, 150, "det_ext");
    arm(30);                                                  // no over-range among the first 30
    drive(2, 0, 30, 2);
    expect_reg(CAP_STAT, stat(30, ST_DONE), "30 taken, no over-range");
    check_words(2, 0, 30, "second capture");
    check_words(1, 30, 20, "the rest of the first capture");

    // ---- the whole buffer: len 0, and a len above the depth
    arm(0);
    drive(3, 0, DEPTH - 1, 1);
    expect_reg(CAP_STAT, stat(DEPTH - 1, ST_BUSY | ST_OVR), "one short of full");
    drive(3, DEPTH - 1, 20, 1);
    expect_reg(CAP_STAT, stat(DEPTH, ST_DONE | ST_OVR), "full");
    check_words(3, 0, DEPTH, "full buffer");
    arm(20000);
    drive(4, 0, DEPTH + 7, 1);
    expect_reg(CAP_STAT, stat(DEPTH, ST_DONE | ST_OVR), "len above the depth");
    check_words(4, DEPTH - 8, 8, "len above the depth");
    check_words(4, 0, 8, "len above the depth");

    // ---- soft reset clears the state, not the memory
    wr(CTRL, C_SRST);
    expect_reg(CAP_STAT, stat(0, 0), "after soft reset");
    check_words(4, 100, 5, "memory after soft reset");

    // ---- sample generator (DET_CFG.stream = 1), free running; DET_CFG.mode and src do not matter
    wr(GEN_ADDR, 0);
    for (int k = 0; k < NPAT; k++) wr(GEN_DATA, {16'd0, pattern(k)});
    wr(GEN_CFG, 32'h8000_0000 | ((NPAT - 1) << 16) | 3);     // enable, not synced, a sample every 3 clocks
    wr(DET_CFG, 32'h100);
    drive(1, 0, 20, 1);                                      // the port is not the selected stream
    arm(250);
    repeat (900) @(posedge clk);
    expect_reg(CAP_STAT, stat(250, ST_DONE), "generator capture");
    wr(CAP_ADDR, 0);
    rd(CAP_DATA, d);
    p = -1;
    for (int k = 0; k < NPAT; k++) if ({20'd0, 12'(pattern(k) >> 4)} == d) p = k;
    if (p < 0) fail($sformatf("generator: first word %08x is not in the pattern", d));
    for (int k = 1; k < 250; k++)
      expect_reg(CAP_DATA, {20'd0, 12'(pattern((p + k) % NPAT) >> 4)}, $sformatf("generator word %0d", k));

    // ---- a sweep beside a capture: the same results (IF path from the generator, restarted per point)
    wr(GEN_CFG, 32'hC000_0000 | ((NPAT - 1) << 16) | 1);     // enable, sync
    wr(DET_CFG, 32'h110);                                    // IF path, generator
    wr(IF_NCO, 32'h1234_5678); wr(IF_NCO_STEP, 32'h0100_0000);
    wr(IF_CIC, (4 << 24) | (8 << 16) | 8); wr(N_AVG, 16);
    wr(TABLE_ADDR, 0);
    for (int i = 0; i < 3; i++) begin wr(TABLE_W0, 0); wr(TABLE_W1, 32'hC00); end   // measure, skip_lock
    wr(N_ENTRIES, 3);
    wr(CTRL, C_OWNER);
    repeat (3000) @(posedge clk);                            // the attenuator byte of taking the pins
    run_sweep(a0, a1, a2);
    arm(0);
    run_sweep(b0, b1, b2);
    if (a0 !== b0 || a1 !== b1 || a2 !== b2)
      fail($sformatf("results with a capture running: %08x %08x %08x, without %08x %08x %08x", b0, b1, b2, a0, a1, a2));
    repeat (20000) @(posedge clk);
    expect_reg(CAP_STAT, stat(DEPTH, ST_DONE), "capture beside the sweep");

    // ---- ADC front end, traffic generator ramp (the check the board tool makes): consecutive codes, OTR on 4095
    wr(GEN_CFG, 0);
    wr(DET_CFG, 0);
    wr(FE_CFG, 32'h0001_0203);                               // enable, src 1 (generator), ramp, div 2, phase 1
    arm(5000);
    repeat (11000) @(posedge clk);
    expect_reg(CAP_STAT, stat(5000, ST_DONE | ST_OVR), "front end ramp");
    wr(CAP_ADDR, 0);
    rd(CAP_DATA, d);
    prev = d[11:0];
    for (int k = 1; k < 5000; k++) begin
      rd(CAP_DATA, d);
      if (d[11:0] !== 12'(prev + 1)) fail($sformatf("ramp word %0d: %03x after %03x", k, d[11:0], prev));
      if (d[12] !== (d[11:0] == 12'h7FF)) fail($sformatf("ramp word %0d: over-range %0b at %03x", k, d[12], d[11:0]));
      if (d[31:13] !== 0) fail("upper bits of CAP_DATA");
      prev = d[11:0];
    end

    $display("TB PASS");
    $finish;
  end
  initial begin #100ms; fail("global timeout"); end
endmodule
