/*

Copyright (c) 2014-2018 Alex Forencich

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

  
                          
   
module priority_encoder #
(
    parameter WIDTH = 4,
                                  
    parameter LSB_PRIORITY = "LOW"
)
(
    input  wire [WIDTH-1:0]         input_unencoded,
    output wire                     output_valid,
    output wire [$clog2(WIDTH)-1:0] output_encoded,
    output wire [WIDTH-1:0]         output_unencoded
);

                     
parameter W1 = 2**$clog2(WIDTH);
parameter W2 = W1/2;

generate
    if (WIDTH == 1) begin
                    
        assign output_valid = input_unencoded;
        assign output_encoded = 0;
        assign output_unencoded = 1'b1;
    end else if (WIDTH == 2) begin
                                       
        assign output_valid = |input_unencoded;
        if (LSB_PRIORITY == "LOW") begin
            assign output_encoded = input_unencoded[1];
            assign output_unencoded = {input_unencoded[1], ~input_unencoded[1]};
        end else begin
            assign output_encoded = ~input_unencoded[0];
            assign output_unencoded = {~input_unencoded[0], input_unencoded[0]};
        end
    end else begin
                                                                  
                                                       
        wire [$clog2(W2)-1:0] out1, out2;
        wire [W2-1:0] single1, single2;
        wire valid1, valid2;
        priority_encoder #(
            .WIDTH(W2),
            .LSB_PRIORITY(LSB_PRIORITY)
        )
        priority_encoder_inst1 (
            .input_unencoded(input_unencoded[W2-1:0]),
            .output_valid(valid1),
            .output_encoded(out1),
            .output_unencoded(single1)
        );
        priority_encoder #(
            .WIDTH(W2),
            .LSB_PRIORITY(LSB_PRIORITY)
        )
        priority_encoder_inst2 (
            .input_unencoded({{W1-WIDTH{1'b0}}, input_unencoded[WIDTH-1:W2]}),
            .output_valid(valid2),
            .output_encoded(out2),
            .output_unencoded(single2)
        );
                                                                     
        assign output_valid = valid1 | valid2;
        if (LSB_PRIORITY == "LOW") begin
            assign output_encoded = valid2 ? {1'b1, out2} : {1'b0, out1};
            assign output_unencoded = valid2 ?
                {single2[WIDTH-W2-1:0], {W2{1'b0}}} :
                {{(WIDTH-W2){1'b0}}, single1};
        end else begin
            assign output_encoded = valid1 ? {1'b0, out1} : {1'b1, out2};
            assign output_unencoded = valid1 ?
                {{(WIDTH-W2){1'b0}}, single1} :
                {single2[WIDTH-W2-1:0], {W2{1'b0}}};
        end
    end
endgenerate

endmodule
