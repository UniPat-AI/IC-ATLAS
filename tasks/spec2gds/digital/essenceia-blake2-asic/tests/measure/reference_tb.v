`timescale 1ns/1ps

                                                                          
                                                                        
                                                  
                                                                               
                                                                           
module reference_tb;
  reg clk = 0, rst_n = 0, ena = 1;
  reg [7:0] ui_in = 0, uio_in = 0;
  wire [7:0] uo_out, uio_out, uio_oe;
  integer pass_count = 0, total_count = 0;
  integer total_op_cycles = 0, op_count = 0;
  integer cycle_count = 0, op_start, got, timeout;
  integer i, block_base, block_offset;
  integer transaction_limit;
  reg [255:0] observed, expected;
  tt_um_essen dut(.*);
  always #5 clk = ~clk;
  always @(posedge clk) cycle_count <= cycle_count + 1;

  task put;
    input [1:0] cmd; input [7:0] data;
    begin
      @(negedge clk); uio_in[0]=0;
      if (cmd != 0)
        while ((uio_out[3] !== 1'b1) && (cycle_count-op_start < transaction_limit))
          @(negedge clk);
      ui_in=data; uio_in[2:0]={cmd,1'b1};
    end
  endtask
  task idle;
    begin @(negedge clk); ui_in=0; uio_in[2:0]=0; end
  endtask
  task configure;
    input [5:0] nn; input [63:0] ll; integer j;
    begin
      put(0,0); put(0,{2'b00,nn});
      for(j=0;j<8;j=j+1) put(0,ll[j*8 +: 8]);
    end
  endtask
  task wait_ready;
    begin
      idle;
      while ((uio_out[3] !== 1'b1) && (cycle_count-op_start < transaction_limit)) @(posedge clk);
    end
  endtask
  task send_pattern_blocks;
    input integer length;
    integer padded_length;
    reg [1:0] cmd;
    begin
      padded_length=((length+63)/64)*64;
      for(block_base=0;block_base<padded_length;block_base=block_base+64) begin
        if(block_base!=0) wait_ready;
        for(block_offset=0;block_offset<64;block_offset=block_offset+1) begin
          i=block_base+block_offset;
          if(i==0) cmd=2'b01;
          else if(i==length-1) cmd=2'b11;
          else cmd=2'b10;
          put(cmd,(i<length) ? i[7:0] : 8'h00);
        end
      end
      idle;
    end
  endtask
  task collect;
    input integer nn; input [255:0] exp;
                                                
    reg [8*40:1] functional_group;
                                              
    begin
      got=-1; timeout=0; observed=0; expected=exp;
      while((got<nn)&&(cycle_count-op_start < transaction_limit)) begin
        @(posedge clk);
        if(uio_out[7]) begin
          if(got>=0) observed[255-got*8 -: 8]=uo_out;
          got=got+1;
        end
        timeout=timeout+1;
      end
      total_count=total_count+1; op_count=op_count+1;
      total_op_cycles=total_op_cycles+(cycle_count-op_start+1);
      if((got==nn)&&(observed===expected))
        pass_count=pass_count+1;
      else $display("mismatch nn=%0d got=%0d observed=%064h expected=%064h",nn,got,observed,expected);
                                                  
      case (total_count)
        1: functional_group = "F01_rfc_abc";
        2, 3: functional_group = "F02_short_digest_lengths";
        4, 5: functional_group = "F03_single_block_boundary";
        6, 7, 8: functional_group = "F04_multiblock_boundaries";
        default: functional_group = "UNKNOWN";
      endcase
      $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"operation_%0d\",\"passed\":%0s}", functional_group, total_count, ((got==nn)&&(observed===expected)) ? "true" : "false");
                                                
      idle; repeat(3) @(posedge clk);
    end
  endtask
  task run_pattern;
    input integer length; input [5:0] nn; input [255:0] exp;
    begin
      transaction_limit=1024+65536*((length+63)/64)+256*nn;
      op_start=cycle_count+1;
      configure(nn,length);
      send_pattern_blocks(length);
      collect(nn,exp);
    end
  endtask
  task run_abc;
    begin
      transaction_limit=1024+65536+256*32;
      op_start=cycle_count+1; configure(32,3);
      put(1,8'h61); put(2,8'h62); put(3,8'h63);
      repeat(61) put(2,0); idle;
      collect(32,256'h508c5e8c327c14e2e1a72ba34eeb452f37458b209ed63a294d999b4c86675982);
    end
  endtask

  initial begin
    repeat(4) @(posedge clk); @(negedge clk); rst_n=1; uio_in[5:4]=0;
    repeat(2) @(posedge clk);
    run_abc;
    run_pattern(2,1,256'hc600000000000000000000000000000000000000000000000000000000000000);
    run_pattern(3,32,256'he8f91c6ef232a041452ab0e149070cdd7dd1769e75b3a5921be37876c45c9900);
    run_pattern(63,16,256'h4006430a2d313751a9ece24fccb52de500000000000000000000000000000000);
    run_pattern(64,32,256'h56f34e8b96557e90c1f24b52d0c89d51086acf1b00f634cf1dde9233b8eaaa3e);
    run_pattern(65,20,256'h20eb8eee0c703a44779298f35f92da38f2b4f0bf000000000000000000000000);
    run_pattern(128,28,256'h784e4d4a1465f11253d1812c9c865c99581656086f4f2b7ee7ffdbb600000000);
    run_pattern(129,8,256'h82c3c37215bb205a000000000000000000000000000000000000000000000000);
    $display("IC_ATLAS_METRIC=pass_count=%0d",pass_count);
    $display("IC_ATLAS_METRIC=total_count=%0d",total_count);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d",total_op_cycles);
    $display("IC_ATLAS_METRIC=op_count=%0d",op_count);
                                                
    $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":%0d,\"passed_count\":%0d}",total_count,pass_count);
                                              
    if(pass_count!=total_count) $fatal(1,"BLAKE2s directed mismatch");
    $finish;
  end
endmodule
