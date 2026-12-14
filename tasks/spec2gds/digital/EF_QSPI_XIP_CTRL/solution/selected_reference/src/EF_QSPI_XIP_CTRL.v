                                                                 
  
                                                                       
                                                                             
                                                                           
               
                                                                       
                                                   
                                                      
                                                                      
                                                                  
  
                                      
                           
                                                                           
                                                                            
                                                                           
                                                                           
                                               
                                                                          
                          
                                                                           
                                                
module EF_QSPI_XIP_CTRL (
    input  wire         clk,
    input  wire         rst_n,
    input  wire [23:0]  addr,
    input  wire         rd,
    output wire         done,
    output wire [127:0] line,
    output wire         sck,
    output wire         ce_n,
    input  wire [3:0]   din,
    output wire [3:0]   dout,
    output wire         douten
);
    reg  [3:0] L;
    reg  [6:0] H;
    reg        busy, done_r, sck_r, ce_n_r;
    reg        first;                                              
    reg        c7;                          
    reg        w0;                                            
    reg        ws;                                                             
    reg        f71;                                          
    reg        douten_r;                                       
    reg  [3:0] dout_r;
    wire [10:0] t = {H, L};

                                                    
    wire win = w0 | (L[3] & ws);
    always @(posedge clk)
        L <= busy ? L + 4'd1 : {first, 3'b111};

                                               
    always @(posedge clk)
        sck_r <= rst_n & win & L[0];

                                                  
                                                                          
                                                             
    wire en_h = (L == 4'd15) | done_r | (~busy & rd) | ~rst_n;
    wire gclk_h;
    sky130_fd_sc_hd__dlclkp_2 u_icg_h (.CLK(clk), .GATE(en_h), .GCLK(gclk_h));

                                                                          
    wire n_w0  = (H == 7'd123) | (H == 7'd125) | (H >= 7'd66 && H <= 7'd70) |
                 (first & (H == 7'd65));
    wire n_ws  = first ? (H == 7'd64) : (H == 7'd65);
    wire n_dat = (H >= 7'd67 && H <= 7'd71);
    always @(posedge gclk_h) begin
        H        <= busy ? {H[6:3] + {3'b000, c7}, H[2:0] + 3'd1}
                         : {1'b1, first, first, first, 1'b0, 1'b1, first};
        c7       <= busy & (H[2:0] == 3'd6);
        w0       <= busy & n_w0;
        ws       <= busy ? n_ws : ~first;
        f71      <= busy & (H == 7'd70);
        douten_r <= ~busy | ~n_dat;
    end
                                                                   
    always @(posedge gclk_h) begin
        first  <= ~rst_n | (first & ~(busy & f71));
                                                                        
                                                        
        busy   <= rst_n & (busy ? ~f71 : rd & ~done_r);
        done_r <= rst_n & busy & f71;
    end

                                                                         
    reg [3:0] dq;
    always @*
        case (L[3:1])
            3'd4: dq = addr[23:20];
            3'd5: dq = addr[19:16];
            3'd6: dq = addr[15:12];
            3'd7: dq = addr[11:8];
            3'd0: dq = addr[7:4];
            3'd1: dq = addr[3:0];
            3'd2: dq = 4'hA;
            default: dq = 4'h5;
        endcase
                                                                       
    wire rB     = &H[6:3];
    wire op_bit = rB ? (t[1] ^ t[2] ^ t[5]) : (~t[1] | (t[3] ^ t[2]));
    wire op_sel = rB | ~(t[4] ^ t[3]);
    wire gclk_d;
                                                                            
                                                                             
                                               
    sky130_fd_sc_hd__dlclkp_1 u_icg_d (.CLK(clk), .GATE(~L[0] & (douten_r | done_r)), .GCLK(gclk_d));
    always @(posedge gclk_d)
        dout_r <= {dq[3:1], op_sel ? op_bit : dq[0]};
    always @(posedge gclk_d or negedge rst_n)
        if (!rst_n) ce_n_r <= 1'b1;
        else        ce_n_r <= ~win;

                                                                   
                                                                           
                                                                             
                                                                       
                                                                               
                                                                            
                                                                         
                                                               
                                                            
    wire [127:0] st;
    reg  [15:0]  sr;
    genvar b, i;
    generate
        for (b = 0; b < 2; b = b + 1) begin : g_half
            wire gclk_s;
            sky130_fd_sc_hd__dlclkp_1 u_icg_s (.CLK(clk), .GATE(~L[0] & ~douten_r & (L[2] ^ L[1] ^ b)), .GCLK(gclk_s));
            always @(posedge gclk_s) sr[8*b +: 8] <= {din, sr[8*b+4 +: 4]};
        end
    endgenerate
    assign st[127:112] = sr;

                                                                             
                                                                            
                                                                                
                                                                               
                                                                          
                                                                           
                                                                       
    generate
        for (b = 0; b < 7; b = b + 1) begin : g_bank
            localparam [10:0] T = 1097 + 8 * b;
            wire sel = ~douten_r & (H[1:0] == T[5:4]) & (L[3:1] == T[3:1]);
            wire gate;
            sky130_fd_sc_hd__and3_1 u_gate (.A(t[0]), .B(busy), .C(sel), .X(gate));
            for (i = 0; i < 16; i = i + 1) begin : g_bit
                sky130_fd_sc_hd__dlxtp_1 u_lat (.D(sr[i]), .GATE(gate), .Q(st[16*b+i]));
            end
        end
    endgenerate

    genvar k;
    generate
        for (k = 0; k < 16; k = k + 1) begin : g_swap
            assign line[8*k+7:8*k+4] = st[8*k+3:8*k];
            assign line[8*k+3:8*k]   = st[8*k+7:8*k+4];
        end
    endgenerate

    assign done   = done_r;
    assign sck    = sck_r;
    assign ce_n   = ce_n_r;
    assign dout   = dout_r;
    assign douten = douten_r;
endmodule
