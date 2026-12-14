                                                                           
  
                                                                         
                                                                                
                                                                   
                                                          
                                                                        
  
                                                                         
                                                      
                                                                                
                                                                    
module xtea (
  input  wire        clk,
  input  wire        reset_n,
  input  wire        cs,
  input  wire        we,
  input  wire [7:0]  address,
  input  wire [31:0] write_data,
  output wire [31:0] read_data
);
  localparam [31:0] DELTA  = 32'h9e3779b9;
  localparam [31:0] NDELTA = 32'h61c88647;           
  localparam [31:0] SUM32  = 32'hc6ef3720;               

                                                                            
  reg [31:0] k0, k1, k2, k3;                                         
  reg [31:0] b0, b1;                                                           
  reg        enc;                                         

                                                                            
  reg        busy, st1, st2, ph, swap, valid;
  reg [31:0] x, y, s1, skr;

  wire wr     = cs & we & ~busy;
  wire a_ctrl = address == 8'h08;
  wire start  = wr & a_ctrl & write_data[1];

                                                                              
  wire done = ph & (s1[5] == enc) & ~|s1[4:0];

                                                                           
                                                                           
                                                                            
                                                         
  reg [3:0]  kv;
  reg [1:0]  bv;
  always @(posedge clk) begin
    if (wr && address == 8'h10) k0 <= write_data;
    if (wr && address == 8'h11) k1 <= write_data;
    if (wr && address == 8'h12) k2 <= write_data;
    if (wr && address == 8'h13) k3 <= write_data;
    if (wr && address == 8'h20) b0 <= write_data;
    if (wr && address == 8'h21) b1 <= write_data;
  end

  always @(posedge clk or negedge reset_n) begin
    if (!reset_n) begin
      kv  <= 4'd0;
      bv  <= 2'd0;
      enc <= 1'b0;
    end else begin
      if (wr && address == 8'h10) kv[0] <= reset_n;
      if (wr && address == 8'h11) kv[1] <= reset_n;
      if (wr && address == 8'h12) kv[2] <= reset_n;
      if (wr && address == 8'h13) kv[3] <= reset_n;
      if (wr && address == 8'h20) bv[0] <= reset_n;
      if (wr && address == 8'h21) bv[1] <= reset_n;
      if (wr && (address == 8'h0a || address == 8'h0c)) enc <= write_data[0];
    end
  end

  always @(posedge clk or negedge reset_n) begin
    if (!reset_n) begin
      busy  <= 1'b0;
      st1   <= 1'b0;
      st2   <= 1'b0;
      ph    <= 1'b1;
      swap  <= 1'b0;
      valid <= 1'b0;
    end else begin
      st1  <= start;
      st2  <= st1;
      busy <= st1 | (busy & ~done);
      if (st1) begin
        ph    <= 1'b1;
        swap  <= ~enc;
        valid <= 1'b1;
      end else if (busy) begin
        ph <= ~ph;
      end
    end
  end

                                                                            
                                                                         
  wire [31:0] s1_inc = s1 + (enc ? DELTA : NDELTA);
  wire [31:0] s1_nx  = st1 ? (enc ? 32'd0 : SUM32) : (busy && ph) ? s1_inc : s1;
  wire        ph_nx  = st1 | ~ph;
  always @(posedge clk) begin
    if (st1 || busy) s1 <= s1_nx;
  end

                                                                       
                                                                      
  reg  [1:0]  kidx;
  always @(posedge clk) begin
    if (st1 || busy) kidx <= (ph_nx ^ enc) ? s1_nx[12:11] : s1_nx[1:0];
  end
  wire [31:0] kw   = (kidx[1] ? (kidx[0] ? k3 : k2) : (kidx[0] ? k1 : k0))
                    & {32{kv[kidx]}};
  wire [31:0] sk   = (s1 + kw) ^ {32{~enc}};

  wire [31:0] f  = ((y << 4) ^ (y >> 5)) + y;
  wire [31:0] yn = x + (f ^ skr) + {31'd0, ~enc};

  always @(posedge clk) begin
    if (busy) begin
      skr <= sk;
      if (st2) begin
        x <= enc ? (b0 & {32{bv[0]}}) : (b1 & {32{bv[1]}});
        y <= enc ? (b1 & {32{bv[1]}}) : (b0 & {32{bv[0]}});
      end else begin
        x <= y;
        y <= yn;
      end
    end
  end

                                                                           
                                                                        
  xtea_rdport u_rd (
    .cs(cs), .we(we), .address(address), .ready(~busy), .valid(valid),
    .swap(swap), .x(x), .y(y), .read_data(read_data)
  );
endmodule

(* keep_hierarchy *)
module xtea_rdport (
  input  wire        cs,
  input  wire        we,
  input  wire [7:0]  address,
  input  wire        ready,
  input  wire        valid,
  input  wire        swap,
  input  wire [31:0] x,
  input  wire [31:0] y,
  output wire [31:0] read_data
);
  wire rd      = cs & ~we;
  wire hit_res = rd & valid & (address[7:1] == 7'h18);                 
  wire hit_n0  = rd & (address == 8'h00);
  wire hit_n1  = rd & (address == 8'h01);
  wire hit_ver = rd & (address == 8'h02);
  wire hit_st  = rd & (address == 8'h09);
                                                                          
  wire [31:0] res = (address[0] ^ swap) ? y : x;
  assign read_data = ({32{hit_res}} & res)
                   | ({32{hit_n0}}  & 32'h78746561)
                   | ({32{hit_n1}}  & 32'h2d313238)
                   | ({32{hit_ver}} & 32'h302e3630)
                   | {31'd0, hit_st & ready};
endmodule
