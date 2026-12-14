                                                                      
                                                                      
                                                          
                                                                      
                                     
module i2c_fifo #(
    parameter W    = 8,
    parameter AW   = 5,
    parameter HEAD = 0
) (
    input  wire         clk,
    input  wire         rst,
    input  wire         push,
    input  wire [W-1:0] din,
    input  wire         pop,
    output wire [W-1:0] dout,
    output wire         empty,
    output wire         full
);

reg [W-1:0]  mem [0:(1<<AW)-1];
reg [AW-1:0] wp_q, rp;
reg          wz;
reg          a_empty, a_full;

                                                                        
                                                     
wire [AW-1:0] wp = wz ? {AW{1'b0}} : wp_q;

wire [AW-1:0] wp_inc = wp + 1'b1;
wire [AW-1:0] rp_inc = rp + 1'b1;

wire a_push, a_pop;

wire wclk;
i2c_icg u_wcg (.clk(clk), .en(a_push), .gclk(wclk));

always @(posedge wclk) begin
    if (a_push)
        mem[wp] <= din;
end

always @(posedge clk) begin
    if (rst)
        rp <= {AW{1'b0}};
    else if (a_pop)
        rp <= rp_inc;
end

                                                                            
                                                                          
                                              
always @(posedge clk) begin
    if (rst) begin
        wz      <= 1'b1;
        a_empty <= 1'b1;
        a_full  <= 1'b0;
    end else if (a_push & ~a_pop) begin
        wz      <= 1'b0;
        a_empty <= 1'b0;
        a_full  <= (wp_inc == rp);
    end else if (a_pop & ~a_push) begin
        wz      <= 1'b0;
        a_full  <= 1'b0;
        a_empty <= (rp_inc == wp);
    end
end

always @(posedge clk) begin
    if (a_push)
        wp_q <= wp_inc;
end

assign full = a_full;

generate
if (HEAD) begin : g_head
    reg [W-1:0] head;
    reg         hv;

    wire do_push = push & ~a_full;
    wire refill  = ~hv | pop;
                                                                          
    assign a_pop  = refill & ~a_empty;
    assign a_push = do_push & ~(refill & a_empty);

                                                                           
    always @(posedge clk) begin
        if (refill & (~a_empty | push))
            head <= a_empty ? din : mem[rp];
    end

                                                              
    always @(posedge clk)
        hv <= ~rst & ((hv & ~pop) | ~a_empty | do_push);

    assign dout  = head;
    assign empty = ~hv;
end else begin : g_plain
    assign a_push = push & ~a_full;
    assign a_pop  = pop & ~a_empty;
    assign dout   = mem[rp];
    assign empty  = a_empty;
end
endgenerate

endmodule
