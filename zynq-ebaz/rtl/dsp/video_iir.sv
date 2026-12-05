// IIR video filter (first order low-pass on the power values): the first value after `clr` is taken as it is, then
// y += (p - y) >>> k per value. The state keeps FW fraction bits, so the rounding of the shift (towards minus
// infinity) stays below one LSB of the output for every k up to FW. One value per clock is accepted.
// Interface: docs/dsp-modules.md; bit-exact reference: sadiy_ebaz.dspref.video_iir_ref.
`default_nettype none
module video_iir #(
  parameter int PW = 37,                 // width of a power value (unsigned)
  parameter int FW = 15                  // fraction bits of the state
) (
  input  wire logic          clk,
  input  wire logic          resetn,
  input  wire logic          clr,        // forget the state: the next value starts the filter
  input  wire logic [3:0]    k,          // 0: the output follows the input; time constant about 2^k values
  input  wire logic          s_valid,
  input  wire logic [PW-1:0] s_p,
  output      logic [PW-1:0] y           // state without the fraction, from the clock after s_valid
);
  logic [PW+FW-1:0]      state, x;
  logic signed [PW+FW:0] diff, step;
  logic                  empty;

  assign x    = {s_p, {FW{1'b0}}};
  assign diff = $signed({1'b0, x}) - $signed({1'b0, state});
  assign step = diff >>> k;
  assign y    = state[PW+FW-1:FW];

  // the new state lies between the old state and the input, so the sum cannot leave the unsigned range
  always_ff @(posedge clk) begin
    if (!resetn || clr) begin
      state <= '0;
      empty <= 1'b1;
    end else if (s_valid) begin
      empty <= 1'b0;
      state <= empty ? x : state + (PW+FW)'(step);
    end
  end
endmodule
`default_nettype wire
