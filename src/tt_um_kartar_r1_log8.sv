`default_nettype none
// Direct pe.sv only (no PE_PIPE). Read lane uio[6:4], byte opcode 4..7.
// Bit 7 on result reads simultaneously appends a replacement weight.
module tt_um_kartar_r1_log8 #(
    parameter integer N_LANES = 2, // 1..8
    parameter integer TERMS = 4    // 2, 4, 8 or 16
) (
    input wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input wire ena, clk, rst_n
);
    assign uio_out = 0;
    assign uio_oe = 0;
    localparam integer L = N_LANES == 1 ? 1 : $clog2(N_LANES);
    localparam integer K = $clog2(TERMS);
    localparam integer B = $clog2(N_LANES*TERMS);
    // Maximum magnitude TERMS*16384, including the positive endpoint.
    localparam integer S = 16 + K;
    wire [3:0] op = uio_in[3:0];
    wire [2:0] lane = uio_in[6:4];
    logic [K:0] count;
    logic [B:0] loaded;
    logic active, done;
    wire valid = loaded == (B+1)'(N_LANES*TERMS);
    wire enabled = rst_n && ena;
    wire start = enabled && !active && valid && op == 1 && !ui_in[0];
    wire step = enabled && active && op == 2;
    wire read_sum = done && op[3:2] == 2'b01 && {1'b0,lane} < 4'(N_LANES);
    wire load = enabled && !active && (op == 3 || (read_sum && uio_in[7]));
    wire [B-1:0] addr = valid ? '0 : loaded[B-1:0];

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            loaded <= 0;
            count <= 0;
            active <= 0;
            done <= 0;
        end else if (load) begin
            loaded <= {1'b0,addr} + 1'b1;
        end else if (start) begin
            count <= 0;
            active <= 1;
            done <= 0;
        end else if (step) begin
            count <= count + 1'b1;
            if (&count[K-1:0]) begin
                active <= 0;
                done <= 1;
            end
        end
    end

    wire [7:0] x = step ? ui_in : 0;
    wire clear = !rst_n || (step && count == 0);
    wire [31:0] results [0:N_LANES-1];
    for (genvar i=0; i<N_LANES; i++) begin : lanes
        // Unreset storage is invisible until every byte has been written.
        logic [7:0] bank [0:TERMS-1];
        for (genvar j=0; j<TERMS; j++) begin : weights
            always_ff @(posedge clk)
                if (load && addr == B'(i*TERMS+j)) bank[j] <= ui_in;
        end
        wire [7:0] w = step ? bank[count[K-1:0]] : 0;
        wire signed [31:0] sum;
        log8 pe(.clk(clk), .clear(clear), .x(x), .w(w), .sum(sum));
        assign results[i] = {{(32-S){sum[S-1]}},sum[S-1:0]};
    end

    logic [7:0] data;
    always_comb begin
        case (op)
            0: data = {4'hb,active,1'b0,valid,done};
            4,5,6,7: data = read_sum ? results[lane[L-1:0]][8*op[1:0] +: 8] : 0;
            8: data = 8'(count);
            9: data = 8'(loaded);
            default: data = 0;
        endcase
    end
    assign uo_out = ena ? data : 0;
endmodule
`default_nettype wire
