// Standalone test of rtl/dsp/if_power_x.sv (with video_iir):
//   1. with iir = 0 and free_run = 0 it runs beside rtl/src/if_power.sv: sum, ovr, done and clr must agree in
//      every clock, over single points, a digital NCO sweep and an aborted measurement
//   2. IIR video filter: results against sadiy_ebaz.dspref.if_power_x_ref (vectors/dsp_ifx_meta.hex), with and
//      without gaps in the samples, and again after an aborted measurement
//   3. free run: the filter outputs on iq_valid against ifpath.iq_outputs, no sum and no done
`timescale 1ns / 1ps
module tb_dsp_ifx;
  logic clk = 0, resetn = 0;
  always #5 clk = ~clk;

  logic run = 0, first = 1, s_valid = 0, s_ovr = 0, iir = 0, free_run = 0;
  logic signed [15:0] s_data = '0;
  logic [31:0] nco_base = '0, nco_step = '0;
  logic [15:0] r = 16'd8;
  logic [5:0]  shift = '0;
  logic [3:0]  skip = 4'd4, iir_k = '0;
  logic [11:0] n_avg = 12'd1;

  logic clr, ovr, done, iq_valid, iq_ovr;
  logic [27:0] sum;
  logic signed [17:0] iq_i, iq_q;
  logic clr0, ovr0, done0;
  logic [27:0] sum0;

  if_power_x dut (.*);
  if_power u_ref (.clk, .resetn, .run, .first, .s_valid, .s_data, .s_ovr, .nco_base, .nco_step, .r, .shift,
                  .skip, .n_avg, .clr(clr0), .sum(sum0), .ovr(ovr0), .done(done0));

  task automatic fail(input string why);
    $display("TB FAIL: %s (time %0t)", why, $time);
    $finish;
  endtask

  int compared = 0;
  always @(negedge clk) if (resetn && !iir && !free_run) begin
    if (done !== done0 || clr !== clr0) fail("done / clr differ from if_power");
    if (done && (sum !== sum0 || ovr !== ovr0)) fail($sformatf("sum %07x / %0b, if_power %07x / %0b", sum, ovr, sum0, ovr0));
    if (done) compared++;
  end

  logic [15:0] pat [0:1][0:255];
  logic [31:0] meta [0:255], iqmeta [0:7];
  logic [35:0] iqref [0:1023];

  // plays pattern p from index 0 (the first sample is the first one the module takes) until `done` or `stop_after`
  task automatic measure(input int p, input int gap_every, input int stop_after);
    int k;
    @(posedge clk); run <= 1;
    @(posedge clk);                                 // clr
    for (k = 0; !done && k < stop_after; k++) begin
      if (gap_every != 0 && k % gap_every == gap_every - 1) begin s_valid <= 0; s_data <= 'x; repeat (2) @(posedge clk); end
      s_valid <= 1; s_data <= $signed(pat[p][k % 256]);
      @(posedge clk);
    end
    s_valid <= 0;
  endtask
  task automatic stop();
    run <= 0; repeat (4) @(posedge clk);
  endtask

  int p, base;
  int n_iq = 0;
  always @(posedge clk) if (resetn && free_run && iq_valid) begin
    if (n_iq < int'(iqmeta[5])) begin
      if ({iq_i, iq_q} !== iqref[n_iq]) fail($sformatf("filter output %0d: %09x, reference %09x", n_iq, {iq_i, iq_q}, iqref[n_iq]));
      if (iq_ovr !== 0) fail("iq_ovr without a reason");
    end
    n_iq++;
  end

  initial begin
    $readmemh("vectors/dsp_ext_pat0.hex", pat[0]);
    $readmemh("vectors/dsp_ext_pat1.hex", pat[1]);
    $readmemh("vectors/dsp_ifx_meta.hex", meta);
    $readmemh("vectors/dsp_ifx_iq.hex", iqref);
    $readmemh("vectors/dsp_ifx_iqmeta.hex", iqmeta);
    repeat (4) @(posedge clk); resetn <= 1; repeat (2) @(posedge clk);

    // every case from the file: with iir off it also runs against if_power; each twice, the second with gaps
    for (int c = 0; c < int'(meta[0]); c++) begin
      base = 1 + 9 * c;
      p = int'(meta[base]);
      nco_base <= meta[base+1]; r <= meta[base+2][15:0]; shift <= meta[base+3][5:0]; skip <= meta[base+4][3:0];
      n_avg <= meta[base+5][11:0]; iir <= meta[base+6][0]; iir_k <= meta[base+7][3:0];
      for (int pass = 0; pass < 2; pass++) begin
        measure(p, pass ? 5 : 0, 1_000_000);
        repeat (3) @(posedge clk);
        if ({1'b0, ovr, 2'b0, sum} !== meta[base+8][31:0])
          fail($sformatf("case %0d pass %0d: %07x ovr %0b, reference %08x", c, pass, sum, ovr, meta[base+8]));
        stop();
      end
      measure(p, 0, int'(r) * 5); stop();           // aborted: must leave nothing behind
      measure(p, 0, 1_000_000); repeat (3) @(posedge clk);
      if ({1'b0, ovr, 2'b0, sum} !== meta[base+8][31:0]) fail($sformatf("case %0d after an abort", c));
      stop();
    end

    // a digital NCO sweep against if_power (the increment is kept from point to point)
    iir <= 0; r <= 16'd8; shift <= 6'd8; skip <= 4'd4; n_avg <= 12'd3;
    nco_base <= 32'h2000_0000; nco_step <= 32'hFF00_0000;
    for (int pt = 0; pt < 6; pt++) begin
      first <= (pt == 0);
      measure(0, 0, 1_000_000); stop();
    end
    first <= 1; nco_step <= 0;
    if (compared < 20) fail("too little compared with if_power");

    // free run
    free_run <= 1; iir <= 1;                        // iir is ignored in a free run
    nco_base <= iqmeta[1]; r <= iqmeta[2][15:0]; shift <= iqmeta[3][5:0]; skip <= iqmeta[4][3:0]; n_avg <= 12'd2;
    fork
      measure(int'(iqmeta[0]), 7, int'(iqmeta[2]) * (int'(iqmeta[4]) + int'(iqmeta[5]) + 4));
    join
    repeat (10) @(posedge clk);
    if (done !== 0) fail("done in a free run");
    if (n_iq < int'(iqmeta[5])) fail($sformatf("only %0d filter outputs", n_iq));
    stop();
    $display("TB PASS");
    $finish;
  end
  initial begin #20ms; fail("global timeout"); end
endmodule
