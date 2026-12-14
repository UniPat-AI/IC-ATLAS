//======================================================================
//
// chacha_core.v
// --------------
// Verilog 2001 implementation of the stream cipher ChaCha.
// This is the internal core with wide interfaces.
//
//
// Copyright (c) 2013 Secworks Sweden AB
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

module chacha_core(
                   input wire            clk,
                   input wire            reset_n,

                   input wire            init,
                   input wire            next,

                   input wire [255 : 0]  key,
                   input wire            keylen,
                   input wire [63 : 0]   iv,
                   input wire [63 : 0]   ctr,
                   input wire [4 : 0]    rounds,

                   input wire [511 : 0]  data_in,

                   output wire           ready,

                   output wire [511 : 0] data_out,
                   output wire           data_out_valid
                  );


  localparam CTRL_IDLE     = 3'd0;
  localparam CTRL_START    = 3'd1;
  localparam CTRL_INIT     = 3'd2;
  localparam CTRL_ROUNDS   = 3'd3;
  localparam CTRL_FINALIZE = 3'd4;
  localparam CTRL_DONE     = 3'd5;

  function [31 : 0] l2b(input [31 : 0] op);
    begin
      l2b = {op[7 : 0], op[15 : 8], op[23 : 16], op[31 : 24]};
    end
  endfunction

  reg [2 : 0]   ctrl_reg;
  reg           init_pending_reg;
  reg [4 : 0]   rounds_left_reg;
  reg           ready_reg;
  reg           valid_reg;
  reg [31 : 0]  block0_ctr_reg;
  reg [31 : 0]  block1_ctr_reg;
  reg [255 : 0] key_reg;
  reg [63 : 0]  iv_reg;
  reg           keylen_reg;
  reg [31 : 0]  state_reg [0 : 15];
  reg [511 : 0] data_out_reg;

  wire [31 : 0] init_word [0 : 15];
  wire [31 : 0] qr_word [0 : 15];
  wire [511 : 0] final_block;
  wire accept_command;
  wire finish;

  assign ready = ready_reg;
  assign data_out_valid = valid_reg;
  assign data_out = data_out_reg;
  assign finish = (ctrl_reg == CTRL_FINALIZE);

                                                                      
                                                                       
  assign accept_command = ((ctrl_reg == CTRL_IDLE) && init) ||
                          (((ctrl_reg == CTRL_DONE) || finish) &&
                           (init || next));

  assign init_word[0] = 32'h61707865;
  assign init_word[1] = keylen_reg ? 32'h3320646e : 32'h3120646e;
  assign init_word[2] = keylen_reg ? 32'h79622d32 : 32'h79622d36;
  assign init_word[3] = 32'h6b206574;
  assign init_word[12] = block0_ctr_reg;
  assign init_word[13] = block1_ctr_reg;
  assign init_word[14] = l2b(iv_reg[63 : 32]);
  assign init_word[15] = l2b(iv_reg[31 : 0]);

  genvar key_word;
  generate
    for (key_word = 0; key_word < 8; key_word = key_word + 1)
      begin : key_words
        assign init_word[4 + key_word] =
            l2b(key_reg[255 - 32 * key_word -: 32]);
      end
  endgenerate

  genvar lane;
  generate
    for (lane = 0; lane < 4; lane = lane + 1)
      begin : quarterrounds
        chacha_qr qr(
                     .a(state_reg[lane]),
                     .b(state_reg[4 + lane]),
                     .c(state_reg[8 + lane]),
                     .d(state_reg[12 + lane]),
                     .a_prim(qr_word[lane]),
                     .b_prim(qr_word[4 + lane]),
                     .c_prim(qr_word[8 + lane]),
                     .d_prim(qr_word[12 + lane])
                    );
      end
  endgenerate

                                                            
                                                            
                                                                     
  genvar word_index;
  generate
    for (word_index = 0; word_index < 16; word_index = word_index + 1)
      begin : state_words
        localparam integer ROW = word_index / 4;
        localparam integer COL = word_index % 4;
        localparam integer SOURCE = 4 * ROW + ((ROW + 4 - COL) % 4);
        wire [31 : 0] final_operand;
        wire [31 : 0] final_sum;

        always @(posedge clk)
          begin
            if (!reset_n)
              state_reg[word_index] <= 32'h0;
            else if (ctrl_reg == CTRL_INIT)
              state_reg[word_index] <= init_word[word_index];
            else if (ctrl_reg == CTRL_ROUNDS)
              state_reg[word_index] <= qr_word[SOURCE];
          end

                                                                          
        assign final_operand = state_reg[word_index] & {32{finish}};
        assign final_sum = init_word[word_index] + final_operand;
        assign final_block[511 - 32 * word_index -: 32] = l2b(final_sum);
      end
  endgenerate

                                                                           
                                                                           
                                                                  
  always @(posedge clk)
    begin
      if (!reset_n)
        begin
          key_reg <= 256'h0;
          iv_reg <= 64'h0;
          keylen_reg <= 1'b0;
          block0_ctr_reg <= 32'h0;
          block1_ctr_reg <= 32'h0;
          data_out_reg <= 512'h0;
        end
      else
        begin
          if (ctrl_reg == CTRL_START)
            begin
              key_reg[255 : 128] <= key[255 : 128];
              key_reg[127 : 0] <= keylen ? key[127 : 0] : key[255 : 128];
              iv_reg <= iv;
              keylen_reg <= keylen;
              data_out_reg <= data_in;

              if (init_pending_reg)
                begin
                  block0_ctr_reg <= ctr[31 : 0];
                  block1_ctr_reg <= ctr[63 : 32];
                end
              else
                begin
                  block0_ctr_reg <= block0_ctr_reg + 32'd1;
                  if (block0_ctr_reg == 32'hffffffff)
                    block1_ctr_reg <= block1_ctr_reg + 32'd1;
                end
            end
          else if (finish)
            data_out_reg <= data_out_reg ^ final_block;
        end
    end

                                                                          
                                                                   
  always @(posedge clk)
    begin
      if (!reset_n)
        begin
          ctrl_reg <= CTRL_IDLE;
          init_pending_reg <= 1'b0;
          rounds_left_reg <= 5'd0;
          ready_reg <= 1'b1;
          valid_reg <= 1'b0;
        end
      else
        begin
          case (ctrl_reg)
            CTRL_START:
              begin
                ready_reg <= 1'b0;
                valid_reg <= 1'b0;
                rounds_left_reg <= (rounds[4 : 1] == 4'd0) ?
                                   5'd2 : {rounds[4 : 1], 1'b0};
                ctrl_reg <= CTRL_INIT;
              end

            CTRL_INIT:
              ctrl_reg <= CTRL_ROUNDS;

            CTRL_ROUNDS:
              begin
                rounds_left_reg <= rounds_left_reg - 5'd1;
                if (rounds_left_reg == 5'd1)
                  ctrl_reg <= CTRL_FINALIZE;
              end

            CTRL_FINALIZE:
              begin
                ready_reg <= 1'b1;
                valid_reg <= 1'b1;
                ctrl_reg <= CTRL_DONE;
              end

            default:
              begin
              end
          endcase

          if (accept_command)
            begin
              init_pending_reg <= init;
              ctrl_reg <= CTRL_START;
            end
        end
    end
endmodule               

                                                                        
                    
                                                                        
