//======================================================================
//
// prince_core.v
// -------------
// Prince block cipher core.
//
//
// Author: Joachim Strombergson
// Copyright (c) 2019, Assured AB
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

module prince_core(
                   input wire           clk,
                   input wire           reset_n,

                   input wire           encdec,
                   input wire           next,
                   output wire          ready,

                   input wire [127 : 0] key,

                   input wire [63 : 0]  block,
                   output wire [63 : 0] result
                  );


                                                                    
                                                 
                                                                    
  localparam CTRL_IDLE   = 3'h0;
  localparam CTRL_PIPE0  = 3'h1;
  localparam CTRL_PIPE1  = 3'h2;
  localparam CTRL_PIPE2  = 3'h3;
  localparam CTRL_UPDATE = 3'h4;

  localparam ALPHA = 64'hc0ac29b7c97c50dd;


                                                                    
                                                           
                                                                    
  reg [63 : 0] input_reg;
  reg [63 : 0] input_new;
  reg [63 : 0] k1_reg;
  reg [63 : 0] k1_new;
  reg [63 : 0] whiten_reg;
  reg [63 : 0] whiten_new;
  reg          k_we;

  reg          ready_reg;
  reg          ready_new;
  reg          ready_we;

  reg [63 : 0] state_reg;
  reg [63 : 0] state_new;
  reg          state_we;

  reg [63 : 0] r3_reg;
  reg [63 : 0] r3_new;

  reg [63 : 0] r8_mix_reg;
  reg [63 : 0] r8_mix_new;

  reg [63 : 0] mr_reg;
  reg [63 : 0] mr_new;

  reg [2 : 0]  core_ctrl_reg;
  reg [2 : 0]  core_ctrl_new;
  reg          core_ctrl_we;


                                                                    
           
                                                                    
  reg init_state;
  reg update_state;


                                                                    
                                           
                                                                    
  assign ready  = ready_reg;
  assign result = state_reg;


  //----------------------------------------------------------------
  // Internal functions.
  //----------------------------------------------------------------
