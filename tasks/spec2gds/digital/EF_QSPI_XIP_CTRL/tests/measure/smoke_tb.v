                                                                        
                                                                          
                         
  
                                                                           
                                                                         
                                                                           
                                                                            
                                                                        
                                                                      
                             
  
                                                              
                                                                        
                
  
                                                                        
                      
                                                                        
                                                                               
                                                                               
                                                                            
                                                                          
                                               
  
                                                                              
                                                   
  
                                                                  
                                                           
                                                                            
                                                                              
                                                                       
                                                                              
                                                          
                                  
                                                      
                                                                               
                                                     
  
                                                                        
                                                                     
                                                                        
                                                                            
                                                                          
                                                                             
                                                                              
                                                                                
                                                             
  
                                                                        
                                                                             
                                                                             
                                                                           
                                                 
  
                                                                           
                                                                               
                                                                              
                                                                               
                                                                         
                                                                           
                                         
  
                                                    
                                            
  
                                                                             
                                                        
  
                                                                        
         
                                                                        
                                                                          
           
  
                                                    
                                                   
                                                
                                                                
                                                     
  
                                                                         
                                                                   
                                                                        
`timescale 1ns/1ps
`default_nettype wire

module smoke_tb;

    localparam integer CLKP      = 10;                         
    localparam integer LINE_BITS = 128;

                                                                             
    reg          clk   = 1'b0;
    reg          rst_n = 1'b0;
    reg          rd    = 1'b0;
    reg  [23:0]  addr  = 24'h000000;
    wire         done;
    wire [LINE_BITS-1:0] line;
    wire         sck;
    wire         ce_n;
    wire [3:0]   dout;
    wire         douten;

    reg          f_oe = 1'b0;                                      
    reg  [3:0]   f_od = 4'h0;                                      

                                                                           
                                                                             
    wire [3:0]   sio  = douten ? dout : (f_oe ? f_od : 4'b1111);
    wire [3:0]   din  = sio;

    EF_QSPI_XIP_CTRL DUT (
        .clk    (clk),
        .rst_n  (rst_n),
        .addr   (addr),
        .rd     (rd),
        .done   (done),
        .line   (line),
        .sck    (sck),
        .ce_n   (ce_n),
        .din    (din),
        .dout   (dout),
        .douten (douten)
    );

    always #(CLKP/2) clk = ~clk;

                                                                             
    integer pass_count      = 0;
    integer total_count     = 0;
    integer errors          = 0;
    integer op_count        = 0;
    integer total_op_cycles = 0;
    integer shown           = 0;

    task ck(input cond, input [8*48-1:0] what);
    begin
        total_count = total_count + 1;
        if (cond === 1'b1) pass_count = pass_count + 1;
        else begin
            errors = errors + 1;
            if (shown < 20) begin
                shown = shown + 1;
                $display("FAIL t=%0t : %0s", $time, what);
            end
        end
    end
    endtask

                                                                             
                                                                             
                                                    
    function [7:0] flash_byte(input [23:0] a);
        reg [31:0] h;
        begin
            h = {8'h00, a} * 32'h9E3779B1;
            h = h ^ (h >> 13);
            h = h * 32'h85EBCA6B;
            flash_byte = h[31:24] ^ h[23:16];
        end
    endfunction

                                                                             
    localparam [7:0] OP_READ  = 8'hEB;                          
    localparam [7:0] OP_RSTEN = 8'h66;                     
    localparam [7:0] OP_RST   = 8'h99;              

    reg  [7:0]  cmd    = 8'h00;
    reg  [7:0]  l_cmd  = 8'h00;
    reg  [23:0] faddr  = 24'h0;
    reg  [7:0]  mcfg   = 8'hA5;                                                 
    reg         armed  = 1'b1;
    reg         rsten  = 1'b0;
    reg         in_read= 1'b0;
    reg  [7:0]  fbyte  = 8'h00;
    integer     pcnt   = 0;                                                   
    integer     dstart = 13;                                              
    integer     sw_resets = 0;

                                                                             
    integer     win_idx     = 0;
    reg  [23:0] exp_addr    = 24'h0;
    reg         chk_read    = 1'b0;
    reg         chk_rstseq  = 1'b0;
    integer     ce_low_clk  = 0;
    integer     gap_clk     = 0;
    integer     gap_w1_w2   = 0;
    integer     recovery    = 0;
    integer     last_pcnt   = 0;
    reg  [7:0]  rst_exp     = 8'h00;

    function [3:0] exp_nibble(input [23:0] a, input integer i);
        exp_nibble = a[23-4*i -: 4];
    endfunction

    always @(negedge ce_n) begin
        pcnt    = 0;
        cmd     = 8'h00;
        faddr   = 24'h0;
        f_oe    = 1'b0;
        in_read = 1'b0;
        dstart  = armed ? 13 : 21;
        win_idx = win_idx + 1;
        if (win_idx == 1) rst_exp = OP_RSTEN;
        if (win_idx == 2) rst_exp = OP_RST;
        if (win_idx == 2) gap_w1_w2 = gap_clk;
        if (chk_read)     recovery  = gap_clk;
    end

    always @(posedge sck) if (ce_n === 1'b0) begin
        pcnt = pcnt + 1;
        if (pcnt <= 8) cmd = {cmd[6:0], sio[0]};
        if (armed) begin
            if      (pcnt <= 6) faddr = {faddr[19:0], sio};
            else if (pcnt == 7) mcfg[7:4] = sio;
            else if (pcnt == 8) mcfg[3:0] = sio;
        end else begin
            if (pcnt == 8) l_cmd = cmd;
            if (l_cmd === OP_READ) begin
                if      (pcnt >= 9 && pcnt <= 14) faddr = {faddr[19:0], sio};
                else if (pcnt == 15)              mcfg[7:4] = sio;
                else if (pcnt == 16)              mcfg[3:0] = sio;
            end
        end
        if ((armed || l_cmd === OP_READ) && pcnt >= dstart) begin
            in_read = 1'b1;
            f_oe    = 1'b1;
            fbyte   = flash_byte(faddr + ((pcnt - dstart) >> 1));
            f_od    = (((pcnt - dstart) & 1) == 0) ? fbyte[7:4] : fbyte[3:0];
        end

        if (chk_rstseq) begin
            ck(dout[0] === rst_exp[8-pcnt], "reset-sequence bit on dout[0]");
            ck(pcnt <= 8,                   "reset window is 8 sck periods");
        end
        if (chk_read) begin
            if (dstart == 21) begin
                if      (pcnt <= 8)  ck(dout[0] === OP_READ[8-pcnt], "opcode bit on dout[0]");
                else if (pcnt <= 14) ck(dout === exp_nibble(exp_addr, pcnt-9), "address nibble");
                else if (pcnt == 15) ck(dout === 4'hA, "mode nibble high");
                else if (pcnt == 16) ck(dout === 4'h5, "mode nibble low");
                if (pcnt <= 16) ck(douten === 1'b1, "douten asserted while driving");
                if (pcnt >= 21) ck(douten === 1'b0, "douten released in data phase");
            end else begin
                if      (pcnt <= 6) ck(dout === exp_nibble(exp_addr, pcnt-1), "address nibble");
                else if (pcnt == 7) ck(dout === 4'hA, "mode nibble high");
                else if (pcnt == 8) ck(dout === 4'h5, "mode nibble low");
                if (pcnt <= 8)  ck(douten === 1'b1, "douten asserted while driving");
                if (pcnt >= 13) ck(douten === 1'b0, "douten released in data phase");
            end
        end
    end

    always @(posedge ce_n) begin
        f_oe      = 1'b0;
        last_pcnt = pcnt;
        if (pcnt == 8 && !in_read) begin
            l_cmd = cmd;
            if      (cmd === OP_RSTEN) rsten = 1'b1;
            else if (cmd === OP_RST) begin
                if (rsten) begin
                    armed     = 1'b0;
                    mcfg      = 8'hFF;
                    sw_resets = sw_resets + 1;
                end
                rsten = 1'b0;
            end else rsten = 1'b0;
        end else if (in_read) begin
            armed = (mcfg[7:4] === 4'hA);
            rsten = 1'b0;
        end else rsten = 1'b0;

        if (chk_rstseq) begin
            ck(pcnt === 8,             "reset window has exactly 8 sck periods");
            ck(ce_low_clk === 16,      "reset window sck period is two clocks");
        end
        if (chk_read) begin
            ck(pcnt === (dstart + 31), "read window has the required sck period count");
            ck(ce_low_clk === 2*pcnt,  "read window sck period is two clocks");
        end
        gap_clk = 0;
    end

    always @(negedge clk) begin
        if (ce_n === 1'b0) ce_low_clk = ce_low_clk + 1;
        else               gap_clk    = gap_clk + 1;
        if (ce_n !== 1'b0 && ce_low_clk != 0) ce_low_clk = 0;
    end

    integer done_hi = 0;
    always @(negedge clk) begin
        if (done === 1'b1) done_hi = done_hi + 1;
        else if (done_hi != 0) begin
            ck(done_hi >= 1 && done_hi <= 2, "done asserted for one or two cycles");
            done_hi = 0;
        end
    end

                                                                             
    integer cyc = 0;
    integer i   = 0;

    task expect_line(input [23:0] a);
        integer k;
    begin
        for (k = 0; k < 16; k = k + 1)
            ck(line[8*k +: 8] === flash_byte(a + k), "line byte");
    end
    endtask

    task do_read(input [23:0] a, input integer bound);
    begin
        exp_addr = a;
        addr     = a;
        @(negedge clk); rd = 1'b1;
        @(negedge clk); rd = 1'b0; cyc = 0;
        while (done !== 1'b1 && cyc < bound) begin @(negedge clk); cyc = cyc + 1; end
        ck(done === 1'b1, "transfer completed within the latency bound");
        while (done !== 1'b0 && cyc < bound) begin @(negedge clk); cyc = cyc + 1; end
        ck(done === 1'b0, "done deasserted within the latency bound");
        expect_line(a);
    end
    endtask

    initial begin
        rst_n = 1'b0;
        repeat (4) @(negedge clk);
        ck(ce_n === 1'b1, "ce_n high while rst_n asserted");
        ck(sck  === 1'b0, "sck low while rst_n asserted");
        ck(done === 1'b0, "done low while rst_n asserted");
        @(negedge clk) rst_n = 1'b1;
        repeat (4) @(negedge clk);
        ck(ce_n === 1'b1, "ce_n high before the first request");
        ck(sck  === 1'b0, "sck low before the first request");
        ck(done === 1'b0, "done low before the first request");

                                                                    
        chk_rstseq = 1'b1;
        exp_addr   = 24'h000040;
        addr       = 24'h000040;
        fork
            begin : issue
                @(negedge clk); rd = 1'b1;
                @(negedge clk); rd = 1'b0; cyc = 0;
                while (done !== 1'b1 && cyc < 12000) begin @(negedge clk); cyc = cyc + 1; end
                ck(done === 1'b1, "first transfer completes within its bound");
                while (done !== 1'b0 && cyc < 12000) begin @(negedge clk); cyc = cyc + 1; end
            end
            begin : arm_read
                wait (win_idx == 2);
                @(posedge ce_n);
                #1;
                chk_rstseq = 1'b0;
                ck(sw_resets === 1, "device left continuous-read mode");
                ck(gap_w1_w2 >= 2,  "at least one sck period between the reset windows");
                chk_read = 1'b1;
            end
        join
        ck(recovery >= 1024 && recovery <= 8192, "reset recovery interval in range");
        ck(last_pcnt === 52, "first read transfer sends the command header");
        expect_line(24'h000040);

                                 
        for (i = 0; i < 4; i = i + 1) begin
            do_read(24'h000050 + 24'h000010 * i, 200);
            ck(last_pcnt === 44, "continuous read omits the command header");
            op_count        = op_count + 1;
            total_op_cycles = total_op_cycles + cyc;
            ck(cyc <= 96, "steady-state latency within bound");
        end

                                                                             
        exp_addr = 24'h002000;
        addr     = 24'h002000;
        @(negedge clk); rd = 1'b1;
        @(negedge clk); rd = 1'b0; cyc = 0;
        repeat (20) begin @(negedge clk); cyc = cyc + 1; end
        rd = 1'b1;                                                  
        repeat (4) begin @(negedge clk); cyc = cyc + 1; end
        rd = 1'b0;
        while (done !== 1'b1 && cyc < 400) begin @(negedge clk); cyc = cyc + 1; end
        while (done !== 1'b0 && cyc < 400) begin @(negedge clk); cyc = cyc + 1; end
        ck(cyc <= 96, "an ignored mid-transfer request does not extend the transfer");
        ck(last_pcnt === 44, "an ignored mid-transfer request starts no second window");
        expect_line(24'h002000);

        chk_read = 1'b0;
        repeat (10) @(negedge clk);

        $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
        $display("IC_ATLAS_METRIC=total_count=%0d", total_count);
        $display("IC_ATLAS_METRIC=errors=%0d", errors);
        $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
        $display("IC_ATLAS_METRIC=op_count=%0d", op_count);
        $display("Passed %0d/%0d checks, %0d errors", pass_count, total_count, errors);
        $finish;
    end

    initial begin
        #20_000_000;
        $display("TIMEOUT");
        $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
        $display("IC_ATLAS_METRIC=total_count=%0d", total_count);
        $display("IC_ATLAS_METRIC=errors=%0d", errors);
        $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
        $display("IC_ATLAS_METRIC=op_count=%0d", op_count);
        $finish;
    end

endmodule
