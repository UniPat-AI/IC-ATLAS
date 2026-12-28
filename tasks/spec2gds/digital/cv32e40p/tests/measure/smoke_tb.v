                                                                              
                                             
  
                                                                          
                                                                              
                                                
  
                                                                         
                                                                           
                                                                              
                          
  
                                               
                                                                                
                  
                                                                              

`timescale 1ns/1ps

module smoke_tb;

  localparam integer MEMW           = 4096;                                     
  localparam [31:0]  BOOT_ADDR      = 32'h0000_0200;
  localparam [31:0]  MTVEC_ADDR     = 32'h0000_0100;
  localparam [31:0]  HART_ID        = 32'h0000_002a;
  localparam [31:0]  HALT_ADDR      = 32'h0000_1ffc;
  reg released, first_fetch_seen;
  localparam integer GOLDEN_CHECKS  = 76;
  localparam integer GOLDEN_OPS     = 151;

  integer pass_count;
  integer total_count;
  integer total_op_cycles;
  integer op_count;
  integer i;
  integer cyc;
  integer prog_fail;

  reg clk           = 1'b0;
  reg rst_n         = 1'b0;
  reg fetch_enable  = 1'b0;
  reg halted        = 1'b0;
  reg counting      = 1'b0;

  always #5 clk = ~clk;                                                           

  wire        instr_req;
  wire [31:0] instr_addr;
  wire        data_req;
  wire        data_we;
  wire [ 3:0] data_be;
  wire [31:0] data_addr;
  wire [31:0] data_wdata;
  wire        irq_ack;
  wire [ 4:0] irq_id;
  wire        core_sleep;

  reg         instr_gnt;
  reg         instr_rvalid;
  reg  [31:0] instr_rdata;
  reg         data_gnt;
  reg         data_rvalid;
  reg  [31:0] data_rdata;

  reg [31:0] mem [0:MEMW-1];

  cv32e40p_top dut (
    .clk_i               (clk),
    .rst_ni              (rst_n),
    .pulp_clock_en_i     (1'b0),
    .scan_cg_en_i        (1'b0),
    .boot_addr_i         (BOOT_ADDR),
    .mtvec_addr_i        (MTVEC_ADDR),
    .dm_halt_addr_i      (32'h0000_0000),
    .hart_id_i           (HART_ID),
    .dm_exception_addr_i (32'h0000_0000),
    .instr_req_o         (instr_req),
    .instr_gnt_i         (instr_gnt),
    .instr_rvalid_i      (instr_rvalid),
    .instr_addr_o        (instr_addr),
    .instr_rdata_i       (instr_rdata),
    .data_req_o          (data_req),
    .data_gnt_i          (data_gnt),
    .data_rvalid_i       (data_rvalid),
    .data_we_o           (data_we),
    .data_be_o           (data_be),
    .data_addr_o         (data_addr),
    .data_wdata_o        (data_wdata),
    .data_rdata_i        (data_rdata),
    .irq_i               (32'h0000_0000),
    .irq_ack_o           (irq_ack),
    .irq_id_o            (irq_id),
    .debug_req_i         (1'b0),
    .debug_havereset_o   (),
    .debug_running_o     (),
    .debug_halted_o      (),
    .fetch_enable_i      (fetch_enable),
    .core_sleep_o        (core_sleep));

                                                                       
                                                                         
                                                                
                                                                       
  always @(*) instr_gnt = instr_req;

  always @(posedge clk) begin
    instr_rvalid <= instr_req & instr_gnt;
    if (!rst_n) begin
      released <= 1'b0;
      first_fetch_seen <= 1'b0;
    end else if (!released) begin
      if (instr_req !== 1'b0 || data_req !== 1'b0) prog_fail <= 1;
      released <= fetch_enable;
    end else if (instr_req && instr_gnt) begin
      if (instr_addr[1:0] !== 2'b00) prog_fail <= 1;
      if (!first_fetch_seen && instr_addr !== BOOT_ADDR) prog_fail <= 1;
      first_fetch_seen <= 1'b1;
    end
    if (instr_req & instr_gnt) instr_rdata <= mem[instr_addr[15:2]];
  end

  always @(*) data_gnt = data_req;

  always @(posedge clk) begin
    data_rvalid <= data_req & data_gnt;
    if (data_req & data_gnt) begin
      data_rdata <= mem[data_addr[15:2]];
      if (data_we) begin
        if (data_be[0]) mem[data_addr[15:2]][ 7: 0] <= data_wdata[ 7: 0];
        if (data_be[1]) mem[data_addr[15:2]][15: 8] <= data_wdata[15: 8];
        if (data_be[2]) mem[data_addr[15:2]][23:16] <= data_wdata[23:16];
        if (data_be[3]) mem[data_addr[15:2]][31:24] <= data_wdata[31:24];
        if (data_addr[31:2] == HALT_ADDR[31:2]) begin
          if (!first_fetch_seen) prog_fail <= 1;
          halted <= 1'b1;
        end
      end
    end
  end

  always @(posedge clk) if (counting && !halted) cyc = cyc + 1;

  task zero_mem;
    begin
      for (i = 0; i < MEMW; i = i + 1) mem[i] = 32'h0000_0000;
    end
  endtask

                                                                       
                                                                         
                                                            
  task run_prog;
    input integer ops;
    begin
      halted       = 1'b0;
      counting     = 1'b0;
      cyc          = 0;
      prog_fail    = 0;
      fetch_enable = 1'b0;
      rst_n        = 1'b0;
      repeat (5) @(negedge clk);
      rst_n        = 1'b1;
      repeat (2) @(negedge clk);
      fetch_enable = 1'b1;
      counting     = 1'b1;
      // R051 permits arbitrary start-up latency. The verifier bounds wall time.
      while (halted !== 1'b1) @(negedge clk);
      if (first_fetch_seen !== 1'b1) prog_fail = 1;
      @(negedge clk);
      counting        = 1'b0;
      fetch_enable    = 1'b0;
      total_op_cycles = total_op_cycles + cyc;
      op_count        = op_count + ops;
    end
  endtask

  task chk;
    input [31:0] a;
    input [31:0] expected;
    begin
      if (mem[a[15:2]] === expected) pass_count = pass_count + 1;
      else $display("MISMATCH addr=%08x expected=%08x got=%08x",
                    a, expected, mem[a[15:2]]);
    end
  endtask

  task chk_halted;
    begin
      if (prog_fail == 0) pass_count = pass_count + 1;
      else $display("MISMATCH program did not reach the halt store");
    end
  endtask

  task run_contract_checks;
    integer saved_cycles, saved_ops;
    begin
      saved_cycles = total_op_cycles;
      saved_ops = op_count;
      zero_mem;
      mem[64] = 32'h34202573;
      mem[65] = 32'h00ab2023;
      mem[66] = 32'h341025f3;
      mem[67] = 32'h00bb2223;
      mem[68] = 32'h008b0b13;
      mem[69] = 32'h001b8b93;
      mem[70] = 32'h00258593;
      mem[71] = 32'h34159073;
      mem[72] = 32'h30200073;
      mem[128] = 32'h00001e37;
      mem[129] = 32'h80000237;
      mem[130] = 32'hfff00193;
      mem[131] = 32'h023242b3;
      mem[132] = 32'h02326333;
      mem[133] = 32'h305e2023;
      mem[134] = 32'h306e2223;
      mem[135] = 32'h400e0b13;
      mem[136] = 32'h00000b93;
      mem[137] = 32'h9c219c01;
      mem[138] = 32'h9c619c41;
      mem[139] = 32'h457e2023;
      mem[140] = 32'h00100393;
      mem[141] = 32'h307e2423;
      mem[142] = 32'h00002fb7;
      mem[143] = 32'hfe7fae23;
      run_prog(0);
      total_op_cycles = saved_cycles;
      op_count = saved_ops;
      chk_halted;
      chk(32'h00001300, 32'h80000000);
      chk(32'h00001304, 32'h00000000);
      chk(32'h00001400, 32'h00000002);
      chk(32'h00001404, 32'h00000224);
      chk(32'h00001408, 32'h00000002);
      chk(32'h0000140c, 32'h00000226);
      chk(32'h00001410, 32'h00000002);
      chk(32'h00001414, 32'h00000228);
      chk(32'h00001418, 32'h00000002);
      chk(32'h0000141c, 32'h0000022a);
      chk(32'h00001440, 32'h00000004);
      chk(32'h00001308, 32'h00000001);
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

                                                            
                                                  
  task load_arith;
    begin
      zero_mem;
      mem[ 128] = 32'h123450b7;              
      mem[ 129] = 32'h67808093;              
      mem[ 130] = 32'hfedcc137;              
      mem[ 131] = 32'ha9810113;              
      mem[ 132] = 32'h002081b3;              
      mem[ 133] = 32'h40208233;              
      mem[ 134] = 32'h0020c2b3;              
      mem[ 135] = 32'h0020e333;              
      mem[ 136] = 32'h0020f3b3;              
      mem[ 137] = 32'h0020a433;              
      mem[ 138] = 32'h0020b4b3;              
      mem[ 139] = 32'h00209533;              
      mem[ 140] = 32'h0020d5b3;              
      mem[ 141] = 32'h4020d633;              
      mem[ 142] = 32'hfff12693;              
      mem[ 143] = 32'hfff13713;              
      mem[ 144] = 32'hfff0c793;              
      mem[ 145] = 32'h7ff0e813;              
      mem[ 146] = 32'h0f00f893;              
      mem[ 147] = 32'h00c09913;              
      mem[ 148] = 32'h00715993;              
      mem[ 149] = 32'h41f15a13;              
      mem[ 150] = 32'h00000a97;              
      mem[ 151] = 32'h00001e37;              
      mem[ 152] = 32'h203e2023;              
      mem[ 153] = 32'h204e2223;              
      mem[ 154] = 32'h205e2423;              
      mem[ 155] = 32'h206e2623;              
      mem[ 156] = 32'h207e2823;              
      mem[ 157] = 32'h208e2a23;              
      mem[ 158] = 32'h209e2c23;              
      mem[ 159] = 32'h20ae2e23;              
      mem[ 160] = 32'h22be2023;              
      mem[ 161] = 32'h22ce2223;              
      mem[ 162] = 32'h22de2423;              
      mem[ 163] = 32'h22ee2623;              
      mem[ 164] = 32'h22fe2823;              
      mem[ 165] = 32'h230e2a23;              
      mem[ 166] = 32'h231e2c23;              
      mem[ 167] = 32'h232e2e23;              
      mem[ 168] = 32'h253e2023;              
      mem[ 169] = 32'h254e2223;              
      mem[ 170] = 32'h255e2423;              
      mem[ 171] = 32'h00002fb7;              
      mem[ 172] = 32'h00100f13;              
      mem[ 173] = 32'hffefae23;              
    end
  endtask

  task check_arith;
    begin
      chk_halted;
      chk(32'h00001200, 32'h11111110);
      chk(32'h00001204, 32'h13579be0);
      chk(32'h00001208, 32'hece8ece0);
      chk(32'h0000120c, 32'hfefcfef8);
      chk(32'h00001210, 32'h12141218);
      chk(32'h00001214, 32'h00000000);
      chk(32'h00001218, 32'h00000001);
      chk(32'h0000121c, 32'h78000000);
      chk(32'h00001220, 32'h00000012);
      chk(32'h00001224, 32'h00000012);
      chk(32'h00001228, 32'h00000001);
      chk(32'h0000122c, 32'h00000001);
      chk(32'h00001230, 32'hedcba987);
      chk(32'h00001234, 32'h123457ff);
      chk(32'h00001238, 32'h00000070);
      chk(32'h0000123c, 32'h45678000);
      chk(32'h00001240, 32'h01fdb975);
      chk(32'h00001244, 32'hffffffff);
      chk(32'h00001248, 32'h00000258);
    end
  endtask

                                                      
                                                  
  task load_cext;
    begin
      zero_mem;
      mem[ 128] = 32'h00001137;              
      mem[ 129] = 32'h44d50800;              
      mem[ 130] = 32'h94aa5565;              
      mem[ 131] = 32'h059285a6;              
      mem[ 132] = 32'h567d8189;              
      mem[ 133] = 32'h8a31860d;              
      mem[ 134] = 32'h8da58d91;              
      mem[ 135] = 32'h8df18dc9;              
      mem[ 136] = 32'h16fd668d;              
      mem[ 137] = 32'h4018c004;              
      mem[ 138] = 32'h5782d03a;              
      mem[ 139] = 32'hc0916105;              
      mem[ 140] = 32'h4481e091;              
      mem[ 141] = 32'h42852019;              
      mem[ 142] = 32'h0751a029;              
      mem[ 143] = 32'h05500813;              
      mem[ 144] = 32'h08938082;              
      mem[ 145] = 32'h00010770;              
      mem[ 146] = 32'h01100913;              
      mem[ 147] = 32'h00001e37;              
      mem[ 148] = 32'h209e2023;              
      mem[ 149] = 32'h20ae2223;              
      mem[ 150] = 32'h20be2423;              
      mem[ 151] = 32'h20ce2623;              
      mem[ 152] = 32'h20de2823;              
      mem[ 153] = 32'h20ee2a23;              
      mem[ 154] = 32'h20fe2c23;              
      mem[ 155] = 32'h210e2e23;              
      mem[ 156] = 32'h231e2023;              
      mem[ 157] = 32'h232e2223;              
      mem[ 158] = 32'h222e2423;              
      mem[ 159] = 32'h228e2623;              
      mem[ 160] = 32'h221e2823;              
      mem[ 161] = 32'h00002fb7;              
      mem[ 162] = 32'h00100f13;              
      mem[ 163] = 32'hffefae23;              
    end
  endtask

  task check_cext;
    begin
      chk_halted;
      chk(32'h00001010, 32'h0000000e);
      chk(32'h00001020, 32'h0000000e);
      chk(32'h00001200, 32'h0000000e);
      chk(32'h00001204, 32'hfffffff9);
      chk(32'h00001208, 32'h00000008);
      chk(32'h0000120c, 32'h0000000c);
      chk(32'h00001210, 32'h00002fff);
      chk(32'h00001214, 32'h00000022);
      chk(32'h00001218, 32'h0000000e);
      chk(32'h0000121c, 32'h00000055);
      chk(32'h00001220, 32'h00000077);
      chk(32'h00001224, 32'h00000011);
      chk(32'h00001228, 32'h00001020);
      chk(32'h0000122c, 32'h00001010);
      chk(32'h00001230, 32'h00000236);
    end
  endtask

                                                               
                                                  
  task load_ldst;
    begin
      zero_mem;
      mem[ 128] = 32'h000010b7;              
      mem[ 129] = 32'haabbd137;              
      mem[ 130] = 32'hcdd10113;              
      mem[ 131] = 32'h1020a023;              
      mem[ 132] = 32'h10008183;              
      mem[ 133] = 32'h10108203;              
      mem[ 134] = 32'h10208283;              
      mem[ 135] = 32'h10308303;              
      mem[ 136] = 32'h1000c383;              
      mem[ 137] = 32'h1030c403;              
      mem[ 138] = 32'h10009483;              
      mem[ 139] = 32'h10209503;              
      mem[ 140] = 32'h1000d583;              
      mem[ 141] = 32'h1020d603;              
      mem[ 142] = 32'h1000a683;              
      mem[ 143] = 32'h05a00713;              
      mem[ 144] = 32'h20e080a3;              
      mem[ 145] = 32'h20e081a3;              
      mem[ 146] = 32'h2000a783;              
      mem[ 147] = 32'hedd00813;              
      mem[ 148] = 32'h31009123;              
      mem[ 149] = 32'h3000a883;              
      mem[ 150] = 32'hf020a023;              
      mem[ 151] = 32'hf000a903;              
      mem[ 152] = 32'h4020a123;              
      mem[ 153] = 32'h4000a983;              
      mem[ 154] = 32'h4040aa03;              
      mem[ 155] = 32'h4020aa83;              
      mem[ 156] = 32'h510091a3;              
      mem[ 157] = 32'h5000ab03;              
      mem[ 158] = 32'h5040ab83;              
      mem[ 159] = 32'h50309c03;              
      mem[ 160] = 32'h6030a023;              
      mem[ 161] = 32'h6040a223;              
      mem[ 162] = 32'h6050a423;              
      mem[ 163] = 32'h6060a623;              
      mem[ 164] = 32'h6070a823;              
      mem[ 165] = 32'h6080aa23;              
      mem[ 166] = 32'h6090ac23;              
      mem[ 167] = 32'h60a0ae23;              
      mem[ 168] = 32'h62b0a023;              
      mem[ 169] = 32'h62c0a223;              
      mem[ 170] = 32'h62d0a423;              
      mem[ 171] = 32'h62f0a623;              
      mem[ 172] = 32'h6310a823;              
      mem[ 173] = 32'h6320aa23;              
      mem[ 174] = 32'h6330ac23;              
      mem[ 175] = 32'h6340ae23;              
      mem[ 176] = 32'h6550a023;              
      mem[ 177] = 32'h6560a223;              
      mem[ 178] = 32'h6570a423;              
      mem[ 179] = 32'h6580a623;              
      mem[ 180] = 32'h00002fb7;              
      mem[ 181] = 32'h00100f13;              
      mem[ 182] = 32'hffefae23;              
    end
  endtask

  task check_ldst;
    begin
      chk_halted;
      chk(32'h00000f00, 32'haabbccdd);
      chk(32'h00001100, 32'haabbccdd);
      chk(32'h00001200, 32'h5a005a00);
      chk(32'h00001300, 32'hfedd0000);
      chk(32'h00001400, 32'hccdd0000);
      chk(32'h00001500, 32'hdd000000);
      chk(32'h00001600, 32'hffffffdd);
      chk(32'h00001604, 32'hffffffcc);
      chk(32'h00001608, 32'hffffffbb);
      chk(32'h0000160c, 32'hffffffaa);
      chk(32'h00001610, 32'h000000dd);
      chk(32'h00001614, 32'h000000aa);
      chk(32'h00001618, 32'hffffccdd);
      chk(32'h0000161c, 32'hffffaabb);
      chk(32'h00001620, 32'h0000ccdd);
      chk(32'h00001624, 32'h0000aabb);
      chk(32'h00001628, 32'haabbccdd);
      chk(32'h0000162c, 32'h5a005a00);
      chk(32'h00001630, 32'hfedd0000);
      chk(32'h00001634, 32'haabbccdd);
      chk(32'h00001638, 32'hccdd0000);
      chk(32'h0000163c, 32'h0000aabb);
      chk(32'h00001640, 32'haabbccdd);
      chk(32'h00001644, 32'hdd000000);
      chk(32'h00001648, 32'h000000fe);
      chk(32'h0000164c, 32'hfffffedd);
    end
  endtask

  initial begin
    pass_count      = 0;
    total_count     = GOLDEN_CHECKS;
    total_op_cycles = 0;
    op_count        = 0;
    instr_gnt       = 1'b0;
    instr_rvalid    = 1'b0;
    instr_rdata     = 32'h0;
    data_gnt        = 1'b0;
    data_rvalid     = 1'b0;
    data_rdata      = 32'h0;
    cyc             = 0;
    prog_fail       = 0;
    zero_mem;

    load_arith;
    run_prog(46);
    check_arith;

    load_cext;
    run_prog(50);
    check_cext;

    load_ldst;
    run_prog(55);
    check_ldst;

    run_contract_checks;
    emit_metrics;
    $finish;
  end

endmodule
