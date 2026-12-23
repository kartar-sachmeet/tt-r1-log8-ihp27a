`default_nettype none
`timescale 1ns / 1ps

module tb ();

  initial begin
    $dumpfile("tb.fst");
    $dumpvars(0, tb);
    #1;
  end

  reg clk;
  reg rst_n;
  reg ena;
  reg [7:0] ui_in;
  reg [7:0] uio_in;
  wire [7:0] uo_out;
  wire [7:0] uio_out;
  wire [7:0] uio_oe;

  tt_um_kartar_r1_log8 user_project (
      .ui_in  (ui_in),
      .uo_out (uo_out),
      .uio_in (uio_in),
      .uio_out(uio_out),
      .uio_oe (uio_oe),
      .ena    (ena),
      .clk    (clk),
      .rst_n  (rst_n)
  );

`ifdef SMOKE
  initial begin
    clk = 0; ena = 1; rst_n = 0; ui_in = 0; uio_in = 0;
    #10 clk = 1; #10 clk = 0; rst_n = 1;
    for (integer i = 0; i < 16; i++) begin
      uio_in = i < 8 ? 3 : i == 8 ? 1 : i < 13 ? 2 : i == 13 ? 0 : i == 14 ? 6 : 22;
      ui_in = i == 8 ? 0 : i >= 4 && i < 8 ? 129 : 1;
      #10 clk = 1; #9;
      if ({uio_oe,uio_out} !== 0 || uo_out !== (i < 13 ? 0 : i == 13 ? 179 : i == 14 ? 1 : 255))
        $fatal(1, "cycle %0d got %h", i, uo_out);
      #1 clk = 0;
    end
    $display("PASS signed endpoints");
    $finish;
  end
`endif
endmodule
