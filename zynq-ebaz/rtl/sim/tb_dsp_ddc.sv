// Standalone test of rtl/dsp/ddc_bank.sv (K = 4) against sadiy_ebaz.dspref.ddc_ref (vectors/dsp_ddc_*.hex):
// 1 to 4 running channels (also 0 and 9, which are clamped; `n_run`), positive and negative channel spacing, a
// digital NCO sweep over several points, saturation with the over-range bit, every channel read through `rd_ch`
// after `done` (in and out of order), `done` low without `run`.
`timescale 1ns / 1ps
module tb_dsp_ddc;
  logic clk = 0, resetn = 0;
  always #5 clk = ~clk;

  logic run = 0, first = 1, s_valid = 0, s_ovr = 0;
  logic signed [15:0] s_data = '0;
  logic [31:0] nco_base = '0, nco_step = '0, ch_step = '0;
  logic [3:0]  n_ch = 4'd1, skip = 4'd4, rd_ch = '0, n_run;
  logic [15:0] r = 16'd8;
  logic [5:0]  shift = '0;
  logic [11:0] n_avg = 12'd1;
  logic clr, res_ovr, done;
  logic [27:0] res_word;
  logic free_run = 0, iq_valid, iq_ovr;
  logic signed [17:0] iq_i, iq_q;

  ddc_bank #(.K(4)) dut (.*);

  task automatic fail(input string why);
    $display("TB FAIL: %s (time %0t)", why, $time);
    $finish;
  endtask

  logic [15:0] pat [0:1][0:255];
  logic [31:0] meta [0:127], vout [0:255];
  int n_out = 0, running = 0, case_k = 0;

  task automatic check_channel(input int c);
    rd_ch <= 4'(c);
    @(posedge clk); @(negedge clk);
    if ({1'b0, res_ovr, 2'b0, res_word} !== vout[n_out + c])
      fail($sformatf("case %0d channel %0d: %07x ovr %0b, reference %08x", case_k, c, res_word, res_ovr, vout[n_out + c]));
  endtask

  task automatic point(input int p, input int gap_every);
    if (done !== 0) fail("done before run");
    @(posedge clk); run <= 1; rd_ch <= '0;
    @(posedge clk);
    for (int k = 0; !done; k++) begin
      if (gap_every != 0 && k % gap_every == gap_every - 1) begin s_valid <= 0; s_data <= 'x; repeat (2) @(posedge clk); end
      s_valid <= 1; s_data <= $signed(pat[p][k % 256]);
      @(posedge clk);
    end
    s_valid <= 0;
    if (n_run !== 4'(running)) fail($sformatf("case %0d: n_run %0d, %0d channels", case_k, n_run, running));
    for (int c = 0; c < running; c++) check_channel(c);
    for (int c = running - 1; c >= 0; c--) check_channel(c);
    if (done !== 1) fail("done does not stay");
    n_out += running;
    @(posedge clk); run <= 0; repeat (3) @(posedge clk);
    if (done !== 0) fail("done stays without run");
  endtask

  int m;
  initial begin
    $readmemh("vectors/dsp_ext_pat0.hex", pat[0]);
    $readmemh("vectors/dsp_ext_pat1.hex", pat[1]);
    $readmemh("vectors/dsp_ddc_meta.hex", meta);
    $readmemh("vectors/dsp_ddc_out.hex", vout);
    repeat (4) @(posedge clk); resetn <= 1; repeat (2) @(posedge clk);
    m = 1;
    for (case_k = 0; case_k < int'(meta[0]); case_k++) begin
      nco_base <= meta[m+1]; ch_step <= meta[m+2]; n_ch <= meta[m+3][3:0]; r <= meta[m+4][15:0];
      shift <= meta[m+5][5:0]; skip <= meta[m+6][3:0]; n_avg <= meta[m+7][11:0]; nco_step <= meta[m+8];
      running = int'(meta[m+10]);
      repeat (8) @(posedge clk);                    // the channel increments settle
      for (int pt = 0; pt < int'(meta[m+9]); pt++) begin
        first <= (pt == 0);
        point(int'(meta[m]), (case_k % 2) ? 6 : 0);
      end
      m += 11;
    end
    $display("TB PASS");
    $finish;
  end
  initial begin #20ms; fail("global timeout"); end
endmodule
