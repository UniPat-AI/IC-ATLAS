module jpeg_encoder(
    input clk, input ena, input rst, input dstrb,
    input [7:0] din, input [7:0] qnt_val,
    output [5:0] qnt_cnt, output [3:0] size,
    output [3:0] rlen, output [11:0] amp, output douten
);
    function [9:0] fold_add;
        input [9:0] a,b;
        input cin;
        reg [3:0] s0,s10,s11;
        reg [4:0] s20,s21;
        reg c1;
        begin
            s0={1'b0,a[2:0]}+{1'b0,b[2:0]}+cin;
            s10={1'b0,a[5:3]}+{1'b0,b[5:3]};
            s11={1'b0,a[5:3]}+{1'b0,b[5:3]}+1'b1;
            s20={1'b0,a[9:6]}+{1'b0,b[9:6]};
            s21={1'b0,a[9:6]}+{1'b0,b[9:6]}+1'b1;
            c1=s10[3] | ((&(a[5:3]^b[5:3])) & s0[3]);
            fold_add={c1 ? s21[3:0] : s20[3:0],s0[3] ? s11[2:0] : s10[2:0],s0[2:0]};
        end
    endfunction
    function [22:0] fastadd;
        input [22:0] a,b;
        input cin;
        reg [6:0] s0,s10,s11,s20,s21;
        reg [5:0] s30,s31;
        reg c1,c2,c3;
        begin
            s0={1'b0,a[5:0]}+{1'b0,b[5:0]}+cin;
            s10={1'b0,a[11:6]}+{1'b0,b[11:6]};
            s11={1'b0,a[11:6]}+{1'b0,b[11:6]}+1'b1;
            s20={1'b0,a[17:12]}+{1'b0,b[17:12]};
            s21={1'b0,a[17:12]}+{1'b0,b[17:12]}+1'b1;
            s30={1'b0,a[22:18]}+{1'b0,b[22:18]};
            s31={1'b0,a[22:18]}+{1'b0,b[22:18]}+1'b1;
            c1=s0[6];
            c2=s10[6]|((&(a[11:6]^b[11:6]))&c1);
            c3=s20[6]|((&(a[17:12]^b[17:12]))&c2);
            fastadd={c3?s31[4:0]:s30[4:0],c2?s21[5:0]:s20[5:0],c1?s11[5:0]:s10[5:0],s0[5:0]};
        end
    endfunction
    reg [1:0] outstanding;
    reg output_valid,output_last;
    wire completing=output_valid && output_last;
    wire new_epoch=dstrb && (outstanding==0 || (outstanding==1 && completing));
    always @(posedge clk or negedge rst) begin
        if(!rst) outstanding<=0;
        else if(ena && dstrb!=completing)
            outstanding<=completing ? outstanding-1'b1 : outstanding+1'b1;
    end
    reg prefetch,last_sample_d;
    reg [7:0] ac_minimum,first_sample;
    reg uniform_block,block_shortcut;
    wire [8:0] first_absolute=first_sample[7] ? -$signed({first_sample[7],first_sample}) : {1'b0,first_sample};
    wire [8:0] bound_numerator=first_absolute+(first_sample[7] ? 9'd0 : 9'd31);
    wire [3:0] ac_bound=bound_numerator[8:5];
    reg [8:0] variation;
    reg variation_overflow;
    wire signed [8:0] delta=$signed(din)-$signed(first_sample);
    wire [8:0] delta_absolute=delta[8] ? -delta : delta;
    reg [8:0] delta_pipeline;
    reg delta_pending;
    always @(posedge clk) if(ena && receiving && sample_index!=0) delta_pipeline<=delta_absolute;
    always @(posedge clk or negedge rst) begin
        if(!rst) delta_pending<=0;
        else if(ena) delta_pending<=receiving && sample_index!=0;
    end
    wire [9:0] variation_next={1'b0,variation}+{1'b0,delta_pipeline};
    reg [8:0] bounded_variation,proof_first_absolute;
    reg [3:0] proof_ac_bound;
    reg proof_uniform,proof_overflow;
    reg proof_ready;
    always @(posedge clk or negedge rst) begin
        if(!rst) proof_ready<=0;
        else if(ena) proof_ready<=last_sample_d;
    end
    always @(posedge clk) if(ena && last_sample_d) begin
        bounded_variation<=variation_next[8:0];
        proof_overflow<=variation_overflow || variation_next[9];
        proof_first_absolute<=first_absolute;
        proof_ac_bound<=ac_bound;
        proof_uniform<=uniform_block;
    end
                                                             
    wire [8:0] margin=proof_first_absolute+9'd31+(bounded_variation[0] ? 9'd16 : 9'd0);
    wire [8:0] span_bound={1'b0,bounded_variation[8:1]}+{5'd0,margin[8:5]};
    wire [8:0] chosen_bound=proof_uniform ? {5'd0,proof_ac_bound} : span_bound;
    wire [7:0] final_minimum=prefetch && qnt_val<ac_minimum ? qnt_val : ac_minimum;
    wire can_shortcut=!proof_overflow && {1'b0,ac_minimum}>chosen_bound;
    always @(posedge clk) if(ena) begin
        if(dstrb) begin variation<=0; variation_overflow<=0; end
        else if(delta_pending) begin
            variation<=variation_next[8:0];
            variation_overflow<=variation_overflow || variation_next[9];
        end
    end
    always @(posedge clk or negedge rst) begin
        if(!rst) last_sample_d<=0;
        else if(ena) last_sample_d<=last_sample;
    end
    always @(posedge clk or negedge rst) begin
        if(!rst) prefetch<=0;
        else if(ena) begin
            if(new_epoch) prefetch<=1;
            else if(last_sample_d) prefetch<=0;
        end
    end
    always @(posedge clk) if(ena) begin
        if(new_epoch) ac_minimum<=255;
        else if(prefetch && ((receiving && sample_index>1) || last_sample_d) && qnt_val<ac_minimum)
            ac_minimum<=qnt_val;
        if(dstrb) uniform_block<=1;
        else if(receiving) begin
            if(sample_index==0) first_sample<=din;
            else if(din!=first_sample) uniform_block<=0;
        end
        if(proof_ready) block_shortcut<=can_shortcut;
    end
    reg receiving;
    reg [5:0] sample_index;
    reg signed [13:0] sample_sum;
    reg signed [11:0] exception_sum;
    reg signed [13:0] block_sum;
    reg signed [11:0] block_exception;
    wire last_sample = receiving && sample_index == 63;
                                                                    
    wire exception_sample = (64'h0066401910464411 >> sample_index) & 1'b1;
    genvar i, j;
    reg signed [7:0] left_sample[0:3];
    reg [16:0] input_pairs[0:31];
    wire [1:0] pair_x=~sample_index[1:0];
    wire [4:0] pair_index={sample_index[5:3],pair_x};
    wire [16:0] local_pair[0:3];
    generate for(i=0;i<4;i=i+1) begin: horizontal_fold
        wire signed [8:0] pair_sum=$signed(left_sample[i])+$signed(din);
        wire signed [8:0] pair_diff=$signed(left_sample[i])-$signed(din);
        assign local_pair[i]={pair_diff[8:1],pair_sum};
    end endgenerate
    generate for(i=0;i<4;i=i+1) begin: left_store
        always @(posedge clk) if(ena && receiving && !sample_index[2] && sample_index[1:0]==i)
            left_sample[i]<=din;
    end
    for(i=0;i<32;i=i+1) begin: pair_store
        always @(posedge clk) if(ena && receiving && sample_index[2] && pair_index==i)
            input_pairs[i]<=local_pair[i%4];
    end endgenerate
    always @(posedge clk or negedge rst) begin
        if (!rst) begin receiving<=0; sample_index<=0; end
        else if (ena) begin
            if (dstrb) begin receiving<=1; sample_index<=0; end
            else if (receiving) begin
                sample_index<=sample_index+1'b1;
                if (last_sample) receiving<=0;
            end
        end
    end
    always @(posedge clk) if (ena) begin
        if (dstrb) begin sample_sum<=0; exception_sum<=0; end
        else if (receiving) begin
            sample_sum <= sample_sum + $signed(din);
            if (exception_sample) exception_sum<=exception_sum+$signed(din);
        end
        if (last_sample) begin
            block_sum<=sample_sum+$signed(din);
            block_exception<=exception_sum;
        end
    end
    reg [16:0] block_pairs[0:31];
    generate for(i=0;i<32;i=i+1) begin: block_store
        always @(posedge clk) if(ena && last_sample)
            block_pairs[i]<=(i==28) ? local_pair[0] : input_pairs[i];
    end endgenerate

    reg scan_valid;
    reg [5:0] scan_index;
    always @(posedge clk or negedge rst) begin
        if (!rst) begin scan_valid<=0; scan_index<=0; end
        else if (ena) begin
            if (last_sample) begin scan_valid<=1; scan_index<=1; end
            else if(proof_ready && can_shortcut) scan_valid<=0;
            else if (scan_valid) begin
                scan_index<=scan_index+1'b1;
                if (scan_index==63) scan_valid<=0;
            end
        end
    end
    function [1:0] next_parity;
        input [5:0] k;
        begin case(k)
            6'd0: next_parity=2'd1;
            6'd1: next_parity=2'd2;
            6'd2: next_parity=2'd0;
            6'd3: next_parity=2'd3;
            6'd4: next_parity=2'd0;
            6'd5: next_parity=2'd1;
            6'd6: next_parity=2'd2;
            6'd7: next_parity=2'd1;
            6'd8: next_parity=2'd2;
            6'd9: next_parity=2'd0;
            6'd10: next_parity=2'd3;
            6'd11: next_parity=2'd0;
            6'd12: next_parity=2'd3;
            6'd13: next_parity=2'd0;
            6'd14: next_parity=2'd1;
            6'd15: next_parity=2'd2;
            6'd16: next_parity=2'd1;
            6'd17: next_parity=2'd2;
            6'd18: next_parity=2'd1;
            6'd19: next_parity=2'd2;
            6'd20: next_parity=2'd0;
            6'd21: next_parity=2'd3;
            6'd22: next_parity=2'd0;
            6'd23: next_parity=2'd3;
            6'd24: next_parity=2'd0;
            6'd25: next_parity=2'd3;
            6'd26: next_parity=2'd0;
            6'd27: next_parity=2'd1;
            6'd28: next_parity=2'd2;
            6'd29: next_parity=2'd1;
            6'd30: next_parity=2'd2;
            6'd31: next_parity=2'd1;
            6'd32: next_parity=2'd2;
            6'd33: next_parity=2'd1;
            6'd34: next_parity=2'd2;
            6'd35: next_parity=2'd3;
            6'd36: next_parity=2'd0;
            6'd37: next_parity=2'd3;
            6'd38: next_parity=2'd0;
            6'd39: next_parity=2'd3;
            6'd40: next_parity=2'd0;
            6'd41: next_parity=2'd3;
            6'd42: next_parity=2'd1;
            6'd43: next_parity=2'd2;
            6'd44: next_parity=2'd1;
            6'd45: next_parity=2'd2;
            6'd46: next_parity=2'd1;
            6'd47: next_parity=2'd2;
            6'd48: next_parity=2'd3;
            6'd49: next_parity=2'd0;
            6'd50: next_parity=2'd3;
            6'd51: next_parity=2'd0;
            6'd52: next_parity=2'd3;
            6'd53: next_parity=2'd1;
            6'd54: next_parity=2'd2;
            6'd55: next_parity=2'd1;
            6'd56: next_parity=2'd2;
            6'd57: next_parity=2'd3;
            6'd58: next_parity=2'd0;
            6'd59: next_parity=2'd3;
            6'd60: next_parity=2'd1;
            6'd61: next_parity=2'd2;
            6'd62: next_parity=2'd3;
            6'd63: next_parity=2'd0;
        endcase end
    endfunction
    reg [1:0] scheduled_x;
    reg scheduled_y;
    wire [1:0] upcoming_parity=next_parity(scan_index);
    always @(posedge clk) if(ena) begin
        if(last_sample) begin scheduled_x<=2'b10; scheduled_y<=0; end
        else if(scan_valid) begin
            scheduled_x<={upcoming_parity[0],~upcoming_parity[0]};
            scheduled_y<=upcoming_parity[1];
        end
    end
    wire [1:0] parity;
    wire exact_term, exception_term;
    wire [184:0] weights;
    jpeg_constants constants(scan_index,parity,exact_term,exception_term,weights);
    reg [184:0] pip_weights;
    reg [1:0] pip_parity;
    reg signed [13:0] pip_correction;
    reg pip_valid;
    always @(posedge clk or negedge rst) begin
        if (!rst) pip_valid<=0;
        else if (ena) pip_valid<=scan_valid && !(proof_ready && can_shortcut);
    end
    always @(posedge clk) if (ena && scan_valid) begin
        pip_weights<=weights;
        pip_parity<=parity;
        pip_correction<=exception_term ? (block_exception<<<1) : exact_term ? 14'sd0 : block_sum;
    end
    wire [21:0] total;
    reg [3:0] tv;
    wire [159:0] folded_vector;
    generate for(i=0;i<16;i=i+1) begin: multiply
        reg [9:0] f;
        localparam X=i%4,Y=i/4;
        wire [16:0] top_pair=block_pairs[Y*4+X];
        wire [16:0] bottom_pair=block_pairs[(7-Y)*4+X];
        wire signed [8:0] top=(top_pair[8:0] & {9{scheduled_x[0]}}) |
            ({top_pair[16:9],top_pair[0]} & {9{scheduled_x[1]}});
        wire signed [8:0] bottom=(bottom_pair[8:0] & {9{scheduled_x[0]}}) |
            ({bottom_pair[16:9],bottom_pair[0]} & {9{scheduled_x[1]}});
        wire [9:0] adjusted_bottom={bottom[8],bottom} ^ {10{scheduled_y}};
        wire [9:0] combined=fold_add({top[8],top},adjusted_bottom,scheduled_y);
        always @(posedge clk) if(ena && scan_valid) f<=combined;
        assign folded_vector[i*10+:10]=f;
    end endgenerate
    jpeg_dot dot(clk,ena,pip_valid,tv[0],tv[1],tv[2],folded_vector,pip_weights,pip_parity[0]^pip_parity[1],pip_correction,total);
    always @(posedge clk or negedge rst) begin
        if (!rst) tv<=0;
        else if (ena) tv<={tv[2:0],pip_valid};
    end
    reg [5:0] dc_pipe;
    always @(posedge clk or negedge rst) begin
        if(!rst) dc_pipe<=0;
        else if(ena) dc_pipe<={dc_pipe[4:0],last_sample};
    end
    wire signed [11:0] coefficient=dc_pipe[4] ? block_sum[13:2] : (dc_pipe[5] && block_shortcut) ? 12'sd0 : total[21:10];
    reg [5:0] quant_address;
    assign qnt_cnt=quant_address;
    always @(posedge clk or negedge rst) begin
        if(!rst) quant_address<=63;
        else if(ena) begin
            if(new_epoch) quant_address<=0;
            else if(prefetch && receiving) quant_address<=quant_address+1'b1;
            else if(dc_pipe[2]) quant_address<=0;
            else if(tv[1]) quant_address<=quant_address+1'b1;
        end
    end
    wire synthetic_eob=dc_pipe[5] && block_shortcut;
    reg [4:0] dc_symbols,eob_symbols;
    always @(posedge clk or negedge rst) begin
        if(!rst) begin dc_symbols<=0; eob_symbols<=0; end
        else if(ena) begin
            dc_symbols<={dc_symbols[3:0],dc_pipe[4]};
            eob_symbols<={eob_symbols[3:0],synthetic_eob};
        end
    end
    wire at_dc=dc_symbols[4], at_eob=eob_symbols[4];
    wire [10:0] magnitude;
    wire negative, quant_valid;
    reg [5:0] quant_index;
    always @(posedge clk or negedge rst) begin
        if(!rst) quant_index<=0;
        else if(ena && quant_valid) quant_index<=at_dc ? 6'd1 : quant_index+1'b1;
    end
    jpeg_quantizer quantizer(.clk(clk),.ena(ena),.rst(rst),.valid(tv[3] || dc_pipe[4] || synthetic_eob),.index(6'd0),
        .coefficient(coefficient),.divisor(qnt_val),.out_valid(quant_valid),
        .out_index(),.magnitude(magnitude),.negative(negative));
    reg [3:0] category;
    integer b;
    always @* begin
        category=0;
        for (b=0;b<11;b=b+1) if (head_magnitude[b]) category=b+1;
    end
    reg [5:0] run;
    reg [18:0] fifo [0:3];
    reg [1:0] rd,wr;
    reg full;
    reg [1:0] emitted_zrl;
    wire nonzero=|magnitude;
    wire push=quant_valid && (nonzero || at_dc || at_eob || quant_index==63);
    wire [18:0] head=fifo[rd];
    wire [10:0] head_magnitude=head[10:0];
    wire [5:0] head_run={head[17:16]-emitted_zrl,head[15:12]};
    wire empty=(rd==wr) && !full;
    wire [1:0] next_wr=wr+1'b1;
    wire pop=!empty && head_run<16;
    wire [10:0] amplitude=head[11] ? ~head[10:0] : head[10:0];
    reg [3:0] output_size,output_run;
    reg [10:0] output_amplitude;
    assign douten=output_valid;
    assign size=output_size;
    assign rlen=output_run;
    assign amp={1'b0,output_amplitude};
    always @(posedge clk or negedge rst) begin
        if(!rst) begin output_valid<=0; output_last<=0; end
        else if(ena) begin
            output_valid<=!empty;
            output_last<=pop && head[18];
        end
    end
    always @(posedge clk) if(ena && !empty) begin
        output_size<=pop ? category : 4'd0;
        output_run<=pop ? head_run[3:0] : 4'd15;
        output_amplitude<=pop ? amplitude : 11'd0;
    end
    always @(posedge clk) if (ena && push)
        fifo[wr]<={at_eob || (!at_dc && quant_index==63), nonzero && !at_dc ? run : 6'd0, negative, magnitude};
    always @(posedge clk or negedge rst) begin
        if (!rst) begin
            run<=0; rd<=0; wr<=0; full<=0; emitted_zrl<=0;
        end else if (ena) begin
            if (quant_valid) begin
                if (nonzero || at_dc || at_eob || quant_index==63) run<=0;
                else run<=run+1'b1;
            end
            if (push) wr<=next_wr;
            if (push != pop) full<=push && next_wr==rd;
            if (!empty) begin
                if (pop) begin
                    rd<=rd+1'b1; emitted_zrl<=0;
                end else begin
                    emitted_zrl<=emitted_zrl+1'b1;
                end
            end
        end
    end
endmodule

module jpeg_quantizer(
    input clk,ena,rst,valid, input [5:0] index,
    input signed [11:0] coefficient, input [7:0] divisor,
    output out_valid, output [5:0] out_index,
    output [10:0] magnitude, output negative
);
    function [8:0] subtract9;
        input [8:0] a,b;
        reg [3:0] s0,s10,s11,s20,s21;
        reg c1,c2;
        begin
            s0={1'b0,a[2:0]}+{1'b0,~b[2:0]}+1'b1;
            s10={1'b0,a[5:3]}+{1'b0,~b[5:3]};
            s11={1'b0,a[5:3]}+{1'b0,~b[5:3]}+1'b1;
            s20={1'b0,a[8:6]}+{1'b0,~b[8:6]};
            s21={1'b0,a[8:6]}+{1'b0,~b[8:6]}+1'b1;
            c1=s0[3];
            c2=s10[3]|((&(a[5:3]^~b[5:3]))&c1);
            subtract9={c2?s21[2:0]:s20[2:0],c1?s11[2:0]:s10[2:0],s0[2:0]};
        end
    endfunction
    wire [11:0] inv_coefficient=coefficient ^ {12{coefficient[11]}};
    wire [4:0] prep0={1'b0,inv_coefficient[3:0]}+{1'b0,divisor[3:0]}+coefficient[11];
    wire [4:0] prep10={1'b0,inv_coefficient[7:4]}+{1'b0,divisor[7:4]};
    wire [4:0] prep11={1'b0,inv_coefficient[7:4]}+{1'b0,divisor[7:4]}+1'b1;
    wire carry8=prep10[4] | ((&(inv_coefficient[7:4]^divisor[7:4])) & prep0[4]);
    wire [3:0] prep2=inv_coefficient[11:8]+carry8;
    wire [12:0] biased={1'b0,prep2,prep0[4] ? prep11[3:0] : prep10[3:0],prep0[3:0]};
    reg [10:0] qr0;
    reg [2:0] rr0;
            wire [2:0] a=biased[11:9];
            reg [2:0] digit,remainder;
            always @* begin
                digit=0; remainder=a;
                case(divisor)
                    1: begin digit=a; remainder=0; end
                    2: begin digit={1'b0,a[2:1]}; remainder={2'b0,a[0]}; end
                    3: begin
                        digit=a>=3 ? 1 : 0;
                        remainder=a>=3 ? a-3'd3 : a;
                    end
                    4: begin digit={2'b0,a[2]}; remainder={1'b0,a[1:0]}; end
                    default: begin digit=0; remainder=a; end
                endcase
            end

    reg [7:0] dr0;
    reg [9:0] tr0;
    reg [5:0] ir0;
    reg sr0,vr0;
    always @(posedge clk) if(ena && valid) begin
        qr0<={biased[8:1],digit}; rr0<=remainder; dr0<=divisor;
        tr0<={2'b0,divisor}+{1'b0,divisor,1'b0};
        ir0<=index; sr0<=coefficient[11];
    end
    always @(posedge clk or negedge rst) begin
        if(!rst) vr0<=0;
        else if(ena) vr0<=valid;
    end
    wire [10:0] q[0:4];
    wire [7:0] remn[0:4],div[0:4];
    wire [9:0] triple[0:4];
    wire [5:0] idx[0:4];
    wire [4:0] sign_bit,val;
    assign q[0]=qr0; assign remn[0]={5'd0,rr0}; assign div[0]=dr0; assign triple[0]=tr0;
    assign idx[0]=ir0; assign sign_bit[0]=sr0; assign val[0]=vr0;
    genvar s;
    generate for(s=0;s<4;s=s+1) begin: divide
        localparam R=(5+2*s<8) ? 5+2*s : 8;
        wire [10:0] next_q;
        wire [7:0] next_rem;
        begin: digit_pair
            wire [8:0] a={remn[s],q[s][10]};
            wire [8:0] d1=subtract9(a,{1'b0,div[s]});
            wire [7:0] r1=d1[8] ? a[7:0] : d1[7:0];
            wire [8:0] b={r1,q[s][9]};
            wire [8:0] d2=subtract9(b,{1'b0,div[s]});
            assign next_rem=d2[8] ? b[7:0] : d2[7:0];
            assign next_q={q[s][8:0],!d1[8],!d2[8]};
        end
        reg [10:0] qr;
        reg [R-1:0] rr;
        reg [7:0] dr;
        reg [9:0] tr;
        reg [5:0] ir;
        reg sr,vr;
        always @(posedge clk) if(ena && val[s]) begin
            qr<=next_q; rr<=next_rem[R-1:0];
            dr<=div[s]; tr<=triple[s]; ir<=idx[s]; sr<=sign_bit[s];
        end
        always @(posedge clk or negedge rst) begin
            if(!rst) vr<=0;
            else if(ena) vr<=val[s];
        end
        assign q[s+1]=qr; assign remn[s+1]=rr; assign div[s+1]=dr; assign triple[s+1]=tr;
        assign idx[s+1]=ir; assign sign_bit[s+1]=sr; assign val[s+1]=vr;
    end endgenerate
    assign magnitude=q[4];
    assign out_valid=val[4]; assign out_index=idx[4];
    assign negative=sign_bit[4] && |magnitude;
endmodule

module jpeg_csa(input [22:0] a,b,c,output [22:0] sum,carry);
    assign sum=a^b^c;
    assign carry=((a&b)|(a&c)|(b&c))<<1;
endmodule
