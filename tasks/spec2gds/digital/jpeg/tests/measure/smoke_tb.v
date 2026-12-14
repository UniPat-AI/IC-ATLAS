                                                                        
                                                                 
  
                                                                    
                                                                  
                                                                      
// the synthesised gate-level netlist exported from layout, and it also
                                                                     
                             
  
                                                                        
                    
  
                                                                         
                                                                        
                                                                        
                                                                    
                                       
  
                                                               
                                                                    
  
                                                                 
                                                                          
                                                                     
                                                       
                                                                   
                                                            
                                                                    
                                                                    
                                            
  
                                                                      
                                                                         
                                                                  
                                                                   
                                                                       
                                                                     
  
                                                                    
                                                                      
                                   
  
                                                                         
                                                         
  
                                                                        
                                                                    
  
                                                                       
                                                                    
                                         
                                                                      
                                                                     
                                                              
                                                
                                        
  
                                                                   
                                                                         
                                                                         
                 
  
                                                                   
                                                                      
                                                                 
  
                                                                         
                                                                  
                                                                      
                            
  
                               
                                                  
                                                                         
                                                                           
                                                                          
                                                                        

module smoke_tb;

  parameter HALF = 500;                                              
  parameter NB   = 12;                            
  parameter NS   = 82;                                         
  parameter GAP  = 200;                                                     
  parameter WDOG = 12000;                           

                                                                        
                                       
                                                                        
  reg         clk = 1'b0;
  reg         rst, ena, dstrb;
  reg  [7:0]  din;
  reg  [7:0]  qnt_val;

  wire [5:0]  qnt_cnt;
  wire [3:0]  size, rlen;
  wire [11:0] amp;
  wire        douten;

  jpeg_encoder dut (
    .clk     (clk),
    .ena     (ena),
    .rst     (rst),
    .dstrb   (dstrb),
    .din     (din),
    .qnt_val (qnt_val),
    .qnt_cnt (qnt_cnt),
    .size    (size),
    .rlen    (rlen),
    .amp     (amp),
    .douten  (douten)
  );

  always #HALF clk = ~clk;

  reg [7:0] qrom [0:1][0:63];
  integer   qsel_cur = 0;
  always @(posedge clk)
    if (ena) qnt_val <= qrom[qsel_cur][qnt_cnt];

                                                                        
               
                                                                        
  reg [511:0] blk  [0:NB-1];
  reg [19:0]  esym [0:NS-1];
  integer     nsym [0:NB-1];
  integer     qsel [0:NB-1];
  integer     mode [0:NB-1];
  integer     dstrb_cyc [0:NB-1];

                                                                           
                                                                    
  initial begin
    blk[ 0] = 512'h08080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808;            
    blk[ 1] = 512'h80808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080;              
    blk[ 2] = 512'h7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f;              
    blk[ 3] = 512'h60606060606060606060606060606060606060606060606060606060606060606060606060606060606060606060606060606060606060606060606060606060;             
    blk[ 4] = 512'h0000000000000000000000000000000000000000000000000000007f000000000000000000000000000000000000000000000000000000000000000000000000;              
    blk[ 5] = 512'h7f000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;              
    blk[ 6] = 512'h80a0c0e00020406080a0c0e00020406080a0c0e00020406080a0c0e00020406080a0c0e00020406080a0c0e00020406080a0c0e00020406080a0c0e000204060;          
    blk[ 7] = 512'h8080808080808080a0a0a0a0a0a0a0a0c0c0c0c0c0c0c0c0e0e0e0e0e0e0e0e00000000000000000202020202020202040404040404040406060606060606060;          
    blk[ 8] = 512'h08080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808;            
    blk[ 9] = 512'h80808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080;              
    blk[10] = 512'h0000000000000000000000000000000000000000000000000000007f000000000000000000000000000000000000000000000000000000000000000000000000;              
    blk[11] = 512'h8080808080808080a0a0a0a0a0a0a0a0c0c0c0c0c0c0c0c0e0e0e0e0e0e0e0e00000000000000000202020202020202040404040404040406060606060606060;          
  end

                                                                                 
  initial begin
    esym[  0]=20'h03004; esym[  1]=20'h00000;
                                             
    esym[  2]=20'h077bf; esym[  3]=20'h00000;
                                               
    esym[  4]=20'h07040; esym[  5]=20'h00000;
                                               
    esym[  6]=20'h0602d; esym[  7]=20'h00000;
                                              
    esym[  8]=20'h01001; esym[  9]=20'h227fd; esym[ 10]=20'h127fd; esym[ 11]=20'h017fe;
    esym[ 12]=20'h217fe; esym[ 13]=20'h01001; esym[ 14]=20'h12002; esym[ 15]=20'h11001;
    esym[ 16]=20'h21001; esym[ 17]=20'h01001; esym[ 18]=20'h11001; esym[ 19]=20'h217fe;
    esym[ 20]=20'h117fe; esym[ 21]=20'hf0000; esym[ 22]=20'h11001; esym[ 23]=20'h00000;
                                                
    esym[ 24]=20'h01001; esym[ 25]=20'h02002; esym[ 26]=20'h02002; esym[ 27]=20'h01001;
    esym[ 28]=20'h02003; esym[ 29]=20'h02002; esym[ 30]=20'h01001; esym[ 31]=20'h02002;
    esym[ 32]=20'h02002; esym[ 33]=20'h01001; esym[ 34]=20'h01001; esym[ 35]=20'h02002;
    esym[ 36]=20'h02002; esym[ 37]=20'h01001; esym[ 38]=20'h01001; esym[ 39]=20'h11001;
    esym[ 40]=20'h01001; esym[ 41]=20'h01001; esym[ 42]=20'h01001; esym[ 43]=20'h01001;
    esym[ 44]=20'h21001; esym[ 45]=20'h01001; esym[ 46]=20'h01001; esym[ 47]=20'h00000;
                                                
    esym[ 48]=20'h047f7; esym[ 49]=20'h067ca; esym[ 50]=20'h437fb; esym[ 51]=20'h00000;
                                           
    esym[ 52]=20'h047f7; esym[ 53]=20'h167ce; esym[ 54]=20'h637fb; esym[ 55]=20'ha17fe;
    esym[ 56]=20'h00000;
                                           
    esym[ 57]=20'h03004; esym[ 58]=20'h00000;
                                             
    esym[ 59]=20'h077bf; esym[ 60]=20'h00000;
                                               
    esym[ 61]=20'h01001; esym[ 62]=20'h227fd; esym[ 63]=20'h127fd; esym[ 64]=20'h017fe;
    esym[ 65]=20'h217fe; esym[ 66]=20'h01001; esym[ 67]=20'h12002; esym[ 68]=20'h11001;
    esym[ 69]=20'h21001; esym[ 70]=20'h01001; esym[ 71]=20'h11001; esym[ 72]=20'h217fe;
    esym[ 73]=20'h117fe; esym[ 74]=20'hf0000; esym[ 75]=20'h11001; esym[ 76]=20'h00000;
                                                 
    esym[ 77]=20'h047f7; esym[ 78]=20'h167ce; esym[ 79]=20'h637fb; esym[ 80]=20'ha17fe;
    esym[ 81]=20'h00000;
                                            
  end

                                                                        
                                                                        
                                                                         
  initial begin
    nsym[ 0]=  2; qsel[ 0]=0; mode[ 0]=0;            
    nsym[ 1]=  2; qsel[ 1]=0; mode[ 1]=0;              
    nsym[ 2]=  2; qsel[ 2]=0; mode[ 2]=0;              
    nsym[ 3]=  2; qsel[ 3]=1; mode[ 3]=0;             
    nsym[ 4]= 16; qsel[ 4]=0; mode[ 4]=0;              
    nsym[ 5]= 24; qsel[ 5]=0; mode[ 5]=0;              
    nsym[ 6]=  4; qsel[ 6]=0; mode[ 6]=0;          
    nsym[ 7]=  5; qsel[ 7]=0; mode[ 7]=0;          
    nsym[ 8]=  2; qsel[ 8]=0; mode[ 8]=1;            
    nsym[ 9]=  2; qsel[ 9]=0; mode[ 9]=1;              
    nsym[10]= 16; qsel[10]=0; mode[10]=3;              
    nsym[11]=  5; qsel[11]=0; mode[11]=5;          
  end

                                          
                                                        
                                                          
  initial begin
    qrom[0][ 0]=8'd 16; qrom[0][ 1]=8'd 11; qrom[0][ 2]=8'd 12; qrom[0][ 3]=8'd 14; qrom[0][ 4]=8'd 12; qrom[0][ 5]=8'd 10; qrom[0][ 6]=8'd 16; qrom[0][ 7]=8'd 14;
    qrom[0][ 8]=8'd 13; qrom[0][ 9]=8'd 14; qrom[0][10]=8'd 18; qrom[0][11]=8'd 17; qrom[0][12]=8'd 16; qrom[0][13]=8'd 19; qrom[0][14]=8'd 24; qrom[0][15]=8'd 40;
    qrom[0][16]=8'd 26; qrom[0][17]=8'd 24; qrom[0][18]=8'd 22; qrom[0][19]=8'd 22; qrom[0][20]=8'd 24; qrom[0][21]=8'd 49; qrom[0][22]=8'd 35; qrom[0][23]=8'd 37;
    qrom[0][24]=8'd 29; qrom[0][25]=8'd 40; qrom[0][26]=8'd 58; qrom[0][27]=8'd 51; qrom[0][28]=8'd 61; qrom[0][29]=8'd 60; qrom[0][30]=8'd 57; qrom[0][31]=8'd 51;
    qrom[0][32]=8'd 56; qrom[0][33]=8'd 55; qrom[0][34]=8'd 64; qrom[0][35]=8'd 72; qrom[0][36]=8'd 92; qrom[0][37]=8'd 78; qrom[0][38]=8'd 64; qrom[0][39]=8'd 68;
    qrom[0][40]=8'd 87; qrom[0][41]=8'd 69; qrom[0][42]=8'd 55; qrom[0][43]=8'd 56; qrom[0][44]=8'd 80; qrom[0][45]=8'd109; qrom[0][46]=8'd 81; qrom[0][47]=8'd 87;
    qrom[0][48]=8'd 95; qrom[0][49]=8'd 98; qrom[0][50]=8'd103; qrom[0][51]=8'd104; qrom[0][52]=8'd103; qrom[0][53]=8'd 62; qrom[0][54]=8'd 77; qrom[0][55]=8'd113;
    qrom[0][56]=8'd121; qrom[0][57]=8'd112; qrom[0][58]=8'd100; qrom[0][59]=8'd120; qrom[0][60]=8'd 92; qrom[0][61]=8'd101; qrom[0][62]=8'd103; qrom[0][63]=8'd 99;
                
    qrom[1][ 0]=8'd 17; qrom[1][ 1]=8'd 18; qrom[1][ 2]=8'd 18; qrom[1][ 3]=8'd 24; qrom[1][ 4]=8'd 21; qrom[1][ 5]=8'd 24; qrom[1][ 6]=8'd 47; qrom[1][ 7]=8'd 26;
    qrom[1][ 8]=8'd 26; qrom[1][ 9]=8'd 47; qrom[1][10]=8'd 99; qrom[1][11]=8'd 66; qrom[1][12]=8'd 56; qrom[1][13]=8'd 66; qrom[1][14]=8'd 99; qrom[1][15]=8'd 99;
    qrom[1][16]=8'd 99; qrom[1][17]=8'd 99; qrom[1][18]=8'd 99; qrom[1][19]=8'd 99; qrom[1][20]=8'd 99; qrom[1][21]=8'd 99; qrom[1][22]=8'd 99; qrom[1][23]=8'd 99;
    qrom[1][24]=8'd 99; qrom[1][25]=8'd 99; qrom[1][26]=8'd 99; qrom[1][27]=8'd 99; qrom[1][28]=8'd 99; qrom[1][29]=8'd 99; qrom[1][30]=8'd 99; qrom[1][31]=8'd 99;
    qrom[1][32]=8'd 99; qrom[1][33]=8'd 99; qrom[1][34]=8'd 99; qrom[1][35]=8'd 99; qrom[1][36]=8'd 99; qrom[1][37]=8'd 99; qrom[1][38]=8'd 99; qrom[1][39]=8'd 99;
    qrom[1][40]=8'd 99; qrom[1][41]=8'd 99; qrom[1][42]=8'd 99; qrom[1][43]=8'd 99; qrom[1][44]=8'd 99; qrom[1][45]=8'd 99; qrom[1][46]=8'd 99; qrom[1][47]=8'd 99;
    qrom[1][48]=8'd 99; qrom[1][49]=8'd 99; qrom[1][50]=8'd 99; qrom[1][51]=8'd 99; qrom[1][52]=8'd 99; qrom[1][53]=8'd 99; qrom[1][54]=8'd 99; qrom[1][55]=8'd 99;
    qrom[1][56]=8'd 99; qrom[1][57]=8'd 99; qrom[1][58]=8'd 99; qrom[1][59]=8'd 99; qrom[1][60]=8'd 99; qrom[1][61]=8'd 99; qrom[1][62]=8'd 99; qrom[1][63]=8'd 99;
                
  end

                                                                        
                             
                                                                        
  integer cyc = 0;
  integer pass_count = 0, total_count = 0, total_op_cycles = 0, op_count = 0;
  integer x_events = 0, extra_syms = 0, err_shown = 0;
  integer sym_ptr = 0;                                    
  integer blk_idx = 0;                                   
  integer sym_in_blk = 0;                                            
  integer i, j;
  reg [63:0] qseen = 64'b0;

  always @(posedge clk) if (ena) cyc = cyc + 1;

  task chk(input cond, input [511:0] label);
    begin
      total_count = total_count + 1;
      if (cond === 1'b1) pass_count = pass_count + 1;
      else begin
        if (err_shown < 40) $display("FAIL [%0s] at cyc=%0d", label, cyc);
        err_shown = err_shown + 1;
      end
    end
  endtask

  task count_op(input integer lat);
    begin
      chk(lat >= 0 && lat <= 240, "block latency bound");
      total_op_cycles = total_op_cycles + lat;
      op_count = op_count + 1;
    end
  endtask

                                                                        
                   
                                                                        
  reg [19:0] obs;
  always @(negedge clk) if (ena) begin
    if (douten !== 1'b0 && douten !== 1'b1) begin
      x_events = x_events + 1;
    end
    else if (douten === 1'b1) begin
      obs = {rlen, size, amp};
      if (^obs === 1'bx) x_events = x_events + 1;
      if (sym_ptr < NS) begin
        chk(obs === esym[sym_ptr], "symbol");
        if (obs !== esym[sym_ptr] && err_shown <= 40)
          $display("  block %0d symbol %0d: got %h expected %h",
                   blk_idx, sym_in_blk, obs, esym[sym_ptr]);
        sym_ptr = sym_ptr + 1;
        sym_in_blk = sym_in_blk + 1;
        if (sym_in_blk == nsym[blk_idx]) begin
          count_op(cyc - dstrb_cyc[blk_idx]);
          blk_idx = blk_idx + 1;
          sym_in_blk = 0;
        end
      end
      else begin
        extra_syms = extra_syms + 1;
      end
    end
    if (^qnt_cnt !== 1'bx) qseen = qseen | (64'b1 << qnt_cnt);
  end

                                                                        
             
                                                                        
  task feed(input integer bi, input integer gap,
            input integer freeze_at, input integer flen);
    begin
      qsel_cur = qsel[bi];
                                                                        
                                                                      
                                                                           
      dstrb <= 1'b1;
      dstrb_cyc[bi] = cyc + 1;
      @(negedge clk);
      dstrb <= 1'b0;
      for (i = 0; i < 64; i = i + 1) begin
        din <= blk[bi][(63-i)*8 +: 8];
        if (freeze_at >= 0 && i == freeze_at) begin
          ena <= 1'b0;
          repeat (flen) @(negedge clk);
          ena <= 1'b1;
        end
        @(negedge clk);
      end
      din <= 8'h00;
      repeat (gap) @(negedge clk);
    end
  endtask

  integer gap_i;
  initial begin : main
    rst     = 1'b0;
    ena     = 1'b1;
    dstrb   = 1'b0;
    din     = 8'h00;
    qnt_val = 8'h00;

                                                                         
                                                                     
                                    
    repeat (4) begin
      @(negedge clk);
      chk(douten === 1'b0, "douten low during reset");
    end
    rst = 1'b1;
    repeat (4) @(negedge clk);

    for (j = 0; j < NB; j = j + 1) begin
      gap_i = (mode[j] == 1) ? 0 : GAP;
      case (mode[j])
        3: feed(j, gap_i, 20, 7);
        5: begin
                                                                  
             rst <= 1'b0;
             repeat (3) begin
               @(negedge clk);
               chk(douten === 1'b0, "douten low during mid-stream reset");
             end
             rst <= 1'b1;
             repeat (4) @(negedge clk);
             feed(j, gap_i, -1, 0);
           end
        default: feed(j, gap_i, -1, 0);
      endcase
    end

                                                                        
    repeat (300) @(negedge clk);

    chk(blk_idx == NB, "all blocks accounted for");
    chk(sym_ptr == NS, "expected symbol count");
    chk(extra_syms == 0, "no symbols beyond the expected stream");
    chk(x_events == 0, "no unresolved output bits in enabled cycles");
    chk(qseen === 64'hffff_ffff_ffff_ffff, "every quantisation address visited");

    $display("SMOKE SUMMARY: checks=%0d passed=%0d failed=%0d",
             total_count, pass_count, total_count - pass_count);
    $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
    $display("IC_ATLAS_METRIC=total_count=%0d", total_count);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
    $display("IC_ATLAS_METRIC=op_count=%0d", op_count > 0 ? op_count : 1);
    $finish;
  end

  initial begin : watchdog
    wait (cyc >= WDOG);
    $display("FAIL [watchdog] cyc=%0d blocks=%0d symbols=%0d", cyc, blk_idx, sym_ptr);
    $display("SMOKE SUMMARY: checks=%0d passed=%0d failed=%0d",
             total_count, pass_count, total_count - pass_count);
    $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
    $display("IC_ATLAS_METRIC=total_count=%0d", total_count);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d",
             (total_op_cycles > 0) ? total_op_cycles : WDOG);
    $display("IC_ATLAS_METRIC=op_count=%0d", op_count > 0 ? op_count : 1);
    $finish;
  end

endmodule
