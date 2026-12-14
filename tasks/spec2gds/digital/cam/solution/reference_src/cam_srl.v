/*

Copyright (c) 2015-2016 Alex Forencich

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.

*/

// Language: Verilog 2001

`timescale 1ns / 1ps

  
                                                  
   
module cam_srl #(
                            
    parameter DATA_WIDTH = 64,
                                 
    parameter ADDR_WIDTH = 5,
                                                                   
    parameter SLICE_WIDTH = 4
)
(
    input  wire                     clk,
    input  wire                     rst,

    input  wire [ADDR_WIDTH-1:0]    write_addr,
    input  wire [DATA_WIDTH-1:0]    write_data,
    input  wire                     write_delete,
    input  wire                     write_enable,
    output wire                     write_busy,

    input  wire [DATA_WIDTH-1:0]    compare_data,
    output wire [2**ADDR_WIDTH-1:0] match_many,
    output wire [2**ADDR_WIDTH-1:0] match_single,
    output wire [ADDR_WIDTH-1:0]    match_addr,
    output wire                     match
);

localparam RAM_DEPTH = 2**ADDR_WIDTH;
localparam COMPARE_SLICE_WIDTH = 16;
localparam COMPARE_SLICE_COUNT = (DATA_WIDTH + COMPARE_SLICE_WIDTH - 1) / COMPARE_SLICE_WIDTH;

localparam [1:0]
    STATE_INIT = 2'd0,
    STATE_IDLE = 2'd1,
    STATE_BUSY = 2'd2;

reg [1:0] state_reg = STATE_INIT;
reg [SLICE_WIDTH-1:0] count_reg = {SLICE_WIDTH{1'b1}};
reg write_busy_reg = 1'b1;

assign write_busy = write_busy_reg;

wire accept_write = (state_reg == STATE_IDLE) && write_enable && !rst;
wire initializing = state_reg == STATE_INIT;
wire operation_active = state_reg == STATE_BUSY;

priority_encoder #(
    .WIDTH(RAM_DEPTH),
    .LSB_PRIORITY("HIGH")
)
priority_encoder_inst (
    .input_unencoded(match_many),
    .output_valid(match),
    .output_encoded(match_addr),
    .output_unencoded(match_single)
);

genvar row_ind, slice_ind;
generate
    for (row_ind = 0; row_ind < RAM_DEPTH; row_ind = row_ind + 1) begin : row
        localparam [ADDR_WIDTH-1:0] ROW_ADDR = row_ind;
        reg [DATA_WIDTH-1:0] data_reg;
        reg valid_reg = 1'b0;
        reg [COMPARE_SLICE_COUNT-1:0] slice_match_reg = {COMPARE_SLICE_COUNT{1'b0}};

        wire row_selected = write_addr == ROW_ADDR;
        wire row_accept = accept_write && row_selected;
                                                                                
        wire row_searchable = valid_reg && !initializing && !(operation_active && row_selected);

        always @(posedge clk) begin
            if (rst) begin
                valid_reg <= 1'b0;
            end else if (row_accept) begin
                valid_reg <= !write_delete;
            end

                                                                             
            if (row_accept && !write_delete) begin
                data_reg <= write_data;
            end
        end

        for (slice_ind = 0; slice_ind < COMPARE_SLICE_COUNT; slice_ind = slice_ind + 1) begin : slice
            localparam OFFSET = slice_ind * COMPARE_SLICE_WIDTH;
            localparam WIDTH = DATA_WIDTH - OFFSET < COMPARE_SLICE_WIDTH ? DATA_WIDTH - OFFSET : COMPARE_SLICE_WIDTH;

                                                                          
            always @(posedge clk) begin
                slice_match_reg[slice_ind] <= row_searchable &&
                    (data_reg[OFFSET +: WIDTH] == compare_data[OFFSET +: WIDTH]);
            end
        end

        assign match_many[row_ind] = &slice_match_reg;
    end
endgenerate

                                                                    
always @(posedge clk) begin
    if (rst) begin
        state_reg <= STATE_INIT;
        count_reg <= {SLICE_WIDTH{1'b1}};
        write_busy_reg <= 1'b1;
    end else begin
        case (state_reg)
            STATE_INIT, STATE_BUSY: begin
                if (count_reg == 0) begin
                    state_reg <= STATE_IDLE;
                    write_busy_reg <= 1'b0;
                end else begin
                    count_reg <= count_reg - 1'b1;
                    write_busy_reg <= 1'b1;
                end
            end
            STATE_IDLE: begin
                if (write_enable) begin
                    state_reg <= STATE_BUSY;
                    count_reg <= {SLICE_WIDTH{1'b1}};
                    write_busy_reg <= 1'b1;
                end else begin
                    write_busy_reg <= 1'b0;
                end
            end
            default: begin
                state_reg <= STATE_INIT;
                count_reg <= {SLICE_WIDTH{1'b1}};
                write_busy_reg <= 1'b1;
            end
        endcase
    end
end

endmodule
