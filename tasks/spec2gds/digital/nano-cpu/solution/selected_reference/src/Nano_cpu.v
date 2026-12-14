module Nano_cpu (
    input wire clk, reset, run,
    output wire [7:0] state,
    output reg [7:0] flags,
    output reg [11:0] code_add,
    input wire [7:0] code,
    output reg [10:0] data_add,
    input wire [15:0] din,
    output wire [15:0] dout,
    output reg data_we,
    output wire [7:0] stk_add,
    input wire [15:0] sin,
    output wire [15:0] sout,
    output reg stk_we,
    output reg [7:0] io_add,
    input wire [7:0] io_i,
    output reg [7:0] io_o,
    output reg io_we,
    input wire int0, int1, int2,
    output wire [31:0] r_out
);
    localparam STOP=0, START=3, FETCH=2, IMM_HI=1, IMM_LO=4,
        BYTE_OP=5, IO_IMM_ADDR=6, IO_READ=7, IO_WRITE=8,
        MEM_PTR=9, MEM_READ=10, MEM_WRITE=11, MEM_UPDATE=12,
        MEM_COUNT=13, MEM_COUNT_WRITE=14, MEM_COMPARE=15,
        PUSH=16, POP=17, USER_READ=18, USER_WRITE=19,
        ALU=20, MUL=21, MAC=22, IRQ_SAVE=23,
        IRQ_READ=24, IRQ_WRITE=25, IRQ_RESTORE=26;
    (* fsm_encoding = "none" *) reg [4:0] phase;
    assign state = phase == STOP ? 8'h00 : phase == START ? 8'h01 :
                   phase == FETCH ? 8'h02 : 8'h80;
    reg [15:0] A, B, I, J, N, M;
    reg [31:0] R, ACC;
    reg [7:0] SP, USP;
    reg [7:0] op, high_byte;
    wire [10:0] pointer_addr = {high_byte[2:0],io_o};
    wire [10:0] pointer_next = op >= 8'h53 ? data_add : data_add + 11'd1;
    reg stack_user, stack_push;
    reg irq_active, irq_saved;
    reg [1:0] irq_select, frame_step;
    reg [32:0] mul_sum, mul_carry;
    assign r_out = R;

    wire irq = (int0 | int1 | int2) & ~irq_active;
    wire retain_opcode = !code[7] && !(code >= 8'h29 && code <= 8'h2d) &&
        !(code >= 8'h5b && code <= 8'h5d) &&
        !(code >= 8'h62 && code <= 8'h69) && code[7:1] != 7'h38;
    reg initial_code_valid;
    always @(posedge clk or posedge reset) begin
        if (reset) initial_code_valid <= 1'b1;
        else if (phase != STOP) initial_code_valid <= 1'b0;
    end
    wire startup_word = code == 8'h01 || code == 8'h12 ||
        (code >= 8'h3b && code <= 8'h54) || code[7:1] == 7'h39;
    wire fetching = phase[4:1] == 4'd1;
    wire [7:0] sp_dec = SP - 8'd1;
    assign stk_add = stack_user ? USP : (stack_push ? sp_dec : SP);
    wire [2:0] branch_index = code[2:0] - 3'd2;
    wire skip_branch = fetching && code >= 8'h02 && code <= 8'h11 &&
        (flags[branch_index] == (code >= 8'h0a));
    wire [11:0] next_ip = code_add + (skip_branch ? 12'd3 : 12'd1);
    wire [11:0] return_ip = code_add + 12'd1;
    wire [11:0] target = {high_byte[3:0], code};
    wire [10:0] address = {high_byte[2:0], code};

    reg [15:0] stack_value;
    assign sout = stack_value & {16{stk_we}};
    always @* begin
        if (phase == IRQ_SAVE) begin
            case (frame_step)
                0: stack_value = {4'b0,code_add};
                1: stack_value = R[15:0];
                2: stack_value = R[31:16];
                default: stack_value = {8'b0,flags};
            endcase
        end else begin
            case (op)
                8'h12: stack_value = {4'b0,return_ip};
                8'h16,8'h56: stack_value = B;
                8'h17: stack_value = I;
                8'h18: stack_value = J;
                8'h19: stack_value = N;
                8'h1a: stack_value = M;
                8'h57: stack_value = R[15:0];
                8'h58: stack_value = R[31:16];
                default: stack_value = A;
            endcase
        end
    end

    reg [15:0] store_value;
    always @* begin
        case (op)
            8'h42,8'h48,8'h4e: store_value = B;
            8'h43,8'h49,8'h4f: store_value = R[15:0];
            8'h44,8'h4a,8'h50: store_value = R[31:16];
            default: store_value = A;
        endcase
    end
    wire mem_post = op >= 8'h4d && op <= 8'h54;
    wire [15:0] memory_temp = {high_byte,io_o};
    wire [15:0] memory_value = (op >= 8'h72 || (mem_post && phase == FETCH)) ? memory_temp : store_value;
    assign dout = memory_value & {16{data_we}};
    wire mem_load_b = op == 8'h46 || op == 8'h4c || op == 8'h52 || op == 8'h54;
    wire mem_store = op <= 8'h44 || (op >= 8'h47 && op <= 8'h4a) ||
        (op >= 8'h4d && op <= 8'h50);

    wire mul_prepare = fetching && (code[7:1] == 7'h2f || code[7:1] == 7'h30);
    wire signed [16:0] mul_a = {code[0] & A[15], A};
    wire [15:0] mul_b = B & {16{mul_prepare}};
    wire [32:0] partial_sum, partial_carry;
    wire [32:0] mul_acc = {1'b0,ACC} & {33{mul_prepare && code[5]}};
    Nano_mulacc16 multiplier(mul_a, mul_b, code[0], mul_acc, partial_sum, partial_carry);
    wire alu_ab = fetching && (code == 8'h5b || code == 8'h5c);
    wire alu_signed = code == 8'h5c;
    wire alu_acc = fetching && code == 8'h5d;
    wire alu_i = fetching && code == 8'h70;
    wire alu_j = fetching && code == 8'h71;
    wire alu_mem = phase == MEM_COMPARE;
    wire alu_mul = phase == MUL;
    wire mul_move = code == 8'h29 && !irq && !op[5];
    wire [32:0] alu_a =
        ({33{alu_ab}} & {{17{alu_signed && A[15]}},A}) |
        ({33{alu_acc}} & {1'b0,ACC}) |
        ({33{alu_i}} & {17'b0,I}) |
        ({33{alu_j}} & {17'b0,J}) |
        ({33{alu_mem}} & {17'b0,memory_temp}) |
        ({33{alu_mul}} & mul_sum);
    wire [32:0] alu_b =
        ({33{alu_ab}} & {{17{alu_signed && B[15]}},B}) |
        ({33{alu_acc}} & {1'b0,R}) |
        ({33{alu_i}} & {17'b0,N}) |
        ({33{alu_j}} & {17'b0,M}) |
        ({33{alu_mem}} & {17'b0,din}) |
        ({33{alu_mul}} & mul_carry);
    wire alu_sub = alu_i || alu_j || alu_mem;
    wire [32:0] work;
    Nano_adder arithmetic_adder(alu_a, alu_b, alu_sub, work);

    function [7:0] arithmetic_flags;
        input [32:0] value;
        input [1:0] kind;
        reg equal_sign, c16, c32;
        begin
            equal_sign = A[15] == B[15];
            c16 = 0; c32 = 0;
            if (kind == 0) begin
                c16 = equal_sign && (A[15] != value[15]);
                c32 = equal_sign && (A[15] != value[31]);
            end
            if (kind == 1) begin
                c16 = equal_sign && value[15];
                c32 = equal_sign && value[31];
            end
            arithmetic_flags = {c32,value[32],value[31],value[31:0]==0,
                                c16,value[16],value[15],value[15:0]==0};
        end
    endfunction

    reg [15:0] logic_value;
    always @* begin
        case (code)
            8'h65: logic_value = ~A;
            8'h66: logic_value = ~B;
            8'h67: logic_value = A & B;
            8'h68: logic_value = A | B;
            default: logic_value = A ^ B;
        endcase
    end
    wire shift_left = code == 8'h64;
    wire shift_active = fetching && code >= 8'h62 && code <= 8'h64;
    wire [5:0] shift_amount = A[5:0] & {6{shift_active}};
    wire shift_sign = code == 8'h63 && ACC[31];
    wire [32:0] shift_input, shifted, shift_result;
    genvar bitno;
    generate for (bitno=0; bitno<33; bitno=bitno+1) begin: shifter
        wire [32:0] source_bits = {1'b0,ACC};
        assign shift_input[bitno] = shift_left ? source_bits[32-bitno] :
            (bitno==32 ? shift_sign : source_bits[bitno]);
        assign shift_result[bitno] = shift_left ? shifted[32-bitno] : shifted[bitno];
    end endgenerate
    assign shifted = $signed({shift_sign,shift_input}) >>> shift_amount;

    wire [15:0] counter_value = (code == 8'h6c || code == 8'h6f) ? J : I;
    wire [15:0] counter_next = counter_value + ((code == 8'h6e || code == 8'h6f) ? 16'hffff : 16'd1);

    reg reg_write;
    reg [2:0] reg_dest;
    reg [15:0] reg_data;
    always @* begin
        reg_write = 0;
        reg_dest = 0;
        reg_data = 0;
        case (phase)
            FETCH,START: if (!irq) begin
                reg_write = 1;
                case (code)
                    8'h21: reg_data = B;
                    8'h22: reg_data = I;
                    8'h23: reg_data = J;
                    8'h24,8'h27: begin reg_data = R[15:0]; reg_dest = code[0]; end
                    8'h25,8'h28: begin reg_data = R[31:16]; reg_dest = !code[0]; end
                    8'h26: begin reg_data = A; reg_dest = 1; end
                    8'h2e,8'h2f: begin reg_data = ACC[15:0]; reg_dest = code[0]; end
                    8'h30,8'h31: begin reg_data = ACC[31:16]; reg_dest = code[0]; end
                    8'h32,8'h33: begin reg_data = {8'b0,SP}; reg_dest = code[0]; end
                    8'h34,8'h35: begin reg_data = {8'b0,USP}; reg_dest = code[0]; end
                    8'h6b,8'h6e: begin reg_data = counter_next; reg_dest = 2; end
                    8'h6c,8'h6f: begin reg_data = counter_next; reg_dest = 3; end
                    default: reg_write = 0;
                endcase
            end
            IMM_LO: if (op >= 8'h3b && op <= 8'h40) begin
                reg_write = 1; reg_dest = op-8'h3b; reg_data = {high_byte,code};
            end
            MEM_READ: begin reg_write = 1; reg_dest = mem_load_b; reg_data = din; end
            POP: if (op != 8'h13) begin reg_write = 1; reg_dest = op-8'h1b; reg_data = sin; end
            USER_READ: begin reg_write = 1; reg_dest = !op[0]; reg_data = sin; end
            IO_READ: begin reg_write = 1; reg_data = {8'b0,io_i}; end
            default: begin end
        endcase
    end
    always @(posedge clk or posedge reset) begin
        if (reset) begin
            A <= 0; B <= 0; I <= 0; J <= 0; N <= 0; M <= 0;
        end else if (reg_write) begin
            case (reg_dest)
                0: A <= reg_data; 1: B <= reg_data;
                2: I <= reg_data; 3: J <= reg_data;
                4: N <= reg_data; 5: M <= reg_data;
            endcase
        end
    end

    always @(posedge clk or posedge reset) begin
        if (reset) begin
            phase <= STOP;
            flags <= 0; code_add <= 0; data_add <= 0; io_add <= 0;
            stack_user <= 0; stack_push <= 0;
            data_we <= 0; stk_we <= 0; io_we <= 0;
            R <= 0; ACC <= 0; SP <= 0; USP <= 0;
            irq_active <= 0; irq_saved <= 0;
        end else begin
            data_we <= 0; stk_we <= 0; io_we <= 0;
            if ((fetching || (phase == STOP && !run)) && irq) begin
                irq_active <= 1;
                irq_saved <= fetching;
                irq_select <= int0 ? 0 : (int1 ? 1 : 2);
                io_add <= 8'h01;
                frame_step <= 0;
                if (fetching) begin
                    stack_user <= 0; stack_push <= 0;
                    stk_we <= 1;
                    phase <= IRQ_SAVE;
                end else phase <= IRQ_READ;
            end else case (phase)
                STOP: if (run) begin
                    code_add <= 0; phase <= START;
                    if (initial_code_valid && !irq && startup_word) begin
                        op <= code; code_add <= 12'd1; phase <= IMM_HI;
                    end
                end
                FETCH,START: begin
                    phase <= FETCH;
                    if (retain_opcode) op <= code;
                    code_add <= next_ip;
                    case (code)
                        8'h00: begin end
                        8'h02,8'h03,8'h04,8'h05,8'h06,8'h07,8'h08,8'h09,
                        8'h0a,8'h0b,8'h0c,8'h0d,8'h0e,8'h0f,8'h10,8'h11:
                            if (!skip_branch) phase <= IMM_HI;
                        8'h01,8'h12,
                        8'h3b,8'h3c,8'h3d,8'h3e,8'h3f,8'h40,
                        8'h41,8'h42,8'h43,8'h44,8'h45,8'h46,8'h47,8'h48,8'h49,
                        8'h4a,8'h4b,8'h4c,8'h4d,8'h4e,8'h4f,8'h50,8'h51,8'h52,
                        8'h53,8'h54,8'h72,8'h73: phase <= IMM_HI;
                        8'h13,8'h1b,8'h1c,8'h1d,8'h1e,8'h1f,8'h20: begin
                            SP <= sp_dec; stack_user <= 0; stack_push <= 0; phase <= POP;
                        end
                        8'h14: begin
                            if (irq_saved) begin
                                SP <= sp_dec; stack_user <= 0; stack_push <= 0; frame_step <= 0;
                                phase <= IRQ_RESTORE;
                            end else begin irq_active <= 0; phase <= STOP; end
                        end
                        8'h15,8'h16,8'h17,8'h18,8'h19,8'h1a: begin
                            stack_user <= 0; stack_push <= 1; stk_we <= 1; SP <= SP+8'd1;
                        end
                        8'h21,8'h22,8'h23,8'h24,8'h25,8'h26,8'h27,8'h28: begin end
                        8'h29: ACC <= R;
                        8'h2a: ACC[15:0] <= A;
                        8'h2b: ACC[15:0] <= B;
                        8'h2c: ACC[31:16] <= A;
                        8'h2d: ACC[31:16] <= B;
                        8'h2e,8'h2f,8'h30,8'h31,8'h32,8'h33,8'h34,8'h35: begin end
                        8'h36: USP <= SP;
                        8'h37: USP <= A[7:0];
                        8'h38: USP <= B[7:0];
                        8'h39: USP <= R[7:0];
                        8'h3a,8'h74,8'h75,8'h76: phase <= BYTE_OP;
                        8'h55,8'h56,8'h57,8'h58: begin
                            stack_user <= 1; stack_push <= 0; stk_we <= 1;
                        end
                        8'h59,8'h5a: begin stack_user <= 1; stack_push <= 0; phase <= USER_READ; end
                        8'h5b,8'h5c,8'h5d,8'h70,8'h71: begin
                            if (code == 8'h5d) ACC <= work[31:0]; else R <= work[31:0];
                            flags <= arithmetic_flags(work,code >= 8'h70 ? 2 : 0);
                        end
                        8'h62,8'h63,8'h64: begin
                            R <= shift_result[31:0]; flags <= arithmetic_flags(shift_result,2);
                        end
                        8'h5e,8'h5f,8'h60,8'h61: begin
                            mul_sum <= partial_sum; mul_carry <= partial_carry;
                            phase <= MUL;
                        end
                        8'h65,8'h66,8'h67,8'h68,8'h69: begin
                            R <= {16'b0,logic_value};
                            flags <= {3'b0,logic_value==0,3'b0,logic_value==0};
                        end
                        8'h6a: USP <= USP + 8'd1;
                        8'h6b,8'h6e,8'h6c,8'h6f: begin end
                        8'h6d: USP <= USP - 8'd1;
                        default: phase <= STOP;
                    endcase
                end
                IMM_HI: begin high_byte <= code; code_add <= next_ip; phase <= IMM_LO; end
                IMM_LO: begin
                    code_add <= next_ip;
                    phase <= FETCH;
                    if (op <= 8'h12) begin
                        if (op == 8'h12) begin
                            stack_user <= 0; stack_push <= 1;
                            code_add <= code_add; phase <= PUSH;
                            stk_we <= 1; SP <= SP+8'd1;
                        end else code_add <= target;
                    end else if (op <= 8'h40) begin
                    end else begin
                        data_add <= address;
                        if (op >= 8'h4d && op <= 8'h54) io_o <= code;
                        if (op >= 8'h72) phase <= MEM_COUNT;
                        else if (op >= 8'h47) phase <= MEM_PTR;
                        else if (mem_store) begin data_we <= 1; phase <= FETCH; end
                        else phase <= MEM_READ;
                    end
                end
                BYTE_OP: begin
                    code_add <= next_ip;
                    case (op)
                        8'h3a: begin USP <= code; phase <= FETCH; end
                        8'h74: begin io_add <= code; io_o <= A[7:0]; io_we <= 1; phase <= FETCH; end
                        8'h75: begin io_add <= code; phase <= IO_READ; end
                        default: begin io_o <= code; phase <= IO_IMM_ADDR; end
                    endcase
                end
                IO_IMM_ADDR: begin io_add <= code; code_add <= next_ip; io_we <= 1; phase <= FETCH; end
                IO_READ: phase <= FETCH;
                MEM_PTR: begin
                    data_add <= (op >= 8'h53) ? din[10:0]-11'd1 : din[10:0];
                    if (mem_store) begin data_we <= 1; phase <= mem_post ? MEM_WRITE : FETCH; end
                    else phase <= MEM_READ;
                end
                MEM_READ: begin
                    if (mem_post) begin
                        data_add <= pointer_addr; {high_byte,io_o} <= {5'b0,pointer_next}; data_we <= 1; phase <= FETCH;
                    end else phase <= FETCH;
                end
                MEM_WRITE: begin
                    if (mem_post) begin
                        data_add <= pointer_addr; {high_byte,io_o} <= {5'b0,pointer_next}; data_we <= 1; phase <= FETCH;
                    end else phase <= FETCH;
                end
                MEM_COUNT: begin
                    {high_byte,io_o} <= din + (op[0] ? 16'hffff : 16'd1);
                    data_we <= 1; phase <= MEM_COUNT_WRITE;
                end
                MEM_COUNT_WRITE: begin data_add <= data_add + 11'd1; phase <= MEM_COMPARE; end
                MEM_COMPARE: begin R <= work[31:0]; flags <= arithmetic_flags(work,2); phase <= FETCH; end
                POP: begin
                    case (op)
                        8'h13: code_add <= sin[11:0];
                    endcase
                    phase <= FETCH;
                end
                USER_READ: phase <= FETCH;
                PUSH: begin code_add <= target; phase <= FETCH; end
                MUL: begin
                    if (!op[5]) R <= work[31:0];
                    if (op[5] || mul_move) ACC <= work[31:0];
                    flags <= arithmetic_flags(work,op[5] ? 0 : 1);
                    if (mul_move) begin
                        code_add <= next_ip;
                        phase <= FETCH;
                    end else if (code == 8'hff && !irq) begin
                        code_add <= next_ip;
                        phase <= STOP;
                    end else phase <= FETCH;
                end
                IRQ_SAVE: begin
                    SP <= SP+8'd1; stk_we <= 1;
                    frame_step <= frame_step+1'b1;
                    if (frame_step == 3) begin stk_we <= 0; phase <= IRQ_READ; end
                end
                IRQ_READ: begin io_o <= io_i | (8'b1 << irq_select); io_we <= 1; phase <= IRQ_WRITE; end
                IRQ_WRITE: begin
                    code_add <= irq_select==0 ? 12'hffd : (irq_select==1 ? 12'hffa : 12'hff7);
                    phase <= FETCH;
                end
                IRQ_RESTORE: begin
                    frame_step <= frame_step+1'b1;
                    case (frame_step)
                        0: flags <= sin[7:0];
                        1: R[31:16] <= sin;
                        2: R[15:0] <= sin;
                        3: begin code_add <= sin[11:0]; irq_active <= 0; irq_saved <= 0; phase <= FETCH; end
                    endcase
                    if (frame_step != 3) SP <= sp_dec;
                end
                default: phase <= STOP;
            endcase
        end
    end
endmodule

module Nano_mulacc16(input wire signed [16:0] a, input wire [15:0] digit,
                    input wire signed_digit, input wire [32:0] accumulated,
                    output wire [32:0] sum, carry);
    wire [17:0] extended = {a[16],a};
    wire [16:0] bits = {digit,1'b0};
    wire [17:0] term[0:7];
    wire [7:0] negative;
    wire [32:0] p[0:8];
    genvar row;
    generate for (row=0; row<8; row=row+1) begin: booth_rows
        wire [2:0] group_bits = bits[2*row+:3];
        wire one = group_bits[0] ^ group_bits[1];
        wire two = (group_bits[2] ^ group_bits[1]) && !one;
        assign negative[row] = group_bits[2];
        assign term[row] = ((extended & {18{one}}) |
            ((extended << 1) & {18{two}})) ^ {18{negative[row]}};
        wire [32:0] biased = {15'b0,~term[row][17],term[row][16:0]};
        if (row == 0) assign p[row] = biased;
        else assign p[row] = (biased << (row*2)) |
            ({32'b0,negative[row-1]} << (row*2-2));
    end endgenerate
    assign p[8] = {(a & {17{digit[15] && !signed_digit}}),1'b0,negative[7],14'b0};
    wire s0_b14_n0_s, s0_b14_n0_c;
    assign s0_b14_n0_s = p[0][14] ^ p[1][14];
    assign s0_b14_n0_c = p[0][14] & p[1][14];
    wire s0_b15_n1_s, s0_b15_n1_c;
    assign s0_b15_n1_s = p[0][15] ^ p[1][15];
    assign s0_b15_n1_c = p[0][15] & p[1][15];
    wire s0_b16_n1_s, s0_b16_n1_c;
    sky130_fd_sc_hd__fa_1 s0_b16_n1_fa (.A(p[0][16]), .B(p[1][16]), .CIN(p[2][16]), .SUM(s0_b16_n1_s), .COUT(s0_b16_n1_c));
    wire s0_b17_n1_s, s0_b17_n1_c;
    sky130_fd_sc_hd__fa_1 s0_b17_n1_fa (.A(p[0][17]), .B(p[1][17]), .CIN(p[2][17]), .SUM(s0_b17_n1_s), .COUT(s0_b17_n1_c));
    wire s0_b17_n2_s, s0_b17_n2_c;
    assign s0_b17_n2_s = p[3][17] ^ p[4][17];
    assign s0_b17_n2_c = p[3][17] & p[4][17];
    wire s0_b18_n2_s, s0_b18_n2_c;
    sky130_fd_sc_hd__fa_1 s0_b18_n2_fa (.A(p[1][18]), .B(p[2][18]), .CIN(p[3][18]), .SUM(s0_b18_n2_s), .COUT(s0_b18_n2_c));
    wire s0_b18_n3_s, s0_b18_n3_c;
    assign s0_b18_n3_s = p[4][18] ^ p[5][18];
    assign s0_b18_n3_c = p[4][18] & p[5][18];
    wire s0_b19_n2_s, s0_b19_n2_c;
    sky130_fd_sc_hd__fa_1 s0_b19_n2_fa (.A(p[1][19]), .B(p[2][19]), .CIN(p[3][19]), .SUM(s0_b19_n2_s), .COUT(s0_b19_n2_c));
    wire s0_b20_n1_s, s0_b20_n1_c;
    assign s0_b20_n1_s = p[2][20] ^ p[3][20];
    assign s0_b20_n1_c = p[2][20] & p[3][20];
    wire s1_b8_n0_s, s1_b8_n0_c;
    assign s1_b8_n0_s = p[0][8] ^ p[1][8];
    assign s1_b8_n0_c = p[0][8] & p[1][8];
    wire s1_b9_n1_s, s1_b9_n1_c;
    assign s1_b9_n1_s = p[0][9] ^ p[1][9];
    assign s1_b9_n1_c = p[0][9] & p[1][9];
    wire s1_b10_n1_s, s1_b10_n1_c;
    sky130_fd_sc_hd__fa_1 s1_b10_n1_fa (.A(p[0][10]), .B(p[1][10]), .CIN(p[2][10]), .SUM(s1_b10_n1_s), .COUT(s1_b10_n1_c));
    wire s1_b10_n2_s, s1_b10_n2_c;
    assign s1_b10_n2_s = p[3][10] ^ p[4][10];
    assign s1_b10_n2_c = p[3][10] & p[4][10];
    wire s1_b11_n2_s, s1_b11_n2_c;
    sky130_fd_sc_hd__fa_1 s1_b11_n2_fa (.A(p[0][11]), .B(p[1][11]), .CIN(p[2][11]), .SUM(s1_b11_n2_s), .COUT(s1_b11_n2_c));
    wire s1_b11_n3_s, s1_b11_n3_c;
    assign s1_b11_n3_s = p[3][11] ^ p[4][11];
    assign s1_b11_n3_c = p[3][11] & p[4][11];
    wire s1_b12_n2_s, s1_b12_n2_c;
    sky130_fd_sc_hd__fa_1 s1_b12_n2_fa (.A(p[0][12]), .B(p[1][12]), .CIN(p[2][12]), .SUM(s1_b12_n2_s), .COUT(s1_b12_n2_c));
    wire s1_b12_n3_s, s1_b12_n3_c;
    sky130_fd_sc_hd__fa_1 s1_b12_n3_fa (.A(p[3][12]), .B(p[4][12]), .CIN(p[5][12]), .SUM(s1_b12_n3_s), .COUT(s1_b12_n3_c));
    wire s1_b12_n4_s, s1_b12_n4_c;
    assign s1_b12_n4_s = p[6][12] ^ negative[6];
    assign s1_b12_n4_c = p[6][12] & negative[6];
    wire s1_b13_n3_s, s1_b13_n3_c;
    sky130_fd_sc_hd__fa_1 s1_b13_n3_fa (.A(p[0][13]), .B(p[1][13]), .CIN(p[2][13]), .SUM(s1_b13_n3_s), .COUT(s1_b13_n3_c));
    wire s1_b13_n4_s, s1_b13_n4_c;
    sky130_fd_sc_hd__fa_1 s1_b13_n4_fa (.A(p[3][13]), .B(p[4][13]), .CIN(p[5][13]), .SUM(s1_b13_n4_s), .COUT(s1_b13_n4_c));
    wire s1_b13_n5_s, s1_b13_n5_c;
    assign s1_b13_n5_s = p[6][13] ^ accumulated[13];
    assign s1_b13_n5_c = p[6][13] & accumulated[13];
    wire s1_b14_n3_s, s1_b14_n3_c;
    sky130_fd_sc_hd__fa_1 s1_b14_n3_fa (.A(s0_b14_n0_s), .B(p[2][14]), .CIN(p[3][14]), .SUM(s1_b14_n3_s), .COUT(s1_b14_n3_c));
    wire s1_b14_n4_s, s1_b14_n4_c;
    sky130_fd_sc_hd__fa_1 s1_b14_n4_fa (.A(p[4][14]), .B(p[5][14]), .CIN(p[6][14]), .SUM(s1_b14_n4_s), .COUT(s1_b14_n4_c));
    wire s1_b14_n5_s, s1_b14_n5_c;
    sky130_fd_sc_hd__fa_1 s1_b14_n5_fa (.A(p[7][14]), .B(negative[7]), .CIN(accumulated[14]), .SUM(s1_b14_n5_s), .COUT(s1_b14_n5_c));
    wire s1_b15_n3_s, s1_b15_n3_c;
    sky130_fd_sc_hd__fa_1 s1_b15_n3_fa (.A(s0_b14_n0_c), .B(s0_b15_n1_s), .CIN(p[2][15]), .SUM(s1_b15_n3_s), .COUT(s1_b15_n3_c));
    wire s1_b15_n4_s, s1_b15_n4_c;
    sky130_fd_sc_hd__fa_1 s1_b15_n4_fa (.A(p[3][15]), .B(p[4][15]), .CIN(p[5][15]), .SUM(s1_b15_n4_s), .COUT(s1_b15_n4_c));
    wire s1_b15_n5_s, s1_b15_n5_c;
    sky130_fd_sc_hd__fa_1 s1_b15_n5_fa (.A(p[6][15]), .B(p[7][15]), .CIN(accumulated[15]), .SUM(s1_b15_n5_s), .COUT(s1_b15_n5_c));
    wire s1_b16_n3_s, s1_b16_n3_c;
    sky130_fd_sc_hd__fa_1 s1_b16_n3_fa (.A(s0_b15_n1_c), .B(s0_b16_n1_s), .CIN(p[3][16]), .SUM(s1_b16_n3_s), .COUT(s1_b16_n3_c));
    wire s1_b16_n4_s, s1_b16_n4_c;
    sky130_fd_sc_hd__fa_1 s1_b16_n4_fa (.A(p[4][16]), .B(p[5][16]), .CIN(p[6][16]), .SUM(s1_b16_n4_s), .COUT(s1_b16_n4_c));
    wire s1_b16_n5_s, s1_b16_n5_c;
    sky130_fd_sc_hd__fa_1 s1_b16_n5_fa (.A(p[7][16]), .B(p[8][16]), .CIN(accumulated[16]), .SUM(s1_b16_n5_s), .COUT(s1_b16_n5_c));
    wire s1_b17_n3_s, s1_b17_n3_c;
    sky130_fd_sc_hd__fa_1 s1_b17_n3_fa (.A(s0_b16_n1_c), .B(s0_b17_n1_s), .CIN(s0_b17_n2_s), .SUM(s1_b17_n3_s), .COUT(s1_b17_n3_c));
    wire s1_b17_n4_s, s1_b17_n4_c;
    sky130_fd_sc_hd__fa_1 s1_b17_n4_fa (.A(p[5][17]), .B(p[6][17]), .CIN(p[7][17]), .SUM(s1_b17_n4_s), .COUT(s1_b17_n4_c));
    wire s1_b17_n5_s, s1_b17_n5_c;
    assign s1_b17_n5_s = p[8][17] ^ accumulated[17] ^ 1'b1;
    assign s1_b17_n5_c = (p[8][17] & accumulated[17]) | (p[8][17] & 1'b1) | (accumulated[17] & 1'b1);
    wire s1_b18_n3_s, s1_b18_n3_c;
    sky130_fd_sc_hd__fa_1 s1_b18_n3_fa (.A(s0_b17_n1_c), .B(s0_b17_n2_c), .CIN(s0_b18_n2_s), .SUM(s1_b18_n3_s), .COUT(s1_b18_n3_c));
    wire s1_b18_n4_s, s1_b18_n4_c;
    sky130_fd_sc_hd__fa_1 s1_b18_n4_fa (.A(s0_b18_n3_s), .B(p[6][18]), .CIN(p[7][18]), .SUM(s1_b18_n4_s), .COUT(s1_b18_n4_c));
    wire s1_b18_n5_s, s1_b18_n5_c;
    assign s1_b18_n5_s = p[8][18] ^ accumulated[18] ^ 1'b1;
    assign s1_b18_n5_c = (p[8][18] & accumulated[18]) | (p[8][18] & 1'b1) | (accumulated[18] & 1'b1);
    wire s1_b19_n3_s, s1_b19_n3_c;
    sky130_fd_sc_hd__fa_1 s1_b19_n3_fa (.A(s0_b18_n2_c), .B(s0_b18_n3_c), .CIN(s0_b19_n2_s), .SUM(s1_b19_n3_s), .COUT(s1_b19_n3_c));
    wire s1_b19_n4_s, s1_b19_n4_c;
    sky130_fd_sc_hd__fa_1 s1_b19_n4_fa (.A(p[4][19]), .B(p[5][19]), .CIN(p[6][19]), .SUM(s1_b19_n4_s), .COUT(s1_b19_n4_c));
    wire s1_b19_n5_s, s1_b19_n5_c;
    sky130_fd_sc_hd__fa_1 s1_b19_n5_fa (.A(p[7][19]), .B(p[8][19]), .CIN(accumulated[19]), .SUM(s1_b19_n5_s), .COUT(s1_b19_n5_c));
    wire s1_b20_n3_s, s1_b20_n3_c;
    sky130_fd_sc_hd__fa_1 s1_b20_n3_fa (.A(s0_b19_n2_c), .B(s0_b20_n1_s), .CIN(p[4][20]), .SUM(s1_b20_n3_s), .COUT(s1_b20_n3_c));
    wire s1_b20_n4_s, s1_b20_n4_c;
    sky130_fd_sc_hd__fa_1 s1_b20_n4_fa (.A(p[5][20]), .B(p[6][20]), .CIN(p[7][20]), .SUM(s1_b20_n4_s), .COUT(s1_b20_n4_c));
    wire s1_b20_n5_s, s1_b20_n5_c;
    assign s1_b20_n5_s = p[8][20] ^ accumulated[20] ^ 1'b1;
    assign s1_b20_n5_c = (p[8][20] & accumulated[20]) | (p[8][20] & 1'b1) | (accumulated[20] & 1'b1);
    wire s1_b21_n3_s, s1_b21_n3_c;
    sky130_fd_sc_hd__fa_1 s1_b21_n3_fa (.A(s0_b20_n1_c), .B(p[2][21]), .CIN(p[3][21]), .SUM(s1_b21_n3_s), .COUT(s1_b21_n3_c));
    wire s1_b21_n4_s, s1_b21_n4_c;
    sky130_fd_sc_hd__fa_1 s1_b21_n4_fa (.A(p[4][21]), .B(p[5][21]), .CIN(p[6][21]), .SUM(s1_b21_n4_s), .COUT(s1_b21_n4_c));
    wire s1_b21_n5_s, s1_b21_n5_c;
    sky130_fd_sc_hd__fa_1 s1_b21_n5_fa (.A(p[7][21]), .B(p[8][21]), .CIN(accumulated[21]), .SUM(s1_b21_n5_s), .COUT(s1_b21_n5_c));
    wire s1_b22_n3_s, s1_b22_n3_c;
    sky130_fd_sc_hd__fa_1 s1_b22_n3_fa (.A(p[3][22]), .B(p[4][22]), .CIN(p[5][22]), .SUM(s1_b22_n3_s), .COUT(s1_b22_n3_c));
    wire s1_b22_n4_s, s1_b22_n4_c;
    sky130_fd_sc_hd__fa_1 s1_b22_n4_fa (.A(p[6][22]), .B(p[7][22]), .CIN(p[8][22]), .SUM(s1_b22_n4_s), .COUT(s1_b22_n4_c));
    wire s1_b22_n5_s, s1_b22_n5_c;
    assign s1_b22_n5_s = accumulated[22] ^ 1'b1;
    assign s1_b22_n5_c = accumulated[22] & 1'b1;
    wire s1_b23_n3_s, s1_b23_n3_c;
    sky130_fd_sc_hd__fa_1 s1_b23_n3_fa (.A(p[3][23]), .B(p[4][23]), .CIN(p[5][23]), .SUM(s1_b23_n3_s), .COUT(s1_b23_n3_c));
    wire s1_b23_n4_s, s1_b23_n4_c;
    sky130_fd_sc_hd__fa_1 s1_b23_n4_fa (.A(p[6][23]), .B(p[7][23]), .CIN(p[8][23]), .SUM(s1_b23_n4_s), .COUT(s1_b23_n4_c));
    wire s1_b24_n2_s, s1_b24_n2_c;
    sky130_fd_sc_hd__fa_1 s1_b24_n2_fa (.A(p[4][24]), .B(p[5][24]), .CIN(p[6][24]), .SUM(s1_b24_n2_s), .COUT(s1_b24_n2_c));
    wire s1_b24_n3_s, s1_b24_n3_c;
    assign s1_b24_n3_s = p[7][24] ^ p[8][24];
    assign s1_b24_n3_c = p[7][24] & p[8][24];
    wire s1_b25_n2_s, s1_b25_n2_c;
    sky130_fd_sc_hd__fa_1 s1_b25_n2_fa (.A(p[4][25]), .B(p[5][25]), .CIN(p[6][25]), .SUM(s1_b25_n2_s), .COUT(s1_b25_n2_c));
    wire s1_b26_n1_s, s1_b26_n1_c;
    assign s1_b26_n1_s = p[5][26] ^ p[6][26];
    assign s1_b26_n1_c = p[5][26] & p[6][26];
    wire s2_b4_n0_s, s2_b4_n0_c;
    assign s2_b4_n0_s = p[0][4] ^ p[1][4];
    assign s2_b4_n0_c = p[0][4] & p[1][4];
    wire s2_b5_n1_s, s2_b5_n1_c;
    assign s2_b5_n1_s = p[0][5] ^ p[1][5];
    assign s2_b5_n1_c = p[0][5] & p[1][5];
    wire s2_b6_n1_s, s2_b6_n1_c;
    sky130_fd_sc_hd__fa_1 s2_b6_n1_fa (.A(p[0][6]), .B(p[1][6]), .CIN(p[2][6]), .SUM(s2_b6_n1_s), .COUT(s2_b6_n1_c));
    wire s2_b6_n2_s, s2_b6_n2_c;
    assign s2_b6_n2_s = p[3][6] ^ negative[3];
    assign s2_b6_n2_c = p[3][6] & negative[3];
    wire s2_b7_n2_s, s2_b7_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b7_n2_fa (.A(p[0][7]), .B(p[1][7]), .CIN(p[2][7]), .SUM(s2_b7_n2_s), .COUT(s2_b7_n2_c));
    wire s2_b7_n3_s, s2_b7_n3_c;
    assign s2_b7_n3_s = p[3][7] ^ accumulated[7];
    assign s2_b7_n3_c = p[3][7] & accumulated[7];
    wire s2_b8_n2_s, s2_b8_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b8_n2_fa (.A(s1_b8_n0_s), .B(p[2][8]), .CIN(p[3][8]), .SUM(s2_b8_n2_s), .COUT(s2_b8_n2_c));
    wire s2_b8_n3_s, s2_b8_n3_c;
    sky130_fd_sc_hd__fa_1 s2_b8_n3_fa (.A(p[4][8]), .B(negative[4]), .CIN(accumulated[8]), .SUM(s2_b8_n3_s), .COUT(s2_b8_n3_c));
    wire s2_b9_n2_s, s2_b9_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b9_n2_fa (.A(s1_b8_n0_c), .B(s1_b9_n1_s), .CIN(p[2][9]), .SUM(s2_b9_n2_s), .COUT(s2_b9_n2_c));
    wire s2_b9_n3_s, s2_b9_n3_c;
    sky130_fd_sc_hd__fa_1 s2_b9_n3_fa (.A(p[3][9]), .B(p[4][9]), .CIN(accumulated[9]), .SUM(s2_b9_n3_s), .COUT(s2_b9_n3_c));
    wire s2_b10_n2_s, s2_b10_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b10_n2_fa (.A(s1_b9_n1_c), .B(s1_b10_n1_s), .CIN(s1_b10_n2_s), .SUM(s2_b10_n2_s), .COUT(s2_b10_n2_c));
    wire s2_b10_n3_s, s2_b10_n3_c;
    sky130_fd_sc_hd__fa_1 s2_b10_n3_fa (.A(p[5][10]), .B(negative[5]), .CIN(accumulated[10]), .SUM(s2_b10_n3_s), .COUT(s2_b10_n3_c));
    wire s2_b11_n2_s, s2_b11_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b11_n2_fa (.A(s1_b10_n1_c), .B(s1_b10_n2_c), .CIN(s1_b11_n2_s), .SUM(s2_b11_n2_s), .COUT(s2_b11_n2_c));
    wire s2_b11_n3_s, s2_b11_n3_c;
    sky130_fd_sc_hd__fa_1 s2_b11_n3_fa (.A(s1_b11_n3_s), .B(p[5][11]), .CIN(accumulated[11]), .SUM(s2_b11_n3_s), .COUT(s2_b11_n3_c));
    wire s2_b12_n2_s, s2_b12_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b12_n2_fa (.A(s1_b11_n2_c), .B(s1_b11_n3_c), .CIN(s1_b12_n2_s), .SUM(s2_b12_n2_s), .COUT(s2_b12_n2_c));
    wire s2_b12_n3_s, s2_b12_n3_c;
    sky130_fd_sc_hd__fa_1 s2_b12_n3_fa (.A(s1_b12_n3_s), .B(s1_b12_n4_s), .CIN(accumulated[12]), .SUM(s2_b12_n3_s), .COUT(s2_b12_n3_c));
    wire s2_b13_n2_s, s2_b13_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b13_n2_fa (.A(s1_b12_n2_c), .B(s1_b12_n3_c), .CIN(s1_b12_n4_c), .SUM(s2_b13_n2_s), .COUT(s2_b13_n2_c));
    wire s2_b13_n3_s, s2_b13_n3_c;
    sky130_fd_sc_hd__fa_1 s2_b13_n3_fa (.A(s1_b13_n3_s), .B(s1_b13_n4_s), .CIN(s1_b13_n5_s), .SUM(s2_b13_n3_s), .COUT(s2_b13_n3_c));
    wire s2_b14_n2_s, s2_b14_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b14_n2_fa (.A(s1_b13_n3_c), .B(s1_b13_n4_c), .CIN(s1_b13_n5_c), .SUM(s2_b14_n2_s), .COUT(s2_b14_n2_c));
    wire s2_b14_n3_s, s2_b14_n3_c;
    sky130_fd_sc_hd__fa_1 s2_b14_n3_fa (.A(s1_b14_n3_s), .B(s1_b14_n4_s), .CIN(s1_b14_n5_s), .SUM(s2_b14_n3_s), .COUT(s2_b14_n3_c));
    wire s2_b15_n2_s, s2_b15_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b15_n2_fa (.A(s1_b14_n3_c), .B(s1_b14_n4_c), .CIN(s1_b14_n5_c), .SUM(s2_b15_n2_s), .COUT(s2_b15_n2_c));
    wire s2_b15_n3_s, s2_b15_n3_c;
    sky130_fd_sc_hd__fa_1 s2_b15_n3_fa (.A(s1_b15_n3_s), .B(s1_b15_n4_s), .CIN(s1_b15_n5_s), .SUM(s2_b15_n3_s), .COUT(s2_b15_n3_c));
    wire s2_b16_n2_s, s2_b16_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b16_n2_fa (.A(s1_b15_n3_c), .B(s1_b15_n4_c), .CIN(s1_b15_n5_c), .SUM(s2_b16_n2_s), .COUT(s2_b16_n2_c));
    wire s2_b16_n3_s, s2_b16_n3_c;
    sky130_fd_sc_hd__fa_1 s2_b16_n3_fa (.A(s1_b16_n3_s), .B(s1_b16_n4_s), .CIN(s1_b16_n5_s), .SUM(s2_b16_n3_s), .COUT(s2_b16_n3_c));
    wire s2_b17_n2_s, s2_b17_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b17_n2_fa (.A(s1_b16_n3_c), .B(s1_b16_n4_c), .CIN(s1_b16_n5_c), .SUM(s2_b17_n2_s), .COUT(s2_b17_n2_c));
    wire s2_b17_n3_s, s2_b17_n3_c;
    sky130_fd_sc_hd__fa_1 s2_b17_n3_fa (.A(s1_b17_n3_s), .B(s1_b17_n4_s), .CIN(s1_b17_n5_s), .SUM(s2_b17_n3_s), .COUT(s2_b17_n3_c));
    wire s2_b18_n2_s, s2_b18_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b18_n2_fa (.A(s1_b17_n3_c), .B(s1_b17_n4_c), .CIN(s1_b17_n5_c), .SUM(s2_b18_n2_s), .COUT(s2_b18_n2_c));
    wire s2_b18_n3_s, s2_b18_n3_c;
    sky130_fd_sc_hd__fa_1 s2_b18_n3_fa (.A(s1_b18_n3_s), .B(s1_b18_n4_s), .CIN(s1_b18_n5_s), .SUM(s2_b18_n3_s), .COUT(s2_b18_n3_c));
    wire s2_b19_n2_s, s2_b19_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b19_n2_fa (.A(s1_b18_n3_c), .B(s1_b18_n4_c), .CIN(s1_b18_n5_c), .SUM(s2_b19_n2_s), .COUT(s2_b19_n2_c));
    wire s2_b19_n3_s, s2_b19_n3_c;
    sky130_fd_sc_hd__fa_1 s2_b19_n3_fa (.A(s1_b19_n3_s), .B(s1_b19_n4_s), .CIN(s1_b19_n5_s), .SUM(s2_b19_n3_s), .COUT(s2_b19_n3_c));
    wire s2_b20_n2_s, s2_b20_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b20_n2_fa (.A(s1_b19_n3_c), .B(s1_b19_n4_c), .CIN(s1_b19_n5_c), .SUM(s2_b20_n2_s), .COUT(s2_b20_n2_c));
    wire s2_b20_n3_s, s2_b20_n3_c;
    sky130_fd_sc_hd__fa_1 s2_b20_n3_fa (.A(s1_b20_n3_s), .B(s1_b20_n4_s), .CIN(s1_b20_n5_s), .SUM(s2_b20_n3_s), .COUT(s2_b20_n3_c));
    wire s2_b21_n2_s, s2_b21_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b21_n2_fa (.A(s1_b20_n3_c), .B(s1_b20_n4_c), .CIN(s1_b20_n5_c), .SUM(s2_b21_n2_s), .COUT(s2_b21_n2_c));
    wire s2_b21_n3_s, s2_b21_n3_c;
    sky130_fd_sc_hd__fa_1 s2_b21_n3_fa (.A(s1_b21_n3_s), .B(s1_b21_n4_s), .CIN(s1_b21_n5_s), .SUM(s2_b21_n3_s), .COUT(s2_b21_n3_c));
    wire s2_b22_n2_s, s2_b22_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b22_n2_fa (.A(s1_b21_n3_c), .B(s1_b21_n4_c), .CIN(s1_b21_n5_c), .SUM(s2_b22_n2_s), .COUT(s2_b22_n2_c));
    wire s2_b22_n3_s, s2_b22_n3_c;
    sky130_fd_sc_hd__fa_1 s2_b22_n3_fa (.A(s1_b22_n3_s), .B(s1_b22_n4_s), .CIN(s1_b22_n5_s), .SUM(s2_b22_n3_s), .COUT(s2_b22_n3_c));
    wire s2_b23_n2_s, s2_b23_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b23_n2_fa (.A(s1_b22_n3_c), .B(s1_b22_n4_c), .CIN(s1_b22_n5_c), .SUM(s2_b23_n2_s), .COUT(s2_b23_n2_c));
    wire s2_b23_n3_s, s2_b23_n3_c;
    sky130_fd_sc_hd__fa_1 s2_b23_n3_fa (.A(s1_b23_n3_s), .B(s1_b23_n4_s), .CIN(accumulated[23]), .SUM(s2_b23_n3_s), .COUT(s2_b23_n3_c));
    wire s2_b24_n2_s, s2_b24_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b24_n2_fa (.A(s1_b23_n3_c), .B(s1_b23_n4_c), .CIN(s1_b24_n2_s), .SUM(s2_b24_n2_s), .COUT(s2_b24_n2_c));
    wire s2_b24_n3_s, s2_b24_n3_c;
    assign s2_b24_n3_s = s1_b24_n3_s ^ accumulated[24] ^ 1'b1;
    assign s2_b24_n3_c = (s1_b24_n3_s & accumulated[24]) | (s1_b24_n3_s & 1'b1) | (accumulated[24] & 1'b1);
    wire s2_b25_n2_s, s2_b25_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b25_n2_fa (.A(s1_b24_n2_c), .B(s1_b24_n3_c), .CIN(s1_b25_n2_s), .SUM(s2_b25_n2_s), .COUT(s2_b25_n2_c));
    wire s2_b25_n3_s, s2_b25_n3_c;
    sky130_fd_sc_hd__fa_1 s2_b25_n3_fa (.A(p[7][25]), .B(p[8][25]), .CIN(accumulated[25]), .SUM(s2_b25_n3_s), .COUT(s2_b25_n3_c));
    wire s2_b26_n2_s, s2_b26_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b26_n2_fa (.A(s1_b25_n2_c), .B(s1_b26_n1_s), .CIN(p[7][26]), .SUM(s2_b26_n2_s), .COUT(s2_b26_n2_c));
    wire s2_b26_n3_s, s2_b26_n3_c;
    assign s2_b26_n3_s = p[8][26] ^ accumulated[26] ^ 1'b1;
    assign s2_b26_n3_c = (p[8][26] & accumulated[26]) | (p[8][26] & 1'b1) | (accumulated[26] & 1'b1);
    wire s2_b27_n2_s, s2_b27_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b27_n2_fa (.A(s1_b26_n1_c), .B(p[5][27]), .CIN(p[6][27]), .SUM(s2_b27_n2_s), .COUT(s2_b27_n2_c));
    wire s2_b27_n3_s, s2_b27_n3_c;
    sky130_fd_sc_hd__fa_1 s2_b27_n3_fa (.A(p[7][27]), .B(p[8][27]), .CIN(accumulated[27]), .SUM(s2_b27_n3_s), .COUT(s2_b27_n3_c));
    wire s2_b28_n2_s, s2_b28_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b28_n2_fa (.A(p[6][28]), .B(p[7][28]), .CIN(p[8][28]), .SUM(s2_b28_n2_s), .COUT(s2_b28_n2_c));
    wire s2_b28_n3_s, s2_b28_n3_c;
    assign s2_b28_n3_s = accumulated[28] ^ 1'b1;
    assign s2_b28_n3_c = accumulated[28] & 1'b1;
    wire s2_b29_n2_s, s2_b29_n2_c;
    sky130_fd_sc_hd__fa_1 s2_b29_n2_fa (.A(p[6][29]), .B(p[7][29]), .CIN(p[8][29]), .SUM(s2_b29_n2_s), .COUT(s2_b29_n2_c));
    wire s2_b30_n1_s, s2_b30_n1_c;
    assign s2_b30_n1_s = p[7][30] ^ p[8][30];
    assign s2_b30_n1_c = p[7][30] & p[8][30];
    wire s3_b2_n0_s, s3_b2_n0_c;
    assign s3_b2_n0_s = p[0][2] ^ p[1][2];
    assign s3_b2_n0_c = p[0][2] & p[1][2];
    wire s3_b3_n1_s, s3_b3_n1_c;
    assign s3_b3_n1_s = p[0][3] ^ p[1][3];
    assign s3_b3_n1_c = p[0][3] & p[1][3];
    wire s3_b4_n1_s, s3_b4_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b4_n1_fa (.A(s2_b4_n0_s), .B(p[2][4]), .CIN(negative[2]), .SUM(s3_b4_n1_s), .COUT(s3_b4_n1_c));
    wire s3_b5_n1_s, s3_b5_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b5_n1_fa (.A(s2_b4_n0_c), .B(s2_b5_n1_s), .CIN(p[2][5]), .SUM(s3_b5_n1_s), .COUT(s3_b5_n1_c));
    wire s3_b6_n1_s, s3_b6_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b6_n1_fa (.A(s2_b5_n1_c), .B(s2_b6_n1_s), .CIN(s2_b6_n2_s), .SUM(s3_b6_n1_s), .COUT(s3_b6_n1_c));
    wire s3_b7_n1_s, s3_b7_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b7_n1_fa (.A(s2_b6_n1_c), .B(s2_b6_n2_c), .CIN(s2_b7_n2_s), .SUM(s3_b7_n1_s), .COUT(s3_b7_n1_c));
    wire s3_b8_n1_s, s3_b8_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b8_n1_fa (.A(s2_b7_n2_c), .B(s2_b7_n3_c), .CIN(s2_b8_n2_s), .SUM(s3_b8_n1_s), .COUT(s3_b8_n1_c));
    wire s3_b9_n1_s, s3_b9_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b9_n1_fa (.A(s2_b8_n2_c), .B(s2_b8_n3_c), .CIN(s2_b9_n2_s), .SUM(s3_b9_n1_s), .COUT(s3_b9_n1_c));
    wire s3_b10_n1_s, s3_b10_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b10_n1_fa (.A(s2_b9_n2_c), .B(s2_b9_n3_c), .CIN(s2_b10_n2_s), .SUM(s3_b10_n1_s), .COUT(s3_b10_n1_c));
    wire s3_b11_n1_s, s3_b11_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b11_n1_fa (.A(s2_b10_n2_c), .B(s2_b10_n3_c), .CIN(s2_b11_n2_s), .SUM(s3_b11_n1_s), .COUT(s3_b11_n1_c));
    wire s3_b12_n1_s, s3_b12_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b12_n1_fa (.A(s2_b11_n2_c), .B(s2_b11_n3_c), .CIN(s2_b12_n2_s), .SUM(s3_b12_n1_s), .COUT(s3_b12_n1_c));
    wire s3_b13_n1_s, s3_b13_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b13_n1_fa (.A(s2_b12_n2_c), .B(s2_b12_n3_c), .CIN(s2_b13_n2_s), .SUM(s3_b13_n1_s), .COUT(s3_b13_n1_c));
    wire s3_b14_n1_s, s3_b14_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b14_n1_fa (.A(s2_b13_n2_c), .B(s2_b13_n3_c), .CIN(s2_b14_n2_s), .SUM(s3_b14_n1_s), .COUT(s3_b14_n1_c));
    wire s3_b15_n1_s, s3_b15_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b15_n1_fa (.A(s2_b14_n2_c), .B(s2_b14_n3_c), .CIN(s2_b15_n2_s), .SUM(s3_b15_n1_s), .COUT(s3_b15_n1_c));
    wire s3_b16_n1_s, s3_b16_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b16_n1_fa (.A(s2_b15_n2_c), .B(s2_b15_n3_c), .CIN(s2_b16_n2_s), .SUM(s3_b16_n1_s), .COUT(s3_b16_n1_c));
    wire s3_b17_n1_s, s3_b17_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b17_n1_fa (.A(s2_b16_n2_c), .B(s2_b16_n3_c), .CIN(s2_b17_n2_s), .SUM(s3_b17_n1_s), .COUT(s3_b17_n1_c));
    wire s3_b18_n1_s, s3_b18_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b18_n1_fa (.A(s2_b17_n2_c), .B(s2_b17_n3_c), .CIN(s2_b18_n2_s), .SUM(s3_b18_n1_s), .COUT(s3_b18_n1_c));
    wire s3_b19_n1_s, s3_b19_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b19_n1_fa (.A(s2_b18_n2_c), .B(s2_b18_n3_c), .CIN(s2_b19_n2_s), .SUM(s3_b19_n1_s), .COUT(s3_b19_n1_c));
    wire s3_b20_n1_s, s3_b20_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b20_n1_fa (.A(s2_b19_n2_c), .B(s2_b19_n3_c), .CIN(s2_b20_n2_s), .SUM(s3_b20_n1_s), .COUT(s3_b20_n1_c));
    wire s3_b21_n1_s, s3_b21_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b21_n1_fa (.A(s2_b20_n2_c), .B(s2_b20_n3_c), .CIN(s2_b21_n2_s), .SUM(s3_b21_n1_s), .COUT(s3_b21_n1_c));
    wire s3_b22_n1_s, s3_b22_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b22_n1_fa (.A(s2_b21_n2_c), .B(s2_b21_n3_c), .CIN(s2_b22_n2_s), .SUM(s3_b22_n1_s), .COUT(s3_b22_n1_c));
    wire s3_b23_n1_s, s3_b23_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b23_n1_fa (.A(s2_b22_n2_c), .B(s2_b22_n3_c), .CIN(s2_b23_n2_s), .SUM(s3_b23_n1_s), .COUT(s3_b23_n1_c));
    wire s3_b24_n1_s, s3_b24_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b24_n1_fa (.A(s2_b23_n2_c), .B(s2_b23_n3_c), .CIN(s2_b24_n2_s), .SUM(s3_b24_n1_s), .COUT(s3_b24_n1_c));
    wire s3_b25_n1_s, s3_b25_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b25_n1_fa (.A(s2_b24_n2_c), .B(s2_b24_n3_c), .CIN(s2_b25_n2_s), .SUM(s3_b25_n1_s), .COUT(s3_b25_n1_c));
    wire s3_b26_n1_s, s3_b26_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b26_n1_fa (.A(s2_b25_n2_c), .B(s2_b25_n3_c), .CIN(s2_b26_n2_s), .SUM(s3_b26_n1_s), .COUT(s3_b26_n1_c));
    wire s3_b27_n1_s, s3_b27_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b27_n1_fa (.A(s2_b26_n2_c), .B(s2_b26_n3_c), .CIN(s2_b27_n2_s), .SUM(s3_b27_n1_s), .COUT(s3_b27_n1_c));
    wire s3_b28_n1_s, s3_b28_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b28_n1_fa (.A(s2_b27_n2_c), .B(s2_b27_n3_c), .CIN(s2_b28_n2_s), .SUM(s3_b28_n1_s), .COUT(s3_b28_n1_c));
    wire s3_b29_n1_s, s3_b29_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b29_n1_fa (.A(s2_b28_n2_c), .B(s2_b28_n3_c), .CIN(s2_b29_n2_s), .SUM(s3_b29_n1_s), .COUT(s3_b29_n1_c));
    wire s3_b30_n1_s, s3_b30_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b30_n1_fa (.A(s2_b29_n2_c), .B(s2_b30_n1_s), .CIN(accumulated[30]), .SUM(s3_b30_n1_s), .COUT(s3_b30_n1_c));
    wire s3_b31_n1_s, s3_b31_n1_c;
    sky130_fd_sc_hd__fa_1 s3_b31_n1_fa (.A(s2_b30_n1_c), .B(p[7][31]), .CIN(p[8][31]), .SUM(s3_b31_n1_s), .COUT(s3_b31_n1_c));
    wire s3_b32_n1_s, s3_b32_n1_c;
    assign s3_b32_n1_s = p[8][32] ^ accumulated[32];
    assign s3_b32_n1_c = p[8][32] & accumulated[32];
    wire s4_b0_n0_s, s4_b0_n0_c;
    assign s4_b0_n0_s = p[0][0] ^ negative[0];
    assign s4_b0_n0_c = p[0][0] & negative[0];
    wire s4_b1_n1_s, s4_b1_n1_c;
    assign s4_b1_n1_s = p[0][1] ^ accumulated[1];
    assign s4_b1_n1_c = p[0][1] & accumulated[1];
    wire s4_b2_n1_s, s4_b2_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b2_n1_fa (.A(s3_b2_n0_s), .B(negative[1]), .CIN(accumulated[2]), .SUM(s4_b2_n1_s), .COUT(s4_b2_n1_c));
    wire s4_b3_n1_s, s4_b3_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b3_n1_fa (.A(s3_b2_n0_c), .B(s3_b3_n1_s), .CIN(accumulated[3]), .SUM(s4_b3_n1_s), .COUT(s4_b3_n1_c));
    wire s4_b4_n1_s, s4_b4_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b4_n1_fa (.A(s3_b3_n1_c), .B(s3_b4_n1_s), .CIN(accumulated[4]), .SUM(s4_b4_n1_s), .COUT(s4_b4_n1_c));
    wire s4_b5_n1_s, s4_b5_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b5_n1_fa (.A(s3_b4_n1_c), .B(s3_b5_n1_s), .CIN(accumulated[5]), .SUM(s4_b5_n1_s), .COUT(s4_b5_n1_c));
    wire s4_b6_n1_s, s4_b6_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b6_n1_fa (.A(s3_b5_n1_c), .B(s3_b6_n1_s), .CIN(accumulated[6]), .SUM(s4_b6_n1_s), .COUT(s4_b6_n1_c));
    wire s4_b7_n1_s, s4_b7_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b7_n1_fa (.A(s3_b6_n1_c), .B(s3_b7_n1_s), .CIN(s2_b7_n3_s), .SUM(s4_b7_n1_s), .COUT(s4_b7_n1_c));
    wire s4_b8_n1_s, s4_b8_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b8_n1_fa (.A(s3_b7_n1_c), .B(s3_b8_n1_s), .CIN(s2_b8_n3_s), .SUM(s4_b8_n1_s), .COUT(s4_b8_n1_c));
    wire s4_b9_n1_s, s4_b9_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b9_n1_fa (.A(s3_b8_n1_c), .B(s3_b9_n1_s), .CIN(s2_b9_n3_s), .SUM(s4_b9_n1_s), .COUT(s4_b9_n1_c));
    wire s4_b10_n1_s, s4_b10_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b10_n1_fa (.A(s3_b9_n1_c), .B(s3_b10_n1_s), .CIN(s2_b10_n3_s), .SUM(s4_b10_n1_s), .COUT(s4_b10_n1_c));
    wire s4_b11_n1_s, s4_b11_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b11_n1_fa (.A(s3_b10_n1_c), .B(s3_b11_n1_s), .CIN(s2_b11_n3_s), .SUM(s4_b11_n1_s), .COUT(s4_b11_n1_c));
    wire s4_b12_n1_s, s4_b12_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b12_n1_fa (.A(s3_b11_n1_c), .B(s3_b12_n1_s), .CIN(s2_b12_n3_s), .SUM(s4_b12_n1_s), .COUT(s4_b12_n1_c));
    wire s4_b13_n1_s, s4_b13_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b13_n1_fa (.A(s3_b12_n1_c), .B(s3_b13_n1_s), .CIN(s2_b13_n3_s), .SUM(s4_b13_n1_s), .COUT(s4_b13_n1_c));
    wire s4_b14_n1_s, s4_b14_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b14_n1_fa (.A(s3_b13_n1_c), .B(s3_b14_n1_s), .CIN(s2_b14_n3_s), .SUM(s4_b14_n1_s), .COUT(s4_b14_n1_c));
    wire s4_b15_n1_s, s4_b15_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b15_n1_fa (.A(s3_b14_n1_c), .B(s3_b15_n1_s), .CIN(s2_b15_n3_s), .SUM(s4_b15_n1_s), .COUT(s4_b15_n1_c));
    wire s4_b16_n1_s, s4_b16_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b16_n1_fa (.A(s3_b15_n1_c), .B(s3_b16_n1_s), .CIN(s2_b16_n3_s), .SUM(s4_b16_n1_s), .COUT(s4_b16_n1_c));
    wire s4_b17_n1_s, s4_b17_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b17_n1_fa (.A(s3_b16_n1_c), .B(s3_b17_n1_s), .CIN(s2_b17_n3_s), .SUM(s4_b17_n1_s), .COUT(s4_b17_n1_c));
    wire s4_b18_n1_s, s4_b18_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b18_n1_fa (.A(s3_b17_n1_c), .B(s3_b18_n1_s), .CIN(s2_b18_n3_s), .SUM(s4_b18_n1_s), .COUT(s4_b18_n1_c));
    wire s4_b19_n1_s, s4_b19_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b19_n1_fa (.A(s3_b18_n1_c), .B(s3_b19_n1_s), .CIN(s2_b19_n3_s), .SUM(s4_b19_n1_s), .COUT(s4_b19_n1_c));
    wire s4_b20_n1_s, s4_b20_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b20_n1_fa (.A(s3_b19_n1_c), .B(s3_b20_n1_s), .CIN(s2_b20_n3_s), .SUM(s4_b20_n1_s), .COUT(s4_b20_n1_c));
    wire s4_b21_n1_s, s4_b21_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b21_n1_fa (.A(s3_b20_n1_c), .B(s3_b21_n1_s), .CIN(s2_b21_n3_s), .SUM(s4_b21_n1_s), .COUT(s4_b21_n1_c));
    wire s4_b22_n1_s, s4_b22_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b22_n1_fa (.A(s3_b21_n1_c), .B(s3_b22_n1_s), .CIN(s2_b22_n3_s), .SUM(s4_b22_n1_s), .COUT(s4_b22_n1_c));
    wire s4_b23_n1_s, s4_b23_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b23_n1_fa (.A(s3_b22_n1_c), .B(s3_b23_n1_s), .CIN(s2_b23_n3_s), .SUM(s4_b23_n1_s), .COUT(s4_b23_n1_c));
    wire s4_b24_n1_s, s4_b24_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b24_n1_fa (.A(s3_b23_n1_c), .B(s3_b24_n1_s), .CIN(s2_b24_n3_s), .SUM(s4_b24_n1_s), .COUT(s4_b24_n1_c));
    wire s4_b25_n1_s, s4_b25_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b25_n1_fa (.A(s3_b24_n1_c), .B(s3_b25_n1_s), .CIN(s2_b25_n3_s), .SUM(s4_b25_n1_s), .COUT(s4_b25_n1_c));
    wire s4_b26_n1_s, s4_b26_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b26_n1_fa (.A(s3_b25_n1_c), .B(s3_b26_n1_s), .CIN(s2_b26_n3_s), .SUM(s4_b26_n1_s), .COUT(s4_b26_n1_c));
    wire s4_b27_n1_s, s4_b27_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b27_n1_fa (.A(s3_b26_n1_c), .B(s3_b27_n1_s), .CIN(s2_b27_n3_s), .SUM(s4_b27_n1_s), .COUT(s4_b27_n1_c));
    wire s4_b28_n1_s, s4_b28_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b28_n1_fa (.A(s3_b27_n1_c), .B(s3_b28_n1_s), .CIN(s2_b28_n3_s), .SUM(s4_b28_n1_s), .COUT(s4_b28_n1_c));
    wire s4_b29_n1_s, s4_b29_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b29_n1_fa (.A(s3_b28_n1_c), .B(s3_b29_n1_s), .CIN(accumulated[29]), .SUM(s4_b29_n1_s), .COUT(s4_b29_n1_c));
    wire s4_b30_n1_s, s4_b30_n1_c;
    assign s4_b30_n1_s = s3_b29_n1_c ^ s3_b30_n1_s ^ 1'b1;
    assign s4_b30_n1_c = (s3_b29_n1_c & s3_b30_n1_s) | (s3_b29_n1_c & 1'b1) | (s3_b30_n1_s & 1'b1);
    wire s4_b31_n1_s, s4_b31_n1_c;
    sky130_fd_sc_hd__fa_1 s4_b31_n1_fa (.A(s3_b30_n1_c), .B(s3_b31_n1_s), .CIN(accumulated[31]), .SUM(s4_b31_n1_s), .COUT(s4_b31_n1_c));
    wire s4_b32_n1_s, s4_b32_n1_c;
    assign s4_b32_n1_s = s3_b31_n1_c ^ s3_b32_n1_s ^ 1'b1;
    assign s4_b32_n1_c = (s3_b31_n1_c & s3_b32_n1_s) | (s3_b31_n1_c & 1'b1) | (s3_b32_n1_s & 1'b1);
    assign sum[0] = s4_b0_n0_s;
    assign carry[0] = accumulated[0];
    assign sum[1] = s4_b0_n0_c;
    assign carry[1] = s4_b1_n1_s;
    assign sum[2] = s4_b1_n1_c;
    assign carry[2] = s4_b2_n1_s;
    assign sum[3] = s4_b2_n1_c;
    assign carry[3] = s4_b3_n1_s;
    assign sum[4] = s4_b3_n1_c;
    assign carry[4] = s4_b4_n1_s;
    assign sum[5] = s4_b4_n1_c;
    assign carry[5] = s4_b5_n1_s;
    assign sum[6] = s4_b5_n1_c;
    assign carry[6] = s4_b6_n1_s;
    assign sum[7] = s4_b6_n1_c;
    assign carry[7] = s4_b7_n1_s;
    assign sum[8] = s4_b7_n1_c;
    assign carry[8] = s4_b8_n1_s;
    assign sum[9] = s4_b8_n1_c;
    assign carry[9] = s4_b9_n1_s;
    assign sum[10] = s4_b9_n1_c;
    assign carry[10] = s4_b10_n1_s;
    assign sum[11] = s4_b10_n1_c;
    assign carry[11] = s4_b11_n1_s;
    assign sum[12] = s4_b11_n1_c;
    assign carry[12] = s4_b12_n1_s;
    assign sum[13] = s4_b12_n1_c;
    assign carry[13] = s4_b13_n1_s;
    assign sum[14] = s4_b13_n1_c;
    assign carry[14] = s4_b14_n1_s;
    assign sum[15] = s4_b14_n1_c;
    assign carry[15] = s4_b15_n1_s;
    assign sum[16] = s4_b15_n1_c;
    assign carry[16] = s4_b16_n1_s;
    assign sum[17] = s4_b16_n1_c;
    assign carry[17] = s4_b17_n1_s;
    assign sum[18] = s4_b17_n1_c;
    assign carry[18] = s4_b18_n1_s;
    assign sum[19] = s4_b18_n1_c;
    assign carry[19] = s4_b19_n1_s;
    assign sum[20] = s4_b19_n1_c;
    assign carry[20] = s4_b20_n1_s;
    assign sum[21] = s4_b20_n1_c;
    assign carry[21] = s4_b21_n1_s;
    assign sum[22] = s4_b21_n1_c;
    assign carry[22] = s4_b22_n1_s;
    assign sum[23] = s4_b22_n1_c;
    assign carry[23] = s4_b23_n1_s;
    assign sum[24] = s4_b23_n1_c;
    assign carry[24] = s4_b24_n1_s;
    assign sum[25] = s4_b24_n1_c;
    assign carry[25] = s4_b25_n1_s;
    assign sum[26] = s4_b25_n1_c;
    assign carry[26] = s4_b26_n1_s;
    assign sum[27] = s4_b26_n1_c;
    assign carry[27] = s4_b27_n1_s;
    assign sum[28] = s4_b27_n1_c;
    assign carry[28] = s4_b28_n1_s;
    assign sum[29] = s4_b28_n1_c;
    assign carry[29] = s4_b29_n1_s;
    assign sum[30] = s4_b29_n1_c;
    assign carry[30] = s4_b30_n1_s;
    assign sum[31] = s4_b30_n1_c;
    assign carry[31] = s4_b31_n1_s;
    assign sum[32] = s4_b31_n1_c;
    assign carry[32] = s4_b32_n1_s;
endmodule

module Nano_csa(input wire [32:0] a,b,c, output wire [32:0] sum,carry);
    assign sum = a ^ b ^ c;
    assign carry = ((a & b) | (a & c) | (b & c)) << 1;
endmodule

module Nano_adder(input wire [32:0] a, b, input wire sub, output wire [32:0] result);
    wire [32:0] p = a ^ (b ^ {33{sub}});
    wire [31:0] g = a[31:0] & (b[31:0] ^ {32{sub}});
    wire [7:0] gp[0:3];
    wire [7:0] gg[0:3];
    wire [8:0] carry;
    assign carry[0] = sub;
    genvar groupno, level, bitno;
    generate
        for (groupno=0; groupno<8; groupno=groupno+1) begin: groups
            wire [3:0] pp = p[4*groupno+:4];
            wire [3:0] gx = g[4*groupno+:4];
            assign gp[0][groupno] = &pp;
            assign gg[0][groupno] = gx[3] | (pp[3]&gx[2]) |
                (pp[3]&pp[2]&gx[1]) | (pp[3]&pp[2]&pp[1]&gx[0]);
            assign carry[groupno+1] = gg[3][groupno] | (gp[3][groupno]&sub);
            assign result[4*groupno] = pp[0] ^ carry[groupno];
            assign result[4*groupno+1] = pp[1] ^ (gx[0] | (pp[0]&carry[groupno]));
            assign result[4*groupno+2] = pp[2] ^ (gx[1] | (pp[1]&gx[0]) | (pp[1]&pp[0]&carry[groupno]));
            assign result[4*groupno+3] = pp[3] ^ (gx[2] | (pp[2]&gx[1]) | (pp[2]&pp[1]&gx[0]) | (pp[2]&pp[1]&pp[0]&carry[groupno]));
        end
        for (level=0; level<3; level=level+1) begin: prefix_levels
            for (bitno=0; bitno<8; bitno=bitno+1) begin: prefix_bits
                if (bitno >= (1<<level)) begin
                    assign gg[level+1][bitno] = gg[level][bitno] | (gp[level][bitno]&gg[level][bitno-(1<<level)]);
                    assign gp[level+1][bitno] = gp[level][bitno]&gp[level][bitno-(1<<level)];
                end else begin
                    assign gg[level+1][bitno] = gg[level][bitno];
                    assign gp[level+1][bitno] = gp[level][bitno];
                end
            end
        end
    endgenerate
    assign result[32] = p[32] ^ carry[8];
endmodule
