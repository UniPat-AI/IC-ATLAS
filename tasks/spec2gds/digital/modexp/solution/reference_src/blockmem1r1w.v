//======================================================================
//
// blockmem1rw1.v
// --------------
// Synchronous block memory with one read and one write port.
// The data size is the same for both read and write operations.
//
// The memory is used in the modexp core.
//
//
// Author: Joachim Strombergson
// Copyright (c) 2015, NORDUnet A/S All rights reserved.
//
// Redistribution and use in source and binary forms, with or without
// modification, are permitted provided that the following conditions are
// met:
// - Redistributions of source code must retain the above copyright notice,
//   this list of conditions and the following disclaimer.
//
// - Redistributions in binary form must reproduce the above copyright
//   notice, this list of conditions and the following disclaimer in the
//   documentation and/or other materials provided with the distribution.
//
// - Neither the name of the NORDUnet nor the names of its contributors may
//   be used to endorse or promote products derived from this software
//   without specific prior written permission.
//
// THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS
// IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED
// TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A
// PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
// HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
// SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED
// TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR
// PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
// LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
// NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
// SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
//
//======================================================================

module blockmem1r1w(
                    input wire           clk,

                    input wire  [07 : 0] read_addr,
                    output wire [31 : 0] read_data,

                    input wire           wr,
                    input wire  [07 : 0] write_addr,
                    input wire  [31 : 0] write_data
                   );

                                                                
  reg [31 : 0] mem [0 : 15];
  reg [31 : 0] tmp_read_data;
  wire [31 : 0] selected_word [0 : 15];
  wire [31 : 0] read_group [0 : 3];

  genvar word_idx;
  genvar group_idx;

                                                                         
                                                                         
  generate
    for (word_idx = 0; word_idx < 16; word_idx = word_idx + 1)
      begin : read_decode
        localparam [7 : 0] WORD_ADDR = word_idx;
        assign selected_word[word_idx] =
          mem[word_idx] & {32{read_addr == WORD_ADDR}};
      end

    for (group_idx = 0; group_idx < 4; group_idx = group_idx + 1)
      begin : read_reduce
        assign read_group[group_idx] = selected_word[4 * group_idx]
                                    | selected_word[4 * group_idx + 1]
                                    | selected_word[4 * group_idx + 2]
                                    | selected_word[4 * group_idx + 3];
      end
  endgenerate

  assign read_data = tmp_read_data;

  always @ (posedge clk)
    begin : reg_mem
      if (wr && (write_addr[7 : 4] == 4'b0))
        mem[write_addr[3 : 0]] <= write_data;

                                                                               
      tmp_read_data <= read_group[0] | read_group[1]
                     | read_group[2] | read_group[3];
    end

endmodule                

                                                                        
                     
                                                                        
