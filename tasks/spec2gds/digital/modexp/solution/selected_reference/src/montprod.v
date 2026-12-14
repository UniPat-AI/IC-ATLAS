                                                                             
  
                                                                             
                                                                               
                                                                              
                                                                             
                                                                         
                                                                             
                                                                          
                                                                  
                       

module montprod(
                input wire           clk,
                input wire           reset_n,

                input wire           calculate,
                output wire          ready,

                input       [7 : 0]  length,

                output wire [7 : 0]  opa_addr,
                input wire  [31 : 0] opa_data,

                output wire [7 : 0]  opb_addr,
                input wire  [31 : 0] opb_data,

                output wire [7 : 0]  opm_addr,
                input wire  [31 : 0] opm_data,

                output wire [7 : 0]  result_addr,
                output wire [31 : 0] result_data,
                output wire          result_we
               );

                                                            
  reg        ready_r;
  reg        st_pre1, st_pre2, st_run, st_fin, st_fin2, st_fin3, st_fin4;
  reg        final_r;
  reg        we_r, we2, we3, we4;

                                                                
  reg        m1, m2;                                                            
  reg [3:0]  lm1;              
  reg        l_is1, l_is2, l_is3, l_is4, l_is5, l_is6;
  reg [3:0]  ac;                                            
  reg [3:0]  jc;                                                   
  reg [3:0]  wi;                                                
  reg [3:0]  wi2, wi3, wi4, wi5;                                                       
  reg        first_r;                
  reg        first2, first3, first4;                             
  reg        last_r;               
  reg        pass0;                        
  reg [4:0]  kn;                                                
  reg [4:0]  bwa;                                                         
  reg        b0, b1, q0, q1;             
  reg [7:2]  bp;                                                     
  reg [7:2]  bs, qs;                                  
  reg [1:0]  a10, m10;                    
  reg [1:0]  s10n;                                 

  reg [31:0] R;                          
  reg [31:0] Ad1, Md1, Ad2, Md2, Ad3, Md3;                              

  wire accept = calculate & ready_r;

  wire [31:0] sum1, P1, sum2, P2, sum3, P3, sum4, P4;
  wire        top1;
  montprod_k2 u_st1 (.clk(clk), .first(first_r), .R(R), .A(opa_data), .M(opm_data),
                     .b0(b0), .b1(b1), .q0(q0), .q1(q1),
                     .sum(sum1), .top_now(top1), .P(P1));
  montprod_k2 u_st2 (.clk(clk), .first(first2), .R(P1), .A(Ad1), .M(Md1),
                     .b0(bs[2]), .b1(bs[3]), .q0(qs[2]), .q1(qs[3]),
                     .sum(sum2), .top_now(), .P(P2));
  montprod_k2 u_st3 (.clk(clk), .first(first3), .R(P2), .A(Ad2), .M(Md2),
                     .b0(bs[4]), .b1(bs[5]), .q0(qs[4]), .q1(qs[5]),
                     .sum(sum3), .top_now(), .P(P3));
  montprod_k2 u_st4 (.clk(clk), .first(first4), .R(P3), .A(Ad3), .M(Md3),
                     .b0(bs[6]), .b1(bs[7]), .q0(qs[6]), .q1(qs[7]),
                     .sum(sum4), .top_now(), .P(P4));

                                            
  reg  [31:0] Preg;

                                                                            
                                          
  reg  [9:0]  wsel;
  reg  [3:0]  lm7;            
  reg         short;             
  wire        wrap   = short | wsel[lm7];
  wire [9:0]  wsel_n = wrap ? 10'd1 : {wsel[8:0], 1'b0};
  wire [9:0]  gclk;
  reg  [31:0] mem [0:9];

  genvar g;
  generate for (g = 0; g < 10; g = g + 1) begin : g_ram
    montprod_icg u_icg (.clk(clk), .en(wsel[g] & st_run), .gclk(gclk[g]));
    always @(posedge gclk[g]) mem[g] <= Preg;
  end endgenerate

  reg  [31:0] rd;
  integer i;
  always @(*) begin
    rd = 32'd0;
    for (i = 0; i < 10; i = i + 1)
      if (wsel[i]) rd = rd | mem[i];
  end
  wire [31:0] tap = l_is1 ? {1'b0, top1, sum1[31:2]} : l_is2 ? P1 : l_is3 ? P2 :
                    l_is5 ? P4 : (l_is4 | l_is6) ? Preg : rd;
  wire zero_r = st_pre2 | (pass0 & ~last_r);

  always @(posedge clk) begin
    R     <= zero_r ? 32'd0 : tap;
    Ad1   <= opa_data;
    Md1   <= opm_data;
    Ad2   <= Ad1;
    Md2   <= Md1;
    Ad3   <= Ad2;
    Md3   <= Md2;
    Preg  <= m1 ? P1 : m2 ? P2 : P4;
    wsel  <= accept ? 10'd1 : wsel_n;
  end

  wire boundary = st_run & last_r;

                                                                
  function [1:0] qf(input [1:0] s, input bb0, input bb1, input [1:0] a, input [1:0] m);
    reg x0, y0, x1;
    begin
      x0 = bb0 & a[0];
      x1 = s[0] ^ x0;                                   
      y0 = x1 & m[0];
      qf = {s[1] ^ (bb0 & a[1]) ^ (x1 & m[1]) ^ ((s[0] & x0) | (s[0] & y0) | (x0 & y0)) ^ (bb1 & a[0]),
            x1};
    end
  endfunction
  wire       b0n    = opb_data[kn];
  wire       b1n    = opb_data[{kn[4:1], 1'b1}];
  wire [7:2] bpn    = {opb_data[{kn[4:3], 3'b111}], opb_data[{kn[4:3], 3'b110}],
                       opb_data[{kn[4:3], 3'b101}], opb_data[{kn[4:3], 3'b100}],
                       opb_data[{kn[4:2], 2'b11}],  opb_data[{kn[4:2], 2'b10}]};
  wire [1:0] s10nxt = (m1 & first_r) ? sum1[3:2] : s10n;
  wire [1:0] qpre   = qf(2'b00, opb_data[0], opb_data[1], opa_data[1:0], opm_data[1:0]);
  wire [1:0] qrun   = qf(s10nxt, b0n, b1n, a10, m10);
                                          
  wire       lastg  = m1 ? (kn == 5'd30) : m2 ? (kn[4:2] == 3'b111) : (kn[4:3] == 2'b11);

  always @(posedge clk) begin
    jc      <= ac;
    wi      <= jc;
    wi2     <= wi;
    wi3     <= wi2;
    wi4     <= wi3;
    wi5     <= wi4;
    first_r <= (ac == lm1);
    first2  <= first_r;
    first3  <= first2;
    first4  <= first3;
    last_r  <= (ac == 4'd0);
    if (m1 ? first_r : m2 ? first2 : first4)
      s10n <= m1 ? sum1[3:2] : m2 ? sum2[3:2] : sum4[3:2];
                                                                       
    if (first_r) begin
      bs[3:2] <= bp[3:2];
      qs[3:2] <= qf(sum1[3:2], bp[2], bp[3], a10, m10);
    end
    if (first2) begin
      bs[5:4] <= bp[5:4];
      qs[5:4] <= qf(sum2[3:2], bp[4], bp[5], a10, m10);
    end
    if (first3) begin
      bs[7:6] <= bp[7:6];
      qs[7:6] <= qf(sum3[3:2], bp[6], bp[7], a10, m10);
    end

    if (accept) begin
      m1    <= (length[3:0] == 4'd1) | (length[3:0] == 4'd2);
      m2    <= (length[3:0] == 4'd3) | (length[3:0] == 4'd4);
      lm1   <= length[3:0] - 4'd1;
      lm7   <= length[3:0] - 4'd7;
      short <= (length[3:0] != 4'd0) & (length[3:0] <= 4'd6);
      l_is1 <= (length[3:0] == 4'd1);
      l_is2 <= (length[3:0] == 4'd2);
      l_is3 <= (length[3:0] == 4'd3);
      l_is4 <= (length[3:0] == 4'd4);
      l_is5 <= (length[3:0] == 4'd5);
      l_is6 <= (length[3:0] == 4'd6);
      ac    <= length[3:0] - 4'd1;
      bwa   <= {1'b0, length[3:0] - 4'd1};
      pass0 <= 1'b1;
    end else if (st_pre2 | st_run) begin
      ac <= (ac == 4'd0) ? lm1 : ac - 4'd1;
    end

    if (st_pre2) begin
      a10  <= opa_data[1:0];
      m10  <= opm_data[1:0];
      b0   <= opb_data[0];
      b1   <= opb_data[1];
      bp   <= opb_data[7:2];
      {q1, q0} <= qpre;
      kn   <= m1 ? 5'd2 : m2 ? 5'd4 : 5'd8;
    end else if (boundary) begin
      pass0 <= 1'b0;
      b0    <= b0n;
      b1    <= b1n;
      bp    <= bpn;
      {q1, q0} <= qrun;
      kn    <= kn + (m1 ? 5'd2 : m2 ? 5'd4 : 5'd8);
      if (lastg) bwa <= bwa - 5'd1;
    end
  end

  always @(posedge clk or negedge reset_n) begin
    if (!reset_n) begin
      ready_r <= 1'b0;
      st_pre1 <= 1'b0;
      st_pre2 <= 1'b0;
      st_run  <= 1'b0;
      st_fin  <= 1'b0;
      st_fin2 <= 1'b0;
      st_fin3 <= 1'b0;
      st_fin4 <= 1'b0;
      final_r <= 1'b0;
      we_r    <= 1'b0;
      we2     <= 1'b0;
      we3     <= 1'b0;
      we4     <= 1'b0;
    end else begin
      we_r    <= (st_run & final_r & ~first_r) | st_fin;
      we2     <= we_r;
      we3     <= we2;
      we4     <= we3;
      st_pre1 <= accept;
      st_pre2 <= st_pre1;
      st_fin  <= boundary & final_r;
      st_fin2 <= st_fin & ~m1;
      st_fin3 <= st_fin2 & ~m2;
      st_fin4 <= st_fin3;
      if (st_pre2) begin
        st_run  <= 1'b1;
        final_r <= 1'b0;
      end else if (boundary) begin
        if (final_r) st_run <= 1'b0;
        final_r <= lastg & (bwa == 5'd0);
      end
      if (accept)
        ready_r <= 1'b0;
      else if (!(st_pre1 | st_pre2 | st_run | st_fin | st_fin2 | st_fin3 | st_fin4))
        ready_r <= 1'b1;
    end
  end

  assign ready       = ready_r;

                                                                                 
                                                     
  wire zero = ready_r & st_run;
  assign opa_addr    = {zero, zero, zero, zero, ac};
  assign opm_addr    = {zero, zero, zero, zero, ac};
  assign opb_addr    = {zero, zero, zero, zero, bwa[3:0]};
  assign result_addr = {zero, zero, zero, zero, m1 ? wi2 : m2 ? wi3 : wi5};
  assign result_data = Preg;
  assign result_we   = m1 ? we_r : m2 ? we2 : we4;

endmodule

                                                                               
                                                                    
                                                                               
                                                                               
                                                                              
                                                                     
module montprod_k2(input wire clk, input wire first,
                   input wire [31:0] R, input wire [31:0] A, input wire [31:0] M,
                   input wire b0, input wire b1, input wire q0, input wire q1,
                   output wire [31:0] sum, output wire top_now, output wire [31:0] P);
  reg [31:2] hold;                                        
  reg        ca, cb, cc, cd;                            
  reg        te;                                                     
  reg        sa, sm;                                         
  reg        top_r;                                      

  wire        nf   = ~first;
  wire [31:0] aw0  = b0 ? A : 32'd0;
  wire [31:0] mw0  = q0 ? M : 32'd0;
  wire [31:0] aw1  = b1 ? {A[30:0], sa & nf} : 32'd0;
  wire [31:0] mw1  = q1 ? {M[30:0], sm & nf} : 32'd0;
  wire        aw1x = b1 & A[31];
  wire        mw1x = q1 & M[31];
  wire [31:0] s1 = R ^ aw0 ^ mw0;
  wire [31:0] c1 = (R & aw0) | (R & mw0) | (aw0 & mw0);
  wire [31:0] s1m = {s1[31:1], s1[0] & nf};                       
  wire [31:0] s2 = s1m ^ aw1 ^ mw1;
  wire [31:0] c2 = (s1m & aw1) | (s1m & mw1) | (aw1 & mw1);
  wire [31:0] c1s = {c1[30:0], ca & nf};
  wire [31:0] c2s = {c2[30:0], cb & nf};
  wire [31:0] s3 = s2 ^ c1s ^ c2s;
  wire [31:0] c3 = (s2 & c1s) | (s2 & c2s) | (c1s & c2s);
  wire [33:0] t  = {1'b0, s3, 1'b1} + {1'b0, c3[30:0], cc & nf, cd & nf};
  assign      sum = t[32:1];
  wire        co  = t[33];
                                                 
  wire [32:0] t0  = {1'b0, s1} + {1'b0, c1s} + {32'd0, te & nf};
  wire        te_n = t0[32];
                                                           
  assign      top_now = c2[31] ^ c3[31] ^ co ^ aw1x ^ mw1x ^ te_n;

  wire [1:0]  topw = first ? {1'b0, top_r} : sum[1:0];
  assign      P    = {topw, hold};

  always @(posedge clk) begin
    hold  <= sum[31:2];
    ca    <= c1[31];
    cb    <= c2[31];
    cc    <= c3[31];
    cd    <= co;
    te    <= te_n;
    sa    <= A[31];
    sm    <= M[31];
    top_r <= top_now;
  end
endmodule

                                                                
module montprod_icg(input wire clk, input wire en, output wire gclk);
  reg en_l;
  always @(*) if (!clk) en_l <= en;
  assign gclk = clk & en_l;
endmodule
