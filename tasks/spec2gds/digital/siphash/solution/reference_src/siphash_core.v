//======================================================================
//
// siphash_core.v
// --------------
// Verilog 2001 implementation of SipHash.
// This is the internal core with wide interface.
// The core implements the round function as a one cycle, full parallel
// operation, using four sparse-prefix 64-bit adders.
//
// Note that the module name is siphash_core to allow usage of the
// same TB and wrapper as the default and tiny versions of the core.
//
//
// Copyright (c) 2012, Secworks Sweden AB
// All rights reserved.
//
// Redistribution and use in source and binary forms, with or
// without modification, are permitted provided that the following
// conditions are met:
//
// 1. Redistributions of source code must retain the above copyright
//    notice, this list of conditions and the following disclaimer.
//
// 2. Redistributions in binary form must reproduce the above copyright
//    notice, this list of conditions and the following disclaimer in
//    the documentation and/or other materials provided with the
//    distribution.
//
// THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
// "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
// LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS
// FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE
// COPYRIGHT OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT,
// INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING,
// BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
// LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
// CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT,
// STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
// ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF
// ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
//
//======================================================================

`default_nettype none

module siphash_core(
                                       
                    input wire            clk,
                    input wire            reset_n,

                    input wire            initalize,
                    input wire            compress,
                    input wire            finalize,
                    input wire            long,

                    input wire [3 : 0]    compression_rounds,
                    input wire [3 : 0]    final_rounds,
                    input wire [127 : 0]  key,
                    input wire [63 : 0]   mi,

                    output wire           ready,
                    output wire [127 : 0] siphash_word,
                    output wire           siphash_word_valid
                   );


                                                                    
                                                 
                                                                    
  localparam CTRL_IDLE         = 3'h0;
  localparam CTRL_COMP_LOOP    = 3'h1;
  localparam CTRL_COMP_END     = 3'h2;
  localparam CTRL_FINAL0_LOOP  = 3'h3;
  localparam CTRL_FINAL0_END   = 3'h4;
  localparam CTRL_FINAL1_START = 3'h5;
  localparam CTRL_FINAL1_LOOP  = 3'h6;
  localparam CTRL_FINAL1_END   = 3'h7;


                                                                    
                                                           
                                                                    
  reg [63 : 0] v0_reg;
  reg [63 : 0] v1_reg;
  reg [63 : 0] v2_reg;
  reg [63 : 0] v3_reg;

  reg [3 : 0]  loop_ctr_reg;
  reg [3 : 0]  loop_ctr_new;
  reg          loop_ctr_we;
  reg          loop_ctr_inc;
  reg          loop_ctr_rst;

  reg          ready_reg;
  reg          ready_new;
  reg          ready_we;

  reg [63 : 0] siphash_word0_reg;
  reg [63 : 0] siphash_word1_reg;
  wire [63 : 0] siphash_word_new;
  reg          siphash_word0_we;
  reg          siphash_word1_we;

  reg          siphash_valid_reg;
  reg          siphash_valid_new;
  reg          siphash_valid_we;

  reg [2 : 0]  siphash_ctrl_reg;
  reg [2 : 0]  siphash_ctrl_new;
  reg          siphash_ctrl_we;


                                                                    
           
                                                                    
  reg dp_init;
  reg dp_comp_start;
  reg dp_comp_end;
  reg dp_final0_start;
  reg dp_final1_start;
  reg dp_sipround;

  wire [63 : 0] add_0_res;
  wire [63 : 0] add_1_res;
  wire [63 : 0] add_2_res;
  wire [63 : 0] add_3_res;
  wire [63 : 0] v0_tmp;
  wire [63 : 0] v1_tmp;
  wire [63 : 0] v3_tmp;


                                                                    
                                           
                                                                    
  assign ready              = ready_reg;
  assign siphash_word       = {siphash_word1_reg, siphash_word0_reg};
  assign siphash_word_valid = siphash_valid_reg;
  assign siphash_word_new   = v0_reg ^ v1_reg ^ v2_reg ^ v3_reg;

  siphash_add64 add_0(.a(v0_reg), .b(v1_reg), .sum(add_0_res));
  siphash_add64 add_1(.a(v2_reg), .b(v3_reg), .sum(add_1_res));

  assign v0_tmp = {add_0_res[31:0], add_0_res[63:32]};
  assign v1_tmp = {v1_reg[50:0], v1_reg[63:51]} ^ add_0_res;
  assign v3_tmp = {v3_reg[47:0], v3_reg[63:48]} ^ add_1_res;

  siphash_add64 add_2(.a(v1_tmp), .b(add_1_res), .sum(add_2_res));
  siphash_add64 add_3(.a(v0_tmp), .b(v3_tmp), .sum(add_3_res));


                                                                    
               
                                                        
                                                   
                                  
                                                                    
  always @ (posedge clk)
    begin
      if (!reset_n)
        begin
                                                   
          v0_reg            <= 64'h0;
          v1_reg            <= 64'h0;
          v2_reg            <= 64'h0;
          v3_reg            <= 64'h0;
          siphash_word0_reg <= 64'h0;
          siphash_word1_reg <= 64'h0;
          ready_reg         <= 1;
          siphash_valid_reg <= 0;
          loop_ctr_reg      <= 4'h0;
          siphash_ctrl_reg  <= CTRL_IDLE;
        end
      else
        begin
          if (siphash_word0_we)
            siphash_word0_reg <= siphash_word_new;

          if (siphash_word1_we)
            siphash_word1_reg <= siphash_word_new;

          if (dp_init)
            begin
              v0_reg <= key[63:0] ^ 64'h736f6d6570736575;
              v1_reg <= key[127:64] ^ 64'h646f72616e646f6d ^
                        (long ? 64'hee : 64'h0);
              v2_reg <= key[63:0] ^ 64'h6c7967656e657261;
              v3_reg <= key[127:64] ^ 64'h7465646279746573;
            end
          else if (dp_sipround)
            begin
              v0_reg <= add_3_res;
              v1_reg <= {v1_tmp[46:0], v1_tmp[63:47]} ^ add_2_res;
              v2_reg <= {add_2_res[31:0], add_2_res[63:32]};
              v3_reg <= {v3_tmp[42:0], v3_tmp[63:43]} ^ add_3_res;
            end
          else
            begin
                                                                          
              if (dp_comp_end)
                v0_reg <= v0_reg ^ mi;
              if (dp_final1_start)
                v1_reg <= v1_reg ^ 64'hdd;
              if (dp_final0_start)
                v2_reg <= v2_reg ^ (long ? 64'hee : 64'hff);
              if (dp_comp_start)
                v3_reg <= v3_reg ^ mi;
            end

          if (ready_we)
            ready_reg <= ready_new;

          if (siphash_valid_we)
            siphash_valid_reg <= siphash_valid_new;

          if (loop_ctr_we)
            loop_ctr_reg <= loop_ctr_new;

          if (siphash_ctrl_we)
            siphash_ctrl_reg <= siphash_ctrl_new;
        end
    end              


                                                                    
             
                                                       
                                   
                                                                    
  always @*
    begin : loop_ctr
      loop_ctr_new = 0;
      loop_ctr_we  = 0;

      if (loop_ctr_rst)
        loop_ctr_we  = 1;

      if (loop_ctr_inc)
        begin
          loop_ctr_new = loop_ctr_reg + 4'h1;
          loop_ctr_we  = 1;
        end
    end            


                                                                    
                     
                                                                
                                                                    
  always @*
    begin : siphash_ctrl_fsm
      loop_ctr_rst      = 0;
      loop_ctr_inc      = 0;
      dp_init           = 0;
      dp_comp_start     = 0;
      dp_comp_end       = 0;
      dp_final0_start   = 0;
      dp_final1_start   = 0;
      dp_sipround       = 0;
      ready_new         = 0;
      ready_we          = 0;
      siphash_word0_we  = 0;
      siphash_word1_we  = 0;
      siphash_valid_new = 0;
      siphash_valid_we  = 0;
      siphash_ctrl_new  = CTRL_IDLE;
      siphash_ctrl_we   = 0;

      case (siphash_ctrl_reg)
        CTRL_IDLE:
          begin
            if (initalize)
              begin
                dp_init           = 1;
                siphash_valid_new = 0;
                siphash_valid_we  = 1;
              end

            else if (compress)
              begin
                loop_ctr_rst     = 1;
                ready_new        = 0;
                ready_we         = 1;
                dp_comp_start    = 1;
                siphash_ctrl_new = CTRL_COMP_LOOP;
                siphash_ctrl_we  = 1;
              end

            else if (finalize)
              begin
                loop_ctr_rst      = 1;
                ready_new         = 0;
                ready_we          = 1;
                dp_final0_start   = 1;
                siphash_ctrl_new  = CTRL_FINAL0_LOOP;
                siphash_ctrl_we   = 1;
              end
          end

        CTRL_COMP_LOOP:
          begin
            loop_ctr_inc = 1;
            dp_sipround  = 1;
            if (loop_ctr_reg == (compression_rounds - 1))
              begin
                siphash_ctrl_new  = CTRL_COMP_END;
                siphash_ctrl_we   = 1;
              end
          end

        CTRL_COMP_END:
          begin
            ready_new        = 1;
            ready_we         = 1;
            dp_comp_end      = 1;
            siphash_ctrl_new = CTRL_IDLE;
            siphash_ctrl_we  = 1;
          end

        CTRL_FINAL0_LOOP:
          begin
            loop_ctr_inc = 1;
            dp_sipround  = 1;
            if (loop_ctr_reg == (final_rounds - 1))
              begin
                if (long)
                  begin
                    siphash_ctrl_new  = CTRL_FINAL1_START;
                    siphash_ctrl_we   = 1;
                  end
                else
                  begin
                    siphash_ctrl_new  = CTRL_FINAL0_END;
                    siphash_ctrl_we   = 1;
                  end
              end
          end

        CTRL_FINAL0_END:
          begin
            ready_new         = 1;
            ready_we          = 1;
            siphash_word0_we  = 1;
            siphash_valid_new = 1;
            siphash_valid_we  = 1;
            siphash_ctrl_new  = CTRL_IDLE;
            siphash_ctrl_we   = 1;
          end

        CTRL_FINAL1_START:
          begin
            siphash_word0_we = 1;
            loop_ctr_rst     = 1;
            dp_final1_start  = 1;
            siphash_ctrl_new = CTRL_FINAL1_LOOP;
            siphash_ctrl_we  = 1;
          end

        CTRL_FINAL1_LOOP:
          begin
            loop_ctr_inc = 1;
            dp_sipround  = 1;
            if (loop_ctr_reg == (final_rounds - 1))
              begin
                siphash_ctrl_new  = CTRL_FINAL1_END;
                siphash_ctrl_we   = 1;
              end
          end

        CTRL_FINAL1_END:
          begin
            ready_new         = 1;
            ready_we          = 1;
            siphash_word1_we  = 1;
            siphash_valid_new = 1;
            siphash_valid_we  = 1;
            siphash_ctrl_new  = CTRL_IDLE;
            siphash_ctrl_we   = 1;
          end

        default:
          begin
          end
      endcase                           
    end                    
endmodule                


                                                                      
                                                                       
                                                                
                                                                      
module siphash_add64(
                     input wire [63 : 0] a,
                     input wire [63 : 0] b,
                     output wire [63 : 0] sum
                    );
  wire [15 : 0] group_p [0 : 4];
  wire [15 : 0] group_g [0 : 4];

  genvar nibble;
  genvar level;
  genvar node;
  generate
    for (nibble = 0; nibble < 16; nibble = nibble + 1)
      begin : carry_group
        wire [3 : 0] p;
        wire [3 : 0] g;
        wire [3 : 0] c;
        wire g10;
        wire g210;
        wire carry_in;

        assign p = a[4*nibble +: 4] | b[4*nibble +: 4];
        assign g = a[4*nibble +: 4] & b[4*nibble +: 4];
        assign g10 = g[1] | (p[1] & g[0]);
        assign g210 = g[2] | (p[2] & g10);
        assign group_p[0][nibble] = &p;
        assign group_g[0][nibble] = g[3] | (p[3] & g210);

        if (nibble == 0)
          assign carry_in = 1'b0;
        else
          assign carry_in = group_g[4][nibble - 1];

        assign c[0] = carry_in;
        assign c[1] = g[0] | (p[0] & carry_in);
        assign c[2] = g10 | ((&p[1:0]) & carry_in);
        assign c[3] = g210 | ((&p[2:0]) & carry_in);
        assign sum[4*nibble +: 4] = a[4*nibble +: 4] ^
                                    b[4*nibble +: 4] ^ c;
      end

                                                                  
    for (level = 0; level < 4; level = level + 1)
      begin : prefix_level
        for (node = 0; node < 16; node = node + 1)
          begin : prefix_node
            if ((node % (2 << level)) >= (1 << level))
              begin : combine
                localparam integer LOWER =
                  (node / (2 << level)) * (2 << level) + (1 << level) - 1;
                assign group_g[level + 1][node] = group_g[level][node] |
                  (group_p[level][node] & group_g[level][LOWER]);
                assign group_p[level + 1][node] =
                  group_p[level][node] & group_p[level][LOWER];
              end
            else
              begin : pass_through
                assign group_g[level + 1][node] = group_g[level][node];
                assign group_p[level + 1][node] = group_p[level][node];
              end
          end
      end
  endgenerate
endmodule                 

                                                                        
                     
                                                                        
