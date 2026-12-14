                                                                 
  
                                                                                 
                                                                                 
                                                                               
                            
  
                                                                               
                                                 
                                                                       
  
                                                                             
                                  
  
                                                                                

module aes(
           input  wire          clk,
           input  wire          reset_n,
           input  wire          cs,
           input  wire          we,
           input  wire  [7 : 0] address,
           input  wire  [31 : 0] write_data,
           output wire  [31 : 0] read_data
          );

                                                                         
                
                                                                         
    reg [255:0] key_r;
    reg [127:0] blk_r;
    reg         cfg_enc;                                   
    reg         cfg_klen;                                  
    reg [127:0] st;                                  
    reg [127:0] kA, kB;                            
    reg [255:0] fk;                                  
    reg         busy, valid, op_next;
    reg [3:0]   cnt;
                                                                                   
    wire [15:0] busy_c;                          
    wire [15:0] enc_c;                              
    wire [3:0]  encm_c;                                    
    wire [7:0]  last_c;                                
    wire [15:0] win_c;                                               
    wire [3:0]  npre_c;                                                        

    wire wr      = cs & we;
    wire wr_ctrl = wr & (address == 8'h08);
    wire wr_cfg  = wr & (address == 8'h0a);
    wire wr_key  = wr & (address[7:3] == 5'b00010);
    wire wr_blk  = wr & (address[7:2] == 6'b001000);

    wire accept   = wr_ctrl & (write_data[1:0] != 2'b00) & ~busy;
    wire cmd_next = write_data[1];

    wire dec  = ~cfg_enc;
    wire klen = cfg_klen;

                                                                         
                        
                                                                         
                                                                           
    wire [127:0] A, B;
    genvar gi;
    generate
        for (gi = 0; gi < 16; gi = gi + 1) begin : g_ab
            assign A[8*gi +: 8] = win_c[gi] ? kA[8*gi +: 8] : fk[128+8*gi +: 8];
            assign B[8*gi +: 8] = win_c[gi] ? kB[8*gi +: 8] : fk[8*gi +: 8];
        end
    endgenerate
    wire [127:0] rk = B;

                                                                            
                                                                             
                                                                 
    wire [7:0]  klen_c;
    wire [3:0]  rot_c, qsel_c, bwd_c;
    reg  [7:0]  rce_r;                                                      

                                                                            
                                                      
    wire [127:0] X;
    wire [31:0] q, qr, sq, ff, p2, p3;
    generate
        for (gi = 0; gi < 16; gi = gi + 1) begin : g_x
            assign X[8*gi +: 8] = klen_c[gi/2] ? A[8*gi +: 8] : B[8*gi +: 8];
        end
    endgenerate
    wire [31:0] x0 = X[127:96], x1 = X[95:64], x2w = X[63:32], x3 = X[31:0];
    wire [31:0] b2 = B[63:32], b3 = B[31:0];
    wire [31:0] p01 = x0 ^ x1;
    wire [31:0] f   = sq ^ {rce_r, 24'h0};
    generate
        for (gi = 0; gi < 4; gi = gi + 1) begin : g_ksb
            localparam integer GR = (gi + 3) % 4;                          
            assign q[8*gi +: 8]  = qsel_c[gi] ? (b3[8*gi +: 8] ^ b2[8*gi +: 8]) : b3[8*gi +: 8];
            assign qr[8*gi +: 8] = rot_c[gi] ? q[8*GR +: 8] : q[8*gi +: 8];
            aes_sbox_fwd u_sb (.x(qr[8*gi +: 8]), .y(sq[8*gi +: 8]));
            assign ff[8*gi +: 8] = bwd_c[gi] ? 8'h00 : f[8*gi +: 8];
            assign p2[8*gi +: 8] = bwd_c[gi] ? (x2w[8*gi +: 8] ^ x1[8*gi +: 8]) : (p01[8*gi +: 8] ^ x2w[8*gi +: 8]);
            assign p3[8*gi +: 8] = bwd_c[gi] ? (x3[8*gi +: 8] ^ x2w[8*gi +: 8]) : (p01[8*gi +: 8] ^ x2w[8*gi +: 8] ^ x3[8*gi +: 8]);
        end
    endgenerate
    wire [127:0] kout = {x0 ^ f, p01 ^ ff, p2 ^ ff, p3 ^ ff};

                                                                         
                     
                                                                         
    wire [127:0] w_in = blk_r ^ fk[255:128];

                                                                          
                                                     
    wire [127:0] sr, z, ta;
    generate
        for (gi = 0; gi < 16; gi = gi + 1) begin : g_sb
            localparam integer R = 3 - gi % 4;
            localparam integer C = 3 - gi / 4;
            localparam integer CF = (C + R) % 4;
            localparam integer CI = (C + 4 - R) % 4;
            wire dc = ~enc_c[gi];
            wire [7:0] s_f = busy_c[gi] ? st[127-32*CF-8*R -: 8] : w_in[127-32*CF-8*R -: 8];
            wire [7:0] s_i = busy_c[gi] ? st[127-32*CI-8*R -: 8] : w_in[127-32*CI-8*R -: 8];
            assign sr[8*gi +: 8] = dc ? s_i : s_f;
            aes_sbox_dual u_sb (.x(sr[8*gi +: 8]), .dec(dc), .y(z[8*gi +: 8]));
                                                                                   
            assign ta[8*gi +: 8] = z[8*gi +: 8] ^ (rk[8*gi +: 8] & {8{dc}});
        end
    endgenerate

    wire [127:0] s_nx;
    generate
        for (gi = 0; gi < 4; gi = gi + 1) begin : g_mc
            wire pc  = ~npre_c[gi];
            wire dc2 = ~encm_c[gi];
            wire nl  = ~last_c[2*gi];
            wire [7:0] u0 = ta[127-32*gi -: 8];
            wire [7:0] u1 = ta[119-32*gi -: 8];
            wire [7:0] u2 = ta[111-32*gi -: 8];
            wire [7:0] u3 = ta[103-32*gi -: 8];
                                                         
            wire [7:0] h02 = x4(u0 ^ u2) & {8{pc}};
            wire [7:0] h13 = x4(u1 ^ u3) & {8{pc}};
            wire [7:0] p0 = u0 ^ h02;
            wire [7:0] p1 = u1 ^ h13;
            wire [7:0] pp2 = u2 ^ h02;
            wire [7:0] pp3 = u3 ^ h13;
                                                                    
            wire [7:0] t01 = p0 ^ p1, t12 = p1 ^ pp2, t23 = pp2 ^ pp3, t30 = pp3 ^ p0;
            wire [7:0] sm  = t01 ^ t23;
            wire [7:0] d0 = x2(t01) ^ sm, d1 = x2(t12) ^ sm, d2 = x2(t23) ^ sm, d3 = x2(t30) ^ sm;
            wire [31:0] tb = {p0, p1, pp2, pp3} ^ ({d0, d1, d2, d3} & {32{nl}});
            assign s_nx[127-32*gi -: 32] = tb ^ (rk[127-32*gi -: 32] & {32{~dc2}});
        end
    endgenerate

    function [7:0] x2(input [7:0] v);
        x2 = {v[6:0], 1'b0} ^ (v[7] ? 8'h1b : 8'h00);
    endfunction
    function [7:0] x4(input [7:0] v);
        x4 = x2(x2(v));
    endfunction

                                                                         
              
                                                                         
    wire [3:0] cnt_end = op_next ? (klen ? 4'd13 : 4'd10)
                                 : (dec ? (klen ? 4'd12 : 4'd9) : 4'd2);
    wire at_end = (cnt == cnt_end);
    wire done   = busy & at_end;
                                                
    wire last_nx = busy & op_next & (cnt == cnt_end - 4'd1);

                                                                            
                                                                             
    wire load    = accept & ~cmd_next;
    wire st_en   = busy ? op_next : (accept & cmd_next);
    wire kA_en   = klen & (accept | busy);
    wire kB_en   = accept | busy;
    wire dec_end = busy & ~op_next & dec & at_end;
                                                                               
    wire rst     = ~reset_n;
    wire load_f  = load | rst;
    wire fkh_en  = load_f | dec_end;
    wire fkl_en  = load_f | dec_end | (busy & ~op_next & ~dec & ~klen & (cnt == 4'd0));

    wire [127:0] kA_d  = B;
    wire [127:0] kB_d  = kout;
    wire [127:0] fkh_d = load_f ? key_r[255:128] : kout;
    wire [127:0] fkl_d = load_f ? (klen ? key_r[127:0] : key_r[255:128]) : (dec ? B : kout);
    wire [31:0]  wdm   = write_data & {32{reset_n}};

                  
    wire [7:0] gclk_key;
    wire [3:0] gclk_blk;
    wire       gclk_st, gclk_fkh, gclk_fkl, gclk_kA, gclk_kB;
    generate
        for (gi = 0; gi < 8; gi = gi + 1) begin : g_cgk
            aes_cg u_cg (.clk(clk), .en((wr_key & (address[2:0] == gi)) | rst), .gclk(gclk_key[gi]));
        end
        for (gi = 0; gi < 4; gi = gi + 1) begin : g_cgb
            aes_cg u_cg (.clk(clk), .en((wr_blk & (address[1:0] == gi)) | rst), .gclk(gclk_blk[gi]));
        end
    endgenerate
    aes_cg u_cg_st (.clk(clk), .en(st_en), .gclk(gclk_st));
    aes_cg u_cg_fkh (.clk(clk), .en(fkh_en), .gclk(gclk_fkh));
    aes_cg u_cg_fkl (.clk(clk), .en(fkl_en), .gclk(gclk_fkl));
    aes_cg u_cg_kA (.clk(clk), .en(kA_en), .gclk(gclk_kA));
    aes_cg u_cg_kB (.clk(clk), .en(kB_en), .gclk(gclk_kB));

    generate
        for (gi = 0; gi < 8; gi = gi + 1) begin : g_key
            always @(posedge gclk_key[gi])
                key_r[255-32*gi -: 32] <= wdm;
        end
        for (gi = 0; gi < 4; gi = gi + 1) begin : g_blk
            always @(posedge gclk_blk[gi])
                blk_r[127-32*gi -: 32] <= wdm;
        end
    endgenerate

                                                               
    always @(posedge gclk_st) st <= s_nx;

    always @(posedge gclk_fkh) fk[255:128] <= fkh_d;
    always @(posedge gclk_fkl) fk[127:0]   <= fkl_d;

                                                    
    always @(posedge gclk_kA) kA <= kA_d;
    always @(posedge gclk_kB) kB <= kB_d;

    wire enc_nx   = wr_cfg ? write_data[0] : cfg_enc;
    wire klen_nx  = wr_cfg ? write_data[1] : cfg_klen;
    wire busy_nx  = accept | (busy & ~done);
    wire valid_nx = accept ? 1'b0 : (done ? op_next : valid);
    wire opn_nx   = accept ? cmd_next : op_next;
    wire [3:0] cnt_nx = accept ? (cmd_next ? (klen ? 4'd1 : 4'd2) : 4'd0)
                      : (done ? 4'd0 : (busy ? cnt + 4'd1 : cnt));

    always @(posedge clk or negedge reset_n) begin
        if (!reset_n) begin
            cfg_enc  <= 1'b0;
            cfg_klen <= 1'b0;
            busy     <= 1'b0;
            valid    <= 1'b0;
            op_next  <= 1'b0;
            cnt      <= 4'd0;
        end else begin
            cfg_enc  <= enc_nx;
            cfg_klen <= klen_nx;
            busy     <= busy_nx;
            valid    <= valid_nx;
            op_next  <= opn_nx;
            cnt      <= cnt_nx;
        end
    end

                                                                           
                                                
    wire       bwd_nx  = ~enc_nx & (opn_nx | ~busy_nx);
    wire [3:0] k_nx    = busy_nx ? cnt_nx : {3'b000, ~klen_nx};
    wire       rot_nx  = ~klen_nx | ~k_nx[0];
    wire       qsel_nx = bwd_nx & ~klen_nx;
    reg  [7:0] rcon_nx;
    always @(*) begin
        case ({klen_nx, bwd_nx, k_nx})
                                     
            6'b00_0000: rcon_nx = 8'h01;  6'b00_0001: rcon_nx = 8'h02;
            6'b00_0010: rcon_nx = 8'h04;  6'b00_0011: rcon_nx = 8'h08;
            6'b00_0100: rcon_nx = 8'h10;  6'b00_0101: rcon_nx = 8'h20;
            6'b00_0110: rcon_nx = 8'h40;  6'b00_0111: rcon_nx = 8'h80;
            6'b00_1000: rcon_nx = 8'h1b;  6'b00_1001: rcon_nx = 8'h36;
                                       
            6'b01_0001: rcon_nx = 8'h1b;
            6'b01_0010: rcon_nx = 8'h80;  6'b01_0011: rcon_nx = 8'h40;
            6'b01_0100: rcon_nx = 8'h20;  6'b01_0101: rcon_nx = 8'h10;
            6'b01_0110: rcon_nx = 8'h08;  6'b01_0111: rcon_nx = 8'h04;
            6'b01_1000: rcon_nx = 8'h02;  6'b01_1001: rcon_nx = 8'h01;
                                                
            6'b10_0000: rcon_nx = 8'h01;  6'b10_0010: rcon_nx = 8'h02;
            6'b10_0100: rcon_nx = 8'h04;  6'b10_0110: rcon_nx = 8'h08;
            6'b10_1000: rcon_nx = 8'h10;  6'b10_1010: rcon_nx = 8'h20;
            6'b10_1100: rcon_nx = 8'h40;
                                                 
            6'b11_0000: rcon_nx = 8'h40;  6'b11_0010: rcon_nx = 8'h20;
            6'b11_0100: rcon_nx = 8'h10;  6'b11_0110: rcon_nx = 8'h08;
            6'b11_1000: rcon_nx = 8'h04;  6'b11_1010: rcon_nx = 8'h02;
            6'b11_1100: rcon_nx = 8'h01;
            default:    rcon_nx = 8'h00;
        endcase
    end
    always @(posedge clk) rce_r <= rot_nx ? rcon_nx : 8'h00;

    wire win_nx  = accept ? cmd_next : (busy & ~done);
    wire npre_nx = enc_nx | last_nx;
    generate
        for (gi = 0; gi < 16; gi = gi + 1) begin : g_rep
            aes_dff u_busy (.clk(clk), .d(busy_nx), .q(busy_c[gi]));
            aes_dff u_enc  (.clk(clk), .d(enc_nx),  .q(enc_c[gi]));
            aes_dff u_win  (.clk(clk), .d(win_nx),  .q(win_c[gi]));
        end
        for (gi = 0; gi < 4; gi = gi + 1) begin : g_repp
            aes_dff u_npre (.clk(clk), .d(npre_nx), .q(npre_c[gi]));
            aes_dff u_encm (.clk(clk), .d(enc_nx),  .q(encm_c[gi]));
            aes_dff u_rot  (.clk(clk), .d(rot_nx),  .q(rot_c[gi]));
            aes_dff u_qsel (.clk(clk), .d(qsel_nx), .q(qsel_c[gi]));
            aes_dff u_bwd  (.clk(clk), .d(bwd_nx),  .q(bwd_c[gi]));
        end
        for (gi = 0; gi < 8; gi = gi + 1) begin : g_repl
            aes_dff u_last (.clk(clk), .d(last_nx), .q(last_c[gi]));
            aes_dff u_klen (.clk(clk), .d(klen_nx), .q(klen_c[gi]));
        end
    endgenerate

                                                                         
               
                                                                         
    reg [31:0] rd;
    always @(*) begin
        case (address)
            8'h00:   rd = 32'h61657320;
            8'h01:   rd = 32'h20202020;
            8'h02:   rd = 32'h302e3630;
            8'h09:   rd = {30'h0, valid, ~busy};
            8'h30:   rd = st[127:96] & {32{valid}};
            8'h31:   rd = st[95:64]  & {32{valid}};
            8'h32:   rd = st[63:32]  & {32{valid}};
            8'h33:   rd = st[31:0]   & {32{valid}};
            default: rd = 32'h0;
        endcase
    end
    assign read_data = cs ? rd : 32'h0;

endmodule
