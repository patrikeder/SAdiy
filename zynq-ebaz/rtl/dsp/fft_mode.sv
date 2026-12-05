// FFT mode of the IF path: frames of N = 2^logn filter outputs (I, Q) go through `fft_r2`, the power of every bin
// in a window is summed over `n_frames` frames in block RAM, then the sums leave as result words.
//   bin window: bins (first_bin + i) mod N for i = 0 .. n_bins-1 (n_bins 0, above N or above the memory: as many
//               as both allow); with first_bin = N - n_bins / 2 the words come in ascending frequency around 0
//   result:     res_word = {exp[5:0], mant[21:0]} of the sum of re^2 + im^2 over the frames
// Each frame is made of contiguous samples. While a frame is computed the samples are dropped (`iq_ready` low).
// A measurement runs while `run` is high: the filter that feeds it must not stop (`if_power_x` with free_run).
// `res_valid` is one clock per word, no back pressure; then `done` until `run` goes low. The settings are
// taken as they are while `run` is high: do not change them.
// Interface: docs/dsp-modules.md; bit-exact reference: sadiy_ebaz.dspref.fft_mode_ref.
`default_nettype none
module fft_mode #(
  parameter int BIN_AW = 12,             // 2^BIN_AW bins can be summed
  parameter int ACC_W  = 56              // 4095 frames of the largest bin fit
) (
  input  wire logic               clk,
  input  wire logic               resetn,
  input  wire logic               run,
  input  wire logic [3:0]         logn,         // 2 .. 12
  input  wire logic               hann,
  input  wire logic [11:0]        first_bin,
  input  wire logic [12:0]        n_bins,
  input  wire logic [11:0]        n_frames,     // 0 = 1
  input  wire logic               iq_valid,
  input  wire logic signed [17:0] iq_i,
  input  wire logic signed [17:0] iq_q,
  input  wire logic               iq_ovr,
  output      logic               iq_ready,     // a sample offered in this clock enters a frame
  output      logic               res_valid,
  output      logic [11:0]        res_index,
  output      logic [27:0]        res_word,
  output      logic               res_ovr,      // over-range or saturation in a sample that was used
  output      logic               done,
  output      logic [12:0]        n_words       // words one measurement gives (from logn and n_bins)
);
  // ---- frames into the FFT ----
  logic [12:0] n, n_eff;
  logic [11:0] frames_eff, loaded_n, frame;
  logic [12:0] load_cnt;
  logic        collect, fft_ready, take;
  logic        m_valid, m_last;
  logic [11:0] m_index;
  logic signed [23:0] m_re, m_im;

  assign n          = 13'd1 << logn;
  assign frames_eff = (n_frames == 12'd0) ? 12'd1 : n_frames;
  always_comb begin
    n_eff = (n_bins == 13'd0 || n_bins > n) ? n : n_bins;
    if (32'(n_eff) > (32'd1 << BIN_AW)) n_eff = 13'(32'd1 << BIN_AW);
  end

  assign n_words  = n_eff;
  assign collect  = run && loaded_n < frames_eff;        // frames still to be loaded
  assign iq_ready = collect && fft_ready;
  assign take     = iq_ready && iq_valid;

  always_ff @(posedge clk) begin
    if (!resetn || !run) begin
      load_cnt <= '0; loaded_n <= '0; res_ovr <= 1'b0;
    end else if (take) begin
      if (iq_ovr) res_ovr <= 1'b1;
      if (load_cnt + 13'd1 == n) begin load_cnt <= '0; loaded_n <= loaded_n + 12'd1; end
      else                             load_cnt <= load_cnt + 13'd1;
    end
  end

  /* verilator lint_off PINCONNECTEMPTY */
  fft_r2 u_fft (
    .clk,
    .resetn  (resetn && run),            // an aborted measurement leaves no half frame behind
    .logn, .hann,
    .s_valid (take),
    .s_ready (fft_ready),
    .s_re    (24'($signed({iq_i, 4'd0}))),
    .s_im    (24'($signed({iq_q, 4'd0}))),
    .m_valid, .m_last, .m_index, .m_re, .m_im,
    .busy    ()
  );
  /* verilator lint_on PINCONNECTEMPTY */

  // ---- power per bin and its sum over the frames ----
  logic [11:0]      rel;                 // position of the bin in the window
  logic             hit;
  logic             v1, v2, f1, f2, end1, end2;
  logic [11:0]      a1, a2;
  logic [47:0]      sq_r, sq_i, psum;
  logic             we;
  logic [ACC_W-1:0] wdata, rdata;
  logic [11:0]      raddr;

  assign rel = (m_index - first_bin) & 12'(n - 13'd1);
  assign hit = {1'b0, rel} < n_eff;

  always_ff @(posedge clk) begin
    if (!resetn || !run) begin
      frame <= '0; v1 <= 1'b0; v2 <= 1'b0; end1 <= 1'b0; end2 <= 1'b0;
    end else begin
      if (m_valid && m_last) frame <= frame + 12'd1;
      v1   <= m_valid && hit && frame < frames_eff;
      v2   <= v1;
      end1 <= m_valid && m_last && frame + 12'd1 == frames_eff;
      end2 <= end1;
    end
  end
  always_ff @(posedge clk) begin
    sq_r <= 48'(m_re * m_re);
    sq_i <= 48'(m_im * m_im);
    a1   <= rel;
    f1   <= (frame == 12'd0);           // the first frame overwrites what an earlier measurement left
    psum <= sq_r + sq_i;
    a2   <= a1;
    f2   <= f1;
  end
  assign we    = v2;
  assign wdata = f2 ? ACC_W'(psum) : rdata + ACC_W'(psum);

  sdp_ram #(.AW(BIN_AW), .DW(ACC_W)) u_acc (
    .clk,
    .we,
    .waddr (a2[BIN_AW-1:0]),
    .wdata,
    .raddr (raddr[BIN_AW-1:0]),
    .rdata
  );

  // ---- the sums as result words ----
  logic             reading, r1, r2, last1, last2, last3;
  logic [12:0]      rd;
  logic [11:0]      i1, i2;
  logic [ACC_W-1:0] val;
  logic [5:0]       exp;

  function automatic logic [5:0] exp_of(input logic [ACC_W-1:0] v);
    exp_of = 6'd0;
    for (int b = 22; b < ACC_W; b++) if (v[b]) exp_of = 6'(b - 21);
  endfunction

  assign raddr = reading ? rd[11:0] : a1;

  always_ff @(posedge clk) begin
    if (!resetn || !run) begin
      reading <= 1'b0; rd <= '0; r1 <= 1'b0; r2 <= 1'b0; res_valid <= 1'b0; done <= 1'b0;
      last1 <= 1'b0; last2 <= 1'b0; last3 <= 1'b0;
    end else begin
      if (end2) begin reading <= 1'b1; rd <= '0; end          // the last sum is written in this clock
      else if (reading) begin
        if (rd + 13'd1 == n_eff) reading <= 1'b0;
        rd <= rd + 13'd1;
      end
      r1        <= reading;
      last1     <= reading && rd + 13'd1 == n_eff;
      r2        <= r1;
      last2     <= last1;
      res_valid <= r2;
      last3     <= last2;
      if (last3) done <= 1'b1;
    end
  end
  always_ff @(posedge clk) begin
    i1        <= rd[11:0];
    val       <= rdata;                  // rdata belongs to the address of the clock before
    exp       <= exp_of(rdata);
    i2        <= i1;
    res_word  <= {exp, 22'(val >> exp)};
    res_index <= i2;
  end
endmodule
`default_nettype wire
