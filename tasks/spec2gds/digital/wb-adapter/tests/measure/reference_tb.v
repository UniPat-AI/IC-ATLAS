                                                                              
                                                                              
                                                                               
  
                                                     
                                                                                    
  
            
                                                                              
                                                                               
                                                                              
                                                                             
                                                                        
                                                                               
                                                                        
                                                                                
                                                                       
                                                                                
                                                                                
                       
  
                                                                               
                                                                               
                                                                       
                                                                                
                                                                          
                                                                               
                                                                                
                          
                                                                       
                                                                              
                                                                          
              
                                                                         
                                                                           
                                                     
                                    
                                                                             
                                              
                                                                               
                                                                           
                                                                          
                                                     
  
                     
                                                          
                                                        
                                                             
                                                     
  
                                                                            
                                                             
                                                                              

`timescale 1ns / 1ps
`default_nettype none

module reference_tb;

    localparam integer AW      = 32;
    localparam integer DW      = 32;
    localparam integer SW      = 4;
    localparam integer MEM_LSB = 12;                                             
    localparam integer MEM_TOP = (1 << MEM_LSB) - 1;
    localparam integer CKP     = 10;                                            

                                                                            
    integer pass_count      = 0;
    integer total_count     = 0;
    integer total_op_cycles = 0;
    integer op_count        = 0;

    integer cyc = 0;

                                                                            
    reg              clk = 1'b0;
    reg              rst = 1'b1;

    reg  [AW-1:0]    wbm_adr_i = {AW{1'b0}};
    reg  [DW-1:0]    wbm_dat_i = {DW{1'b0}};
    reg              wbm_we_i  = 1'b0;
    reg  [SW-1:0]    wbm_sel_i = {SW{1'b0}};
    reg              wbm_stb_i = 1'b0;
    reg              wbm_cyc_i = 1'b0;
    wire [DW-1:0]    wbm_dat_o;
    wire             wbm_ack_o;
    wire             wbm_err_o;
    wire             wbm_rty_o;

    wire [AW-1:0]    wbs_adr_o;
    wire [DW-1:0]    wbs_dat_o;
    wire             wbs_we_o;
    wire [SW-1:0]    wbs_sel_o;
    wire             wbs_stb_o;
    wire             wbs_cyc_o;
    reg  [DW-1:0]    wbs_dat_i = {DW{1'b0}};
    reg              wbs_ack_i = 1'b0;
    reg              wbs_err_i = 1'b0;
    reg              wbs_rty_i = 1'b0;

    wb_adapter dut (
        .clk       (clk),
        .rst       (rst),
        .wbm_adr_i (wbm_adr_i),
        .wbm_dat_i (wbm_dat_i),
        .wbm_dat_o (wbm_dat_o),
        .wbm_we_i  (wbm_we_i),
        .wbm_sel_i (wbm_sel_i),
        .wbm_stb_i (wbm_stb_i),
        .wbm_ack_o (wbm_ack_o),
        .wbm_err_o (wbm_err_o),
        .wbm_rty_o (wbm_rty_o),
        .wbm_cyc_i (wbm_cyc_i),
        .wbs_adr_o (wbs_adr_o),
        .wbs_dat_i (wbs_dat_i),
        .wbs_dat_o (wbs_dat_o),
        .wbs_we_o  (wbs_we_o),
        .wbs_sel_o (wbs_sel_o),
        .wbs_stb_o (wbs_stb_o),
        .wbs_ack_i (wbs_ack_i),
        .wbs_err_i (wbs_err_i),
        .wbs_rty_i (wbs_rty_i),
        .wbs_cyc_o (wbs_cyc_o)
    );

    always #(CKP/2) clk = ~clk;
    always @(posedge clk) cyc <= cyc + 1;

                                                                            
    reg [8*72-1:0] tag;
                                                

    integer functional_sections = 0;
    integer functional_passed = 0;
    integer functional_total_before = 0;
    integer functional_passed_before = 0;
    integer functional_expected = 0;
    reg [8*64-1:0] functional_group;
    reg functional_section_pass;
    reg functional_complete = 1'b1;

    task functional_section_begin;
        input [8*64-1:0] group_id;
        input integer required_assertions;
        begin
            functional_group = group_id;
            functional_total_before = total_count;
            functional_passed_before = pass_count;
            functional_expected = required_assertions;
        end
    endtask

    task functional_section_end;
        begin
            if ((total_count - functional_total_before) != functional_expected)
                functional_complete = 1'b0;
            functional_section_pass =
                ((total_count - functional_total_before) == functional_expected) &&
                ((pass_count - functional_passed_before) == functional_expected);
            functional_sections = functional_sections + 1;
            if (functional_section_pass === 1'b1)
                functional_passed = functional_passed + 1;
            $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"all_assertions\",\"passed\":%0s}",
                     functional_group, (functional_section_pass === 1'b1) ? "true" : "false");
            $display("IC_ATLAS_FUNCTIONAL_SECTION={\"group_id\":\"%0s\",\"assertion_count\":%0d,\"passed_count\":%0d}",
                     functional_group, total_count - functional_total_before,
                     pass_count - functional_passed_before);
        end
    endtask
                                              

    task chk;
        input        cond;
        input [8*72-1:0] msg;
        begin
            total_count = total_count + 1;
            if (cond === 1'b1) begin
                pass_count = pass_count + 1;
            end else begin
                $display("FAIL check=%0d cyc=%0d : %0s", total_count, cyc, msg);
            end
        end
    endtask

    task chk32;
        input [31:0] got;
        input [31:0] exp;
        input [8*72-1:0] msg;
        begin
            total_count = total_count + 1;
            if (got === exp) begin
                pass_count = pass_count + 1;
            end else begin
                $display("FAIL check=%0d cyc=%0d : %0s got=%08x exp=%08x",
                         total_count, cyc, msg, got, exp);
            end
        end
    endtask

                                                                            
                                                                             
                                           
                                                                          
    integer slv_ws   = 0;
    integer slv_mode = 0;

    reg [7:0] mem    [0:MEM_TOP];
    reg [7:0] shadow [0:MEM_TOP];

    reg          slv_busy = 1'b0;
    integer      slv_cnt  = 0;
    reg          slv_fire;
    reg [MEM_LSB-1:0] slv_ba;
    integer      slv_i;

    always @(posedge clk) begin
        if (rst) begin
            wbs_ack_i <= 1'b0;
            wbs_err_i <= 1'b0;
            wbs_rty_i <= 1'b0;
            slv_busy  <= 1'b0;
            slv_cnt   <= 0;
        end else begin
            wbs_ack_i <= 1'b0;
            wbs_err_i <= 1'b0;
            wbs_rty_i <= 1'b0;
            slv_fire   = 1'b0;

            if (slv_busy !== 1'b1) begin
                                                                               
                                                                             
                                                                             
                                                                           
                if (wbs_cyc_o === 1'b1 && wbs_stb_o === 1'b1 &&
                    wbs_ack_i !== 1'b1 && wbs_err_i !== 1'b1 &&
                    wbs_rty_i !== 1'b1) begin
                    if (slv_ws == 0) begin
                        slv_fire = 1'b1;
                    end else begin
                        slv_busy <= 1'b1;
                        slv_cnt  <= slv_ws;
                    end
                end
            end else if (slv_cnt > 1) begin
                slv_cnt <= slv_cnt - 1;
            end else begin
                slv_busy <= 1'b0;
                slv_fire  = 1'b1;
            end

            if (slv_fire) begin
                if (slv_mode == 1) begin
                    wbs_err_i <= 1'b1;
                end else if (slv_mode == 2) begin
                    wbs_rty_i <= 1'b1;
                end else begin
                    wbs_ack_i <= 1'b1;
                                                                                
                    slv_ba = {wbs_adr_o[MEM_LSB-1:2], 2'b00};
                    if (wbs_we_o === 1'b1) begin
                                                                           
                        for (slv_i = 0; slv_i < SW; slv_i = slv_i + 1) begin
                            if (wbs_sel_o[slv_i] === 1'b1) begin
                                mem[slv_ba + slv_i] = wbs_dat_o[slv_i*8 +: 8];
                            end
                        end
                    end else begin
                                                                               
                        wbs_dat_i <= { mem[slv_ba + 3], mem[slv_ba + 2],
                                       mem[slv_ba + 1], mem[slv_ba + 0] };
                    end
                end
            end
        end
    end

    function [31:0] shadow_word;
        input [31:0] a;
        reg [MEM_LSB-1:0] b;
        begin
            b = {a[MEM_LSB-1:2], 2'b00};
            shadow_word = { shadow[b+3], shadow[b+2], shadow[b+1], shadow[b+0] };
        end
    endfunction

    function [31:0] mem_word;
        input [31:0] a;
        reg [MEM_LSB-1:0] b;
        begin
            b = {a[MEM_LSB-1:2], 2'b00};
            mem_word = { mem[b+3], mem[b+2], mem[b+1], mem[b+0] };
        end
    endfunction

                                                          
    task shadow_write;
        input [31:0] a;
        input [31:0] d;
        input [3:0]  s;
        reg [MEM_LSB-1:0] b;
        integer k;
        begin
            b = {a[MEM_LSB-1:2], 2'b00};
            for (k = 0; k < SW; k = k + 1)
                if (s[k]) shadow[b+k] = d[k*8 +: 8];
        end
    endtask

                                                                            
                                                                          
                                                                             
                                                               
    reg [31:0] lcg;
    localparam [31:0] LCG_SEED = 32'h5EED_0BA5;

    function [31:0] nextrand;
        input dummy;
        begin
            lcg = (lcg * 32'h0019_660D) + 32'h3C6E_F35F;
            nextrand = lcg;
        end
    endfunction

                                                                            
    integer t_launch;
    integer t_term;
    integer last_L;
    integer address_errors = 0;
    integer saved_op_count;
    integer saved_op_cycles;
    reg [DW-1:0] last_dat;
    reg          last_ack, last_err, last_rty;
    integer      stb_rises;
    reg          stb_prev;
    reg          timed_out;

    task bus_idle;
        begin
            wbm_cyc_i = 1'b0;
            wbm_stb_i = 1'b0;
            wbm_we_i  = 1'b0;
            wbm_sel_i = {SW{1'b0}};
        end
    endtask

                                                          
                                                                               
                                                                          
    task do_xact;
        input [AW-1:0] a;
        input [DW-1:0] d;
        input [SW-1:0] s;
        input          w;
        input          keep_cyc;
        begin
            @(negedge clk);
            wbm_adr_i = a;
            wbm_dat_i = d;
            wbm_sel_i = s;
            wbm_we_i  = w;
            wbm_cyc_i = 1'b1;
            wbm_stb_i = 1'b1;
            t_launch  = cyc;
            stb_rises = 0;
            stb_prev  = 1'b0;
            timed_out = 1'b0;

            begin : wait_term
                forever begin
                    if (wbs_stb_o === 1'b1 && wbs_adr_o !== a)
                        address_errors = address_errors + 1;
                    if (wbs_stb_o === 1'b1 && stb_prev !== 1'b1)
                        stb_rises = stb_rises + 1;
                    stb_prev = wbs_stb_o;

                    if (wbm_ack_o === 1'b1 || wbm_err_o === 1'b1 ||
                        wbm_rty_o === 1'b1) begin
                        t_term   = cyc;
                        last_ack = wbm_ack_o;
                        last_err = wbm_err_o;
                        last_rty = wbm_rty_o;
                        last_dat = wbm_dat_o;
                        last_L   = t_term - t_launch + 1;
                        disable wait_term;
                    end
                    if (cyc - t_launch > 64) begin
                        timed_out = 1'b1;
                        t_term   = cyc;
                        last_ack = 1'b0;
                        last_err = 1'b0;
                        last_rty = 1'b0;
                        last_dat = {DW{1'bx}};
                        last_L   = t_term - t_launch + 1;
                        disable wait_term;
                    end
                    @(negedge clk);
                end
            end

                                                                 
            wbm_stb_i = 1'b0;
            wbm_we_i  = 1'b0;
            if (!keep_cyc) wbm_cyc_i = 1'b0;

            if (last_ack === 1'b1) begin
                total_op_cycles = total_op_cycles + last_L;
                op_count        = op_count + 1;
            end
            chk(!timed_out, "transaction terminated within 64 cycles");
        end
    endtask

                                                                        
                                                                       
    task wr_check;
        input [AW-1:0] a;
        input [DW-1:0] d;
        input [SW-1:0] s;
        input integer  ws;
        begin
            slv_ws = ws; slv_mode = 0;
            shadow_write(a, d, s);
            do_xact(a, d, s, 1'b1, 1'b0);
            chk(last_ack === 1'b1 && last_err === 1'b0 && last_rty === 1'b0,
                "write terminated with ACK only");
            chk(last_L == 4 + ws, "write latency L == 4 + slave wait states");
            chk(stb_rises == 1,   "write raised exactly one slave strobe");
            chk32(mem_word(a), shadow_word(a),
                  "write byte lanes landed at the addressed word");
            @(negedge clk);
            chk(wbm_ack_o === 1'b0, "wbm_ack_o is exactly one cycle wide (write)");
        end
    endtask

                                                                               
                                                     
    task rd_check;
        input [AW-1:0] a;
        input [SW-1:0] s;
        input integer  ws;
        begin
            slv_ws = ws; slv_mode = 0;
            do_xact(a, 32'hDEAD_BEEF, s, 1'b0, 1'b0);
            chk(last_ack === 1'b1 && last_err === 1'b0 && last_rty === 1'b0,
                "read terminated with ACK only");
            chk(last_L == 4 + ws, "read latency L == 4 + slave wait states");
            chk(stb_rises == 1,   "read raised exactly one slave strobe");
            chk32(last_dat, shadow_word(a), "read returned the addressed word");
            chk32(mem_word(a), shadow_word(a), "read left memory unchanged");
            @(negedge clk);
            chk(wbm_ack_o === 1'b0, "wbm_ack_o is exactly one cycle wide (read)");
        end
    endtask

    task do_reset;
        input integer n;
        integer k;
        begin
            bus_idle;
            rst = 1'b1;
            for (k = 0; k < n; k = k + 1) @(negedge clk);
            rst = 1'b0;
        end
    endtask

                                                                            
    integer i, j, k;
    reg [31:0] a0, d0, d1, ra;
    reg [3:0]  s0;
    reg [AW-1:0] hold_adr;
    reg [DW-1:0] hold_dat;
    reg [SW-1:0] hold_sel;
    reg          hold_we;
    reg          hold_ok;
    integer      cyc_hi;

    initial begin
        lcg = LCG_SEED;
                                                                              
                                      
        for (i = 0; i <= MEM_TOP; i = i + 1) begin
            mem[i]    = (i[7:0] ^ i[11:4] ^ 8'h5A);
            shadow[i] = mem[i];
        end
    end

                                                                          
    initial begin
        #2_000_000;
        total_count = total_count + 1;
        $display("FAIL check=%0d cyc=%0d : global watchdog expired",
                 total_count, cyc);
        report;
        $finish;
    end

    task report;
        begin
            $display("IC_ATLAS_METRIC=pass_count=%0d",      pass_count);
            $display("IC_ATLAS_METRIC=total_count=%0d",     total_count);
            $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
            $display("IC_ATLAS_METRIC=op_count=%0d",        op_count);
        end
    endtask

    initial begin
                                                    
        functional_section_begin("F01_reset", 11);
                                                  
                                                                            
        do_reset(4);
                                                                       
                                                                              
        @(negedge clk);
        chk(wbm_ack_o === 1'b0, "T0 wbm_ack_o low after reset release");
        chk(wbm_err_o === 1'b0, "T0 wbm_err_o low after reset release");
        chk(wbm_rty_o === 1'b0, "T0 wbm_rty_o low after reset release");
        chk(wbs_stb_o === 1'b0, "T0 wbs_stb_o low after reset release");
        chk(wbs_cyc_o === 1'b0, "T0 wbs_cyc_o low after reset release");
        for (k = 0; k < 3; k = k + 1) begin
            @(negedge clk);
            chk(wbm_ack_o === 1'b0 && wbm_err_o === 1'b0 && wbm_rty_o === 1'b0,
                "T0 handshake outputs stay low while the master is idle");
            chk(wbs_stb_o === 1'b0 && wbs_cyc_o === 1'b0,
                "T0 slave request outputs stay low while the master is idle");
        end

                                                    
        functional_section_end;
        functional_section_begin("F02_forward_path", 9);
                                                  
                                                                            
                                                                              
                                                             
        slv_ws = 3; slv_mode = 0;                                           
        @(negedge clk);
        a0 = 32'h0000_0140; d0 = 32'h1122_3344; s0 = 4'hF;
        wbm_adr_i = a0; wbm_dat_i = d0; wbm_sel_i = s0;
        wbm_we_i = 1'b1; wbm_cyc_i = 1'b1; wbm_stb_i = 1'b1;
        t_launch = cyc;
        chk(wbs_stb_o === 1'b0,
            "T1 slave strobe not yet asserted in the request cycle");
        chk(wbs_cyc_o === 1'b0,
            "T1 slave cycle not yet asserted in the request cycle");
        @(negedge clk);                                     
        chk(wbs_stb_o === 1'b1, "T1 wbs_stb_o asserted exactly one cycle later");
        chk(wbs_cyc_o === 1'b1, "T1 wbs_cyc_o asserted exactly one cycle later");
        chk(wbs_we_o  === 1'b1, "T1 wbs_we_o carries the master write enable");
        chk32(wbs_adr_o, a0, "T1 wbs_adr_o carries the master address");
        chk32(wbs_dat_o, d0, "T1 wbs_dat_o carries the master write data");
        chk32({28'b0, wbs_sel_o}, {28'b0, s0},
              "T1 wbs_sel_o carries the master byte selects");
        chk(wbm_ack_o === 1'b0, "T1 no premature master acknowledge");

                                                    
        functional_section_end;
        functional_section_begin("F03_request_hold", 7);
                                                  
                                                                            
                                                                          
                                                                            
                                                              
        shadow_write(a0, d0, s0);
        hold_adr = wbs_adr_o; hold_dat = wbs_dat_o;
        hold_sel = wbs_sel_o; hold_we  = wbs_we_o;
        wbm_adr_i = 32'h0000_0FC0; wbm_dat_i = 32'hA5A5_5A5A;
        wbm_sel_i = 4'h9; wbm_we_i = 1'b0;
        hold_ok = 1'b1;
        while (wbm_ack_o !== 1'b1 && wbm_err_o !== 1'b1 && wbm_rty_o !== 1'b1) begin
            if (wbs_stb_o === 1'b1) begin
                if (wbs_adr_o !== hold_adr || wbs_dat_o !== hold_dat ||
                    wbs_sel_o !== hold_sel || wbs_we_o  !== hold_we)
                    hold_ok = 1'b0;
            end
            @(negedge clk);
        end
        chk(hold_ok, "T2 slave payload held for the whole outstanding request");
        chk(wbm_ack_o === 1'b1, "T2 outstanding request terminated with ACK");
                                                                               
                                                                               
                                                                               
        chk(wbs_we_o  === 1'b0, "T2 wbs_we_o driven to 0 in the termination cycle");
        last_L = cyc - t_launch + 1;
        chk(last_L == 7, "T2 latency L == 4 + slave wait states (3)");
        total_op_cycles = total_op_cycles + last_L;
        op_count        = op_count + 1;
        chk32(mem_word(a0), shadow_word(a0),
              "T2 the held request, not the changed inputs, reached memory");
        wbm_stb_i = 1'b0; wbm_cyc_i = 1'b0; wbm_we_i = 1'b0;
        @(negedge clk);
        chk(wbs_stb_o === 1'b0, "T2 wbs_stb_o retired after slave termination");
        @(negedge clk);
        chk(wbs_cyc_o === 1'b0, "T2 wbs_cyc_o released after the master cycle");
        bus_idle;
        @(negedge clk);

                                                    
        functional_section_end;
        functional_section_begin("F04_backward_path", 6);
                                                  
                                                                            
                                                                              
                                                                    
        slv_ws = 0; slv_mode = 0;
        @(negedge clk);
        wbm_adr_i = a0; wbm_sel_i = 4'hF; wbm_we_i = 1'b0;
        wbm_cyc_i = 1'b1; wbm_stb_i = 1'b1;
        @(negedge clk);                                          
        chk(wbs_stb_o === 1'b1, "T3 slave strobe asserted");
        @(negedge clk);                                          
        chk(wbs_ack_i === 1'b1, "T3 slave response presented");
        chk(wbm_ack_o === 1'b0, "T3 response not yet forwarded in its own cycle");
        @(negedge clk);                                          
        chk(wbm_ack_o === 1'b1, "T3 wbm_ack_o asserted exactly one cycle later");
        chk32(wbm_dat_o, shadow_word(a0),
              "T3 wbm_dat_o carries the slave read data at the acknowledge");
        total_op_cycles = total_op_cycles + 4;
        op_count        = op_count + 1;
        wbm_stb_i = 1'b0; wbm_cyc_i = 1'b0;
        @(negedge clk);
        chk(wbm_ack_o === 1'b0, "T3 wbm_ack_o is exactly one cycle wide");
        bus_idle;
        @(negedge clk);

                                                    
        functional_section_end;
        functional_section_begin("F05_round_trip", 13);
                                                  
                                                                            
        wr_check(32'h0000_0004, 32'h4433_2211, 4'hF, 1);
        rd_check(32'h0000_0004, 4'hF, 1);

                                                    
        functional_section_end;
        functional_section_begin("F06_byte_select_patterns", 208);
                                                  
                                                                            
                                                                            
                                                                            
        for (i = 0; i < 16; i = i + 1) begin
            a0 = 32'h0000_0200 + (i * 4);
            d0 = nextrand(0);
            wr_check(a0, d0, i[3:0], 0);
            rd_check(a0, 4'hF, 0);
        end

                                                    
        functional_section_end;
        functional_section_begin("F07_wait_states", 65);
                                                  
                                                                            
        for (i = 0; i < 5; i = i + 1) begin
            a0 = 32'h0000_0300 + (i * 4);
            d0 = nextrand(0);
            wr_check(a0, d0, 4'hF, i);
            rd_check(a0, 4'hF, i);
        end

                                                    
        functional_section_end;
        functional_section_begin("F08_unaligned_addresses", 27);
                                                  
                                                                            
                                                                                
                                                                               
                                                                 
        a0 = 32'h0000_0404;
        d0 = nextrand(0);
        wr_check(a0, d0, 4'hF, 0);
        rd_check(32'h0000_0405, 4'hF, 0);
        rd_check(32'h0000_0406, 4'hF, 1);
        rd_check(32'h0000_0407, 4'hF, 0);

                                                    
        functional_section_end;
        functional_section_begin("F09_error_response", 9);
                                                  
                                                                            
        slv_ws = 1; slv_mode = 1;
        do_xact(32'h0000_0500, 32'h0BAD_0BAD, 4'hF, 1'b1, 1'b0);
        chk(last_err === 1'b1, "T8 wbm_err_o asserted when the slave errs");
        chk(last_ack === 1'b0, "T8 wbm_ack_o low when the slave errs");
        chk(last_rty === 1'b0, "T8 wbm_rty_o low when the slave errs");
        chk(last_L == 5,       "T8 error latency equals ACK latency");
        chk(stb_rises == 1,    "T8 error raised exactly one slave strobe");
        chk32(mem_word(32'h0000_0500), shadow_word(32'h0000_0500),
              "T8 an errored write did not modify memory");
        @(negedge clk);
        chk(wbm_err_o === 1'b0, "T8 wbm_err_o is exactly one cycle wide");
        chk(wbs_stb_o === 1'b0, "T8 slave strobe retired on error");
        bus_idle;
        @(negedge clk);

                                                    
        functional_section_end;
        functional_section_begin("F10_retry_response", 21);
                                                  
                                                                            
        slv_ws = 0; slv_mode = 2;
        do_xact(32'h0000_0504, 32'h0BAD_0BAD, 4'hF, 1'b1, 1'b0);
        chk(last_rty === 1'b1, "T9 wbm_rty_o asserted when the slave retries");
        chk(last_ack === 1'b0, "T9 wbm_ack_o low when the slave retries");
        chk(last_err === 1'b0, "T9 wbm_err_o low when the slave retries");
        chk(last_L == 4,       "T9 retry latency equals ACK latency");
        chk(stb_rises == 1,    "T9 retry raised exactly one slave strobe");
        chk32(mem_word(32'h0000_0504), shadow_word(32'h0000_0504),
              "T9 a retried write did not modify memory");
        @(negedge clk);
        chk(wbm_rty_o === 1'b0, "T9 wbm_rty_o is exactly one cycle wide");
        bus_idle;
        @(negedge clk);
                                                           
        slv_mode = 0;
        wr_check(32'h0000_0504, 32'h600D_600D, 4'hF, 0);
        rd_check(32'h0000_0504, 4'hF, 0);

                                                    
        functional_section_end;
        functional_section_begin("F11_back_to_back", 11);
                                                  
                                                                            
                                                                               
                                                                    
        slv_ws = 1; slv_mode = 0;
        a0 = 32'h0000_0600; d0 = nextrand(0);
        d1 = nextrand(0);
        shadow_write(a0, d0, 4'hF);
        do_xact(a0, d0, 4'hF, 1'b1, 1'b1);                          
        chk(last_ack === 1'b1, "T10 first transfer acknowledged");
        chk(last_L == 4 + slv_ws,
            "T10 first transfer latency L == 4 + slave wait states");
        chk(stb_rises == 1,    "T10 first transfer raised one slave strobe");
        cyc_hi = 0;
        @(negedge clk);
        if (wbs_cyc_o === 1'b1) cyc_hi = cyc_hi + 1;
        shadow_write(a0 + 4, d1, 4'hF);
        do_xact(a0 + 4, d1, 4'hF, 1'b1, 1'b0);
        chk(cyc_hi == 1, "T10 wbs_cyc_o stayed asserted between the transfers");
        chk(last_ack === 1'b1, "T10 second transfer acknowledged");
        chk(last_L == 4 + slv_ws,
            "T10 second transfer latency L == 4 + slave wait states");
        chk(stb_rises == 1,    "T10 second transfer raised one slave strobe");
        chk32(mem_word(a0),     shadow_word(a0),     "T10 first word written");
        chk32(mem_word(a0 + 4), shadow_word(a0 + 4), "T10 second word written");
        bus_idle;
        @(negedge clk);

                                                    
        functional_section_end;
        functional_section_begin("F12_reset_in_flight", 20);
                                                  
                                                                            
                                                                      
                                                                            
                            
        slv_ws = 6; slv_mode = 0;
        @(negedge clk);
        wbm_adr_i = 32'h0000_0700; wbm_dat_i = 32'hFFFF_FFFF;
        wbm_sel_i = 4'hF; wbm_we_i = 1'b1;
        wbm_cyc_i = 1'b1; wbm_stb_i = 1'b1;
        @(negedge clk);
        chk(wbs_stb_o === 1'b1, "T11 request in flight before reset");
        rst = 1'b1;
        bus_idle;
        @(negedge clk);
        @(negedge clk);
        chk(wbm_ack_o === 1'b0, "T11 wbm_ack_o cleared by synchronous reset");
        chk(wbm_err_o === 1'b0, "T11 wbm_err_o cleared by synchronous reset");
        chk(wbm_rty_o === 1'b0, "T11 wbm_rty_o cleared by synchronous reset");
        chk(wbs_stb_o === 1'b0, "T11 wbs_stb_o cleared by synchronous reset");
        chk(wbs_cyc_o === 1'b0, "T11 wbs_cyc_o cleared by synchronous reset");
        rst = 1'b0;
        @(negedge clk);
        @(negedge clk);
                                                                         
        chk32(mem_word(32'h0000_0700), shadow_word(32'h0000_0700),
              "T11 the aborted write did not reach memory");
        wr_check(32'h0000_0700, 32'h1234_5678, 4'hF, 0);
        rd_check(32'h0000_0700, 4'hF, 0);

                                                    
        functional_section_end;
        functional_section_begin("F13_pseudorandom_traffic", 1248);
                                                  
                                                                            
                                                                        
                                                                      
        for (i = 0; i < 96; i = i + 1) begin
            ra = nextrand(0);
            a0 = 32'h0000_0800 + {ra[8:2], 2'b00};
            d0 = nextrand(0);
            s0 = ra[15:12];
            j  = ra[18:17];                                          
            slv_mode = 0;
            wr_check(a0, d0, s0, j);
            k  = ra[20:19];
            rd_check(a0 + {30'b0, ra[22:21]}, 4'hF, k);
        end

                                                    
        functional_section_end;
        functional_section_begin("F14_idle_bus", 8);
                                                  
                                                                            
        bus_idle;
        for (k = 0; k < 4; k = k + 1) begin
            @(negedge clk);
            chk(wbs_stb_o === 1'b0 && wbs_cyc_o === 1'b0,
                "T13 no slave request while the master is idle");
            chk(wbm_ack_o === 1'b0 && wbm_err_o === 1'b0 && wbm_rty_o === 1'b0,
                "T13 no master response while the master is idle");
        end

                                                    
        functional_section_end;
        functional_section_begin("F15_strobe_tail", 15);
                                                  
                                                                            
                                                                        
                                                                         
                                                                             
                                                                              
                                                                              
                                                                           
                                                                                
                                                                        
                                                                                
                                  
        slv_ws = 1; slv_mode = 0;
        a0 = 32'h0000_0900; d0 = nextrand(0);
        shadow_write(a0, d0, 4'hF);
        @(negedge clk);
        wbm_adr_i = a0; wbm_dat_i = d0; wbm_sel_i = 4'hF;
        wbm_we_i = 1'b1; wbm_cyc_i = 1'b1; wbm_stb_i = 1'b1;
        t_launch  = cyc;
        stb_rises = 0;
        stb_prev  = 1'b0;
        timed_out = 1'b0;
        begin : t14_wait
            forever begin
                if (wbs_stb_o === 1'b1 && stb_prev !== 1'b1)
                    stb_rises = stb_rises + 1;
                stb_prev = wbs_stb_o;
                if (wbm_ack_o === 1'b1 || wbm_err_o === 1'b1 ||
                    wbm_rty_o === 1'b1) begin
                    t_term = cyc;
                    disable t14_wait;
                end
                if (cyc - t_launch > 64) begin
                    timed_out = 1'b1;
                    t_term    = cyc;
                    disable t14_wait;
                end
                @(negedge clk);
            end
        end
        chk(!timed_out, "T14 transaction terminated within 64 cycles");
        last_L = t_term - t_launch + 1;
        if (!timed_out) begin
            total_op_cycles = total_op_cycles + last_L;
            op_count        = op_count + 1;
        end
                                                                                 
        chk(wbm_ack_o === 1'b1, "T14 transfer terminated with ACK");
        chk(last_L == 5,        "T14 latency L == 4 + slave wait states (1)");
        chk(wbs_stb_o === 1'b0, "T14 wbs_stb_o already low in the termination cycle");
        chk(wbs_cyc_o === 1'b1, "T14 wbs_cyc_o still asserted in the termination cycle");
        @(negedge clk);                                                        
        chk(wbs_stb_o === 1'b0,
            "T14 the trailing master strobe raised no second slave request");
        chk(wbm_ack_o === 1'b0, "T14 wbm_ack_o is exactly one cycle wide");
        chk(wbs_cyc_o === 1'b1, "T14 wbs_cyc_o asserted while wbm_cyc_i is asserted");
        wbm_stb_i = 1'b0; wbm_we_i = 1'b0;                                    
        @(negedge clk);
        chk(wbs_stb_o === 1'b0, "T14 still no second slave request");
        chk(wbm_ack_o === 1'b0, "T14 no second acknowledge for one master transfer");
        chk(stb_rises == 1,     "T14 the transfer raised exactly one slave strobe");
        chk(wbs_cyc_o === 1'b1,
            "T14 wbs_cyc_o asserted in the cycle the master ends its bus cycle");
        wbm_cyc_i = 1'b0;                                                        
        @(negedge clk);
        chk(wbs_cyc_o === 1'b0,
            "T14 wbs_cyc_o deasserted exactly one cycle after wbm_cyc_i");
        chk(wbs_stb_o === 1'b0, "T14 slave request stayed retired");
        chk32(mem_word(a0), shadow_word(a0),
              "T14 the transfer wrote its word once, with the held payload");
        bus_idle;
        @(negedge clk);

                                                    
        functional_section_end;
        functional_section_begin("F16_full_address", 15);
        saved_op_count = op_count;
        saved_op_cycles = total_op_cycles;
        rd_check(32'hA123_0405, 4'hF, 0);
        rd_check(32'h5EDC_0407, 4'hF, 2);
        op_count = saved_op_count;
        total_op_cycles = saved_op_cycles;
        chk(address_errors == 0, "all slave addresses preserve every master address bit");
        functional_section_end;
        if (functional_complete && functional_sections == 16)
            $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":%0d,\"passed_count\":%0d}",
                     functional_sections, functional_passed);
                                                  
        $display("SUMMARY pass=%0d total=%0d op_cycles=%0d ops=%0d",
                 pass_count, total_count, total_op_cycles, op_count);
        report;
        $finish;
    end

endmodule

`default_nettype wire
