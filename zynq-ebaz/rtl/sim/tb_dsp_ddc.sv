// Standalone test of rtl/dsp/ddc_bank.sv (K = 4) against sadiy_ebaz.dspref.ddc_ref (vectors/dsp_ddc_*.hex):
// 1 to 4 running channels (also 0 and 9, which are clamped), positive and negative channel spacing, a digital
// NCO sweep over several points, saturation with the over-range bit, the IIR video filter, order and count of
// the results, `done` only after them.
`timescale 1ns / 1ps
module tb_dsp_ddc;
  logic clk = 0, resetn = 0;
  always #5 clk = ~clk;

  logic run = 0, first = 1, s_valid = 0, s_ovr = 0, iir = 0;
  logic signed [15:0] s_data = '0;
  logic [31:0] nco_base = '0, nco_step = '0, ch_step = '0;
  logic [3:0]  n_ch = 4'd1, skip = 4'd4, iir_k = '0;
  logic [15:0] r = 16'd8;
  logic [5:0]  shift = '0;
  logic [11:0] n_avg = 12'd1;
  logic clr, res_valid, res_ovr, done;
  logic [3:0]  res_index;
  logic [27:0] res_word;

  ddc_bank #(.K(4)) dut (.*);

  task automatic fail(input string why);
    $display("TB FAIL: %s (time %0t)", why, $time);
    $finish;
  endtask

  logic [15:0] pat [0:1][0:255];
  logic [31:0] meta [0:127], vout [0:255];
  int n_res = 0, n_out = 0, running = 0, case_k = 0;

  always @(posedge clk) if (resetn && res_valid) begin
    if (res_index !== 4'(n_res)) fail($sformatf("case %0d: channel %0d, expected %0d", case_k, res_index, n_res));
    if (n_res >= running) fail($sformatf("case %0d: too many results", case_k));
    if (done !== 0) fail("done before the last result");
    if ({1'b0, res_ovr, 2'b0, res_word} !== vout[n_out])
      fail($sformatf("case %0d channel %0d: %07x ovr %0b, reference %08x", case_k, n_res, res_word, res_ovr, vout[n_out]));
    n_res++; n_out++;
  end

  task automatic point(input int p, input int gap_every);
    n_res = 0;
    @(posedge clk); run <= 1;
    @(posedge clk);
    for (int k = 0; !done; k++) begin
      if (gap_every != 0 && k % gap_every == gap_every - 1) begin s_valid <= 0; s_data <= 'x; repeat (2) @(posedge clk); end
      s_valid <= 1; s_data <= $signed(pat[p][k % 256]);
      @(posedge clk);
    end
    s_valid <= 0;
    repeat (3) @(posedge clk);
    if (n_res != running) fail($sformatf("case %0d: %0d results, %0d channels", case_k, n_res, running));
    if (done !== 1) fail("done does not stay");
    run <= 0; repeat (3) @(posedge clk);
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
      shift <= meta[m+5][5:0]; skip <= meta[m+6][3:0]; n_avg <= meta[m+7][11:0]; iir <= meta[m+8][0];
      iir_k <= meta[m+9][3:0]; nco_step <= meta[m+10];
      running = int'(meta[m+12]);
      repeat (8) @(posedge clk);                    // the channel increments settle
      for (int pt = 0; pt < int'(meta[m+11]); pt++) begin
        first <= (pt == 0);
        point(int'(meta[m]), (case_k % 2) ? 6 : 0);
      end
      m += 13;
    end
    $display("TB PASS");
    $finish;
  end
  initial begin #20ms; fail("global timeout"); end
endmodule
