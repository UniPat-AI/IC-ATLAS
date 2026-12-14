                                                   
  
                                                                               
                                                                             
                                                                          
                                                                                
                                        
  
                                                                           
                                                                           
                                                                  
               
                                     
                                                                              
                                                          
                                                                   
                                           
                                                                       
                                                         
                                                         
                                                        
                                                             

module prince(
              input  wire          clk,
              input  wire          reset_n,
              input  wire          cs,
              input  wire          we,
              input  wire  [7 : 0] address,
              input  wire  [31 : 0] write_data,
              output wire  [31 : 0] read_data
             );

  localparam K = 4;                                                
  localparam N = 12 / K;              

  reg  [127 : 0] key_reg;
  reg  [63 : 0]  block_reg;
  reg            encdec_reg;
  reg  [63 : 0]  state_reg;
  reg            busy_reg;
  reg  [3 : 0]   stage_reg;

  wire wr     = cs & we & ~busy_reg;
  wire st_req = cs & we & (address == 8'h08) & write_data[0];
  wire start  = st_req & ~busy_reg;
  wire last   = (stage_reg == N - 1);

                                                                    
                         
                                                                    
  always @(posedge clk or negedge reset_n) begin
    if (!reset_n) begin
      key_reg    <= 128'h0;
      block_reg  <= 64'h0;
      encdec_reg <= 1'b0;
    end else begin
      if (wr & (address == 8'h10)) key_reg[31:0]    <= write_data;
      if (wr & (address == 8'h11)) key_reg[63:32]   <= write_data;
      if (wr & (address == 8'h12)) key_reg[95:64]   <= write_data;
      if (wr & (address == 8'h13)) key_reg[127:96]  <= write_data;
      if (wr & (address == 8'h20)) block_reg[31:0]  <= write_data;
      if (wr & (address == 8'h21)) block_reg[63:32] <= write_data;
      if (wr & (address == 8'h0a)) encdec_reg       <= write_data[0];
    end
  end

                                                                    
             
                                                                    
  always @(posedge clk or negedge reset_n) begin
    if (!reset_n) begin
      busy_reg  <= 1'b0;
      stage_reg <= 4'd0;
    end else begin
      if (start) begin
        busy_reg  <= 1'b1;
        stage_reg <= 4'd1;
      end else if (busy_reg) begin
        if (last) begin
          busy_reg  <= 1'b0;
          stage_reg <= 4'd0;
        end else begin
          stage_reg <= stage_reg + 4'd1;
        end
      end
    end
  end

                                                                    
          
                                                                    
  localparam [63:0] ALPHA = 64'hc0ac29b7c97c50dd;

  wire [63:0] k0  = key_reg[127:64];
  wire [63:0] k1  = key_reg[63:0];
  wire [63:0] k0p = {k0[0], k0[63:2], k0[1] ^ k0[63]};
  wire [63:0] k0w = encdec_reg ? k0  : k0p;
  wire [63:0] k0f = encdec_reg ? k0p : k0;
                                                                          
                                                                            
                         
  wire        act = st_req | busy_reg;
  wire [63:0] k1r = k1 ^ (encdec_reg ? 64'h0 : ALPHA);
  wire [63:0] k1d = k1r & {64{act}};
  wire [63:0] k1f = srinv(k1d);                                           
  wire [63:0] k1b = colrev(mprime(srinv(k1d)));                           

                                                                    
                                                     
                                                                    
  wire [63:0] init = srinv(block_reg ^ k0w ^ k1r);

                                                                             
                                                                               
                                                                            
  wire [63:0] x [0:K];
  assign x[0] = state_reg;

  genvar j;
  generate
    for (j = 0; j < K; j = j + 1) begin : g_slot
      wire [3:0] p = stage_reg * K + j;                                                 
      wire is_f = (p >= 1) && (p <= 5);
      wire is_m = (p == 6);
      wire is_b = (p >= 7);
      wire inv  = (p >= 6);
      wire [63:0] t   = mprime(sr(x[j]));
      wire [63:0] tm  = is_m ? colrev(t) : t;
      wire [63:0] lin;
      if (j == 0) begin : g_first
        assign lin = busy_reg ? tm : (init & {64{st_req}});
      end else begin : g_next
        wire [63:0] cst = is_f ? (srinv(rc(p)) ^ k1f) :
                          is_b ? (colrev(mprime(srinv(rc(p - 1)))) ^ k1b) : 64'h0;
        assign lin = tm ^ cst;
      end
      assign x[j+1] = sbox_layer(lin, inv);
    end
  endgenerate

                                                        
  wire [3:0]  pn   = (stage_reg + 4'd1) * K;
  wire [63:0] cn_f = srinv(colrev(k1b));                         
  wire [63:0] cn_b = srinv(colrev(srinv(k1d)));                  
  wire [63:0] cnxt = ((pn >= 1) && (pn <= 5)) ? (srinv(mprime(srinv(rc(pn)))) ^ cn_f) :
                     (pn >= 7) ? (srinv(mprime(colrev(mprime(srinv(rc(pn - 1)))))) ^ cn_b) :
                     64'h0;

                                                                        
  wire [63:0] kfin = colrev(k1d ^ 64'hc0ac29b7c97c50dd ^ k0f);
  wire [63:0] state_new = x[K] ^ (last ? kfin : cnxt);

  always @(posedge clk or negedge reset_n) begin
    if (!reset_n)
      state_reg <= 64'h0;
    else if (start | busy_reg)
      state_reg <= state_new;
  end

  wire [63:0] result = colrev(state_reg);

                                                                    
               
                                                                    
  reg [31:0] rd;
  always @* begin
    rd = 32'h0;
    if (cs & ~we) begin
      case (address)
        8'h00: rd = 32'h7072696e;
        8'h01: rd = 32'h63652020;
        8'h02: rd = 32'h302e3130;
        8'h09: rd = {31'h0, ~busy_reg};
        8'h30: rd = result[31:0];
        8'h31: rd = result[63:32];
        default: rd = 32'h0;
      endcase
    end
  end
  assign read_data = rd;

                                                                    
                       
                                                                    
  function [63:0] rc(input [3:0] n);
    case (n)
      4'd1:  rc = 64'h13198a2e03707344;
      4'd2:  rc = 64'ha4093822299f31d0;
      4'd3:  rc = 64'h082efa98ec4e6c89;
      4'd4:  rc = 64'h452821e638d01377;
      4'd5:  rc = 64'hbe5466cf34e90c6c;
      4'd6:  rc = 64'h7ef84f78fd955cb1;
      4'd7:  rc = 64'h85840851f1ac43aa;
      4'd8:  rc = 64'hc882d32f25323c54;
      4'd9:  rc = 64'h64a51195e0e3610d;
      4'd10: rc = 64'hd3b5a399ca0c2399;
      4'd11: rc = 64'hc0ac29b7c97c50dd;
      default: rc = 64'h0;
    endcase
  endfunction

  function [3:0] sb(input [3:0] v, input inv);
    if (!inv)
      case (v)
        4'h0: sb = 4'hb; 4'h1: sb = 4'hf; 4'h2: sb = 4'h3; 4'h3: sb = 4'h2;
        4'h4: sb = 4'ha; 4'h5: sb = 4'hc; 4'h6: sb = 4'h9; 4'h7: sb = 4'h1;
        4'h8: sb = 4'h6; 4'h9: sb = 4'h7; 4'ha: sb = 4'h8; 4'hb: sb = 4'h0;
        4'hc: sb = 4'he; 4'hd: sb = 4'h5; 4'he: sb = 4'hd; default: sb = 4'h4;
      endcase
    else
      case (v)
        4'h0: sb = 4'hb; 4'h1: sb = 4'h7; 4'h2: sb = 4'h3; 4'h3: sb = 4'h2;
        4'h4: sb = 4'hf; 4'h5: sb = 4'hd; 4'h6: sb = 4'h8; 4'h7: sb = 4'h9;
        4'h8: sb = 4'ha; 4'h9: sb = 4'h6; 4'ha: sb = 4'h4; 4'hb: sb = 4'h0;
        4'hc: sb = 4'h5; 4'hd: sb = 4'he; 4'he: sb = 4'hc; default: sb = 4'h1;
      endcase
  endfunction

  function [63:0] sbox_layer(input [63:0] v, input inv);
    integer i;
    for (i = 0; i < 16; i = i + 1)
      sbox_layer[4*i +: 4] = sb(v[4*i +: 4], inv);
  endfunction

                                                                               
                                                                               
                      
  function [15:0] mhat(input [15:0] w, input h);
    integer a, r, c;
    reg b;
    begin
      for (a = 0; a < 4; a = a + 1)
        for (r = 0; r < 4; r = r + 1) begin
          b = 1'b0;
          for (c = 0; c < 4; c = c + 1)
            if (c != ((r + 8 - a - h) % 4))
              b = b ^ w[15 - (4*c + r)];
          mhat[15 - (4*a + r)] = b;
        end
    end
  endfunction

  function [63:0] mprime(input [63:0] v);
    mprime = {mhat(v[63:48], 1'b0), mhat(v[47:32], 1'b1),
              mhat(v[31:16], 1'b1), mhat(v[15:0], 1'b0)};
  endfunction

                                                                          
  function [63:0] sr(input [63:0] v);
    integer i, src;
    for (i = 0; i < 16; i = i + 1) begin
      src = (5 * i) % 16;
      sr[60 - 4*i +: 4] = v[60 - 4*src +: 4];
    end
  endfunction

                                                                             
  function [63:0] colrev(input [63:0] v);
    colrev = {v[15:0], v[31:16], v[47:32], v[63:48]};
  endfunction

  function [63:0] srinv(input [63:0] v);
    integer i, src;
    for (i = 0; i < 16; i = i + 1) begin
      src = (13 * i) % 16;
      srinv[60 - 4*i +: 4] = v[60 - 4*src +: 4];
    end
  endfunction

endmodule
