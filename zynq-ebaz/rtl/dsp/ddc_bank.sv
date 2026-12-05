// K down-converter channels on one sample stream: channel c is an `if_power_x` at NCO increment
// nco_base + c * ch_step (and, from point to point, nco_step more, as in `if_power`). `n_ch` channels run
// (1 .. K; 0 = 1, more = K); with 1 the result is that of `if_power`.
// A measurement runs while `run` is high. When every running channel is done, the results leave in channel order
// (`res_valid` for n_ch clocks in a row, no back pressure), then `done` until `run` goes low.
// Interface: docs/dsp-modules.md; bit-exact reference: sadiy_ebaz.dspref.ddc_ref.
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
  input  wire logic [3:0]         n_ch,
  input  wire logic [15:0]        r,
  input  wire logic [5:0]         shift,
  input  wire logic [3:0]         skip,
  input  wire logic [11:0]        n_avg,
  input  wire logic               iir,
  input  wire logic [3:0]         iir_k,
  output      logic               clr,          // first clock of a measurement
  output      logic               res_valid,
  output      logic [3:0]         res_index,
  output      logic [27:0]        res_word,
  output      logic               res_ovr,
  output      logic               done
);
  logic [3:0]  n_eff, idx;
  assign n_eff = (n_ch == 4'd0) ? 4'd1 : (n_ch > 4'(K)) ? 4'(K) : n_ch;

  logic [31:0] base [K];                 // a registered adder chain: stable K clocks after the settings
  logic [K-1:0] ch_run, ch_clr, ch_done, ch_ovr;
  logic [27:0]  ch_sum [K];

  always_ff @(posedge clk) begin
    base[0] <= nco_base;
    for (int c = 1; c < K; c++) base[c] <= base[c-1] + ch_step;
  end

  for (genvar c = 0; c < K; c++) begin : g_ch
    assign ch_run[c] = run && (4'(c) < n_eff);
    if_power_x u_ch (
      .clk, .resetn,
      .run      (ch_run[c]),
      .first, .s_valid, .s_data, .s_ovr,
      .nco_base (base[c]),
      .nco_step, .r, .shift, .skip, .n_avg, .iir, .iir_k,
      .free_run (1'b0),
      .iq_valid (), .iq_i (), .iq_q (), .iq_ovr (),
      .clr      (ch_clr[c]),
      .sum      (ch_sum[c]),
      .ovr      (ch_ovr[c]),
      .done     (ch_done[c])
    );
  end

  logic all_done;
  always_comb begin
    all_done = run;
    for (int c = 0; c < K; c++) if (4'(c) < n_eff && !ch_done[c]) all_done = 1'b0;
  end

  assign clr       = ch_clr[0];
  assign res_valid = all_done && !done;
  assign res_index = idx;
  always_comb begin
    res_word = ch_sum[0];
    res_ovr  = ch_ovr[0];
    for (int c = 1; c < K; c++) if (idx == 4'(c)) begin res_word = ch_sum[c]; res_ovr = ch_ovr[c]; end
  end

  always_ff @(posedge clk) begin
    if (!resetn || !run) begin
      idx <= '0; done <= 1'b0;
    end else if (res_valid) begin
      if (idx + 4'd1 == n_eff) done <= 1'b1;
      else                     idx  <= idx + 4'd1;
    end
  end
endmodule
`default_nettype wire
