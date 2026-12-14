`default_nettype none
module tt_um_rejunity_1_58bit (
    input wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input wire ena,
    input wire clk,
    input wire rst_n
);
    assign uio_out = 8'b0;
    assign uio_oe = 8'b0;
    wire [9:0] decoded;
    ternary_decode decode(ui_in, decoded);
    reg [1:0] phase;
    reg reading;
    wire shifting = reading || !ena;
    reg [15:0] read_select;
    reg reset_active;
    always @(posedge clk) reset_active <= !rst_n;
    wire index_clk;
    sky130_fd_sc_hd__dlclkp_1 index_gate (
        .CLK(clk), .GATE(reset_active || !ena || (reading && (phase == 2 || read_select[15]))), .GCLK(index_clk)
    );
    always @(posedge index_clk) begin
        if (!rst_n || !ena || !reading || read_select[15]) read_select <= 16'b1;
        else read_select <= {read_select[14:0], 1'b0};
    end
    reg [29:0] weights;
    reg [23:0] activation_buffer;
    wire input_clk;
    sky130_fd_sc_hd__dlclkp_1 input_gate (
        .CLK(clk), .GATE(reset_active || !reading), .GCLK(input_clk)
    );
    always @(posedge input_clk) begin
        activation_buffer <= {activation_buffer[15:0], rst_n ? uio_in : 8'b0};
    end
    genvar bank;
    generate for (bank = 0; bank < 3; bank = bank + 1) begin: weight_banks
        wire weight_clk;
        sky130_fd_sc_hd__dlclkp_1 weight_gate (
            .CLK(clk), .GATE(reset_active || (!reading && phase == bank)), .GCLK(weight_clk)
        );
        always @(posedge weight_clk)
            weights[29-10*bank -: 10] <= rst_n ? decoded : 10'b0;
    end endgenerate
    always @(posedge clk) begin
        if (!rst_n) begin
            phase <= 0;
            reading <= 0;
        end else begin
            if (!ena) begin
                reading <= 1;
                phase <= 1;
            end else if (reading) begin
                if (read_select[15]) begin
                    reading <= 0;
                    phase <= 0;
                end else if (phase == 2) begin
                    phase <= 0;
                end else phase <= phase + 1'b1;
            end else phase <= phase == 2 ? 0 : phase + 1'b1;
        end
    end
    wire [14:0] selected_n [0:7];
    wire [7:0] selected_data;
    genvar out_bit;
    generate for (out_bit = 0; out_bit < 8; out_bit = out_bit + 1) begin: output_bits
        wire [3:0] group_n;
        genvar group;
        for (group = 0; group < 3; group = group + 1) begin: groups
            sky130_fd_sc_hd__and4_1 collect (
                .A(selected_n[out_bit][4*group]),
                .B(selected_n[out_bit][4*group+1]),
                .C(selected_n[out_bit][4*group+2]),
                .D(selected_n[out_bit][4*group+3]),
                .X(group_n[group])
            );
        end
        sky130_fd_sc_hd__and3_1 last_group (
            .A(selected_n[out_bit][12]), .B(selected_n[out_bit][13]),
            .C(selected_n[out_bit][14]), .X(group_n[3])
        );
        sky130_fd_sc_hd__nand4_1 combine (
            .A(group_n[0]), .B(group_n[1]), .C(group_n[2]), .D(group_n[3]),
            .Y(selected_data[out_bit])
        );
    end endgenerate
    reg [7:0] output_byte;
    wire output_clk;
    sky130_fd_sc_hd__dlclkp_4 output_gate (
        .CLK(clk), .GATE(shifting), .GCLK(output_clk)
    );
    always @(posedge output_clk) output_byte <= selected_data;
    assign uo_out = output_byte;
    genvar row;
    generate for (row = 0; row < 15; row = row + 1) begin: lanes
        reg [15:0] a0, a1, a2;
        reg increment, decrement;
        wire [1:0] weight = weights[29-2*row -: 2];
        wire [7:0] activation = activation_buffer[8*(row/5) +: 8];
        wire selected = read_select[row];
        wire lane_enable = reset_active || (reading ? selected : weight[1]) || (!ena && row == 0);
        wire lane_clk;
        sky130_fd_sc_hd__dlclkp_1 lane_gate (
            .CLK(clk), .GATE(lane_enable), .GCLK(lane_clk)
        );
        wire [7:0] operand = activation ^ {8{weight[0]}};
        wire [6:0] bit_p = a0[6:0] ^ operand[6:0];
        wire [6:0] bit_g = a0[6:0] & operand[6:0];
        wire [7:0] carry;
        assign carry[0] = weight[0];
        assign carry[1] = activation[0] ? a0[0] : weight[0];
        assign carry[2] = bit_g[1] | (bit_p[1] & carry[1]);
        wire first_g = bit_g[2] | (bit_p[2] & bit_g[1]);
        sky130_fd_sc_hd__a21o_1 first_merge (
            .A1(&bit_p[2:1]), .A2(carry[1]), .B1(first_g), .X(carry[3])
        );
        assign carry[4] = bit_g[3] | (bit_p[3] & carry[3]);
        assign carry[5] = bit_g[4] | (bit_p[4] & carry[4]);
        wire block_g = bit_g[5] | (bit_p[5] & bit_g[4]) | (bit_p[5] & bit_p[4] & bit_g[3]);
        sky130_fd_sc_hd__a21o_1 carry_merge (
            .A1(&bit_p[5:3]), .A2(carry[3]), .B1(block_g), .X(carry[6])
        );
        assign carry[7] = bit_g[6] | (bit_p[6] & carry[6]);
        wire [7:0] sum_low = {carry[7], bit_p ^ carry[6:0]};
        wire [8:0] corrected;
        assign corrected[0] = a2[7] ^ (increment | decrement);
        genvar bitnum;
        for (bitnum = 1; bitnum < 9; bitnum = bitnum + 1) begin: high_bits
            assign corrected[bitnum] = a2[7+bitnum] ^
                ((increment & (&a2[6+bitnum:7])) |
                 (decrement & (~|a2[6+bitnum:7])));
        end
        genvar mask_bit;
        for (mask_bit = 0; mask_bit < 8; mask_bit = mask_bit + 1) begin: output_masks
            sky130_fd_sc_hd__nand2_1 mask (
                .A(selected), .B(a0[8+mask_bit]), .Y(selected_n[mask_bit][row])
            );
        end
                                                                                 
        always @(posedge lane_clk) begin
            a0 <= a1;
            a1[6:0] <= a2[6:0];
            a1[15:7] <= corrected;
            a2[6:0] <= (!rst_n || shifting) ? 7'b0 : sum_low[6:0];
            a2[15:7] <= (!rst_n || shifting) ? 9'b0 : a0[15:7];
            increment <= rst_n && !shifting && sum_low[7] && !operand[7];
            decrement <= rst_n && !shifting && !sum_low[7] && operand[7];
        end
    end endgenerate
endmodule
`default_nettype wire
