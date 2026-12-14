                                                                        
                                                     
                                                
  
                                                               
                                                                      
                                                                     
                                                                   
                                                                   
                                                                     
                                                                 
                                                                   
  
                                                                      
                                                                      
  
                                                                     
               
                                                                     
                                                               
                        
  
                                                                   
                                                                
                                                                
                                                                   
                    
  
                                                                       
                                                                     
                                               
  
                                                                     
                    
                                                                     
                                                                      
                                            
                                                                    
                                                                   
                                
                                                                  
                                                                
                                                                  
                                                                    
                                                                   
                                                                      
                             
                                                         
  
                                                                     
                    
                                                                     
                                                                       
                                                                        
                                                                 
  
                                                                     
                                                               
                                                                     
                                                                     
  
                                                                     
                  
                                                                     
                                                   
  
                                                    
                                                   
                                                                
                                                     
  
                                                                          
                                                                        
                                                                         
                                                                        
                                                                      
                                                                      
                                                                     
                                                                        
                                                                         
                                                                      
                                                                       
                                             
                                                                        

`default_nettype none
`timescale 1ns / 1ps

module smoke_tb;

   localparam integer MEM_WORDS = 2048;                                             
   localparam integer RF_WORDS  = 576;                                         
   localparam integer TIMEOUT   = 300000;                                            

   reg         clk;
   reg         i_rst;
   reg         i_timer_irq;
   wire [31:0] o_ibus_adr;
   wire        o_ibus_cyc;
   reg  [31:0] i_ibus_rdt;
   reg         i_ibus_ack;
   wire [31:0] o_dbus_adr;
   wire [31:0] o_dbus_dat;
   wire [3:0]  o_dbus_sel;
   wire        o_dbus_we;
   wire        o_dbus_cyc;
   reg  [31:0] i_dbus_rdt;
   reg         i_dbus_ack;
   wire [9:0]  o_waddr;
   wire [1:0]  o_wdata;
   wire        o_wen;
   wire [9:0]  o_raddr;
   wire [1:0]  i_rdata;

   serv_synth_wrapper dut (
      .clk         (clk),
      .i_rst       (i_rst),
      .i_timer_irq (i_timer_irq),
      .o_ibus_adr  (o_ibus_adr),
      .o_ibus_cyc  (o_ibus_cyc),
      .i_ibus_rdt  (i_ibus_rdt),
      .i_ibus_ack  (i_ibus_ack),
      .o_dbus_adr  (o_dbus_adr),
      .o_dbus_dat  (o_dbus_dat),
      .o_dbus_sel  (o_dbus_sel),
      .o_dbus_we   (o_dbus_we),
      .o_dbus_cyc  (o_dbus_cyc),
      .i_dbus_rdt  (i_dbus_rdt),
      .i_dbus_ack  (i_dbus_ack),
      .o_waddr     (o_waddr),
      .o_wdata     (o_wdata),
      .o_wen       (o_wen),
      .o_raddr     (o_raddr),
      .i_rdata     (i_rdata));

   initial clk = 1'b0;
   always #5 clk = ~clk;

                                                                       
                                                  
     
                                                                    
                                                                        
                                                                   
                                                                    
                                                                 
     
                     
                                                                     
                                                                          
                                                               
                                                                       
   reg [31:0] mem [0:MEM_WORDS-1];
   reg        arm_hit;
   reg        frozen;

   wire        ibus_go = o_ibus_cyc & ~i_ibus_ack;
   wire [10:0] iwidx   = o_ibus_adr[12:2];

   always @(posedge clk) begin
      i_ibus_ack <= 1'b0;
      if (ibus_go === 1'b1) begin
         i_ibus_rdt <= mem[iwidx];
         i_ibus_ack <= 1'b1;
      end
   end

   wire        dbus_go  = o_dbus_cyc & ~i_dbus_ack;
   wire [10:0] dwidx    = o_dbus_adr[12:2];
   wire        adr_halt = (o_dbus_adr[31:28] == 4'h9);
   wire        adr_arm  = (o_dbus_adr[31:28] == 4'h8);

   reg [31:0] pending_ibus_adr;
   reg [31:0] pending_dbus_adr, pending_dbus_dat;
   reg [3:0] pending_dbus_sel;
   reg pending_dbus_we;
   reg ibus_protocol_bad, dbus_protocol_bad;

   always @(posedge clk) begin
      if (i_rst) begin
         ibus_protocol_bad <= 1'b0;
         dbus_protocol_bad <= 1'b0;
      end else begin
         if (ibus_go === 1'b1) pending_ibus_adr <= o_ibus_adr;
         if (i_ibus_ack === 1'b1 &&
             (o_ibus_cyc !== 1'b1 || o_ibus_adr !== pending_ibus_adr))
            ibus_protocol_bad <= 1'b1;
         if (i_dbus_ack === 1'b1 &&
             (o_dbus_cyc !== 1'b1 ||
              {o_dbus_adr, o_dbus_dat, o_dbus_sel, o_dbus_we} !==
              {pending_dbus_adr, pending_dbus_dat, pending_dbus_sel, pending_dbus_we}))
            dbus_protocol_bad <= 1'b1;
      end
   end

   always @(posedge clk) begin
      i_dbus_ack <= 1'b0;
      if (dbus_go === 1'b1) begin
         i_dbus_ack <= 1'b1;
         pending_dbus_adr <= o_dbus_adr;
         pending_dbus_dat <= o_dbus_dat;
         pending_dbus_sel <= o_dbus_sel;
         pending_dbus_we <= o_dbus_we;
         i_dbus_rdt <= (adr_arm || adr_halt) ? 32'h0 : mem[dwidx];
      end
      if (!i_rst && i_dbus_ack === 1'b1 && pending_dbus_we === 1'b1 && !frozen) begin
         if (pending_dbus_adr[31:28] == 4'h8) arm_hit <= 1'b1;
         else if (pending_dbus_adr[31:28] != 4'h9) begin
            if (pending_dbus_sel[0]) mem[pending_dbus_adr[12:2]][ 7: 0] <= pending_dbus_dat[ 7: 0];
            if (pending_dbus_sel[1]) mem[pending_dbus_adr[12:2]][15: 8] <= pending_dbus_dat[15: 8];
            if (pending_dbus_sel[2]) mem[pending_dbus_adr[12:2]][23:16] <= pending_dbus_dat[23:16];
            if (pending_dbus_sel[3]) mem[pending_dbus_adr[12:2]][31:24] <= pending_dbus_dat[31:24];
         end
      end
   end

   always @(posedge clk) i_timer_irq <= arm_hit;

                                                                       
                                    
     
                                                               
                                                                     
                                                                        
                                                                         
                                                                   
                                                                      
                                                               
                                                                       
   reg [1:0] rf_mem [0:RF_WORDS-1];
   reg [1:0] rf_rdt;
   reg       rf_zero;

   always @(posedge clk) begin
      if ((o_wen === 1'b1) && !frozen) rf_mem[o_waddr] <= o_wdata;
      rf_rdt  <= rf_mem[o_raddr];
      rf_zero <= ~(|o_raddr[9:4]);
   end

   assign i_rdata = rf_rdt & ~{rf_zero, rf_zero};

   function [31:0] rf_get;
      input [5:0] r;
      integer j;
      begin
         rf_get = 32'h0;
         for (j = 0; j < 16; j = j + 1)
           rf_get[2*j +: 2] = rf_mem[r*16 + j];
      end
   endfunction

                                                                       
              
                                                                       
   integer pass_count;
   integer total_count;
   integer errors;
   integer op_count;
   integer total_op_cycles;
   integer cyc;
   integer ops;
   integer prog_id;
   reg     counting;
   reg     halted;

   wire halt_ack = o_dbus_cyc & i_dbus_ack & o_dbus_we & adr_halt;

   always @(posedge clk) begin
      if (counting === 1'b1) begin
         cyc <= cyc + 1;
         if ((o_ibus_cyc === 1'b1) && (i_ibus_ack === 1'b1)) ops <= ops + 1;
         if (halt_ack === 1'b1) begin
            counting <= 1'b0;
            frozen   <= 1'b1;
            halted   <= 1'b1;
         end
      end
   end

   always @(posedge clk)
     if ((counting === 1'b1) && (cyc > TIMEOUT)) begin
        $display("FATAL: program %0d did not halt within %0d cycles", prog_id, TIMEOUT);
        emit_metrics;
        $finish;
     end

                                                                       
                   
                                                                       
   task chk;
      input            cond;
      input [8*56-1:0] nm;
      begin
         total_count = total_count + 1;
         if (cond === 1'b1) pass_count = pass_count + 1;
         else begin
            errors = errors + 1;
            $display("FAIL: %0s", nm);
         end
      end
   endtask

   task chk_reg;
      input [5:0]      idx;
      input [31:0]     expv;
      input [8*56-1:0] nm;
      reg   [31:0]     got;
      begin
         got = rf_get(idx);
         chk(got === expv, nm);
         if (got !== expv) $display("      register %0d = %h, expected %h", idx, got, expv);
      end
   endtask

   task chk_mem;
      input integer    wi;
      input [31:0]     expv;
      input [8*56-1:0] nm;
      begin
         chk(mem[wi] === expv, nm);
         if (mem[wi] !== expv) $display("      memory word %0d = %h, expected %h", wi, mem[wi], expv);
      end
   endtask

   task chk_int;
      input integer    got;
      input integer    expv;
      input [8*56-1:0] nm;
      begin
         chk(got === expv, nm);
         if (got !== expv) $display("      %0s: got %0d, expected %0d", nm, got, expv);
      end
   endtask

   task emit_metrics;
      begin
         $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
         $display("IC_ATLAS_METRIC=total_count=%0d", total_count);
         $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
         $display("IC_ATLAS_METRIC=op_count=%0d", op_count > 0 ? op_count : 1);
         if (pass_count == total_count) $display("PASS %0d/%0d checks", pass_count, total_count);
         else                           $display("FAIL %0d/%0d checks", pass_count, total_count);
      end
   endtask

   task zero_env;
      integer i;
      begin
         for (i = 0; i < MEM_WORDS; i = i + 1) mem[i] = 32'h0;
         for (i = 0; i < RF_WORDS;  i = i + 1) rf_mem[i] = 2'b00;
      end
   endtask

                                                                       
                                                                        
                                                          
                                                                       
   task run_prog;
      input integer id;
      input         count_me;
      begin
         prog_id     = id;
         arm_hit     = 1'b0;
         frozen      = 1'b0;
         halted      = 1'b0;
         cyc         = 0;
         ops         = 0;
         @(negedge clk);
         i_rst = 1'b1;
                                                                            
                                                                            
                                                   
         @(negedge clk);
         @(negedge clk);
         chk((o_ibus_cyc === 1'b0) && (o_dbus_cyc === 1'b0), "buses idle while i_rst is asserted");
         @(negedge clk);
         chk((o_ibus_cyc === 1'b0) && (o_dbus_cyc === 1'b0), "buses still idle in the last reset cycle");
         @(negedge clk);
         i_rst    = 1'b0;
         counting = 1'b1;
         @(posedge halted);
         @(negedge clk);
         chk(ibus_protocol_bad === 1'b0, "instruction request held through ACK");
         chk(dbus_protocol_bad === 1'b0, "data request held through ACK");
         if (count_me === 1'b1) begin
            total_op_cycles = total_op_cycles + cyc;
            op_count        = op_count + ops;
         end
         $display("program %0d: %0d cycles, %0d instructions", id, cyc, ops);
         @(negedge clk);
         i_rst = 1'b1;
         repeat (2) @(negedge clk);
      end
   endtask

   task load_alu;
      begin
         zero_env;
         mem[   0] = 32'h0f0f10b7;
         mem[   1] = 32'hf0f08093;
         mem[   2] = 32'h00ff0137;
         mem[   3] = 32'h0ff10113;
         mem[   4] = 32'h002081b3;
         mem[   5] = 32'h40208233;
         mem[   6] = 32'h0020f2b3;
         mem[   7] = 32'h0020e333;
         mem[   8] = 32'h0020c3b3;
         mem[   9] = 32'h00209433;
         mem[  10] = 32'h01008493;
         mem[  11] = 32'h0ff0f513;
         mem[  12] = 32'h70016593;
         mem[  13] = 32'hfff14613;
         mem[  14] = 32'h00062693;
         mem[  15] = 32'h00063713;
         mem[  16] = 32'h001127b3;
         mem[  17] = 32'h0020b833;
         mem[  18] = 32'h000108b7;
         mem[  19] = 32'h00000917;
         mem[  20] = 32'h0040d993;
         mem[  21] = 32'h40465a13;
         mem[  22] = 32'h00811a93;
         mem[  23] = 32'h40302023;
         mem[  24] = 32'h40702223;
         mem[  25] = 32'h41402423;
         mem[  26] = 32'h90000fb7;
         mem[  27] = 32'h000f8f93;
         mem[  28] = 32'h000fa023;
      end
   endtask

   task load_flow;
      begin
         zero_env;
         mem[   0] = 32'h00700093;
         mem[   1] = 32'h00700113;
         mem[   2] = 32'h000001b7;
         mem[   3] = 32'hfff18193;
         mem[   4] = 32'h00208663;
         mem[   5] = 32'h00001237;
         mem[   6] = 32'hbad20213;
         mem[   7] = 32'h00120213;
         mem[   8] = 32'h0011c663;
         mem[   9] = 32'h000012b7;
         mem[  10] = 32'hbad28293;
         mem[  11] = 32'h00228293;
         mem[  12] = 32'h0011e663;
         mem[  13] = 32'h00330313;
         mem[  14] = 32'h00c0006f;
         mem[  15] = 32'h00001337;
         mem[  16] = 32'hbad30313;
         mem[  17] = 32'h020003ef;
         mem[  18] = 32'h00440413;
         mem[  19] = 32'h00000493;
         mem[  20] = 32'h00600513;
         mem[  21] = 32'h00548493;
         mem[  22] = 32'hfff50513;
         mem[  23] = 32'hfe051ce3;
         mem[  24] = 32'h00c0006f;
         mem[  25] = 32'h00558593;
         mem[  26] = 32'h00038067;
         mem[  27] = 32'h40902023;
         mem[  28] = 32'h40702223;
         mem[  29] = 32'h90000fb7;
         mem[  30] = 32'h000f8f93;
         mem[  31] = 32'h000fa023;
      end
   endtask

   task load_ldst;
      begin
         zero_env;
         mem[   0] = 32'h48000093;
         mem[   1] = 32'h0a0b1137;
         mem[   2] = 32'hc0d10113;
         mem[   3] = 32'h0020a023;
         mem[   4] = 32'h0000a183;
         mem[   5] = 32'h00008203;
         mem[   6] = 32'h00308283;
         mem[   7] = 32'h0020c303;
         mem[   8] = 32'h00009383;
         mem[   9] = 32'h0020d403;
         mem[  10] = 32'h0ff00493;
         mem[  11] = 32'h00908223;
         mem[  12] = 32'h00408503;
         mem[  13] = 32'h0040c583;
         mem[  14] = 32'h0000c637;
         mem[  15] = 32'heef60613;
         mem[  16] = 32'h00c09323;
         mem[  17] = 32'h00609683;
         mem[  18] = 32'h0060d703;
         mem[  19] = 32'h0030a423;
         mem[  20] = 32'h0080a783;
         mem[  21] = 32'h00378833;
         mem[  22] = 32'h0100a623;
         mem[  23] = 32'h00c0a883;
         mem[  24] = 32'h90000fb7;
         mem[  25] = 32'h000f8f93;
         mem[  26] = 32'h000fa023;
      end
   endtask

   task check_alu;
      begin
         chk_reg(6'd0 , 32'h00000000, "alu x00");
         chk_reg(6'd1 , 32'h0f0f0f0f, "alu x01");
         chk_reg(6'd2 , 32'h00ff00ff, "alu x02");
         chk_reg(6'd3 , 32'h100e100e, "alu x03");
         chk_reg(6'd4 , 32'h0e100e10, "alu x04");
         chk_reg(6'd5 , 32'h000f000f, "alu x05");
         chk_reg(6'd6 , 32'h0fff0fff, "alu x06");
         chk_reg(6'd7 , 32'h0ff00ff0, "alu x07");
         chk_reg(6'd8 , 32'h80000000, "alu x08");
         chk_reg(6'd9 , 32'h0f0f0f1f, "alu x09");
         chk_reg(6'd10, 32'h0000000f, "alu x10");
         chk_reg(6'd11, 32'h00ff07ff, "alu x11");
         chk_reg(6'd12, 32'hff00ff00, "alu x12");
         chk_reg(6'd13, 32'h00000001, "alu x13");
         chk_reg(6'd14, 32'h00000000, "alu x14");
         chk_reg(6'd15, 32'h00000001, "alu x15");
         chk_reg(6'd16, 32'h00000000, "alu x16");
         chk_reg(6'd17, 32'h00010000, "alu x17");
         chk_reg(6'd18, 32'h0000004c, "alu x18");
         chk_reg(6'd19, 32'h00f0f0f0, "alu x19");
         chk_reg(6'd20, 32'hfff00ff0, "alu x20");
         chk_reg(6'd21, 32'hff00ff00, "alu x21");
         chk_reg(6'd22, 32'h00000000, "alu x22");
         chk_reg(6'd23, 32'h00000000, "alu x23");
         chk_reg(6'd24, 32'h00000000, "alu x24");
         chk_reg(6'd25, 32'h00000000, "alu x25");
         chk_reg(6'd26, 32'h00000000, "alu x26");
         chk_reg(6'd27, 32'h00000000, "alu x27");
         chk_reg(6'd28, 32'h00000000, "alu x28");
         chk_reg(6'd29, 32'h00000000, "alu x29");
         chk_reg(6'd30, 32'h00000000, "alu x30");
         chk_reg(6'd31, 32'h90000000, "alu x31");
         chk_reg(6'd32, 32'h00000000, "alu mscratch");
         chk_reg(6'd33, 32'h00000000, "alu mtvec");
         chk_reg(6'd34, 32'h00000000, "alu mepc");
         chk_reg(6'd35, 32'h00000000, "alu mtval");
         chk_mem( 256, 32'h100e100e, "alu mem 0x400");
         chk_mem( 257, 32'h0ff00ff0, "alu mem 0x404");
         chk_mem( 258, 32'hfff00ff0, "alu mem 0x408");
         chk_mem( 259, 32'h00000000, "alu mem 0x40c");
         chk_mem( 260, 32'h00000000, "alu mem 0x410");
         chk_mem( 261, 32'h00000000, "alu mem 0x414");
         chk_mem( 262, 32'h00000000, "alu mem 0x418");
         chk_mem( 263, 32'h00000000, "alu mem 0x41c");
         chk_mem( 264, 32'h00000000, "alu mem 0x420");
         chk_mem( 265, 32'h00000000, "alu mem 0x424");
         chk_mem( 266, 32'h00000000, "alu mem 0x428");
         chk_mem( 267, 32'h00000000, "alu mem 0x42c");
         chk_mem( 268, 32'h00000000, "alu mem 0x430");
         chk_mem( 269, 32'h00000000, "alu mem 0x434");
         chk_mem( 270, 32'h00000000, "alu mem 0x438");
         chk_mem( 271, 32'h00000000, "alu mem 0x43c");
         chk_mem( 272, 32'h00000000, "alu mem 0x440");
         chk_mem( 273, 32'h00000000, "alu mem 0x444");
         chk_mem( 274, 32'h00000000, "alu mem 0x448");
         chk_mem( 275, 32'h00000000, "alu mem 0x44c");
         chk_mem( 276, 32'h00000000, "alu mem 0x450");
         chk_mem( 277, 32'h00000000, "alu mem 0x454");
         chk_mem( 278, 32'h00000000, "alu mem 0x458");
         chk_mem( 279, 32'h00000000, "alu mem 0x45c");
         chk_mem( 280, 32'h00000000, "alu mem 0x460");
         chk_mem( 281, 32'h00000000, "alu mem 0x464");
         chk_mem( 282, 32'h00000000, "alu mem 0x468");
         chk_mem( 283, 32'h00000000, "alu mem 0x46c");
         chk_mem( 284, 32'h00000000, "alu mem 0x470");
         chk_mem( 285, 32'h00000000, "alu mem 0x474");
         chk_mem( 286, 32'h00000000, "alu mem 0x478");
         chk_mem( 287, 32'h00000000, "alu mem 0x47c");
         chk_mem( 288, 32'h00000000, "alu mem 0x480");
         chk_mem( 289, 32'h00000000, "alu mem 0x484");
         chk_mem( 290, 32'h00000000, "alu mem 0x488");
         chk_mem( 291, 32'h00000000, "alu mem 0x48c");
         chk_mem( 292, 32'h00000000, "alu mem 0x490");
         chk_mem( 293, 32'h00000000, "alu mem 0x494");
         chk_mem( 294, 32'h00000000, "alu mem 0x498");
         chk_mem( 295, 32'h00000000, "alu mem 0x49c");
         chk_mem( 296, 32'h00000000, "alu mem 0x4a0");
         chk_mem( 297, 32'h00000000, "alu mem 0x4a4");
         chk_mem( 298, 32'h00000000, "alu mem 0x4a8");
         chk_mem( 299, 32'h00000000, "alu mem 0x4ac");
         chk_mem( 300, 32'h00000000, "alu mem 0x4b0");
         chk_mem( 301, 32'h00000000, "alu mem 0x4b4");
         chk_mem( 302, 32'h00000000, "alu mem 0x4b8");
         chk_mem( 303, 32'h00000000, "alu mem 0x4bc");
         chk_mem( 304, 32'h00000000, "alu mem 0x4c0");
         chk_mem( 305, 32'h00000000, "alu mem 0x4c4");
         chk_mem( 306, 32'h00000000, "alu mem 0x4c8");
         chk_mem( 307, 32'h00000000, "alu mem 0x4cc");
         chk_mem( 308, 32'h00000000, "alu mem 0x4d0");
         chk_mem( 309, 32'h00000000, "alu mem 0x4d4");
         chk_mem( 310, 32'h00000000, "alu mem 0x4d8");
         chk_mem( 311, 32'h00000000, "alu mem 0x4dc");
         chk_mem( 312, 32'h00000000, "alu mem 0x4e0");
         chk_mem( 313, 32'h00000000, "alu mem 0x4e4");
         chk_mem( 314, 32'h00000000, "alu mem 0x4e8");
         chk_mem( 315, 32'h00000000, "alu mem 0x4ec");
         chk_mem( 316, 32'h00000000, "alu mem 0x4f0");
         chk_mem( 317, 32'h00000000, "alu mem 0x4f4");
         chk_mem( 318, 32'h00000000, "alu mem 0x4f8");
         chk_mem( 319, 32'h00000000, "alu mem 0x4fc");
         chk_mem( 320, 32'h00000000, "alu mem 0x500");
         chk_mem( 321, 32'h00000000, "alu mem 0x504");
         chk_mem( 322, 32'h00000000, "alu mem 0x508");
         chk_mem( 323, 32'h00000000, "alu mem 0x50c");
         chk_mem( 324, 32'h00000000, "alu mem 0x510");
         chk_mem( 325, 32'h00000000, "alu mem 0x514");
         chk_mem( 326, 32'h00000000, "alu mem 0x518");
         chk_mem( 327, 32'h00000000, "alu mem 0x51c");
         chk_mem( 328, 32'h00000000, "alu mem 0x520");
         chk_mem( 329, 32'h00000000, "alu mem 0x524");
         chk_mem( 330, 32'h00000000, "alu mem 0x528");
         chk_mem( 331, 32'h00000000, "alu mem 0x52c");
         chk_mem( 332, 32'h00000000, "alu mem 0x530");
         chk_mem( 333, 32'h00000000, "alu mem 0x534");
         chk_mem( 334, 32'h00000000, "alu mem 0x538");
         chk_mem( 335, 32'h00000000, "alu mem 0x53c");
         chk_int(ops, 29, "alu retired instruction count");
      end
   endtask

   task check_flow;
      begin
         chk_reg(6'd0 , 32'h00000000, "flow x00");
         chk_reg(6'd1 , 32'h00000007, "flow x01");
         chk_reg(6'd2 , 32'h00000007, "flow x02");
         chk_reg(6'd3 , 32'hffffffff, "flow x03");
         chk_reg(6'd4 , 32'h00000001, "flow x04");
         chk_reg(6'd5 , 32'h00000002, "flow x05");
         chk_reg(6'd6 , 32'h00000003, "flow x06");
         chk_reg(6'd7 , 32'h00000048, "flow x07");
         chk_reg(6'd8 , 32'h00000004, "flow x08");
         chk_reg(6'd9 , 32'h0000001e, "flow x09");
         chk_reg(6'd10, 32'h00000000, "flow x10");
         chk_reg(6'd11, 32'h00000005, "flow x11");
         chk_reg(6'd12, 32'h00000000, "flow x12");
         chk_reg(6'd13, 32'h00000000, "flow x13");
         chk_reg(6'd14, 32'h00000000, "flow x14");
         chk_reg(6'd15, 32'h00000000, "flow x15");
         chk_reg(6'd16, 32'h00000000, "flow x16");
         chk_reg(6'd17, 32'h00000000, "flow x17");
         chk_reg(6'd18, 32'h00000000, "flow x18");
         chk_reg(6'd19, 32'h00000000, "flow x19");
         chk_reg(6'd20, 32'h00000000, "flow x20");
         chk_reg(6'd21, 32'h00000000, "flow x21");
         chk_reg(6'd22, 32'h00000000, "flow x22");
         chk_reg(6'd23, 32'h00000000, "flow x23");
         chk_reg(6'd24, 32'h00000000, "flow x24");
         chk_reg(6'd25, 32'h00000000, "flow x25");
         chk_reg(6'd26, 32'h00000000, "flow x26");
         chk_reg(6'd27, 32'h00000000, "flow x27");
         chk_reg(6'd28, 32'h00000000, "flow x28");
         chk_reg(6'd29, 32'h00000000, "flow x29");
         chk_reg(6'd30, 32'h00000000, "flow x30");
         chk_reg(6'd31, 32'h90000000, "flow x31");
         chk_reg(6'd32, 32'h00000000, "flow mscratch");
         chk_reg(6'd33, 32'h00000000, "flow mtvec");
         chk_reg(6'd34, 32'h00000000, "flow mepc");
         chk_reg(6'd35, 32'h00000000, "flow mtval");
         chk_mem( 256, 32'h0000001e, "flow mem 0x400");
         chk_mem( 257, 32'h00000048, "flow mem 0x404");
         chk_mem( 258, 32'h00000000, "flow mem 0x408");
         chk_mem( 259, 32'h00000000, "flow mem 0x40c");
         chk_mem( 260, 32'h00000000, "flow mem 0x410");
         chk_mem( 261, 32'h00000000, "flow mem 0x414");
         chk_mem( 262, 32'h00000000, "flow mem 0x418");
         chk_mem( 263, 32'h00000000, "flow mem 0x41c");
         chk_mem( 264, 32'h00000000, "flow mem 0x420");
         chk_mem( 265, 32'h00000000, "flow mem 0x424");
         chk_mem( 266, 32'h00000000, "flow mem 0x428");
         chk_mem( 267, 32'h00000000, "flow mem 0x42c");
         chk_mem( 268, 32'h00000000, "flow mem 0x430");
         chk_mem( 269, 32'h00000000, "flow mem 0x434");
         chk_mem( 270, 32'h00000000, "flow mem 0x438");
         chk_mem( 271, 32'h00000000, "flow mem 0x43c");
         chk_mem( 272, 32'h00000000, "flow mem 0x440");
         chk_mem( 273, 32'h00000000, "flow mem 0x444");
         chk_mem( 274, 32'h00000000, "flow mem 0x448");
         chk_mem( 275, 32'h00000000, "flow mem 0x44c");
         chk_mem( 276, 32'h00000000, "flow mem 0x450");
         chk_mem( 277, 32'h00000000, "flow mem 0x454");
         chk_mem( 278, 32'h00000000, "flow mem 0x458");
         chk_mem( 279, 32'h00000000, "flow mem 0x45c");
         chk_mem( 280, 32'h00000000, "flow mem 0x460");
         chk_mem( 281, 32'h00000000, "flow mem 0x464");
         chk_mem( 282, 32'h00000000, "flow mem 0x468");
         chk_mem( 283, 32'h00000000, "flow mem 0x46c");
         chk_mem( 284, 32'h00000000, "flow mem 0x470");
         chk_mem( 285, 32'h00000000, "flow mem 0x474");
         chk_mem( 286, 32'h00000000, "flow mem 0x478");
         chk_mem( 287, 32'h00000000, "flow mem 0x47c");
         chk_mem( 288, 32'h00000000, "flow mem 0x480");
         chk_mem( 289, 32'h00000000, "flow mem 0x484");
         chk_mem( 290, 32'h00000000, "flow mem 0x488");
         chk_mem( 291, 32'h00000000, "flow mem 0x48c");
         chk_mem( 292, 32'h00000000, "flow mem 0x490");
         chk_mem( 293, 32'h00000000, "flow mem 0x494");
         chk_mem( 294, 32'h00000000, "flow mem 0x498");
         chk_mem( 295, 32'h00000000, "flow mem 0x49c");
         chk_mem( 296, 32'h00000000, "flow mem 0x4a0");
         chk_mem( 297, 32'h00000000, "flow mem 0x4a4");
         chk_mem( 298, 32'h00000000, "flow mem 0x4a8");
         chk_mem( 299, 32'h00000000, "flow mem 0x4ac");
         chk_mem( 300, 32'h00000000, "flow mem 0x4b0");
         chk_mem( 301, 32'h00000000, "flow mem 0x4b4");
         chk_mem( 302, 32'h00000000, "flow mem 0x4b8");
         chk_mem( 303, 32'h00000000, "flow mem 0x4bc");
         chk_mem( 304, 32'h00000000, "flow mem 0x4c0");
         chk_mem( 305, 32'h00000000, "flow mem 0x4c4");
         chk_mem( 306, 32'h00000000, "flow mem 0x4c8");
         chk_mem( 307, 32'h00000000, "flow mem 0x4cc");
         chk_mem( 308, 32'h00000000, "flow mem 0x4d0");
         chk_mem( 309, 32'h00000000, "flow mem 0x4d4");
         chk_mem( 310, 32'h00000000, "flow mem 0x4d8");
         chk_mem( 311, 32'h00000000, "flow mem 0x4dc");
         chk_mem( 312, 32'h00000000, "flow mem 0x4e0");
         chk_mem( 313, 32'h00000000, "flow mem 0x4e4");
         chk_mem( 314, 32'h00000000, "flow mem 0x4e8");
         chk_mem( 315, 32'h00000000, "flow mem 0x4ec");
         chk_mem( 316, 32'h00000000, "flow mem 0x4f0");
         chk_mem( 317, 32'h00000000, "flow mem 0x4f4");
         chk_mem( 318, 32'h00000000, "flow mem 0x4f8");
         chk_mem( 319, 32'h00000000, "flow mem 0x4fc");
         chk_mem( 320, 32'h00000000, "flow mem 0x500");
         chk_mem( 321, 32'h00000000, "flow mem 0x504");
         chk_mem( 322, 32'h00000000, "flow mem 0x508");
         chk_mem( 323, 32'h00000000, "flow mem 0x50c");
         chk_mem( 324, 32'h00000000, "flow mem 0x510");
         chk_mem( 325, 32'h00000000, "flow mem 0x514");
         chk_mem( 326, 32'h00000000, "flow mem 0x518");
         chk_mem( 327, 32'h00000000, "flow mem 0x51c");
         chk_mem( 328, 32'h00000000, "flow mem 0x520");
         chk_mem( 329, 32'h00000000, "flow mem 0x524");
         chk_mem( 330, 32'h00000000, "flow mem 0x528");
         chk_mem( 331, 32'h00000000, "flow mem 0x52c");
         chk_mem( 332, 32'h00000000, "flow mem 0x530");
         chk_mem( 333, 32'h00000000, "flow mem 0x534");
         chk_mem( 334, 32'h00000000, "flow mem 0x538");
         chk_mem( 335, 32'h00000000, "flow mem 0x53c");
         chk_int(ops, 41, "flow retired instruction count");
      end
   endtask

   task check_ldst;
      begin
         chk_reg(6'd0 , 32'h00000000, "ldst x00");
         chk_reg(6'd1 , 32'h00000480, "ldst x01");
         chk_reg(6'd2 , 32'h0a0b0c0d, "ldst x02");
         chk_reg(6'd3 , 32'h0a0b0c0d, "ldst x03");
         chk_reg(6'd4 , 32'h0000000d, "ldst x04");
         chk_reg(6'd5 , 32'h0000000a, "ldst x05");
         chk_reg(6'd6 , 32'h0000000b, "ldst x06");
         chk_reg(6'd7 , 32'h00000c0d, "ldst x07");
         chk_reg(6'd8 , 32'h00000a0b, "ldst x08");
         chk_reg(6'd9 , 32'h000000ff, "ldst x09");
         chk_reg(6'd10, 32'hffffffff, "ldst x10");
         chk_reg(6'd11, 32'h000000ff, "ldst x11");
         chk_reg(6'd12, 32'h0000beef, "ldst x12");
         chk_reg(6'd13, 32'hffffbeef, "ldst x13");
         chk_reg(6'd14, 32'h0000beef, "ldst x14");
         chk_reg(6'd15, 32'h0a0b0c0d, "ldst x15");
         chk_reg(6'd16, 32'h1416181a, "ldst x16");
         chk_reg(6'd17, 32'h1416181a, "ldst x17");
         chk_reg(6'd18, 32'h00000000, "ldst x18");
         chk_reg(6'd19, 32'h00000000, "ldst x19");
         chk_reg(6'd20, 32'h00000000, "ldst x20");
         chk_reg(6'd21, 32'h00000000, "ldst x21");
         chk_reg(6'd22, 32'h00000000, "ldst x22");
         chk_reg(6'd23, 32'h00000000, "ldst x23");
         chk_reg(6'd24, 32'h00000000, "ldst x24");
         chk_reg(6'd25, 32'h00000000, "ldst x25");
         chk_reg(6'd26, 32'h00000000, "ldst x26");
         chk_reg(6'd27, 32'h00000000, "ldst x27");
         chk_reg(6'd28, 32'h00000000, "ldst x28");
         chk_reg(6'd29, 32'h00000000, "ldst x29");
         chk_reg(6'd30, 32'h00000000, "ldst x30");
         chk_reg(6'd31, 32'h90000000, "ldst x31");
         chk_reg(6'd32, 32'h00000000, "ldst mscratch");
         chk_reg(6'd33, 32'h00000000, "ldst mtvec");
         chk_reg(6'd34, 32'h00000000, "ldst mepc");
         chk_reg(6'd35, 32'h00000000, "ldst mtval");
         chk_mem( 256, 32'h00000000, "ldst mem 0x400");
         chk_mem( 257, 32'h00000000, "ldst mem 0x404");
         chk_mem( 258, 32'h00000000, "ldst mem 0x408");
         chk_mem( 259, 32'h00000000, "ldst mem 0x40c");
         chk_mem( 260, 32'h00000000, "ldst mem 0x410");
         chk_mem( 261, 32'h00000000, "ldst mem 0x414");
         chk_mem( 262, 32'h00000000, "ldst mem 0x418");
         chk_mem( 263, 32'h00000000, "ldst mem 0x41c");
         chk_mem( 264, 32'h00000000, "ldst mem 0x420");
         chk_mem( 265, 32'h00000000, "ldst mem 0x424");
         chk_mem( 266, 32'h00000000, "ldst mem 0x428");
         chk_mem( 267, 32'h00000000, "ldst mem 0x42c");
         chk_mem( 268, 32'h00000000, "ldst mem 0x430");
         chk_mem( 269, 32'h00000000, "ldst mem 0x434");
         chk_mem( 270, 32'h00000000, "ldst mem 0x438");
         chk_mem( 271, 32'h00000000, "ldst mem 0x43c");
         chk_mem( 272, 32'h00000000, "ldst mem 0x440");
         chk_mem( 273, 32'h00000000, "ldst mem 0x444");
         chk_mem( 274, 32'h00000000, "ldst mem 0x448");
         chk_mem( 275, 32'h00000000, "ldst mem 0x44c");
         chk_mem( 276, 32'h00000000, "ldst mem 0x450");
         chk_mem( 277, 32'h00000000, "ldst mem 0x454");
         chk_mem( 278, 32'h00000000, "ldst mem 0x458");
         chk_mem( 279, 32'h00000000, "ldst mem 0x45c");
         chk_mem( 280, 32'h00000000, "ldst mem 0x460");
         chk_mem( 281, 32'h00000000, "ldst mem 0x464");
         chk_mem( 282, 32'h00000000, "ldst mem 0x468");
         chk_mem( 283, 32'h00000000, "ldst mem 0x46c");
         chk_mem( 284, 32'h00000000, "ldst mem 0x470");
         chk_mem( 285, 32'h00000000, "ldst mem 0x474");
         chk_mem( 286, 32'h00000000, "ldst mem 0x478");
         chk_mem( 287, 32'h00000000, "ldst mem 0x47c");
         chk_mem( 288, 32'h0a0b0c0d, "ldst mem 0x480");
         chk_mem( 289, 32'hbeef00ff, "ldst mem 0x484");
         chk_mem( 290, 32'h0a0b0c0d, "ldst mem 0x488");
         chk_mem( 291, 32'h1416181a, "ldst mem 0x48c");
         chk_mem( 292, 32'h00000000, "ldst mem 0x490");
         chk_mem( 293, 32'h00000000, "ldst mem 0x494");
         chk_mem( 294, 32'h00000000, "ldst mem 0x498");
         chk_mem( 295, 32'h00000000, "ldst mem 0x49c");
         chk_mem( 296, 32'h00000000, "ldst mem 0x4a0");
         chk_mem( 297, 32'h00000000, "ldst mem 0x4a4");
         chk_mem( 298, 32'h00000000, "ldst mem 0x4a8");
         chk_mem( 299, 32'h00000000, "ldst mem 0x4ac");
         chk_mem( 300, 32'h00000000, "ldst mem 0x4b0");
         chk_mem( 301, 32'h00000000, "ldst mem 0x4b4");
         chk_mem( 302, 32'h00000000, "ldst mem 0x4b8");
         chk_mem( 303, 32'h00000000, "ldst mem 0x4bc");
         chk_mem( 304, 32'h00000000, "ldst mem 0x4c0");
         chk_mem( 305, 32'h00000000, "ldst mem 0x4c4");
         chk_mem( 306, 32'h00000000, "ldst mem 0x4c8");
         chk_mem( 307, 32'h00000000, "ldst mem 0x4cc");
         chk_mem( 308, 32'h00000000, "ldst mem 0x4d0");
         chk_mem( 309, 32'h00000000, "ldst mem 0x4d4");
         chk_mem( 310, 32'h00000000, "ldst mem 0x4d8");
         chk_mem( 311, 32'h00000000, "ldst mem 0x4dc");
         chk_mem( 312, 32'h00000000, "ldst mem 0x4e0");
         chk_mem( 313, 32'h00000000, "ldst mem 0x4e4");
         chk_mem( 314, 32'h00000000, "ldst mem 0x4e8");
         chk_mem( 315, 32'h00000000, "ldst mem 0x4ec");
         chk_mem( 316, 32'h00000000, "ldst mem 0x4f0");
         chk_mem( 317, 32'h00000000, "ldst mem 0x4f4");
         chk_mem( 318, 32'h00000000, "ldst mem 0x4f8");
         chk_mem( 319, 32'h00000000, "ldst mem 0x4fc");
         chk_mem( 320, 32'h00000000, "ldst mem 0x500");
         chk_mem( 321, 32'h00000000, "ldst mem 0x504");
         chk_mem( 322, 32'h00000000, "ldst mem 0x508");
         chk_mem( 323, 32'h00000000, "ldst mem 0x50c");
         chk_mem( 324, 32'h00000000, "ldst mem 0x510");
         chk_mem( 325, 32'h00000000, "ldst mem 0x514");
         chk_mem( 326, 32'h00000000, "ldst mem 0x518");
         chk_mem( 327, 32'h00000000, "ldst mem 0x51c");
         chk_mem( 328, 32'h00000000, "ldst mem 0x520");
         chk_mem( 329, 32'h00000000, "ldst mem 0x524");
         chk_mem( 330, 32'h00000000, "ldst mem 0x528");
         chk_mem( 331, 32'h00000000, "ldst mem 0x52c");
         chk_mem( 332, 32'h00000000, "ldst mem 0x530");
         chk_mem( 333, 32'h00000000, "ldst mem 0x534");
         chk_mem( 334, 32'h00000000, "ldst mem 0x538");
         chk_mem( 335, 32'h00000000, "ldst mem 0x53c");
         chk_int(ops, 27, "ldst retired instruction count");
      end
   endtask

   initial begin
      pass_count      = 0;
      total_count     = 0;
      errors          = 0;
      op_count        = 0;
      total_op_cycles = 0;
      counting        = 1'b0;
      halted          = 1'b0;
      frozen          = 1'b0;
      arm_hit         = 1'b0;
      i_rst           = 1'b1;
      i_timer_irq     = 1'b0;
      i_ibus_ack      = 1'b0;
      i_dbus_ack      = 1'b0;
      i_ibus_rdt      = 32'h0;
      i_dbus_rdt      = 32'h0;
      rf_rdt          = 2'b00;
      rf_zero         = 1'b1;
      zero_env;

      load_alu;
      run_prog(0, 1'b1);
      check_alu;

      load_flow;
      run_prog(1, 1'b1);
      check_flow;

      load_ldst;
      run_prog(2, 1'b1);
      check_ldst;

      emit_metrics;
      $finish;
   end

endmodule

`default_nettype wire
