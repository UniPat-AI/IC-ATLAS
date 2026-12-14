/*

Copyright (c) 2015 Alex Forencich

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

  
                         
   
module sine_dds_lut #
(
    parameter OUTPUT_WIDTH = 16,
    parameter INPUT_WIDTH = OUTPUT_WIDTH+2
)
(
    input  wire                    clk,
    input  wire                    rst,

      
                             
       
    input  wire [INPUT_WIDTH-1:0]  input_phase_tdata,
    input  wire                    input_phase_tvalid,
    output wire                    input_phase_tready,

      
                               
       
    output wire [OUTPUT_WIDTH-1:0] output_sample_i_tdata,
    output wire [OUTPUT_WIDTH-1:0] output_sample_q_tdata,
    output wire                    output_sample_tvalid,
    input  wire                    output_sample_tready
);

                                                                       
                                                                     
                                                                      
                                                                      
reg [47:0] octant_lut [0:63];

initial begin
    octant_lut[ 0] = 48'h0001ffff2402;
    octant_lut[ 1] = 48'h0325fff72408;
    octant_lut[ 2] = 48'h0649ffd7240c;
    octant_lut[ 3] = 48'h096dffa72411;
    octant_lut[ 4] = 48'h0c91ff632217;
    octant_lut[ 5] = 48'h0fb3ff07221b;
    octant_lut[ 6] = 48'h12d5fe9b2220;
    octant_lut[ 7] = 48'h15f7fe1b2225;
    octant_lut[ 8] = 48'h1919fd87202a;
    octant_lut[ 9] = 48'h1c39fcdf1e2e;
    octant_lut[10] = 48'h1f57fc271e34;
    octant_lut[11] = 48'h2275fb571c39;
    octant_lut[12] = 48'h2591fa731a3d;
    octant_lut[13] = 48'h28abf97f1a42;
    octant_lut[14] = 48'h2bc5f8771848;
    octant_lut[15] = 48'h2eddf757164c;
    octant_lut[16] = 48'h31f3f6271250;
    octant_lut[17] = 48'h3505f4e71256;
    octant_lut[18] = 48'h3817f38f105b;
    octant_lut[19] = 48'h3b27f2230e5f;
    octant_lut[20] = 48'h3e35f0a70a64;
    octant_lut[21] = 48'h413fef170869;
    octant_lut[22] = 48'h4447ed73066e;
    octant_lut[23] = 48'h474debbb0472;
    octant_lut[24] = 48'h4a51e9f30077;
    octant_lut[25] = 48'h4d51e816fc7c;
    octant_lut[26] = 48'h504de626fa80;
    octant_lut[27] = 48'h5347e426f885;
    octant_lut[28] = 48'h563fe212f48a;
    octant_lut[29] = 48'h5933dfeaf08f;
    octant_lut[30] = 48'h5c23ddaeec93;
    octant_lut[31] = 48'h5f0fdb62e897;
    octant_lut[32] = 48'h61f7d906e69c;
    octant_lut[33] = 48'h64ddd696e2a1;
    octant_lut[34] = 48'h67bfd412dca5;
    octant_lut[35] = 48'h6a9bd17edaaa;
    octant_lut[36] = 48'h6d75ced6d4ae;
    octant_lut[37] = 48'h7049cc1ed0b3;
    octant_lut[38] = 48'h7319c952ccb7;
    octant_lut[39] = 48'h75e5c676c8bb;
    octant_lut[40] = 48'h78adc38ac4c0;
    octant_lut[41] = 48'h7b71c08abec4;
    octant_lut[42] = 48'h7e2fbd7ab8c8;
    octant_lut[43] = 48'h80e7ba5ab6cd;
    octant_lut[44] = 48'h839db726aed1;
    octant_lut[45] = 48'h864bb3e2aad5;
    octant_lut[46] = 48'h88f5b08ea6d9;
    octant_lut[47] = 48'h8b9bad2a9edd;
    octant_lut[48] = 48'h8e39a9b69ae2;
    octant_lut[49] = 48'h90d3a62e96e5;
    octant_lut[50] = 48'h9369a29a8eea;
    octant_lut[51] = 48'h95f79ef288ed;
    octant_lut[52] = 48'h987f9b3e84f2;
    octant_lut[53] = 48'h9b0397767cf5;
    octant_lut[54] = 48'h9d7f93a278fa;
    octant_lut[55] = 48'h9ff78fba70fd;
    octant_lut[56] = 48'ha2678bc66b01;
    octant_lut[57] = 48'ha4d187c26705;
    octant_lut[58] = 48'ha73783ae5d08;
    octant_lut[59] = 48'ha9937f8e590c;
    octant_lut[60] = 48'habeb7b5e5110;
    octant_lut[61] = 48'hae3b771e4b14;
    octant_lut[62] = 48'hb08572ce4517;
    octant_lut[63] = 48'hb2c96e723d1a;
end

reg [17:0] phase_reg_1 = 0;
wire mirror = phase_reg_1[15];
wire [5:0] address = phase_reg_1[14:9] ^ {6{mirror}};
wire [8:0] folded_fraction = phase_reg_1[8:0] ^ {9{mirror}};

reg [47:0] coefficients_reg_2 = 0;
reg [9:0] fraction_reg_2 = 0;
                                                              
reg [2:0] orientation_reg_2 = 0;
reg [2:0] orientation_reg_3 = 0;
reg [2:0] orientation_reg_4 = 0;
wire [8:0] sine_delta = coefficients_reg_2[17:9];
wire [8:0] cosine_delta = coefficients_reg_2[8:0];

wire [13:0] sine_product_low = sine_delta * fraction_reg_2[4:0];
wire [13:0] cosine_product_low = cosine_delta * fraction_reg_2[4:0];
wire [13:0] sine_product_high = sine_delta * fraction_reg_2[9:5];
wire [13:0] cosine_product_high = cosine_delta * fraction_reg_2[9:5];

reg [14:0] sine_base_reg_3 = 0, cosine_base_reg_3 = 0;
reg [8:0] sine_low_reg_3 = 0, cosine_low_reg_3 = 0;
reg [12:0] sine_high_reg_3 = 0, cosine_high_reg_3 = 0;

                                            
                                                                     
wire [12:0] sine_correction_sum =
    sine_high_reg_3 + {4'b0, sine_low_reg_3} + 13'd8;
wire [12:0] cosine_correction_sum =
    cosine_high_reg_3 + {4'b0, cosine_low_reg_3} + 13'd8;

reg [14:0] sine_base_reg_4 = 0, cosine_base_reg_4 = 0;
reg [8:0] sine_correction_reg_4 = 0, cosine_correction_reg_4 = 0;
wire [14:0] sine_magnitude =
    sine_base_reg_4 + {6'b0, sine_correction_reg_4};
wire [14:0] cosine_magnitude =
    cosine_base_reg_4 - {6'b0, cosine_correction_reg_4};

reg [14:0] i_magnitude_reg_5 = 0, q_magnitude_reg_5 = 0;
reg i_negative_reg_5 = 0, q_negative_reg_5 = 0;
reg [15:0] sample_i_reg = 0, sample_q_reg = 0;

assign input_phase_tready = output_sample_tready;
assign output_sample_i_tdata = sample_i_reg;
assign output_sample_q_tdata = sample_q_reg;
assign output_sample_tvalid = input_phase_tvalid;

always @(posedge clk) begin
                                                                           
                                                                          
                                                                          
    if (input_phase_tready & input_phase_tvalid) begin
                                                      
        phase_reg_1 <= input_phase_tdata - 18'd128;

                                                                         
                                                                     
        coefficients_reg_2 <= octant_lut[address];
        fraction_reg_2 <= {1'b0, folded_fraction} + {9'b0, mirror};
        orientation_reg_2 <= {phase_reg_1[16] ^ mirror,
                              phase_reg_1[17] ^ phase_reg_1[16],
                              phase_reg_1[17]};

                                                                
        sine_base_reg_3 <= coefficients_reg_2[47:33];
        cosine_base_reg_3 <= coefficients_reg_2[32:18];
        sine_low_reg_3 <= sine_product_low[13:5];
        cosine_low_reg_3 <= cosine_product_low[13:5];
        sine_high_reg_3 <= sine_product_high[12:0];
        cosine_high_reg_3 <= cosine_product_high[12:0];
        orientation_reg_3 <= orientation_reg_2;

                                                                  
        sine_base_reg_4 <= sine_base_reg_3;
        cosine_base_reg_4 <= cosine_base_reg_3;
        sine_correction_reg_4 <= sine_correction_sum[12:4];
        cosine_correction_reg_4 <= cosine_correction_sum[12:4];
        orientation_reg_4 <= orientation_reg_3;

                                                                   
        i_magnitude_reg_5 <= orientation_reg_4[2] ? sine_magnitude : cosine_magnitude;
        q_magnitude_reg_5 <= orientation_reg_4[2] ? cosine_magnitude : sine_magnitude;
        i_negative_reg_5 <= orientation_reg_4[1];
        q_negative_reg_5 <= orientation_reg_4[0];

                                                                           
        sample_i_reg <= ({1'b0, i_magnitude_reg_5} ^ {16{i_negative_reg_5}})
                        + {15'b0, i_negative_reg_5};
        sample_q_reg <= ({1'b0, q_magnitude_reg_5} ^ {16{q_negative_reg_5}})
                        + {15'b0, q_negative_reg_5};
    end
end

endmodule
