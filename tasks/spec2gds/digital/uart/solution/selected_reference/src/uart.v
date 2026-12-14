                                            
                                                                              
                                                                           
                                    
  
                                                                            
                                                             
                                                                       
                                                                            
                                                    
  
                                                                             
                                                                               
                                                                   
                                                             
module uart #
(
    parameter DATA_WIDTH = 8
)
(
    input  wire                   clk,
    input  wire                   rst,

    input  wire [DATA_WIDTH-1:0]  s_axis_tdata,
    input  wire                   s_axis_tvalid,
    output wire                   s_axis_tready,

    output wire [DATA_WIDTH-1:0]  m_axis_tdata,
    output wire                   m_axis_tvalid,
    input  wire                   m_axis_tready,

    input  wire                   rxd,
    output wire                   txd,

    output wire                   tx_busy,
    output wire                   rx_busy,
    output wire                   rx_overrun_error,
    output wire                   rx_frame_error,

    input  wire [15:0]            prescale
);

localparam W = DATA_WIDTH;

reg         tbusy;
reg         tready;
reg         rbusy;

                                                                            
                                                                            
                                                                             
                                                                   
reg  [3:0]  clo;
reg  [11:0] chi;
reg         tick;
wire        accept = tready & s_axis_tvalid;
wire        reload = tick | accept | rst;

always @(posedge clk) begin
    clo  <= reload ? prescale[3:0] : clo - 4'd1;
    tick <= reload ? (prescale == 16'd1) : ({chi, clo} == 16'd2);
end

wire chi_clk;
uart_icg u_icg_chi (.CLK(clk), .GATE(reload | (clo == 4'd0)), .GCLK(chi_clk));
                                                                            
reg [11:0] chi_m1;
integer i;
always @* for (i = 0; i < 12; i = i + 1)
    chi_m1[i] = chi[i] ^ ~|(chi & ((12'd1 << i) - 12'd1));
always @(posedge chi_clk) chi <= reload ? prescale[15:4] : chi_m1;

                                                                            
reg [2:0]   tsub;
reg [W:0]   tsr;
reg         txd_r;

wire tbnd = tbusy & tick & (&tsub);

wire tsub_clk, tsr_clk;
uart_icg u_icg_tsub (.CLK(clk), .GATE(accept | (tbusy & tick)), .GCLK(tsub_clk));
uart_icg u_icg_tsr  (.CLK(clk), .GATE(accept | tbnd),           .GCLK(tsr_clk));

always @(posedge tsub_clk) tsub <= accept ? 3'd0 : tsub + 3'd1;
always @(posedge tsr_clk)  tsr  <= accept ? {1'b1, s_axis_tdata} : {1'b0, tsr[W:1]};

always @(posedge clk) begin
    if (rst) begin
        txd_r  <= 1'b1;
        tbusy  <= 1'b0;
        tready <= 1'b0;
    end else if (!tbusy) begin
        tready <= 1'b1;
        if (accept) begin
            tbusy  <= 1'b1;
            tready <= 1'b0;
            txd_r  <= 1'b0;
        end
    end else if (tbnd) begin
        if (tsr == {(W+1){1'b0}}) begin
            tbusy  <= 1'b0;
            tready <= 1'b1;
        end else begin
            txd_r  <= tsr[0];
        end
    end
end

assign s_axis_tready = tready;
assign txd           = txd_r;
assign tx_busy       = tbusy;

                                                                            
reg         rxd_r;
reg [2:0]   rsub;
reg [W:0]   rsr;
reg         rstart;
reg [W-1:0] mdata;
reg         mvalid;
reg         ovr;
reg         ferr;

wire rgo   = ~rbusy & rstart & ~rxd_r;                            
wire rbnd  = rbusy & tick & (&rsub);
wire rdone = rbnd & ~rstart & rsr[0];                              

wire rsub_clk, rsr_clk, mdata_clk;
uart_icg u_icg_rsub  (.CLK(clk), .GATE(rgo | (rbusy & tick)),   .GCLK(rsub_clk));
uart_icg u_icg_rsr   (.CLK(clk), .GATE(rgo | (rbnd & ~rstart)), .GCLK(rsr_clk));
uart_icg u_icg_mdata (.CLK(clk), .GATE(rdone & rxd_r),          .GCLK(mdata_clk));

always @(posedge rsub_clk)  rsub  <= rgo ? 3'd4 : rsub + 3'd1;
always @(posedge rsr_clk)   rsr   <= rgo ? {1'b1, {W{1'b0}}} : {rxd_r, rsr[W:1]};
always @(posedge mdata_clk) mdata <= rsr[W:1];

always @(posedge clk) begin
    rxd_r <= rxd;

    if (!rbusy)    rstart <= rstart | rxd_r;                                            
    else if (rbnd) rstart <= 1'b0;

    ovr  <= 1'b0;
    ferr <= 1'b0;
    if (mvalid & m_axis_tready) mvalid <= 1'b0;

    if (rgo) begin
        rbusy <= 1'b1;
    end else if (rbnd) begin
        if (rstart) begin
            if (rxd_r) rbusy <= 1'b0;
        end else if (rsr[0]) begin
            rbusy <= 1'b0;
            if (rxd_r) begin
                mvalid <= 1'b1;
                ovr    <= mvalid;
            end else begin
                ferr   <= 1'b1;
            end
        end
    end

    if (rst) begin
        rstart <= 1'b0;
        rbusy  <= 1'b0;
        mvalid <= 1'b0;
        ovr    <= 1'b0;
        ferr   <= 1'b0;
    end
end

assign m_axis_tdata     = mdata & {W{mvalid}};                                              
assign m_axis_tvalid    = mvalid;
assign rx_busy          = rbusy;
assign rx_overrun_error = ovr;
assign rx_frame_error   = ferr;

endmodule

                                                                            
                                                                   
module uart_icg (
    input  wire CLK,
    input  wire GATE,
    output wire GCLK
);
reg en;
always @(CLK or GATE) if (!CLK) en = GATE;
assign GCLK = CLK & en;
endmodule
