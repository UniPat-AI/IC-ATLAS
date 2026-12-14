  
                                              
  
                    
  
                                                                          
                                                                                   
  
                    
  
                                                                               
                                                                          
                                                                           
                                          
                                                                                
                                                                               
                                                                               
                                                                               
  
            
  
                                                                               
                                                                                 
                                                                               
                                                                                
                                                                                
                                                                          
                                                                              
                                                                           
                            
  
                                  
  
                                                                              
                                                                          
                                                                             
                                                                                
                                                                          
                                               
  
                  
  
                                                                   
                                    
  
                                                                
                                        
                                                                         
                                                       
  
                                                                               
                                                                              
                                                                                
                                                                               
                                                                               
                                                                               
  
                                                                               
                                                            
  
                 
  
                                                                                
                                                                  
                                                                            
                                                                         
                                                               
  
        
  
                                                   
                  
                                                             
                       
  
                                                                 
                                                       
                                                                             
                      
  
                 
  
                                                                                
                                                                              
                                        
   

`timescale 1ns / 1ps
`default_nettype wire

module smoke_tb;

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

    wire scl = i2c_scl_o & slv_scl_o;
    wire sda = i2c_sda_o & slv_sda_o;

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

    task chk(input [8*24:1] what, input integer id,
             input [31:0] got_v, input [31:0] exp_v);
      begin
        total = total + 1;
        if (got_v !== exp_v) begin
          errors = errors + 1;
          $display("FAIL %0s #%0d: got %h expected %h  @%0t cyc=%0d",
                   what, id, got_v, exp_v, $time, cycle);
        end
      end
    endtask

                                                                              
    integer total_op_cycles = 0;
    integer op_count        = 0;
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
                op_count        <= op_count + 1;
                total_op_cycles <= total_op_cycles + (cycle - op_start);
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

    reg  [7:0]  sl_rx [0:15];
    integer     sl_rx_n = 0;
    reg  [7:0]  sl_tx [0:7];
    integer     sl_tx_n = 0;

    integer     sl_start_cnt = 0;
    integer     sl_stop_cnt  = 0;
    integer     sl_ack_cnt   = 0;
    integer     sl_nak_cnt   = 0;

    reg         sl_scl_d = 1'b1;
    reg         sl_sda_d = 1'b1;

    wire sl_rise  =  scl & ~sl_scl_d;
    wire sl_fall  = ~scl &  sl_scl_d;
    wire sl_start =  scl &  sl_scl_d & ~sda &  sl_sda_d;
    wire sl_stop  =  scl &  sl_scl_d &  sda & ~sl_sda_d;

    task sl_clear_counts;
      begin
        sl_start_cnt = 0;
        sl_stop_cnt  = 0;
        sl_ack_cnt   = 0;
        sl_nak_cnt   = 0;
      end
    endtask

    always @(negedge clk) begin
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
                        sl_bit <= 4'd1;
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
                        slv_sda_o <= 1'b1;
                        sl_bit    <= 4'd0;
                        sl_sh     <= 8'd0;
                        sl_state  <= SL_WR;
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

    reg [1:0] bresp_last = 2'b11;
    reg [1:0] rresp_last = 2'b11;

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
    integer    i;
    integer    guard;
    integer    idle_ok;
    integer    base;

                                                                            
                                                                           
                                                                         
                                                                                
                                                                   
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

    initial begin : main
        sl_tx[0] = 8'hde;
        sl_tx[1] = 8'had;
        sl_tx[2] = 8'hbe;
        sl_tx[3] = 8'hef;
        for (i = 4; i < 8; i = i + 1) sl_tx[i] = 8'h00;

                                                                              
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

                                                                              
        axil_write(REG_PRESCALE, 4'h3, 32'h00000002);
        chk("bresp okay", 5, {30'd0, bresp_last}, 32'h00000000);
        axil_read(REG_PRESCALE, rd);
        chk("prescale written", 6, rd, 32'h00000002);
        axil_write(REG_PRESCALE, 4'hC, 32'h0000FFFF);
        axil_read(REG_PRESCALE, rd);
        chk("wstrb 3 2 inert", 7, rd, 32'h00000002);
        axil_read(4'hF, rd);
        chk("read alias 0xF", 8, rd, 32'h00000002);

                                                                              
                                                                              
                                                                               
                                                                               
                                                                
        axil_write(REG_COMMAND, 4'h3, 32'h00000000);
        axil_write(REG_COMMAND, 4'h1, 32'h00000050);
        axil_read(REG_STATUS, rd);
        chk("address only does not push", 9, rd, 32'h00004900);
        axil_read(REG_COMMAND, rd);
        chk("command read back", 10, rd, 32'h00000050);

                                                                              
        sl_clear_counts;
        base = sl_rx_n;
        axil_write(REG_DATA,    4'h3, 32'h00000011);
        axil_write(REG_COMMAND, 4'hF, 32'h00001450);                            
        wait_busy;
        wait_idle;
        chk("one byte received", 11, sl_rx_n - base, 32'h00000001);
        chk("byte value", 12, {24'd0, sl_rx[base]}, 32'h00000011);
        chk("address and rw bit", 13, {24'd0, sl_addr_seen}, 32'h000000A0);
        chk("one start", 14, sl_start_cnt, 32'h00000001);
        chk("one stop", 15, sl_stop_cnt, 32'h00000001);
        axil_read(REG_STATUS, rd);
        chk("idle after write", 16, rd, 32'h00004900);

                                                                            
        sl_clear_counts;
        base = sl_rx_n;
        axil_write(REG_DATA,    4'h3, 32'h00000022);
        axil_write(REG_DATA,    4'h3, 32'h00000033);
        axil_write(REG_DATA,    4'h3, 32'h00000244);                   
        axil_write(REG_COMMAND, 4'hF, 32'h00001850);                          
        wait_busy;
        wait_idle;
        chk("three bytes received", 17, sl_rx_n - base, 32'h00000003);
        chk("block byte 0", 18, {24'd0, sl_rx[base+0]}, 32'h00000022);
        chk("block byte 1", 19, {24'd0, sl_rx[base+1]}, 32'h00000033);
        chk("block byte 2", 20, {24'd0, sl_rx[base+2]}, 32'h00000044);
        chk("one start block", 21, sl_start_cnt, 32'h00000001);
        axil_read(REG_STATUS, rd);
        chk("idle after block", 22, rd, 32'h00004900);

                                                                             
        sl_clear_counts;
        axil_write(REG_COMMAND, 4'hF, 32'h00001250);                           
        wait_busy;
        wait_idle;
        axil_read(REG_STATUS, rd);
        chk("read queue not empty", 23, rd, 32'h00000900);
        axil_read(REG_DATA, rd);
        chk("read byte 0xde last", 24, rd, 32'h000003de);
        axil_read(REG_STATUS, rd);
        chk("read queue drained", 25, rd, 32'h00004900);
        axil_read(REG_DATA, rd);
        chk("empty read has no data", 26, rd & 32'h00000100, 32'h00000000);
        chk("address and rw bit read", 27, {24'd0, sl_addr_seen}, 32'h000000A1);
        chk("single read nak", 28, sl_nak_cnt, 32'h00000001);

                                                                           
        sl_clear_counts;
        axil_write(REG_COMMAND, 4'hF, 32'h00000250);                   
        axil_write(REG_COMMAND, 4'hF, 32'h00001250);                
        wait_busy;
        wait_idle;
        axil_read(REG_DATA, rd);
        chk("first of two", 29, rd, 32'h000001ad);
        axil_read(REG_DATA, rd);
        chk("second of two", 30, rd, 32'h000003be);
        chk("one ack in two byte read", 31, sl_ack_cnt, 32'h00000001);
        chk("one nak in two byte read", 32, sl_nak_cnt, 32'h00000001);
        chk("one start two byte read", 33, sl_start_cnt, 32'h00000001);
        chk("one stop two byte read", 34, sl_stop_cnt, 32'h00000001);

                                                                               
        sl_clear_counts;
        axil_write(REG_DATA,    4'h3, 32'h00000011);
        axil_write(REG_COMMAND, 4'hF, 32'h00001452);                            
        wait_busy;
        wait_idle;
        axil_read(REG_STATUS, rd);
        chk("missed ack latched", 35, rd, 32'h00004908);
        axil_write(REG_STATUS, 4'h1, 32'h00000008);
        axil_read(REG_STATUS, rd);
        chk("missed ack cleared", 36, rd, 32'h00004900);
        chk("stop issued despite nak", 37, sl_stop_cnt, 32'h00000001);

        chk("output enable mirrors value", 38, {31'd0, mirror_bad}, 32'h00000000);
        chk("transactions measured", 39,
            (op_count >= 5) ? 32'd1 : op_count, 32'd1);

        repeat (4) @(negedge clk);

        host_stalls;
        chk("host acceptance and hold", 40, host_bad, 0);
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
        #2000000;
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
