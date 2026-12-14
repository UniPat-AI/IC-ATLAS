                                                                        
                                                       
                                                
  
                                                                      
                                                                      
  
                                                                     
               
                                                                     
                                                            
                                                                      
                  
  
                                                                   
                                                                   
                                                                
                                                                   
                    
                                                           
                                                                    
                                                                        
                                                                        
                                                                       
                                                             
  
                                                                
                                                                      
                                                                      
                                                                   
                                                                       
                 
  
                                                                     
                    
                                                                     
                                                                      
                                                                   
                                                             
                                                                  
                                                                    
                                                                
                                                                      
                                                                  
                                                            
                                                              
                                                                    
                      
                                                                      
                                                             
                                                               
                                                                       
                                                                     
                                                                        
                                                                       
                                                                    
                                                                  
                                                                         
                                                                      
                                                                      
                                                                        
                                                                 
                           
  
                                                                     
                    
                                                                     
                                                                       
                                                                        
                                                                    
                                                                        
                                                                      
  
                                                                     
                                                               
                                                                     
                                                                     
  
                                                                     
                  
                                                                     
                                                   
  
                                                    
                                                   
                                                                
                                                     
  
                                                                          
                                                                        
                                                                         
                                                                        
                                                                      
                                                                      
                                                                     
                                                                        
                                                                         
                                                                      
                                                                       
                                             
                                                                        

`default_nettype none
`timescale 1ns / 1ps

