// Standalone test of rtl/dsp/adc_capture.sv (16384 samples of 12 bit + over-range) against
// sadiy_ebaz.dspref.capture_ref (vectors/dsp_cap_*.hex): lengths 1, a few, the whole memory (len 0 and above the
// depth), gaps in the samples, samples outside a capture are not stored, re-arm in the middle, clear, the count and
// the over-range flag.
`timescale 1ns / 1ps
module tb_dsp_capture;
  logic clk = 0, resetn = 0;
  always #5 clk = ~clk;

  logic arm = 0, clear = 0, s_valid = 0, s_ovr = 0, busy, done, ovr_seen;
  logic [14:0] len = '0, count;
  logic [15:0] s_data = '0;
  logic [13:0] rd_addr = '0;
  logic [12:0] rd_data;

  adc_capture dut (.*);

  task automatic fail(input string why);
    $display("TB FAIL: %s (time %0t)", why, $time);
    $finish;
  endtask

  localparam int DEPTH = 16384, NVEC = 1000;     // vector samples are used cyclically
  logic [16:0] vin [0:NVEC-1];                    // {ovr, data}
  logic [12:0] vout [0:NVEC-1];
  logic [12:0] shadow [0:DEPTH-1];                // what the memory has to hold now

  // offers samples first .. first+n-1 of the vector; stores into the shadow what a running capture takes
  task automatic feed(input int first, input int n, input int gap_every, input int store_from, input int store_max);
    for (int i = 0; i < n; i++) begin
      if (gap_every != 0 && i % gap_every == gap_every - 1) begin s_valid <= 0; s_data <= 'x; repeat (2) @(posedge clk); end
      s_valid <= 1; {s_ovr, s_data} <= vin[(first + i) % NVEC];
      if (store_from + i < store_max) shadow[store_from + i] = vout[(first + i) % NVEC];
      @(posedge clk);
    end
    s_valid <= 0; s_ovr <= 0;
    @(posedge clk);
  endtask

  task automatic do_arm(input int n);
    len <= 15'(n); arm <= 1;
    s_valid <= 1; {s_ovr, s_data} <= 17'h1FFFF;   // a sample in the clock of arm is not taken
    @(posedge clk); arm <= 0; len <= 'x; s_valid <= 0; s_ovr <= 0;
    @(posedge clk);
    if (busy !== 1 || done !== 0 || count !== 0) fail("state after arm");
  endtask

  function automatic bit any_ovr(input int first, input int n);
    for (int i = 0; i < n; i++) if (vin[(first + i) % NVEC][16]) return 1;
    return 0;
  endfunction

  task automatic check(input int n_expected, input bit want_done, input bit want_ovr, input string what);
    if (count !== 15'(n_expected)) fail($sformatf("%s: count %0d, expected %0d", what, count, n_expected));
    if (done !== want_done || busy !== !want_done) fail({what, ": done / busy"});
    if (ovr_seen !== want_ovr) fail({what, ": over-range flag"});
  endtask

  task automatic compare(input int n, input string what);
    for (int a = 0; a < n; a++) begin
      rd_addr <= 14'(a); @(posedge clk); @(posedge clk);
      if (rd_data !== shadow[a]) fail($sformatf("%s: word %0d is %04x, expected %04x", what, a, rd_data, shadow[a]));
    end
  endtask

  initial begin
    $readmemh("vectors/dsp_cap_in.hex", vin);
    $readmemh("vectors/dsp_cap_out.hex", vout);
    repeat (4) @(posedge clk); resetn <= 1; repeat (2) @(posedge clk);
    feed(0, 20, 0, 0, 0);                          // nothing armed
    if (busy !== 0 || done !== 0 || count !== 0) fail("takes samples without arm");

    do_arm(0);                                     // the whole memory
    feed(0, DEPTH - 1, 0, 0, DEPTH);
    check(DEPTH - 1, 0, 1, "one short of full");
    feed(DEPTH - 1, 40, 0, DEPTH - 1, DEPTH);      // the 39 after the last are not stored
    check(DEPTH, 1, 1, "full");
    compare(DEPTH, "full");

    do_arm(1);
    feed(500, 5, 0, 0, 1);
    check(1, 1, any_ovr(500, 1), "one sample");
    compare(4, "one sample, the rest as before");

    do_arm(100);
    feed(33, 130, 7, 0, 100);
    check(100, 1, any_ovr(33, 100), "100 with gaps");
    compare(110, "100 with gaps");

    do_arm(200);
    feed(0, 50, 0, 0, 200);
    check(50, 0, any_ovr(0, 50), "running");
    do_arm(30);                                    // starts over
    feed(700, 40, 5, 0, 30);
    check(30, 1, any_ovr(700, 30), "re-armed");
    compare(60, "re-armed");

    do_arm(1000);
    feed(0, 20, 0, 0, 1000);
    clear <= 1; @(posedge clk); clear <= 0; @(posedge clk);
    if (busy !== 0 || done !== 0 || count !== 0 || ovr_seen !== 0) fail("clear");
    feed(100, 20, 0, 0, 0);
    compare(40, "after clear nothing is stored");

    do_arm(20000);                                 // more than the memory: the whole memory
    feed(3, DEPTH + 10, 0, 0, DEPTH);
    check(DEPTH, 1, 1, "len above the depth");
    compare(64, "len above the depth");
    rd_addr <= 14'(DEPTH - 1); @(posedge clk); @(posedge clk);
    if (rd_data !== shadow[DEPTH - 1]) fail("last word");
    $display("TB PASS");
    $finish;
  end
  initial begin #20ms; fail("global timeout"); end
endmodule
