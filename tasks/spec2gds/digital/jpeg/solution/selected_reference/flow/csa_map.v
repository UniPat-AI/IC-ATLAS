(* techmap_celltype = "jpeg_csa" *)
module map_csa(input [22:0] a,b,c,output [22:0] sum,carry);
    parameter [22:0] _TECHMAP_CONSTMSK_a_=0;
    parameter [22:0] _TECHMAP_CONSTMSK_b_=0;
    parameter [22:0] _TECHMAP_CONSTMSK_c_=0;
    parameter [22:0] _TECHMAP_CONSTVAL_a_=0;
    parameter [22:0] _TECHMAP_CONSTVAL_b_=0;
    parameter [22:0] _TECHMAP_CONSTVAL_c_=0;
    assign carry[0]=0;
    assign sum[22]=a[22]^b[22]^c[22];
    genvar i;
    generate for(i=0;i<22;i=i+1) begin: bit_slice
        if(_TECHMAP_CONSTMSK_a_[i] || _TECHMAP_CONSTMSK_b_[i] || _TECHMAP_CONSTMSK_c_[i]) begin
            assign sum[i]=a[i]^b[i]^c[i];
            assign carry[i+1]=(a[i]&b[i])|(a[i]&c[i])|(b[i]&c[i]);
        end else begin
            sky130_fd_sc_hd__fa_1 fa(.A(a[i]),.B(b[i]),.CIN(c[i]),.SUM(sum[i]),.COUT(carry[i+1]));
        end
    end endgenerate
endmodule
