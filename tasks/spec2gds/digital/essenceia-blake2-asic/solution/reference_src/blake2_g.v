`timescale 1ns / 1ps

module right_rot #(
	parameter ROT_I=32,
	parameter W=64
	)
	(
	input wire  [W-1:0] data_i,
	output wire [W-1:0] data_o
	);
	assign data_o[W-1:0] = { data_i[ROT_I-1:0], data_i[W-1:ROT_I]};
endmodule

module adder_3way #(
	parameter W=64
	)
	(
	input wire [W-1:0] x0_i,
	input wire [W-1:0] x1_i,
	input wire [W-1:0] x2_i,
	
	output wire [W-1:0] y_o
	);
	wire [W-1:0] sum_bits;
	wire [W-1:0] carry_bits;

	                                                                     
	assign sum_bits = x0_i ^ x1_i ^ x2_i;
	assign carry_bits = (x0_i & x1_i) | ((x0_i ^ x1_i) & x2_i);
	assign y_o = sum_bits + (carry_bits << 1);
endmodule

                                                
         
                                              
                                        
                                              
                                        
                                              
                                        
                                              
                                        
         
                           
         
                     
module G #(
	parameter W=32,
	parameter R1=16,
	parameter R2=12,
	parameter R3=8,
	parameter R4=7,
	parameter IDX_W = 3
	)(
	input wire clk,
	
	input  wire [IDX_W-1:0] g_idx_i,
	output wire [IDX_W-1:0] g_idx_o,

	input wire [W-1:0]  a_i,
	input wire [W-1:0]  b_i,
	input wire [W-1:0]  c_i,
	input wire [W-1:0]  d_i,
	input wire [W-1:0]  x_i,
	input wire [W-1:0]  y_i,

	output wire [W-1:0] a_o,
	output wire [W-1:0] b_o,
	output wire [W-1:0] c_o,
	output wire [W-1:0] d_o
	);
	wire [W-1:0] a0;
	wire [W-1:0] b0;
	wire [W-1:0] c0;
	wire [W-1:0] d0;

	reg [IDX_W-1:0] g_idx_q;
	reg [W-1:0] a_q;
	reg [W-1:0] b_q;
	reg [W-1:0] c_q;
	reg [W-1:0] d_q;
	reg [W-1:0] y_q;

	                                     
	adder_3way #(.W(W)) m_add_0(
		.x0_i(a_i),
		.x1_i(b_i),
		.x2_i(x_i),
		.y_o(a0)
	);

	                               
	right_rot #(R1 , W) m_rot_0
	(
		.data_i((d_i ^ a0)),
		.data_o(d0)
	);
	                                     
	assign c0 = c_i + d0;

	                                                                  
	always @(posedge clk) begin
		g_idx_q <= g_idx_i;
		a_q <= a0;
		b_q <= b_i;
		c_q <= c0;
		d_q <= d0;
		y_q <= y_i;
	end
	
	                               
	right_rot #(R2 , W) m_rot_1
	(
		.data_i((b_q ^ c_q)),
		.data_o(b0)
	);
	                                     
	adder_3way #(.W(W)) m_add_1
	(
		.x0_i(a_q),
		.x1_i(b0),
		.x2_i(y_q),
		.y_o(a_o)
	);
	                               
	right_rot #(R3 , W) m_rot_2
	(
		.data_i((d_q ^ a_o)),
		.data_o(d_o)
	);

	                                     
	assign c_o = c_q + d_o;

	                               
	right_rot #(R4 , W) m_rot_3
	(
		.data_i((b0 ^ c_o)),
		.data_o(b_o)
	);

	assign g_idx_o = g_idx_q;
endmodule 