module reference_tb;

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
                                               
   function [447:0] grading_program_group;
      input integer id;
      begin
         case (id)
           0: grading_program_group = "F02_arithmetic";
           1: grading_program_group = "F03_shifts";
           2: grading_program_group = "F04_control_flow";
           3: grading_program_group = "F05_load_store";
           4: grading_program_group = "F06_csr";
           5: grading_program_group = "F07_traps";
           6: grading_program_group = "F08_timer_interrupt";
           7: grading_program_group = "F09_interrupt_masking";
           8: grading_program_group = "F10_workload";
           default: grading_program_group = "UNKNOWN";
         endcase
      end
   endfunction
   task grading_record;
      input cond;
      input [447:0] nm;
      reg [447:0] group_id, check_id;
      begin
         group_id = grading_program_group(prog_id);
         check_id = nm;
         if (nm == "buses idle while i_rst is asserted") begin
            group_id = "F01_reset_buses";
            $sformat(check_id, "program_%0d:reset_0", prog_id);
         end else if (nm == "buses still idle in the last reset cycle") begin
            group_id = "F01_reset_buses";
            $sformat(check_id, "program_%0d:reset_1", prog_id);
         end
         if (cond === 1'b1)
            $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"%0s\",\"passed\":true}", group_id, check_id);
         else
            $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"%0s\",\"passed\":false}", group_id, check_id);
      end
   endtask
                                             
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
                                                     
         grading_record(cond, nm);
                                                   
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

   task load_arith;
      begin
         zero_env;
         mem[   0] = 32'h123450b7;
         mem[   1] = 32'h67808093;
         mem[   2] = 32'hfedcc137;
         mem[   3] = 32'ha9810113;
         mem[   4] = 32'h002081b3;
         mem[   5] = 32'h40208233;
         mem[   6] = 32'h0020c2b3;
         mem[   7] = 32'h0020e333;
         mem[   8] = 32'h0020f3b3;
         mem[   9] = 32'h0020a433;
         mem[  10] = 32'h0020b4b3;
         mem[  11] = 32'h00112533;
         mem[  12] = 32'h001135b3;
         mem[  13] = 32'h80008613;
         mem[  14] = 32'h7ff08693;
         mem[  15] = 32'hfff12713;
         mem[  16] = 32'hfff13793;
         mem[  17] = 32'hfff0c813;
         mem[  18] = 32'h7ff0e893;
         mem[  19] = 32'h7ff0f913;
         mem[  20] = 32'habcde9b7;
         mem[  21] = 32'h00000a17;
         mem[  22] = 32'h00100ab3;
         mem[  23] = 32'h00008b33;
         mem[  24] = 32'h40108bb3;
         mem[  25] = 32'h00000c13;
         mem[  26] = 32'h40100cb3;
         mem[  27] = 32'h00418d33;
         mem[  28] = 32'h80000db7;
         mem[  29] = 32'hfffd8d93;
         mem[  30] = 32'h001d8e13;
         mem[  31] = 32'h80000eb7;
         mem[  32] = 32'h000e8e93;
         mem[  33] = 32'hfffe8f13;
         mem[  34] = 32'h40302023;
         mem[  35] = 32'h40402223;
         mem[  36] = 32'h40502423;
         mem[  37] = 32'h41302623;
         mem[  38] = 32'h41402823;
         mem[  39] = 32'h41c02a23;
         mem[  40] = 32'h41e02c23;
         mem[  41] = 32'h90000fb7;
         mem[  42] = 32'h000f8f93;
         mem[  43] = 32'h000fa023;
      end
   endtask

   task load_shift;
      begin
         zero_env;
         mem[   0] = 32'h876540b7;
         mem[   1] = 32'h32108093;
         mem[   2] = 32'h00000113;
         mem[   3] = 32'h00100193;
         mem[   4] = 32'h01f00213;
         mem[   5] = 32'h01000293;
         mem[   6] = 32'h00209333;
         mem[   7] = 32'h003093b3;
         mem[   8] = 32'h00409433;
         mem[   9] = 32'h0040d4b3;
         mem[  10] = 32'h0050d533;
         mem[  11] = 32'h4040d5b3;
         mem[  12] = 32'h4050d633;
         mem[  13] = 32'h4020d6b3;
         mem[  14] = 32'h00009713;
         mem[  15] = 32'h00109793;
         mem[  16] = 32'h01f09813;
         mem[  17] = 32'h01f0d893;
         mem[  18] = 32'h0070d913;
         mem[  19] = 32'h41f0d993;
         mem[  20] = 32'h4070da13;
         mem[  21] = 32'h4000da93;
         mem[  22] = 32'h80000b37;
         mem[  23] = 32'hfffb0b13;
         mem[  24] = 32'h404b5bb3;
         mem[  25] = 32'h003b5c33;
         mem[  26] = 32'h02100c93;
         mem[  27] = 32'h01909d33;
         mem[  28] = 32'h0190ddb3;
         mem[  29] = 32'h4190de33;
         mem[  30] = 32'h004b1e93;
         mem[  31] = 32'h40c0df13;
         mem[  32] = 32'h40802023;
         mem[  33] = 32'h40b02223;
         mem[  34] = 32'h41002423;
         mem[  35] = 32'h41302623;
         mem[  36] = 32'h41a02823;
         mem[  37] = 32'h90000fb7;
         mem[  38] = 32'h000f8f93;
         mem[  39] = 32'h000fa023;
      end
   endtask

   task load_branch;
      begin
         zero_env;
         mem[   0] = 32'h00500093;
         mem[   1] = 32'h00000137;
         mem[   2] = 32'hffd10113;
         mem[   3] = 32'h00500193;
         mem[   4] = 32'h00308663;
         mem[   5] = 32'h00001537;
         mem[   6] = 32'hbad50513;
         mem[   7] = 32'h00150513;
         mem[   8] = 32'h00309663;
         mem[   9] = 32'h00258593;
         mem[  10] = 32'h00c0006f;
         mem[  11] = 32'h000015b7;
         mem[  12] = 32'hbad58593;
         mem[  13] = 32'h00114663;
         mem[  14] = 32'h00001637;
         mem[  15] = 32'hbad60613;
         mem[  16] = 32'h00360613;
         mem[  17] = 32'h00116663;
         mem[  18] = 32'h00468693;
         mem[  19] = 32'h00c0006f;
         mem[  20] = 32'h000016b7;
         mem[  21] = 32'hbad68693;
         mem[  22] = 32'h0030d663;
         mem[  23] = 32'h00001737;
         mem[  24] = 32'hbad70713;
         mem[  25] = 32'h00570713;
         mem[  26] = 32'h00117663;
         mem[  27] = 32'h000017b7;
         mem[  28] = 32'hbad78793;
         mem[  29] = 32'h00678793;
         mem[  30] = 32'h00115663;
         mem[  31] = 32'h00780813;
         mem[  32] = 32'h00c0006f;
         mem[  33] = 32'h00001837;
         mem[  34] = 32'hbad80813;
         mem[  35] = 32'h00208663;
         mem[  36] = 32'h00888893;
         mem[  37] = 32'h00c0006f;
         mem[  38] = 32'h000018b7;
         mem[  39] = 32'hbad88893;
         mem[  40] = 32'h00c0096f;
         mem[  41] = 32'h00998993;
         mem[  42] = 32'h00c0006f;
         mem[  43] = 32'h00aa0a13;
         mem[  44] = 32'h00090067;
         mem[  45] = 32'h00000a93;
         mem[  46] = 32'h00a00b13;
         mem[  47] = 32'h003a8a93;
         mem[  48] = 32'hfffb0b13;
         mem[  49] = 32'hfe0b1ce3;
         mem[  50] = 32'h00000bb7;
         mem[  51] = 32'h0d8b8b93;
         mem[  52] = 32'h000b8c67;
         mem[  53] = 32'h00c0006f;
         mem[  54] = 32'h00bc8c93;
         mem[  55] = 32'h000c0067;
         mem[  56] = 32'h00000d17;
         mem[  57] = 32'h41502023;
         mem[  58] = 32'h41202223;
         mem[  59] = 32'h41a02423;
         mem[  60] = 32'h90000fb7;
         mem[  61] = 32'h000f8f93;
         mem[  62] = 32'h000fa023;
      end
   endtask

   task load_mem;
      begin
         zero_env;
         mem[   0] = 32'h50000093;
         mem[   1] = 32'h12345137;
         mem[   2] = 32'h67810113;
         mem[   3] = 32'h0020a023;
         mem[   4] = 32'h0000a183;
         mem[   5] = 32'h00008203;
         mem[   6] = 32'h00308283;
         mem[   7] = 32'h0000c303;
         mem[   8] = 32'h0030c383;
         mem[   9] = 32'h00009403;
         mem[  10] = 32'h00209483;
         mem[  11] = 32'h0000d503;
         mem[  12] = 32'h0020d583;
         mem[  13] = 32'h00000637;
         mem[  14] = 32'hf8060613;
         mem[  15] = 32'h00c08223;
         mem[  16] = 32'h00408683;
         mem[  17] = 32'h0040c703;
         mem[  18] = 32'h000087b7;
         mem[  19] = 32'h00078793;
         mem[  20] = 32'h00f09323;
         mem[  21] = 32'h00609803;
         mem[  22] = 32'h0060d883;
         mem[  23] = 32'h00208423;
         mem[  24] = 32'h002084a3;
         mem[  25] = 32'h00208523;
         mem[  26] = 32'h002085a3;
         mem[  27] = 32'h0080a903;
         mem[  28] = 32'haabbd9b7;
         mem[  29] = 32'hcdd98993;
         mem[  30] = 32'h01309623;
         mem[  31] = 32'h00209723;
         mem[  32] = 32'h00c0aa03;
         mem[  33] = 32'hfe20a823;
         mem[  34] = 32'hff00aa83;
         mem[  35] = 32'hff308b03;
         mem[  36] = 32'h0a500b93;
         mem[  37] = 32'hff708c23;
         mem[  38] = 32'hff808c03;
         mem[  39] = 32'hff80ac83;
         mem[  40] = 32'h40000d13;
         mem[  41] = 32'h001d2023;
         mem[  42] = 32'h000d2d83;
         mem[  43] = 32'h01bd8e33;
         mem[  44] = 32'h41c02223;
         mem[  45] = 32'h90000fb7;
         mem[  46] = 32'h000f8f93;
         mem[  47] = 32'h000fa023;
      end
   endtask

   task load_csr;
      begin
         zero_env;
         mem[   0] = 32'h0000a0b7;
         mem[   1] = 32'h5a508093;
         mem[   2] = 32'h34009073;
         mem[   3] = 32'h34002173;
         mem[   4] = 32'h000061b7;
         mem[   5] = 32'ha5a18193;
         mem[   6] = 32'h3401a073;
         mem[   7] = 32'h34002273;
         mem[   8] = 32'h000102b7;
         mem[   9] = 32'hf0028293;
         mem[  10] = 32'h3402b073;
         mem[  11] = 32'h34002373;
         mem[  12] = 32'h340fd073;
         mem[  13] = 32'h340023f3;
         mem[  14] = 32'h34086073;
         mem[  15] = 32'h3400f073;
         mem[  16] = 32'h34002473;
         mem[  17] = 32'h04000493;
         mem[  18] = 32'h30549073;
         mem[  19] = 32'h30502573;
         mem[  20] = 32'h111125b7;
         mem[  21] = 32'h22058593;
         mem[  22] = 32'h34159073;
         mem[  23] = 32'h34102673;
         mem[  24] = 32'h333346b7;
         mem[  25] = 32'h44468693;
         mem[  26] = 32'h34369073;
         mem[  27] = 32'h34302773;
         mem[  28] = 32'h00800813;
         mem[  29] = 32'h30082073;
         mem[  30] = 32'h300028f3;
         mem[  31] = 32'h30083073;
         mem[  32] = 32'h30002973;
         mem[  33] = 32'h800009b7;
         mem[  34] = 32'h00b98993;
         mem[  35] = 32'h34299073;
         mem[  36] = 32'h34202a73;
         mem[  37] = 32'h00400a93;
         mem[  38] = 32'h342a9073;
         mem[  39] = 32'h34202b73;
         mem[  40] = 32'h34049bf3;
         mem[  41] = 32'h34002c73;
         mem[  42] = 32'h40202023;
         mem[  43] = 32'h40802223;
         mem[  44] = 32'h41402423;
         mem[  45] = 32'h41102623;
         mem[  46] = 32'h90000fb7;
         mem[  47] = 32'h000f8f93;
         mem[  48] = 32'h000fa023;
      end
   endtask

   task load_trap;
      begin
         zero_env;
         mem[   0] = 32'h00800813;
         mem[   1] = 32'h30082073;
         mem[   2] = 32'h00000b13;
         mem[   3] = 32'h00000b93;
         mem[   4] = 32'h00000c13;
         mem[   5] = 32'h00000c93;
         mem[   6] = 32'h000000b7;
         mem[   7] = 32'h09008093;
         mem[   8] = 32'h30509073;
         mem[   9] = 32'h00000073;
         mem[  10] = 32'h00118193;
         mem[  11] = 32'h00100073;
         mem[  12] = 32'h00220213;
         mem[  13] = 32'h000000b7;
         mem[  14] = 32'h0b408093;
         mem[  15] = 32'h30509073;
         mem[  16] = 32'h50200293;
         mem[  17] = 32'hcafec337;
         mem[  18] = 32'habe30313;
         mem[  19] = 32'h0062a023;
         mem[  20] = 32'h00338393;
         mem[  21] = 32'h50100413;
         mem[  22] = 32'h00042483;
         mem[  23] = 32'h00450513;
         mem[  24] = 32'h50300593;
         mem[  25] = 32'h00659023;
         mem[  26] = 32'h00560613;
         mem[  27] = 32'h30002e73;
         mem[  28] = 32'h49602023;
         mem[  29] = 32'h49702223;
         mem[  30] = 32'h49802423;
         mem[  31] = 32'h49902623;
         mem[  32] = 32'h49c02823;
         mem[  33] = 32'h90000fb7;
         mem[  34] = 32'h000f8f93;
         mem[  35] = 32'h000fa023;
         mem[  36] = 32'h34202a73;
         mem[  37] = 32'h014b0b33;
         mem[  38] = 32'h30002df3;
         mem[  39] = 32'h01bc8cb3;
         mem[  40] = 32'h34102af3;
         mem[  41] = 32'h015b8bb3;
         mem[  42] = 32'h004a8a93;
         mem[  43] = 32'h341a9073;
         mem[  44] = 32'h30200073;
         mem[  45] = 32'h34202a73;
         mem[  46] = 32'h014b0b33;
         mem[  47] = 32'h34302d73;
         mem[  48] = 32'h01ac0c33;
         mem[  49] = 32'h30002df3;
         mem[  50] = 32'h01bc8cb3;
         mem[  51] = 32'h34102af3;
         mem[  52] = 32'h015b8bb3;
         mem[  53] = 32'h004a8a93;
         mem[  54] = 32'h341a9073;
         mem[  55] = 32'h30200073;
      end
   endtask

   task load_irq;
      begin
         zero_env;
         mem[   0] = 32'h000000b7;
         mem[   1] = 32'h02c08093;
         mem[   2] = 32'h30509073;
         mem[   3] = 32'h08000113;
         mem[   4] = 32'h30411073;
         mem[   5] = 32'h00800193;
         mem[   6] = 32'h30019073;
         mem[   7] = 32'h80000237;
         mem[   8] = 32'h00020213;
         mem[   9] = 32'h00022023;
         mem[  10] = 32'h0000006f;
         mem[  11] = 32'h34202573;
         mem[  12] = 32'h341025f3;
         mem[  13] = 32'h30002673;
         mem[  14] = 32'h48a02023;
         mem[  15] = 32'h48b02223;
         mem[  16] = 32'h48c02423;
         mem[  17] = 32'h90000fb7;
         mem[  18] = 32'h000f8f93;
         mem[  19] = 32'h000fa023;
      end
   endtask

   task load_mask;
      begin
         zero_env;
         mem[   0] = 32'h000000b7;
         mem[   1] = 32'h07408093;
         mem[   2] = 32'h30509073;
         mem[   3] = 32'h08000113;
         mem[   4] = 32'h30411073;
         mem[   5] = 32'h30001073;
         mem[   6] = 32'h80000237;
         mem[   7] = 32'h00020213;
         mem[   8] = 32'h00022023;
         mem[   9] = 32'h00000293;
         mem[  10] = 32'h02800313;
         mem[  11] = 32'h00128293;
         mem[  12] = 32'hfff30313;
         mem[  13] = 32'hfe031ce3;
         mem[  14] = 32'h30401073;
         mem[  15] = 32'h00800393;
         mem[  16] = 32'h30039073;
         mem[  17] = 32'h00000413;
         mem[  18] = 32'h02800493;
         mem[  19] = 32'h00140413;
         mem[  20] = 32'hfff48493;
         mem[  21] = 32'hfe049ce3;
         mem[  22] = 32'h300026f3;
         mem[  23] = 32'h48502023;
         mem[  24] = 32'h48802223;
         mem[  25] = 32'h48d02423;
         mem[  26] = 32'h90000fb7;
         mem[  27] = 32'h000f8f93;
         mem[  28] = 32'h000fa023;
         mem[  29] = 32'h0000ef37;
         mem[  30] = 32'headf0f13;
         mem[  31] = 32'h49e02823;
         mem[  32] = 32'h90000fb7;
         mem[  33] = 32'h000f8f93;
         mem[  34] = 32'h000fa023;
      end
   endtask

   task load_work;
      begin
         zero_env;
         mem[   0] = 32'h00000093;
         mem[   1] = 32'h00100113;
         mem[   2] = 32'h00d00193;
         mem[   3] = 32'h00010233;
         mem[   4] = 32'h00000293;
         mem[   5] = 32'h00010333;
         mem[   6] = 32'h00137393;
         mem[   7] = 32'h00038463;
         mem[   8] = 32'h004282b3;
         mem[   9] = 32'h00121213;
         mem[  10] = 32'h00135313;
         mem[  11] = 32'hfe0316e3;
         mem[  12] = 32'h005080b3;
         mem[  13] = 32'h42502023;
         mem[  14] = 32'h00110113;
         mem[  15] = 32'hfc3118e3;
         mem[  16] = 32'h40102023;
         mem[  17] = 32'h40400413;
         mem[  18] = 32'h00242023;
         mem[  19] = 32'h90000fb7;
         mem[  20] = 32'h000f8f93;
         mem[  21] = 32'h000fa023;
      end
   endtask

   task check_arith;
      begin
         chk_reg(6'd0 , 32'h00000000, "arith x00");
         chk_reg(6'd1 , 32'h12345678, "arith x01");
         chk_reg(6'd2 , 32'hfedcba98, "arith x02");
         chk_reg(6'd3 , 32'h11111110, "arith x03");
         chk_reg(6'd4 , 32'h13579be0, "arith x04");
         chk_reg(6'd5 , 32'hece8ece0, "arith x05");
         chk_reg(6'd6 , 32'hfefcfef8, "arith x06");
         chk_reg(6'd7 , 32'h12141218, "arith x07");
         chk_reg(6'd8 , 32'h00000000, "arith x08");
         chk_reg(6'd9 , 32'h00000001, "arith x09");
         chk_reg(6'd10, 32'h00000001, "arith x10");
         chk_reg(6'd11, 32'h00000000, "arith x11");
         chk_reg(6'd12, 32'h12344e78, "arith x12");
         chk_reg(6'd13, 32'h12345e77, "arith x13");
         chk_reg(6'd14, 32'h00000001, "arith x14");
         chk_reg(6'd15, 32'h00000001, "arith x15");
         chk_reg(6'd16, 32'hedcba987, "arith x16");
         chk_reg(6'd17, 32'h123457ff, "arith x17");
         chk_reg(6'd18, 32'h00000678, "arith x18");
         chk_reg(6'd19, 32'habcde000, "arith x19");
         chk_reg(6'd20, 32'h00000054, "arith x20");
         chk_reg(6'd21, 32'h12345678, "arith x21");
         chk_reg(6'd22, 32'h12345678, "arith x22");
         chk_reg(6'd23, 32'h00000000, "arith x23");
         chk_reg(6'd24, 32'h00000000, "arith x24");
         chk_reg(6'd25, 32'hedcba988, "arith x25");
         chk_reg(6'd26, 32'h2468acf0, "arith x26");
         chk_reg(6'd27, 32'h7fffffff, "arith x27");
         chk_reg(6'd28, 32'h80000000, "arith x28");
         chk_reg(6'd29, 32'h80000000, "arith x29");
         chk_reg(6'd30, 32'h7fffffff, "arith x30");
         chk_reg(6'd31, 32'h90000000, "arith x31");
         chk_reg(6'd32, 32'h00000000, "arith mscratch");
         chk_reg(6'd33, 32'h00000000, "arith mtvec");
         chk_reg(6'd34, 32'h00000000, "arith mepc");
         chk_reg(6'd35, 32'h00000000, "arith mtval");
         chk_mem( 256, 32'h11111110, "arith mem 0x400");
         chk_mem( 257, 32'h13579be0, "arith mem 0x404");
         chk_mem( 258, 32'hece8ece0, "arith mem 0x408");
         chk_mem( 259, 32'habcde000, "arith mem 0x40c");
         chk_mem( 260, 32'h00000054, "arith mem 0x410");
         chk_mem( 261, 32'h80000000, "arith mem 0x414");
         chk_mem( 262, 32'h7fffffff, "arith mem 0x418");
         chk_mem( 263, 32'h00000000, "arith mem 0x41c");
         chk_mem( 264, 32'h00000000, "arith mem 0x420");
         chk_mem( 265, 32'h00000000, "arith mem 0x424");
         chk_mem( 266, 32'h00000000, "arith mem 0x428");
         chk_mem( 267, 32'h00000000, "arith mem 0x42c");
         chk_mem( 268, 32'h00000000, "arith mem 0x430");
         chk_mem( 269, 32'h00000000, "arith mem 0x434");
         chk_mem( 270, 32'h00000000, "arith mem 0x438");
         chk_mem( 271, 32'h00000000, "arith mem 0x43c");
         chk_mem( 272, 32'h00000000, "arith mem 0x440");
         chk_mem( 273, 32'h00000000, "arith mem 0x444");
         chk_mem( 274, 32'h00000000, "arith mem 0x448");
         chk_mem( 275, 32'h00000000, "arith mem 0x44c");
         chk_mem( 276, 32'h00000000, "arith mem 0x450");
         chk_mem( 277, 32'h00000000, "arith mem 0x454");
         chk_mem( 278, 32'h00000000, "arith mem 0x458");
         chk_mem( 279, 32'h00000000, "arith mem 0x45c");
         chk_mem( 280, 32'h00000000, "arith mem 0x460");
         chk_mem( 281, 32'h00000000, "arith mem 0x464");
         chk_mem( 282, 32'h00000000, "arith mem 0x468");
         chk_mem( 283, 32'h00000000, "arith mem 0x46c");
         chk_mem( 284, 32'h00000000, "arith mem 0x470");
         chk_mem( 285, 32'h00000000, "arith mem 0x474");
         chk_mem( 286, 32'h00000000, "arith mem 0x478");
         chk_mem( 287, 32'h00000000, "arith mem 0x47c");
         chk_mem( 288, 32'h00000000, "arith mem 0x480");
         chk_mem( 289, 32'h00000000, "arith mem 0x484");
         chk_mem( 290, 32'h00000000, "arith mem 0x488");
         chk_mem( 291, 32'h00000000, "arith mem 0x48c");
         chk_mem( 292, 32'h00000000, "arith mem 0x490");
         chk_mem( 293, 32'h00000000, "arith mem 0x494");
         chk_mem( 294, 32'h00000000, "arith mem 0x498");
         chk_mem( 295, 32'h00000000, "arith mem 0x49c");
         chk_mem( 296, 32'h00000000, "arith mem 0x4a0");
         chk_mem( 297, 32'h00000000, "arith mem 0x4a4");
         chk_mem( 298, 32'h00000000, "arith mem 0x4a8");
         chk_mem( 299, 32'h00000000, "arith mem 0x4ac");
         chk_mem( 300, 32'h00000000, "arith mem 0x4b0");
         chk_mem( 301, 32'h00000000, "arith mem 0x4b4");
         chk_mem( 302, 32'h00000000, "arith mem 0x4b8");
         chk_mem( 303, 32'h00000000, "arith mem 0x4bc");
         chk_mem( 304, 32'h00000000, "arith mem 0x4c0");
         chk_mem( 305, 32'h00000000, "arith mem 0x4c4");
         chk_mem( 306, 32'h00000000, "arith mem 0x4c8");
         chk_mem( 307, 32'h00000000, "arith mem 0x4cc");
         chk_mem( 308, 32'h00000000, "arith mem 0x4d0");
         chk_mem( 309, 32'h00000000, "arith mem 0x4d4");
         chk_mem( 310, 32'h00000000, "arith mem 0x4d8");
         chk_mem( 311, 32'h00000000, "arith mem 0x4dc");
         chk_mem( 312, 32'h00000000, "arith mem 0x4e0");
         chk_mem( 313, 32'h00000000, "arith mem 0x4e4");
         chk_mem( 314, 32'h00000000, "arith mem 0x4e8");
         chk_mem( 315, 32'h00000000, "arith mem 0x4ec");
         chk_mem( 316, 32'h00000000, "arith mem 0x4f0");
         chk_mem( 317, 32'h00000000, "arith mem 0x4f4");
         chk_mem( 318, 32'h00000000, "arith mem 0x4f8");
         chk_mem( 319, 32'h00000000, "arith mem 0x4fc");
         chk_mem( 320, 32'h00000000, "arith mem 0x500");
         chk_mem( 321, 32'h00000000, "arith mem 0x504");
         chk_mem( 322, 32'h00000000, "arith mem 0x508");
         chk_mem( 323, 32'h00000000, "arith mem 0x50c");
         chk_mem( 324, 32'h00000000, "arith mem 0x510");
         chk_mem( 325, 32'h00000000, "arith mem 0x514");
         chk_mem( 326, 32'h00000000, "arith mem 0x518");
         chk_mem( 327, 32'h00000000, "arith mem 0x51c");
         chk_mem( 328, 32'h00000000, "arith mem 0x520");
         chk_mem( 329, 32'h00000000, "arith mem 0x524");
         chk_mem( 330, 32'h00000000, "arith mem 0x528");
         chk_mem( 331, 32'h00000000, "arith mem 0x52c");
         chk_mem( 332, 32'h00000000, "arith mem 0x530");
         chk_mem( 333, 32'h00000000, "arith mem 0x534");
         chk_mem( 334, 32'h00000000, "arith mem 0x538");
         chk_mem( 335, 32'h00000000, "arith mem 0x53c");
         chk_int(ops, 44, "arith retired instruction count");
      end
   endtask

   task check_shift;
      begin
         chk_reg(6'd0 , 32'h00000000, "shift x00");
         chk_reg(6'd1 , 32'h87654321, "shift x01");
         chk_reg(6'd2 , 32'h00000000, "shift x02");
         chk_reg(6'd3 , 32'h00000001, "shift x03");
         chk_reg(6'd4 , 32'h0000001f, "shift x04");
         chk_reg(6'd5 , 32'h00000010, "shift x05");
         chk_reg(6'd6 , 32'h87654321, "shift x06");
         chk_reg(6'd7 , 32'h0eca8642, "shift x07");
         chk_reg(6'd8 , 32'h80000000, "shift x08");
         chk_reg(6'd9 , 32'h00000001, "shift x09");
         chk_reg(6'd10, 32'h00008765, "shift x10");
         chk_reg(6'd11, 32'hffffffff, "shift x11");
         chk_reg(6'd12, 32'hffff8765, "shift x12");
         chk_reg(6'd13, 32'h87654321, "shift x13");
         chk_reg(6'd14, 32'h87654321, "shift x14");
         chk_reg(6'd15, 32'h0eca8642, "shift x15");
         chk_reg(6'd16, 32'h80000000, "shift x16");
         chk_reg(6'd17, 32'h00000001, "shift x17");
         chk_reg(6'd18, 32'h010eca86, "shift x18");
         chk_reg(6'd19, 32'hffffffff, "shift x19");
         chk_reg(6'd20, 32'hff0eca86, "shift x20");
         chk_reg(6'd21, 32'h87654321, "shift x21");
         chk_reg(6'd22, 32'h7fffffff, "shift x22");
         chk_reg(6'd23, 32'h00000000, "shift x23");
         chk_reg(6'd24, 32'h3fffffff, "shift x24");
         chk_reg(6'd25, 32'h00000021, "shift x25");
         chk_reg(6'd26, 32'h0eca8642, "shift x26");
         chk_reg(6'd27, 32'h43b2a190, "shift x27");
         chk_reg(6'd28, 32'hc3b2a190, "shift x28");
         chk_reg(6'd29, 32'hfffffff0, "shift x29");
         chk_reg(6'd30, 32'hfff87654, "shift x30");
         chk_reg(6'd31, 32'h90000000, "shift x31");
         chk_reg(6'd32, 32'h00000000, "shift mscratch");
         chk_reg(6'd33, 32'h00000000, "shift mtvec");
         chk_reg(6'd34, 32'h00000000, "shift mepc");
         chk_reg(6'd35, 32'h00000000, "shift mtval");
         chk_mem( 256, 32'h80000000, "shift mem 0x400");
         chk_mem( 257, 32'hffffffff, "shift mem 0x404");
         chk_mem( 258, 32'h80000000, "shift mem 0x408");
         chk_mem( 259, 32'hffffffff, "shift mem 0x40c");
         chk_mem( 260, 32'h0eca8642, "shift mem 0x410");
         chk_mem( 261, 32'h00000000, "shift mem 0x414");
         chk_mem( 262, 32'h00000000, "shift mem 0x418");
         chk_mem( 263, 32'h00000000, "shift mem 0x41c");
         chk_mem( 264, 32'h00000000, "shift mem 0x420");
         chk_mem( 265, 32'h00000000, "shift mem 0x424");
         chk_mem( 266, 32'h00000000, "shift mem 0x428");
         chk_mem( 267, 32'h00000000, "shift mem 0x42c");
         chk_mem( 268, 32'h00000000, "shift mem 0x430");
         chk_mem( 269, 32'h00000000, "shift mem 0x434");
         chk_mem( 270, 32'h00000000, "shift mem 0x438");
         chk_mem( 271, 32'h00000000, "shift mem 0x43c");
         chk_mem( 272, 32'h00000000, "shift mem 0x440");
         chk_mem( 273, 32'h00000000, "shift mem 0x444");
         chk_mem( 274, 32'h00000000, "shift mem 0x448");
         chk_mem( 275, 32'h00000000, "shift mem 0x44c");
         chk_mem( 276, 32'h00000000, "shift mem 0x450");
         chk_mem( 277, 32'h00000000, "shift mem 0x454");
         chk_mem( 278, 32'h00000000, "shift mem 0x458");
         chk_mem( 279, 32'h00000000, "shift mem 0x45c");
         chk_mem( 280, 32'h00000000, "shift mem 0x460");
         chk_mem( 281, 32'h00000000, "shift mem 0x464");
         chk_mem( 282, 32'h00000000, "shift mem 0x468");
         chk_mem( 283, 32'h00000000, "shift mem 0x46c");
         chk_mem( 284, 32'h00000000, "shift mem 0x470");
         chk_mem( 285, 32'h00000000, "shift mem 0x474");
         chk_mem( 286, 32'h00000000, "shift mem 0x478");
         chk_mem( 287, 32'h00000000, "shift mem 0x47c");
         chk_mem( 288, 32'h00000000, "shift mem 0x480");
         chk_mem( 289, 32'h00000000, "shift mem 0x484");
         chk_mem( 290, 32'h00000000, "shift mem 0x488");
         chk_mem( 291, 32'h00000000, "shift mem 0x48c");
         chk_mem( 292, 32'h00000000, "shift mem 0x490");
         chk_mem( 293, 32'h00000000, "shift mem 0x494");
         chk_mem( 294, 32'h00000000, "shift mem 0x498");
         chk_mem( 295, 32'h00000000, "shift mem 0x49c");
         chk_mem( 296, 32'h00000000, "shift mem 0x4a0");
         chk_mem( 297, 32'h00000000, "shift mem 0x4a4");
         chk_mem( 298, 32'h00000000, "shift mem 0x4a8");
         chk_mem( 299, 32'h00000000, "shift mem 0x4ac");
         chk_mem( 300, 32'h00000000, "shift mem 0x4b0");
         chk_mem( 301, 32'h00000000, "shift mem 0x4b4");
         chk_mem( 302, 32'h00000000, "shift mem 0x4b8");
         chk_mem( 303, 32'h00000000, "shift mem 0x4bc");
         chk_mem( 304, 32'h00000000, "shift mem 0x4c0");
         chk_mem( 305, 32'h00000000, "shift mem 0x4c4");
         chk_mem( 306, 32'h00000000, "shift mem 0x4c8");
         chk_mem( 307, 32'h00000000, "shift mem 0x4cc");
         chk_mem( 308, 32'h00000000, "shift mem 0x4d0");
         chk_mem( 309, 32'h00000000, "shift mem 0x4d4");
         chk_mem( 310, 32'h00000000, "shift mem 0x4d8");
         chk_mem( 311, 32'h00000000, "shift mem 0x4dc");
         chk_mem( 312, 32'h00000000, "shift mem 0x4e0");
         chk_mem( 313, 32'h00000000, "shift mem 0x4e4");
         chk_mem( 314, 32'h00000000, "shift mem 0x4e8");
         chk_mem( 315, 32'h00000000, "shift mem 0x4ec");
         chk_mem( 316, 32'h00000000, "shift mem 0x4f0");
         chk_mem( 317, 32'h00000000, "shift mem 0x4f4");
         chk_mem( 318, 32'h00000000, "shift mem 0x4f8");
         chk_mem( 319, 32'h00000000, "shift mem 0x4fc");
         chk_mem( 320, 32'h00000000, "shift mem 0x500");
         chk_mem( 321, 32'h00000000, "shift mem 0x504");
         chk_mem( 322, 32'h00000000, "shift mem 0x508");
         chk_mem( 323, 32'h00000000, "shift mem 0x50c");
         chk_mem( 324, 32'h00000000, "shift mem 0x510");
         chk_mem( 325, 32'h00000000, "shift mem 0x514");
         chk_mem( 326, 32'h00000000, "shift mem 0x518");
         chk_mem( 327, 32'h00000000, "shift mem 0x51c");
         chk_mem( 328, 32'h00000000, "shift mem 0x520");
         chk_mem( 329, 32'h00000000, "shift mem 0x524");
         chk_mem( 330, 32'h00000000, "shift mem 0x528");
         chk_mem( 331, 32'h00000000, "shift mem 0x52c");
         chk_mem( 332, 32'h00000000, "shift mem 0x530");
         chk_mem( 333, 32'h00000000, "shift mem 0x534");
         chk_mem( 334, 32'h00000000, "shift mem 0x538");
         chk_mem( 335, 32'h00000000, "shift mem 0x53c");
         chk_int(ops, 40, "shift retired instruction count");
      end
   endtask

   task check_branch;
      begin
         chk_reg(6'd0 , 32'h00000000, "branch x00");
         chk_reg(6'd1 , 32'h00000005, "branch x01");
         chk_reg(6'd2 , 32'hfffffffd, "branch x02");
         chk_reg(6'd3 , 32'h00000005, "branch x03");
         chk_reg(6'd4 , 32'h00000000, "branch x04");
         chk_reg(6'd5 , 32'h00000000, "branch x05");
         chk_reg(6'd6 , 32'h00000000, "branch x06");
         chk_reg(6'd7 , 32'h00000000, "branch x07");
         chk_reg(6'd8 , 32'h00000000, "branch x08");
         chk_reg(6'd9 , 32'h00000000, "branch x09");
         chk_reg(6'd10, 32'h00000001, "branch x10");
         chk_reg(6'd11, 32'h00000002, "branch x11");
         chk_reg(6'd12, 32'h00000003, "branch x12");
         chk_reg(6'd13, 32'h00000004, "branch x13");
         chk_reg(6'd14, 32'h00000005, "branch x14");
         chk_reg(6'd15, 32'h00000006, "branch x15");
         chk_reg(6'd16, 32'h00000007, "branch x16");
         chk_reg(6'd17, 32'h00000008, "branch x17");
         chk_reg(6'd18, 32'h000000a4, "branch x18");
         chk_reg(6'd19, 32'h00000009, "branch x19");
         chk_reg(6'd20, 32'h0000000a, "branch x20");
         chk_reg(6'd21, 32'h0000001e, "branch x21");
         chk_reg(6'd22, 32'h00000000, "branch x22");
         chk_reg(6'd23, 32'h000000d8, "branch x23");
         chk_reg(6'd24, 32'h000000d4, "branch x24");
         chk_reg(6'd25, 32'h0000000b, "branch x25");
         chk_reg(6'd26, 32'h000000e0, "branch x26");
         chk_reg(6'd27, 32'h00000000, "branch x27");
         chk_reg(6'd28, 32'h00000000, "branch x28");
         chk_reg(6'd29, 32'h00000000, "branch x29");
         chk_reg(6'd30, 32'h00000000, "branch x30");
         chk_reg(6'd31, 32'h90000000, "branch x31");
         chk_reg(6'd32, 32'h00000000, "branch mscratch");
         chk_reg(6'd33, 32'h00000000, "branch mtvec");
         chk_reg(6'd34, 32'h00000000, "branch mepc");
         chk_reg(6'd35, 32'h00000000, "branch mtval");
         chk_mem( 256, 32'h0000001e, "branch mem 0x400");
         chk_mem( 257, 32'h000000a4, "branch mem 0x404");
         chk_mem( 258, 32'h000000e0, "branch mem 0x408");
         chk_mem( 259, 32'h00000000, "branch mem 0x40c");
         chk_mem( 260, 32'h00000000, "branch mem 0x410");
         chk_mem( 261, 32'h00000000, "branch mem 0x414");
         chk_mem( 262, 32'h00000000, "branch mem 0x418");
         chk_mem( 263, 32'h00000000, "branch mem 0x41c");
         chk_mem( 264, 32'h00000000, "branch mem 0x420");
         chk_mem( 265, 32'h00000000, "branch mem 0x424");
         chk_mem( 266, 32'h00000000, "branch mem 0x428");
         chk_mem( 267, 32'h00000000, "branch mem 0x42c");
         chk_mem( 268, 32'h00000000, "branch mem 0x430");
         chk_mem( 269, 32'h00000000, "branch mem 0x434");
         chk_mem( 270, 32'h00000000, "branch mem 0x438");
         chk_mem( 271, 32'h00000000, "branch mem 0x43c");
         chk_mem( 272, 32'h00000000, "branch mem 0x440");
         chk_mem( 273, 32'h00000000, "branch mem 0x444");
         chk_mem( 274, 32'h00000000, "branch mem 0x448");
         chk_mem( 275, 32'h00000000, "branch mem 0x44c");
         chk_mem( 276, 32'h00000000, "branch mem 0x450");
         chk_mem( 277, 32'h00000000, "branch mem 0x454");
         chk_mem( 278, 32'h00000000, "branch mem 0x458");
         chk_mem( 279, 32'h00000000, "branch mem 0x45c");
         chk_mem( 280, 32'h00000000, "branch mem 0x460");
         chk_mem( 281, 32'h00000000, "branch mem 0x464");
         chk_mem( 282, 32'h00000000, "branch mem 0x468");
         chk_mem( 283, 32'h00000000, "branch mem 0x46c");
         chk_mem( 284, 32'h00000000, "branch mem 0x470");
         chk_mem( 285, 32'h00000000, "branch mem 0x474");
         chk_mem( 286, 32'h00000000, "branch mem 0x478");
         chk_mem( 287, 32'h00000000, "branch mem 0x47c");
         chk_mem( 288, 32'h00000000, "branch mem 0x480");
         chk_mem( 289, 32'h00000000, "branch mem 0x484");
         chk_mem( 290, 32'h00000000, "branch mem 0x488");
         chk_mem( 291, 32'h00000000, "branch mem 0x48c");
         chk_mem( 292, 32'h00000000, "branch mem 0x490");
         chk_mem( 293, 32'h00000000, "branch mem 0x494");
         chk_mem( 294, 32'h00000000, "branch mem 0x498");
         chk_mem( 295, 32'h00000000, "branch mem 0x49c");
         chk_mem( 296, 32'h00000000, "branch mem 0x4a0");
         chk_mem( 297, 32'h00000000, "branch mem 0x4a4");
         chk_mem( 298, 32'h00000000, "branch mem 0x4a8");
         chk_mem( 299, 32'h00000000, "branch mem 0x4ac");
         chk_mem( 300, 32'h00000000, "branch mem 0x4b0");
         chk_mem( 301, 32'h00000000, "branch mem 0x4b4");
         chk_mem( 302, 32'h00000000, "branch mem 0x4b8");
         chk_mem( 303, 32'h00000000, "branch mem 0x4bc");
         chk_mem( 304, 32'h00000000, "branch mem 0x4c0");
         chk_mem( 305, 32'h00000000, "branch mem 0x4c4");
         chk_mem( 306, 32'h00000000, "branch mem 0x4c8");
         chk_mem( 307, 32'h00000000, "branch mem 0x4cc");
         chk_mem( 308, 32'h00000000, "branch mem 0x4d0");
         chk_mem( 309, 32'h00000000, "branch mem 0x4d4");
         chk_mem( 310, 32'h00000000, "branch mem 0x4d8");
         chk_mem( 311, 32'h00000000, "branch mem 0x4dc");
         chk_mem( 312, 32'h00000000, "branch mem 0x4e0");
         chk_mem( 313, 32'h00000000, "branch mem 0x4e4");
         chk_mem( 314, 32'h00000000, "branch mem 0x4e8");
         chk_mem( 315, 32'h00000000, "branch mem 0x4ec");
         chk_mem( 316, 32'h00000000, "branch mem 0x4f0");
         chk_mem( 317, 32'h00000000, "branch mem 0x4f4");
         chk_mem( 318, 32'h00000000, "branch mem 0x4f8");
         chk_mem( 319, 32'h00000000, "branch mem 0x4fc");
         chk_mem( 320, 32'h00000000, "branch mem 0x500");
         chk_mem( 321, 32'h00000000, "branch mem 0x504");
         chk_mem( 322, 32'h00000000, "branch mem 0x508");
         chk_mem( 323, 32'h00000000, "branch mem 0x50c");
         chk_mem( 324, 32'h00000000, "branch mem 0x510");
         chk_mem( 325, 32'h00000000, "branch mem 0x514");
         chk_mem( 326, 32'h00000000, "branch mem 0x518");
         chk_mem( 327, 32'h00000000, "branch mem 0x51c");
         chk_mem( 328, 32'h00000000, "branch mem 0x520");
         chk_mem( 329, 32'h00000000, "branch mem 0x524");
         chk_mem( 330, 32'h00000000, "branch mem 0x528");
         chk_mem( 331, 32'h00000000, "branch mem 0x52c");
         chk_mem( 332, 32'h00000000, "branch mem 0x530");
         chk_mem( 333, 32'h00000000, "branch mem 0x534");
         chk_mem( 334, 32'h00000000, "branch mem 0x538");
         chk_mem( 335, 32'h00000000, "branch mem 0x53c");
         chk_int(ops, 74, "branch retired instruction count");
      end
   endtask

   task check_mem;
      begin
         chk_reg(6'd0 , 32'h00000000, "mem x00");
         chk_reg(6'd1 , 32'h00000500, "mem x01");
         chk_reg(6'd2 , 32'h12345678, "mem x02");
         chk_reg(6'd3 , 32'h12345678, "mem x03");
         chk_reg(6'd4 , 32'h00000078, "mem x04");
         chk_reg(6'd5 , 32'h00000012, "mem x05");
         chk_reg(6'd6 , 32'h00000078, "mem x06");
         chk_reg(6'd7 , 32'h00000012, "mem x07");
         chk_reg(6'd8 , 32'h00005678, "mem x08");
         chk_reg(6'd9 , 32'h00001234, "mem x09");
         chk_reg(6'd10, 32'h00005678, "mem x10");
         chk_reg(6'd11, 32'h00001234, "mem x11");
         chk_reg(6'd12, 32'hffffff80, "mem x12");
         chk_reg(6'd13, 32'hffffff80, "mem x13");
         chk_reg(6'd14, 32'h00000080, "mem x14");
         chk_reg(6'd15, 32'h00008000, "mem x15");
         chk_reg(6'd16, 32'hffff8000, "mem x16");
         chk_reg(6'd17, 32'h00008000, "mem x17");
         chk_reg(6'd18, 32'h78787878, "mem x18");
         chk_reg(6'd19, 32'haabbccdd, "mem x19");
         chk_reg(6'd20, 32'h5678ccdd, "mem x20");
         chk_reg(6'd21, 32'h12345678, "mem x21");
         chk_reg(6'd22, 32'h00000012, "mem x22");
         chk_reg(6'd23, 32'h000000a5, "mem x23");
         chk_reg(6'd24, 32'hffffffa5, "mem x24");
         chk_reg(6'd25, 32'h000000a5, "mem x25");
         chk_reg(6'd26, 32'h00000400, "mem x26");
         chk_reg(6'd27, 32'h00000500, "mem x27");
         chk_reg(6'd28, 32'h00000a00, "mem x28");
         chk_reg(6'd29, 32'h00000000, "mem x29");
         chk_reg(6'd30, 32'h00000000, "mem x30");
         chk_reg(6'd31, 32'h90000000, "mem x31");
         chk_reg(6'd32, 32'h00000000, "mem mscratch");
         chk_reg(6'd33, 32'h00000000, "mem mtvec");
         chk_reg(6'd34, 32'h00000000, "mem mepc");
         chk_reg(6'd35, 32'h00000000, "mem mtval");
         chk_mem( 256, 32'h00000500, "mem mem 0x400");
         chk_mem( 257, 32'h00000a00, "mem mem 0x404");
         chk_mem( 258, 32'h00000000, "mem mem 0x408");
         chk_mem( 259, 32'h00000000, "mem mem 0x40c");
         chk_mem( 260, 32'h00000000, "mem mem 0x410");
         chk_mem( 261, 32'h00000000, "mem mem 0x414");
         chk_mem( 262, 32'h00000000, "mem mem 0x418");
         chk_mem( 263, 32'h00000000, "mem mem 0x41c");
         chk_mem( 264, 32'h00000000, "mem mem 0x420");
         chk_mem( 265, 32'h00000000, "mem mem 0x424");
         chk_mem( 266, 32'h00000000, "mem mem 0x428");
         chk_mem( 267, 32'h00000000, "mem mem 0x42c");
         chk_mem( 268, 32'h00000000, "mem mem 0x430");
         chk_mem( 269, 32'h00000000, "mem mem 0x434");
         chk_mem( 270, 32'h00000000, "mem mem 0x438");
         chk_mem( 271, 32'h00000000, "mem mem 0x43c");
         chk_mem( 272, 32'h00000000, "mem mem 0x440");
         chk_mem( 273, 32'h00000000, "mem mem 0x444");
         chk_mem( 274, 32'h00000000, "mem mem 0x448");
         chk_mem( 275, 32'h00000000, "mem mem 0x44c");
         chk_mem( 276, 32'h00000000, "mem mem 0x450");
         chk_mem( 277, 32'h00000000, "mem mem 0x454");
         chk_mem( 278, 32'h00000000, "mem mem 0x458");
         chk_mem( 279, 32'h00000000, "mem mem 0x45c");
         chk_mem( 280, 32'h00000000, "mem mem 0x460");
         chk_mem( 281, 32'h00000000, "mem mem 0x464");
         chk_mem( 282, 32'h00000000, "mem mem 0x468");
         chk_mem( 283, 32'h00000000, "mem mem 0x46c");
         chk_mem( 284, 32'h00000000, "mem mem 0x470");
         chk_mem( 285, 32'h00000000, "mem mem 0x474");
         chk_mem( 286, 32'h00000000, "mem mem 0x478");
         chk_mem( 287, 32'h00000000, "mem mem 0x47c");
         chk_mem( 288, 32'h00000000, "mem mem 0x480");
         chk_mem( 289, 32'h00000000, "mem mem 0x484");
         chk_mem( 290, 32'h00000000, "mem mem 0x488");
         chk_mem( 291, 32'h00000000, "mem mem 0x48c");
         chk_mem( 292, 32'h00000000, "mem mem 0x490");
         chk_mem( 293, 32'h00000000, "mem mem 0x494");
         chk_mem( 294, 32'h00000000, "mem mem 0x498");
         chk_mem( 295, 32'h00000000, "mem mem 0x49c");
         chk_mem( 296, 32'h00000000, "mem mem 0x4a0");
         chk_mem( 297, 32'h00000000, "mem mem 0x4a4");
         chk_mem( 298, 32'h00000000, "mem mem 0x4a8");
         chk_mem( 299, 32'h00000000, "mem mem 0x4ac");
         chk_mem( 300, 32'h00000000, "mem mem 0x4b0");
         chk_mem( 301, 32'h00000000, "mem mem 0x4b4");
         chk_mem( 302, 32'h00000000, "mem mem 0x4b8");
         chk_mem( 303, 32'h00000000, "mem mem 0x4bc");
         chk_mem( 304, 32'h00000000, "mem mem 0x4c0");
         chk_mem( 305, 32'h00000000, "mem mem 0x4c4");
         chk_mem( 306, 32'h00000000, "mem mem 0x4c8");
         chk_mem( 307, 32'h00000000, "mem mem 0x4cc");
         chk_mem( 308, 32'h00000000, "mem mem 0x4d0");
         chk_mem( 309, 32'h00000000, "mem mem 0x4d4");
         chk_mem( 310, 32'h00000000, "mem mem 0x4d8");
         chk_mem( 311, 32'h00000000, "mem mem 0x4dc");
         chk_mem( 312, 32'h00000000, "mem mem 0x4e0");
         chk_mem( 313, 32'h00000000, "mem mem 0x4e4");
         chk_mem( 314, 32'h00000000, "mem mem 0x4e8");
         chk_mem( 315, 32'h00000000, "mem mem 0x4ec");
         chk_mem( 316, 32'h12345678, "mem mem 0x4f0");
         chk_mem( 317, 32'h00000000, "mem mem 0x4f4");
         chk_mem( 318, 32'h000000a5, "mem mem 0x4f8");
         chk_mem( 319, 32'h00000000, "mem mem 0x4fc");
         chk_mem( 320, 32'h12345678, "mem mem 0x500");
         chk_mem( 321, 32'h80000080, "mem mem 0x504");
         chk_mem( 322, 32'h78787878, "mem mem 0x508");
         chk_mem( 323, 32'h5678ccdd, "mem mem 0x50c");
         chk_mem( 324, 32'h00000000, "mem mem 0x510");
         chk_mem( 325, 32'h00000000, "mem mem 0x514");
         chk_mem( 326, 32'h00000000, "mem mem 0x518");
         chk_mem( 327, 32'h00000000, "mem mem 0x51c");
         chk_mem( 328, 32'h00000000, "mem mem 0x520");
         chk_mem( 329, 32'h00000000, "mem mem 0x524");
         chk_mem( 330, 32'h00000000, "mem mem 0x528");
         chk_mem( 331, 32'h00000000, "mem mem 0x52c");
         chk_mem( 332, 32'h00000000, "mem mem 0x530");
         chk_mem( 333, 32'h00000000, "mem mem 0x534");
         chk_mem( 334, 32'h00000000, "mem mem 0x538");
         chk_mem( 335, 32'h00000000, "mem mem 0x53c");
         chk_int(ops, 48, "mem retired instruction count");
      end
   endtask

   task check_csr;
      begin
         chk_reg(6'd0 , 32'h00000000, "csr x00");
         chk_reg(6'd1 , 32'h0000a5a5, "csr x01");
         chk_reg(6'd2 , 32'h0000a5a5, "csr x02");
         chk_reg(6'd3 , 32'h00005a5a, "csr x03");
         chk_reg(6'd4 , 32'h0000ffff, "csr x04");
         chk_reg(6'd5 , 32'h0000ff00, "csr x05");
         chk_reg(6'd6 , 32'h000000ff, "csr x06");
         chk_reg(6'd7 , 32'h0000001f, "csr x07");
         chk_reg(6'd8 , 32'h0000001e, "csr x08");
         chk_reg(6'd9 , 32'h00000040, "csr x09");
         chk_reg(6'd10, 32'h00000040, "csr x10");
         chk_reg(6'd11, 32'h11112220, "csr x11");
         chk_reg(6'd12, 32'h11112220, "csr x12");
         chk_reg(6'd13, 32'h33334444, "csr x13");
         chk_reg(6'd14, 32'h33334444, "csr x14");
         chk_reg(6'd15, 32'h00000000, "csr x15");
         chk_reg(6'd16, 32'h00000008, "csr x16");
         chk_reg(6'd17, 32'h00001808, "csr x17");
         chk_reg(6'd18, 32'h00001800, "csr x18");
         chk_reg(6'd19, 32'h8000000b, "csr x19");
         chk_reg(6'd20, 32'h8000000b, "csr x20");
         chk_reg(6'd21, 32'h00000004, "csr x21");
         chk_reg(6'd22, 32'h00000004, "csr x22");
         chk_reg(6'd23, 32'h0000001e, "csr x23");
         chk_reg(6'd24, 32'h00000040, "csr x24");
         chk_reg(6'd25, 32'h00000000, "csr x25");
         chk_reg(6'd26, 32'h00000000, "csr x26");
         chk_reg(6'd27, 32'h00000000, "csr x27");
         chk_reg(6'd28, 32'h00000000, "csr x28");
         chk_reg(6'd29, 32'h00000000, "csr x29");
         chk_reg(6'd30, 32'h00000000, "csr x30");
         chk_reg(6'd31, 32'h90000000, "csr x31");
         chk_reg(6'd32, 32'h00000040, "csr mscratch");
         chk_reg(6'd33, 32'h00000040, "csr mtvec");
         chk_reg(6'd34, 32'h11112220, "csr mepc");
         chk_reg(6'd35, 32'h33334444, "csr mtval");
         chk_mem( 256, 32'h0000a5a5, "csr mem 0x400");
         chk_mem( 257, 32'h0000001e, "csr mem 0x404");
         chk_mem( 258, 32'h8000000b, "csr mem 0x408");
         chk_mem( 259, 32'h00001808, "csr mem 0x40c");
         chk_mem( 260, 32'h00000000, "csr mem 0x410");
         chk_mem( 261, 32'h00000000, "csr mem 0x414");
         chk_mem( 262, 32'h00000000, "csr mem 0x418");
         chk_mem( 263, 32'h00000000, "csr mem 0x41c");
         chk_mem( 264, 32'h00000000, "csr mem 0x420");
         chk_mem( 265, 32'h00000000, "csr mem 0x424");
         chk_mem( 266, 32'h00000000, "csr mem 0x428");
         chk_mem( 267, 32'h00000000, "csr mem 0x42c");
         chk_mem( 268, 32'h00000000, "csr mem 0x430");
         chk_mem( 269, 32'h00000000, "csr mem 0x434");
         chk_mem( 270, 32'h00000000, "csr mem 0x438");
         chk_mem( 271, 32'h00000000, "csr mem 0x43c");
         chk_mem( 272, 32'h00000000, "csr mem 0x440");
         chk_mem( 273, 32'h00000000, "csr mem 0x444");
         chk_mem( 274, 32'h00000000, "csr mem 0x448");
         chk_mem( 275, 32'h00000000, "csr mem 0x44c");
         chk_mem( 276, 32'h00000000, "csr mem 0x450");
         chk_mem( 277, 32'h00000000, "csr mem 0x454");
         chk_mem( 278, 32'h00000000, "csr mem 0x458");
         chk_mem( 279, 32'h00000000, "csr mem 0x45c");
         chk_mem( 280, 32'h00000000, "csr mem 0x460");
         chk_mem( 281, 32'h00000000, "csr mem 0x464");
         chk_mem( 282, 32'h00000000, "csr mem 0x468");
         chk_mem( 283, 32'h00000000, "csr mem 0x46c");
         chk_mem( 284, 32'h00000000, "csr mem 0x470");
         chk_mem( 285, 32'h00000000, "csr mem 0x474");
         chk_mem( 286, 32'h00000000, "csr mem 0x478");
         chk_mem( 287, 32'h00000000, "csr mem 0x47c");
         chk_mem( 288, 32'h00000000, "csr mem 0x480");
         chk_mem( 289, 32'h00000000, "csr mem 0x484");
         chk_mem( 290, 32'h00000000, "csr mem 0x488");
         chk_mem( 291, 32'h00000000, "csr mem 0x48c");
         chk_mem( 292, 32'h00000000, "csr mem 0x490");
         chk_mem( 293, 32'h00000000, "csr mem 0x494");
         chk_mem( 294, 32'h00000000, "csr mem 0x498");
         chk_mem( 295, 32'h00000000, "csr mem 0x49c");
         chk_mem( 296, 32'h00000000, "csr mem 0x4a0");
         chk_mem( 297, 32'h00000000, "csr mem 0x4a4");
         chk_mem( 298, 32'h00000000, "csr mem 0x4a8");
         chk_mem( 299, 32'h00000000, "csr mem 0x4ac");
         chk_mem( 300, 32'h00000000, "csr mem 0x4b0");
         chk_mem( 301, 32'h00000000, "csr mem 0x4b4");
         chk_mem( 302, 32'h00000000, "csr mem 0x4b8");
         chk_mem( 303, 32'h00000000, "csr mem 0x4bc");
         chk_mem( 304, 32'h00000000, "csr mem 0x4c0");
         chk_mem( 305, 32'h00000000, "csr mem 0x4c4");
         chk_mem( 306, 32'h00000000, "csr mem 0x4c8");
         chk_mem( 307, 32'h00000000, "csr mem 0x4cc");
         chk_mem( 308, 32'h00000000, "csr mem 0x4d0");
         chk_mem( 309, 32'h00000000, "csr mem 0x4d4");
         chk_mem( 310, 32'h00000000, "csr mem 0x4d8");
         chk_mem( 311, 32'h00000000, "csr mem 0x4dc");
         chk_mem( 312, 32'h00000000, "csr mem 0x4e0");
         chk_mem( 313, 32'h00000000, "csr mem 0x4e4");
         chk_mem( 314, 32'h00000000, "csr mem 0x4e8");
         chk_mem( 315, 32'h00000000, "csr mem 0x4ec");
         chk_mem( 316, 32'h00000000, "csr mem 0x4f0");
         chk_mem( 317, 32'h00000000, "csr mem 0x4f4");
         chk_mem( 318, 32'h00000000, "csr mem 0x4f8");
         chk_mem( 319, 32'h00000000, "csr mem 0x4fc");
         chk_mem( 320, 32'h00000000, "csr mem 0x500");
         chk_mem( 321, 32'h00000000, "csr mem 0x504");
         chk_mem( 322, 32'h00000000, "csr mem 0x508");
         chk_mem( 323, 32'h00000000, "csr mem 0x50c");
         chk_mem( 324, 32'h00000000, "csr mem 0x510");
         chk_mem( 325, 32'h00000000, "csr mem 0x514");
         chk_mem( 326, 32'h00000000, "csr mem 0x518");
         chk_mem( 327, 32'h00000000, "csr mem 0x51c");
         chk_mem( 328, 32'h00000000, "csr mem 0x520");
         chk_mem( 329, 32'h00000000, "csr mem 0x524");
         chk_mem( 330, 32'h00000000, "csr mem 0x528");
         chk_mem( 331, 32'h00000000, "csr mem 0x52c");
         chk_mem( 332, 32'h00000000, "csr mem 0x530");
         chk_mem( 333, 32'h00000000, "csr mem 0x534");
         chk_mem( 334, 32'h00000000, "csr mem 0x538");
         chk_mem( 335, 32'h00000000, "csr mem 0x53c");
         chk_int(ops, 49, "csr retired instruction count");
      end
   endtask

   task check_trap;
      begin
         chk_reg(6'd0 , 32'h00000000, "trap x00");
         chk_reg(6'd1 , 32'h000000b4, "trap x01");
         chk_reg(6'd2 , 32'h00000000, "trap x02");
         chk_reg(6'd3 , 32'h00000001, "trap x03");
         chk_reg(6'd4 , 32'h00000002, "trap x04");
         chk_reg(6'd5 , 32'h00000502, "trap x05");
         chk_reg(6'd6 , 32'hcafebabe, "trap x06");
         chk_reg(6'd7 , 32'h00000003, "trap x07");
         chk_reg(6'd8 , 32'h00000501, "trap x08");
         chk_reg(6'd9 , 32'h00000000, "trap x09");
         chk_reg(6'd10, 32'h00000004, "trap x10");
         chk_reg(6'd11, 32'h00000503, "trap x11");
         chk_reg(6'd12, 32'h00000005, "trap x12");
         chk_reg(6'd13, 32'h00000000, "trap x13");
         chk_reg(6'd14, 32'h00000000, "trap x14");
         chk_reg(6'd15, 32'h00000000, "trap x15");
         chk_reg(6'd16, 32'h00000008, "trap x16");
         chk_reg(6'd17, 32'h00000000, "trap x17");
         chk_reg(6'd18, 32'h00000000, "trap x18");
         chk_reg(6'd19, 32'h00000000, "trap x19");
         chk_reg(6'd20, 32'h00000006, "trap x20");
         chk_reg(6'd21, 32'h00000068, "trap x21");
         chk_reg(6'd22, 32'h0000001e, "trap x22");
         chk_reg(6'd23, 32'h00000158, "trap x23");
         chk_reg(6'd24, 32'h00000f06, "trap x24");
         chk_reg(6'd25, 32'h00007800, "trap x25");
         chk_reg(6'd26, 32'h00000503, "trap x26");
         chk_reg(6'd27, 32'h00001800, "trap x27");
         chk_reg(6'd28, 32'h00001808, "trap x28");
         chk_reg(6'd29, 32'h00000000, "trap x29");
         chk_reg(6'd30, 32'h00000000, "trap x30");
         chk_reg(6'd31, 32'h90000000, "trap x31");
         chk_reg(6'd32, 32'h00000000, "trap mscratch");
         chk_reg(6'd33, 32'h000000b4, "trap mtvec");
         chk_reg(6'd34, 32'h00000068, "trap mepc");
         chk_reg(6'd35, 32'h00000503, "trap mtval");
         chk_mem( 256, 32'h00000000, "trap mem 0x400");
         chk_mem( 257, 32'h00000000, "trap mem 0x404");
         chk_mem( 258, 32'h00000000, "trap mem 0x408");
         chk_mem( 259, 32'h00000000, "trap mem 0x40c");
         chk_mem( 260, 32'h00000000, "trap mem 0x410");
         chk_mem( 261, 32'h00000000, "trap mem 0x414");
         chk_mem( 262, 32'h00000000, "trap mem 0x418");
         chk_mem( 263, 32'h00000000, "trap mem 0x41c");
         chk_mem( 264, 32'h00000000, "trap mem 0x420");
         chk_mem( 265, 32'h00000000, "trap mem 0x424");
         chk_mem( 266, 32'h00000000, "trap mem 0x428");
         chk_mem( 267, 32'h00000000, "trap mem 0x42c");
         chk_mem( 268, 32'h00000000, "trap mem 0x430");
         chk_mem( 269, 32'h00000000, "trap mem 0x434");
         chk_mem( 270, 32'h00000000, "trap mem 0x438");
         chk_mem( 271, 32'h00000000, "trap mem 0x43c");
         chk_mem( 272, 32'h00000000, "trap mem 0x440");
         chk_mem( 273, 32'h00000000, "trap mem 0x444");
         chk_mem( 274, 32'h00000000, "trap mem 0x448");
         chk_mem( 275, 32'h00000000, "trap mem 0x44c");
         chk_mem( 276, 32'h00000000, "trap mem 0x450");
         chk_mem( 277, 32'h00000000, "trap mem 0x454");
         chk_mem( 278, 32'h00000000, "trap mem 0x458");
         chk_mem( 279, 32'h00000000, "trap mem 0x45c");
         chk_mem( 280, 32'h00000000, "trap mem 0x460");
         chk_mem( 281, 32'h00000000, "trap mem 0x464");
         chk_mem( 282, 32'h00000000, "trap mem 0x468");
         chk_mem( 283, 32'h00000000, "trap mem 0x46c");
         chk_mem( 284, 32'h00000000, "trap mem 0x470");
         chk_mem( 285, 32'h00000000, "trap mem 0x474");
         chk_mem( 286, 32'h00000000, "trap mem 0x478");
         chk_mem( 287, 32'h00000000, "trap mem 0x47c");
         chk_mem( 288, 32'h0000001e, "trap mem 0x480");
         chk_mem( 289, 32'h00000158, "trap mem 0x484");
         chk_mem( 290, 32'h00000f06, "trap mem 0x488");
         chk_mem( 291, 32'h00007800, "trap mem 0x48c");
         chk_mem( 292, 32'h00001808, "trap mem 0x490");
         chk_mem( 293, 32'h00000000, "trap mem 0x494");
         chk_mem( 294, 32'h00000000, "trap mem 0x498");
         chk_mem( 295, 32'h00000000, "trap mem 0x49c");
         chk_mem( 296, 32'h00000000, "trap mem 0x4a0");
         chk_mem( 297, 32'h00000000, "trap mem 0x4a4");
         chk_mem( 298, 32'h00000000, "trap mem 0x4a8");
         chk_mem( 299, 32'h00000000, "trap mem 0x4ac");
         chk_mem( 300, 32'h00000000, "trap mem 0x4b0");
         chk_mem( 301, 32'h00000000, "trap mem 0x4b4");
         chk_mem( 302, 32'h00000000, "trap mem 0x4b8");
         chk_mem( 303, 32'h00000000, "trap mem 0x4bc");
         chk_mem( 304, 32'h00000000, "trap mem 0x4c0");
         chk_mem( 305, 32'h00000000, "trap mem 0x4c4");
         chk_mem( 306, 32'h00000000, "trap mem 0x4c8");
         chk_mem( 307, 32'h00000000, "trap mem 0x4cc");
         chk_mem( 308, 32'h00000000, "trap mem 0x4d0");
         chk_mem( 309, 32'h00000000, "trap mem 0x4d4");
         chk_mem( 310, 32'h00000000, "trap mem 0x4d8");
         chk_mem( 311, 32'h00000000, "trap mem 0x4dc");
         chk_mem( 312, 32'h00000000, "trap mem 0x4e0");
         chk_mem( 313, 32'h00000000, "trap mem 0x4e4");
         chk_mem( 314, 32'h00000000, "trap mem 0x4e8");
         chk_mem( 315, 32'h00000000, "trap mem 0x4ec");
         chk_mem( 316, 32'h00000000, "trap mem 0x4f0");
         chk_mem( 317, 32'h00000000, "trap mem 0x4f4");
         chk_mem( 318, 32'h00000000, "trap mem 0x4f8");
         chk_mem( 319, 32'h00000000, "trap mem 0x4fc");
         chk_mem( 320, 32'h00000000, "trap mem 0x500");
         chk_mem( 321, 32'h00000000, "trap mem 0x504");
         chk_mem( 322, 32'h00000000, "trap mem 0x508");
         chk_mem( 323, 32'h00000000, "trap mem 0x50c");
         chk_mem( 324, 32'h00000000, "trap mem 0x510");
         chk_mem( 325, 32'h00000000, "trap mem 0x514");
         chk_mem( 326, 32'h00000000, "trap mem 0x518");
         chk_mem( 327, 32'h00000000, "trap mem 0x51c");
         chk_mem( 328, 32'h00000000, "trap mem 0x520");
         chk_mem( 329, 32'h00000000, "trap mem 0x524");
         chk_mem( 330, 32'h00000000, "trap mem 0x528");
         chk_mem( 331, 32'h00000000, "trap mem 0x52c");
         chk_mem( 332, 32'h00000000, "trap mem 0x530");
         chk_mem( 333, 32'h00000000, "trap mem 0x534");
         chk_mem( 334, 32'h00000000, "trap mem 0x538");
         chk_mem( 335, 32'h00000000, "trap mem 0x53c");
         chk_int(ops, 87, "trap retired instruction count");
      end
   endtask

   task check_irq;
      begin
         chk_reg(6'd0 , 32'h00000000, "irq x00");
         chk_reg(6'd1 , 32'h0000002c, "irq x01");
         chk_reg(6'd2 , 32'h00000080, "irq x02");
         chk_reg(6'd3 , 32'h00000008, "irq x03");
         chk_reg(6'd4 , 32'h80000000, "irq x04");
         chk_reg(6'd5 , 32'h00000000, "irq x05");
         chk_reg(6'd6 , 32'h00000000, "irq x06");
         chk_reg(6'd7 , 32'h00000000, "irq x07");
         chk_reg(6'd8 , 32'h00000000, "irq x08");
         chk_reg(6'd9 , 32'h00000000, "irq x09");
         chk_reg(6'd10, 32'h80000007, "irq x10");
         chk_reg(6'd11, 32'h00000028, "irq x11");
         chk_reg(6'd12, 32'h00001800, "irq x12");
         chk_reg(6'd13, 32'h00000000, "irq x13");
         chk_reg(6'd14, 32'h00000000, "irq x14");
         chk_reg(6'd15, 32'h00000000, "irq x15");
         chk_reg(6'd16, 32'h00000000, "irq x16");
         chk_reg(6'd17, 32'h00000000, "irq x17");
         chk_reg(6'd18, 32'h00000000, "irq x18");
         chk_reg(6'd19, 32'h00000000, "irq x19");
         chk_reg(6'd20, 32'h00000000, "irq x20");
         chk_reg(6'd21, 32'h00000000, "irq x21");
         chk_reg(6'd22, 32'h00000000, "irq x22");
         chk_reg(6'd23, 32'h00000000, "irq x23");
         chk_reg(6'd24, 32'h00000000, "irq x24");
         chk_reg(6'd25, 32'h00000000, "irq x25");
         chk_reg(6'd26, 32'h00000000, "irq x26");
         chk_reg(6'd27, 32'h00000000, "irq x27");
         chk_reg(6'd28, 32'h00000000, "irq x28");
         chk_reg(6'd29, 32'h00000000, "irq x29");
         chk_reg(6'd30, 32'h00000000, "irq x30");
         chk_reg(6'd31, 32'h90000000, "irq x31");
         chk_reg(6'd32, 32'h00000000, "irq mscratch");
         chk_reg(6'd33, 32'h0000002c, "irq mtvec");
         chk_reg(6'd34, 32'h00000028, "irq mepc");
         chk_mem( 256, 32'h00000000, "irq mem 0x400");
         chk_mem( 257, 32'h00000000, "irq mem 0x404");
         chk_mem( 258, 32'h00000000, "irq mem 0x408");
         chk_mem( 259, 32'h00000000, "irq mem 0x40c");
         chk_mem( 260, 32'h00000000, "irq mem 0x410");
         chk_mem( 261, 32'h00000000, "irq mem 0x414");
         chk_mem( 262, 32'h00000000, "irq mem 0x418");
         chk_mem( 263, 32'h00000000, "irq mem 0x41c");
         chk_mem( 264, 32'h00000000, "irq mem 0x420");
         chk_mem( 265, 32'h00000000, "irq mem 0x424");
         chk_mem( 266, 32'h00000000, "irq mem 0x428");
         chk_mem( 267, 32'h00000000, "irq mem 0x42c");
         chk_mem( 268, 32'h00000000, "irq mem 0x430");
         chk_mem( 269, 32'h00000000, "irq mem 0x434");
         chk_mem( 270, 32'h00000000, "irq mem 0x438");
         chk_mem( 271, 32'h00000000, "irq mem 0x43c");
         chk_mem( 272, 32'h00000000, "irq mem 0x440");
         chk_mem( 273, 32'h00000000, "irq mem 0x444");
         chk_mem( 274, 32'h00000000, "irq mem 0x448");
         chk_mem( 275, 32'h00000000, "irq mem 0x44c");
         chk_mem( 276, 32'h00000000, "irq mem 0x450");
         chk_mem( 277, 32'h00000000, "irq mem 0x454");
         chk_mem( 278, 32'h00000000, "irq mem 0x458");
         chk_mem( 279, 32'h00000000, "irq mem 0x45c");
         chk_mem( 280, 32'h00000000, "irq mem 0x460");
         chk_mem( 281, 32'h00000000, "irq mem 0x464");
         chk_mem( 282, 32'h00000000, "irq mem 0x468");
         chk_mem( 283, 32'h00000000, "irq mem 0x46c");
         chk_mem( 284, 32'h00000000, "irq mem 0x470");
         chk_mem( 285, 32'h00000000, "irq mem 0x474");
         chk_mem( 286, 32'h00000000, "irq mem 0x478");
         chk_mem( 287, 32'h00000000, "irq mem 0x47c");
         chk_mem( 288, 32'h80000007, "irq mem 0x480");
         chk_mem( 289, 32'h00000028, "irq mem 0x484");
         chk_mem( 290, 32'h00001800, "irq mem 0x488");
         chk_mem( 291, 32'h00000000, "irq mem 0x48c");
         chk_mem( 292, 32'h00000000, "irq mem 0x490");
         chk_mem( 293, 32'h00000000, "irq mem 0x494");
         chk_mem( 294, 32'h00000000, "irq mem 0x498");
         chk_mem( 295, 32'h00000000, "irq mem 0x49c");
         chk_mem( 296, 32'h00000000, "irq mem 0x4a0");
         chk_mem( 297, 32'h00000000, "irq mem 0x4a4");
         chk_mem( 298, 32'h00000000, "irq mem 0x4a8");
         chk_mem( 299, 32'h00000000, "irq mem 0x4ac");
         chk_mem( 300, 32'h00000000, "irq mem 0x4b0");
         chk_mem( 301, 32'h00000000, "irq mem 0x4b4");
         chk_mem( 302, 32'h00000000, "irq mem 0x4b8");
         chk_mem( 303, 32'h00000000, "irq mem 0x4bc");
         chk_mem( 304, 32'h00000000, "irq mem 0x4c0");
         chk_mem( 305, 32'h00000000, "irq mem 0x4c4");
         chk_mem( 306, 32'h00000000, "irq mem 0x4c8");
         chk_mem( 307, 32'h00000000, "irq mem 0x4cc");
         chk_mem( 308, 32'h00000000, "irq mem 0x4d0");
         chk_mem( 309, 32'h00000000, "irq mem 0x4d4");
         chk_mem( 310, 32'h00000000, "irq mem 0x4d8");
         chk_mem( 311, 32'h00000000, "irq mem 0x4dc");
         chk_mem( 312, 32'h00000000, "irq mem 0x4e0");
         chk_mem( 313, 32'h00000000, "irq mem 0x4e4");
         chk_mem( 314, 32'h00000000, "irq mem 0x4e8");
         chk_mem( 315, 32'h00000000, "irq mem 0x4ec");
         chk_mem( 316, 32'h00000000, "irq mem 0x4f0");
         chk_mem( 317, 32'h00000000, "irq mem 0x4f4");
         chk_mem( 318, 32'h00000000, "irq mem 0x4f8");
         chk_mem( 319, 32'h00000000, "irq mem 0x4fc");
         chk_mem( 320, 32'h00000000, "irq mem 0x500");
         chk_mem( 321, 32'h00000000, "irq mem 0x504");
         chk_mem( 322, 32'h00000000, "irq mem 0x508");
         chk_mem( 323, 32'h00000000, "irq mem 0x50c");
         chk_mem( 324, 32'h00000000, "irq mem 0x510");
         chk_mem( 325, 32'h00000000, "irq mem 0x514");
         chk_mem( 326, 32'h00000000, "irq mem 0x518");
         chk_mem( 327, 32'h00000000, "irq mem 0x51c");
         chk_mem( 328, 32'h00000000, "irq mem 0x520");
         chk_mem( 329, 32'h00000000, "irq mem 0x524");
         chk_mem( 330, 32'h00000000, "irq mem 0x528");
         chk_mem( 331, 32'h00000000, "irq mem 0x52c");
         chk_mem( 332, 32'h00000000, "irq mem 0x530");
         chk_mem( 333, 32'h00000000, "irq mem 0x534");
         chk_mem( 334, 32'h00000000, "irq mem 0x538");
         chk_mem( 335, 32'h00000000, "irq mem 0x53c");
      end
   endtask

   task check_mask;
      begin
         chk_reg(6'd0 , 32'h00000000, "mask x00");
         chk_reg(6'd1 , 32'h00000074, "mask x01");
         chk_reg(6'd2 , 32'h00000080, "mask x02");
         chk_reg(6'd3 , 32'h00000000, "mask x03");
         chk_reg(6'd4 , 32'h80000000, "mask x04");
         chk_reg(6'd5 , 32'h00000028, "mask x05");
         chk_reg(6'd6 , 32'h00000000, "mask x06");
         chk_reg(6'd7 , 32'h00000008, "mask x07");
         chk_reg(6'd8 , 32'h00000028, "mask x08");
         chk_reg(6'd9 , 32'h00000000, "mask x09");
         chk_reg(6'd10, 32'h00000000, "mask x10");
         chk_reg(6'd11, 32'h00000000, "mask x11");
         chk_reg(6'd12, 32'h00000000, "mask x12");
         chk_reg(6'd13, 32'h00001808, "mask x13");
         chk_reg(6'd14, 32'h00000000, "mask x14");
         chk_reg(6'd15, 32'h00000000, "mask x15");
         chk_reg(6'd16, 32'h00000000, "mask x16");
         chk_reg(6'd17, 32'h00000000, "mask x17");
         chk_reg(6'd18, 32'h00000000, "mask x18");
         chk_reg(6'd19, 32'h00000000, "mask x19");
         chk_reg(6'd20, 32'h00000000, "mask x20");
         chk_reg(6'd21, 32'h00000000, "mask x21");
         chk_reg(6'd22, 32'h00000000, "mask x22");
         chk_reg(6'd23, 32'h00000000, "mask x23");
         chk_reg(6'd24, 32'h00000000, "mask x24");
         chk_reg(6'd25, 32'h00000000, "mask x25");
         chk_reg(6'd26, 32'h00000000, "mask x26");
         chk_reg(6'd27, 32'h00000000, "mask x27");
         chk_reg(6'd28, 32'h00000000, "mask x28");
         chk_reg(6'd29, 32'h00000000, "mask x29");
         chk_reg(6'd30, 32'h00000000, "mask x30");
         chk_reg(6'd31, 32'h90000000, "mask x31");
         chk_reg(6'd32, 32'h00000000, "mask mscratch");
         chk_reg(6'd33, 32'h00000074, "mask mtvec");
         chk_reg(6'd34, 32'h00000000, "mask mepc");
         chk_reg(6'd35, 32'h00000000, "mask mtval");
         chk_mem( 256, 32'h00000000, "mask mem 0x400");
         chk_mem( 257, 32'h00000000, "mask mem 0x404");
         chk_mem( 258, 32'h00000000, "mask mem 0x408");
         chk_mem( 259, 32'h00000000, "mask mem 0x40c");
         chk_mem( 260, 32'h00000000, "mask mem 0x410");
         chk_mem( 261, 32'h00000000, "mask mem 0x414");
         chk_mem( 262, 32'h00000000, "mask mem 0x418");
         chk_mem( 263, 32'h00000000, "mask mem 0x41c");
         chk_mem( 264, 32'h00000000, "mask mem 0x420");
         chk_mem( 265, 32'h00000000, "mask mem 0x424");
         chk_mem( 266, 32'h00000000, "mask mem 0x428");
         chk_mem( 267, 32'h00000000, "mask mem 0x42c");
         chk_mem( 268, 32'h00000000, "mask mem 0x430");
         chk_mem( 269, 32'h00000000, "mask mem 0x434");
         chk_mem( 270, 32'h00000000, "mask mem 0x438");
         chk_mem( 271, 32'h00000000, "mask mem 0x43c");
         chk_mem( 272, 32'h00000000, "mask mem 0x440");
         chk_mem( 273, 32'h00000000, "mask mem 0x444");
         chk_mem( 274, 32'h00000000, "mask mem 0x448");
         chk_mem( 275, 32'h00000000, "mask mem 0x44c");
         chk_mem( 276, 32'h00000000, "mask mem 0x450");
         chk_mem( 277, 32'h00000000, "mask mem 0x454");
         chk_mem( 278, 32'h00000000, "mask mem 0x458");
         chk_mem( 279, 32'h00000000, "mask mem 0x45c");
         chk_mem( 280, 32'h00000000, "mask mem 0x460");
         chk_mem( 281, 32'h00000000, "mask mem 0x464");
         chk_mem( 282, 32'h00000000, "mask mem 0x468");
         chk_mem( 283, 32'h00000000, "mask mem 0x46c");
         chk_mem( 284, 32'h00000000, "mask mem 0x470");
         chk_mem( 285, 32'h00000000, "mask mem 0x474");
         chk_mem( 286, 32'h00000000, "mask mem 0x478");
         chk_mem( 287, 32'h00000000, "mask mem 0x47c");
         chk_mem( 288, 32'h00000028, "mask mem 0x480");
         chk_mem( 289, 32'h00000028, "mask mem 0x484");
         chk_mem( 290, 32'h00001808, "mask mem 0x488");
         chk_mem( 291, 32'h00000000, "mask mem 0x48c");
         chk_mem( 292, 32'h00000000, "mask mem 0x490");
         chk_mem( 293, 32'h00000000, "mask mem 0x494");
         chk_mem( 294, 32'h00000000, "mask mem 0x498");
         chk_mem( 295, 32'h00000000, "mask mem 0x49c");
         chk_mem( 296, 32'h00000000, "mask mem 0x4a0");
         chk_mem( 297, 32'h00000000, "mask mem 0x4a4");
         chk_mem( 298, 32'h00000000, "mask mem 0x4a8");
         chk_mem( 299, 32'h00000000, "mask mem 0x4ac");
         chk_mem( 300, 32'h00000000, "mask mem 0x4b0");
         chk_mem( 301, 32'h00000000, "mask mem 0x4b4");
         chk_mem( 302, 32'h00000000, "mask mem 0x4b8");
         chk_mem( 303, 32'h00000000, "mask mem 0x4bc");
         chk_mem( 304, 32'h00000000, "mask mem 0x4c0");
         chk_mem( 305, 32'h00000000, "mask mem 0x4c4");
         chk_mem( 306, 32'h00000000, "mask mem 0x4c8");
         chk_mem( 307, 32'h00000000, "mask mem 0x4cc");
         chk_mem( 308, 32'h00000000, "mask mem 0x4d0");
         chk_mem( 309, 32'h00000000, "mask mem 0x4d4");
         chk_mem( 310, 32'h00000000, "mask mem 0x4d8");
         chk_mem( 311, 32'h00000000, "mask mem 0x4dc");
         chk_mem( 312, 32'h00000000, "mask mem 0x4e0");
         chk_mem( 313, 32'h00000000, "mask mem 0x4e4");
         chk_mem( 314, 32'h00000000, "mask mem 0x4e8");
         chk_mem( 315, 32'h00000000, "mask mem 0x4ec");
         chk_mem( 316, 32'h00000000, "mask mem 0x4f0");
         chk_mem( 317, 32'h00000000, "mask mem 0x4f4");
         chk_mem( 318, 32'h00000000, "mask mem 0x4f8");
         chk_mem( 319, 32'h00000000, "mask mem 0x4fc");
         chk_mem( 320, 32'h00000000, "mask mem 0x500");
         chk_mem( 321, 32'h00000000, "mask mem 0x504");
         chk_mem( 322, 32'h00000000, "mask mem 0x508");
         chk_mem( 323, 32'h00000000, "mask mem 0x50c");
         chk_mem( 324, 32'h00000000, "mask mem 0x510");
         chk_mem( 325, 32'h00000000, "mask mem 0x514");
         chk_mem( 326, 32'h00000000, "mask mem 0x518");
         chk_mem( 327, 32'h00000000, "mask mem 0x51c");
         chk_mem( 328, 32'h00000000, "mask mem 0x520");
         chk_mem( 329, 32'h00000000, "mask mem 0x524");
         chk_mem( 330, 32'h00000000, "mask mem 0x528");
         chk_mem( 331, 32'h00000000, "mask mem 0x52c");
         chk_mem( 332, 32'h00000000, "mask mem 0x530");
         chk_mem( 333, 32'h00000000, "mask mem 0x534");
         chk_mem( 334, 32'h00000000, "mask mem 0x538");
         chk_mem( 335, 32'h00000000, "mask mem 0x53c");
         chk_int(ops, 263, "mask retired instruction count");
      end
   endtask

   task check_work;
      begin
         chk_reg(6'd0 , 32'h00000000, "work x00");
         chk_reg(6'd1 , 32'h0000028a, "work x01");
         chk_reg(6'd2 , 32'h0000000d, "work x02");
         chk_reg(6'd3 , 32'h0000000d, "work x03");
         chk_reg(6'd4 , 32'h000000c0, "work x04");
         chk_reg(6'd5 , 32'h00000090, "work x05");
         chk_reg(6'd6 , 32'h00000000, "work x06");
         chk_reg(6'd7 , 32'h00000001, "work x07");
         chk_reg(6'd8 , 32'h00000404, "work x08");
         chk_reg(6'd9 , 32'h00000000, "work x09");
         chk_reg(6'd10, 32'h00000000, "work x10");
         chk_reg(6'd11, 32'h00000000, "work x11");
         chk_reg(6'd12, 32'h00000000, "work x12");
         chk_reg(6'd13, 32'h00000000, "work x13");
         chk_reg(6'd14, 32'h00000000, "work x14");
         chk_reg(6'd15, 32'h00000000, "work x15");
         chk_reg(6'd16, 32'h00000000, "work x16");
         chk_reg(6'd17, 32'h00000000, "work x17");
         chk_reg(6'd18, 32'h00000000, "work x18");
         chk_reg(6'd19, 32'h00000000, "work x19");
         chk_reg(6'd20, 32'h00000000, "work x20");
         chk_reg(6'd21, 32'h00000000, "work x21");
         chk_reg(6'd22, 32'h00000000, "work x22");
         chk_reg(6'd23, 32'h00000000, "work x23");
         chk_reg(6'd24, 32'h00000000, "work x24");
         chk_reg(6'd25, 32'h00000000, "work x25");
         chk_reg(6'd26, 32'h00000000, "work x26");
         chk_reg(6'd27, 32'h00000000, "work x27");
         chk_reg(6'd28, 32'h00000000, "work x28");
         chk_reg(6'd29, 32'h00000000, "work x29");
         chk_reg(6'd30, 32'h00000000, "work x30");
         chk_reg(6'd31, 32'h90000000, "work x31");
         chk_reg(6'd32, 32'h00000000, "work mscratch");
         chk_reg(6'd33, 32'h00000000, "work mtvec");
         chk_reg(6'd34, 32'h00000000, "work mepc");
         chk_reg(6'd35, 32'h00000000, "work mtval");
         chk_mem( 256, 32'h0000028a, "work mem 0x400");
         chk_mem( 257, 32'h0000000d, "work mem 0x404");
         chk_mem( 258, 32'h00000000, "work mem 0x408");
         chk_mem( 259, 32'h00000000, "work mem 0x40c");
         chk_mem( 260, 32'h00000000, "work mem 0x410");
         chk_mem( 261, 32'h00000000, "work mem 0x414");
         chk_mem( 262, 32'h00000000, "work mem 0x418");
         chk_mem( 263, 32'h00000000, "work mem 0x41c");
         chk_mem( 264, 32'h00000090, "work mem 0x420");
         chk_mem( 265, 32'h00000000, "work mem 0x424");
         chk_mem( 266, 32'h00000000, "work mem 0x428");
         chk_mem( 267, 32'h00000000, "work mem 0x42c");
         chk_mem( 268, 32'h00000000, "work mem 0x430");
         chk_mem( 269, 32'h00000000, "work mem 0x434");
         chk_mem( 270, 32'h00000000, "work mem 0x438");
         chk_mem( 271, 32'h00000000, "work mem 0x43c");
         chk_mem( 272, 32'h00000000, "work mem 0x440");
         chk_mem( 273, 32'h00000000, "work mem 0x444");
         chk_mem( 274, 32'h00000000, "work mem 0x448");
         chk_mem( 275, 32'h00000000, "work mem 0x44c");
         chk_mem( 276, 32'h00000000, "work mem 0x450");
         chk_mem( 277, 32'h00000000, "work mem 0x454");
         chk_mem( 278, 32'h00000000, "work mem 0x458");
         chk_mem( 279, 32'h00000000, "work mem 0x45c");
         chk_mem( 280, 32'h00000000, "work mem 0x460");
         chk_mem( 281, 32'h00000000, "work mem 0x464");
         chk_mem( 282, 32'h00000000, "work mem 0x468");
         chk_mem( 283, 32'h00000000, "work mem 0x46c");
         chk_mem( 284, 32'h00000000, "work mem 0x470");
         chk_mem( 285, 32'h00000000, "work mem 0x474");
         chk_mem( 286, 32'h00000000, "work mem 0x478");
         chk_mem( 287, 32'h00000000, "work mem 0x47c");
         chk_mem( 288, 32'h00000000, "work mem 0x480");
         chk_mem( 289, 32'h00000000, "work mem 0x484");
         chk_mem( 290, 32'h00000000, "work mem 0x488");
         chk_mem( 291, 32'h00000000, "work mem 0x48c");
         chk_mem( 292, 32'h00000000, "work mem 0x490");
         chk_mem( 293, 32'h00000000, "work mem 0x494");
         chk_mem( 294, 32'h00000000, "work mem 0x498");
         chk_mem( 295, 32'h00000000, "work mem 0x49c");
         chk_mem( 296, 32'h00000000, "work mem 0x4a0");
         chk_mem( 297, 32'h00000000, "work mem 0x4a4");
         chk_mem( 298, 32'h00000000, "work mem 0x4a8");
         chk_mem( 299, 32'h00000000, "work mem 0x4ac");
         chk_mem( 300, 32'h00000000, "work mem 0x4b0");
         chk_mem( 301, 32'h00000000, "work mem 0x4b4");
         chk_mem( 302, 32'h00000000, "work mem 0x4b8");
         chk_mem( 303, 32'h00000000, "work mem 0x4bc");
         chk_mem( 304, 32'h00000000, "work mem 0x4c0");
         chk_mem( 305, 32'h00000000, "work mem 0x4c4");
         chk_mem( 306, 32'h00000000, "work mem 0x4c8");
         chk_mem( 307, 32'h00000000, "work mem 0x4cc");
         chk_mem( 308, 32'h00000000, "work mem 0x4d0");
         chk_mem( 309, 32'h00000000, "work mem 0x4d4");
         chk_mem( 310, 32'h00000000, "work mem 0x4d8");
         chk_mem( 311, 32'h00000000, "work mem 0x4dc");
         chk_mem( 312, 32'h00000000, "work mem 0x4e0");
         chk_mem( 313, 32'h00000000, "work mem 0x4e4");
         chk_mem( 314, 32'h00000000, "work mem 0x4e8");
         chk_mem( 315, 32'h00000000, "work mem 0x4ec");
         chk_mem( 316, 32'h00000000, "work mem 0x4f0");
         chk_mem( 317, 32'h00000000, "work mem 0x4f4");
         chk_mem( 318, 32'h00000000, "work mem 0x4f8");
         chk_mem( 319, 32'h00000000, "work mem 0x4fc");
         chk_mem( 320, 32'h00000000, "work mem 0x500");
         chk_mem( 321, 32'h00000000, "work mem 0x504");
         chk_mem( 322, 32'h00000000, "work mem 0x508");
         chk_mem( 323, 32'h00000000, "work mem 0x50c");
         chk_mem( 324, 32'h00000000, "work mem 0x510");
         chk_mem( 325, 32'h00000000, "work mem 0x514");
         chk_mem( 326, 32'h00000000, "work mem 0x518");
         chk_mem( 327, 32'h00000000, "work mem 0x51c");
         chk_mem( 328, 32'h00000000, "work mem 0x520");
         chk_mem( 329, 32'h00000000, "work mem 0x524");
         chk_mem( 330, 32'h00000000, "work mem 0x528");
         chk_mem( 331, 32'h00000000, "work mem 0x52c");
         chk_mem( 332, 32'h00000000, "work mem 0x530");
         chk_mem( 333, 32'h00000000, "work mem 0x534");
         chk_mem( 334, 32'h00000000, "work mem 0x538");
         chk_mem( 335, 32'h00000000, "work mem 0x53c");
         chk_int(ops, 300, "work retired instruction count");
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

      load_arith;
      run_prog(0, 1'b1);
      check_arith;

      load_shift;
      run_prog(1, 1'b1);
      check_shift;

      load_branch;
      run_prog(2, 1'b1);
      check_branch;

      load_mem;
      run_prog(3, 1'b1);
      check_mem;

      load_csr;
      run_prog(4, 1'b1);
      check_csr;

      load_trap;
      run_prog(5, 1'b1);
      check_trap;

      load_irq;
      run_prog(6, 1'b0);
      check_irq;

      load_mask;
      run_prog(7, 1'b1);
      check_mask;

      load_work;
      run_prog(8, 1'b1);
      check_work;

                                                  
      if (total_count == 1087)
         $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":%0d,\"passed_count\":%0d}", total_count, pass_count);
                                                
      emit_metrics;
      $finish;
   end

endmodule

`default_nettype wire
