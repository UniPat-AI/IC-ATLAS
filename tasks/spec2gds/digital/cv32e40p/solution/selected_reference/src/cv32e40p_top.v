                                                    
  
               
                                                                         
                                                                            
                                                                       
                                                                              
                                                  
                                                                      
module cv32e40p_top (
    input  wire        clk_i,
    input  wire        rst_ni,
    input  wire        pulp_clock_en_i,
    input  wire        scan_cg_en_i,
    input  wire [31:0] boot_addr_i,
    input  wire [31:0] mtvec_addr_i,
    input  wire [31:0] dm_halt_addr_i,
    input  wire [31:0] hart_id_i,
    input  wire [31:0] dm_exception_addr_i,
    output wire        instr_req_o,
    input  wire        instr_gnt_i,
    input  wire        instr_rvalid_i,
    output wire [31:0] instr_addr_o,
    input  wire [31:0] instr_rdata_i,
    output wire        data_req_o,
    input  wire        data_gnt_i,
    input  wire        data_rvalid_i,
    output wire        data_we_o,
    output wire [ 3:0] data_be_o,
    output wire [31:0] data_addr_o,
    output wire [31:0] data_wdata_o,
    input  wire [31:0] data_rdata_i,
    input  wire [31:0] irq_i,
    output wire        irq_ack_o,
    output wire [ 4:0] irq_id_o,
    input  wire        debug_req_i,
    output wire        debug_havereset_o,
    output wire        debug_running_o,
    output wire        debug_halted_o,
    input  wire        fetch_enable_i,
    output wire        core_sleep_o
);
                                                                
  wire [107:0] unused_in = {pulp_clock_en_i, scan_cg_en_i, boot_addr_i[0], mtvec_addr_i[7:0],
                            dm_halt_addr_i, dm_exception_addr_i, irq_i, debug_req_i};
  genvar gu;
  generate for (gu = 0; gu < 27; gu = gu + 1) begin : g_sink
    wire y;
    (* keep *) rv_sink u_sink (.A(unused_in[4*gu]), .B(unused_in[4*gu+1]),
                               .C(unused_in[4*gu+2]), .D(unused_in[4*gu+3]), .Y(y));
  end endgenerate
                                                                           
                                                         
  assign irq_ack_o         = g_sink[0].y;
  assign irq_id_o          = {g_sink[5].y, g_sink[4].y, g_sink[3].y, g_sink[2].y, g_sink[1].y};
  assign debug_havereset_o = g_sink[6].y;
  assign debug_running_o   = g_sink[7].y;
  assign debug_halted_o    = g_sink[8].y;
  assign core_sleep_o      = g_sink[9].y;

                                                                          
                
                                                                          
  reg        started;                                            
  reg [31:1] pc;                                             
  reg [31:2] fb;                                                                
  reg        finc;
  reg        outst;                               
  reg        discard;                                     
  reg        wbv;                                     
  reg [31:0] wbw;
  reg        lov;                                                              
  reg [15:0] loh;
  reg        skip;                                                 
  reg        ihold;                                                  

  wire        rv_use = instr_rvalid_i & outst & ~discard;
  wire        wv     = wbv | rv_use;
  wire [31:0] ww     = ({32{wbv}} & wbw) | ({32{rv_use}} & instr_rdata_i);

  wire lo_c = (loh[1:0] != 2'b11);
  wire wl_c = (ww[1:0] != 2'b11);
  wire wh_c = (ww[17:16] != 2'b11);

  wire [15:0] raw_lo = lov ? loh : (skip ? ww[31:16] : ww[15:0]);
  wire [15:0] raw_hi = lov ? ww[15:0] : ww[31:16];
  wire        is_c   = lov ? lo_c : (skip ? wh_c : wl_c);
  wire        avail  = lov ? (lo_c | wv) : (wv & (~skip | wh_c));
  wire        xfer   = started & ~lov & skip & wv & ~wh_c;

                                                                          
           
                                                                          
  wire [31:0] cexp;
  wire        cill;
  rv_cdec u_cdec (.c(raw_lo), .o(cexp), .ill(cill));

  wire [31:0] f_ins = is_c ? cexp : {raw_hi, raw_lo};

                                                               
  wire [6:0]  d_opc = f_ins[6:0];
  wire [4:0]  d_rd  = f_ins[11:7];
  wire [2:0]  d_f3  = f_ins[14:12];
  wire [4:0]  d_rs1 = f_ins[19:15];
  wire [6:0]  d_f7  = f_ins[31:25];

  wire d_lui   = (d_opc == 7'b0110111);
  wire d_auipc = (d_opc == 7'b0010111);
  wire d_jal   = (d_opc == 7'b1101111);
  wire d_jalr  = (d_opc == 7'b1100111) & (d_f3 == 3'b000);
  wire d_br    = (d_opc == 7'b1100011) & (d_f3[2:1] != 2'b01);
  wire d_ld    = (d_opc == 7'b0000011) & (d_f3 != 3'b011) & (d_f3[2:1] != 2'b11);
  wire d_st    = (d_opc == 7'b0100011) & (d_f3[2] == 1'b0) & (d_f3[1:0] != 2'b11);
  wire d_opimm = (d_opc == 7'b0010011);
  wire d_opi   = d_opimm & ((d_f3[1:0] != 2'b01) |
                            (d_f3 == 3'b001 & d_f7 == 7'd0) |
                            (d_f3 == 3'b101 & (d_f7 == 7'd0 | d_f7 == 7'b0100000)));
  wire d_opreg = (d_opc == 7'b0110011);
  wire d_op    = d_opreg & ((d_f7 == 7'd0) |
                            (d_f7 == 7'b0100000 & (d_f3 == 3'b000 | d_f3 == 3'b101)));
  wire d_m     = d_opreg & (d_f7 == 7'b0000001);
  wire d_fence = (d_opc == 7'b0001111) & (d_f3[2:1] == 2'b00);
  wire d_sys   = (d_opc == 7'b1110011);
  wire d_csr   = d_sys & (d_f3[1:0] != 2'b00);
  wire d_sys0  = d_sys & (d_f3 == 3'b000) & (d_rd == 5'd0) & (d_rs1 == 5'd0);
  wire d_ecall = d_sys0 & (f_ins[31:20] == 12'h000);
  wire d_ebrk  = d_sys0 & (f_ins[31:20] == 12'h001);
  wire d_mret  = d_sys0 & (f_ins[31:20] == 12'h302);
  wire d_wfi   = d_sys0 & (f_ins[31:20] == 12'h105);
  wire d_legal = ~(is_c & cill) &
                 (d_lui | d_auipc | d_jal | d_jalr | d_br | d_ld | d_st | d_opi |
                  d_op | d_m | d_fence | d_csr | d_ecall | d_ebrk | d_mret | d_wfi);
  wire d_trap  = ~d_legal | d_ecall | d_ebrk;
  wire d_wr    = d_legal & (d_rd != 5'd0) &
                 (d_lui | d_auipc | d_jal | d_jalr | d_ld | d_opi | d_op | d_m | d_csr);

                                                                    
  reg         idv;
  reg  [31:0] ins;
  reg  [4:0]  a_lo;                                                 
  reg         mph;                                         
  reg  [10:0] a_p4;                                                                               
  reg  [12:0] p_x;                                                              
  reg         idc;                     
  reg         o_lui, o_auipc, o_jal, o_jalr, o_br, o_ld, o_st, opimm, opreg, o_m, o_csr;
  reg         o_ebrk, o_mret, legal, trap, wr_rd;
  wire [4:0]  rd  = ins[11:7];
  wire [2:0]  f3  = ins[14:12];
  wire [4:0]  rs1 = ins[19:15];
  wire [6:0]  f7  = ins[31:25];
  wire [3:0]  cause = ~legal ? 4'd2 : (o_ebrk ? 4'd3 : 4'd11);

  wire [31:0] imm_i = {{20{ins[31]}}, ins[31:20]};
  wire [31:0] imm_s = {{20{ins[31]}}, ins[31:25], ins[11:7]};
  wire [31:0] imm_b = {{19{ins[31]}}, ins[31], ins[7], ins[30:25], ins[11:8], 1'b0};
  wire [31:0] imm_u = {ins[31:12], 12'd0};
  wire [31:0] imm_j = {{11{ins[31]}}, ins[31], ins[19:12], ins[20], ins[30:21], 1'b0};

                                                                          
                                                                         
                                                                          
  reg [31:1] rfv;

                     
  reg        wb_v;                    
  reg        wb_ld;                            
  reg        wb_mis;                                                   
  reg [4:0]  wb_rd;
  reg [31:0] wb_val;
  reg [2:0]  wb_f3;
  reg [1:0]  wb_off;

  wire [31:0] drd = {32{data_rvalid_i}} & data_rdata_i;
  wire [31:0] lmerge;
  genvar gi;
  generate for (gi = 0; gi < 4; gi = gi + 1) begin : g_lm
    assign lmerge[8*gi+7:8*gi] = (wb_mis & (gi >= wb_off)) ? wb_val[8*gi+7:8*gi] : drd[8*gi+7:8*gi];
  end endgenerate
  wire [31:0] lrot = wb_off[1] ? (wb_off[0] ? {lmerge[23:0], lmerge[31:24]} : {lmerge[15:0], lmerge[31:16]})
                               : (wb_off[0] ? {lmerge[7:0],  lmerge[31:8]}  : lmerge);
  wire [31:0] lval = (wb_f3[1:0] == 2'b00) ? {{24{~wb_f3[2] & lrot[7]}},  lrot[7:0]}  :
                     (wb_f3[1:0] == 2'b01) ? {{16{~wb_f3[2] & lrot[15]}}, lrot[15:0]} : lrot;
  wire [31:0] wb_res   = wb_ld ? lval : wb_val;
  wire        stall_wb = wb_ld & ~data_rvalid_i;
  wire        wb_we    = wb_v & ~stall_wb;

                                                                           
                               
  reg  [31:0]   w2d;
  wire          w2_clk;
  wire [1023:0] rfq;
  assign rfq[31:0] = 32'd0;
  wire          w2_cap;
  rv_cg u_cg_w2 (.CLK(clk_i), .GATE(w2_cap), .GCLK(w2_clk));
  always @(posedge w2_clk) w2d <= drd;

                                                                          
                             
  generate for (gi = 1; gi < 32; gi = gi + 1) begin : g_rf
    wire       gclk;
    reg [31:0] q;
    rv_cg u_cg (.CLK(clk_i), .GATE(wb_we & (wb_rd == gi)), .GCLK(gclk));
    always @(posedge gclk) q <= wb_res;
    assign rfq[32*gi +: 32] = q;
  end endgenerate

  wire [31:0] rfv0 = {rfv, 1'b0};

                                                                       
                                                                        
  reg  [31:0] a_q, b_q;
  reg         ops_ok;                           
  wire [31:0] r1 = a_q;
  wire [31:0] r2 = b_q;

  always @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) rfv <= 31'd0;
    else if (wb_we) rfv[wb_rd] <= 1'b1;
  end

                                                                          
            
                                                                          
  wire ex_valid = idv;
  wire ex_go    = ex_valid & ops_ok & ~stall_wb;

        
  wire        use_imm = ~(opreg | o_br);
  wire [31:0] opa = o_lui ? 32'd0 : (o_auipc ? {pc, 1'b0} : r1);
  wire [31:0] opb = ~use_imm ? r2 :
                    (o_st ? imm_s : ((o_lui | o_auipc) ? imm_u : imm_i));
  wire        alu_arith = opimm | opreg;
  wire        sub = (alu_arith & (f3 == 3'b010 | f3 == 3'b011)) |
                    (opreg & f3 == 3'b000 & f7[5]);
  wire [33:0] sum_x = {1'b0, opa, 1'b1} + {1'b0, opb ^ {32{sub}}, sub};
  wire [32:0] sum   = sum_x[33:1];
  wire        ltu = ~sum[32];
  wire        lt  = (opa[31] ^ opb[31]) ? opa[31] : sum[31];
                                                         
  wire [32:0] bcmp = {~f3[1] & r1[31], r1} - {~f3[1] & r2[31], r2};
  wire        beq  = (r1 == r2);

                                                          
  wire        sh_l = (f3 == 3'b001);
  wire [31:0] sh_in;
  wire [31:0] sh_rev;
  generate for (gi = 0; gi < 32; gi = gi + 1) begin : g_rev
    assign sh_in[gi]  = sh_l ? opa[31-gi] : opa[gi];
  end endgenerate
  wire [32:0] sh_x  = {f7[5] & ~sh_l & opa[31], sh_in};
  wire [32:0] sh_o  = $signed(sh_x) >>> opb[4:0];
  generate for (gi = 0; gi < 32; gi = gi + 1) begin : g_rev2
    assign sh_rev[gi] = sh_o[31-gi];
  end endgenerate
  wire [31:0] sh_res = sh_l ? sh_rev : sh_o[31:0];

  reg [31:0] alu;
  always @(*) begin
    if (!alu_arith) alu = sum[31:0];
    else case (f3)
      3'b000: alu = sum[31:0];
      3'b001: alu = sh_res;
      3'b010: alu = {31'd0, lt};
      3'b011: alu = {31'd0, ltu};
      3'b100: alu = opa ^ opb;
      3'b101: alu = sh_res;
      3'b110: alu = opa | opb;
      default: alu = opa & opb;
    endcase
  end

                  
  wire        br_take = (f3[2] ? bcmp[32] : beq) ^ f3[0];
                                                              
  wire [31:0] pc_off  = {{12{ins[31]}}, p_x[12:5], p_x[4], ins[30:25], p_x[3:0], 1'b0};
  wire [31:1] pc_tgt  = pc + pc_off[31:1];
                                                                     
  wire [31:0] ag      = r1 + (mph ? {{19{a_p4[10]}}, a_p4, a_lo[1:0]} : {{20{ins[31]}}, ins[31:25], a_lo});
  wire [31:1] pc_seq  = pc + (idc ? 31'd1 : 31'd2);

         
  reg         mie, mpie;
  reg  [31:0] mscratch;
  reg  [31:1] mepc;
  reg  [3:0]  mcause;
  wire [11:0] csr_a = ins[31:20];
  reg  [31:0] csr_r;
  always @(*) begin
    case (csr_a)
      12'h300: csr_r = {19'd0, 2'b11, 3'd0, mpie, 3'd0, mie, 3'd0};
      12'h305: csr_r = {mtvec_addr_i[31:8], 8'h01};
      12'h340: csr_r = mscratch;
      12'h341: csr_r = {mepc, 1'b0};
      12'h342: csr_r = {28'd0, mcause};
      12'hF14: csr_r = hart_id_i;
      default: csr_r = 32'd0;
    endcase
  end
  wire [31:0] csr_src = f3[2] ? {27'd0, rs1} : r1;
  wire [31:0] csr_w   = (f3[1:0] == 2'b01) ? csr_src :
                        (f3[1:0] == 2'b10) ? (csr_r | csr_src) : (csr_r & ~csr_src);
  wire        csr_we  = legal & o_csr & ((f3[1:0] == 2'b01) | (rs1 != 5'd0));

                      
  wire        md_done;
  wire [31:0] md_res;
  rv_muldiv u_md (
    .clk(clk_i), .rst_n(rst_ni),
    .req(ex_go & o_m & legal),
    .op(f3), .a(r1), .b(r2),
    .done(md_done), .result(md_res)
  );

           
  wire        is_mem = legal & (o_ld | o_st);
  wire [1:0]  moff   = ag[1:0];
  wire        mis    = (f3[1:0] == 2'b10 & moff != 2'b00) | (f3[1:0] == 2'b01 & moff == 2'b11);
  wire [3:0]  bmask  = (f3[1:0] == 2'b00) ? 4'b0001 : ((f3[1:0] == 2'b01) ? 4'b0011 : 4'b1111);
  wire [6:0]  bsh    = {3'd0, bmask} << moff;
  wire [31:0] wrot   = moff[1] ? (moff[0] ? {r2[7:0], r2[31:8]}  : {r2[15:0], r2[31:16]})
                               : (moff[0] ? {r2[23:0], r2[31:24]} : r2);

  assign data_req_o   = ex_go & is_mem;
  assign data_we_o    = o_st;
  assign data_be_o    = mph ? {1'b0, bsh[6:4]} : bsh[3:0];
  assign data_addr_o  = {ag[31:2], ag[1:0] & ~{2{mph}}};                                
  assign data_wdata_o = wrot;

  wire mem_go = data_req_o & data_gnt_i;
  reg  mcap;                                                   
  assign w2_cap = mph & data_rvalid_i & ~mem_go;

               
  wire redir_e = trap | (legal & (o_jal | o_jalr | o_mret));                               
  wire br_ok   = legal & o_br;
  wire redir_c = redir_e | (br_ok & br_take);
  wire rd_go   = ex_go & ~ihold;
  wire redir   = (rd_go & redir_e) | (rd_go & br_ok & br_take);
                                                                            
  wire ex_done0 = ex_go & (is_mem ? (data_gnt_i & (mph | ~mis)) : ((legal & o_m) ? md_done : 1'b1));
  wire ex_done = ex_go & (is_mem ? (data_gnt_i & (mph | ~mis)) :
                          ((legal & o_m) ? md_done : ~(redir_c & ihold)));
  wire [31:1] tgt = trap   ? {mtvec_addr_i[31:8], 7'd0} :
                    o_mret ? mepc :
                    o_jalr ? ag[31:1] : pc_tgt;

  wire [31:0] ex_res = (o_jal | o_jalr) ? {pc_seq, 1'b0} :
                       o_csr ? csr_r :
                       o_m   ? md_res :
                       o_ld  ? (mcap ? w2d : drd) : alu;

                                                                          
                  
                                                                          
                                                                           
  wire id_ld  = started & avail & (~idv | ex_done);
  wire w_cons = (id_ld & (lov ? ~lo_c : 1'b1)) | xfer;
  wire id_ld0  = started & avail & (~idv | ex_done0);
  wire w_cons0 = (id_ld0 & (lov ? ~lo_c : 1'b1)) | xfer;
  wire can_iss = started & (~outst | instr_rvalid_i);
  wire req_e   = can_iss & (w_cons0 | ~wv);
  wire req_b   = can_iss & rd_go & br_ok;
  assign instr_req_o  = ihold | req_e | (can_iss & rd_go & redir_e) | (req_b & br_take);
  wire [31:2] fa = fb + {29'd0, finc};                                        
                                                                        
                                                                        
  assign instr_addr_o = {(redir ? tgt[31:2] : fa), ~(started | fetch_enable_i), ~started};
  wire i_go = instr_req_o & instr_gnt_i;

                                                                           
                                                                              
  wire [11:0] f_ims = (f_ins[5] & ~f_ins[4] & ~f_ins[6]) ? {f_ins[31:25], f_ins[11:7]} : f_ins[31:20];                   
  always @(posedge clk_i) if (id_ld) begin
    ins     <= f_ins;
    a_lo    <= f_ims[4:0];
    a_p4    <= {f_ims[11], f_ims[11:2]} + 11'd1;
    p_x     <= f_ins[3] ? {f_ins[19:12], f_ins[20], f_ins[24:21]} : {{8{f_ins[31]}}, f_ins[7], f_ins[11:8]};
    idc     <= is_c;
    o_lui   <= d_lui;
    o_auipc <= d_auipc;
    o_jal   <= d_jal;
    o_jalr  <= d_jalr;
    o_br    <= d_br;
    o_ld    <= d_ld;
    o_st    <= d_st;
    opimm   <= d_opimm;
    opreg   <= d_opreg;
    o_m     <= d_m;
    o_csr   <= d_csr;
    o_ebrk  <= d_ebrk;
    o_mret  <= d_mret;
    legal   <= d_legal;
    trap    <= d_trap;
    wr_rd   <= d_wr;
  end

                                                                          
                                                                          
                                                               
  wire [4:0]  f_rs1 = f_ins[19:15];
  wire [4:0]  f_rs2 = f_ins[24:20];
  wire [6:0]  f_opc = f_ins[6:0];
  wire        f_u1  = ~((f_opc == 7'b0110111) | (f_opc == 7'b0010111) | (f_opc == 7'b1101111));
  wire        f_u2  = (f_opc == 7'b0110011) | (f_opc == 7'b1100011) | (f_opc == 7'b0100011);
  wire        ex_wr   = ex_done & wr_rd;
  wire        ex_slow = o_ld | o_m;                                    
  wire [31:0] ex_fast = (o_jal | o_jalr) ? {pc_seq, 1'b0} : (o_csr ? csr_r : alu);
                                                                             
  wire [31:0] s1 = rfv0 & (32'd1 << f_rs1);
  wire [31:0] s2 = rfv0 & (32'd1 << f_rs2);
  wire [31:0] m10, m11, m20, m21;
  rv_rdport u_rp1 (.sel(s1), .q(rfq), .m0(m10), .m1(m11));
  rv_rdport u_rp2 (.sel(s2), .q(rfq), .m0(m20), .m1(m21));
  wire [31:0] rf1 = ~(m10 & m11);
  wire [31:0] rf2 = ~(m20 & m21);
  wire        e1  = ex_wr & (rd == f_rs1);
  wire        e2  = ex_wr & (rd == f_rs2);
  wire        w1  = wb_v & (wb_rd == f_rs1);
  wire        w2  = wb_v & (wb_rd == f_rs2);
  wire [31:0] v1  = e1 ? ex_fast : (w1 ? wb_res : rf1);
  wire [31:0] v2  = e2 ? ex_fast : (w2 ? wb_res : rf2);
  wire        h1  = f_u1 & (e1 ? ex_slow : (w1 & stall_wb));
  wire        h2  = f_u2 & (e2 ? ex_slow : (w2 & stall_wb));
  reg         pa, pb;                                          
  wire        fix  = idv & ~stall_wb;
  wire        a_en = id_ld | (fix & pa);
  wire        b_en = id_ld | (fix & pb);
  always @(posedge clk_i) if (a_en) a_q <= id_ld ? v1 : wb_res;
  always @(posedge clk_i) if (b_en) b_q <= id_ld ? v2 : wb_res;
  always @(posedge clk_i or negedge rst_ni)
    if (!rst_ni) begin
      pa <= 1'b0;
      pb <= 1'b0;
    end else if (id_ld) begin
      pa <= h1;
      pb <= h2;
    end else if (fix) begin
      pa <= 1'b0;
      pb <= 1'b0;
    end
  always @* ops_ok = ~(pa | pb);

  always @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      started <= 1'b0;
      outst   <= 1'b0;
      discard <= 1'b0;
      wbv     <= 1'b0;
      lov     <= 1'b0;
      skip    <= 1'b0;
      ihold   <= 1'b0;
      idv     <= 1'b0;
    end else begin
      if (redir)       idv <= 1'b0;
      else if (id_ld)  idv <= 1'b1;
      else if (ex_done) idv <= 1'b0;
      if (fetch_enable_i) started <= 1'b1;
      ihold   <= instr_req_o & ~instr_gnt_i;
      outst   <= i_go | (outst & ~instr_rvalid_i);
      discard <= redir ? (outst & ~instr_rvalid_i) : (discard & ~instr_rvalid_i);
      if (redir) begin
        wbv  <= 1'b0;
        lov  <= 1'b0;
        skip <= tgt[1];
      end else begin
        if (w_cons)      wbv <= 1'b0;
        else if (rv_use) wbv <= 1'b1;
        if (w_cons) begin
          lov  <= lov | (skip ? xfer : is_c);
          skip <= 1'b0;
        end else if (id_ld) begin
          lov  <= 1'b0;
        end
      end
    end
  end

                                
                                                         
  wire ww_clk, lo_clk;
  rv_cg u_cg_ww (.CLK(clk_i), .GATE(rv_use & ~wbv & ~w_cons),   .GCLK(ww_clk));
  rv_cg u_cg_lo (.CLK(clk_i), .GATE(w_cons),                    .GCLK(lo_clk));
  always @(posedge clk_i) if (~started | ex_done)
    pc <= ~started ? boot_addr_i[31:1] : (redir ? tgt : pc_seq);
  always @(posedge clk_i) if (~started | i_go | redir) begin
    fb   <= ~started ? boot_addr_i[31:2] : (i_go ? instr_addr_o[31:2] : tgt[31:2]);
    finc <= started & i_go;
  end
  always @(posedge ww_clk) wbw <= instr_rdata_i;
  always @(posedge lo_clk) loh <= ww[31:16];

                                                                          
                        
                                                                          
  always @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      wb_v     <= 1'b0;
      wb_ld    <= 1'b0;
      mph      <= 1'b0;
      mcap     <= 1'b0;
      mie      <= 1'b0;
      mpie     <= 1'b0;
      mcause   <= 4'd0;
    end else begin
      if (!stall_wb) begin
        wb_v  <= ex_done & wr_rd & ~(o_ld & ~data_gnt_i);
        wb_ld <= ex_done & is_mem & o_ld;
      end
      if (mem_go) mph <= ~mph & mis;
      if (mem_go)      mcap <= 1'b0;
      else if (w2_cap) mcap <= 1'b1;
      if (ex_done) begin
        if (trap) begin
          mcause <= cause;
          mpie   <= mie;
          mie    <= 1'b0;
        end else if (o_mret) begin
          mie    <= mpie;
          mpie   <= 1'b1;
        end else if (csr_we && csr_a == 12'h300) begin
          mie    <= csr_w[3];
          mpie   <= csr_w[7];
        end
      end
    end
  end

  wire wb_clk, wv_clk, ep_clk, ms_clk;
  wire mepc_we = ex_done & (trap | (csr_we & (csr_a == 12'h341)));
  wire msc_we  = ex_done & ~trap & csr_we & (csr_a == 12'h340);
  rv_cg u_cg_wb (.CLK(clk_i), .GATE(~stall_wb & ex_done),                   .GCLK(wb_clk));
  rv_cg u_cg_wv (.CLK(clk_i), .GATE(~stall_wb & ex_done),                   .GCLK(wv_clk));
  rv_cg u_cg_ep (.CLK(clk_i), .GATE(mepc_we),                               .GCLK(ep_clk));
  rv_cg u_cg_ms (.CLK(clk_i), .GATE(msc_we),                                .GCLK(ms_clk));
  always @(posedge wb_clk) begin
    wb_rd  <= rd;
    wb_f3  <= f3;
    wb_off <= moff;
    wb_mis <= mph;
  end
  always @(posedge wv_clk) wb_val <= ex_res;

  always @(posedge ep_clk or negedge rst_ni)
    if (!rst_ni) mepc <= 31'd0;
    else         mepc <= trap ? pc : csr_w[31:1];
  always @(posedge ms_clk or negedge rst_ni)
    if (!rst_ni) mscratch <= 32'd0;
    else         mscratch <= csr_w;

  wire unused = &{pulp_clock_en_i, scan_cg_en_i, dm_halt_addr_i, dm_exception_addr_i,
                  irq_i, debug_req_i, cexp[1:0]};
endmodule
