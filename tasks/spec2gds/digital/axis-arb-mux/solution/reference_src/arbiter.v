/*

Copyright (c) 2014-2021 Alex Forencich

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

`resetall
`timescale 1ns / 1ps
`default_nettype none

  
                 
   
module arbiter #
(
    parameter PORTS = 4,
                                     
    parameter ARB_TYPE_ROUND_ROBIN = 0,
                              
    parameter ARB_BLOCK = 0,
                                                                        
    parameter ARB_BLOCK_ACK = 1,
                             
    parameter ARB_LSB_HIGH_PRIORITY = 0
)
(
    input  wire                     clk,
    input  wire                     rst,

    input  wire [PORTS-1:0]         request,
    input  wire [PORTS-1:0]         acknowledge,

    output wire [PORTS-1:0]         grant,
    output wire                     grant_valid,
    output wire [$clog2(PORTS)-1:0] grant_encoded
);

reg [PORTS-1:0] grant_reg = 0, grant_next;

assign grant_valid = |grant_reg;
assign grant = grant_reg;

                                                                             
reg [$clog2(PORTS)-1:0] grant_index;
integer grant_bit;
always @* begin
    grant_index = 0;
    for (grant_bit = 0; grant_bit < PORTS; grant_bit = grant_bit + 1) begin
        grant_index = grant_index | (grant_bit & {$clog2(PORTS){grant_reg[grant_bit]}});
    end
end
assign grant_encoded = grant_index;

wire request_valid;
wire [$clog2(PORTS)-1:0] request_index;
wire [PORTS-1:0] request_mask;

priority_encoder #(
    .WIDTH(PORTS),
    .LSB_HIGH_PRIORITY(ARB_LSB_HIGH_PRIORITY)
)
priority_encoder_inst (
    .input_unencoded(request),
    .output_valid(request_valid),
    .output_encoded(request_index),
    .output_unencoded()
);

reg [PORTS-1:0] mask_reg = 0, mask_next;

wire masked_request_valid;
wire [$clog2(PORTS)-1:0] masked_request_index;
wire [PORTS-1:0] masked_request_mask;

priority_encoder #(
    .WIDTH(PORTS),
    .LSB_HIGH_PRIORITY(ARB_LSB_HIGH_PRIORITY)
)
priority_encoder_masked (
    .input_unencoded(request & mask_reg),
    .output_valid(masked_request_valid),
    .output_encoded(masked_request_index),
    .output_unencoded()
);

                                                                          
wire [PORTS-1:0] masked_request = request & mask_reg;
generate
    genvar priority_bit;
    for (priority_bit = 0; priority_bit < PORTS; priority_bit = priority_bit + 1) begin : priority_mask
        if (ARB_LSB_HIGH_PRIORITY) begin : lsb_first
            if (priority_bit == 0) begin : first
                assign request_mask[priority_bit] = request[priority_bit];
                assign masked_request_mask[priority_bit] = masked_request[priority_bit];
            end else begin : following
                assign request_mask[priority_bit] = request[priority_bit] && !(|request[priority_bit-1:0]);
                assign masked_request_mask[priority_bit] = masked_request[priority_bit] && !(|masked_request[priority_bit-1:0]);
            end
        end else begin : msb_first
            if (priority_bit == PORTS-1) begin : first
                assign request_mask[priority_bit] = request[priority_bit];
                assign masked_request_mask[priority_bit] = masked_request[priority_bit];
            end else begin : following
                assign request_mask[priority_bit] = request[priority_bit] && !(|request[PORTS-1:priority_bit+1]);
                assign masked_request_mask[priority_bit] = masked_request[priority_bit] && !(|masked_request[PORTS-1:priority_bit+1]);
            end
        end
    end
endgenerate

always @* begin
    grant_next = 0;
    mask_next = mask_reg;

    if (ARB_BLOCK && !ARB_BLOCK_ACK && grant_reg & request) begin
                                                  
        grant_next = grant_reg;
    end else if (ARB_BLOCK && ARB_BLOCK_ACK && (|(grant_reg & ~acknowledge))) begin
                                                        
        grant_next = grant_reg;
    end else begin
        if (ARB_TYPE_ROUND_ROBIN) begin
            if (request_valid) begin
                if (masked_request_valid) begin
                    grant_next = masked_request_mask;
                    if (ARB_LSB_HIGH_PRIORITY) begin
                        mask_next = {PORTS{1'b1}} << (masked_request_index + 1);
                    end else begin
                        mask_next = {PORTS{1'b1}} >> (PORTS - masked_request_index);
                    end
                end else begin
                    grant_next = request_mask;
                    if (ARB_LSB_HIGH_PRIORITY) begin
                        mask_next = {PORTS{1'b1}} << (request_index + 1);
                    end else begin
                        mask_next = {PORTS{1'b1}} >> (PORTS - request_index);
                    end
                end
            end
        end else begin
            grant_next = request_mask;
        end
    end
end

always @(posedge clk) begin
    grant_reg <= grant_next;
    mask_reg <= mask_next;

    if (rst) begin
        grant_reg <= 0;
        mask_reg <= 0;
    end
end

endmodule

`resetall
