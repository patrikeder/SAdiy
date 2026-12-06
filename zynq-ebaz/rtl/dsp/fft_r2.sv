// Radix-2 FFT, in place, one butterfly per clock, frame size 2^logn chosen at run time (logn = 2 .. 12).
// Interface and arithmetic: docs/dsp-modules.md; bit-exact reference: sadiy_ebaz.dspref.fft_ref.
//
//   X[k] = (1 / N) * sum x[n] * exp(-j 2 pi k n / N)        every stage halves, so nothing overflows as
//                                                            long as |re|, |im| of the input <= 2^22
//   hann = 1: Hann window, applied to the result: (2 X[k] - X[k-1] - X[k+1]) >> 2
//
// A frame: N samples in (s_valid / s_ready), then logn stages of N / 2 butterflies, one started per clock, each
// stage followed by LAT clocks for the pipeline to empty; then N bins out (m_valid for N clocks in a row, no back
// pressure, m_last with the last one). `logn` and `hann` are taken with the first sample of a frame. s_ready is
// low while a frame is computed and sent.
//
// Memory: two banks of N_MAX / 2 words; address v lives in bank ^v at v >> 1. The two operands of a butterfly
// differ in one address bit, so they are always in different banks: port A of each bank reads one operand, port B
// writes one result of the butterfly started LAT clocks earlier. Within a stage no address is read after it was
// written, and the stages are separated by the empty pipeline, so read and write never meet at one address.
`default_nettype none
module fft_r2 #(
  parameter int LOGN_MAX = 12,          // the twiddle table (fft_twiddle_rom) is made for 12
  parameter int DW       = 24
) (
  input  wire logic                 clk,
  input  wire logic                 resetn,
  input  wire logic [3:0]           logn,
  input  wire logic                 hann,
  input  wire logic                 s_valid,
  output      logic                 s_ready,
  input  wire logic signed [DW-1:0] s_re,
  input  wire logic signed [DW-1:0] s_im,
  output      logic                 m_valid,
  output      logic                 m_last,
  output      logic [LOGN_MAX-1:0]  m_index,
  output      logic signed [DW-1:0] m_re,
  output      logic signed [DW-1:0] m_im,
  output      logic                 busy
);
  localparam int TW  = 18;
  localparam int AW  = LOGN_MAX - 1;    // address inside a bank
  localparam int LAT = 5;               // clocks from the read of a butterfly to the write of its results
  typedef enum logic [1:0] {S_LOAD, S_BF, S_DRAIN, S_OUT} state_t;
  state_t state;

  logic [3:0]          logn_q, stage;
  logic                hann_q;
  logic [LOGN_MAX:0]   n;                       // frame size
  logic [LOGN_MAX-1:0] cnt;                     // sample / butterfly counter
  logic [2:0]          dc;                      // drain counter
  logic [LOGN_MAX+2:0] oc;                      // clock counter of the output phase

  function automatic logic [LOGN_MAX-1:0] bitrev(input logic [LOGN_MAX-1:0] v);
    for (int i = 0; i < LOGN_MAX; i++) bitrev[i] = v[LOGN_MAX-1-i];
  endfunction

  // ---- memory: two banks ----
  logic          we_a [2], we_b [2];
  logic [AW-1:0] addr_a [2], addr_b [2];
  logic [2*DW-1:0] din_a [2], din_b [2], dout_a [2];
  /* verilator lint_off PINCONNECTEMPTY */
  for (genvar k = 0; k < 2; k++) begin : g_bank
    tdp_ram #(.AW(AW), .DW(2*DW)) u_ram (
      .clk,
      .we_a (we_a[k]), .addr_a (addr_a[k]), .din_a (din_a[k]), .dout_a (dout_a[k]),
      .we_b (we_b[k]), .addr_b (addr_b[k]), .din_b (din_b[k]), .dout_b ()
    );
  end
  /* verilator lint_on PINCONNECTEMPTY */

  // ---- butterfly addressing (the butterfly started in this clock) ----
  logic [LOGN_MAX-1:0] half_mask, j, bf_a, bf_b, ld_addr;
  logic [LOGN_MAX-2:0] tw_addr;
  logic [LOGN_MAX-1:0] tw_wide;
  logic                pa;                      // bank of operand a; b is in the other one
  logic signed [TW-1:0] wr, wi;
  always_comb begin
    half_mask = LOGN_MAX'((1 << (stage - 4'd1)) - 1);
    j         = cnt & half_mask;
    bf_a      = LOGN_MAX'(((cnt >> (stage - 4'd1)) << stage)) | j;
    bf_b      = bf_a | LOGN_MAX'(1 << (stage - 4'd1));
    pa        = ^cnt;                           // bf_a is cnt with a 0 inserted, cnt < N / 2: same parity
    tw_wide   = LOGN_MAX'(j << (4'(LOGN_MAX) - stage));
    tw_addr   = tw_wide[LOGN_MAX-2:0];
    ld_addr   = bitrev(cnt) >> (4'(LOGN_MAX) - ((cnt == '0) ? logn : logn_q));
  end
  fft_twiddle_rom u_tw (.clk, .addr(tw_addr), .wr, .wi);

  // ---- butterfly pipeline: 1 operands, 2 products, 3 twiddled b, 4 results, 5 written ----
  logic                 v1, v2, v3, v4, v5;
  logic                 p1, p2, p3, p4;         // bank of operand a
  logic [LOGN_MAX-1:0]  a1, a2, a3, a4, b1, b2, b3, b4;
  logic signed [DW-1:0] ar2, ai2, br2, bi2, ar3, ai3, ar4, ai4, tr, ti;
  logic signed [TW-1:0] wr2, wi2;
  logic signed [DW+TW-1:0] p_rr, p_ii, p_ri, p_ir;
  logic signed [DW+TW:0]   sum_r, sum_i;
  logic signed [DW:0]   a_p_r, a_m_r, a_p_i, a_m_i;
  logic [2*DW-1:0]      opa, opb;
  logic [AW-1:0]        wad [2];
  logic [2*DW-1:0]      wdat [2];

  assign opa   = p1 ? dout_a[1] : dout_a[0];
  assign opb   = p1 ? dout_a[0] : dout_a[1];
  assign sum_r = p_rr - p_ii;
  assign sum_i = p_ri + p_ir;
  assign a_p_r = ar4 + tr;  assign a_m_r = ar4 - tr;
  assign a_p_i = ai4 + ti;  assign a_m_i = ai4 - ti;

  always_ff @(posedge clk) begin
    if (!resetn) begin
      v1 <= 1'b0; v2 <= 1'b0; v3 <= 1'b0; v4 <= 1'b0; v5 <= 1'b0;
    end else begin
      v1 <= (state == S_BF); v2 <= v1; v3 <= v2; v4 <= v3; v5 <= v4;
    end
  end
  always_ff @(posedge clk) begin
    p1 <= pa;   a1 <= bf_a; b1 <= bf_b;                       // 1: addresses with the RAM, twiddle with the ROM
    p2 <= p1;   a2 <= a1;   b2 <= b1;                         // 2: operands and twiddle
    {ar2, ai2} <= opa; {br2, bi2} <= opb; wr2 <= wr; wi2 <= wi;
    p3 <= p2;   a3 <= a2;   b3 <= b2;   ar3 <= ar2; ai3 <= ai2; // 3: products
    p_rr <= br2 * wr2; p_ii <= bi2 * wi2; p_ri <= br2 * wi2; p_ir <= bi2 * wr2;
    p4 <= p3;   a4 <= a3;   b4 <= b3;   ar4 <= ar3; ai4 <= ai3; // 4: twiddled b
    tr <= DW'(sum_r >>> (TW - 1));
    ti <= DW'(sum_i >>> (TW - 1));
    for (int k = 0; k < 2; k++) begin                         // 5: results, sorted by bank, written next clock
      wad[k]  <= (p4 == k[0]) ? a4[LOGN_MAX-1:1] : b4[LOGN_MAX-1:1];
      wdat[k] <= (p4 == k[0]) ? {a_p_r[DW:1], a_p_i[DW:1]} : {a_m_r[DW:1], a_m_i[DW:1]};
    end
  end

  // ---- output phase: three bins in a row for the window ----
  logic signed [DW-1:0] prv_r, prv_i, cur_r, cur_i, nxt_r, nxt_i;
  logic signed [DW+1:0] h_r, h_i;
  logic [LOGN_MAX-1:0]  oaddr;                  // N-1, 0, 1, ..., N-1, 0: a counter, set when the phase starts
  logic                 op;                     // bank of the address read in the clock before
  assign h_r   = (DW+2)'(cur_r) + (DW+2)'(cur_r) - (DW+2)'(prv_r) - (DW+2)'(nxt_r);
  assign h_i   = (DW+2)'(cur_i) + (DW+2)'(cur_i) - (DW+2)'(prv_i) - (DW+2)'(nxt_i);

  always_comb begin
    for (int k = 0; k < 2; k++) begin
      we_a[k]   = 1'b0;
      din_a[k]  = {s_re, s_im};
      we_b[k]   = v5;
      addr_b[k] = wad[k];
      din_b[k]  = wdat[k];
      unique case (state)
        S_LOAD: begin
          addr_a[k] = ld_addr[LOGN_MAX-1:1];
          we_a[k]   = s_valid && (^ld_addr == k[0]);
        end
        S_OUT:  addr_a[k] = oaddr[LOGN_MAX-1:1];
        default: addr_a[k] = (pa == k[0]) ? bf_a[LOGN_MAX-1:1] : bf_b[LOGN_MAX-1:1];
      endcase
    end
  end

  assign s_ready = (state == S_LOAD);
  assign busy    = (state != S_LOAD) || (cnt != '0);

  always_ff @(posedge clk) begin
    m_valid <= 1'b0;
    m_last  <= 1'b0;
    op      <= ^oaddr;
    if (!resetn) begin
      state <= S_LOAD; cnt <= '0; stage <= 4'd1; oc <= '0; dc <= '0; logn_q <= 4'd2; hann_q <= 1'b0; n <= '0;
    end else begin
      unique case (state)
        S_LOAD: if (s_valid) begin
          if (cnt == '0) begin
            logn_q <= logn; hann_q <= hann; n <= (LOGN_MAX+1)'(1) << logn;
            cnt <= cnt + 1'b1;
          end else if ({1'b0, cnt} == n - 1'b1) begin
            cnt <= '0; stage <= 4'd1; state <= S_BF;
          end else cnt <= cnt + 1'b1;
        end
        S_BF: begin                               // one butterfly started per clock
          if ({1'b0, cnt} == (n >> 1) - 1'b1) begin
            cnt <= '0; dc <= 3'(LAT - 1); state <= S_DRAIN;
          end else cnt <= cnt + 1'b1;
        end
        S_DRAIN: begin                            // the last results of the stage are written with dc = 0
          if (dc != '0) dc <= dc - 1'b1;
          else if (stage == logn_q) begin oc <= '0; oaddr <= LOGN_MAX'(n - 1'b1); state <= S_OUT; end
          else begin stage <= stage + 4'd1; state <= S_BF; end
        end
        S_OUT: begin
          oc <= oc + 1'b1;
          oaddr <= ({1'b0, oaddr} == n - 1'b1) ? '0 : oaddr + 1'b1;
          {nxt_r, nxt_i} <= op ? dout_a[1] : dout_a[0];
          cur_r <= nxt_r; cur_i <= nxt_i;
          prv_r <= cur_r; prv_i <= cur_i;
          if (oc >= (LOGN_MAX+3)'(4)) begin
            m_valid <= 1'b1;
            m_index <= LOGN_MAX'(oc - (LOGN_MAX+3)'(4));
            m_re    <= hann_q ? DW'(h_r >>> 2) : cur_r;
            m_im    <= hann_q ? DW'(h_i >>> 2) : cur_i;
            if (oc == (LOGN_MAX+3)'(n) + (LOGN_MAX+3)'(3)) begin m_last <= 1'b1; state <= S_LOAD; end
          end
        end
        default: state <= S_LOAD;
      endcase
    end
  end
endmodule
`default_nettype wire
