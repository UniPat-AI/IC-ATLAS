  
                                 
  
        
  
                                                                            
                                                                         
                                                                         
                                                                              
                                                                          
                                                                           
                                               
  
               
  
                                                                          
                                                                           
                                                                             
                                                                    
  
                                                                              
                                                                              
  
            
  
                                                                               
                                                                              
                                                                            
                                                                              
                                                                              
                                                                             
                                               
  
              
  
                                                                              
                                                                                
                                                                              
                                                                            
                                                                           
                                                                     
                                                                            
                                                                               
                                                                          
                             
  
                                  
  
                                                                              
                                                                          
                                                                             
                                                                                
                                                                          
                                               
  
                  
  
                                                                   
                                    
  
                                                                
                                        
                                                                         
                                                       
  
                                                                               
                                                                              
                                                                                
                                                                               
                                                                               
                                                                               
  
                 
  
                                                                                
                                                                              
                                        
   

`timescale 1ns / 1ps
`default_nettype wire

module reference_tb;

    localparam integer CLK = 10;

                                                                             
    reg clk = 1'b0;
    always #(CLK/2) clk = ~clk;

    integer cycle = 0;

                                                                             
    reg         rst = 1'b1;

    reg  [3:0]  s_axil_awaddr  = 4'd0;
    reg  [2:0]  s_axil_awprot  = 3'd0;
    reg         s_axil_awvalid = 1'b0;
    wire        s_axil_awready;
    reg  [31:0] s_axil_wdata   = 32'd0;
    reg  [3:0]  s_axil_wstrb   = 4'd0;
    reg         s_axil_wvalid  = 1'b0;
    wire        s_axil_wready;
    wire [1:0]  s_axil_bresp;
    wire        s_axil_bvalid;
    reg         s_axil_bready  = 1'b0;
    reg  [3:0]  s_axil_araddr  = 4'd0;
    reg  [2:0]  s_axil_arprot  = 3'd0;
    reg         s_axil_arvalid = 1'b0;
    wire        s_axil_arready;
    wire [31:0] s_axil_rdata;
    wire [1:0]  s_axil_rresp;
    wire        s_axil_rvalid;
    reg         s_axil_rready  = 1'b0;

    wire        i2c_scl_o;
    wire        i2c_scl_t;
    wire        i2c_sda_o;
    wire        i2c_sda_t;

                                                                             
    reg  slv_scl_o = 1'b1;
    reg  slv_sda_o = 1'b1;
    reg  ext_scl_o = 1'b1;
    reg  ext_sda_o = 1'b1;

    wire scl = i2c_scl_o & slv_scl_o & ext_scl_o;
    wire sda = i2c_sda_o & slv_sda_o & ext_sda_o;

    i2c_master_axil dut (
        .clk(clk),
        .rst(rst),
        .s_axil_awaddr(s_axil_awaddr),
        .s_axil_awprot(s_axil_awprot),
        .s_axil_awvalid(s_axil_awvalid),
        .s_axil_awready(s_axil_awready),
        .s_axil_wdata(s_axil_wdata),
        .s_axil_wstrb(s_axil_wstrb),
        .s_axil_wvalid(s_axil_wvalid),
        .s_axil_wready(s_axil_wready),
        .s_axil_bresp(s_axil_bresp),
        .s_axil_bvalid(s_axil_bvalid),
        .s_axil_bready(s_axil_bready),
        .s_axil_araddr(s_axil_araddr),
        .s_axil_arprot(s_axil_arprot),
        .s_axil_arvalid(s_axil_arvalid),
        .s_axil_arready(s_axil_arready),
        .s_axil_rdata(s_axil_rdata),
        .s_axil_rresp(s_axil_rresp),
        .s_axil_rvalid(s_axil_rvalid),
        .s_axil_rready(s_axil_rready),
        .i2c_scl_i(scl),
        .i2c_scl_o(i2c_scl_o),
        .i2c_scl_t(i2c_scl_t),
        .i2c_sda_i(sda),
        .i2c_sda_o(i2c_sda_o),
        .i2c_sda_t(i2c_sda_t)
    );

                                                                             
    integer total  = 0;
    integer errors = 0;
                                                
    function [511:0] grading_group;
      input integer id;
      begin
        case (id)
            1, 2, 4, 70, 71, 75: grading_group = "F01_reset_state";
            3, 5, 6, 80: grading_group = "F02_host_responses";
            7, 8, 9, 10, 11, 12, 61: grading_group = "F03_prescale_register";
            13, 14, 15, 16, 17: grading_group = "F04_command_data_registers";
            18, 19, 20, 21, 22, 23, 24, 28, 29, 30, 31, 32, 33, 62, 76, 77: grading_group = "F05_write_transactions";
            25, 26, 27, 63, 64, 65: grading_group = "F06_bus_timing";
            34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46: grading_group = "F07_read_transactions";
            47, 48, 49, 50, 51: grading_group = "F08_repeated_start";
            52, 53, 54, 55: grading_group = "F09_missed_ack";
            56, 57, 58: grading_group = "F10_clock_stretch";
            59, 60: grading_group = "F11_external_bus";
            66, 67, 68, 69, 72, 73, 74, 81, 82, 83, 84, 85, 86: grading_group = "F12_queue_overflow";
            78, 79: grading_group = "F13_continuous_monitors";
            default: grading_group = "UNKNOWN";
        endcase
      end
    endfunction
                                              

    task chk(input [8*24:1] what, input integer id,
             input [31:0] got_v, input [31:0] exp_v);
      begin
        total = total + 1;
                                                    
        if (got_v === exp_v)
          $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"assertion_%0d\",\"passed\":true}", grading_group(id), id);
        else
          $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"assertion_%0d\",\"passed\":false}", grading_group(id), id);
                                                  
        if (got_v !== exp_v) begin
          errors = errors + 1;
          $display("FAIL %0s #%0d: got %h expected %h  @%0t cyc=%0d",
                   what, id, got_v, exp_v, $time, cycle);
        end
      end
    endtask

                                                                              
    integer total_op_cycles = 0;
    integer op_count        = 0;
    reg measure_ops = 1'b1;
    reg     op_active       = 1'b0;
    integer op_start        = 0;
    reg     op_scl_d        = 1'b1;
    reg     op_sda_d        = 1'b1;

    always @(posedge clk) begin
        cycle <= cycle + 1;
        if (scl && op_scl_d && !sda && op_sda_d) begin
            if (!op_active) begin
                op_active <= 1'b1;
                op_start  <= cycle;
            end
        end else if (scl && op_scl_d && sda && !op_sda_d) begin
            if (op_active) begin
                op_active       <= 1'b0;
                if (measure_ops) begin
                    op_count        <= op_count + 1;
                    total_op_cycles <= total_op_cycles + (cycle - op_start);
                end
            end
        end
        op_scl_d <= scl;
        op_sda_d <= sda;
    end

                                                                             
    reg mirror_bad = 1'b0;
    always @(posedge clk) begin
        if (i2c_scl_t !== i2c_scl_o || i2c_sda_t !== i2c_sda_o)
            mirror_bad <= 1'b1;
    end

                                                                             
                                                                           
                                                                               
    reg     mon_scl_d  = 1'b1;
    integer mon_hi     = 0;
    integer mon_lo     = 0;
    integer mon_hi_min = 1000000;
    integer mon_lo_min = 1000000;
    integer mon_gap    = 0;
    integer mon_gap_max = 0;
    reg     mon_seen   = 1'b0;
    reg     mon_en     = 1'b0;

    task mon_clear;
      begin
        mon_hi = 0; mon_lo = 0;
        mon_hi_min = 1000000; mon_lo_min = 1000000;
        mon_gap = 0; mon_gap_max = 0; mon_seen = 1'b0;
      end
    endtask

    always @(negedge clk) begin
        if (mon_en) begin
            if (scl) begin
                mon_hi = mon_hi + 1;
                if (mon_lo > 0) begin
                    if (mon_lo < mon_lo_min) mon_lo_min = mon_lo;
                    mon_lo = 0;
                end
            end else begin
                mon_lo = mon_lo + 1;
                if (mon_hi > 0) begin
                    if (mon_hi < mon_hi_min) mon_hi_min = mon_hi;
                    mon_hi = 0;
                end
            end
            if (op_active) begin
                mon_gap = mon_gap + 1;
                if (scl && !mon_scl_d) begin
                    if (mon_seen && mon_gap > mon_gap_max) mon_gap_max = mon_gap;
                    mon_gap  = 0;
                    mon_seen = 1'b1;
                end
            end else begin
                mon_gap  = 0;
                mon_seen = 1'b0;
            end
        end
        mon_scl_d <= scl;
    end

                                                                            
    localparam [6:0] SLV_ADDR = 7'h50;

    localparam [2:0] SL_IDLE    = 3'd0,
                     SL_ADDR    = 3'd1,
                     SL_ADR_ACK = 3'd2,
                     SL_WR      = 3'd3,
                     SL_WR_ACK  = 3'd4,
                     SL_RD      = 3'd5,
                     SL_RD_ACK  = 3'd6,
                     SL_DEAD    = 3'd7;

    reg  [2:0]  sl_state = SL_IDLE;
    reg  [3:0]  sl_bit   = 4'd0;
    reg  [7:0]  sl_sh    = 8'd0;
    reg         sl_rd    = 1'b0;
    reg         sl_mack  = 1'b1;
    reg  [7:0]  sl_addr_seen = 8'd0;

    reg  [7:0]  sl_rx [0:127];
    integer     sl_rx_n = 0;
    reg  [7:0]  sl_tx [0:127];
    integer     sl_tx_n = 0;

    integer     sl_start_cnt = 0;
    integer     sl_stop_cnt  = 0;
    integer     sl_ack_cnt   = 0;
    integer     sl_nak_cnt   = 0;

    integer     sl_stretch_len = 0;                                          
    integer     sl_stretch_cnt = 0;

    reg         sl_scl_d = 1'b1;
    reg         sl_sda_d = 1'b1;

    wire sl_rise  =  scl & ~sl_scl_d;
    wire sl_fall  = ~scl &  sl_scl_d;
    wire sl_start =  scl &  sl_scl_d & ~sda &  sl_sda_d;
    wire sl_stop  =  scl &  sl_scl_d &  sda & ~sl_sda_d;

    task sl_reset;
      begin
        sl_state = SL_IDLE;
        sl_bit   = 4'd0;
        sl_sh    = 8'd0;
        slv_scl_o = 1'b1;
        slv_sda_o = 1'b1;
        sl_stretch_cnt = 0;
      end
    endtask

    task sl_clear_counts;
      begin
        sl_start_cnt = 0;
        sl_stop_cnt  = 0;
        sl_ack_cnt   = 0;
        sl_nak_cnt   = 0;
      end
    endtask

    always @(negedge clk) begin
                             
        if (sl_stretch_cnt != 0) sl_stretch_cnt <= sl_stretch_cnt - 1;
        slv_scl_o <= (sl_stretch_cnt <= 1);

        if (sl_start) begin
            sl_start_cnt <= sl_start_cnt + 1;
            sl_state     <= SL_ADDR;
            sl_bit       <= 4'd0;
            sl_sh        <= 8'd0;
            slv_sda_o    <= 1'b1;
        end else if (sl_stop) begin
            sl_stop_cnt <= sl_stop_cnt + 1;
            sl_state    <= SL_IDLE;
            slv_sda_o   <= 1'b1;
        end else begin
            case (sl_state)
                SL_ADDR: begin
                    if (sl_rise && sl_bit < 4'd8) begin
                        sl_sh  <= {sl_sh[6:0], sda};
                        sl_bit <= sl_bit + 4'd1;
                    end
                    if (sl_fall && sl_bit == 4'd8) begin
                        sl_addr_seen <= sl_sh;
                        if (sl_sh[7:1] == SLV_ADDR) begin
                            slv_sda_o <= 1'b0;
                            sl_rd     <= sl_sh[0];
                            sl_state  <= SL_ADR_ACK;
                        end else begin
                            sl_state  <= SL_DEAD;
                        end
                    end
                end
                SL_ADR_ACK: begin
                    if (sl_fall) begin
                        sl_stretch_cnt <= sl_stretch_len;
                        sl_bit         <= 4'd1;
                        if (sl_rd) begin
                            slv_sda_o <= sl_tx[sl_tx_n][7];
                            sl_sh     <= {sl_tx[sl_tx_n][6:0], 1'b0};
                            sl_tx_n   <= sl_tx_n + 1;
                            sl_state  <= SL_RD;
                        end else begin
                            slv_sda_o <= 1'b1;
                            sl_bit    <= 4'd0;
                            sl_sh     <= 8'd0;
                            sl_state  <= SL_WR;
                        end
                    end
                end
                SL_WR: begin
                    if (sl_rise && sl_bit < 4'd8) begin
                        sl_sh  <= {sl_sh[6:0], sda};
                        sl_bit <= sl_bit + 4'd1;
                    end
                    if (sl_fall && sl_bit == 4'd8) begin
                        sl_rx[sl_rx_n] <= sl_sh;
                        sl_rx_n        <= sl_rx_n + 1;
                        slv_sda_o      <= 1'b0;
                        sl_state       <= SL_WR_ACK;
                    end
                end
                SL_WR_ACK: begin
                    if (sl_fall) begin
                        sl_stretch_cnt <= sl_stretch_len;
                        slv_sda_o      <= 1'b1;
                        sl_bit         <= 4'd0;
                        sl_sh          <= 8'd0;
                        sl_state       <= SL_WR;
                    end
                end
                SL_RD: begin
                    if (sl_fall) begin
                        if (sl_bit == 4'd8) begin
                            slv_sda_o <= 1'b1;
                            sl_state  <= SL_RD_ACK;
                        end else begin
                            slv_sda_o <= sl_sh[7];
                            sl_sh     <= {sl_sh[6:0], 1'b0};
                            sl_bit    <= sl_bit + 4'd1;
                        end
                    end
                end
                SL_RD_ACK: begin
                    if (sl_rise) begin
                        sl_mack <= sda;
                        if (sda) sl_nak_cnt <= sl_nak_cnt + 1;
                        else     sl_ack_cnt <= sl_ack_cnt + 1;
                    end
                    if (sl_fall) begin
                        sl_stretch_cnt <= sl_stretch_len;
                        if (sl_mack == 1'b0) begin
                            slv_sda_o <= sl_tx[sl_tx_n][7];
                            sl_sh     <= {sl_tx[sl_tx_n][6:0], 1'b0};
                            sl_tx_n   <= sl_tx_n + 1;
                            sl_bit    <= 4'd1;
                            sl_state  <= SL_RD;
                        end else begin
                            sl_state  <= SL_DEAD;
                        end
                    end
                end
                default: ;
            endcase
        end
        sl_scl_d <= scl;
        sl_sda_d <= sda;
    end

                                                                              
    reg host_bad = 1'b0;
    reg host_sampled = 1'b0;
    reg expect_awready, expect_arready, expect_bvalid, expect_rvalid;
    reg hold_rdata;
    reg [31:0] held_rdata;

    always @(posedge clk) begin
        host_sampled <= 1'b1;
        expect_awready <= !rst && s_axil_awvalid && s_axil_wvalid && !s_axil_bvalid;
        expect_arready <= !rst && s_axil_arvalid && !s_axil_rvalid;
        expect_bvalid <= !rst && ((s_axil_awvalid && s_axil_wvalid && !s_axil_bvalid) ||
                                  (s_axil_bvalid && !s_axil_bready));
        expect_rvalid <= !rst && ((s_axil_arvalid && !s_axil_rvalid) ||
                                  (s_axil_rvalid && !s_axil_rready));
        hold_rdata <= !rst && s_axil_rvalid && !s_axil_rready;
        held_rdata <= s_axil_rdata;
    end

    always @(negedge clk) begin
        if (host_sampled &&
            (s_axil_awready !== expect_awready || s_axil_wready !== expect_awready ||
             s_axil_arready !== expect_arready || s_axil_bvalid !== expect_bvalid ||
             s_axil_rvalid !== expect_rvalid || s_axil_bresp !== 2'b00 ||
             s_axil_rresp !== 2'b00 || (hold_rdata && s_axil_rdata !== held_rdata)))
            host_bad <= 1'b1;
    end

    task host_stalls;
      begin
        @(negedge clk);
        s_axil_awaddr <= 4'hC;
        s_axil_wdata <= 32'd2;
        s_axil_wstrb <= 4'h3;
        s_axil_awvalid <= 1'b1;
        s_axil_wvalid <= 1'b0;
        s_axil_araddr <= 4'h0;
        s_axil_arvalid <= 1'b1;
        s_axil_bready <= 1'b0;
        s_axil_rready <= 1'b0;
        repeat (3) @(negedge clk);
        s_axil_wvalid <= 1'b1;
        repeat (4) @(negedge clk);
        s_axil_awvalid <= 1'b0;
        s_axil_wvalid <= 1'b0;
        s_axil_arvalid <= 1'b0;
        s_axil_bready <= 1'b1;
        s_axil_rready <= 1'b1;
        repeat (2) @(negedge clk);
        s_axil_bready <= 1'b0;
        s_axil_rready <= 1'b0;
      end
    endtask

    reg [1:0]  bresp_last = 2'b11;
    reg [1:0]  rresp_last = 2'b11;

    task axil_write(input [3:0] addr, input [3:0] strb, input [31:0] data);
      begin
        @(negedge clk);
        s_axil_awaddr  <= addr;
        s_axil_awvalid <= 1'b1;
        s_axil_wdata   <= data;
        s_axil_wstrb   <= strb;
        s_axil_wvalid  <= 1'b1;
        s_axil_bready  <= 1'b1;
        @(posedge clk);
        while (!s_axil_bvalid) @(posedge clk);
        bresp_last = s_axil_bresp;
        @(negedge clk);
        s_axil_awvalid <= 1'b0;
        s_axil_wvalid  <= 1'b0;
        s_axil_bready  <= 1'b0;
      end
    endtask

    task axil_read(input [3:0] addr, output [31:0] data);
      begin
        @(negedge clk);
        s_axil_araddr  <= addr;
        s_axil_arvalid <= 1'b1;
        s_axil_rready  <= 1'b1;
        @(posedge clk);
        while (!s_axil_rvalid) @(posedge clk);
        data       = s_axil_rdata;
        rresp_last = s_axil_rresp;
        @(negedge clk);
        s_axil_arvalid <= 1'b0;
        s_axil_rready  <= 1'b0;
      end
    endtask

                         
    localparam [3:0] REG_STATUS   = 4'h0;
    localparam [3:0] REG_COMMAND  = 4'h4;
    localparam [3:0] REG_DATA     = 4'h8;
    localparam [3:0] REG_PRESCALE = 4'hC;

    reg [31:0] rd;
    reg        busy_seen;
    integer    i;
    integer    guard;
    integer    idle_ok;
    integer    base;
    reg old_full;
    reg [31:0] before_status;
    integer admitted;
    integer received;
    integer capacity_bad;
    integer flags_bad;
    integer data_bad;
    integer probe;
    integer poll_count;

                                                                            
                                                                           
                                                                         
                                                                                
                                                                   
    task wait_busy;
      begin
        guard = 0;
        rd    = 32'd0;
        while (guard < 4000 && rd[0] !== 1'b1) begin
            axil_read(REG_STATUS, rd);
            guard = guard + 1;
        end
      end
    endtask

    task wait_idle;
      begin
        guard   = 0;
        idle_ok = 0;
        while (guard < 40000 && idle_ok < 8) begin
            axil_read(REG_STATUS, rd);
            if (rd[8] === 1'b1 && rd[0] === 1'b0 && rd[2] === 1'b0)
                 idle_ok = idle_ok + 1;
            else idle_ok = 0;
            guard = guard + 1;
        end
      end
    endtask

    task apply_reset;
      begin
        @(negedge clk);
        rst = 1'b1;
        repeat (4) @(negedge clk);
        rst = 1'b0;
        sl_reset;
        repeat (2) @(negedge clk);
      end
    endtask

    initial begin : main
        sl_tx[0] = 8'h81;
        sl_tx[1] = 8'h42;
        sl_tx[2] = 8'h24;
        sl_tx[3] = 8'h18;
        sl_tx[4] = 8'h97;
        sl_tx[5] = 8'h6B;
        sl_tx[6] = 8'hE5;
        sl_tx[7] = 8'hD0;
        sl_tx[8] = 8'h0F;
        sl_tx[9] = 8'hF0;
        for (i = 10; i < 16; i = i + 1) sl_tx[i] = 8'h5C;

                                                                           
        repeat (3) @(negedge clk);
        chk("reset i2c released", 1,
            {28'd0, i2c_scl_o, i2c_scl_t, i2c_sda_o, i2c_sda_t}, 32'h0000000F);
        @(negedge clk);
        rst = 1'b0;
        repeat (2) @(negedge clk);

        axil_read(REG_STATUS, rd);
        chk("reset status", 2, rd, 32'h00004900);
        chk("rresp okay", 3, {30'd0, rresp_last}, 32'h00000000);
        axil_read(REG_PRESCALE, rd);
        chk("reset prescale", 4, rd, 32'h00000001);

                                             
        axil_write(REG_STATUS, 4'hF, 32'h00000000);
        chk("bresp okay", 5, {30'd0, bresp_last}, 32'h00000000);
        axil_read(REG_STATUS, rd);
        chk("status read has no side effect", 6, rd, 32'h00004900);

                                                                              
        axil_write(REG_PRESCALE, 4'hF, 32'h00001234);
        axil_read(REG_PRESCALE, rd);
        chk("prescale full write", 7, rd, 32'h00001234);

        axil_write(REG_PRESCALE, 4'h1, 32'h000000AB);
        axil_read(REG_PRESCALE, rd);
        chk("prescale wstrb0", 8, rd, 32'h000012AB);

        axil_write(REG_PRESCALE, 4'h2, 32'h0000CD00);
        axil_read(REG_PRESCALE, rd);
        chk("prescale wstrb1", 9, rd, 32'h0000CDAB);

        axil_write(REG_PRESCALE, 4'hC, 32'h0000FFFF);
        axil_read(REG_PRESCALE, rd);
        chk("wstrb 3 2 inert", 10, rd, 32'h0000CDAB);

                                       
        axil_write(4'hE, 4'h3, 32'h00000002);
        axil_read(4'hC, rd);
        chk("write alias 0xE", 11, rd, 32'h00000002);
        axil_read(4'hF, rd);
        chk("read alias 0xF", 12, rd, 32'h00000002);

                                                                              
                                                                              
                                                                               
                                                                               
                                                                
        axil_write(REG_COMMAND, 4'h3, 32'h00000000);
        axil_write(REG_COMMAND, 4'h1, 32'h00000050);
        axil_read(REG_STATUS, rd);
        chk("address only does not push", 13, rd, 32'h00004900);
        axil_read(REG_COMMAND, rd);
        chk("command read back", 14, rd, 32'h00000050);

        axil_write(REG_COMMAND, 4'h2, 32'h00000000);
        axil_read(REG_STATUS, rd);
        chk("all flags zero does not push", 15, rd, 32'h00004900);
        axil_read(REG_COMMAND, rd);
        chk("command flags cleared", 16, rd, 32'h00000050);

                                                         
        axil_write(REG_DATA, 4'h2, 32'h0000FFFF);
        axil_read(REG_STATUS, rd);
        chk("data wstrb1 alone inert", 17, rd, 32'h00004900);

                                                                              
        mon_clear;
        mon_en = 1'b1;
        sl_clear_counts;
        base = sl_rx_n;
        axil_write(REG_DATA,    4'h3, 32'h0000005A);
        axil_write(REG_COMMAND, 4'hF, 32'h00001450);                            
        busy_seen = 1'b0;
        guard = 0;
        while (guard < 200 && !busy_seen) begin
            axil_read(REG_STATUS, rd);
            if (rd[0]) busy_seen = 1'b1;
            guard = guard + 1;
        end
        chk("busy asserted", 18, {31'd0, busy_seen}, 32'h00000001);
        wait_idle;
        mon_en = 1'b0;
        chk("one byte received", 19, sl_rx_n - base, 32'h00000001);
        chk("byte value", 20, {24'd0, sl_rx[base]}, 32'h0000005A);
        chk("address and rw bit", 21, {24'd0, sl_addr_seen}, 32'h000000A0);
        chk("one start", 22, sl_start_cnt, 32'h00000001);
        chk("one stop", 23, sl_stop_cnt, 32'h00000001);
        axil_read(REG_STATUS, rd);
        chk("idle after write", 24, rd, 32'h00004900);
                                                                              
        chk("scl high at prescale 2", 25,
            (mon_hi_min >= 4), 32'd1);
        chk("scl low at prescale 2", 26,
            (mon_lo_min >= 4), 32'd1);
        chk("scl period at prescale 2", 27,
            (mon_gap_max <= 40) ? 32'd1 : mon_gap_max, 32'd1);

        // --------------------------------------------- multiple byte write
        sl_clear_counts;
        base = sl_rx_n;
        axil_write(REG_DATA,    4'h3, 32'h000000A5);
        axil_write(REG_DATA,    4'h3, 32'h0000003C);
        axil_write(REG_DATA,    4'h3, 32'h000002C3);                   
        axil_write(REG_COMMAND, 4'hF, 32'h00001850);                          
        wait_busy;
        wait_idle;
        chk("three bytes received", 28, sl_rx_n - base, 32'h00000003);
        chk("block byte 0", 29, {24'd0, sl_rx[base+0]}, 32'h000000A5);
        chk("block byte 1", 30, {24'd0, sl_rx[base+1]}, 32'h0000003C);
        chk("block byte 2", 31, {24'd0, sl_rx[base+2]}, 32'h000000C3);
        chk("one start block", 32, sl_start_cnt, 32'h00000001);
        axil_read(REG_STATUS, rd);
        chk("idle after block", 33, rd, 32'h00004900);

                                                                             
        sl_clear_counts;
        axil_write(REG_COMMAND, 4'hF, 32'h00001250);                           
        wait_busy;
        wait_idle;
        axil_read(REG_STATUS, rd);
        chk("read queue not empty", 34, rd, 32'h00000900);
        axil_read(REG_DATA, rd);
        chk("read byte 0x81 last", 35, rd, 32'h00000381);
        axil_read(REG_STATUS, rd);
        chk("read queue drained", 36, rd, 32'h00004900);
        axil_read(REG_DATA, rd);
        chk("empty read has no data", 37, rd & 32'h00000100, 32'h00000000);
        chk("address and rw bit read", 38, {24'd0, sl_addr_seen}, 32'h000000A1);
        chk("single read nak", 39, sl_nak_cnt, 32'h00000001);

        // -------------------------------------------------- two byte read
        sl_clear_counts;
        axil_write(REG_COMMAND, 4'hF, 32'h00000250);                   
        axil_write(REG_COMMAND, 4'hF, 32'h00001250);                
        wait_busy;
        wait_idle;
        axil_read(REG_DATA, rd);
        chk("first of two", 40, rd, 32'h00000142);
        axil_read(REG_DATA, rd);
        chk("second of two", 41, rd, 32'h00000324);
        axil_read(REG_STATUS, rd);
        chk("idle after two reads", 42, rd, 32'h00004900);
        chk("one ack in two byte read", 43, sl_ack_cnt, 32'h00000001);
        chk("one nak in two byte read", 44, sl_nak_cnt, 32'h00000001);
        chk("one start two byte read", 45, sl_start_cnt, 32'h00000001);
        chk("one stop two byte read", 46, sl_stop_cnt, 32'h00000001);

                                                                           
        sl_clear_counts;
        base = sl_rx_n;
        axil_write(REG_DATA,    4'h3, 32'h0000006E);
        axil_write(REG_COMMAND, 4'hF, 32'h00000450);                    
        axil_write(REG_COMMAND, 4'hF, 32'h00001250);                
        wait_busy;
        wait_idle;
        chk("write leg byte", 47, {24'd0, sl_rx[base]}, 32'h0000006E);
        axil_read(REG_DATA, rd);
        chk("read leg byte", 48, rd, 32'h00000318);
        chk("two starts one transaction", 49, sl_start_cnt, 32'h00000002);
        chk("one stop repeated start", 50, sl_stop_cnt, 32'h00000001);
        axil_read(REG_STATUS, rd);
        chk("idle after repeated start", 51, rd, 32'h00004900);

                                                                                
        sl_clear_counts;
        axil_write(REG_DATA,    4'h3, 32'h00000011);
        axil_write(REG_COMMAND, 4'hF, 32'h00001477);                            
        wait_busy;
        wait_idle;
        axil_read(REG_STATUS, rd);
        chk("missed ack latched", 52, rd, 32'h00004908);
        axil_write(REG_STATUS, 4'h2, 32'h00000008);                 
        axil_read(REG_STATUS, rd);
        chk("wrong lane does not clear", 53, rd, 32'h00004908);
        axil_write(REG_STATUS, 4'h1, 32'h00000008);
        axil_read(REG_STATUS, rd);
        chk("missed ack cleared", 54, rd, 32'h00004900);
        chk("stop issued despite nak", 55, sl_stop_cnt, 32'h00000001);

                                                                             
        sl_clear_counts;
        base = sl_rx_n;
        sl_stretch_len = 40;
        axil_write(REG_DATA,    4'h3, 32'h000000E7);
        axil_write(REG_COMMAND, 4'hF, 32'h00001450);
        wait_busy;
        wait_idle;
        sl_stretch_len = 0;
        chk("stretched byte value", 56, {24'd0, sl_rx[base]}, 32'h000000E7);
        chk("stretched byte count", 57, sl_rx_n - base, 32'h00000001);
        axil_read(REG_STATUS, rd);
        chk("idle after stretch", 58, rd, 32'h00004900);

                                                                            
        @(negedge clk);
        ext_sda_o = 1'b0;                                                   
        repeat (6) @(negedge clk);
        axil_read(REG_STATUS, rd);
        chk("external start sets bus active", 59, rd, 32'h00004904);
        @(negedge clk);
        ext_sda_o = 1'b1;                                                  
        repeat (6) @(negedge clk);
        axil_read(REG_STATUS, rd);
        chk("external stop clears bus active", 60, rd, 32'h00004900);
        sl_reset;

                                                                              
        axil_write(REG_PRESCALE, 4'h3, 32'h00000005);
        axil_read(REG_PRESCALE, rd);
        chk("prescale five", 61, rd, 32'h00000005);
        mon_clear;
        mon_en = 1'b1;
        sl_clear_counts;
        base = sl_rx_n;
        axil_write(REG_DATA,    4'h3, 32'h00000099);
        axil_write(REG_COMMAND, 4'hF, 32'h00001450);
        wait_busy;
        wait_idle;
        mon_en = 1'b0;
        chk("byte at prescale five", 62, {24'd0, sl_rx[base]}, 32'h00000099);
        chk("scl high at prescale 5", 63,
            (mon_hi_min >= 10), 32'd1);
        chk("scl low at prescale 5", 64,
            (mon_lo_min >= 10), 32'd1);
        chk("scl period at prescale 5", 65,
            (mon_gap_max <= 52) ? 32'd1 : mon_gap_max, 32'd1);

                                                                          
        for (i = 0; i < 40; i = i + 1)
            axil_write(REG_DATA, 4'h3, 32'h00000000 + i);
        axil_read(REG_STATUS, rd);
        old_full = rd[12];
        chk("write full defined", 66, (rd[12] === 1'b0 || rd[12] === 1'b1), 1);
        chk("write overflow consistent", 67, (!rd[13] || rd[12]), 1);
        axil_write(REG_STATUS, 4'h2, 32'h00002000);
        axil_read(REG_STATUS, rd);
        chk("write overflow cleared", 68, rd & 32'h00002000, 32'h00000000);
        chk("write full unchanged", 69, rd[12], old_full);

        apply_reset;
        axil_read(REG_STATUS, rd);
        chk("reset flushes write queue", 70, rd, 32'h00004900);
        axil_read(REG_PRESCALE, rd);
        chk("reset restores prescale", 71, rd, 32'h00000001);

                                                                          
        axil_write(REG_PRESCALE, 4'h3, 32'h00000002);
        axil_write(REG_DATA,    4'h3, 32'h000000BD);
        axil_write(REG_COMMAND, 4'hF, 32'h00001450);                         
        for (i = 0; i < 40; i = i + 1)
            axil_write(REG_COMMAND, 4'hF, 32'h00001050);              
        axil_read(REG_STATUS, rd);
        chk("command full defined", 72, (rd[9] === 1'b0 || rd[9] === 1'b1), 1);
        chk("command ovf defined", 73, (rd[10] === 1'b0 || rd[10] === 1'b1), 1);
        axil_write(REG_STATUS, 4'h2, 32'h00000400);
        axil_read(REG_STATUS, rd);
        chk("command overflow cleared", 74, rd & 32'h00000400, 32'h00000000);

        apply_reset;
        axil_read(REG_STATUS, rd);
        chk("reset flushes command queue", 75, rd, 32'h00004900);

                                                                                   
        axil_write(REG_PRESCALE, 4'h3, 32'h00000002);
        sl_clear_counts;
        base = sl_rx_n;
        axil_write(REG_DATA,    4'h3, 32'h0000007B);
        axil_write(REG_COMMAND, 4'hF, 32'h00001450);
        wait_busy;
        wait_idle;
        chk("byte after reset", 76, {24'd0, sl_rx[base]}, 32'h0000007B);
        axil_read(REG_STATUS, rd);
        chk("idle after reset transaction", 77, rd, 32'h00004900);

                                                                          
        chk("output enable mirrors value", 78, {31'd0, mirror_bad}, 32'h00000000);
        chk("transactions measured", 79,
            (op_count >= 9) ? 32'd1 : op_count, 32'd1);

        repeat (4) @(negedge clk);

        measure_ops = 1'b0;
        apply_reset;
        sl_clear_counts;
        sl_rx_n = 0;
        axil_write(REG_PRESCALE, 4'h3, 32'd2);
        admitted = 0;
        capacity_bad = 0;
        flags_bad = 0;
        data_bad = 0;
        for (probe = 0; probe < 96; probe = probe + 1) begin
            axil_read(REG_STATUS, before_status);
            if (probe < 32 && before_status[12] !== 1'b0) capacity_bad = capacity_bad + 1;
            axil_write(REG_DATA, 4'h3, probe);
            axil_read(REG_STATUS, rd);
            if (rd[13] !== before_status[12]) flags_bad = flags_bad + 1;
            if (before_status[12] === 1'b0) admitted = admitted + 1;
            if (before_status[12] === 1'b1 && rd[12] !== 1'b1) flags_bad = flags_bad + 1;
            axil_write(REG_STATUS, 4'h2, 32'h00002000);
        end
        for (probe = 0; probe < admitted; probe = probe + 1) begin
            axil_write(REG_COMMAND, 4'h3, 32'h00001450);
            wait_busy;
            wait_idle;
            if (sl_rx_n != probe + 1 || sl_rx[probe] !== probe[7:0]) data_bad = data_bad + 1;
        end
        axil_read(REG_STATUS, rd);
        if (rd[11] !== 1'b1 || rd[12] !== 1'b0) data_bad = data_bad + 1;
        chk("write minimum capacity", 81, capacity_bad, 0);
        chk("write admission flags", 82, flags_bad, 0);
        chk("write retained sequence", 83, data_bad, 0);

        apply_reset;
        sl_clear_counts;
        sl_tx_n = 0;
        axil_write(REG_PRESCALE, 4'h3, 32'd2);
        for (probe = 0; probe < 128; probe = probe + 1) sl_tx[probe] = probe ^ 8'hA5;
        axil_write(REG_COMMAND, 4'h3, 32'h00001450);
        wait_busy;
        admitted = 0;
        capacity_bad = 0;
        flags_bad = 0;
        data_bad = 0;
        for (probe = 0; probe < 96; probe = probe + 1) begin
            axil_read(REG_STATUS, before_status);
            if (probe < 32 && before_status[9] !== 1'b0) capacity_bad = capacity_bad + 1;
            axil_write(REG_COMMAND, 4'h3, 32'h00001250);
            axil_read(REG_STATUS, rd);
            if (rd[10] !== before_status[9]) flags_bad = flags_bad + 1;
            if (before_status[9] === 1'b0) admitted = admitted + 1;
            if (before_status[9] === 1'b1 && rd[9] !== 1'b1) flags_bad = flags_bad + 1;
            axil_write(REG_STATUS, 4'h2, 32'h00000400);
        end
        axil_write(REG_DATA, 4'h3, 32'h000000BD);
        received = 0;
        poll_count = 0;
        while (received < admitted && poll_count < 30000) begin
            axil_read(REG_DATA, rd);
            if (rd[8] === 1'b1) begin
                if (rd[9] !== 1'b1 || rd[7:0] !== (received[7:0] ^ 8'hA5))
                    data_bad = data_bad + 1;
                received = received + 1;
            end
            poll_count = poll_count + 1;
        end
        wait_idle;
        axil_read(REG_DATA, rd);
        if (received != admitted || rd[8] !== 1'b0 ||
            sl_start_cnt != admitted + 1 || sl_stop_cnt != admitted + 1)
            data_bad = data_bad + 1;
        chk("command minimum capacity", 84, capacity_bad, 0);
        chk("command admission flags", 85, flags_bad, 0);
        chk("command retained sequence", 86, data_bad, 0);
        host_stalls;
        chk("host acceptance and hold", 80, host_bad, 0);

                                                    
        if (total == 86)
          $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":%0d,\"passed_count\":%0d}", total, total - errors);
                                                  
        $display("IC_ATLAS_METRIC=pass_count=%0d",      total - errors);
        $display("IC_ATLAS_METRIC=total_count=%0d",     total);
        $display("IC_ATLAS_METRIC=errors=%0d",          errors);
        $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
        $display("IC_ATLAS_METRIC=op_count=%0d",        (op_count == 0) ? 1 : op_count);
        if (errors == 0) $display("Passed %0d/%0d", total, total);
        else             $display("Failed %0d/%0d", total - errors, total);
        $finish;
    end

    initial begin : watchdog
        #4000000;
        $display("FAIL watchdog: simulation did not finish");
        $display("IC_ATLAS_METRIC=pass_count=%0d",      total - errors);
        $display("IC_ATLAS_METRIC=total_count=%0d",     total + 1);
        $display("IC_ATLAS_METRIC=errors=%0d",          errors + 1);
        $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
        $display("IC_ATLAS_METRIC=op_count=%0d",        (op_count == 0) ? 1 : op_count);
        $display("Failed %0d/%0d", total - errors, total + 1);
        $finish;
    end

endmodule

`default_nettype wire
