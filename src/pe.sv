// Matched pre-encoded dot lanes for bounded inputs. Each cycle accepts
// one product into a common signed Q14, 32-bit fixed accumulator.
// The caller scales magnitudes to <= 1 and keeps sums in range.
module accumulate(input wire clk,clear,input wire signed [31:0] term,
                  output logic signed [31:0] sum);
`ifdef PE_PIPE
    logic signed [31:0] product;
    logic start;
    always_ff @(posedge clk) begin
        product<=term; start<=clear;
        sum<=start ? product : sum+product;
    end
`else
    always_ff @(posedge clk) sum <= clear ? term : sum+term;
`endif
endmodule

module int8(input wire clk,clear,input wire signed [7:0] x,w,
            output wire signed [31:0] sum);
    wire signed [15:0] p = x*w;
    accumulate acc(.term({{16{p[15]}},p}),.*);
endmodule

// BF16 normal or zero operands. Subnormals round to zero at this scale.
// The product is truncating fixed point, not an IEEE floating accumulator.
module bf16(input wire clk,clear,input wire [15:0] x,w,
            output wire signed [31:0] sum);
    wire [15:0] p = {1'b1,x[6:0]}*{1'b1,w[6:0]};
    wire [7:0] k = 8'd254-x[14:7]-w[14:7];
    wire [31:0] mag = {16'd0,p >> k};
    accumulate acc(.term(x[15]^w[15] ? -mag : mag),.*);
endmodule

// Signed log8 with zero code and 1/8-octave steps. Values are
// (-1)^sign * 2^((1-code)/8) for magnitude codes 1..127.
module log8(input wire clk,clear,input wire [7:0] x,w,
            output wire signed [31:0] sum);
    wire [7:0] k = {1'b0,x[6:0]}+{1'b0,w[6:0]}-8'd2;
    logic [14:0] coeff;
    always_comb case(k[2:0])
        0: coeff=16384;
        1: coeff=15024;
        2: coeff=13777;
        3: coeff=12634;
        4: coeff=11585;
        5: coeff=10624;
        6: coeff=9742;
        7: coeff=8933;
    endcase
    wire [31:0] mag = x[6:0]==0 || w[6:0]==0 ? 0 : {17'd0,coeff} >> k[7:3];
    accumulate acc(.term(x[7]^w[7] ? -mag : mag),.*);
endmodule
