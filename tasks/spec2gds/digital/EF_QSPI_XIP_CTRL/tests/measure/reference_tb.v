                                                                              
                                                                  
                                                                              
`timescale 1ns/1ps
`default_nettype wire

module reference_tb;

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
    integer first_err_shown = 0;

                                               
integer grading_seen[0:30];
integer grading_failed[0:30];
integer grading_init;
initial begin
    for (grading_init=0; grading_init<31; grading_init=grading_init+1) begin
        grading_seen[grading_init]=0;
        grading_failed[grading_init]=0;
    end
end
task emit_functional_suite;
    integer member_index;
    integer members_passed;
    integer members_completed;
    reg member_passed;
    begin
        members_passed=0;
        members_completed=0;
        for (member_index=0; member_index<31; member_index=member_index+1) begin
            member_passed=(grading_seen[member_index]>0 && grading_failed[member_index]==0);
            if (grading_seen[member_index]>0) members_completed=members_completed+1;
            if (member_passed) members_passed=members_passed+1;
            case (member_index)
                0: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F01_reset_idle\",\"check_id\":\"reset_ce_n\",\"passed\":%0s}", member_passed ? "true" : "false");
                1: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F01_reset_idle\",\"check_id\":\"reset_sck\",\"passed\":%0s}", member_passed ? "true" : "false");
                2: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F01_reset_idle\",\"check_id\":\"reset_done\",\"passed\":%0s}", member_passed ? "true" : "false");
                3: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F01_reset_idle\",\"check_id\":\"idle_ce_n\",\"passed\":%0s}", member_passed ? "true" : "false");
                4: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F01_reset_idle\",\"check_id\":\"idle_sck\",\"passed\":%0s}", member_passed ? "true" : "false");
                5: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F01_reset_idle\",\"check_id\":\"idle_done\",\"passed\":%0s}", member_passed ? "true" : "false");
                6: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F02_software_reset\",\"check_id\":\"command_bits\",\"passed\":%0s}", member_passed ? "true" : "false");
                7: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F02_software_reset\",\"check_id\":\"window_bound\",\"passed\":%0s}", member_passed ? "true" : "false");
                8: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F02_software_reset\",\"check_id\":\"window_length\",\"passed\":%0s}", member_passed ? "true" : "false");
                9: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F02_software_reset\",\"check_id\":\"sck_period\",\"passed\":%0s}", member_passed ? "true" : "false");
                10: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F02_software_reset\",\"check_id\":\"exit_continuous_mode\",\"passed\":%0s}", member_passed ? "true" : "false");
                11: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F02_software_reset\",\"check_id\":\"command_gap\",\"passed\":%0s}", member_passed ? "true" : "false");
                12: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F02_software_reset\",\"check_id\":\"recovery\",\"passed\":%0s}", member_passed ? "true" : "false");
                13: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_serial_read_protocol\",\"check_id\":\"opcode\",\"passed\":%0s}", member_passed ? "true" : "false");
                14: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_serial_read_protocol\",\"check_id\":\"address\",\"passed\":%0s}", member_passed ? "true" : "false");
                15: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_serial_read_protocol\",\"check_id\":\"mode_high\",\"passed\":%0s}", member_passed ? "true" : "false");
                16: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_serial_read_protocol\",\"check_id\":\"mode_low\",\"passed\":%0s}", member_passed ? "true" : "false");
                17: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_serial_read_protocol\",\"check_id\":\"drive_enable\",\"passed\":%0s}", member_passed ? "true" : "false");
                18: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_serial_read_protocol\",\"check_id\":\"release_enable\",\"passed\":%0s}", member_passed ? "true" : "false");
                19: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_serial_read_protocol\",\"check_id\":\"window_length\",\"passed\":%0s}", member_passed ? "true" : "false");
                20: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_serial_read_protocol\",\"check_id\":\"sck_period\",\"passed\":%0s}", member_passed ? "true" : "false");
                21: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_serial_read_protocol\",\"check_id\":\"continuous_header\",\"passed\":%0s}", member_passed ? "true" : "false");
                22: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F04_completion_handshake\",\"check_id\":\"done_width\",\"passed\":%0s}", member_passed ? "true" : "false");
                23: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F04_completion_handshake\",\"check_id\":\"completion\",\"passed\":%0s}", member_passed ? "true" : "false");
                24: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F04_completion_handshake\",\"check_id\":\"deassertion\",\"passed\":%0s}", member_passed ? "true" : "false");
                25: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F04_completion_handshake\",\"check_id\":\"first_completion\",\"passed\":%0s}", member_passed ? "true" : "false");
                26: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F05_line_data\",\"check_id\":\"byte_values\",\"passed\":%0s}", member_passed ? "true" : "false");
                27: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F06_latency\",\"check_id\":\"steady_bound\",\"passed\":%0s}", member_passed ? "true" : "false");
                28: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F06_latency\",\"check_id\":\"busy_request_bound\",\"passed\":%0s}", member_passed ? "true" : "false");
                29: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F07_busy_request\",\"check_id\":\"no_second_window\",\"passed\":%0s}", member_passed ? "true" : "false");
                30: $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"F03_serial_read_protocol\",\"check_id\":\"first_header\",\"passed\":%0s}", member_passed ? "true" : "false");
            endcase
        end
        if (members_completed==31)
            $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":31,\"passed_count\":%0d}", members_passed);
    end
