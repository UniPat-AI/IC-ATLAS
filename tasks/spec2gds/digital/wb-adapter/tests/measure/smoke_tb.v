// ---------------------------------------------------------------------------
// smoke_tb.v — public measurement-protocol testbench for wb_adapter.
//
// Both this suite and reference_tb.v participate in functional grading.
// Passing this suite alone is not sufficient. The specification is the contract.
//
// Run it with:
//     iverilog -g2012 -o smoke.vvp <your sources> /app/tb/smoke_tb.v && vvp smoke.vvp
//
// Every vector below is a published one, cited in place: either a sequence
// printed in the Wishbone B4 specification, or a byte pattern from the
// MIT-licensed MyHDL test suite that ships with the upstream Wishbone component
// collection (tb/test_wb_adapter_16_32.py). Nothing here was derived from the
// scoring suite.
//
// Structure
//   * The testbench is the Wishbone MASTER on the wbm_* side and the Wishbone
//     SLAVE on the wbs_* side, so the design under test sits between two
//     independent models.
//   * The slave model is a byte-addressable memory: little-endian, sel_i[i]
//     gates data byte i, response asserted a fixed number of clock edges after
//     cyc&stb is observed, and it does not begin a second access on the strobe
//     cycle that overlaps its own response.
//
// Timing definitions (same normative content as the scoring testbench: the same
// cycle definition, sampling edge, op definition, latency formula and the same
// four counters, so the counters below are directly comparable to a scoring run)
//   * `cyc` is a free-running cycle counter incremented on every rising edge of
//     clk. All stimulus is applied on the falling edge of clk and all outputs
//     of the design under test are sampled on the falling edge of clk, so the
//     value observed at the falling edge of cycle N is the value the design
//     drove at the rising edge that began cycle N.
//   * An `op` is one master transaction that terminates with wbm_ack_o
//     asserted. Transactions terminated by wbm_err_o or wbm_rty_o are checked
//     for correctness but are not ops and contribute nothing to the cycle
//     totals.
//   * For one op, t_launch is the cycle in which the master first drives
//     wbm_cyc_i & wbm_stb_i high for that op, t_term is the cycle in which
//     wbm_ack_o is observed high, and the latency is
//         L = t_term - t_launch + 1
//     counted inclusively at both ends. total_op_cycles is the sum of L over
//     all ops; op_count is the number of ops.
//   * With a slave that inserts W extra wait states, a conforming design gives
//     L = 4 + W exactly: one cycle for the master request to be registered
//     forward, W+1 cycles for the slave, one cycle for the response to be
//     registered back, plus the launch cycle itself.
//
// Reported counters — same four names and same meanings as the scoring run:
//     IC_ATLAS_METRIC=pass_count       checks that passed
//     IC_ATLAS_METRIC=total_count      checks attempted
//     IC_ATLAS_METRIC=total_op_cycles  sum of L over all ops
//     IC_ATLAS_METRIC=op_count         number of ops
//
// Every comparison is made with === against 1'b1, so an X or Z on a checked
// output fails the check rather than passing it by accident.
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps
`default_nettype none

module smoke_tb;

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

    reg  [AW-1:0]    wbm_adr_i = {AW{1'b0} };
    reg  [DW-1:0]    wbm_dat_i = {DW{1'b0} };
    reg              wbm_we_i  = 1'b0;
    reg  [SW-1:0]    wbm_sel_i = {SW{1'b0} };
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
    reg  [DW-1:0]    wbs_dat_i = {DW{1'b0} };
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

                                                                           
    task fill;
        input [31:0] a;
        input integer n;
        input [7:0]  v;
        integer k;
        begin
            for (k = 0; k < n; k = k + 1) begin
                mem[(a + k) & MEM_TOP]    = v;
                shadow[(a + k) & MEM_TOP] = v;
            end
        end
    endtask

                                                                            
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
            wbm_sel_i = {SW{1'b0} };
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
                        last_dat = {DW{1'bx} };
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
            do_xact(a, 32'h0000_0000, s, 1'b0, 1'b0);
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

                                                                            
    integer i, k;
    reg [31:0] a0;
    reg [AW-1:0] hold_adr;
    reg [DW-1:0] hold_dat;
    reg [SW-1:0] hold_sel;
    reg          hold_we;
    reg          hold_ok;
    integer      cyc_hi;

    initial begin
                                                                              
                                                                          
        for (i = 0; i <= MEM_TOP; i = i + 1) begin
            mem[i]    = 8'hAA;
            shadow[i] = 8'hAA;
        end
    end

    initial begin
        #500_000;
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
                                                                            
        do_reset(4);
        @(negedge clk);
        chk(wbm_ack_o === 1'b0, "S0 wbm_ack_o low after reset release");
        chk(wbm_err_o === 1'b0, "S0 wbm_err_o low after reset release");
        chk(wbm_rty_o === 1'b0, "S0 wbm_rty_o low after reset release");
        chk(wbs_stb_o === 1'b0, "S0 wbs_stb_o low after reset release");
        chk(wbs_cyc_o === 1'b0, "S0 wbs_cyc_o low after reset release");
        for (k = 0; k < 3; k = k + 1) begin
            @(negedge clk);
            chk(wbm_ack_o === 1'b0 && wbm_err_o === 1'b0 && wbm_rty_o === 1'b0,
                "S0 handshake outputs stay low while the master is idle");
            chk(wbs_stb_o === 1'b0 && wbs_cyc_o === 1'b0,
                "S0 slave request outputs stay low while the master is idle");
        end

                                                                            
                                                                            
                                                                                
                                                                              
                                                                                
                                             
                                                                              
                                  
        slv_ws = 3; slv_mode = 0;
        @(negedge clk);
        a0 = 32'h0000_0004;
        wbm_adr_i = a0; wbm_dat_i = 32'h4433_2211; wbm_sel_i = 4'hF;
        wbm_we_i = 1'b1; wbm_cyc_i = 1'b1; wbm_stb_i = 1'b1;
        t_launch = cyc;
        chk(wbs_stb_o === 1'b0,
            "S1 slave strobe not yet asserted in the request cycle");
        chk(wbs_cyc_o === 1'b0,
            "S1 slave cycle not yet asserted in the request cycle");
        @(negedge clk);
        chk(wbs_stb_o === 1'b1, "S1 wbs_stb_o asserted exactly one cycle later");
        chk(wbs_cyc_o === 1'b1, "S1 wbs_cyc_o asserted exactly one cycle later");
        chk(wbs_we_o  === 1'b1, "S1 wbs_we_o carries the master write enable");
        chk32(wbs_adr_o, a0, "S1 wbs_adr_o carries the master address");
        chk32(wbs_dat_o, 32'h4433_2211, "S1 wbs_dat_o carries the write data");
        chk32({28'b0, wbs_sel_o}, 32'h0000_000F,
              "S1 wbs_sel_o carries the master byte selects");
        chk(wbm_ack_o === 1'b0, "S1 no premature master acknowledge");

                                                                            
                                                                                
                                                                             
                                                          
        shadow_write(a0, 32'h4433_2211, 4'hF);
        hold_adr = wbs_adr_o; hold_dat = wbs_dat_o;
        hold_sel = wbs_sel_o; hold_we  = wbs_we_o;
        wbm_adr_i = 32'h0000_0FC0; wbm_dat_i = 32'h0000_0000;
        wbm_sel_i = 4'h0; wbm_we_i = 1'b0;
        hold_ok = 1'b1;
        while (wbm_ack_o !== 1'b1 && wbm_err_o !== 1'b1 && wbm_rty_o !== 1'b1) begin
            if (wbs_stb_o === 1'b1) begin
                if (wbs_adr_o !== hold_adr || wbs_dat_o !== hold_dat ||
                    wbs_sel_o !== hold_sel || wbs_we_o  !== hold_we)
                    hold_ok = 1'b0;
            end
            @(negedge clk);
        end
        chk(hold_ok, "S2 slave payload held for the whole outstanding request");
        chk(wbm_ack_o === 1'b1, "S2 outstanding request terminated with ACK");
                                                                               
                                                                               
                                                                               
        chk(wbs_we_o  === 1'b0, "S2 wbs_we_o driven to 0 in the termination cycle");
        last_L = cyc - t_launch + 1;
        chk(last_L == 7, "S2 latency L == 4 + slave wait states (3)");
        total_op_cycles = total_op_cycles + last_L;
        op_count        = op_count + 1;
        chk32(mem_word(a0), shadow_word(a0),
              "S2 the held request, not the changed inputs, reached memory");
        wbm_stb_i = 1'b0; wbm_cyc_i = 1'b0; wbm_we_i = 1'b0;
        @(negedge clk);
        chk(wbs_stb_o === 1'b0, "S2 wbs_stb_o retired after slave termination");
        @(negedge clk);
        chk(wbs_cyc_o === 1'b0, "S2 wbs_cyc_o released after the master cycle");
        bus_idle;
        @(negedge clk);

                                                                            
                                                                          
                                                                           
        slv_ws = 0; slv_mode = 0;
        @(negedge clk);
        wbm_adr_i = a0; wbm_sel_i = 4'hF; wbm_we_i = 1'b0;
        wbm_cyc_i = 1'b1; wbm_stb_i = 1'b1;
        t_launch = cyc;
        @(negedge clk);
        chk(wbs_stb_o === 1'b1, "S3 slave strobe asserted");
        @(negedge clk);
        chk(wbs_ack_i === 1'b1, "S3 slave response presented");
        chk(wbm_ack_o === 1'b0, "S3 response not yet forwarded in its own cycle");
        @(negedge clk);
        chk(wbm_ack_o === 1'b1, "S3 wbm_ack_o asserted exactly one cycle later");
        chk32(wbm_dat_o, 32'h4433_2211,
              "S3 wbm_dat_o carries the slave read data at the acknowledge");
        last_L = cyc - t_launch + 1;
        chk(last_L == 4, "S3 latency L == 4 + slave wait states (0)");
        total_op_cycles = total_op_cycles + last_L;
        op_count        = op_count + 1;
        wbm_stb_i = 1'b0; wbm_cyc_i = 1'b0;
        @(negedge clk);
        chk(wbm_ack_o === 1'b0, "S3 wbm_ack_o is exactly one cycle wide");
        bus_idle;
        @(negedge clk);

                                                                            
                                                                           
                                                                    
        fill(32'h0000_0000, 32, 8'hAA);
        wr_check(32'h0000_0004, 32'h4433_2211, 4'hF, 1);
        rd_check(32'h0000_0004, 4'hF, 1);

                                                                           
                                                                              
                                                                                
                                                                                
                                                            
        fill(32'h0000_0020, 32, 8'hAA);
        for (i = 0; i < SW; i = i + 1) begin
            wr_check(32'h0000_0020, 32'h1122_3344, (4'h1 << i), 0);
            rd_check(32'h0000_0020, 4'hF, 0);
        end
        chk32(mem_word(32'h0000_0024), 32'hAAAA_AAAA,
              "S5 the word after the written one is untouched");
        chk32(mem_word(32'h0000_001C), 32'hAAAA_AAAA,
              "S5 the word before the written one is untouched");

                                                                           
                                                                           
                                                              
        fill(32'h0000_0040, 16, 8'hAA);
        wr_check(32'h0000_0040, 32'h8877_6655, 4'hF, 0);
        wr_check(32'h0000_0040, 32'h0000_0000, 4'h0, 1);
        rd_check(32'h0000_0040, 4'hF, 0);
        rd_check(32'h0000_0040, 4'h0, 2);

                                                                            
                                                                        
                                                                     
        rd_check(32'h0000_0041, 4'hF, 0);
        rd_check(32'h0000_0042, 4'hF, 1);
        rd_check(32'h0000_0043, 4'hF, 0);

                                                                           
                                                                           
                                                               
        fill(32'h0000_0060, 32, 8'hAA);
        for (i = 0; i < 4; i = i + 1) begin
            wr_check(32'h0000_0060 + (i * 4), 32'h1122_3344, 4'hF, i);
            rd_check(32'h0000_0060 + (i * 4), 4'hF, i);
        end

                                                                           
                                                                               
                                                                             
                                                                   
        fill(32'h0000_0080, 8, 8'hAA);
        slv_ws = 1; slv_mode = 1;
        do_xact(32'h0000_0080, 32'hFFFF_FFFF, 4'hF, 1'b1, 1'b0);
        chk(last_err === 1'b1, "S9 wbm_err_o asserted when the slave errs");
        chk(last_ack === 1'b0, "S9 wbm_ack_o low when the slave errs");
        chk(last_rty === 1'b0, "S9 wbm_rty_o low when the slave errs");
        chk(last_L == 5,       "S9 error latency equals ACK latency");
        chk(stb_rises == 1,    "S9 error raised exactly one slave strobe");
        chk32(mem_word(32'h0000_0080), 32'hAAAA_AAAA,
              "S9 an errored write did not modify memory");
        @(negedge clk);
        chk(wbm_err_o === 1'b0, "S9 wbm_err_o is exactly one cycle wide");
        chk(wbs_stb_o === 1'b0, "S9 slave strobe retired on error");
        bus_idle;
        @(negedge clk);

        slv_ws = 0; slv_mode = 2;
        do_xact(32'h0000_0084, 32'hFFFF_FFFF, 4'hF, 1'b1, 1'b0);
        chk(last_rty === 1'b1, "S9 wbm_rty_o asserted when the slave retries");
        chk(last_ack === 1'b0, "S9 wbm_ack_o low when the slave retries");
        chk(last_err === 1'b0, "S9 wbm_err_o low when the slave retries");
        chk(last_L == 4,       "S9 retry latency equals ACK latency");
        chk(stb_rises == 1,    "S9 retry raised exactly one slave strobe");
        chk32(mem_word(32'h0000_0084), 32'hAAAA_AAAA,
              "S9 a retried write did not modify memory");
        @(negedge clk);
        chk(wbm_rty_o === 1'b0, "S9 wbm_rty_o is exactly one cycle wide");
        bus_idle;
        @(negedge clk);
                                                           
        slv_mode = 0;
        wr_check(32'h0000_0084, 32'h1122_3344, 4'hF, 0);
        rd_check(32'h0000_0084, 4'hF, 0);

                                                                           
                                                                             
                                                                            
        fill(32'h0000_00A0, 16, 8'hAA);
        slv_ws = 1; slv_mode = 0;
        shadow_write(32'h0000_00A0, 32'h4433_2211, 4'hF);
        do_xact(32'h0000_00A0, 32'h4433_2211, 4'hF, 1'b1, 1'b1);
        chk(last_ack === 1'b1, "S10 first transfer acknowledged");
        chk(last_L == 4 + slv_ws,
            "S10 first transfer latency L == 4 + slave wait states");
        chk(stb_rises == 1,    "S10 first transfer raised one slave strobe");
        cyc_hi = 0;
        @(negedge clk);
        if (wbs_cyc_o === 1'b1) cyc_hi = cyc_hi + 1;
        shadow_write(32'h0000_00A4, 32'h8877_6655, 4'hF);
        do_xact(32'h0000_00A4, 32'h8877_6655, 4'hF, 1'b1, 1'b0);
        chk(cyc_hi == 1, "S10 wbs_cyc_o stayed asserted between the transfers");
        chk(last_ack === 1'b1, "S10 second transfer acknowledged");
        chk(last_L == 4 + slv_ws,
            "S10 second transfer latency L == 4 + slave wait states");
        chk(stb_rises == 1,    "S10 second transfer raised one slave strobe");
        chk32(mem_word(32'h0000_00A0), 32'h4433_2211, "S10 first word written");
        chk32(mem_word(32'h0000_00A4), 32'h8877_6655, "S10 second word written");
        bus_idle;
        @(negedge clk);

                                                                           
                                                                                
                                                                            
        fill(32'h0000_00C0, 8, 8'hAA);
        slv_ws = 6; slv_mode = 0;
        @(negedge clk);
        wbm_adr_i = 32'h0000_00C0; wbm_dat_i = 32'hFFFF_FFFF;
        wbm_sel_i = 4'hF; wbm_we_i = 1'b1;
        wbm_cyc_i = 1'b1; wbm_stb_i = 1'b1;
        @(negedge clk);
        chk(wbs_stb_o === 1'b1, "S11 request in flight before reset");
        rst = 1'b1;
        bus_idle;
        @(negedge clk);
        @(negedge clk);
        chk(wbm_ack_o === 1'b0, "S11 wbm_ack_o cleared by synchronous reset");
        chk(wbm_err_o === 1'b0, "S11 wbm_err_o cleared by synchronous reset");
        chk(wbm_rty_o === 1'b0, "S11 wbm_rty_o cleared by synchronous reset");
        chk(wbs_stb_o === 1'b0, "S11 wbs_stb_o cleared by synchronous reset");
        chk(wbs_cyc_o === 1'b0, "S11 wbs_cyc_o cleared by synchronous reset");
        rst = 1'b0;
        @(negedge clk);
        @(negedge clk);
        chk32(mem_word(32'h0000_00C0), 32'hAAAA_AAAA,
              "S11 the aborted write did not reach memory");
        wr_check(32'h0000_00C0, 32'h1122_3344, 4'hF, 0);
        rd_check(32'h0000_00C0, 4'hF, 0);

                                                                           
        bus_idle;
        for (k = 0; k < 4; k = k + 1) begin
            @(negedge clk);
            chk(wbs_stb_o === 1'b0 && wbs_cyc_o === 1'b0,
                "S12 no slave request while the master is idle");
            chk(wbm_ack_o === 1'b0 && wbm_err_o === 1'b0 && wbm_rty_o === 1'b0,
                "S12 no master response while the master is idle");
        end

                                                                           
                                                                              
                                                                         
                                                                            
                                                                            
                                                                              
                                                                            
                                                                          
                                                                           
                                                                          
                                                                              
                            
        fill(32'h0000_00E0, 8, 8'hAA);
        slv_ws = 1; slv_mode = 0;
        a0 = 32'h0000_00E0;
        shadow_write(a0, 32'h4433_2211, 4'hF);
        @(negedge clk);
        wbm_adr_i = a0; wbm_dat_i = 32'h4433_2211; wbm_sel_i = 4'hF;
        wbm_we_i = 1'b1; wbm_cyc_i = 1'b1; wbm_stb_i = 1'b1;
        t_launch  = cyc;
        stb_rises = 0;
        stb_prev  = 1'b0;
        timed_out = 1'b0;
        begin : s13_wait
            forever begin
                if (wbs_stb_o === 1'b1 && stb_prev !== 1'b1)
                    stb_rises = stb_rises + 1;
                stb_prev = wbs_stb_o;
                if (wbm_ack_o === 1'b1 || wbm_err_o === 1'b1 ||
                    wbm_rty_o === 1'b1) begin
                    t_term = cyc;
                    disable s13_wait;
                end
                if (cyc - t_launch > 64) begin
                    timed_out = 1'b1;
                    t_term    = cyc;
                    disable s13_wait;
                end
                @(negedge clk);
            end
        end
        chk(!timed_out, "S13 transaction terminated within 64 cycles");
        last_L = t_term - t_launch + 1;
        if (!timed_out) begin
            total_op_cycles = total_op_cycles + last_L;
            op_count        = op_count + 1;
        end
                                                                                 
        chk(wbm_ack_o === 1'b1, "S13 transfer terminated with ACK");
        chk(last_L == 5,        "S13 latency L == 4 + slave wait states (1)");
        chk(wbs_stb_o === 1'b0, "S13 wbs_stb_o already low in the termination cycle");
        chk(wbs_cyc_o === 1'b1, "S13 wbs_cyc_o still asserted in the termination cycle");
        @(negedge clk);                                                        
        chk(wbs_stb_o === 1'b0,
            "S13 the trailing master strobe raised no second slave request");
        chk(wbm_ack_o === 1'b0, "S13 wbm_ack_o is exactly one cycle wide");
        chk(wbs_cyc_o === 1'b1, "S13 wbs_cyc_o asserted while wbm_cyc_i is asserted");
        wbm_stb_i = 1'b0; wbm_we_i = 1'b0;                                    
        @(negedge clk);
        chk(wbs_stb_o === 1'b0, "S13 still no second slave request");
        chk(wbm_ack_o === 1'b0, "S13 no second acknowledge for one master transfer");
        chk(stb_rises == 1,     "S13 the transfer raised exactly one slave strobe");
        chk(wbs_cyc_o === 1'b1,
            "S13 wbs_cyc_o asserted in the cycle the master ends its bus cycle");
        wbm_cyc_i = 1'b0;                                                        
        @(negedge clk);
        chk(wbs_cyc_o === 1'b0,
            "S13 wbs_cyc_o deasserted exactly one cycle after wbm_cyc_i");
        chk(wbs_stb_o === 1'b0, "S13 slave request stayed retired");
        chk32(mem_word(a0), shadow_word(a0),
              "S13 the transfer wrote its word once, with the held payload");
        bus_idle;
        @(negedge clk);

        saved_op_count = op_count;
        saved_op_cycles = total_op_cycles;
        rd_check(32'hA123_0041, 4'hF, 0);
        rd_check(32'h5EDC_0043, 4'hF, 2);
        op_count = saved_op_count;
        total_op_cycles = saved_op_cycles;
        chk(address_errors == 0, "all slave addresses preserve every master address bit");
        $display("SUMMARY pass=%0d total=%0d op_cycles=%0d ops=%0d",
                 pass_count, total_count, total_op_cycles, op_count);
        report;
        if (pass_count == total_count)
            $display("smoke_tb: all %0d published checks agree", total_count);
        else
            $display("smoke_tb: %0d of %0d published checks disagree",
                     total_count - pass_count, total_count);
        $finish;
    end

endmodule

`default_nettype wire
