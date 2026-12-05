// Raw sample capture: after `arm`, the next `len` samples of the stream go into block RAM, one word per sample:
// {over-range, the upper DW bits of the sample} (DW = 12: the AD9226 code in two's complement).
// `arm` starts a capture (also while one runs: it starts over); `len` is taken then, 0 or more than the memory
// holds = the whole memory. A sample in the clock of `arm` is not taken. `clear` abandons it. `done` stays until
// the next `arm` or `clear`. The memory is read through rd_addr, data one clock later.
// Interface: docs/dsp-modules.md; bit-exact reference: sadiy_ebaz.dspref.capture_ref.
`default_nettype none
module adc_capture #(
  parameter int AW = 14,                 // 2^AW samples
  parameter int DW = 12                  // bits kept of a sample (from the top)
) (
  input  wire logic          clk,
  input  wire logic          resetn,
  input  wire logic          arm,
  input  wire logic          clear,
  input  wire logic [AW:0]   len,
  input  wire logic          s_valid,
  input  wire logic [15:0]   s_data,
  input  wire logic          s_ovr,
  output      logic          busy,
  output      logic          done,
  output      logic [AW:0]   count,      // samples stored by this capture
  output      logic          ovr_seen,   // one of them had over-range
  input  wire logic [AW-1:0] rd_addr,
  output      logic [DW:0]   rd_data
);
  localparam logic [AW:0] DEPTH = (AW+1)'(1) << AW;
  logic [AW:0] want;
  logic        take;

  assign take = busy && s_valid && !arm && !clear;

  always_ff @(posedge clk) begin
    if (!resetn || clear) begin
      busy <= 1'b0; done <= 1'b0; count <= '0; ovr_seen <= 1'b0; want <= DEPTH;
    end else if (arm) begin
      busy <= 1'b1; done <= 1'b0; count <= '0; ovr_seen <= 1'b0;
      want <= (len == '0 || len > DEPTH) ? DEPTH : len;
    end else if (take) begin
      count <= count + 1'b1;
      if (s_ovr) ovr_seen <= 1'b1;
      if (count + 1'b1 == want) begin busy <= 1'b0; done <= 1'b1; end
    end
  end

  sdp_ram #(.AW(AW), .DW(DW+1)) u_ram (
    .clk,
    .we    (take),
    .waddr (count[AW-1:0]),
    .wdata ({s_ovr, s_data[15 -: DW]}),
    .raddr (rd_addr),
    .rdata (rd_data)
  );
endmodule
`default_nettype wire