endtask
                                                 task ck(input cond, input [8*40-1:0] what);
    begin
        total_count = total_count + 1;
        if (cond === 1'b1) pass_count = pass_count + 1;
        else begin
            errors = errors + 1;
            if (first_err_shown < 20) begin
                first_err_shown = first_err_shown + 1;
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
                                                           
begin
    grading_seen[6]=grading_seen[6]+1;
    if ((dout[0] === rst_exp[8-pcnt]) !== 1'b1) grading_failed[6]=grading_failed[6]+1;
                                             ck(dout[0] === rst_exp[8-pcnt], "reset-sequence bit on dout[0]");                                               
end
                                             
                                                           
begin
    grading_seen[7]=grading_seen[7]+1;
    if ((pcnt <= 8) !== 1'b1) grading_failed[7]=grading_failed[7]+1;
                                             ck(pcnt <= 8,                   "reset window is 8 sck periods");                                               
end
                                             
        end
        if (chk_read) begin
            if (dstart == 21) begin                                          
                if      (pcnt <= 8)                                                 
begin
    grading_seen[13]=grading_seen[13]+1;
    if ((dout[0] === OP_READ[8-pcnt]) !== 1'b1) grading_failed[13]=grading_failed[13]+1;
                                             ck(dout[0] === OP_READ[8-pcnt], "opcode bit on dout[0]");                                               
end
                                             
                else if (pcnt <= 14)                                                
begin
    grading_seen[14]=grading_seen[14]+1;
    if ((dout === exp_nibble(exp_addr, pcnt-9)) !== 1'b1) grading_failed[14]=grading_failed[14]+1;
                                             ck(dout === exp_nibble(exp_addr, pcnt-9), "address nibble");                                               
end
                                             
                else if (pcnt == 15)                                                
begin
    grading_seen[15]=grading_seen[15]+1;
    if ((dout === 4'hA) !== 1'b1) grading_failed[15]=grading_failed[15]+1;
                                             ck(dout === 4'hA, "mode nibble high");                                               
end
                                             
                else if (pcnt == 16)                                                
begin
    grading_seen[16]=grading_seen[16]+1;
    if ((dout === 4'h5) !== 1'b1) grading_failed[16]=grading_failed[16]+1;
                                             ck(dout === 4'h5, "mode nibble low");                                               
end
                                             
                if (pcnt <= 16)                                                
begin
    grading_seen[17]=grading_seen[17]+1;
    if ((douten === 1'b1) !== 1'b1) grading_failed[17]=grading_failed[17]+1;
                                             ck(douten === 1'b1, "douten asserted while driving");                                               
end
                                             
                if (pcnt >= 21)                                                
begin
    grading_seen[18]=grading_seen[18]+1;
    if ((douten === 1'b0) !== 1'b1) grading_failed[18]=grading_failed[18]+1;
                                             ck(douten === 1'b0, "douten released in data phase");                                               
end
                                             
            end else begin                                            
                if      (pcnt <= 6)                                                
begin
    grading_seen[14]=grading_seen[14]+1;
    if ((dout === exp_nibble(exp_addr, pcnt-1)) !== 1'b1) grading_failed[14]=grading_failed[14]+1;
                                             ck(dout === exp_nibble(exp_addr, pcnt-1), "address nibble");                                               
end
                                             
                else if (pcnt == 7)                                                
begin
    grading_seen[15]=grading_seen[15]+1;
    if ((dout === 4'hA) !== 1'b1) grading_failed[15]=grading_failed[15]+1;
                                             ck(dout === 4'hA, "mode nibble high");                                               
end
                                             
                else if (pcnt == 8)                                                
begin
    grading_seen[16]=grading_seen[16]+1;
    if ((dout === 4'h5) !== 1'b1) grading_failed[16]=grading_failed[16]+1;
                                             ck(dout === 4'h5, "mode nibble low");                                               
end
                                             
                if (pcnt <= 8)                                                 
begin
    grading_seen[17]=grading_seen[17]+1;
    if ((douten === 1'b1) !== 1'b1) grading_failed[17]=grading_failed[17]+1;
                                             ck(douten === 1'b1, "douten asserted while driving");                                               
end
                                             
                if (pcnt >= 13)                                                
begin
    grading_seen[18]=grading_seen[18]+1;
    if ((douten === 1'b0) !== 1'b1) grading_failed[18]=grading_failed[18]+1;
                                             ck(douten === 1'b0, "douten released in data phase");                                               
end
                                             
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
                                                           
begin
    grading_seen[8]=grading_seen[8]+1;
    if ((pcnt === 8) !== 1'b1) grading_failed[8]=grading_failed[8]+1;
                                             ck(pcnt === 8,                 "reset window has exactly 8 sck periods");                                               
end
                                             
                                                           
begin
    grading_seen[9]=grading_seen[9]+1;
    if ((ce_low_clk === 16) !== 1'b1) grading_failed[9]=grading_failed[9]+1;
                                             ck(ce_low_clk === 16,          "reset window sck period is two clocks");                                               
end
                                             
        end
        if (chk_read) begin
                                                           
begin
    grading_seen[19]=grading_seen[19]+1;
    if ((pcnt === (dstart + 31)) !== 1'b1) grading_failed[19]=grading_failed[19]+1;
                                             ck(pcnt === (dstart + 31),     "read window has the required sck period count");                                               
end
                                             
                                                           
begin
    grading_seen[20]=grading_seen[20]+1;
    if ((ce_low_clk === 2*pcnt) !== 1'b1) grading_failed[20]=grading_failed[20]+1;
                                             ck(ce_low_clk === 2*pcnt,      "read window sck period is two clocks");                                               
end
                                             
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
                                                           
begin
    grading_seen[22]=grading_seen[22]+1;
    if ((done_hi >= 1 && done_hi <= 2) !== 1'b1) grading_failed[22]=grading_failed[22]+1;
                                             ck(done_hi >= 1 && done_hi <= 2, "done asserted for one or two cycles");                                               
end
                                             
            done_hi = 0;
        end
    end

                                                                             
    integer cyc  = 0;
    integer i    = 0;
    integer errs_at_start = 0;
    reg [23:0] a_list [0:31];

    task expect_line(input [23:0] a);
        integer k;
    begin
        for (k = 0; k < 16; k = k + 1)
                                                           
begin
    grading_seen[26]=grading_seen[26]+1;
    if ((line[8*k +: 8] === flash_byte(a + k)) !== 1'b1) grading_failed[26]=grading_failed[26]+1;
                                             ck(line[8*k +: 8] === flash_byte(a + k), "line byte");                                               
end
                                             
    end
    endtask

                                                                        
    task do_read(input [23:0] a, input integer bound);
    begin
        exp_addr = a;
        addr     = a;
        @(negedge clk); rd = 1'b1;
        @(negedge clk); rd = 1'b0; cyc = 0;
        while (done !== 1'b1 && cyc < bound) begin @(negedge clk); cyc = cyc + 1; end
                                                       
begin
    grading_seen[23]=grading_seen[23]+1;
    if ((done === 1'b1) !== 1'b1) grading_failed[23]=grading_failed[23]+1;
                                             ck(done === 1'b1, "transfer completed within the latency bound");                                               
end
                                             
        while (done !== 1'b0 && cyc < bound) begin @(negedge clk); cyc = cyc + 1; end
                                                       
begin
    grading_seen[24]=grading_seen[24]+1;
    if ((done === 1'b0) !== 1'b1) grading_failed[24]=grading_failed[24]+1;
                                             ck(done === 1'b0, "done deasserted within the latency bound");                                               
end
                                             
        expect_line(a);
    end
    endtask

    initial begin
                                                                          
        rst_n = 1'b0;
        repeat (4) @(negedge clk);
                                                       
begin
    grading_seen[0]=grading_seen[0]+1;
    if ((ce_n   === 1'b1) !== 1'b1) grading_failed[0]=grading_failed[0]+1;
                                             ck(ce_n   === 1'b1, "ce_n high while rst_n asserted");                                               
end
                                             
                                                       
begin
    grading_seen[1]=grading_seen[1]+1;
    if ((sck    === 1'b0) !== 1'b1) grading_failed[1]=grading_failed[1]+1;
                                             ck(sck    === 1'b0, "sck low while rst_n asserted");                                               
end
                                             
                                                       
begin
    grading_seen[2]=grading_seen[2]+1;
    if ((done   === 1'b0) !== 1'b1) grading_failed[2]=grading_failed[2]+1;
                                             ck(done   === 1'b0, "done low while rst_n asserted");                                               
end
                                             
        @(negedge clk) rst_n = 1'b1;
        repeat (4) @(negedge clk);
                                                       
begin
    grading_seen[3]=grading_seen[3]+1;
    if ((ce_n   === 1'b1) !== 1'b1) grading_failed[3]=grading_failed[3]+1;
                                             ck(ce_n   === 1'b1, "ce_n high before the first request");                                               
end
                                             
                                                       
begin
    grading_seen[4]=grading_seen[4]+1;
    if ((sck    === 1'b0) !== 1'b1) grading_failed[4]=grading_failed[4]+1;
                                             ck(sck    === 1'b0, "sck low before the first request");                                               
end
                                             
                                                       
begin
    grading_seen[5]=grading_seen[5]+1;
    if ((done   === 1'b0) !== 1'b1) grading_failed[5]=grading_failed[5]+1;
                                             ck(done   === 1'b0, "done low before the first request");                                               
end
                                             

                                                                            
        chk_rstseq = 1'b1;
        exp_addr   = 24'h001200;
        addr       = 24'h001200;
        fork
            begin : issue
                @(negedge clk); rd = 1'b1;
                @(negedge clk); rd = 1'b0; cyc = 0;
                while (done !== 1'b1 && cyc < 12000) begin @(negedge clk); cyc = cyc + 1; end
                                                               
begin
    grading_seen[25]=grading_seen[25]+1;
    if ((done === 1'b1) !== 1'b1) grading_failed[25]=grading_failed[25]+1;
                                             ck(done === 1'b1, "first transfer completes within its bound");                                               
end
                                             
                while (done !== 1'b0 && cyc < 12000) begin @(negedge clk); cyc = cyc + 1; end
            end
            begin : arm_read
                wait (win_idx == 2);
                @(posedge ce_n);
                #1;
                chk_rstseq = 1'b0;
                                                               
begin
    grading_seen[10]=grading_seen[10]+1;
    if ((sw_resets === 1) !== 1'b1) grading_failed[10]=grading_failed[10]+1;
                                             ck(sw_resets === 1, "device left continuous-read mode");                                               
end
                                             
                                                               
begin
    grading_seen[11]=grading_seen[11]+1;
    if ((gap_w1_w2 >= 2) !== 1'b1) grading_failed[11]=grading_failed[11]+1;
                                             ck(gap_w1_w2 >= 2, "at least one sck period between the two reset windows");                                               
end
                                             
                chk_read = 1'b1;
            end
        join
                                                       
begin
    grading_seen[12]=grading_seen[12]+1;
    if ((recovery >= 1024 && recovery <= 8192) !== 1'b1) grading_failed[12]=grading_failed[12]+1;
                                             ck(recovery >= 1024 && recovery <= 8192, "reset recovery interval in range");                                               
end
                                             
                                                       
begin
    grading_seen[30]=grading_seen[30]+1;
    if ((last_pcnt === 52) !== 1'b1) grading_failed[30]=grading_failed[30]+1;
                                             ck(last_pcnt === 52, "first read transfer sends the command header");                                               
end
                                             
        expect_line(24'h001200);

                                                                           
        a_list[0]  = 24'h001210; a_list[1]  = 24'h000000; a_list[2]  = 24'h000010;
        a_list[3]  = 24'h0000f0; a_list[4]  = 24'h123450; a_list[5]  = 24'hfffff0;
        a_list[6]  = 24'h7fffe0; a_list[7]  = 24'h800000; a_list[8]  = 24'h0abcd0;
        a_list[9]  = 24'h555550; a_list[10] = 24'haaaaa0; a_list[11] = 24'h000100;
        a_list[12] = 24'h00fff0; a_list[13] = 24'h010000; a_list[14] = 24'hdeadb0;
        a_list[15] = 24'h0000a5; a_list[16] = 24'h000123; a_list[17] = 24'hffffff;
        a_list[18] = 24'h00000f; a_list[19] = 24'h0f0f0f; a_list[20] = 24'hf0f0f0;
        a_list[21] = 24'h001234; a_list[22] = 24'h654321; a_list[23] = 24'h0000ff;

        for (i = 0; i < 24; i = i + 1) begin
            do_read(a_list[i], 200);
                                                           
begin
    grading_seen[21]=grading_seen[21]+1;
    if ((last_pcnt === 44) !== 1'b1) grading_failed[21]=grading_failed[21]+1;
                                             ck(last_pcnt === 44, "continuous read omits the command header");                                               
end
                                             
            op_count        = op_count + 1;
            total_op_cycles = total_op_cycles + cyc;
                                                           
begin
    grading_seen[27]=grading_seen[27]+1;
    if ((cyc <= 96) !== 1'b1) grading_failed[27]=grading_failed[27]+1;
                                             ck(cyc <= 96, "steady-state latency within bound");                                               
end
                                             
        end

        // ---- requests asserted while busy are ignored -------------------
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
                                                       
begin
    grading_seen[28]=grading_seen[28]+1;
    if ((cyc <= 96) !== 1'b1) grading_failed[28]=grading_failed[28]+1;
                                             ck(cyc <= 96, "an ignored mid-transfer request does not extend the transfer");                                               
end
                                             
                                                       
begin
    grading_seen[29]=grading_seen[29]+1;
    if ((last_pcnt === 44) !== 1'b1) grading_failed[29]=grading_failed[29]+1;
                                             ck(last_pcnt === 44, "an ignored mid-transfer request starts no second window");                                               
end
                                             
        expect_line(24'h002000);

                                                                           
        for (i = 0; i < 4; i = i + 1) begin
            do_read(24'h004000 + 16*i, 200);
            op_count        = op_count + 1;
            total_op_cycles = total_op_cycles + cyc;
                                                           
begin
    grading_seen[27]=grading_seen[27]+1;
    if ((cyc <= 96) !== 1'b1) grading_failed[27]=grading_failed[27]+1;
                                             ck(cyc <= 96, "steady-state latency within bound");                                               
end
                                             
        end

        chk_read = 1'b0;
        repeat (10) @(negedge clk);

        $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
        $display("IC_ATLAS_METRIC=total_count=%0d", total_count);
        $display("IC_ATLAS_METRIC=errors=%0d", errors);
        $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
        $display("IC_ATLAS_METRIC=op_count=%0d", op_count);
        $display("Passed %0d/%0d checks", pass_count, total_count);
                                                       
emit_functional_suite;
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
