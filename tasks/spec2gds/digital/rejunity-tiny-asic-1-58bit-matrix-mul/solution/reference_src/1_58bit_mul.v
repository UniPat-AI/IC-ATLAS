/*
 * Copyright (c) 2024 ReJ aka Renaldas Zioma
 * SPDX-License-Identifier: Apache-2.0
 */

module tt_um_rejunity_1_58bit (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
    assign uio_oe = 8'd0;
    assign uio_out = 8'd0;

    wire [4:0] weights_zero;
    wire [4:0] weights_sign;
    unpack_ternary_weights unpack_ternary_weights (
        .packed_weights(ui_in),
        .weights_zero(weights_zero),
        .weights_sign(weights_sign)
    );

    systolic_array systolic_array (
        .clk(clk),
        .reset(!rst_n),
        .in_left_zero(weights_zero),
        .in_left_sign(weights_sign),
        .in_top(uio_in),
        .capture(!ena),
        .out(uo_out)
    );
endmodule

module systolic_array #(
    parameter integer SLICES = `COMPUTE_SLICES
) (
    input  wire       clk,
    input  wire       reset,
    input  wire [4:0] in_left_zero,
    input  wire [4:0] in_left_sign,
    input  wire [7:0] in_top,
    input  wire       capture,
    output wire [7:0] out
);
    localparam integer W = SLICES;
    localparam integer H = 5 * SLICES;
    localparam integer SLICE_BITS = $clog2(SLICES);
    localparam integer READ_BITS = $clog2(W*H + 1);

    reg [SLICE_BITS-1:0] slice_counter;
    reg [READ_BITS-1:0] read_remaining;
    wire reading = |read_remaining;

                                                                             
                                                                             
    reg [(W-1)*5-1:0] arg_left_zero_buffer;
    reg [(W-1)*5-1:0] arg_left_sign_buffer;
    reg [(W-1)*8-1:0] arg_top_positive_buffer;
    reg [(W-1)*9-1:0] arg_top_negative_buffer;
    reg [H-1:0] arg_left_zero_curr;
    reg [H-1:0] arg_left_sign_curr;
    reg [W*8-1:0] arg_top_positive_curr;
    reg [W*9-1:0] arg_top_negative_curr;

                                                                           
    wire signed [8:0] in_top_extended = {in_top[7], in_top};
    wire [8:0] in_top_negative = -in_top_extended;

                                                                            
    reg [7:0] accum_low [0:W*H-1];
    reg [7:0] accum_high [0:W*H-1];
    reg [7:0] out_byte;

                                                                             
    always @(posedge clk) begin
        if (!reset) begin
            if (capture)
                out_byte <= accum_high[0];
            else if (reading)
                out_byte <= accum_high[1];
        end
    end

    always @(posedge clk) begin
        if (reset | capture | reading)
            slice_counter <= 0;
        else if (slice_counter == W-1)
            slice_counter <= 0;
        else
            slice_counter <= slice_counter + 1'b1;

        if (reset)
            read_remaining <= 0;
        else if (capture)
            read_remaining <= W*H;
        else if (reading)
            read_remaining <= read_remaining - 1'b1;

        if (reset | capture) begin
            arg_left_zero_curr <= {H{1'b1}};
            arg_left_sign_curr <= 0;
            arg_top_positive_curr <= 0;
            arg_top_negative_curr <= 0;
        end else if (!reading) begin
            if (slice_counter == W-1) begin
                arg_left_zero_curr <= {in_left_zero, arg_left_zero_buffer};
                arg_left_sign_curr <= {in_left_sign, arg_left_sign_buffer};
                arg_top_positive_curr <= {in_top, arg_top_positive_buffer};
                arg_top_negative_curr <= {in_top_negative, arg_top_negative_buffer};
            end else begin
                arg_top_positive_curr <= {8'd0, arg_top_positive_curr[W*8-1:8]};
                arg_top_negative_curr <= {9'd0, arg_top_negative_curr[W*9-1:9]};
            end
        end
    end

    genvar s, i, j, b;
    generate
        for (s = 0; s < W-1; s = s + 1) begin : input_slice
                                                                           
            always @(posedge clk) begin
                if (!reset && !capture && !reading && slice_counter == s) begin
                    arg_left_zero_buffer[s*5 +: 5] <= in_left_zero;
                    arg_left_sign_buffer[s*5 +: 5] <= in_left_sign;
                    arg_top_positive_buffer[s*8 +: 8] <= in_top;
                    arg_top_negative_buffer[s*9 +: 9] <= in_top_negative;
                end
            end
        end

        for (i = 0; i < H; i = i + 1) begin : row
            wire [8:0] operand = arg_left_zero_curr[i] ? 9'd0 :
                (arg_left_sign_curr[i] ? arg_top_negative_curr[8:0] :
                 {arg_top_positive_curr[7], arg_top_positive_curr[7:0]});
            wire [8:0] low_sum = {1'b0, accum_low[i*W]} +
                                 {1'b0, operand[7:0]};
            reg carry_up;
            reg carry_down;
            wire [7:0] corrected_high;

                                                                             
                                                                              
            always @(posedge clk) begin
                if (reset | capture) begin
                    carry_up <= 0;
                    carry_down <= 0;
                end else if (!reading) begin
                    carry_up <= low_sum[8] & !operand[8];
                    carry_down <= !low_sum[8] & operand[8];
                end
            end

            for (b = 0; b < 8; b = b + 1) begin : high_bit
                if (b == 0) begin : lsb
                    assign corrected_high[b] = accum_high[i*W+W-1][b] ^
                                                (carry_up | carry_down);
                end else begin : upper
                    assign corrected_high[b] = accum_high[i*W+W-1][b] ^
                        ((carry_up & (&accum_high[i*W+W-1][b-1:0])) |
                         (carry_down & (~|accum_high[i*W+W-1][b-1:0])));
                end
            end

            for (j = 0; j < W; j = j + 1) begin : column
                always @(posedge clk) begin
                    if (reset | capture)
                        accum_low[i*W+j] <= 0;
                    else if (!reading) begin
                        if (j == W-1)
                            accum_low[i*W+j] <= low_sum[7:0];
                        else
                            accum_low[i*W+j] <= accum_low[i*W+j+1];
                    end

                    if (reset)
                        accum_high[i*W+j] <= 0;
                    else if (capture) begin
                                                                          
                                                                             
                        if (j == W-1)
                            accum_high[i*W+j] <= corrected_high;
                    end else if (reading) begin
                                                                                  
                                                                                
                        if (i*W+j == W*H-1)
                            accum_high[i*W+j] <= 0;
                        else
                            accum_high[i*W+j] <= accum_high[i*W+j+1];
                    end else begin
                        if (j == W-1)
                            accum_high[i*W+j] <= accum_high[i*W];
                        else if (j == W-2)
                            accum_high[i*W+j] <= corrected_high;
                        else
                            accum_high[i*W+j] <= accum_high[i*W+j+1];
                    end
                end
            end
        end
    endgenerate

    assign out = out_byte;
endmodule

module unpack_ternary_weights(input      [7:0] packed_weights,
                              output reg [4:0] weights_zero,
                              output reg [4:0] weights_sign);
    always @(*) begin
        case(packed_weights)
        8'd000: begin weights_zero = 5'b11111; weights_sign = 5'b00000; end                   
        8'd001: begin weights_zero = 5'b01111; weights_sign = 5'b00000; end                   
        8'd002: begin weights_zero = 5'b01111; weights_sign = 5'b10000; end                   
        8'd003: begin weights_zero = 5'b10111; weights_sign = 5'b00000; end                   
        8'd004: begin weights_zero = 5'b00111; weights_sign = 5'b00000; end                   
        8'd005: begin weights_zero = 5'b00111; weights_sign = 5'b10000; end                   
        8'd006: begin weights_zero = 5'b10111; weights_sign = 5'b01000; end                   
        8'd007: begin weights_zero = 5'b00111; weights_sign = 5'b01000; end                   
        8'd008: begin weights_zero = 5'b00111; weights_sign = 5'b11000; end                   
        8'd009: begin weights_zero = 5'b11011; weights_sign = 5'b00000; end                   
        8'd010: begin weights_zero = 5'b01011; weights_sign = 5'b00000; end                   
        8'd011: begin weights_zero = 5'b01011; weights_sign = 5'b10000; end                   
        8'd012: begin weights_zero = 5'b10011; weights_sign = 5'b00000; end                   
        8'd013: begin weights_zero = 5'b00011; weights_sign = 5'b00000; end                   
        8'd014: begin weights_zero = 5'b00011; weights_sign = 5'b10000; end                   
        8'd015: begin weights_zero = 5'b10011; weights_sign = 5'b01000; end                   
        8'd016: begin weights_zero = 5'b00011; weights_sign = 5'b01000; end                   
        8'd017: begin weights_zero = 5'b00011; weights_sign = 5'b11000; end                   
        8'd018: begin weights_zero = 5'b11011; weights_sign = 5'b00100; end                   
        8'd019: begin weights_zero = 5'b01011; weights_sign = 5'b00100; end                   
        8'd020: begin weights_zero = 5'b01011; weights_sign = 5'b10100; end                   
        8'd021: begin weights_zero = 5'b10011; weights_sign = 5'b00100; end                   
        8'd022: begin weights_zero = 5'b00011; weights_sign = 5'b00100; end                   
        8'd023: begin weights_zero = 5'b00011; weights_sign = 5'b10100; end                   
        8'd024: begin weights_zero = 5'b10011; weights_sign = 5'b01100; end                   
        8'd025: begin weights_zero = 5'b00011; weights_sign = 5'b01100; end                   
        8'd026: begin weights_zero = 5'b00011; weights_sign = 5'b11100; end                   
        8'd027: begin weights_zero = 5'b11101; weights_sign = 5'b00000; end                   
        8'd028: begin weights_zero = 5'b01101; weights_sign = 5'b00000; end                   
        8'd029: begin weights_zero = 5'b01101; weights_sign = 5'b10000; end                   
        8'd030: begin weights_zero = 5'b10101; weights_sign = 5'b00000; end                   
        8'd031: begin weights_zero = 5'b00101; weights_sign = 5'b00000; end                   
        8'd032: begin weights_zero = 5'b00101; weights_sign = 5'b10000; end                   
        8'd033: begin weights_zero = 5'b10101; weights_sign = 5'b01000; end                   
        8'd034: begin weights_zero = 5'b00101; weights_sign = 5'b01000; end                   
        8'd035: begin weights_zero = 5'b00101; weights_sign = 5'b11000; end                   
        8'd036: begin weights_zero = 5'b11001; weights_sign = 5'b00000; end                   
        8'd037: begin weights_zero = 5'b01001; weights_sign = 5'b00000; end                   
        8'd038: begin weights_zero = 5'b01001; weights_sign = 5'b10000; end                   
        8'd039: begin weights_zero = 5'b10001; weights_sign = 5'b00000; end                   
        8'd040: begin weights_zero = 5'b00001; weights_sign = 5'b00000; end                   
        8'd041: begin weights_zero = 5'b00001; weights_sign = 5'b10000; end                   
        8'd042: begin weights_zero = 5'b10001; weights_sign = 5'b01000; end                   
        8'd043: begin weights_zero = 5'b00001; weights_sign = 5'b01000; end                   
        8'd044: begin weights_zero = 5'b00001; weights_sign = 5'b11000; end                   
        8'd045: begin weights_zero = 5'b11001; weights_sign = 5'b00100; end                   
        8'd046: begin weights_zero = 5'b01001; weights_sign = 5'b00100; end                   
        8'd047: begin weights_zero = 5'b01001; weights_sign = 5'b10100; end                   
        8'd048: begin weights_zero = 5'b10001; weights_sign = 5'b00100; end                   
        8'd049: begin weights_zero = 5'b00001; weights_sign = 5'b00100; end                   
        8'd050: begin weights_zero = 5'b00001; weights_sign = 5'b10100; end                   
        8'd051: begin weights_zero = 5'b10001; weights_sign = 5'b01100; end                   
        8'd052: begin weights_zero = 5'b00001; weights_sign = 5'b01100; end                   
        8'd053: begin weights_zero = 5'b00001; weights_sign = 5'b11100; end                   
        8'd054: begin weights_zero = 5'b11101; weights_sign = 5'b00010; end                   
        8'd055: begin weights_zero = 5'b01101; weights_sign = 5'b00010; end                   
        8'd056: begin weights_zero = 5'b01101; weights_sign = 5'b10010; end                   
        8'd057: begin weights_zero = 5'b10101; weights_sign = 5'b00010; end                   
        8'd058: begin weights_zero = 5'b00101; weights_sign = 5'b00010; end                   
        8'd059: begin weights_zero = 5'b00101; weights_sign = 5'b10010; end                   
        8'd060: begin weights_zero = 5'b10101; weights_sign = 5'b01010; end                   
        8'd061: begin weights_zero = 5'b00101; weights_sign = 5'b01010; end                   
        8'd062: begin weights_zero = 5'b00101; weights_sign = 5'b11010; end                   
        8'd063: begin weights_zero = 5'b11001; weights_sign = 5'b00010; end                   
        8'd064: begin weights_zero = 5'b01001; weights_sign = 5'b00010; end                   
        8'd065: begin weights_zero = 5'b01001; weights_sign = 5'b10010; end                   
        8'd066: begin weights_zero = 5'b10001; weights_sign = 5'b00010; end                   
        8'd067: begin weights_zero = 5'b00001; weights_sign = 5'b00010; end                   
        8'd068: begin weights_zero = 5'b00001; weights_sign = 5'b10010; end                   
        8'd069: begin weights_zero = 5'b10001; weights_sign = 5'b01010; end                   
        8'd070: begin weights_zero = 5'b00001; weights_sign = 5'b01010; end                   
        8'd071: begin weights_zero = 5'b00001; weights_sign = 5'b11010; end                   
        8'd072: begin weights_zero = 5'b11001; weights_sign = 5'b00110; end                   
        8'd073: begin weights_zero = 5'b01001; weights_sign = 5'b00110; end                   
        8'd074: begin weights_zero = 5'b01001; weights_sign = 5'b10110; end                   
        8'd075: begin weights_zero = 5'b10001; weights_sign = 5'b00110; end                   
        8'd076: begin weights_zero = 5'b00001; weights_sign = 5'b00110; end                   
        8'd077: begin weights_zero = 5'b00001; weights_sign = 5'b10110; end                   
        8'd078: begin weights_zero = 5'b10001; weights_sign = 5'b01110; end                   
        8'd079: begin weights_zero = 5'b00001; weights_sign = 5'b01110; end                   
        8'd080: begin weights_zero = 5'b00001; weights_sign = 5'b11110; end                   
        8'd081: begin weights_zero = 5'b11110; weights_sign = 5'b00000; end                   
        8'd082: begin weights_zero = 5'b01110; weights_sign = 5'b00000; end                   
        8'd083: begin weights_zero = 5'b01110; weights_sign = 5'b10000; end                   
        8'd084: begin weights_zero = 5'b10110; weights_sign = 5'b00000; end                   
        8'd085: begin weights_zero = 5'b00110; weights_sign = 5'b00000; end                   
        8'd086: begin weights_zero = 5'b00110; weights_sign = 5'b10000; end                   
        8'd087: begin weights_zero = 5'b10110; weights_sign = 5'b01000; end                   
        8'd088: begin weights_zero = 5'b00110; weights_sign = 5'b01000; end                   
        8'd089: begin weights_zero = 5'b00110; weights_sign = 5'b11000; end                   
        8'd090: begin weights_zero = 5'b11010; weights_sign = 5'b00000; end                   
        8'd091: begin weights_zero = 5'b01010; weights_sign = 5'b00000; end                   
        8'd092: begin weights_zero = 5'b01010; weights_sign = 5'b10000; end                   
        8'd093: begin weights_zero = 5'b10010; weights_sign = 5'b00000; end                   
        8'd094: begin weights_zero = 5'b00010; weights_sign = 5'b00000; end                   
        8'd095: begin weights_zero = 5'b00010; weights_sign = 5'b10000; end                   
        8'd096: begin weights_zero = 5'b10010; weights_sign = 5'b01000; end                   
        8'd097: begin weights_zero = 5'b00010; weights_sign = 5'b01000; end                   
        8'd098: begin weights_zero = 5'b00010; weights_sign = 5'b11000; end                   
        8'd099: begin weights_zero = 5'b11010; weights_sign = 5'b00100; end                   
        8'd100: begin weights_zero = 5'b01010; weights_sign = 5'b00100; end                   
        8'd101: begin weights_zero = 5'b01010; weights_sign = 5'b10100; end                   
        8'd102: begin weights_zero = 5'b10010; weights_sign = 5'b00100; end                   
        8'd103: begin weights_zero = 5'b00010; weights_sign = 5'b00100; end                   
        8'd104: begin weights_zero = 5'b00010; weights_sign = 5'b10100; end                   
        8'd105: begin weights_zero = 5'b10010; weights_sign = 5'b01100; end                   
        8'd106: begin weights_zero = 5'b00010; weights_sign = 5'b01100; end                   
        8'd107: begin weights_zero = 5'b00010; weights_sign = 5'b11100; end                   
        8'd108: begin weights_zero = 5'b11100; weights_sign = 5'b00000; end                   
        8'd109: begin weights_zero = 5'b01100; weights_sign = 5'b00000; end                   
        8'd110: begin weights_zero = 5'b01100; weights_sign = 5'b10000; end                   
        8'd111: begin weights_zero = 5'b10100; weights_sign = 5'b00000; end                   
        8'd112: begin weights_zero = 5'b00100; weights_sign = 5'b00000; end                   
        8'd113: begin weights_zero = 5'b00100; weights_sign = 5'b10000; end                   
        8'd114: begin weights_zero = 5'b10100; weights_sign = 5'b01000; end                   
        8'd115: begin weights_zero = 5'b00100; weights_sign = 5'b01000; end                   
        8'd116: begin weights_zero = 5'b00100; weights_sign = 5'b11000; end                   
        8'd117: begin weights_zero = 5'b11000; weights_sign = 5'b00000; end                   
        8'd118: begin weights_zero = 5'b01000; weights_sign = 5'b00000; end                   
        8'd119: begin weights_zero = 5'b01000; weights_sign = 5'b10000; end                   
        8'd120: begin weights_zero = 5'b10000; weights_sign = 5'b00000; end                   
        8'd121: begin weights_zero = 5'b00000; weights_sign = 5'b00000; end                   
        8'd122: begin weights_zero = 5'b00000; weights_sign = 5'b10000; end                   
        8'd123: begin weights_zero = 5'b10000; weights_sign = 5'b01000; end                   
        8'd124: begin weights_zero = 5'b00000; weights_sign = 5'b01000; end                   
        8'd125: begin weights_zero = 5'b00000; weights_sign = 5'b11000; end                   
        8'd126: begin weights_zero = 5'b11000; weights_sign = 5'b00100; end                   
        8'd127: begin weights_zero = 5'b01000; weights_sign = 5'b00100; end                   
        8'd128: begin weights_zero = 5'b01000; weights_sign = 5'b10100; end                   
        8'd129: begin weights_zero = 5'b10000; weights_sign = 5'b00100; end                   
        8'd130: begin weights_zero = 5'b00000; weights_sign = 5'b00100; end                   
        8'd131: begin weights_zero = 5'b00000; weights_sign = 5'b10100; end                   
        8'd132: begin weights_zero = 5'b10000; weights_sign = 5'b01100; end                   
        8'd133: begin weights_zero = 5'b00000; weights_sign = 5'b01100; end                   
        8'd134: begin weights_zero = 5'b00000; weights_sign = 5'b11100; end                   
        8'd135: begin weights_zero = 5'b11100; weights_sign = 5'b00010; end                   
        8'd136: begin weights_zero = 5'b01100; weights_sign = 5'b00010; end                   
        8'd137: begin weights_zero = 5'b01100; weights_sign = 5'b10010; end                   
        8'd138: begin weights_zero = 5'b10100; weights_sign = 5'b00010; end                   
        8'd139: begin weights_zero = 5'b00100; weights_sign = 5'b00010; end                   
        8'd140: begin weights_zero = 5'b00100; weights_sign = 5'b10010; end                   
        8'd141: begin weights_zero = 5'b10100; weights_sign = 5'b01010; end                   
        8'd142: begin weights_zero = 5'b00100; weights_sign = 5'b01010; end                   
        8'd143: begin weights_zero = 5'b00100; weights_sign = 5'b11010; end                   
        8'd144: begin weights_zero = 5'b11000; weights_sign = 5'b00010; end                   
        8'd145: begin weights_zero = 5'b01000; weights_sign = 5'b00010; end                   
        8'd146: begin weights_zero = 5'b01000; weights_sign = 5'b10010; end                   
        8'd147: begin weights_zero = 5'b10000; weights_sign = 5'b00010; end                   
        8'd148: begin weights_zero = 5'b00000; weights_sign = 5'b00010; end                   
        8'd149: begin weights_zero = 5'b00000; weights_sign = 5'b10010; end                   
        8'd150: begin weights_zero = 5'b10000; weights_sign = 5'b01010; end                   
        8'd151: begin weights_zero = 5'b00000; weights_sign = 5'b01010; end                   
        8'd152: begin weights_zero = 5'b00000; weights_sign = 5'b11010; end                   
        8'd153: begin weights_zero = 5'b11000; weights_sign = 5'b00110; end                   
        8'd154: begin weights_zero = 5'b01000; weights_sign = 5'b00110; end                   
        8'd155: begin weights_zero = 5'b01000; weights_sign = 5'b10110; end                   
        8'd156: begin weights_zero = 5'b10000; weights_sign = 5'b00110; end                   
        8'd157: begin weights_zero = 5'b00000; weights_sign = 5'b00110; end                   
        8'd158: begin weights_zero = 5'b00000; weights_sign = 5'b10110; end                   
        8'd159: begin weights_zero = 5'b10000; weights_sign = 5'b01110; end                   
        8'd160: begin weights_zero = 5'b00000; weights_sign = 5'b01110; end                   
        8'd161: begin weights_zero = 5'b00000; weights_sign = 5'b11110; end                   
        8'd162: begin weights_zero = 5'b11110; weights_sign = 5'b00001; end                   
        8'd163: begin weights_zero = 5'b01110; weights_sign = 5'b00001; end                   
        8'd164: begin weights_zero = 5'b01110; weights_sign = 5'b10001; end                   
        8'd165: begin weights_zero = 5'b10110; weights_sign = 5'b00001; end                   
        8'd166: begin weights_zero = 5'b00110; weights_sign = 5'b00001; end                   
        8'd167: begin weights_zero = 5'b00110; weights_sign = 5'b10001; end                   
        8'd168: begin weights_zero = 5'b10110; weights_sign = 5'b01001; end                   
        8'd169: begin weights_zero = 5'b00110; weights_sign = 5'b01001; end                   
        8'd170: begin weights_zero = 5'b00110; weights_sign = 5'b11001; end                   
        8'd171: begin weights_zero = 5'b11010; weights_sign = 5'b00001; end                   
        8'd172: begin weights_zero = 5'b01010; weights_sign = 5'b00001; end                   
        8'd173: begin weights_zero = 5'b01010; weights_sign = 5'b10001; end                   
        8'd174: begin weights_zero = 5'b10010; weights_sign = 5'b00001; end                   
        8'd175: begin weights_zero = 5'b00010; weights_sign = 5'b00001; end                   
        8'd176: begin weights_zero = 5'b00010; weights_sign = 5'b10001; end                   
        8'd177: begin weights_zero = 5'b10010; weights_sign = 5'b01001; end                   
        8'd178: begin weights_zero = 5'b00010; weights_sign = 5'b01001; end                   
        8'd179: begin weights_zero = 5'b00010; weights_sign = 5'b11001; end                   
        8'd180: begin weights_zero = 5'b11010; weights_sign = 5'b00101; end                   
        8'd181: begin weights_zero = 5'b01010; weights_sign = 5'b00101; end                   
        8'd182: begin weights_zero = 5'b01010; weights_sign = 5'b10101; end                   
        8'd183: begin weights_zero = 5'b10010; weights_sign = 5'b00101; end                   
        8'd184: begin weights_zero = 5'b00010; weights_sign = 5'b00101; end                   
        8'd185: begin weights_zero = 5'b00010; weights_sign = 5'b10101; end                   
        8'd186: begin weights_zero = 5'b10010; weights_sign = 5'b01101; end                   
        8'd187: begin weights_zero = 5'b00010; weights_sign = 5'b01101; end                   
        8'd188: begin weights_zero = 5'b00010; weights_sign = 5'b11101; end                   
        8'd189: begin weights_zero = 5'b11100; weights_sign = 5'b00001; end                   
        8'd190: begin weights_zero = 5'b01100; weights_sign = 5'b00001; end                   
        8'd191: begin weights_zero = 5'b01100; weights_sign = 5'b10001; end                   
        8'd192: begin weights_zero = 5'b10100; weights_sign = 5'b00001; end                   
        8'd193: begin weights_zero = 5'b00100; weights_sign = 5'b00001; end                   
        8'd194: begin weights_zero = 5'b00100; weights_sign = 5'b10001; end                   
        8'd195: begin weights_zero = 5'b10100; weights_sign = 5'b01001; end                   
        8'd196: begin weights_zero = 5'b00100; weights_sign = 5'b01001; end                   
        8'd197: begin weights_zero = 5'b00100; weights_sign = 5'b11001; end                   
        8'd198: begin weights_zero = 5'b11000; weights_sign = 5'b00001; end                   
        8'd199: begin weights_zero = 5'b01000; weights_sign = 5'b00001; end                   
        8'd200: begin weights_zero = 5'b01000; weights_sign = 5'b10001; end                   
        8'd201: begin weights_zero = 5'b10000; weights_sign = 5'b00001; end                   
        8'd202: begin weights_zero = 5'b00000; weights_sign = 5'b00001; end                   
        8'd203: begin weights_zero = 5'b00000; weights_sign = 5'b10001; end                   
        8'd204: begin weights_zero = 5'b10000; weights_sign = 5'b01001; end                   
        8'd205: begin weights_zero = 5'b00000; weights_sign = 5'b01001; end                   
        8'd206: begin weights_zero = 5'b00000; weights_sign = 5'b11001; end                   
        8'd207: begin weights_zero = 5'b11000; weights_sign = 5'b00101; end                   
        8'd208: begin weights_zero = 5'b01000; weights_sign = 5'b00101; end                   
        8'd209: begin weights_zero = 5'b01000; weights_sign = 5'b10101; end                   
        8'd210: begin weights_zero = 5'b10000; weights_sign = 5'b00101; end                   
        8'd211: begin weights_zero = 5'b00000; weights_sign = 5'b00101; end                   
        8'd212: begin weights_zero = 5'b00000; weights_sign = 5'b10101; end                   
        8'd213: begin weights_zero = 5'b10000; weights_sign = 5'b01101; end                   
        8'd214: begin weights_zero = 5'b00000; weights_sign = 5'b01101; end                   
        8'd215: begin weights_zero = 5'b00000; weights_sign = 5'b11101; end                   
        8'd216: begin weights_zero = 5'b11100; weights_sign = 5'b00011; end                   
        8'd217: begin weights_zero = 5'b01100; weights_sign = 5'b00011; end                   
        8'd218: begin weights_zero = 5'b01100; weights_sign = 5'b10011; end                   
        8'd219: begin weights_zero = 5'b10100; weights_sign = 5'b00011; end                   
        8'd220: begin weights_zero = 5'b00100; weights_sign = 5'b00011; end                   
        8'd221: begin weights_zero = 5'b00100; weights_sign = 5'b10011; end                   
        8'd222: begin weights_zero = 5'b10100; weights_sign = 5'b01011; end                   
        8'd223: begin weights_zero = 5'b00100; weights_sign = 5'b01011; end                   
        8'd224: begin weights_zero = 5'b00100; weights_sign = 5'b11011; end                   
        8'd225: begin weights_zero = 5'b11000; weights_sign = 5'b00011; end                   
        8'd226: begin weights_zero = 5'b01000; weights_sign = 5'b00011; end                   
        8'd227: begin weights_zero = 5'b01000; weights_sign = 5'b10011; end                   
        8'd228: begin weights_zero = 5'b10000; weights_sign = 5'b00011; end                   
        8'd229: begin weights_zero = 5'b00000; weights_sign = 5'b00011; end                   
        8'd230: begin weights_zero = 5'b00000; weights_sign = 5'b10011; end                   
        8'd231: begin weights_zero = 5'b10000; weights_sign = 5'b01011; end                   
        8'd232: begin weights_zero = 5'b00000; weights_sign = 5'b01011; end                   
        8'd233: begin weights_zero = 5'b00000; weights_sign = 5'b11011; end                   
        8'd234: begin weights_zero = 5'b11000; weights_sign = 5'b00111; end                   
        8'd235: begin weights_zero = 5'b01000; weights_sign = 5'b00111; end                   
        8'd236: begin weights_zero = 5'b01000; weights_sign = 5'b10111; end                   
        8'd237: begin weights_zero = 5'b10000; weights_sign = 5'b00111; end                   
        8'd238: begin weights_zero = 5'b00000; weights_sign = 5'b00111; end                   
        8'd239: begin weights_zero = 5'b00000; weights_sign = 5'b10111; end                   
        8'd240: begin weights_zero = 5'b10000; weights_sign = 5'b01111; end                   
        8'd241: begin weights_zero = 5'b00000; weights_sign = 5'b01111; end                   
        8'd242: begin weights_zero = 5'b00000; weights_sign = 5'b11111; end                   
        default: {weights_zero, weights_sign} = 10'b0;                
        endcase
    end
endmodule
