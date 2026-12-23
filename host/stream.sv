`timescale 1ns/1ps
module stream;
    reg clk = 0;
    reg [23:0] pins;
    wire [7:0] data, oe, out;
    tt_um_kartar_r1_log8 dut(
        .clk(clk), .ena(pins[17]), .rst_n(pins[16]),
        .ui_in(pins[15:8]), .uio_in(pins[7:0]),
        .uo_out(data), .uio_out(out), .uio_oe(oe)
    );
    initial begin
        while ($fscanf(32'h80000000, "%h", pins) == 1) begin
            #10 clk = 1;
            #9;
            if ({oe,out} !== 16'b0) $fatal(1, "UIO driven");
            $write("%02x", data);
            if (pins[18]) begin
                $display("");
                $fflush();
            end
            #1 clk = 0;
        end
        $finish;
    end
endmodule
