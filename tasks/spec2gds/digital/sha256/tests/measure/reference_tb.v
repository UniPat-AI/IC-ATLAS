                                                                        
                                                                    
  
                                         
                                                                      
                                                                  
                                 
                                                                    
                                                                      
                                                                      
                                                                         
                                                                
                                                                  
                                                                         
                                                                       
                                                                        
                                             
  
                                             
                                                                                                    
                                                              
                                                    
                                                                                                                    
                                                                                    
                                                                                                  
                                                                                                                                                                                                                                                                                            
                                                                                                                                                                                                                                                                                                                                                                            
                                                                            
                                    
                                                                                                    
                                                                                                
  
                                                                         
                                                                         
                                                                     
                                                                        
                                                                      
                                                                 
  
                                                                        
                                                                      
                                                                        
                                                                       
                                                                       
                                        
  
                                                           
                                                                 
                                                                      
                                                                
                                                                     
                                                                         
                                                                         
                                                                       
                                                                       
                                                                         
                                                                       
                                                                   
  
                                                                       
                                                                   
                                              
                                                                        

`timescale 1ns/1ps
`default_nettype wire                                                           

module reference_tb;

  localparam ADDR_NAME0   = 8'h00;
  localparam ADDR_NAME1   = 8'h01;
  localparam ADDR_VERSION = 8'h02;
  localparam ADDR_CTRL    = 8'h08;
  localparam ADDR_STATUS  = 8'h09;
  localparam ADDR_BLOCK0  = 8'h10;
  localparam ADDR_DIGEST0 = 8'h20;

  localparam CORE_NAME0   = 32'h73686132;           
  localparam CORE_NAME1   = 32'h2d323536;           
  localparam CORE_VERSION = 32'h312e3830;           

  localparam LAT_MIN   = 5;                                             
  localparam LAT_MAX   = 80;                                     
  localparam QUIET_CYC = 4;                                                   

  reg           clk;
  reg           reset_n;
  reg           cs;
  reg           we;
  reg  [7 : 0]  address;
  reg  [31 : 0] write_data;
  wire [31 : 0] read_data;
  wire          error;

  integer total, errors, op_count, total_op_cycles, cyc, i, lat, t0;
  reg           err_sticky;
  reg  [31 : 0] rdata;
  reg  [255 : 0] digest, exp, exp2, stab;
  reg  [511 : 0] blk, blk2, saveblk;

  sha256 dut (
    .clk        (clk),
    .reset_n    (reset_n),
    .cs         (cs),
    .we         (we),
    .address    (address),
    .write_data (write_data),
    .read_data  (read_data),
    .error      (error)
  );

  always #5 clk = ~clk;

  always @(posedge clk) cyc = cyc + 1;

                                                                       
  always @(posedge clk)
    begin
      #1;
      if (reset_n === 1'b1 && error !== 1'b0)
        err_sticky = 1'b1;
    end

                                              
  integer functional_sections = 0;
  integer functional_passed = 0;
  integer functional_total_before = 0;
  integer functional_passed_before = 0;
  reg [8*64:1] functional_group;
  reg functional_section_pass;

  task functional_section_begin(input [8*64:1] group_id);
    begin
      functional_group = group_id;
      functional_total_before = (total);
      functional_passed_before = (total - errors);
    end
  endtask

  task functional_section_end;
    begin
      functional_section_pass = (((total) - functional_total_before) > 0) &&
          (((total) - functional_total_before) == ((total - errors) - functional_passed_before));
      functional_sections = functional_sections + 1;
      if (functional_section_pass === 1'b1) functional_passed = functional_passed + 1;
      $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"all_assertions\",\"passed\":%0s}", functional_group, (functional_section_pass === 1'b1) ? "true" : "false");
      $display("IC_ATLAS_FUNCTIONAL_SECTION={\"group_id\":\"%0s\",\"assertion_count\":%0d,\"passed_count\":%0d}", functional_group, (total) - functional_total_before, (total - errors) - functional_passed_before);
    end
  endtask
                                            
  task chk(input cond, input [511 : 0] label, input [255 : 0] phase);
    begin
      total = total + 1;
      if (cond !== 1'b1)
        begin
          errors = errors + 1;
          $display("FAIL [%0d] %0s | %0s (t=%0t cyc=%0d)",
                   total, label, phase, $time, cyc);
        end
    end
  endtask

                                                                        
                                                                    
                                                                         
                                                                        
                                                                     
                                                                     
                                     
                                                                        
  task bus_write(input [7 : 0] a, input [31 : 0] d);
    begin
      address = a; write_data = d; cs = 1'b1; we = 1'b1;
      @(negedge clk);
      cs = 1'b0; we = 1'b0;
    end
  endtask

  task bus_read(input [7 : 0] a);
    begin
      address = a; cs = 1'b1; we = 1'b0;
      #1;
      rdata = read_data;
      @(negedge clk);
      cs = 1'b0;
    end
  endtask

  task bus_idle(input integer n);
    begin
      cs = 1'b0; we = 1'b0;
      for (i = 0; i < n; i = i + 1) @(negedge clk);
    end
  endtask

  task write_block(input [511 : 0] b);
    begin
      for (i = 0; i < 16; i = i + 1)
        bus_write(ADDR_BLOCK0 + i[7:0], b[(15 - i) * 32 +: 32]);
    end
  endtask

  task read_digest;
    begin
      for (i = 0; i < 8; i = i + 1)
        begin
          bus_read(ADDR_DIGEST0 + i[7:0]);
          digest[(7 - i) * 32 +: 32] = rdata;
        end
    end
  endtask

                                                                           
                                                           
  task command_and_wait(input mode, input is_init, input [511 : 0] label);
    begin
      bus_write(ADDR_CTRL, {29'h0, mode, ~is_init, is_init});
      t0 = cyc;
      bus_idle(QUIET_CYC);
      bus_read(ADDR_STATUS);
      chk(rdata === 32'h0, label, "STATUS quiet at cycle 4");
      lat = QUIET_CYC;
      while (rdata !== 32'h3 && lat < LAT_MAX)
        begin
          lat = lat + 1;
          bus_read(ADDR_STATUS);
        end
      chk(rdata === 32'h3 && lat >= LAT_MIN && lat <= LAT_MAX,
          label, "ready&valid in latency window");
      op_count        = op_count + 1;
      total_op_cycles = total_op_cycles + lat;
    end
  endtask

                                                                           
                                                                          
  task do_block(input mode, input is_init, input [511 : 0] b,
                input [255 : 0] e, input [511 : 0] label);
    begin
      write_block(b);
      command_and_wait(mode, is_init, label);
      read_digest();
      if (mode === 1'b0)
        digest[31 : 0] = 32'h0;
      chk(digest === e, label, "digest");
      if (digest !== e)
        $display("    expected %064x\n    got      %064x", e, digest);
    end
  endtask

  task emit_metrics(input integer extra_total, input integer extra_err);
    begin
      $display("IC_ATLAS_METRIC=pass_count=%0d", total - errors);
      $display("IC_ATLAS_METRIC=total_count=%0d", total + extra_total);
      $display("IC_ATLAS_METRIC=errors=%0d", errors + extra_err);
      $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
      $display("IC_ATLAS_METRIC=op_count=%0d", (op_count == 0) ? 1 : op_count);
    end
  endtask

  initial
    begin : watchdog
      #4000000;
      $display("FAIL: global simulation timeout");
      emit_metrics(1, 1);
      $display("Failed");
      $finish;
    end

  initial
    begin : main
      clk = 1'b0; reset_n = 1'b0; cs = 1'b0; we = 1'b0;
      address = 8'h0; write_data = 32'h0;
      total = 0; errors = 0; op_count = 0; total_op_cycles = 0;
      cyc = 0; lat = 0; t0 = 0; err_sticky = 1'b0;
      rdata = 32'h0; digest = 256'h0; exp = 256'h0; exp2 = 256'h0;
      stab = 256'h0; blk = 512'h0; blk2 = 512'h0; saveblk = 512'h0;

                                                  
      functional_section_begin("F01_reset");
                                                
                                                                         
      bus_idle(4);
      bus_read(ADDR_STATUS);  chk(rdata === 32'h0, "reset held", "STATUS reads 0");
      bus_read(ADDR_CTRL);    chk(rdata === 32'h4, "reset held", "CTRL reads mode=SHA-256");
      bus_read(ADDR_DIGEST0); chk(rdata === 32'h0, "reset held", "DIGEST0 reads 0");
      bus_read(ADDR_BLOCK0);  chk(rdata === 32'h0, "reset held", "BLOCK0 reads 0");
      bus_read(ADDR_NAME0);   chk(rdata === CORE_NAME0,   "reset held", "NAME0");
      bus_read(ADDR_NAME1);   chk(rdata === CORE_NAME1,   "reset held", "NAME1");
      bus_read(ADDR_VERSION); chk(rdata === CORE_VERSION, "reset held", "VERSION");

                                                  
      functional_section_end;
      functional_section_begin("F02_read_decode");
                                                
                                                                         
      reset_n = 1'b1;
      bus_idle(2);
      bus_read(ADDR_STATUS);
      chk(rdata === 32'h1, "post-reset", "ready=1 valid=0");
      cs = 1'b0; we = 1'b0; address = ADDR_NAME0; #1;
      chk(read_data === 32'h0, "idle bus", "read_data is 0 while cs=0");
      bus_idle(1);
      address = ADDR_NAME0; write_data = 32'h0; cs = 1'b1; we = 1'b1; #1;
      chk(read_data === 32'h0, "write cycle", "read_data is 0 while we=1");
      @(negedge clk); cs = 1'b0; we = 1'b0;
      bus_read(8'h03); chk(rdata === 32'h0, "unmapped 0x03", "reads 0");
      bus_read(8'h0a); chk(rdata === 32'h0, "unmapped 0x0a", "reads 0");
      bus_read(8'h40); chk(rdata === 32'h0, "unmapped 0x40", "reads 0");
      bus_read(8'hff); chk(rdata === 32'h0, "unmapped 0xff", "reads 0");

                                                  
      functional_section_end;
      functional_section_begin("F03_block_registers");
                                                
                                                                         
      for (i = 0; i < 16; i = i + 1)
        saveblk[(15 - i) * 32 +: 32] = 32'h5a5a0000 + i;
      write_block(saveblk);
      for (i = 0; i < 16; i = i + 1)
        begin
          bus_read(ADDR_BLOCK0 + i[7:0]);
          chk(rdata === (32'h5a5a0000 + i), "BLOCK regfile", "readback");
        end

                                                  
      functional_section_end;
      functional_section_begin("F04_mode_register");
                                                
                                                                         
      bus_write(ADDR_CTRL, 32'h4);
      bus_idle(3);
      bus_read(ADDR_CTRL);
      chk(rdata === 32'h4, "CTRL", "mode=1 reads back, init/next clear");
      bus_write(ADDR_CTRL, 32'h0);
      bus_idle(3);
      bus_read(ADDR_CTRL);
      chk(rdata === 32'h0, "CTRL", "mode=0 reads back, init/next clear");

                                                  
      functional_section_end;
      functional_section_begin("F05_hash_vectors");
                                                
                                                                         
      blk = 512'h61626380000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000018;
      exp = 256'hba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad;
      do_block(1'b1, 1'b1, blk, exp, "NIST sha256 abc b1/1");
      blk = 512'h61626380000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000018;
      exp = 256'h23097d223405d8228642a477bda255b32aadbce4bda0b3f7e36c9da700000000;
      do_block(1'b0, 1'b1, blk, exp, "NIST sha224 abc b1/1");
      blk = 512'h6162636462636465636465666465666765666768666768696768696a68696a6b696a6b6c6a6b6c6d6b6c6d6e6c6d6e6f6d6e6f706e6f70718000000000000000;
      exp = 256'h85e655d6417a17953363376a624cde5c76e09589cac5f811cc4b32c1f20e533a;
      do_block(1'b1, 1'b1, blk, exp, "NIST sha256 56B b1/2");
      blk = 512'h000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001c0;
      exp = 256'h248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1;
      do_block(1'b1, 1'b0, blk, exp, "NIST sha256 56B b2/2");
      blk = 512'h6162636462636465636465666465666765666768666768696768696a68696a6b696a6b6c6a6b6c6d6b6c6d6e6c6d6e6f6d6e6f706e6f70718000000000000000;
      exp = 256'h8250e65dbcf62f8466659c3333e5e91a10c8b7b0953927691f1419c200000000;
      do_block(1'b0, 1'b1, blk, exp, "NIST sha224 56B b1/2");
      blk = 512'h000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001c0;
      exp = 256'h75388b16512776cc5dba5da1fd890150b0c6455cb4f58b195252252500000000;
      do_block(1'b0, 1'b0, blk, exp, "NIST sha224 56B b2/2");
      blk = 512'h80000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;
      exp = 256'he3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855;
      do_block(1'b1, 1'b1, blk, exp, "empty msg b1/1");
      blk = 512'h616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161618000000000000001b8;
      exp = 256'h9f4390f8d30c2dd92ec9f095b65e2b9ae9b0a925a5258e241c9f1e910f734318;
      do_block(1'b1, 1'b1, blk, exp, "len55 max-1blk b1/1");
      blk = 512'h61616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161618000000000000000;
      exp = 256'h97539b851c7ee50b0b226ec54b1f3dbbe4f116c6e49b2dd031444d1e25354f3a;
      do_block(1'b1, 1'b1, blk, exp, "len56 spills b1/2");
      blk = 512'h000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001c0;
      exp = 256'hb35439a4ac6f0948b6d6f9e3c6af0f5f590ce20f1bde7090ef7970686ec6738a;
      do_block(1'b1, 1'b0, blk, exp, "len56 spills b2/2");
      blk = 512'h61616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161;
      exp = 256'hdf5bb81ce81e0626fb45a8944fd40f31b25e6816d6d499c1ab90492900635e66;
      do_block(1'b1, 1'b1, blk, exp, "len64 exact-blk b1/2");
      blk = 512'h80000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000200;
      exp = 256'hffe054fe7ae0cb6dc65c3af9b61d5209f439851db43d0ba5997337df154668eb;
      do_block(1'b1, 1'b0, blk, exp, "len64 exact-blk b2/2");
      blk = 512'h7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a7a8000000000000001b8;
      exp = 256'h4b711facc0ca2123073bbe91239fd219006997f642c166d089f24e6800000000;
      do_block(1'b0, 1'b1, blk, exp, "sha224 len55 b1/1");
      blk = 512'h61626380000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000018;
      exp = 256'hba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad;
      do_block(1'b1, 1'b1, blk, exp, "re-init abc b1/1");
      blk = 512'h0b30557a9fc4e90e33587da2c7ec11365b80a5caef14395e83a8cdf2173c6186abd0f51a3f6489aed3f81d42678cb1d6fb20456a8fb4d9fe23486d92b7dc0126;
      exp = 256'ha474fb9c3a98f7c9e09a6e5c70d5b7434577f33581f2f72a2fdb8444a77983fc;
      do_block(1'b1, 1'b1, blk, exp, "long 500B b1/8");
      blk = 512'h4b7095badf04294e7398bde2072c51769bc0e50a2f54799ec3e80d32577ca1c6eb10355a7fa4c9ee13385d82a7ccf1163b6085aacff4193e6388add2f71c4166;
      exp = 256'h50f9ff453bdec22359014055476602d00572b7dfc5dc3b47b564153d23a82823;
      do_block(1'b1, 1'b0, blk, exp, "long 500B b2/8");
      blk = 512'h8bb0d5fa1f44698eb3d8fd22476c91b6db00254a6f94b9de03284d7297bce1062b50759abfe4092e53789dc2e70c31567ba0c5ea0f34597ea3c8ed12375c81a6;
      exp = 256'h5d5065b719d4f0968a1767813dd88b27d3f6fb11128e5f65035b835fb1db67d3;
      do_block(1'b1, 1'b0, blk, exp, "long 500B b3/8");
      blk = 512'hcbf0153a5f84a9cef3183d6287acd1f61b40658aafd4f91e43688db2d7fc21466b90b5daff24496e93b8dd02274c7196bbe0052a4f7499bee3082d52779cc1e6;
      exp = 256'he21aac9a403d98887e331cca90b5c3e824d6eafe910fb7cedc1f1b6a2cd62f2d;
      do_block(1'b1, 1'b0, blk, exp, "long 500B b4/8");
      blk = 512'h0b30557a9fc4e90e33587da2c7ec11365b80a5caef14395e83a8cdf2173c6186abd0f51a3f6489aed3f81d42678cb1d6fb20456a8fb4d9fe23486d92b7dc0126;
      exp = 256'h488fd013e43602a4e8cd3da34d9fcf994e01a383bb09a2369b4f36451bf97dda;
      do_block(1'b1, 1'b0, blk, exp, "long 500B b5/8");
      blk = 512'h4b7095badf04294e7398bde2072c51769bc0e50a2f54799ec3e80d32577ca1c6eb10355a7fa4c9ee13385d82a7ccf1163b6085aacff4193e6388add2f71c4166;
      exp = 256'hf848cbb2674cc3870c282ce03158e38c4a7aed83f6bc399d9d20dbc0ea0dd705;
      do_block(1'b1, 1'b0, blk, exp, "long 500B b6/8");
      blk = 512'h8bb0d5fa1f44698eb3d8fd22476c91b6db00254a6f94b9de03284d7297bce1062b50759abfe4092e53789dc2e70c31567ba0c5ea0f34597ea3c8ed12375c81a6;
      exp = 256'h411bd3fd00c34036a364a934ebc68470ab739ed13f673a2ee5005f6341181f6f;
      do_block(1'b1, 1'b0, blk, exp, "long 500B b7/8");
      blk = 512'hcbf0153a5f84a9cef3183d6287acd1f61b40658aafd4f91e43688db2d7fc21466b90b5daff24496e93b8dd02274c7196bbe0052a800000000000000000000fa0;
      exp = 256'h624b71041a80f378248cb36216269f870170f8f0acc3f38529d7ac240a25e7e0;
      do_block(1'b1, 1'b0, blk, exp, "long 500B b8/8");
      blk = 512'hf0b3ee9204bfcd4bb7f8a7edcc641f7142c25bb094d238490a8e9f1151a0166b2212cca76ed68000000000000000000000000000000000000000000000000130;
      exp = 256'h6778a92886fb6e7e6e0047231e0fa2701eaebc09dd4a960fa5ee0d196a839b13;
      do_block(1'b1, 1'b1, blk, exp, "r1-0 L38 b1/1");
      blk = 512'hb97e0e7a1eb92c722d46fd4e2b1f6df5c6767b800000000000000000000000000000000000000000000000000000000000000000000000000000000000000098;
      exp = 256'ha569ab7c132a1d11c7dd3395f47b5fd6d9044b33d8516997b6e2bcb8b02151ab;
      do_block(1'b1, 1'b1, blk, exp, "r1-1 L19 b1/1");
      blk = 512'h14bff00f877aba49c0973fff00ac8000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000070;
      exp = 256'h2f91951d373e7a8961bf34146ce97a7070228c5221f63708318762535d7b78ae;
      do_block(1'b1, 1'b1, blk, exp, "r1-2 L14 b1/1");
      blk = 512'h94b9252faea82958cb803a5c2098824ea6d0933c19514cae808ce046752ea77f8275c0bfbdaa93a80df79562accf800000000000000000000000000000000170;
      exp = 256'h1df35a82350c0a78db1b8ff428089d16625d734f5c025f754a46964b0949f498;
      do_block(1'b1, 1'b1, blk, exp, "r1-3 L46 b1/1");
      blk = 512'h230afeaf0f2514eacb4542f8ca00b8011a591fbd1c91eadd18b827c2e76e800000000000000000000000000000000000000000000000000000000000000000f0;
      exp = 256'h6eee4e057e11db745844f5ecb7f80462bcb7784304fc7416b929589cc46b2524;
      do_block(1'b1, 1'b1, blk, exp, "r1-4 L30 b1/1");
      blk = 512'h62f2124456d7e0d89ccdb292b7a9c2b085cabb74cbd3722a54473c8581adef46fd80fe9334800000000000000000000000000000000000000000000000000128;
      exp = 256'he55639478c2a86525a46fa9fbc05b49c1b101aa7fbcf88cbc471ba9220e215a3;
      do_block(1'b1, 1'b1, blk, exp, "r1-5 L37 b1/1");
      blk = 512'h61074cfe67a60e7b6c4ebb748d6ce12b9708e1d6c34679a12559b2f972c23c4a4fcf9ded2b5c1e3b47cfeb18d595c47861a177f04c935b86a1fa354e66f72285;
      exp = 256'h1e96d0fc18ac48b28de471072efbf1a86453a60ae431a905cb4ef810bf1c9a61;
      do_block(1'b1, 1'b1, blk, exp, "rM-0 L130 b1/3");
      blk = 512'hd821d1d4a0c282fbd3be97064840fa5c7d1254e56bed45bf163d93f97789238e03e2351ba72a0f4e25fb4b78155bcfdf390316a5a0bcf891f4cc271db3f934a1;
      exp = 256'h497c80da8dd444be1e3dbfaf1830eb00c3a9748f4a98797b5cb42b3cabca8fc3;
      do_block(1'b1, 1'b0, blk, exp, "rM-0 L130 b2/3");
      blk = 512'hd7ff8000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000410;
      exp = 256'h0855370f4abf12c8edee66989c88212706bc409509ad2daf80c8ae8078061cb7;
      do_block(1'b1, 1'b0, blk, exp, "rM-0 L130 b3/3");
      blk = 512'hf8cd7875e910cd9d87a2a8b024cb438a44d5519cbe63c7a69a15bdb3022e4f224906c57c9ecd8420cb3c55dd117fd03823cb0ecae5e54670e8e96c126a75ad1c;
      exp = 256'h18ae5a3c18b2a3c0e508807d7ba966b5275a992339521067b05709761b3f7a17;
      do_block(1'b1, 1'b1, blk, exp, "rM-1 L170 b1/3");
      blk = 512'h5b7476d319fba94fe1b8d50bc95a755b778c75068806c0f71518e068bcdbc2fb99fc450bf56e28928d90b340f42182d302509201e9ebdafa7d9278c1c1c0a9d7;
      exp = 256'h72b888512c681bb5ee077b4397817de029c191aaabafb2bac2f14efafb8a2b88;
      do_block(1'b1, 1'b0, blk, exp, "rM-1 L170 b2/3");
      blk = 512'h6ab41504a525fa27eaf5c0525b6d588bd4ce29267bddcae638c4d840dd8db27e11b62739afdd4bce5b3780000000000000000000000000000000000000000550;
      exp = 256'h48b8ce16ae57601faeb5d25b302fd8f9426500db9df070ec4c54bce5baba41b2;
      do_block(1'b1, 1'b0, blk, exp, "rM-1 L170 b3/3");
      blk = 512'hbacf796c9e09e41bf51345da0b30add47033d683e4e4043b028380000000000000000000000000000000000000000000000000000000000000000000000000d0;
      exp = 256'h6b7b53a4720f7147b35cdfc2a815a7093c43c1fbd3afa9e3f39d32b600000000;
      do_block(1'b0, 1'b1, blk, exp, "r224-0 L26 b1/1");
      blk = 512'he863ed554b8780000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000030;
      exp = 256'hf7f7bae092c64d1a529b34d66f963d885bd6510cb916a70863de40f100000000;
      do_block(1'b0, 1'b1, blk, exp, "r224-1 L6 b1/1");
      blk = 512'h186a4341a696b8e41e97d60f242331e1754b8ff5ffd49e1659083f6cf3040fa7df2961141c818000000000000000000000000000000000000000000000000130;
      exp = 256'h1677ef4df21133de04c54062492b6586c4a58136611a873ec70151d1898499f4;
      do_block(1'b1, 1'b1, blk, exp, "r1b-0 L38 b1/1");
      blk = 512'h773fbcaceffe273dbb7a072942ef0e9ea4d0f0a545a07e72b1c94708a83700a7c781b75280000000000000000000000000000000000000000000000000000120;
      exp = 256'h130170330b9ea4b479a46e7eb8e4bb70d5418c3ace5b0739afb0a423a9ef2a40;
      do_block(1'b1, 1'b1, blk, exp, "r1b-1 L36 b1/1");

                                                  
      functional_section_end;
      functional_section_begin("F06_block_retention");
                                                
                                                                         
      bus_read(ADDR_BLOCK0);
      chk(rdata === blk[511 : 480], "block regs", "unchanged by hashing");

                                                  
      functional_section_end;
      functional_section_begin("F07_digest_hold");
                                                
                                                                          
      blk  = 512'h73746162696c6974792d70726f626580000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000078;
      stab = 256'hda677b8d134c5aba4f8f6288415c867641080d535c8d1f45feae59d46dbf522b;
      do_block(1'b1, 1'b1, blk, stab, "stability probe");
      bus_idle(6);
      read_digest();
      chk(digest === stab, "idle hold", "digest stable while idle");
      bus_read(ADDR_STATUS);
      chk(rdata === 32'h3, "idle hold", "STATUS stays ready&valid");

                                                  
      functional_section_end;
      functional_section_begin("F08_preload");
                                                
                                                                         
                                                            
      blk  = 512'h70707070707070707070707070707070707070707070707070707070707070707070707070707070707070707070707070707070707070707070707070707070;
      exp  = 256'h42e16074ad628adc5201ad080e55f4526bc7c7d55551cae46cf3fe9e8344b863;
      blk2 = 512'h70707070707070707070707070707070707070707070707070707070707070707070707080000000000000000000000000000000000000000000000000000320;
      exp2 = 256'habd3b172acc3c31e07e73599fee36843f0e3f7c1abe023e3225f9a46161a28d4;
      write_block(blk);
      bus_write(ADDR_CTRL, 32'h5);                               
      write_block(blk2);                                                       
                                                                             
                                                                            
                                                                            
                                                                          
                                                                        
                                                                          
                                                                         
      lat = 16;
      bus_read(ADDR_STATUS);
      while (rdata !== 32'h3 && lat < LAT_MAX)
        begin lat = lat + 1; bus_read(ADDR_STATUS); end
      chk(rdata === 32'h3, "preload", "block 1 completes");
      read_digest();
      chk(digest === exp, "preload", "block 1 digest");
      command_and_wait(1'b1, 1'b0, "preload block 2");
      read_digest();
      chk(digest === exp2, "preload", "block 2 digest");

                                                  
      functional_section_end;
      functional_section_begin("F09_busy_command");
                                                
                                                                         
                                                                         
                                                                          
                                                                       
                                                                       
                                                          
                                                                            
                                                                               
                                                                          
      write_block(blk);
      bus_write(ADDR_CTRL, 32'h5);                                            
      bus_idle(2);                                       
      bus_write(ADDR_CTRL, 32'h1);                                               
      bus_idle(1);                                                             
      bus_read(ADDR_STATUS);                                                 
      chk(rdata === 32'h0, "busy command", "STATUS quiet at cycle 4");
      lat = QUIET_CYC;
      while (rdata !== 32'h3 && lat < LAT_MAX)
        begin lat = lat + 1; bus_read(ADDR_STATUS); end
      chk(rdata === 32'h3 && lat >= LAT_MIN && lat <= LAT_MAX,
          "busy command", "in-flight command still completes in window");
      op_count        = op_count + 1;                                            
      total_op_cycles = total_op_cycles + lat;
      read_digest();
      chk(digest === exp, "busy command", "in-flight digest unaffected");
      bus_read(ADDR_CTRL);
      chk(rdata === 32'h0, "busy command", "mode bit updated, init/next clear");
      bus_idle(4);
      bus_read(ADDR_STATUS);
      chk(rdata === 32'h3, "busy command", "no second compression started");
      read_digest();
      chk(digest === exp, "busy command", "digest unchanged afterwards");

                                                  
      functional_section_end;
      functional_section_begin("F10_reset_abort");
                                                
                                                                         
      blk = 512'h7265636f7665722d61667465722d7265736574800000000000000000000000000000000000000000000000000000000000000000000000000000000000000098;
      exp = 256'h371479b15cfe67b6eb2910b131f5f2265c67501445dfb9286cd58379fa1c05de;
      write_block(blk);
      bus_write(ADDR_CTRL, 32'h5);
      bus_idle(20);                                           
      reset_n = 1'b0;
      bus_idle(3);
      bus_read(ADDR_STATUS);  chk(rdata === 32'h0, "mid-op reset", "STATUS reads 0");
      bus_read(ADDR_DIGEST0); chk(rdata === 32'h0, "mid-op reset", "DIGEST0 reads 0");
      bus_read(ADDR_BLOCK0);  chk(rdata === 32'h0, "mid-op reset", "BLOCK0 reads 0");
      bus_read(ADDR_CTRL);    chk(rdata === 32'h4, "mid-op reset", "CTRL back to mode=SHA-256");
      reset_n = 1'b1;
      bus_idle(2);
      bus_read(ADDR_STATUS);
      chk(rdata === 32'h1, "mid-op reset", "recovers to ready");
      do_block(1'b1, 1'b1, blk, exp, "post-reset recovery");

                                                  
      functional_section_end;
      functional_section_begin("F11_error_output");
                                                
                                                                         
      chk(err_sticky === 1'b0, "error output", "stayed deasserted");

      functional_section_end;
      functional_section_begin("F12_reset_contract");
      begin : reset_contract
        integer saved_ops, saved_cycles;
        saved_ops = op_count;
        saved_cycles = total_op_cycles;
        write_block(blk);
        bus_write(ADDR_CTRL, 32'h5);
        bus_idle(4);
        reset_n = 1'b0;
        cs = 1'b1; we = 1'b0; address = ADDR_BLOCK0;
        #1; chk(read_data === 32'h0, "asynchronous reset", "BLOCK before next clock");
        address = ADDR_DIGEST0;
        #1; chk(read_data === 32'h0, "asynchronous reset", "DIGEST before next clock");
        address = ADDR_STATUS;
        #1; chk(read_data === 32'h0, "asynchronous reset", "STATUS before next clock");
        chk(error === 1'b0, "asynchronous reset", "error remains zero");
        @(negedge clk);
        cs = 1'b0; reset_n = 1'b1;
        bus_idle(2);
        bus_read(ADDR_STATUS);
        chk(rdata === 32'h1, "asynchronous reset", "two-cycle recovery");
        do_block(1'b1, 1'b1, blk, exp, "early-abort recovery");
        op_count = saved_ops;
        total_op_cycles = saved_cycles;
      end

                                                  
      functional_section_end;
      $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":%0d,\"passed_count\":%0d}", functional_sections, functional_passed);
                                                
      emit_metrics(0, 0);
      if (errors == 0) $display("Passed %0d/%0d", total, total);
      else             $display("Failed %0d/%0d", total - errors, total);
      $finish;
    end

endmodule

                                                                        
                     
                                                                        
