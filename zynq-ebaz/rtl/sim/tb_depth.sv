// The engine (sadiy_top) with TABLE_AW = 13 (8192 entries, the bitstream's since map 2.2) and a larger result memory
// than the bitstream has: RESULT_AW = 14 (16384 results). Checked: CAPS; a table of 8192 entries is
// accepted and 8193 refused; every entry sends its own SPI word and stores its own result (so no address is cut to
// 12 bits); the upper half of the result memory, up to the last word, and the "result memory full" stop there.
// This test measures with one word per entry (tb_ddc_top covers several), so the upper half is reached by setting
// the point counter during a sweep.
`timescale 1ns / 1ps
module tb_depth;
  localparam logic [11:0] CTRL = 12'h008, STATUS = 12'h00C, N_ENTRIES = 12'h010, N_AVG = 12'h014, SPI_DIV = 12'h018,
    T_MIN = 12'h020, T_SETTLE = 12'h02C, DET_CFG = 12'h038, DET_PUSH = 12'h040, POINT_COUNT = 12'h048,
    TABLE_ADDR = 12'h060, TABLE_W0 = 12'h064, TABLE_W1 = 12'h068, RESULT_ADDR = 12'h070, RESULT_DATA = 12'h074,
    CAPS = 12'h078, ATT_I2C_DIV = 12'h084;
  localparam logic [31:0] C_START = 32'h01, C_OWNER = 32'h10;
  localparam logic [31:0] S_BUSY = 32'h01, S_DONE = 32'h02, S_ERR_TABLE = 32'h40;
  localparam logic [31:0] W1_SPI = 32'h100, W1_MEASURE = 32'h400, W1_SKIP_LOCK = 32'h800;
  localparam int ENTRIES = 8192, RESULTS = 16384;

  logic clk = 0, resetn = 0;
  always #5 clk = ~clk;

  logic [11:0] awaddr = '0, araddr = '0;
  logic [31:0] wdata = '0, rdata;
  logic awvalid = 0, wvalid = 0, bready = 0, arvalid = 0, rready = 0;
  logic awready, wready, bvalid, arready, rvalid;
  logic [1:0] bresp, rresp;
  logic adf_clk, adf_dat, adf_le, i2c_scl_t, i2c_sda_t;

  sadiy_top #(.TABLE_AW(13), .RESULT_AW(14)) dut (
    .clk, .resetn,
    .s_axil_awaddr(awaddr), .s_axil_awvalid(awvalid), .s_axil_awready(awready),
    .s_axil_wdata(wdata), .s_axil_wstrb(4'hF), .s_axil_wvalid(wvalid), .s_axil_wready(wready),
    .s_axil_bresp(bresp), .s_axil_bvalid(bvalid), .s_axil_bready(bready),
    .s_axil_araddr(araddr), .s_axil_arvalid(arvalid), .s_axil_arready(arready),
    .s_axil_rdata(rdata), .s_axil_rresp(rresp), .s_axil_rvalid(rvalid), .s_axil_rready(rready),
    .irq(),
    .emio_adf_clk(1'b0), .emio_adf_dat(1'b0), .emio_adf_le(1'b1),
    .adf4351_clk(adf_clk), .adf4351_dat(adf_dat), .adf4351_le(adf_le), .adf4351_ld(1'b1),
    .emio_ce_o(1'b0), .emio_ce_t(1'b1), .emio_scl_o(1'b0), .emio_scl_t(1'b1), .emio_sda_o(1'b0), .emio_sda_t(1'b1),
    .emio_scl_i(), .emio_sda_i(),
    .adf4351_ce_o(), .adf4351_ce_t(), .adf4351_ce_i(1'b1),
    .i2c_scl_o(), .i2c_scl_t(i2c_scl_t), .i2c_scl_i(1'b1), .i2c_sda_o(), .i2c_sda_t(i2c_sda_t), .i2c_sda_i(1'b1),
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
    if (bresp !== 2'b00) fail("write response not OKAY");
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

  task automatic wait_idle();
    logic [31:0] d;
    for (int i = 0; i < 100000; i++) begin
      rd(STATUS, d);
      if (!(d & S_BUSY)) return;
    end
    fail("the sweep does not end");
  endtask

  // the SPI word of entry k and the sample pushed for point k: both different for every k
  function automatic logic [31:0] spi_word(input int k);
    return {16'(~k), 13'(k), 3'd5};
  endfunction
  function automatic logic [31:0] sample(input int k);
    return {16'd0, 16'(k * 7 + 3)};               // unsigned, as the detector takes it
  endfunction

  logic [31:0] sh;
  int n_seen = 0;
  bit mon = 0;
  always @(negedge adf_le) sh = '0;
  always @(posedge adf_clk) sh = {sh[30:0], adf_dat};
  always @(posedge adf_le) if (resetn && mon) begin
    if (sh !== spi_word(n_seen)) fail($sformatf("SPI word %0d is %08x, expected %08x", n_seen, sh, spi_word(n_seen)));
    n_seen++;
  end

  // pushes one sample whenever the sequencer waits for it
  task automatic serve(input int first, input int n);
    for (int k = first; k < first + n; k++) begin
      wait (dut.u_seq.wait_sample === 1'b1);
      wr(DET_PUSH, sample(k));
      wait (dut.u_seq.wait_sample === 1'b0);
    end
  endtask

  logic [31:0] d;
  initial begin
    repeat (5) @(posedge clk); resetn = 1; repeat (5) @(posedge clk);
    expect_reg(CAPS, {16'd100, 8'd14, 8'd13}, "CAPS");
    wr(ATT_I2C_DIV, 4);
    wr(CTRL, C_OWNER);
    repeat (3000) @(posedge clk);
    wr(SPI_DIV, 2); wr(T_MIN, 0); wr(T_SETTLE, 0); wr(DET_CFG, 0); wr(N_AVG, 1);

    wr(TABLE_ADDR, 0);
    for (int k = 0; k < ENTRIES; k++) begin
      wr(TABLE_W0, spi_word(k));
      wr(TABLE_W1, W1_SPI | W1_MEASURE | W1_SKIP_LOCK);
    end
    expect_reg(TABLE_ADDR, ENTRIES, "TABLE_ADDR after the upload");

    wr(N_ENTRIES, ENTRIES + 1);
    wr(CTRL, C_OWNER | C_START);
    wait_idle();
    rd(STATUS, d);
    if ((d & (S_DONE | S_ERR_TABLE)) !== (S_DONE | S_ERR_TABLE)) fail("8193 entries are not refused");

    wr(N_ENTRIES, ENTRIES);
    mon = 1;
    wr(CTRL, C_OWNER | C_START);
    serve(0, ENTRIES);
    wait_idle();
    rd(STATUS, d);
    if ((d & (S_DONE | S_ERR_TABLE)) !== S_DONE) fail($sformatf("status after 8192 entries %08x", d));
    if (n_seen != ENTRIES) fail($sformatf("%0d SPI words", n_seen));
    expect_reg(POINT_COUNT, ENTRIES, "POINT_COUNT");
    wr(RESULT_ADDR, 0);
    for (int k = 0; k < ENTRIES; k++) expect_reg(RESULT_DATA, sample(k), $sformatf("result %0d", k));

    // upper half of the result memory: 8 measured entries, the point counter set to the last four words
    mon = 0;
    wr(TABLE_ADDR, 0);
    for (int k = 0; k < 8; k++) begin wr(TABLE_W0, 0); wr(TABLE_W1, W1_MEASURE | W1_SKIP_LOCK); end
    wr(N_ENTRIES, 8);
    wr(CTRL, C_OWNER | C_START);
    wait (dut.u_seq.wait_sample === 1'b1);
    force dut.u_seq.pcount = 17'(RESULTS - 4);
    @(posedge clk);
    release dut.u_seq.pcount;
    serve(20000, 5);                               // the fifth finds the memory full
    wait_idle();
    rd(STATUS, d);
    if ((d & (S_DONE | S_ERR_TABLE)) !== (S_DONE | S_ERR_TABLE)) fail("no stop at the end of the result memory");
    expect_reg(POINT_COUNT, RESULTS, "POINT_COUNT at the end");
    wr(RESULT_ADDR, RESULTS - 4);
    for (int k = 0; k < 4; k++) expect_reg(RESULT_DATA, sample(20000 + k), $sformatf("upper result %0d", k));
    wr(RESULT_ADDR, ENTRIES - 4);                  // the same address without its upper bit: untouched
    for (int k = ENTRIES - 4; k < ENTRIES; k++) expect_reg(RESULT_DATA, sample(k), $sformatf("result %0d again", k));
    wr(RESULT_ADDR, 4092);
    for (int k = 4092; k < 4096; k++) expect_reg(RESULT_DATA, sample(k), $sformatf("result %0d again", k));
    $display("TB PASS");
    $finish;
  end
  initial begin #200ms; fail("global timeout"); end
endmodule