//======================================================================
//
// prince_round_functions.v
// ------------------------
// Functions used in the prince core.
//
//
// Author: Joachim Strombergson
// Copyright (c) 2023, Assured AB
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

  function [3 : 0] sb(input [3 : 0] x);
    reg a, b, c, d;
    begin
      a = x[3];
      b = x[2];
      c = x[1];
      d = x[0];

                                                               
      sb[0] = (a & d & ~c) | (b & c & (~a | ~d)) |
              (~a & ~b & (~c | ~d));
      sb[1] = (~a & ~b) | (~b & ~c) | (~c & ~d);
      sb[2] = (a & b) | ((a | d) & ~c);
      sb[3] = (b & ~d) | (~a & ~c) | (a & c & ~d);
    end
  endfunction      

  function [63 : 0] s(input [63 : 0] x);
    s = {sb(x[63 : 60]), sb(x[59 : 56]),
         sb(x[55 : 52]), sb(x[51 : 48]),
         sb(x[47 : 44]), sb(x[43 : 40]),
         sb(x[39 : 36]), sb(x[35 : 32]),
         sb(x[31 : 28]), sb(x[27 : 24]),
         sb(x[23 : 20]), sb(x[19 : 16]),
         sb(x[15 : 12]), sb(x[11 : 08]),
         sb(x[07 : 04]), sb(x[03 : 00])};
  endfunction     

  function [3 : 0] isb(input [3 : 0] x);
    reg a, b, c, d;
    begin
      a = x[3];
      b = x[2];
      c = x[1];
      d = x[0];

      isb[0] = (b & c & d) | (~a & ~c) | (b & ~c & ~d) |
               (~a & ~b & ~d);
      isb[1] = (~a & ~b) | (~b & ~c) | (a & d & ~c) |
               (~a & ~c & ~d);
      isb[2] = ((b | d) & ~c) | (a & c & ~d);
      isb[3] = (b & ~a) | (b & c & ~d) | (b & d & ~c) |
               (~b & ~c & ~d);
    end
  endfunction       

  function [63 : 0] si(input [63 : 0] x);
    si = {isb(x[63 : 60]), isb(x[59 : 56]),
          isb(x[55 : 52]), isb(x[51 : 48]),
          isb(x[47 : 44]), isb(x[43 : 40]),
          isb(x[39 : 36]), isb(x[35 : 32]),
          isb(x[31 : 28]), isb(x[27 : 24]),
          isb(x[23 : 20]), isb(x[19 : 16]),
          isb(x[15 : 12]), isb(x[11 : 08]),
          isb(x[07 : 04]), isb(x[03 : 00])};
  endfunction      

  function [63 : 0] rc(input [3 : 0] round);
    begin
      case(round)
        00: rc = 64'h0000000000000000;
        01: rc = 64'h13198a2e03707344;
        02: rc = 64'ha4093822299f31d0;
        03: rc = 64'h082efa98ec4e6c89;
        04: rc = 64'h452821e638d01377;
        05: rc = 64'hbe5466cf34e90c6c;
        06: rc = 64'h7ef84f78fd955cb1;
        07: rc = 64'h85840851f1ac43aa;
        08: rc = 64'hc882d32f25323c54;
        09: rc = 64'h64a51195e0e3610d;
        10: rc = 64'hd3b5a399ca0c2399;
        11: rc = 64'hc0ac29b7c97c50dd;
        default:
          rc = 64'h0;
      endcase                
    end
  endfunction      

  function [15 : 0] mp16(input [15 : 0] b);
    reg [3 : 0] ab, cd;
    reg [3 : 0] abc, abd, acd, bcd;
    begin
                                                                    
                                                                   
      ab = b[15 : 12] ^ b[11 : 8];
      cd = b[7 : 4] ^ b[3 : 0];
      abc = ab ^ b[7 : 4];
      abd = ab ^ b[3 : 0];
      acd = cd ^ b[15 : 12];
      bcd = cd ^ b[11 : 8];

      mp16 = {bcd[3], acd[2], abd[1], abc[0],
              abc[3], bcd[2], acd[1], abd[0],
              abd[3], abc[2], bcd[1], acd[0],
              acd[3], abd[2], abc[1], bcd[0]};
    end
  endfunction        

  function [63 : 0] mp(input [63 : 0] b);
    reg [15 : 0] w0, w1, w2, w3;
    begin
      w0 = mp16(b[63 : 48]);
      w1 = mp16(b[47 : 32]);
      w2 = mp16(b[31 : 16]);
      w3 = mp16(b[15 : 0]);
                                                                    
      mp = {w0, w1[11 : 0], w1[15 : 12],
            w2[11 : 0], w2[15 : 12], w3};
    end
  endfunction      

  function [63 : 0] m(input [63 : 0] b);
    begin : m_func
      reg [63 : 0] t;
      t = mp(b);

      m = {t[63 : 60], t[43 : 40], t[23 : 20], t[03 : 00],
           t[47 : 44], t[27 : 24], t[07 : 04], t[51 : 48],
           t[31 : 28], t[11 : 08], t[55 : 52], t[35 : 32],
           t[15 : 12], t[59 : 56], t[39 : 36], t[19 : 16]};
    end
  endfunction     

  function [63 : 0] mi(input [63 : 0] b);
    begin : mi_func
      reg [63 : 0] t;

      t = {b[63 : 60], b[11 : 08], b[23 : 20], b[35 : 32],
           b[47 : 44], b[59 : 56], b[07 : 04], b[19 : 16],
           b[31 : 28], b[43 : 40], b[55 : 52], b[03 : 00],
           b[15 : 12], b[27 : 24], b[39 : 36], b[51 : 48]};

      mi = mp(t);
    end
  endfunction     

  function [63 : 0] round(input [63 : 0] b, input [63 : 0] k, input [3 : 0] n);
    begin
      round = m(s(b)) ^ rc(n) ^ k;
    end
  endfunction         

  function [63 : 0] iround(input [63 : 0] b, input [63 : 0] k, input [3 : 0] n);
    begin
      iround = si(mi(rc(n) ^ k ^ b));
    end
  endfunction          

                                                                        
                                
                                                                        


                                                                    
               
    
                                                        
                                                                
                      
                                                                    
  always @ (posedge clk or negedge reset_n)
    begin: reg_update
      if (!reset_n)
        begin
          ready_reg     <= 1'h1;
          input_reg     <= 64'h0;
          k1_reg        <= 64'h0;
          whiten_reg    <= 64'h0;
          r3_reg        <= 64'h0;
          r8_mix_reg    <= 64'h0;
          mr_reg        <= 64'h0;
          state_reg     <= 64'h0;
          core_ctrl_reg <= CTRL_IDLE;
        end
      else
        begin
                                                                   
          if (core_ctrl_reg == CTRL_PIPE0)
            r3_reg <= r3_new;

          if (core_ctrl_reg == CTRL_PIPE1)
            mr_reg <= mr_new;

          if (core_ctrl_reg == CTRL_PIPE2)
            r8_mix_reg <= r8_mix_new;

          if (ready_we)
            ready_reg <= ready_new;

          if (state_we)
            state_reg <= state_new;

          if (k_we)
            begin
              input_reg <= input_new;
              k1_reg <= k1_new;
              whiten_reg <= whiten_new;
            end

          if (core_ctrl_we)
            core_ctrl_reg <= core_ctrl_new;
        end
    end              


                                                                    
                   
    
                                      
                                                                    
  always @*
    begin : prince_core_dp

      reg [63 : 0] core_output;
      reg [63 : 0] k0;
      reg [63 : 0] kp;

      reg [63 : 0] r1;
      reg [63 : 0] r2;
      reg [63 : 0] r4;
      reg [63 : 0] r5;
      reg [63 : 0] r6;
      reg [63 : 0] r7;
      reg [63 : 0] r8;
      reg [63 : 0] r9;
      reg [63 : 0] r10;

      state_new  = 64'h0;
      state_we   = 1'h0;
      input_new  = 64'h0;
      k1_new     = 64'h0;
      whiten_new = 64'h0;
      k_we       = 1'h0;
      k0         = 64'h0;
      kp         = 64'h0;


                                                                      
                                                                         
      r1 = round(input_reg, k1_reg, 1);
      r2 = round(r1, k1_reg, 2);
      r3_new = round(r2, k1_reg, 3);

      r4 = round(r3_reg, k1_reg, 4);
      r5 = round(r4, k1_reg, 5);
      mr_new = mp(s(r5));

      r6 = iround(si(mr_reg), k1_reg, 6);
      r7 = iround(r6, k1_reg, 7);
      r8_mix_new = mi(rc(8) ^ k1_reg ^ r7);

      r8  = si(r8_mix_reg);
      r9  = iround(r8, k1_reg, 9);
      r10 = iround(r9, k1_reg, 10);
      core_output = r10 ^ whiten_reg;


      if (init_state)
        begin
          k_we      = 1'h1;

          if (encdec)
            begin
              k0 = key[127 : 64];
              kp = {k0[0], k0[63 : 2], (k0[1] ^ k0[63])};
              k1_new = key[63 : 0];
            end
          else
            begin
              kp = key[127 : 64];
              k0 = {kp[0], kp[63 : 2], (kp[1] ^ kp[63])};
              k1_new = key[63 : 0] ^ ALPHA;
            end

                                                                        
                                                                        
                                                               
          input_new = block ^ k0 ^ k1_new;
          whiten_new = kp ^ k1_new ^ ALPHA;
        end

      if (update_state)
        begin
          state_new = core_output;
          state_we  = 1'h1;
        end
    end                  


                                                                    
                     
    
                                     
                                                                    
  always @*
    begin : prince_core_ctrl
      ready_new     = 1'h0;
      ready_we      = 1'h0;
      init_state    = 1'h0;
      update_state  = 1'h0;
      core_ctrl_new = CTRL_IDLE;
      core_ctrl_we  = 1'h0;

      case (core_ctrl_reg)
        CTRL_IDLE:
          begin
            if (next)
              begin
                ready_new     = 1'h0;
                ready_we      = 1'h1;
                init_state    = 1'h1;
                core_ctrl_new = CTRL_PIPE0;
                core_ctrl_we  = 1'h1;
              end
          end

        CTRL_PIPE0:
          begin
            core_ctrl_new = CTRL_PIPE1;
            core_ctrl_we  = 1'h1;
          end

        CTRL_PIPE1:
          begin
            core_ctrl_new = CTRL_PIPE2;
            core_ctrl_we  = 1'h1;
          end

        CTRL_PIPE2:
          begin
            core_ctrl_new = CTRL_UPDATE;
            core_ctrl_we  = 1'h1;
          end

        CTRL_UPDATE:
          begin
            ready_new     = 1'h1;
            ready_we      = 1'h1;
            update_state  = 1'h1;
            core_ctrl_new = CTRL_IDLE;
            core_ctrl_we  = 1'h1;
          end

        default:
          begin
          end
      endcase                        
    end                    

endmodule               

                                                                        
                    
                                                                        
