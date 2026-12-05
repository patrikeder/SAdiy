// K down-converter channels on one sample stream (register map 2.3): channel c is an `if_power_x` at NCO
// increment nco_base + c * ch_step (and, from point to point, nco_step more, as in `if_power`). `n_ch` channels
// run (1 .. K; 0 = 1, more = K), `n_run` says how many; with 1 the result is that of `if_power`.
// With `free_run` channel 0 alone runs, its filter does not stop and its outputs leave on iq_* (FFT mode, 8g).
// A measurement runs while `run` is high. When every running channel is done, `done` goes high, and as long as
// `run` stays high `res_word` / `res_ovr` are the result of channel `rd_ch` (combinational).
// Interface: docs/rtl-spec.md section 8f; bit-exact reference: sadiy_ebaz.dspref.ddc_ref.
`default_nettype none
module ddc_bank #(
  parameter int K = 4                    // channels built, 1 .. 15
) (
  input  wire logic               clk,
  input  wire logic               resetn,
  input  wire logic               run,
  input  wire logic               first,
  input  wire logic               s_valid,
  input  wire logic signed [15:0] s_data,
  input  wire logic               s_ovr,
  input  wire logic [31:0]        nco_base,
  input  wire logic [31:0]        nco_step,
  input  wire logic [31:0]        ch_step,      // do not change while `run` is high
  input  wire logic [3:0]         n_ch,         // do not change while `run` is high
  input  wire logic [15:0]        r,
  input  wire logic [5:0]         shift,
  input  wire logic [3:0]         skip,
  input  wire logic [11:0]        n_avg,
  input  wire logic [3:0]         rd_ch,
  input  wire logic               free_run,     // do not change while `run` is high
  output      logic               iq_valid,     // channel 0's filter outputs, in a free run only
  output      logic signed [17:0] iq_i,
  output      logic signed [17:0] iq_q,
  output      logic               iq_ovr,
  output      logic [3:0]         n_run,        // channels that run: n_ch limited to 1 .. K
  output      logic               clr,          // first clock of a measurement
  output      logic [27:0]        res_word,
  output      logic               res_ovr,
  output      logic               done
);
  assign n_run = (free_run || n_ch == 4'd0) ? 4'd1 : (n_ch > 4'(K)) ? 4'(K) : n_ch;

  logic [31:0] base [K];                 // a registered adder chain: stable K clocks after the settings
  logic [K-1:0] ch_run, ch_clr, ch_done, ch_ovr;
  logic [27:0]  ch_sum [K];
  logic [K-1:0] ch_iqv, ch_iqo;
  logic signed [17:0] ch_i [K];
  logic signed [17:0] ch_q [K];

  always_ff @(posedge clk) begin
    base[0] <= nco_base;
    for (int c = 1; c < K; c++) base[c] <= base[c-1] + ch_step;
  end

  /* verilator lint_off PINCONNECTEMPTY */
  for (genvar c = 0; c < K; c++) begin : g_ch
    assign ch_run[c] = run && (4'(c) < n_run);
    if_power_x u_ch (
      .clk, .resetn,
      .run      (ch_run[c]),
      .first, .s_valid, .s_data, .s_ovr,
      .nco_base (base[c]),
      .nco_step, .r, .shift, .skip, .n_avg,
      .free_run (c == 0 && free_run),
      .iq_valid (ch_iqv[c]), .iq_i (ch_i[c]), .iq_q (ch_q[c]), .iq_ovr (ch_iqo[c]),
      .clr      (ch_clr[c]),
      .sum      (ch_sum[c]),
      .ovr      (ch_ovr[c]),
      .done     (ch_done[c])
    );
  end
  /* verilator lint_on PINCONNECTEMPTY */

  assign clr      = ch_clr[0];
  assign iq_valid = ch_iqv[0];
  assign iq_i     = ch_i[0];
  assign iq_q     = ch_q[0];
  assign iq_ovr   = ch_iqo[0];

  always_comb begin
    done = run;
    for (int c = 0; c < K; c++) if (4'(c) < n_run && !ch_done[c]) done = 1'b0;
    res_word = ch_sum[0];
    res_ovr  = ch_ovr[0];
    for (int c = 1; c < K; c++) if (rd_ch == 4'(c)) begin res_word = ch_sum[c]; res_ovr = ch_ovr[c]; end
  end
endmodule
`default_nettype wire
