                                                                                
                                                            
  
                                                                               
                                                                             
                                                                               
                                                                                
                                                                                
                                                                    
  
                                                                
  
                                                                              
                                                                          
                                                                       
                                       
                                                                           
                                                                              
                                                                              
                                                                              
                                                                               
                                                                       
                                                  
                                               
                                                                            
                                                                      
                                                                               
                                                                              
                                                     
                                            
                                    
  
                                                                          
                                                                          
                                                                        
                                                                               
                                                                                
                                                                          
                                                                           
                                                                            
                                                           
  
                                                            
                                
                                                                
                                                                 
                                                                               
                                                              
                                                                            
                                                
  
                                                                             
                                                                                
                                            
                                                                                

`timescale 1ns / 1ps

                                                                                
                                                                        
                                                                   
                                                                      
                                                                                
module ocs_audio_gold(
    input           CLK_I,
    input           reset_n,

    output reg      CYC_O,
    output reg      STB_O,
    output          WE_O,
    output [31:2]   ADR_O,
    output [3:0]    SEL_O,
    input  [31:0]   master_DAT_I,
    input           ACK_I,

    input           CYC_I,
    input           STB_I,
    input           WE_I,
    input  [8:2]    ADR_I,
    input  [3:0]    SEL_I,
    input  [31:0]   slave_DAT_I,
    output reg      ACK_O,

    input           pulse_color,
    input           line_start,
    input  [10:0]   dma_con,
    input  [14:0]   adk_con,

    output [3:0]    audio_irq,

    output [5:0]    volume0,
    output [5:0]    volume1,
    output [5:0]    volume2,
    output [5:0]    volume3,
    output [7:0]    sample0,
    output [7:0]    sample1,
    output [7:0]    sample2,
    output [7:0]    sample3
);

    localparam [1:0] M_IDLE   = 2'd0,
                     M_DIRECT = 2'd1,
                     M_DMA    = 2'd2;

                                             
    reg [31:0] loc  [0:3];
    reg [15:0] len  [0:3];
    reg [15:0] per  [0:3];
    reg [6:0]  vol  [0:3];
    reg [15:0] dat  [0:3];
    reg [15:0] dat2 [0:3];
    reg [16:0] lenl [0:3];
    reg [15:0] perl [0:3];
    reg        evw  [0:3];
    reg [1:0]  avl  [0:3];
    reg [1:0]  st   [0:3];
    reg        dreq [0:3];
    reg [31:0] dadr [0:3];
    reg        irqr [0:3];
    reg [7:0]  smpl [0:3];
    reg [1:0]  dupd [0:3];

                                                                
    wire [3:0] reqv  = { dreq[3], dreq[2], dreq[1], dreq[0] };
    wire [1:0] selch = reqv[0] ? 2'd0 : reqv[1] ? 2'd1 : reqv[2] ? 2'd2 : 2'd3;

    assign WE_O  = 1'b0;
    assign SEL_O = 4'b1111;
    assign ADR_O = dadr[selch][31:2];

                         
    wire [3:0] ismod = { adk_con[3] | adk_con[7],
                         adk_con[2] | adk_con[6],
                         adk_con[1] | adk_con[5],
                         adk_con[0] | adk_con[4] };

    assign audio_irq = { irqr[3], irqr[2], irqr[1], irqr[0] };

                     
    assign volume0 = ismod[0] ? 6'd0 : vol[0][6] ? 6'b111111 : vol[0][5:0];
    assign volume1 = ismod[1] ? 6'd0 : vol[1][6] ? 6'b111111 : vol[1][5:0];
    assign volume2 = ismod[2] ? 6'd0 : vol[2][6] ? 6'b111111 : vol[2][5:0];
    assign volume3 = ismod[3] ? 6'd0 : vol[3][6] ? 6'b111111 : vol[3][5:0];

    assign sample0 = smpl[0];
    assign sample1 = smpl[1];
    assign sample2 = smpl[2];
    assign sample3 = smpl[3];

                                
    wire [8:0] a9     = { ADR_I, 2'b00 };
    wire       slv_wr = CYC_I & STB_I & WE_I;

    function [8:0] base;
        input [1:0] c;
        base = 9'h0A0 + { 3'b0, c, 4'b0 };
    endfunction

    wire [3:0] exthit = { slv_wr & ((a9 == base(2'd3))        |
                                    (a9 == base(2'd3) + 9'd4) |
                                    (a9 == base(2'd3) + 9'd8)),
                          slv_wr & ((a9 == base(2'd2))        |
                                    (a9 == base(2'd2) + 9'd4) |
                                    (a9 == base(2'd2) + 9'd8)),
                          slv_wr & ((a9 == base(2'd1))        |
                                    (a9 == base(2'd1) + 9'd4) |
                                    (a9 == base(2'd1) + 9'd8)),
                          slv_wr & ((a9 == base(2'd0))        |
                                    (a9 == base(2'd0) + 9'd4) |
                                    (a9 == base(2'd0) + 9'd8)) };

    integer    c, p;
    reg [1:0]  cc, pp;
    reg        wena;
    reg [1:0]  waddr;
    reg [31:0] wdata;
    reg [3:0]  wsel;
    reg        dena;
    reg        ddone;
    reg [1:0]  eidx;

    always @(posedge CLK_I or negedge reset_n) begin
        if (reset_n == 1'b0) begin
                               
            CYC_O <= 1'b0;
            STB_O <= 1'b0;
            ACK_O <= 1'b0;
            for (c = 0; c < 4; c = c + 1) begin
                loc[c]  <= 32'd0;  len[c]  <= 16'd0;  per[c]  <= 16'd0;
                vol[c]  <= 7'd0;   dat[c]  <= 16'd0;  dat2[c] <= 16'd0;
                lenl[c] <= 17'd0;  perl[c] <= 16'd0;  evw[c]  <= 1'b0;
                avl[c]  <= 2'd0;   st[c]   <= M_IDLE; dreq[c] <= 1'b0;
                dadr[c] <= 32'd0;  irqr[c] <= 1'b0;   smpl[c] <= 8'd0;
                dupd[c] <= 2'd0;
            end
        end
        else begin
                                                                              
            if (ACK_O == 1'b1)                            ACK_O <= 1'b0;
            else if (exthit != 4'd0 ||
                     (CYC_I == 1'b1 && STB_I == 1'b1 && WE_I == 1'b0))
                                                          ACK_O <= 1'b1;

                                                                             
            if (CYC_O == 1'b0 && STB_O == 1'b0 && reqv != 4'd0) begin
                CYC_O <= 1'b1;
                STB_O <= 1'b1;
            end
            else if (CYC_O == 1'b1 && STB_O == 1'b1 && ACK_I == 1'b1) begin
                CYC_O <= 1'b0;
                STB_O <= 1'b0;
            end

            for (c = 0; c < 4; c = c + 1) begin
                p  = (c + 3) % 4;                                               
                cc = c[1:0];
                pp = p[1:0];

                eidx = (a9 == base(cc))        ? 2'd0 :
                       (a9 == base(cc) + 9'd4) ? 2'd1 : 2'd2;

                                         
                if (c == 0) begin
                    wena  = exthit[0];
                    waddr = eidx;
                    wdata = slave_DAT_I;
                    wsel  = SEL_I;
                end
                else begin
                    wena  = exthit[c] | (ismod[p] & dupd[p][1]);
                    waddr = exthit[c] ? eidx :
                            ( adk_con[p] & ~adk_con[p+4]) ? 2'd2 :
                            (~adk_con[p] &  adk_con[p+4]) ? 2'd1 :
                            (dupd[p] == 2'b10)            ? 2'd2 : 2'd1;
                    wsel  = exthit[c] ? SEL_I :
                            ( adk_con[p] & ~adk_con[p+4]) ? 4'b1100 :
                            (~adk_con[p] &  adk_con[p+4]) ? 4'b0011 :
                            (dupd[p] == 2'b10)            ? 4'b1100 : 4'b0011;
                    wdata = exthit[c] ? slave_DAT_I : { 16'd0, dat[p] };
                end

                dena  = dma_con[9] & dma_con[c];
                ddone = (selch == cc) & ACK_I;

                                                                             
                if (irqr[c] == 1'b1)  irqr[c] <= 1'b0;
                if (dupd[c] != 2'd0)  dupd[c] <= 2'd0;

                                                                             
                if (st[c] == M_IDLE && dena == 1'b0 && wena == 1'b1 &&
                    waddr == 2'd2 && wsel[1:0] != 2'b00) begin
                    st[c]   <= M_DIRECT;
                    lenl[c] <= 17'd2;
                    perl[c] <= per[c];
                    evw[c]  <= 1'b0;
                    avl[c]  <= 2'd0;
                end
                else if ((st[c] == M_DIRECT && dena == 1'b1) ||
                         (st[c] == M_DMA    && dena == 1'b0)) begin
                    st[c] <= M_IDLE;
                end
                else if (st[c] == M_IDLE && dena == 1'b1 &&
                         line_start == 1'b1 && len[c] > 16'd0) begin
                    st[c]   <= M_DMA;
                    dadr[c] <= loc[c];
                    lenl[c] <= { len[c], 1'b0 };
                    perl[c] <= per[c];
                    irqr[c] <= 1'b1;
                    evw[c]  <= 1'b0;
                    avl[c]  <= 2'd0;
                    dreq[c] <= 1'b1;
                end
                else if (st[c] == M_DMA && line_start == 1'b1 &&
                         avl[c] < 2'd2) begin
                    dreq[c] <= 1'b1;
                end
                else if (st[c] == M_DMA && ddone == 1'b1) begin
                    dreq[c] <= 1'b0;
                    avl[c]  <= avl[c] + 2'd1;
                    dadr[c] <= dadr[c] + 32'd2;
                end

                                                                            
                if ((st[c] == M_DIRECT || st[c] == M_DMA) &&
                    pulse_color == 1'b1) begin
                    if (perl[c] > 16'd1) begin
                        perl[c] <= perl[c] - 16'd1;               
                    end
                    else begin
                        perl[c] <= per[c];                        

                        if (ismod[c] == 1'b0)      dupd[c] <= 2'b01;        
                        else if (evw[c] == 1'b0)   dupd[c] <= 2'b10;
                        else                       dupd[c] <= 2'b11;

                        if (ismod[c] == 1'b1)      evw[c] <= ~evw[c];

                        if (lenl[c][0] == 1'b0)    smpl[c] <= dat[c][15:8];      
                        else                       smpl[c] <= dat[c][7:0];

                        if (avl[c] > 2'd0 &&                                 
                            (ismod[c] == 1'b1 || lenl[c][0] == 1'b1)) begin
                            if (avl[c] == 2'd2) dat[c] <= dat2[c];
                            avl[c] <= avl[c] - 2'd1;
                        end

                        if ((ismod[c] == 1'b1 && lenl[c] <= 17'd2) ||        
                            lenl[c] <= 17'd1) begin
                            lenl[c] <= 17'd0;
                            st[c]   <= M_IDLE;
                            if (st[c] == M_DIRECT) irqr[c] <= 1'b1;
                        end
                        else if (ismod[c] == 1'b1) lenl[c] <= lenl[c] - 17'd2;
                        else                       lenl[c] <= lenl[c] - 17'd1;
                    end
                end

                                                                             
                if (wena == 1'b1) begin
                    if (waddr == 2'd0 && wsel[0]) loc[c][7:0]   <= wdata[7:0];
                    if (waddr == 2'd0 && wsel[1]) loc[c][15:8]  <= wdata[15:8];
                    if (waddr == 2'd0 && wsel[2]) loc[c][23:16] <= wdata[23:16];
                    if (waddr == 2'd0 && wsel[3]) loc[c][31:24] <= wdata[31:24];
                    if (waddr == 2'd1 && wsel[0]) per[c][7:0]   <= wdata[7:0];
                    if (waddr == 2'd1 && wsel[1]) per[c][15:8]  <= wdata[15:8];
                    if (waddr == 2'd1 && wsel[2]) len[c][7:0]   <= wdata[23:16];
                    if (waddr == 2'd1 && wsel[3]) len[c][15:8]  <= wdata[31:24];
                    if (waddr == 2'd2 && wsel[0]) dat[c][7:0]   <= wdata[7:0];
                    if (waddr == 2'd2 && wsel[1]) dat[c][15:8]  <= wdata[15:8];
                    if (waddr == 2'd2 && wsel[2]) vol[c]        <= wdata[22:16];
                end
                else if (ddone == 1'b1) begin
                    if (avl[c] == 2'd0) begin
                        if (dadr[c][1] == 1'b0) dat[c]  <= master_DAT_I[31:16];
                        else                    dat[c]  <= master_DAT_I[15:0];
                    end
                    else begin
                        if (dadr[c][1] == 1'b0) dat2[c] <= master_DAT_I[31:16];
                        else                    dat2[c] <= master_DAT_I[15:0];
                    end
                end
            end
        end
    end

endmodule


                                                                                
                  
                                                                                
module reference_tb;

                                                                              
    integer pass_count      = 0;
    integer total_count     = 0;
    integer total_op_cycles = 0;
    integer op_count        = 0;
                                                
    integer grading_count = 0, grading_passed = 0;
    integer grading_raw_start = 0, grading_errors_start = 0;
    task grading_phase;
        input [511:0] group_id;
        input [511:0] check_id;
        reg passed;
        begin
            passed = total_count > grading_raw_start &&
                     total_count - pass_count == grading_errors_start;
            grading_count = grading_count + 1;
            if (passed) begin
                grading_passed = grading_passed + 1;
                $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"%0s\",\"passed\":true}", group_id, check_id);
            end else
                $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"%0s\",\"passed\":false}", group_id, check_id);
            grading_raw_start = total_count;
            grading_errors_start = total_count - pass_count;
        end
    endtask
                                              

    integer first_fail_cycle = -1;
    integer fails_shown      = 0;

                                                                              
    reg CLK_I   = 1'b0;
    reg reset_n = 1'b1;
    always #5 CLK_I = ~CLK_I;

    integer cyc = 0;
    always @(posedge CLK_I) cyc = cyc + 1;

                                                                              
    reg [31:0] master_DAT_I = 32'd0;
    reg        ACK_I        = 1'b0;
    reg        CYC_I        = 1'b0;
    reg        STB_I        = 1'b0;
    reg        WE_I         = 1'b0;
    reg [8:2]  ADR_I        = 7'd0;
    reg [3:0]  SEL_I        = 4'd0;
    reg [31:0] slave_DAT_I  = 32'd0;
    reg        pulse_color  = 1'b0;
    reg        line_start   = 1'b0;
    reg [10:0] dma_con      = 11'd0;
    reg [14:0] adk_con      = 15'd0;

                                                                              
    wire        q_CYC_O, q_STB_O, q_WE_O, q_ACK_O;
    wire [31:2] q_ADR_O;
    wire [3:0]  q_SEL_O, q_audio_irq;
    wire [5:0]  q_v0, q_v1, q_v2, q_v3;
    wire [7:0]  q_s0, q_s1, q_s2, q_s3;

    ocs_audio dut(
        .CLK_I(CLK_I), .reset_n(reset_n),
        .CYC_O(q_CYC_O), .STB_O(q_STB_O), .WE_O(q_WE_O), .ADR_O(q_ADR_O),
        .SEL_O(q_SEL_O), .master_DAT_I(master_DAT_I), .ACK_I(ACK_I),
        .CYC_I(CYC_I), .STB_I(STB_I), .WE_I(WE_I), .ADR_I(ADR_I),
        .SEL_I(SEL_I), .slave_DAT_I(slave_DAT_I), .ACK_O(q_ACK_O),
        .pulse_color(pulse_color), .line_start(line_start),
        .dma_con(dma_con), .adk_con(adk_con), .audio_irq(q_audio_irq),
        .volume0(q_v0), .volume1(q_v1), .volume2(q_v2), .volume3(q_v3),
        .sample0(q_s0), .sample1(q_s1), .sample2(q_s2), .sample3(q_s3)
    );

                                                                               
    wire        g_CYC_O, g_STB_O, g_WE_O, g_ACK_O;
    wire [31:2] g_ADR_O;
    wire [3:0]  g_SEL_O, g_audio_irq;
    wire [5:0]  g_v0, g_v1, g_v2, g_v3;
    wire [7:0]  g_s0, g_s1, g_s2, g_s3;

    ocs_audio_gold gold(
        .CLK_I(CLK_I), .reset_n(reset_n),
        .CYC_O(g_CYC_O), .STB_O(g_STB_O), .WE_O(g_WE_O), .ADR_O(g_ADR_O),
        .SEL_O(g_SEL_O), .master_DAT_I(master_DAT_I), .ACK_I(ACK_I),
        .CYC_I(CYC_I), .STB_I(STB_I), .WE_I(WE_I), .ADR_I(ADR_I),
        .SEL_I(SEL_I), .slave_DAT_I(slave_DAT_I), .ACK_O(g_ACK_O),
        .pulse_color(pulse_color), .line_start(line_start),
        .dma_con(dma_con), .adk_con(adk_con), .audio_irq(g_audio_irq),
        .volume0(g_v0), .volume1(g_v1), .volume2(g_v2), .volume3(g_v3),
        .sample0(g_s0), .sample1(g_s1), .sample2(g_s2), .sample3(g_s3)
    );

                                                                                
                                                                           
                                                                                
                                            
                                                                                
    function [31:0] memword;
        input [31:2] wa;
        memword = { 2'b01, wa[15:2], 2'b10, ~wa[15:2] };
    endfunction

    integer ack_lat = 0;                                                       
    integer ack_wait = 0;

    always @(negedge CLK_I) begin
        if (reset_n === 1'b0) begin
            ACK_I    <= 1'b0;
            ack_wait <= 0;
        end
        else if (q_CYC_O === 1'b1 && q_STB_O === 1'b1 && ACK_I !== 1'b1) begin
            if (ack_wait >= ack_lat) begin
                ACK_I        <= 1'b1;
                master_DAT_I <= memword(q_ADR_O);
                ack_wait     <= 0;
            end
            else ack_wait <= ack_wait + 1;
        end
        else begin
            ACK_I    <= 1'b0;
            ack_wait <= 0;
        end
    end

                                                                                
                                                                          
                                                                           
                                                                 
                                                                                
    integer pc_div = 8,  pc_cnt = 0;
    integer ls_div = 64, ls_cnt = 0;
    reg     pulses_on  = 1'b0;
    reg     ls_pending = 1'b0;

    always @(negedge CLK_I) begin
        if (!pulses_on) begin
            pulse_color <= 1'b0;
            line_start  <= 1'b0;
            pc_cnt       = 0;
            ls_cnt       = 0;
            ls_pending  <= 1'b0;
        end
        else begin
            pc_cnt = pc_cnt + 1;
            if (pc_cnt >= pc_div) begin pulse_color <= 1'b1; pc_cnt = 0; end
            else                        pulse_color <= 1'b0;

            ls_cnt = ls_cnt + 1;
            if (ls_cnt >= ls_div) begin ls_pending <= 1'b1; ls_cnt = 0; end

            if ((ls_pending || ls_cnt == 0) &&
                !(q_CYC_O === 1'b1 && q_STB_O === 1'b1)) begin
                line_start <= 1'b1;
                ls_pending <= 1'b0;
            end
            else line_start <= 1'b0;
        end
    end

                                                                                
                                                                              
                                                                              
                                                             
                                                                                
    reg compare_on = 1'b0;
    reg ok;

    always @(negedge CLK_I) if (compare_on && reset_n === 1'b1) begin
        total_count = total_count + 1;
        ok = (q_ACK_O      === g_ACK_O)     &&
             (q_CYC_O      === g_CYC_O)     &&
             (q_STB_O      === g_STB_O)     &&
             (q_WE_O       === g_WE_O)      &&
             (q_SEL_O      === g_SEL_O)     &&
             (q_audio_irq  === g_audio_irq) &&
             (q_v0 === g_v0) && (q_v1 === g_v1) &&
             (q_v2 === g_v2) && (q_v3 === g_v3) &&
             (q_s0 === g_s0) && (q_s1 === g_s1) &&
             (q_s2 === g_s2) && (q_s3 === g_s3) &&
             ((q_CYC_O !== 1'b1) || (q_STB_O !== 1'b1) ||
              (q_ADR_O === g_ADR_O));
        if (ok) pass_count = pass_count + 1;
        else begin
            if (first_fail_cycle < 0) first_fail_cycle = cyc;
            if (fails_shown < 12) begin
                fails_shown = fails_shown + 1;
                $display("FAIL cyc=%0d bus dut=%b%b%b%b/%b gold=%b%b%b%b/%b adr=%h/%h",
                         cyc, q_CYC_O, q_STB_O, q_WE_O, q_ACK_O, q_SEL_O,
                         g_CYC_O, g_STB_O, g_WE_O, g_ACK_O, g_SEL_O,
                         q_ADR_O, g_ADR_O);
                $display("          irq=%h/%h vol=%0d,%0d,%0d,%0d / %0d,%0d,%0d,%0d smp=%h%h%h%h / %h%h%h%h",
                         q_audio_irq, g_audio_irq,
                         q_v0, q_v1, q_v2, q_v3, g_v0, g_v1, g_v2, g_v3,
                         q_s0, q_s1, q_s2, q_s3, g_s0, g_s1, g_s2, g_s3);
            end
        end
    end

                                                                        
    task chk;
        input [639:0] nm;
        input         cond;
        begin
            total_count = total_count + 1;
            if (cond === 1'b1) pass_count = pass_count + 1;
            else begin
                if (first_fail_cycle < 0) first_fail_cycle = cyc;
                if (fails_shown < 12) begin
                    fails_shown = fails_shown + 1;
                    $display("FAIL cyc=%0d directed: %0s", cyc, nm);
                end
            end
        end
    endtask

    task step; begin @(negedge CLK_I); end endtask

                                                                                
                                                                           
                                                                           
                                                          
                                                                                
    integer k;

    task slv_write;                                                         
        input [8:0]  a9;
        input [3:0]  sel;
        input [31:0] d;
        begin
            ADR_I       = a9[8:2];
            SEL_I       = sel;
            slave_DAT_I = d;
            CYC_I = 1'b1; STB_I = 1'b1; WE_I = 1'b1;
            k = 0;
            step; k = 1;
            while (q_ACK_O !== 1'b1 && k < 8) begin step; k = k + 1; end
            if (q_ACK_O === 1'b1) begin
                op_count        = op_count + 1;
                total_op_cycles = total_op_cycles + k + 1;
            end
            chk("decoded write acknowledged at L=2", (q_ACK_O === 1'b1) && (k == 1));
            CYC_I = 1'b0; STB_I = 1'b0; WE_I = 1'b0;
            step;
        end
    endtask

    task slv_write_undec;                                                     
        input [8:0]  a9;
        input [3:0]  sel;
        input [31:0] d;
        begin
            ADR_I       = a9[8:2];
            SEL_I       = sel;
            slave_DAT_I = d;
            CYC_I = 1'b1; STB_I = 1'b1; WE_I = 1'b1;
            for (k = 0; k < 4; k = k + 1) begin
                step;
                chk("undecoded write is never acknowledged", q_ACK_O === 1'b0);
            end
            CYC_I = 1'b0; STB_I = 1'b0; WE_I = 1'b0;
            step;
        end
    endtask

    task slv_read;                                                             
        input [8:0] a9;
        begin
            ADR_I = a9[8:2];
            SEL_I = 4'b1111;
            CYC_I = 1'b1; STB_I = 1'b1; WE_I = 1'b0;
            step;
            chk("read acknowledged after one clock", q_ACK_O === 1'b1);
            CYC_I = 1'b0; STB_I = 1'b0;
            step;
            chk("ACK_O falls again after one cycle", q_ACK_O === 1'b0);
        end
    endtask

                                                     
    function [8:0] reg_addr;
        input integer c;
        input integer w;
        reg_addr = 9'h0A0 + c * 16 + w * 4;
    endfunction

                                                                                
               
                                                                                
    integer seed = 32'h5EED_A0D1;
    integer i, ch, wo, samp_seen;

    initial begin
                                                                                
                                                                              
        #1 reset_n = 1'b0;
        repeat (4) step;
                                                                            
                              
        chk("reset: CYC_O low",        q_CYC_O     === 1'b0);
        chk("reset: STB_O low",        q_STB_O     === 1'b0);
        chk("reset: WE_O low",         q_WE_O      === 1'b0);
        chk("reset: SEL_O all ones",   q_SEL_O     === 4'b1111);
        chk("reset: ADR_O zero",       q_ADR_O     === 30'd0);
        chk("reset: ACK_O low",        q_ACK_O     === 1'b0);
        chk("reset: audio_irq zero",   q_audio_irq === 4'b0000);
        chk("reset: volume0 zero",     q_v0        === 6'd0);
        chk("reset: volume1 zero",     q_v1        === 6'd0);
        chk("reset: volume2 zero",     q_v2        === 6'd0);
        chk("reset: volume3 zero",     q_v3        === 6'd0);
        chk("reset: sample0 zero",     q_s0        === 8'd0);
        chk("reset: sample1 zero",     q_s1        === 8'd0);
        chk("reset: sample2 zero",     q_s2        === 8'd0);
        chk("reset: sample3 zero",     q_s3        === 8'd0);

        reset_n    = 1'b1;
        compare_on = 1'b1;
        step;

                                                    
        grading_phase("F01_reset", "initial_state");
                                                  
                                                                                
                                                                
        for (ch = 0; ch < 4; ch = ch + 1)
            for (wo = 0; wo < 3; wo = wo + 1)
                slv_write(reg_addr(ch, wo), 4'b1111, 32'h1234_5678 + ch*16 + wo);
                                                             
        for (ch = 0; ch < 4; ch = ch + 1)
            slv_write_undec(reg_addr(ch, 3), 4'b1111, 32'hDEAD_BEEF);
                                                         
        slv_write_undec(9'h000, 4'b1111, 32'hA5A5_5A5A);
        slv_write_undec(9'h090, 4'b0001, 32'h0000_0001);
        slv_write_undec(9'h0E0, 4'b1000, 32'h8000_0000);
        slv_write_undec(9'h0FC, 4'b1111, 32'hFFFF_FFFF);
                                                                       
        slv_read(9'h0A0);
        slv_read(9'h0AC);
        slv_read(9'h000);
        slv_read(9'h0FC);
        repeat (6) step;

                                                    
        grading_phase("F02_register_protocol", "decode_and_ack");
                                                  
                                                                                
                                                                          
                                                 
        reset_n = 1'b0; repeat (2) step; reset_n = 1'b1; step;
        dma_con = 11'd0;
        adk_con = 15'd0;
        slv_write(9'h0A0, 4'b1111, 32'h0000_2000);                            
        slv_write(9'h0A4, 4'b1111, 32'h0004_0003);                         
        chk("volume0 still 0 before AUD0VOL is written", q_v0 === 6'd0);
        pulses_on = 1'b1;
        slv_write(9'h0A8, 4'b1111, 32'h0028_7F80);                               
        chk("volume0 reads back the written 40", q_v0 === 6'd40);
                                                                             
        samp_seen = 0;
        for (i = 0; i < 40 && samp_seen == 0; i = i + 1) begin
            step;
            if (q_s0 === 8'h7F) samp_seen = 1;
        end
        chk("DIRECT plays the high byte first", q_s0 === 8'h7F);
        samp_seen = 0;
        for (i = 0; i < 40 && samp_seen == 0; i = i + 1) begin
            step;
            if (q_s0 === 8'h80) samp_seen = 1;
        end
        chk("DIRECT plays the low byte second", q_s0 === 8'h80);
        repeat (30) step;
        chk("DIRECT leaves sample0 at the low byte", q_s0 === 8'h80);
        chk("DIRECT one-shot does not restart", q_s0 === 8'h80);

                                                                                
        slv_write(9'h0A8, 4'b0100, 32'h0018_0000);                        
        chk("volume0 becomes 24", q_v0 === 6'd24);
        repeat (40) step;
        chk("volume-only write started no playback", q_s0 === 8'h80);
                                                            
        slv_write(9'h0A8, 4'b0100, 32'h0040_0000);
        chk("volume_reg 64 clamps to 63", q_v0 === 6'd63);
        slv_write(9'h0A8, 4'b0100, 32'h007F_0000);
        chk("volume_reg 127 clamps to 63", q_v0 === 6'd63);
        slv_write(9'h0A8, 4'b0100, 32'h0000_0000);
        chk("volume_reg 0 reads 0", q_v0 === 6'd0);
        pulses_on = 1'b0;
        repeat (6) step;

                                                    
        grading_phase("F03_direct_playback", "samples_and_volume");
                                                  
                                                                               
        reset_n = 1'b0; repeat (2) step; reset_n = 1'b1; step;
        slv_write(9'h0A0, 4'b1111, 32'h0000_3000);
        slv_write(9'h0A4, 4'b1111, 32'h0006_0004);                         
        slv_write(9'h0A8, 4'b1111, 32'h0030_0000);                   
        pulses_on = 1'b1;
        ls_div    = 40;
        dma_con   = 11'b010_0000_0001;                                        
        repeat (500) step;
        chk("volume0 unchanged across a DMA block", q_v0 === 6'd48);
                                                              
        dma_con = 11'b010_0000_0000;
        repeat (120) step;
        dma_con = 11'b010_0000_0001;
        repeat (200) step;
        dma_con = 11'd0;
        repeat (60) step;

                                                    
        grading_phase("F04_dma_playback", "enable_transitions");
                                                  
                                                                               
        reset_n = 1'b0; repeat (2) step; reset_n = 1'b1; step;
        for (ch = 0; ch < 4; ch = ch + 1) begin
            slv_write(reg_addr(ch, 0), 4'b1111, 32'h0000_4000 + ch * 32'h100);
            slv_write(reg_addr(ch, 1), 4'b1111,
                      ((32'd3 + ch) << 16) | (32'd2 + ch * 3));
            slv_write(reg_addr(ch, 2), 4'b1111,
                      ((32'd20 + ch * 8) << 16) | (32'h1000 + ch * 32'h1111));
        end
        dma_con = 11'b010_0000_1111;
        ls_div  = 30;
        pc_div  = 6;
        repeat (700) step;
        ack_lat = 1;
        repeat (400) step;
        ack_lat = 2;
        repeat (400) step;
        ack_lat = 0;

        // IC_ATLAS_FUNCTIONAL_INSTRUMENTATION_BEGIN
        grading_phase("F05_multiple_channels", "four_channels");
                                                  
                                                                               
        adk_con = 15'h0001;                                                      
        repeat (250) step;
        chk("volume modulation drives volume1 to zero", q_v1 === 6'd0);
        chk("a volume modulator is itself silenced",    q_v0 === 6'd0);
        adk_con = 15'h0010;                                                      
        repeat (250) step;
        adk_con = 15'h0011;                                         
        repeat (300) step;
        adk_con = 15'h00FF;                                               
        repeat (400) step;
        chk("every channel is a modulator, so all volumes are zero",
            (q_v0 === 6'd0) && (q_v1 === 6'd0) &&
            (q_v2 === 6'd0) && (q_v3 === 6'd0));
        adk_con = 15'h0088;                                                      
        repeat (300) step;
        adk_con = 15'd0;
        repeat (200) step;
        chk("volume0 returns once the modulator bit clears", q_v0 === 6'd20);

                                                    
        grading_phase("F06_modulation", "volume_period_chain");
                                                  
                                                                               
        dma_con = 11'd0;
        repeat (20) step;
        slv_write(9'h0A4, 4'b1111, 32'h0001_0000);                          
        slv_write(9'h0A8, 4'b1111, 32'h003F_A55A);
        repeat (60) step;
        slv_write(9'h0A4, 4'b1111, 32'h0000_0000);                   
        dma_con = 11'b010_0000_0001;
        repeat (150) step;
        chk("a zero-length DMA block never starts", q_audio_irq[0] === 1'b0);
        slv_write(9'h0A4, 4'b1111, 32'h0001_0001);                          
        repeat (200) step;
        slv_write(9'h0A4, 4'b1111, 32'hFFFF_0002);                        
        repeat (300) step;
        adk_con = 15'h0001;
        slv_write(9'h0A4, 4'b1111, 32'h0002_0000);                              
        repeat (250) step;
        dma_con = 11'd0;
        adk_con = 15'd0;
        repeat (40) step;

                                                    
        grading_phase("F07_boundary_lengths", "length_and_period");
                                                  
                                                                               
                                                                                
                                       
        reset_n = 1'b0; repeat (2) step; reset_n = 1'b1; step;
        for (ch = 0; ch < 4; ch = ch + 1) begin
            slv_write(reg_addr(ch, 0), 4'b1111, 32'h0001_0000 + ch * 32'h2000);
            slv_write(reg_addr(ch, 1), 4'b1111, 32'h0008_0020);
            slv_write(reg_addr(ch, 2), 4'b1111, 32'h0020_0000);
        end
        ls_div  = 90;
        pc_div  = 11;
        dma_con = 11'b010_0000_1111;
        repeat (900) step;
                                                                              
        ack_lat = 2;
        repeat (600) step;
        ack_lat = 0;
        dma_con = 11'd0;
        repeat (60) step;

                                                    
        grading_phase("F08_arbitration", "priority_and_stalls");
                                                  
                                                                               
        pulses_on = 1'b1;
        for (i = 0; i < 900; i = i + 1) begin
            case ({$random(seed)} % 8)
              0: begin
                 ch = {$random(seed)} % 4;
                 wo = {$random(seed)} % 3;
                 slv_write(reg_addr(ch, wo), ({$random(seed)} % 15) + 1,
                           {$random(seed)});
              end
              1: dma_con = {$random(seed)} & 11'b010_0000_1111;
              2: dma_con = 11'b010_0000_0000 | ({$random(seed)} & 11'h00F);
              3: adk_con = {$random(seed)} & 15'h00FF;
              4: begin
                 ack_lat = {$random(seed)} % 3;
                 pc_div  = 3  + ({$random(seed)} % 12);
                 ls_div  = 25 + ({$random(seed)} % 70);
              end
              5: slv_read(({$random(seed)} % 128) * 4);
              6: slv_write_undec(reg_addr({$random(seed)} % 4, 3),
                                 {$random(seed)} % 16, {$random(seed)});
              7: begin
                 ch = {$random(seed)} % 4;
                 wo = {$random(seed)} % 3;
                 slv_write(reg_addr(ch, wo), 4'b1111, {$random(seed)});
              end
            endcase
            repeat ({$random(seed)} % 7) step;
        end

                                                    
        grading_phase("F09_random_mix", "operations_900");
                                                  
                                                                                
                                                                         
        #3 reset_n = 1'b0;
        #1 ;
        chk("async reset clears CYC_O without a clock edge", q_CYC_O === 1'b0);
        chk("async reset clears ACK_O without a clock edge", q_ACK_O === 1'b0);
        chk("async reset clears audio_irq",  q_audio_irq === 4'b0000);
        chk("async reset clears sample0",    q_s0 === 8'd0);
        chk("async reset holds SEL_O at ones", q_SEL_O === 4'b1111);
        chk("async reset holds WE_O low",      q_WE_O  === 1'b0);
        #6;
        repeat (2) step;
        reset_n = 1'b1;
        step;
        dma_con = 11'b010_0000_1111;
        adk_con = 15'h0011;
        ls_div  = 45;
        pc_div  = 7;
        for (ch = 0; ch < 4; ch = ch + 1) begin
            slv_write(reg_addr(ch, 0), 4'b1111, 32'h0000_5000 + ch * 32'h400);
            slv_write(reg_addr(ch, 1), 4'b1111, 32'h0005_0006);
            slv_write(reg_addr(ch, 2), 4'b1111, 32'h0038_2468);
        end
        repeat (600) step;
        for (i = 0; i < 200; i = i + 1) begin
            case ({$random(seed)} % 4)
              0: slv_write(reg_addr({$random(seed)} % 4, {$random(seed)} % 3),
                           4'b1111, {$random(seed)});
              1: dma_con = 11'b010_0000_0000 | ({$random(seed)} & 11'h00F);
              2: adk_con = {$random(seed)} & 15'h00FF;
              3: ack_lat = {$random(seed)} % 3;
            endcase
            repeat (1 + ({$random(seed)} % 6)) step;
        end
        pulses_on = 1'b0;
        repeat (20) step;

                                                    
        grading_phase("F10_async_reset", "recovery_and_mix");
        check_offedge_reset;
        grading_phase("F10_async_reset", "offedge_assertion");
        if (grading_count == 11)
            $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":%0d,\"passed_count\":%0d}", grading_count, grading_passed);
                                                  
        report;
        $finish;
    end

    task check_offedge_reset;
        integer saved_cycles, saved_ops;
        begin
            saved_cycles = total_op_cycles;
            saved_ops = op_count;
            compare_on = 1'b0;
            reset_n = 1'b0;
            dma_con = 11'd0;
            adk_con = 15'd0;
            CYC_I = 1'b0; STB_I = 1'b0; WE_I = 1'b0;
            repeat (2) step;
            reset_n = 1'b1;
            step;
            slv_write(9'h0a8, 4'b1100, 32'h00380000);
            CYC_I = 1'b1; STB_I = 1'b1; WE_I = 1'b0;
            step;
            chk("offedge reset begins with ACK high", q_ACK_O === 1'b1);
            chk("offedge reset begins with nonzero channel state", q_v0 === 6'd56);
            CYC_I = 1'b0; STB_I = 1'b0;
            #1 reset_n = 1'b0;
            #1;
            chk("reset state reached before next rising edge",
                {q_CYC_O, q_STB_O, q_ACK_O, q_ADR_O, q_audio_irq, q_v0, q_v1, q_v2, q_v3, q_s0, q_s1, q_s2, q_s3} === 93'd0);
            chk("reset constants remain valid", q_WE_O === 1'b0 && q_SEL_O === 4'b1111);
            repeat (2) step;
            total_op_cycles = saved_cycles;
            op_count = saved_ops;
        end
    endtask

    task report;
        begin
            $display("IC_ATLAS_METRIC=pass_count=%0d",      pass_count);
            $display("IC_ATLAS_METRIC=total_count=%0d",     total_count);
            $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
            $display("IC_ATLAS_METRIC=op_count=%0d",        op_count);
            if (pass_count !== total_count)
                $display("SUMMARY: %0d of %0d observations failed, first at cycle %0d",
                         total_count - pass_count, total_count, first_fail_cycle);
            else
                $display("SUMMARY: %0d observations, all matched", total_count);
        end
    endtask

                                                                                
                                                                            
    initial begin
        #6000000;
        $display("WATCHDOG: simulation did not finish");
        report;
        $finish;
    end

endmodule
