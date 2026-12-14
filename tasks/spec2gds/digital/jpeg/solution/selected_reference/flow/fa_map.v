(* techmap_celltype = "jpeg_fulladder" *)
module map_fulladder(input a,b,c,output sum,carry);
    sky130_fd_sc_hd__fa_1 cell_fa(.A(a),.B(b),.CIN(c),.SUM(sum),.COUT(carry));
endmodule
