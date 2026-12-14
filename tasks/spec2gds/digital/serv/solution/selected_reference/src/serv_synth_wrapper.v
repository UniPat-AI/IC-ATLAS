module serv_synth_wrapper (
    input wire clk, input wire i_rst, input wire i_timer_irq,
    output wire [31:0] o_ibus_adr, output wire o_ibus_cyc,
    input wire [31:0] i_ibus_rdt, input wire i_ibus_ack,
    output wire [31:0] o_dbus_adr, output wire [31:0] o_dbus_dat,
    output wire [3:0] o_dbus_sel, output wire o_dbus_we,
    output wire o_dbus_cyc, input wire [31:0] i_dbus_rdt,
    input wire i_dbus_ack,
    output wire [9:0] o_waddr, output wire [1:0] o_wdata,
    output wire o_wen, output wire [9:0] o_raddr,
    input wire [1:0] i_rdata
);
    localparam BOUNDARY=0, FETCH=1, DECODE=2, READ_A=3,
        ALU_IMM=4, ALU_REG=5, ADDRESS=6, BRANCH=7, PC_ADD=8,
        WRITE_A=9, WRITE_B=10, MEMORY=11, SHIFT_COUNT=12, SHIFT=13,
        CSR_RAM=14, CSR_INTERNAL=15, CSR_STORE=16, COMPARE=17,
        TRAP_PC=18, TRAP_VALUE=19, VECTOR_PRIME=20, VECTOR_READ=21,
        RETURN_PRIME=22, RETURN_READ=23, ADDRESS_CHECK=24,
        SHIFT_PRIME=25, SHIFT_RUN=26, RESET=27, BRANCH_PAIR=28, PC_COPY=29, PC_ADVANCE=30;
    (* fsm_encoding = "none" *) reg [4:0] state;
    reg [31:0] pc, insn, a, b;
    reg [3:0] word_index;
    wire [4:0] shift_count=b[4:0];
    reg inplace_alu;
    reg carry, equal_acc, compare_result, subtract;
    reg alu_rf_left, alu_rf_right, alu_zero_right;
    reg mie, mtie, mpie, cause_irq;
    reg [3:0] cause;
    reg trap_has_value;
    reg shift_fill, shift_bit;

                                                                           
    reg is_store, is_csr, is_jalr;
    wire pc_link=is_csr || is_jalr;
    wire [2:0] f=insn[14:12];
    wire [4:0] rs1=insn[19:15], rs2=insn[24:20], rd=insn[11:7];
    wire is_load=!is_store;
    wire csr_ram=(insn[26] && insn[21:20]!=2) || insn[22:20]==5;
    wire [5:0] csr_index=!insn[26] ? 6'd33 : insn[21:20]==0 ? 6'd32 : insn[21:20]==1 ? 6'd34 : 6'd35;
    wire [31:0] csr_old=insn[26] ? {cause_irq,27'b0,cause} :
        insn[22] ? {24'b0,mtie,7'b0} : {19'b0,2'b11,7'b0,mie,3'b0};
    wire csr_do_write=f[1:0]==1 || rs1!=0;
    wire [31:0] csr_new=f[1:0]==1 ? a : f[1:0]==2 ? csr_old|a : csr_old&~a;
    wire [1:0] csr_chunk=f[1:0]==1 ? a[1:0] : f[1:0]==2 ? i_rdata|a[1:0] : i_rdata&~a[1:0];

    reg [31:0] imm;
    always @* begin
        if(i_ibus_rdt[2] && !i_ibus_rdt[6]) imm={i_ibus_rdt[31:12],12'b0};
        else if(i_ibus_rdt[3]) imm={{11{i_ibus_rdt[31]}},i_ibus_rdt[31],i_ibus_rdt[19:12],i_ibus_rdt[20],i_ibus_rdt[30:21],1'b0};
        else if(fetch_is_branch) imm={{19{i_ibus_rdt[31]}},i_ibus_rdt[31],i_ibus_rdt[7],i_ibus_rdt[30:25],i_ibus_rdt[11:8],1'b0};
        else if(fetch_is_store) imm={{20{i_ibus_rdt[31]}},i_ibus_rdt[31:25],i_ibus_rdt[11:7]};
        else if(fetch_is_reg) imm=0;
        else imm={{20{i_ibus_rdt[31]}},i_ibus_rdt[31:20]};
    end
    reg [3:0] pc_increment_carry;
    wire [31:0] pc_next={pc[31:26]+pc_increment_carry[3],
        pc[25:20]+pc_increment_carry[2], pc[19:14]+pc_increment_carry[1],
        pc[13:8]+pc_increment_carry[0], pc[7:2]+6'd1, 2'b0};
    wire [1:0] alu_left=alu_rf_left ? i_rdata : a[1:0];
    wire [1:0] alu_right=alu_rf_right ? i_rdata : b[1:0];
    wire [1:0] adder_right=alu_right^{2{subtract}};
    wire [1:0] adder_p=alu_left^adder_right;
    wire [1:0] adder_g=alu_left&adder_right;
    wire carry_mid=adder_g[0] | (adder_p[0]&carry);
    wire carry_out=adder_g[1] | (adder_p[1]&adder_g[0]) | (adder_p[1]&adder_p[0]&carry);
    wire [2:0] sum={carry_out,adder_p[1]^carry_mid,adder_p[0]^carry};
    wire less_unsigned=!sum[2];
    wire less_signed=alu_left[1]!=alu_right[1] ? alu_left[1] : less_unsigned;
    wire less=f[0] ? less_unsigned : less_signed;
    wire equal_now=equal_acc && alu_left==alu_right;
    wire branch_taken=f[2] ? ((f[1] ? less_unsigned : less_signed)^f[0]) : (equal_now^f[0]);
    wire branch_dual=rs1!=0 && rs2!=0;
    wire [1:0] branch_right={2{alu_rf_right}} & i_rdata;
    wire branch_equal=alu_left==branch_right;
    wire branch_pair_less=(word_index==0 && !f[1] && alu_left[1]!=branch_right[1]) ?
                          alu_left[1] : alu_left<branch_right;
    wire branch_pair_taken=(f[2] ? branch_pair_less : branch_equal)^f[0];
    reg [1:0] alu_value;
    always @* begin
        case(f)
            0: alu_value=sum[1:0];
            4: alu_value=alu_left^alu_right;
            6: alu_value=alu_left|alu_right;
            7: alu_value=alu_left&alu_right;
            default: alu_value=0;
        endcase
    end
    wire last=word_index==15;
    wire read_a_done=last || (is_store && ((f[1:0]==0 && word_index==3) || (f[1:0]==1 && word_index==7)));
    wire tail_zero=!(|b[11:2]), tail_ones=&b[11:2];
    wire add_identity=(tail_zero && b[1:0]==0 && carry==subtract) ||
                      (tail_ones && &b[1:0] && carry!=subtract);
    wire early_identity=state==ALU_IMM && inplace_alu &&
        ((f==0 && add_identity) || ((f==4 || f==6) && tail_zero) || (f==7 && tail_ones));
    wire pc_identity=(~|b[20:0] && !carry) || (&b[20:0] && carry);
    wire pc_early=(is_csr || rd==0) && pc_identity;
    wire [3:0] next_word=word_index+1'b1;
    wire [4:0] after_a=is_store ? ADDRESS :
        is_csr ? (csr_ram ? (f[1:0]==1 && rd==0 ? CSR_STORE : CSR_RAM) : CSR_INTERNAL) : ALU_REG;
    wire [6:0] fetch_op=i_ibus_rdt[6:0];
    wire [2:0] fetch_f=i_ibus_rdt[14:12];
    wire [4:0] fetch_rs1=i_ibus_rdt[19:15], fetch_rs2=i_ibus_rdt[24:20], fetch_rd=i_ibus_rdt[11:7];
    wire fetch_advance=fetch_op[4] && (!fetch_op[6] || fetch_f!=0);
    wire fetch_is_reg=!fetch_op[6] && fetch_op[5] && fetch_op[4] && !fetch_op[2];
    wire fetch_is_imm=!fetch_op[6] && !fetch_op[5] && fetch_op[4] && !fetch_op[2];
    wire fetch_is_branch=fetch_op[6] && !fetch_op[4] && !fetch_op[2];
    wire fetch_is_store=!fetch_op[6] && fetch_op[5] && !fetch_op[4];
    wire fetch_is_load=!fetch_op[6] && !fetch_op[5] && !fetch_op[4];
    wire fetch_is_shift=(fetch_is_reg || fetch_is_imm) && (fetch_f==1 || fetch_f==5);
    wire fetch_is_compare=(fetch_is_reg || fetch_is_imm) && (fetch_f==2 || fetch_f==3);
    wire fetch_is_csr=fetch_op[6] && fetch_op[4] && fetch_f!=0;
    wire fetch_csr_ram=(i_ibus_rdt[26] && i_ibus_rdt[21:20]!=2) || i_ibus_rdt[22:20]==5;
    wire [5:0] fetch_csr_index=!i_ibus_rdt[26] ? 6'd33 : i_ibus_rdt[21:20]==0 ? 6'd32 : i_ibus_rdt[21:20]==1 ? 6'd34 : 6'd35;
    wire fetch_csr_do_write=fetch_f[1:0]==1 || fetch_rs1!=0;
    wire fetch_decode_subtract=(fetch_is_reg && fetch_f==0 && i_ibus_rdt[30]) || fetch_is_compare || fetch_is_branch;
    wire fetch_need_a=((fetch_is_reg && !fetch_is_shift && fetch_rs1!=fetch_rs2) && fetch_rs1!=0 && fetch_rs2!=0) ||
                (fetch_is_store && fetch_rs2!=0) || (fetch_is_csr && !fetch_f[2] && fetch_rs1!=0);
    wire [4:0] fetch_after_a=fetch_is_reg && fetch_rs2!=0 ? SHIFT_COUNT : SHIFT;
    reg [5:0] read_index;
    reg [3:0] read_word;
                                                                     
    wire [3:0] shift_word=f[2] ? word_index : ~word_index;
    wire [4:0] shift_distance={1'b0,shift_count[4:1]}+shift_count[0];
    wire [4:0] shift_address=b[9:5];
    wire [1:0] shift_chunk=shift_address[4] ? {2{shift_fill}} : i_rdata;
    wire [1:0] shift_result=!shift_count[0] ? shift_chunk :
                            f[2] ? {shift_chunk[0],shift_bit} : {shift_bit,shift_chunk[1]};
    always @* begin
        read_index=0;
        read_word=next_word;
        case(state)
            FETCH: if(i_ibus_ack) begin
                read_word=0;
                if(fetch_is_shift) begin
                    read_index={1'b0,fetch_is_reg && fetch_rs2!=0 ? fetch_rs2 : fetch_rs1};
                    if(!fetch_is_reg || fetch_rs2==0) read_word=15;
                end else if(fetch_is_branch) begin
                    read_index={1'b0,fetch_rs1!=0 ? fetch_rs1 : fetch_rs2};
                    read_word=fetch_f[2] ? 4'd15 : 4'd0;
                end else if(fetch_need_a) read_index={1'b0,fetch_is_store ? fetch_rs2 : fetch_rs1};
                else if(fetch_is_reg || fetch_is_branch) read_index={1'b0,fetch_rs2==0 ? fetch_rs1 : fetch_rs2};
                else if(fetch_is_load || fetch_is_store || fetch_is_imm || fetch_op==7'h67) read_index={1'b0,fetch_rs1};
                else if(fetch_is_csr && fetch_csr_ram) read_index=fetch_csr_index;
            end
            READ_A: begin
                read_index={1'b0,is_store ? rs2 : rs1};
                if(read_a_done) begin
                    read_word=0;
                    if(is_store) read_index={1'b0,rs1};
                    else if(is_csr) read_index=csr_ram ? csr_index : 6'd0;
                    else read_index={1'b0,rs2};
                end
            end
            ALU_REG: read_index={1'b0,rs2};
            BRANCH_PAIR: begin read_index={1'b0,rs2}; read_word=word_index^{4{f[2]}}; end
            BRANCH: begin
                read_index={1'b0,rs1!=0 ? rs1 : rs2};
                read_word=next_word^{4{f[2]}};
            end
            SHIFT_COUNT: begin
                read_index={1'b0,rs2};
                if(word_index==2) begin read_index={1'b0,rs1}; read_word=15; end
            end
            SHIFT: begin
                read_index={1'b0,rs1};
                read_word=f[2] ? shift_count[4:1] : 4'd15-shift_count[4:1];
            end
            SHIFT_PRIME: begin read_index={1'b0,rs1}; read_word=shift_address[3:0]; end
            SHIFT_RUN: begin
                read_index={1'b0,rs1};
                read_word=shift_address[3:0]+(f[2] ? 4'd1 : 4'd15);
            end
            ALU_IMM,ADDRESS: read_index={1'b0,rs1};
            CSR_RAM: read_index=csr_index;
            VECTOR_PRIME,VECTOR_READ: begin read_index=33; if(state==VECTOR_PRIME) read_word=0; end
            RETURN_PRIME,RETURN_READ: begin read_index=34; if(state==RETURN_PRIME) read_word=0; end
        endcase
    end
    assign o_raddr={read_index,read_word};
    wire normal_write=state==ALU_IMM || state==ALU_REG || state==WRITE_A || state==WRITE_B ||
                      state==COMPARE || state==CSR_RAM || state==SHIFT_RUN ||
                      (state==PC_ADD && !is_csr);
    wire load_write=state==MEMORY && i_dbus_ack && is_load;
    assign o_wen=!i_rst && (((normal_write || load_write) && rd!=0) || state==CSR_STORE || state==TRAP_PC || state==TRAP_VALUE);
    wire [5:0] write_index=state==CSR_STORE ? csr_index : state==TRAP_PC ? 6'd34 :
                           state==TRAP_VALUE ? 6'd35 : {1'b0,rd};
    assign o_waddr={write_index,state==SHIFT_RUN ? shift_word : word_index};
    reg link_carry;
    wire [2:0] link_sum={1'b0,a[1:0]}+(word_index==1 || link_carry);
    assign o_wdata=({2{state==ALU_IMM || state==ALU_REG}} & alu_value) |
                  ({2{load_write}} & load_value[1:0]) |
                  ({2{state==COMPARE}} & {1'b0,compare_result}) |
                  ({2{state==CSR_RAM}} & i_rdata) |
                  ({2{state==SHIFT_RUN}} & shift_result) |
                  ({2{state==PC_ADD && !pc_link}} & sum[1:0]) |
                  ({2{(state==PC_ADD && pc_link) || (state==WRITE_A && is_jalr)}} & link_sum[1:0]) |
                  ({2{state==WRITE_B || state==TRAP_VALUE}} & b[1:0]) |
                  ({2{(state==WRITE_A && !is_jalr) || state==TRAP_PC || state==CSR_STORE}} & a[1:0]);

    assign o_ibus_adr={pc[31:2],2'b0};
    wire irq_pending=i_timer_irq && mie && mtie;
    assign o_ibus_cyc=!i_rst && (state==FETCH || (state==BOUNDARY && !irq_pending));
    assign o_dbus_adr={b[31:2],2'b0};
    assign o_dbus_dat=f[1] ? a : f[0] ? {2{a[31:16]}} : {4{a[31:24]}};
    assign o_dbus_sel=f[1] ? 4'b1111 : f[0] ? (b[1] ? 4'b1100 : 4'b0011) : 4'b1<<b[1:0];
    assign o_dbus_we=is_store;
    assign o_dbus_cyc=state==MEMORY;
    wire [15:0] load_half=b[1] ? i_dbus_rdt[31:16] : i_dbus_rdt[15:0];
    wire [7:0] load_byte=b[0] ? load_half[15:8] : load_half[7:0];
    wire [31:0] load_value=f[1] ? i_dbus_rdt :
                           f[0] ? {{16{load_half[15]&&!f[2]}},load_half} : {{24{load_byte[7]&&!f[2]}},load_byte};
    wire misaligned=(f[1:0]==2 && |b[1:0]) || (f[1:0]==1 && b[0]);
    wire finishing_misaligned=(f[1:0]==2 && |b[3:2]) || (f[1:0]==1 && b[2]);

    integer pc_part;
    always @(posedge clk) begin
        if(i_rst) pc<=0;
        else if(state==PC_ADVANCE || (state==FETCH && i_ibus_ack && fetch_advance) ||
                (state==MEMORY && i_dbus_ack)) pc<=pc_next;
        else if(state==PC_COPY || state==ADDRESS_CHECK) pc<={b[31:2],2'b0};
        else if(state==PC_ADD && pc_link) begin
            for(pc_part=1; pc_part<16; pc_part=pc_part+1)
                if(word_index==pc_part) pc[2*pc_part+:2]<=sum[1:0];
        end
    end

    always @(posedge clk) begin
        if(i_rst) begin
            state<=BOUNDARY;
            word_index<=0;
            mie<=0; mtie<=0; mpie<=0; cause<=0; cause_irq<=0;
        end else begin
            case(state)
                BOUNDARY: begin
                    pc_increment_carry<={&pc[25:2],&pc[19:2],&pc[13:2],&pc[7:2]};
                    word_index<=0;
                    if(irq_pending) begin
                        a<=pc;
                        state<=TRAP_PC;
                        trap_has_value<=0;
                        cause<=7; cause_irq<=1;
                        mpie<=mie; mie<=0;
                    end else state<=FETCH;
                end
                FETCH: if(i_ibus_ack) begin
                    is_store<=fetch_is_store;
                    is_csr<=fetch_is_csr || fetch_is_branch;
                    is_jalr<=fetch_op==7'h67 || fetch_op==7'h6f;
                    inplace_alu<=fetch_rd==fetch_rs1 && (fetch_is_imm || (fetch_is_reg && fetch_rs2==0));
                    insn<={i_ibus_rdt[31:2],2'b11};
                    b<=imm;
                    word_index<=0;
                    subtract<=fetch_decode_subtract;
                    alu_rf_left<=fetch_is_imm || fetch_is_load || fetch_is_store || fetch_op==7'h67 || ((fetch_is_reg || fetch_is_branch) && fetch_rs2==0) || (fetch_is_reg && fetch_rs1==fetch_rs2);
                    alu_rf_right<=(fetch_is_reg || fetch_is_branch) && fetch_rs2!=0;
                    alu_zero_right<=fetch_is_branch && fetch_rs2==0;
                    carry<=fetch_decode_subtract;
                    link_carry<=0;
                    equal_acc<=1;
                    a<=fetch_is_csr && fetch_f[2] ? {27'b0,fetch_rs1} : 32'b0;
                    if(((fetch_is_reg || fetch_is_imm || fetch_op==7'h37 || fetch_op==7'h17) && fetch_rd==0) ||
                       (fetch_is_csr && fetch_rd==0 && !fetch_csr_do_write)) state<=BOUNDARY;
                    else if(fetch_is_branch && (fetch_rs1==fetch_rs2 || (fetch_f[2:1]==3 && fetch_rs2==0))) begin
                        carry<=0;
                        subtract<=0;
                        alu_rf_left<=0; alu_rf_right<=0; alu_zero_right<=0;
                        a<=pc;
                        state<=(fetch_f[2] ? fetch_f[0] : !fetch_f[0]) ? PC_ADD : PC_ADVANCE;
                    end
                    else if(fetch_need_a) state<=READ_A;
                    else if(fetch_is_shift) state<=fetch_after_a;
                    else if(fetch_is_reg) state<=fetch_rs2==0 ? ALU_IMM : ALU_REG;
                    else if(fetch_is_imm) state<=ALU_IMM;
                    else if(fetch_is_branch) state<=fetch_rs1!=0 && fetch_rs2!=0 ? BRANCH_PAIR : BRANCH;
                    else if(fetch_is_load || fetch_is_store || fetch_op==7'h67) state<=ADDRESS;
                    else if(fetch_is_csr) state<=fetch_csr_ram ? (fetch_f[1:0]==1 && fetch_rd==0 ? CSR_STORE : CSR_RAM) : CSR_INTERNAL;
                    else case(fetch_op)
                        7'h37: state<=WRITE_B;
                        7'h17,7'h6f: begin state<=PC_ADD; a<=pc; end
                        7'h73: begin
                            if(i_ibus_rdt[21]) state<=RETURN_PRIME;
                            else begin
                                a<=pc; state<=TRAP_PC; trap_has_value<=0;
                                cause<=i_ibus_rdt[20] ? 3 : 11; cause_irq<=0;
                                mpie<=mie; mie<=0;
                            end
                        end
                        default: state<=BOUNDARY;
                    endcase
                end
                READ_A: begin
                    a<={i_rdata,a[31:2]};
                    word_index<=next_word;
                    if(read_a_done) begin word_index<=0; state<=after_a; end
                end
                ALU_IMM,ALU_REG: begin
                    a<={2'b0,a[31:2]};
                    b<={{2{b[31]}},b[31:2]};
                    carry<=sum[2];
                    word_index<=next_word;
                    if(last || early_identity) begin
                        if(f[2:1]==1) begin compare_result<=less; state<=COMPARE; end
                        else state<=BOUNDARY;
                    end
                end
                COMPARE: state<=BOUNDARY;
                PC_ADVANCE: state<=BOUNDARY;
                ADDRESS: begin
                    b<={sum[1:0],b[31:2]};
                    carry<=sum[2];
                    word_index<=next_word;
                    if(last) begin
                        if(is_jalr) state<=ADDRESS_CHECK;
                        else if(finishing_misaligned) begin
                            a<=pc; state<=TRAP_PC; trap_has_value<=1;
                            cause<=is_store ? 6 : 4; cause_irq<=0;
                            mpie<=mie; mie<=0;
                        end else state<=MEMORY;
                    end
                end
                ADDRESS_CHECK: begin
                    a<=pc;
                    state<=rd!=0 ? WRITE_A : BOUNDARY;
                end
                BRANCH_PAIR: begin
                    a[1:0]<=i_rdata;
                    state<=BRANCH;
                end
                BRANCH: begin
                    word_index<=next_word;
                    if(!branch_equal || last || (f[2] && !f[1] && rs2==0)) begin
                        word_index<=0;
                        carry<=0;
                        subtract<=0;
                        alu_rf_left<=0; alu_rf_right<=0; alu_zero_right<=0;
                        a<=pc;
                        state<=branch_pair_taken ? PC_ADD : PC_ADVANCE;
                    end else state<=branch_dual ? BRANCH_PAIR : BRANCH;
                end
                PC_ADD: begin
                    a<={2'b0,a[31:2]};
                    b<={{2{b[31]}},b[31:2]};
                    carry<=sum[2];
                    link_carry<=link_sum[2];
                    word_index<=next_word;
                    if(last || pc_early) begin
                        state<=BOUNDARY;
                    end
                end
                PC_COPY: state<=BOUNDARY;
                WRITE_A,WRITE_B: begin
                    link_carry<=link_sum[2];
                    a<={2'b0,a[31:2]};
                    b<={2'b0,b[31:2]};
                    word_index<=next_word;
                    if(last) begin
                        state<=BOUNDARY;
                    end
                end
                SHIFT_COUNT: begin
                    b[4:0]<={i_rdata,shift_count[4:2]};
                    word_index<=next_word;
                    if(word_index==2) begin
                        b[4:0]<={i_rdata[0],shift_count[4:1]};
                        word_index<=0; state<=SHIFT;
                    end
                end
                SHIFT: begin
                    shift_fill<=f[2] && insn[30] && i_rdata[1];
                    b[9:5]<=f[2] ? shift_distance : 5'd15-shift_distance;
                    state<=shift_count[0] ? SHIFT_PRIME : SHIFT_RUN;
                end
                SHIFT_PRIME: begin
                    shift_bit<=f[2] ? i_rdata[1] : i_rdata[0];
                    state<=SHIFT_RUN;
                end
                SHIFT_RUN: begin
                    b[9:5]<=shift_address+(f[2] ? 5'd1 : 5'd31);
                    shift_bit<=f[2] ? shift_chunk[1] : shift_chunk[0];
                    word_index<=next_word;
                    if(last) state<=BOUNDARY;
                end
                MEMORY: if(i_dbus_ack) begin
                    a<={2'b0,load_value[31:2]};
                    word_index<=1;
                    state<=is_load && rd!=0 ? WRITE_A : BOUNDARY;
                end
                CSR_RAM: begin
                    a<={csr_chunk,a[31:2]};
                    word_index<=next_word;
                    if(last) begin
                        if(csr_do_write) state<=CSR_STORE;
                        else state<=BOUNDARY;
                    end
                end
                CSR_STORE: begin
                    a<={2'b0,a[31:2]};
                    word_index<=next_word;
                    if(last) state<=BOUNDARY;
                end
                CSR_INTERNAL: begin
                    b<=csr_old;
                    state<=rd!=0 ? WRITE_B : BOUNDARY;
                    if(csr_do_write) begin
                        if(insn[26]) begin cause_irq<=csr_new[31]; cause<=csr_new[3:0]; end
                        else if(insn[22]) mtie<=csr_new[7];
                        else mie<=csr_new[3];
                    end
                end
                TRAP_PC: begin
                    a<={2'b0,a[31:2]};
                    word_index<=next_word;
                    if(last) state<=trap_has_value ? TRAP_VALUE : VECTOR_PRIME;
                end
                TRAP_VALUE: begin
                    b<={2'b0,b[31:2]};
                    word_index<=next_word;
                    if(last) state<=VECTOR_PRIME;
                end
                VECTOR_PRIME: state<=VECTOR_READ;
                RETURN_PRIME: state<=RETURN_READ;
                VECTOR_READ,RETURN_READ: begin
                    b<={i_rdata,b[31:2]};
                    word_index<=next_word;
                    if(last) begin
                        state<=PC_COPY;
                        if(state==RETURN_READ) mie<=mpie;
                    end
                end
                default: state<=BOUNDARY;
            endcase
        end
    end
endmodule
