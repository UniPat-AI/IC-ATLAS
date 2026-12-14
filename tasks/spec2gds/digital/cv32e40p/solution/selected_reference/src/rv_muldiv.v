                                          
                                                                              
                                                             
module rv_muldiv #(
  parameter MK = 4                                                    
) (
  input  wire        clk,
  input  wire        rst_n,
  input  wire        req,                                                         
  input  wire [2:0]  op,                    
  input  wire [31:0] a,
  input  wire [31:0] b,
  output wire        done,
  output reg  [31:0] result
);
  localparam S_IDLE = 2'd0, S_MUL = 2'd1, S_DIV = 2'd2, S_FIX = 2'd3;
  localparam MSTEPS = 32 / MK;

  reg [1:0]  st;
  reg [5:0]  cnt;
  reg [33:0] hi;                                                      
  reg [31:0] lo;                                                       
  reg [32:0] ar;                                                           
  reg        bsg;                                
  reg        nq, nr;                                       
  reg        hsel;                                                      

  wire is_div = op[2];

                                                    
  reg         mlast;                                              
  wire        dneg  = mlast & bsg & lo[MK-1];
  wire signed [MK:0]    dig = {dneg, lo[MK-1:0]};
  wire signed [33+MK:0] pp  = $signed(ar) * dig;
  wire signed [34+MK:0] msum = $signed(hi) + pp;

                                                  
  wire [32:0] rsh  = {hi[31:0], lo[31]};
  wire [33:0] diff = {1'b0, rsh} - {1'b0, ar};
  wire        qb   = ~diff[33];

                                            
  wire        as   = (op[1:0] == 2'b01) | (op[1:0] == 2'b10);                 
  wire        bs   = (op[1:0] == 2'b01);
  wire        dsg  = ~op[0];
  wire        na   = dsg & a[31];
  wire        nb   = dsg & b[31];
  wire [31:0] ua   = na ? (~a + 32'd1) : a;
  wire [31:0] ub   = nb ? (~b + 32'd1) : b;

                                            
  wire [31:0] fsrc = hsel ? hi[31:0] : lo;
  wire        fneg = hsel ? nr : nq;
  wire [31:0] fres = fneg ? (~fsrc + 32'd1) : fsrc;

  assign done = (st == S_MUL & mlast) | (st == S_FIX);

  always @(*) begin
    if (st == S_FIX) result = fres;
    else if (hsel)   result = msum[MK+31:MK];
    else             result = {msum[MK-1:0], lo[31:MK]};
  end

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      st    <= S_IDLE;
      cnt   <= 6'd0;
      mlast <= 1'b0;
    end else begin
      mlast <= (st == S_IDLE) ? (req & ~is_div & (MSTEPS == 1)) :
               (st == S_MUL)  ? (cnt == MSTEPS - 2) : 1'b0;
      case (st)
        S_IDLE: if (req) begin
          st  <= is_div ? S_DIV : S_MUL;
          cnt <= 6'd0;
        end
        S_MUL: begin
          cnt <= cnt + 6'd1;
          if (mlast) st <= S_IDLE;
        end
        S_DIV: begin
          cnt <= cnt + 6'd1;
          if (cnt == 6'd31) st <= S_FIX;
        end
        default: st <= S_IDLE;
      endcase
    end
  end

  wire md_clk, su_clk;
  wire start = (st == S_IDLE) & req;
  rv_cg u_cg_md (.CLK(clk), .GATE((st == S_MUL) | (st == S_DIV) | start), .GCLK(md_clk));
  rv_cg u_cg_su (.CLK(clk), .GATE(start), .GCLK(su_clk));
  always @(posedge su_clk) begin
    ar   <= is_div ? {1'b0, ub} : {as & a[31], a};
    nq   <= (na ^ nb) & (b != 32'd0);
    nr   <= na;
    bsg  <= bs;
    hsel <= is_div ? op[1] : (op[1:0] != 2'b00);
  end
  always @(posedge md_clk) begin
    if (st == S_IDLE) begin
      hi <= 34'd0;
      lo <= is_div ? ua : b;
    end else if (st == S_MUL) begin
      hi <= msum[34+MK:MK];
      lo <= {msum[MK-1:0], lo[31:MK]};
    end else begin
      hi <= qb ? {1'b0, diff[32:0]} : {1'b0, rsh};
      lo <= {lo[30:0], qb};
    end
  end
endmodule
