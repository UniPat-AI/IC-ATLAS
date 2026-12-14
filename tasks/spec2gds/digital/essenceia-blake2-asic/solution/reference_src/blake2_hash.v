`timescale 1ns / 1ps

                                      

                                                                     
                                                  

                                        
  
                                                                     
                                                                     
                                                                     
                                                                     
                                                                     
                                                                     
                                                                     
                                                                     
                                                                     
                                                                     
                                                                     
                                                                     
module blake2s_hash256(
	input wire         clk,
	input wire         nreset,

	input wire [5:0]   kk_i,
	input wire [5:0]   nn_i,
	input wire [63:0]  ll_i,

	input wire         block_first_i,               
	input wire         block_last_i,  
	input wire         slow_output_i,             
	
	input wire         data_v_i,
	input wire [5:0]   data_idx_i,	
	input wire [7:0]   data_i,

	output wire        ready_v_o,	
	output wire        h_v_o,
	output wire [7:0]  h_o
	);
	blake2 #( 
		.W(32),
		.R1(16),
		.R2(12),
		.R3(8),
		.R4(7),
		.R(4'd10)
		) m_hash256(
		.clk(clk),
		.nreset(nreset),

		.kk_i(kk_i),
		.nn_i(nn_i),
		.ll_i(ll_i),
		
		.block_first_i(block_first_i),
		.block_last_i(block_last_i),
		.slow_output_i(slow_output_i),
		
		.data_v_i(data_v_i),
		.data_idx_i(data_idx_i),
		.data_i(data_i),
		
		.ready_v_o(ready_v_o),
		.h_v_o(h_v_o),
		.h_o(h_o)
	);
endmodule
