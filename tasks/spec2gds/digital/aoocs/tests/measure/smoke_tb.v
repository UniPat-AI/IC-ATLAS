                                                                                
                                                
  
                                     
  
                                                                               
                                                                               
                                                                                
                                                                              
                                                                                 
                                                                               
                                                                             
                                                                           
                                                                                
                                                                              
                                                                      
  
                                                                         
  
                                                                              
                                                                          
                                                                      
                                       
                                                                           
                                                                              
                                                                              
                                                                              
                                                                               
                                                                      
                                           
                                        
                                            
                                    
  
                                                                           
                                                                              
                                                                           
                                                                  
  
             
                                                                   
                    
                                                              
  
                                                                              
                                                                       
                                                     
                                                                                

`timescale 1ns / 1ps

module smoke_tb;

                                                                              
    integer pass_count      = 0;
    integer total_count     = 0;
    integer total_op_cycles = 0;
    integer op_count        = 0;

    integer fails = 0;

                                                                              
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

                                                                              
    wire        CYC_O, STB_O, WE_O, ACK_O;
    wire [31:2] ADR_O;
    wire [3:0]  SEL_O, audio_irq;
    wire [5:0]  volume0, volume1, volume2, volume3;
    wire [7:0]  sample0, sample1, sample2, sample3;

    ocs_audio dut(
        .CLK_I(CLK_I), .reset_n(reset_n),
        .CYC_O(CYC_O), .STB_O(STB_O), .WE_O(WE_O), .ADR_O(ADR_O),
        .SEL_O(SEL_O), .master_DAT_I(master_DAT_I), .ACK_I(ACK_I),
        .CYC_I(CYC_I), .STB_I(STB_I), .WE_I(WE_I), .ADR_I(ADR_I),
        .SEL_I(SEL_I), .slave_DAT_I(slave_DAT_I), .ACK_O(ACK_O),
        .pulse_color(pulse_color), .line_start(line_start),
        .dma_con(dma_con), .adk_con(adk_con), .audio_irq(audio_irq),
        .volume0(volume0), .volume1(volume1),
        .volume2(volume2), .volume3(volume3),
        .sample0(sample0), .sample1(sample1),
        .sample2(sample2), .sample3(sample3)
    );

                                                                            
                                                                       
                                                                           
                                                                       
      
                                                                
                                                               
                                                               
                                                                 
                                               
                                                                          
      
                                                                            
                                                                            
    function [8:0] AUDxLC;  input integer c; AUDxLC  = 9'h0A0 + c*16 + 0; endfunction
    function [8:0] AUDxLEN; input integer c; AUDxLEN = 9'h0A0 + c*16 + 4; endfunction
    function [8:0] AUDxVOL; input integer c; AUDxVOL = 9'h0A0 + c*16 + 8; endfunction
    function [8:0] AUDxOFF; input integer c; AUDxOFF = 9'h0A0 + c*16 + 12; endfunction

                                                                        
    localparam [10:0] DMAEN  = 11'h200;
    localparam [10:0] AUD0EN = 11'h001;
    localparam [10:0] AUD1EN = 11'h002;
    localparam [10:0] AUD2EN = 11'h004;
    localparam [10:0] AUD3EN = 11'h008;

                                                                             
                                                      
    localparam [14:0] USE0V1 = 15'h0001;
    localparam [14:0] USE0P1 = 15'h0010;

                                                                            
                                                                               
                                                                               
                                                                            
    function [31:0] memword;
        input [31:2] wa;
        begin
            case (wa)
              (32'h0000_2000 >> 2): memword = 32'h1122_3344;
              (32'h0000_2004 >> 2): memword = 32'h5566_7788;
              (32'h0000_2008 >> 2): memword = 32'h99AA_BBCC;
              (32'h0000_200C >> 2): memword = 32'hDDEE_FF01;
              default:              memword = 32'h0000_0000;
            endcase
        end
    endfunction

    always @(negedge CLK_I) begin
        if (reset_n === 1'b0) ACK_I <= 1'b0;
        else if (CYC_O === 1'b1 && STB_O === 1'b1 && ACK_I !== 1'b1) begin
            ACK_I        <= 1'b1;
            master_DAT_I <= memword(ADR_O);
        end
        else ACK_I <= 1'b0;
    end

                                                                            
                   
                                                                            
    task step; begin @(negedge CLK_I); end endtask

    task gap;
        input integer n;
        integer j;
        begin for (j = 0; j < n; j = j + 1) step; end
    endtask

    task chk;
        input [639:0] nm;
        input         cond;
        begin
            total_count = total_count + 1;
            if (cond === 1'b1) pass_count = pass_count + 1;
            else begin
                fails = fails + 1;
                if (fails <= 20) $display("FAIL cyc=%0d  %0s", cyc, nm);
            end
        end
    endtask

    task chk_eq;
        input [639:0] nm;
        input [31:0]  got;
        input [31:0]  want;
        begin
            total_count = total_count + 1;
            if (got === want) pass_count = pass_count + 1;
            else begin
                fails = fails + 1;
                if (fails <= 20)
                    $display("FAIL cyc=%0d  %0s: got 0x%h, expected 0x%h",
                             cyc, nm, got, want);
            end
        end
    endtask

                                                                            
                                                                              
                                                                            
                                                 
                                                                            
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
                                                               
            step; k = 1;
                                                                       
            while (ACK_O !== 1'b1 && k < 8) begin step; k = k + 1; end
            if (ACK_O === 1'b1) begin
                op_count        = op_count + 1;
                total_op_cycles = total_op_cycles + k + 1;
            end
            chk_eq("decoded write must be acknowledged with L = 2",
                   (ACK_O === 1'b1) ? (k + 1) : 32'hFFFF_FFFF, 32'd2);
            CYC_I = 1'b0; STB_I = 1'b0; WE_I = 1'b0;
            step;
            chk("ACK_O must be one cycle wide", ACK_O === 1'b0);
        end
    endtask

    task slv_write_undec;
        input [8:0]  a9;
        input [3:0]  sel;
        input [31:0] d;
        integer j;
        begin
            ADR_I       = a9[8:2];
            SEL_I       = sel;
            slave_DAT_I = d;
            CYC_I = 1'b1; STB_I = 1'b1; WE_I = 1'b1;
            for (j = 0; j < 4; j = j + 1) begin
                step;
                chk("a write to an undecoded address must not be acknowledged",
                    ACK_O === 1'b0);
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
            chk("a read must be acknowledged one clock after the request",
                ACK_O === 1'b1);
            CYC_I = 1'b0; STB_I = 1'b0;
            step;
            chk("a read's ACK_O must fall again after one cycle",
                ACK_O === 1'b0);
        end
    endtask

                                                                          
                                                                           
                                                                            
    task pc_pulse;
        begin
            pulse_color = 1'b1;
            step;
            pulse_color = 1'b0;
        end
    endtask

                                                                            
                                 
    task ls_pulse;
        integer guard;
        begin
            guard = 0;
            while ((CYC_O === 1'b1) && (STB_O === 1'b1) && (guard < 16)) begin
                step;
                guard = guard + 1;
            end
            line_start = 1'b1;
            step;
            line_start = 1'b0;
        end
    endtask

                                                              
    task settle;
        integer guard;
        begin
            guard = 0;
            while ((CYC_O === 1'b1) && (guard < 16)) begin
                step;
                guard = guard + 1;
            end
            step;
        end
    endtask

                                                                            
               
                                                                            
    integer c, w;

    initial begin
                                                                            
                                                       
                                                                            
                                                                              
        #1 reset_n = 1'b0;
        gap(4);
        chk_eq("reset: CYC_O = 0",        CYC_O,     32'd0);
        chk_eq("reset: STB_O = 0",        STB_O,     32'd0);
        chk_eq("reset: WE_O = 0",         WE_O,      32'd0);
        chk_eq("reset: ADR_O = 0",        ADR_O,     32'd0);
        chk_eq("reset: SEL_O = 4'b1111",  SEL_O,     32'hF);
        chk_eq("reset: ACK_O = 0",        ACK_O,     32'd0);
        chk_eq("reset: audio_irq = 0",    audio_irq, 32'd0);
        chk_eq("reset: volume0 = 0",      volume0,   32'd0);
        chk_eq("reset: volume1 = 0",      volume1,   32'd0);
        chk_eq("reset: volume2 = 0",      volume2,   32'd0);
        chk_eq("reset: volume3 = 0",      volume3,   32'd0);
        chk_eq("reset: sample0 = 0",      sample0,   32'd0);
        chk_eq("reset: sample1 = 0",      sample1,   32'd0);
        chk_eq("reset: sample2 = 0",      sample2,   32'd0);
        chk_eq("reset: sample3 = 0",      sample3,   32'd0);

        reset_n = 1'b1;
        step;

                                                                            
                                                              
                                                                            
        chk_eq("WE_O is 0 out of reset too",        WE_O,  32'd0);
        chk_eq("SEL_O is 4'b1111 out of reset too", SEL_O, 32'hF);

                                                                            
                                                                 
                                           
                                                                            
        for (c = 0; c < 4; c = c + 1) begin
            slv_write(AUDxLC(c),  4'b1111, 32'h0000_1000);
            slv_write(AUDxLEN(c), 4'b1111, 32'h0002_0001);
            slv_write(AUDxVOL(c), 4'b1111, 32'h0000_0000);
        end
                                                                          
        for (c = 0; c < 4; c = c + 1)
            slv_write_undec(AUDxOFF(c), 4'b1111, 32'hDEAD_BEEF);
                                                      
        slv_write_undec(9'h090, 4'b1111, 32'hA5A5_5A5A);
        slv_write_undec(9'h0E0, 4'b1111, 32'h5A5A_A5A5);
                                                                             
                                                                     
        slv_read(AUDxLC(0));
        slv_read(AUDxOFF(3));
        slv_read(9'h000);
        gap(4);

                                                                            
                                                                         
                                                  
                                                                            
                                                                         
                                                                
        slv_write(AUDxVOL(0), 4'b0100, 32'h0028_0000);                     
        chk_eq("volume0 reads back the written 40", volume0, 32'd40);
        chk_eq("writing channel 0's volume leaves channel 1 alone",
               volume1, 32'd0);
        slv_write(AUDxVOL(1), 4'b0100, 32'h0001_0000);                    
        chk_eq("volume1 reads back the written 1",  volume1, 32'd1);
        chk_eq("volume0 is unchanged by a write to channel 1",
               volume0, 32'd40);
        slv_write(AUDxVOL(2), 4'b0100, 32'h003F_0000);                     
        chk_eq("volume2 reads back the written 63", volume2, 32'd63);
                                                                             
                                                 
        slv_write(AUDxVOL(3), 4'b0100, 32'h0040_0000);                     
        chk_eq("volume 64 saturates to 63",         volume3, 32'd63);
        slv_write(AUDxVOL(3), 4'b0100, 32'h007F_0000);                      
        chk_eq("volume 127 saturates to 63",        volume3, 32'd63);
        slv_write(AUDxVOL(3), 4'b0100, 32'h0000_0000);                    
        chk_eq("volume 0 reads 0",                  volume3, 32'd0);
                                                                  
        slv_write(AUDxVOL(0), 4'b1000, 32'hFFFF_0000);
        chk_eq("SEL_I[3] alone does not change volume0", volume0, 32'd40);

                                                                            
                                                                           
                                                                            
                                                                              
                                                  
                                                                            
        reset_n = 1'b0; gap(2); reset_n = 1'b1; step;
        dma_con = 11'd0;
        adk_con = 15'd0;
        slv_write(AUDxLEN(0), 4'b1111, 32'h0004_0001);                     
        chk_eq("AUD0LEN/AUD0PER do not start playback", sample0, 32'd0);
        slv_write(AUDxVOL(0), 4'b1111, 32'h0028_7F80);                           
        chk_eq("the one-shot has not produced a sample yet", sample0, 32'd0);
        pc_pulse;                                                                
        chk_eq("one-shot sample 1 is AUD0DAT's high byte", sample0, 32'h7F);
        chk_eq("a one-shot does not interrupt on its first sample",
               audio_irq, 32'd0);
        gap(1);
        pc_pulse;
        chk_eq("one-shot sample 2 is AUD0DAT's low byte",  sample0, 32'h80);
        chk_eq("the one-shot interrupts on its last sample",
               audio_irq, 32'h1);
        gap(1);
        chk_eq("audio_irq is a one-cycle pulse", audio_irq, 32'd0);
        pc_pulse; gap(1);
        pc_pulse; gap(1);
        pc_pulse; gap(1);
        chk_eq("a one-shot plays exactly two samples and stops",
               sample0, 32'h80);
        chk_eq("and does not interrupt again", audio_irq, 32'd0);
                                                                              
                                                    
        slv_write(AUDxVOL(0), 4'b0100, 32'h0020_0000);
        pc_pulse; gap(1);
        pc_pulse; gap(1);
        chk_eq("a volume-only write starts no playback", sample0, 32'h80);

                                                                            
                                                                           
                                                                         
                                                                           
                                                                
                                                                            
        reset_n = 1'b0; gap(2); reset_n = 1'b1; step;
        dma_con = DMAEN | AUD0EN;
        adk_con = 15'd0;
        slv_write(AUDxLC(0),  4'b1111, 32'h0000_2000);                         
        slv_write(AUDxLEN(0), 4'b1111, 32'h0004_0001);                     
        slv_write(AUDxVOL(0), 4'b0100, 32'h0030_0000);               
        chk_eq("enabling DMA alone starts nothing", sample0, 32'd0);
        chk_eq("and interrupts nothing",            audio_irq, 32'd0);

                                                                                
                                                                             
        line_start = 1'b1;
        step;
        line_start = 1'b0;
        chk_eq("a DMA block interrupts when it starts", audio_irq, 32'h1);
        chk_eq("no other channel interrupts",           audio_irq, 32'h1);
                                                                           
                                                        
        settle;
        chk_eq("audio_irq is a one-cycle pulse here too", audio_irq, 32'd0);

                                                                               
                                                                        
        ls_pulse; settle;                                                    
        pc_pulse; chk_eq("DMA sample 1 = byte at 0x2000", sample0, 32'h11);
        gap(1);
        pc_pulse; chk_eq("DMA sample 2 = byte at 0x2001", sample0, 32'h22);
        gap(1);
        ls_pulse; settle;
        pc_pulse; chk_eq("DMA sample 3 = byte at 0x2002", sample0, 32'h33);
        gap(1);
        pc_pulse; chk_eq("DMA sample 4 = byte at 0x2003", sample0, 32'h44);
        gap(1);
        ls_pulse; settle;
        pc_pulse; chk_eq("DMA sample 5 = byte at 0x2004", sample0, 32'h55);
        gap(1);
        pc_pulse; chk_eq("DMA sample 6 = byte at 0x2005", sample0, 32'h66);
        gap(1);
        ls_pulse; settle;
        pc_pulse; chk_eq("DMA sample 7 = byte at 0x2006", sample0, 32'h77);
        chk_eq("a DMA block does not interrupt in mid-block",
               audio_irq, 32'd0);
        gap(1);
        pc_pulse;
        chk_eq("DMA sample 8 = byte at 0x2007", sample0, 32'h88);
                                                                       
        chk_eq("a DMA block does not interrupt when it ends", audio_irq, 32'd0);
        gap(1);
                                                                               
        pc_pulse; gap(1);
        pc_pulse; gap(1);
        chk_eq("a finished DMA block holds its last sample", sample0, 32'h88);
        chk_eq("and stays silent until the next scanline",   audio_irq, 32'd0);

                                                                        
        ls_pulse;
        chk_eq("the next scanline restarts the block and interrupts",
               audio_irq, 32'h1);
        settle;
        ls_pulse; settle;
        pc_pulse;
        chk_eq("the restarted block replays the first byte", sample0, 32'h11);
        gap(1);

                                                                           
                                                                          
                                                                           
        dma_con = DMAEN;
        gap(2);
        pc_pulse; gap(1);
        pc_pulse; gap(1);
        pc_pulse; gap(1);
        chk_eq("clearing AUD0EN stops the channel", sample0, 32'h11);
        dma_con = 11'd0;
        gap(4);

                                                    
        reset_n = 1'b0; gap(2); reset_n = 1'b1; step;
        dma_con = DMAEN | AUD0EN;
        slv_write(AUDxLC(0),  4'b1111, 32'h0000_2000);
        slv_write(AUDxLEN(0), 4'b1111, 32'h0000_0001);                     
        ls_pulse;
        chk_eq("a zero-length block does not interrupt", audio_irq, 32'd0);
        settle;
        chk_eq("a zero-length block issues no fetch", CYC_O, 32'd0);
        pc_pulse; gap(1);
        pc_pulse; gap(1);
        chk_eq("a zero-length block produces no sample", sample0, 32'd0);
        dma_con = 11'd0;
        gap(4);

                                                                            
                                                            
                                                                               
                                                                               
                                                     
                                                                            
        reset_n = 1'b0; gap(2); reset_n = 1'b1; step;
        dma_con = 11'd0;
        adk_con = 15'd0;
        slv_write(AUDxVOL(0), 4'b0100, 32'h0028_0000);                     
        slv_write(AUDxVOL(1), 4'b0100, 32'h0032_0000);                     
        chk_eq("volume0 is 40 with no modulation", volume0, 32'd40);
        chk_eq("volume1 is 50 with no modulation", volume1, 32'd50);
        adk_con = USE0V1;
        gap(1);
        chk_eq("a volume modulator's own output is forced to zero",
               volume0, 32'd0);
        chk_eq("its target is unaffected by the bit alone", volume1, 32'd50);
        adk_con = 15'd0;
        gap(1);
        chk_eq("clearing the bit restores volume0", volume0, 32'd40);
        adk_con = USE0P1;
        gap(1);
        chk_eq("a period modulator's own output is forced to zero too",
               volume0, 32'd0);
        adk_con = USE0V1 | USE0P1;
        gap(1);
        chk_eq("both bits together also force it to zero", volume0, 32'd0);
        adk_con = 15'd0;
        gap(1);
        chk_eq("and it comes back when both clear", volume0, 32'd40);
        gap(4);

                                                                            
                                                                      
                                                                            
        reset_n = 1'b0; gap(2); reset_n = 1'b1; step;
        dma_con = 11'd0;
        adk_con = 15'd0;
        for (c = 0; c < 4; c = c + 1) begin
            slv_write(AUDxLEN(c), 4'b1111, 32'h0002_0001);                         
            slv_write(AUDxVOL(c), 4'b1111,
                      ((32'd10 + c * 32'd10) << 16) | (32'h1000 * (c + 1)));
        end
        chk_eq("volume0 = 10", volume0, 32'd10);
        chk_eq("volume1 = 20", volume1, 32'd20);
        chk_eq("volume2 = 30", volume2, 32'd30);
        chk_eq("volume3 = 40", volume3, 32'd40);
        pc_pulse;
        chk_eq("channel 0 plays its own high byte", sample0, 32'h10);
        chk_eq("channel 1 plays its own high byte", sample1, 32'h20);
        chk_eq("channel 2 plays its own high byte", sample2, 32'h30);
        chk_eq("channel 3 plays its own high byte", sample3, 32'h40);
        gap(1);
        pc_pulse;
        chk_eq("channel 0 plays its own low byte",  sample0, 32'h00);
        chk_eq("channel 1 plays its own low byte",  sample1, 32'h00);
        chk_eq("channel 2 plays its own low byte",  sample2, 32'h00);
        chk_eq("channel 3 plays its own low byte",  sample3, 32'h00);
        chk_eq("all four channels interrupt together", audio_irq, 32'hF);
        gap(1);

                                                                            
                                                                            
                                                                         
                                                                        
                                                                            
        reset_n = 1'b0; gap(2); reset_n = 1'b1; step;
        dma_con = DMAEN | AUD0EN | AUD1EN | AUD2EN | AUD3EN;
        for (c = 0; c < 4; c = c + 1) begin
            slv_write(AUDxLC(c),  4'b1111, 32'h0000_2000 + c * 32'h1000);
            slv_write(AUDxLEN(c), 4'b1111, 32'h0004_0008);
        end
        line_start = 1'b1;
        step;
        line_start = 1'b0;
        chk_eq("all four channels interrupt at their block start",
               audio_irq, 32'hF);
        for (c = 0; c < 4; c = c + 1) begin
            k = 0;
            while ((CYC_O !== 1'b1 || STB_O !== 1'b1) && k < 8) begin
                step;
                k = k + 1;
            end
            chk("a fetch is pending for every requesting channel",
                (CYC_O === 1'b1) && (STB_O === 1'b1));
            chk_eq("the lowest-numbered requesting channel is served first",
                   {2'b00, ADR_O}, (32'h0000_2000 + c * 32'h1000) >> 2);
            chk_eq("WE_O stays low on a fetch",       WE_O,  32'd0);
            chk_eq("SEL_O stays 4'b1111 on a fetch",  SEL_O, 32'hF);
            settle;
        end
        dma_con = 11'd0;
        gap(8);

                                                                            
        check_offedge_reset;
        report;
        $finish;
    end

    task check_offedge_reset;
        integer saved_cycles, saved_ops;
        begin
            saved_cycles = total_op_cycles;
            saved_ops = op_count;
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
            chk("offedge reset begins with ACK high", ACK_O === 1'b1);
            chk("offedge reset begins with nonzero channel state", volume0 === 6'd56);
            CYC_I = 1'b0; STB_I = 1'b0;
            #1 reset_n = 1'b0;
            #1;
            chk("reset state reached before next rising edge",
                {CYC_O, STB_O, ACK_O, ADR_O, audio_irq, volume0, volume1, volume2, volume3, sample0, sample1, sample2, sample3} === 93'd0);
            chk("reset constants remain valid", WE_O === 1'b0 && SEL_O === 4'b1111);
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
            if (pass_count === total_count)
                $display("SMOKE PASS: %0d of %0d checks", pass_count, total_count);
            else
                $display("SMOKE FAIL: %0d of %0d checks failed",
                         total_count - pass_count, total_count);
            if (op_count > 0)
                $display("average op latency = %0d.%03d cycles",
                         total_op_cycles / op_count,
                         ((total_op_cycles * 1000) / op_count) % 1000);
        end
    endtask

    initial begin
        #2000000;
        $display("WATCHDOG: simulation did not finish");
        report;
        $finish;
    end

endmodule
