// Standalone test of rtl/dsp/fft_mode.sv against sadiy_ebaz.dspref.fft_mode_ref (vectors/dsp_fftm<k>_*.hex):
// frame sizes 4 .. 4096, with and without the window, bin windows that wrap, 1 .. 5 frames, samples offered
// while a frame is computed (they must be dropped, their over-range too), gaps, aborts while loading, computing
// and reading out, and the chain if_power_x (free run) -> fft_mode (vectors/dsp_chain_*.hex).
`timescale 1ns / 1ps
module tb_dsp_fftmode;
  logic clk = 0, resetn = 0;
  always #5 clk = ~clk;

  task automatic fail(input string why);
    $display("TB FAIL: %s (time %0t)", why, $time);
    $finish;
  endtask

  // ---- the module alone: inputs change at the falling edge ----
  logic run = 0, hann = 0, iq_valid = 0, iq_ovr = 0;
  logic [3:0]  logn = 4'd6;
  logic [11:0] first_bin = '0, n_frames = 12'd1;
  logic [12:0] n_bins = '0;
  logic signed [17:0] iq_i = '0, iq_q = '0;
  logic iq_ready, res_valid, res_ovr, done;
  logic [11:0] res_index;
  logic [27:0] res_word;
  logic [12:0] n_words;

  fft_mode dut (.*);

  logic [35:0] vin [0:16383];
  logic [27:0] vout [0:4095];
  logic [31:0] meta [0:6];
  int n_res = 0, case_k = 0, dropped = 0;

  always @(posedge clk) if (resetn && res_valid) begin
    if (res_index !== 12'(n_res)) fail($sformatf("case %0d: index %0d, expected %0d", case_k, res_index, n_res));
    if (n_res >= int'(meta[5])) fail($sformatf("case %0d: too many words", case_k));
    if (res_word !== vout[n_res])
      fail($sformatf("case %0d word %0d: %07x, reference %07x", case_k, n_res, res_word, vout[n_res]));
    if (res_ovr !== meta[6][0]) fail($sformatf("case %0d: over-range %0b", case_k, res_ovr));
    if (done !== 0) fail("done before the last word");
    n_res++;
  end

  // runs one case; with abort_after >= 0 the run is dropped after that many clocks
  task automatic play(input int k, input bit gaps, input int abort_after);
    int idx, total, cyc;
    case_k = k;
    $readmemh($sformatf("vectors/dsp_fftm%0d_in.hex", k), vin);
    $readmemh($sformatf("vectors/dsp_fftm%0d_out.hex", k), vout);
    $readmemh($sformatf("vectors/dsp_fftm%0d_meta.hex", k), meta);
    total = (1 << meta[0]) * int'(meta[4]);
    @(negedge clk);
    logn = meta[0][3:0]; hann = meta[1][0]; first_bin = meta[2][11:0]; n_bins = meta[3][12:0];
    n_frames = meta[4][11:0];
    n_res = 0; idx = 0; dropped = 0;
    run = 1;
    for (cyc = 0; !done && (abort_after < 0 || cyc < abort_after); cyc++) begin
      @(negedge clk);
      if (iq_ready) begin
        if (idx >= total) fail($sformatf("case %0d: asks for more than %0d samples", k, total));
        if (gaps && cyc % 5 == 2) begin iq_valid = 0; iq_i = 'x; iq_q = 'x; iq_ovr = 0; end
        else begin
          iq_valid = 1; {iq_i, iq_q} = vin[idx];
          iq_ovr = meta[6][0] && idx == total / 2;
          idx++;
        end
      end else begin                                // dropped: junk, with over-range, must change nothing
        iq_valid = 1; iq_i = 18'($urandom); iq_q = 18'($urandom); iq_ovr = 1;
        if (idx > 0 && idx < total) dropped++;
      end
    end
    iq_valid = 0; iq_ovr = 0;
    if (abort_after < 0) begin
      repeat (4) @(posedge clk);
      if (n_res != int'(meta[5])) fail($sformatf("case %0d: %0d words, expected %0d", k, n_res, meta[5]));
      if (done !== 1) fail("done does not stay");
      if (int'(meta[4]) > 1 && dropped == 0) fail("no sample was dropped between the frames");
    end
    @(negedge clk); run = 0;
    repeat (3) @(negedge clk);
    if (done !== 0 || iq_ready !== 0) fail("not idle without run");
  endtask

  // ---- chain: if_power_x in free run -> a second fft_mode ----
  logic c_run = 0, c_valid = 0;
  logic signed [15:0] c_data = '0;
  logic [31:0] c_inc = '0;
  logic [31:0] cm [0:9];
  logic [27:0] cout [0:4095];
  logic [15:0] pat [0:255];
  logic c_iqv, c_iqo, c_res_valid, c_res_ovr, c_done, c_hann = 0;
  logic signed [17:0] c_i, c_q;
  logic [15:0] c_r = 16'd8;
  logic [5:0]  c_shift = '0;
  logic [3:0]  c_skip = 4'd4, c_logn = 4'd8;
  logic [11:0] c_first = '0, c_res_index;
  logic [12:0] c_bins = '0;
  logic [27:0] c_word;
  int c_n = 0;

  if_power_x u_if (
    .clk, .resetn, .run(c_run), .first(1'b1), .s_valid(c_valid), .s_data(c_data), .s_ovr(1'b0), .nco_base(c_inc),
    .nco_step(32'd0), .r(c_r), .shift(c_shift), .skip(c_skip), .n_avg(12'd1),
    .free_run(1'b1), .iq_valid(c_iqv), .iq_i(c_i), .iq_q(c_q), .iq_ovr(c_iqo), .clr(), .sum(), .ovr(), .done());
  fft_mode u_fft (
    .clk, .resetn, .run(c_run), .logn(c_logn), .hann(c_hann), .first_bin(c_first), .n_bins(c_bins),
    .n_frames(12'd1), .iq_valid(c_iqv), .iq_i(c_i), .iq_q(c_q), .iq_ovr(c_iqo), .iq_ready(),
    .res_valid(c_res_valid), .res_index(c_res_index), .res_word(c_word), .res_ovr(c_res_ovr), .done(c_done), .n_words());

  always @(posedge clk) if (resetn && c_res_valid) begin
    if (c_word !== cout[c_n] || c_res_index !== 12'(c_n) || c_res_ovr !== 0)
      fail($sformatf("chain word %0d: %07x, reference %07x", c_n, c_word, cout[c_n]));
    c_n++;
  end

  initial begin
    repeat (4) @(posedge clk); resetn <= 1; repeat (2) @(posedge clk);
    play(0, 0, -1);
    play(0, 1, -1);                                 // again: nothing of the last sums may stay
    play(2, 0, -1);
    play(4, 1, -1);
    play(1, 0, 600);                                // aborted while loading
    play(1, 0, 1024 + 3000);                        // while computing
    play(1, 0, -1);
    play(0, 0, 3 * 64 * 20);                        // short case, may end while reading out
    play(0, 0, -1);
    play(3, 1, -1);

    $readmemh("vectors/dsp_ext_pat0.hex", pat);
    $readmemh("vectors/dsp_chain_meta.hex", cm);
    $readmemh("vectors/dsp_chain_out.hex", cout);
    @(posedge clk);
    c_inc <= cm[1]; c_r <= cm[2][15:0]; c_shift <= cm[3][5:0]; c_skip <= cm[4][3:0]; c_logn <= cm[5][3:0];
    c_hann <= cm[6][0]; c_first <= cm[7][11:0]; c_bins <= cm[8][12:0];
    @(posedge clk); c_run <= 1;
    @(posedge clk);
    for (int k = 0; !c_done; k++) begin             // a sample every second clock, as from the ADC
      c_valid <= 1; c_data <= $signed(pat[k % 256]);
      @(posedge clk);
      c_valid <= 0;
      @(posedge clk);
    end
    repeat (4) @(posedge clk);
    if (c_n != int'(cm[9])) fail($sformatf("chain: %0d words, expected %0d", c_n, cm[9]));
    c_run <= 0;
    $display("TB PASS");
    $finish;
  end
  initial begin #100ms; fail("global timeout"); end
endmodule
