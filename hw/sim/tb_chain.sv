// The PL sweep engine (sadiy_top, unchanged) with the ngspice ADC samples on its pins. run_chain.py writes the
// input files and runs this with Verilator:
//   out/writes.hex  one register write per line, {addr[11:0], data[31:0]}: recorded from the sweep software
//   out/codes.hex   one ADC sample per line, {otr, code[11:0]}: one whole period (10 us), played cyclically
// Output: "RESULT <word>" (the engine's result word of the one measured point) and out/accepted.txt (the samples
// the down-converter took, for the bit-exact comparison with sadiy_ebaz.ifpath). +vcd writes out/tb_chain.vcd.
`timescale 1ns / 1ps
module tb_chain;
  localparam int N_CODES = 500;
  localparam logic [11:0] STATUS = 12'h00C, POINT_COUNT = 12'h048, RESULT_ADDR = 12'h070, RESULT_DATA = 12'h074;

  logic clk = 0, resetn = 0;
  always #5 clk = ~clk;                         // FCLK 100 MHz

  logic [11:0] awaddr = '0, araddr = '0;
  logic [31:0] wdata = '0, rdata;
  logic awvalid = 0, wvalid = 0, bready = 0, arvalid = 0, rready = 0;
  logic awready, wready, bvalid, arready, rvalid;
  logic [1:0] bresp, rresp;
  logic irq, adc_clk;
  logic [11:0] adc_d = 12'h800;
  logic adc_otr = 0;

  sadiy_top dut (
    .clk, .resetn,
    .s_axil_awaddr(awaddr), .s_axil_awvalid(awvalid), .s_axil_awready(awready),
    .s_axil_wdata(wdata), .s_axil_wstrb(4'hF), .s_axil_wvalid(wvalid), .s_axil_wready(wready),
    .s_axil_bresp(bresp), .s_axil_bvalid(bvalid), .s_axil_bready(bready),
    .s_axil_araddr(araddr), .s_axil_arvalid(arvalid), .s_axil_arready(arready),
    .s_axil_rdata(rdata), .s_axil_rresp(rresp), .s_axil_rvalid(rvalid), .s_axil_rready(rready),
    .irq,
    .emio_adf_clk(1'b0), .emio_adf_dat(1'b0), .emio_adf_le(1'b1),
    .emio_ce_o(1'b0), .emio_ce_t(1'b1), .emio_scl_o(1'b0), .emio_scl_t(1'b1), .emio_sda_o(1'b0), .emio_sda_t(1'b1),
    .emio_scl_i(), .emio_sda_i(),
    .adf4351_clk(), .adf4351_dat(), .adf4351_le(), .adf4351_ld(1'b1),
    .adf4351_ce_o(), .adf4351_ce_t(), .adf4351_ce_i(1'b1),
    .i2c_scl_o(), .i2c_scl_t(), .i2c_scl_i(1'b1), .i2c_sda_o(), .i2c_sda_t(), .i2c_sda_i(1'b1),
    .det_ext_valid(1'b0), .det_ext_data(16'h0), .det_ext_ovr(1'b0),
    .adc_clk, .adc_d, .adc_otr
  );

  // the AD9226 module: a new code some ns (t_OD) after each rising edge of the clock the engine gives it
  logic [12:0] codes [0:N_CODES-1];
  int unsigned n = 0;
  always @(posedge adc_clk) begin
    #7 {adc_otr, adc_d} <= codes[n];
    n = (n == N_CODES - 1) ? 0 : n + 1;
  end

  // the samples the down-converter accepted
  int fd;
  always @(posedge clk)
    if (dut.u_if.g_ch[0].u_ch.a_v) $fwrite(fd, "%0d\n", $signed(dut.u_if.g_ch[0].u_ch.x0));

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

  logic [43:0] writes [0:255];
  logic [31:0] d;

  initial begin
    $readmemh("out/codes.hex", codes);
    for (int i = 0; i < 256; i++) writes[i] = '1;
    $readmemh("out/writes.hex", writes);
    fd = $fopen("out/accepted.txt", "w");
    if ($test$plusargs("vcd")) begin $dumpfile("out/tb_chain.vcd"); $dumpvars(0, tb_chain); end
    repeat (5) @(posedge clk);
    resetn <= 1;
    repeat (5) @(posedge clk);
    for (int i = 0; i < 256 && writes[i] != '1; i++) wr(writes[i][43:32], writes[i][31:0]);
    for (int i = 0; ; i++) begin
      rd(STATUS, d);
      if (d[1] && !d[0]) break;                 // done, not busy
      if (i > 200000) $fatal(1, "TB FAIL: timeout, STATUS %08x", d);
    end
    rd(POINT_COUNT, d);
    if (d != 1) $fatal(1, "TB FAIL: POINT_COUNT %0d", d);
    wr(RESULT_ADDR, 0);
    rd(RESULT_DATA, d);
    $display("RESULT %08x", d);
    $fclose(fd);
    $finish;
  end
endmodule
