                                                                             
                                                                      
  
                                                                           
                                                                            
                                                                          
                                          
`default_nettype none

module axis_arb_mux #
(
    parameter S_COUNT = 4,
    parameter DATA_WIDTH = 8,
    parameter KEEP_ENABLE = (DATA_WIDTH>8),
    parameter KEEP_WIDTH = ((DATA_WIDTH+7)/8),
    parameter ID_ENABLE = 0,
    parameter S_ID_WIDTH = 8,
    parameter M_ID_WIDTH = S_ID_WIDTH+$clog2(S_COUNT),
    parameter DEST_ENABLE = 0,
    parameter DEST_WIDTH = 8,
    parameter USER_ENABLE = 1,
    parameter USER_WIDTH = 1,
    parameter LAST_ENABLE = 1,
    parameter UPDATE_TID = 0,
    parameter ARB_TYPE_ROUND_ROBIN = 0,
    parameter ARB_LSB_HIGH_PRIORITY = 1
)
(
    input  wire                          clk,
    input  wire                          rst,

    input  wire [S_COUNT*DATA_WIDTH-1:0] s_axis_tdata,
    input  wire [S_COUNT*KEEP_WIDTH-1:0] s_axis_tkeep,
    input  wire [S_COUNT-1:0]            s_axis_tvalid,
    output wire [S_COUNT-1:0]            s_axis_tready,
    input  wire [S_COUNT-1:0]            s_axis_tlast,
    input  wire [S_COUNT*S_ID_WIDTH-1:0] s_axis_tid,
    input  wire [S_COUNT*DEST_WIDTH-1:0] s_axis_tdest,
    input  wire [S_COUNT*USER_WIDTH-1:0] s_axis_tuser,

    output wire [DATA_WIDTH-1:0]         m_axis_tdata,
    output wire [KEEP_WIDTH-1:0]         m_axis_tkeep,
    output wire                          m_axis_tvalid,
    input  wire                          m_axis_tready,
    output wire                          m_axis_tlast,
    output wire [M_ID_WIDTH-1:0]         m_axis_tid,
    output wire [DEST_WIDTH-1:0]         m_axis_tdest,
    output wire [USER_WIDTH-1:0]         m_axis_tuser
);

localparam PW = DATA_WIDTH + USER_WIDTH + 1;                                 

                 
                                           
                                                                           
reg  [S_COUNT-1:0] lock_reg;
reg                idle_reg;
reg                m_valid_reg;
reg  [PW-1:0]      m_pay_reg;

wire [S_COUNT-1:0] tv  = s_axis_tvalid;
wire [S_COUNT-1:0] tl  = s_axis_tlast;
wire               mtr = m_axis_tready;

wire [PW-1:0] din [0:S_COUNT-1];
genvar i;
generate
    for (i = 0; i < S_COUNT; i = i + 1) begin : g_din
        assign din[i] = {s_axis_tuser[i*USER_WIDTH +: USER_WIDTH], tl[i], s_axis_tdata[i*DATA_WIDTH +: DATA_WIDTH]};
    end
endgenerate

                                                                         
                                                                          
                                                                             
                                                                              
                                                                           
                                                                         
wire [S_COUNT-1:0] take, pri;
wire               hold, rst_n;
assign pri[0] = 1'b1;
axm_inv  u_pri1 (.a(tv[0]), .y(pri[1]));
axm_nor2 u_pri2 (.a(tv[0]), .b(tv[1]), .y(pri[2]));
axm_nor3 u_pri3 (.a(tv[0]), .b(tv[1]), .c(tv[2]), .y(pri[3]));
wire [S_COUNT-1:0] lk_n, id_n;
axm_nand3 u_id0 (.a(idle_reg), .b(mtr), .c(tv[0]), .y(id_n[0]));
generate
    for (i = 0; i < S_COUNT; i = i + 1) begin : g_take
        axm_nand3 u_lk (.a(lock_reg[i]), .b(mtr), .c(tv[i]), .y(lk_n[i]));
        axm_nand2 u_tk (.a(lk_n[i]), .b(id_n[i]), .y(take[i]));
    end
    for (i = 1; i < S_COUNT; i = i + 1) begin : g_id
        axm_nand4 u_id (.a(idle_reg), .b(mtr), .c(tv[i]), .d(pri[i]), .y(id_n[i]));
    end
endgenerate
assign s_axis_tready = take;
                                                                          
axm_nor2 u_hold (.a(mtr), .b(rst), .y(hold));
axm_inv  u_rstn (.a(rst), .y(rst_n));

                                                                           
                                                                           
                                                  
wire [PW-1:0] pay_next;
generate
    for (i = 0; i < PW; i = i + 1) begin : g_pay
        wire pa_n, pb_n, ph_n;
        axm_a22oi u_pa (.a1(take[0]), .a2(din[0][i]), .b1(take[1]), .b2(din[1][i]), .y(pa_n));
        axm_a22oi u_pb (.a1(take[2]), .a2(din[2][i]), .b1(take[3]), .b2(din[3][i]), .y(pb_n));
        axm_nand2 u_ph (.a(hold), .b(m_pay_reg[i]), .y(ph_n));
        axm_nand3 u_p  (.a(pa_n), .b(pb_n), .c(ph_n), .y(pay_next[i]));
    end
endgenerate

                                                       
wire valid_next, t01_n, t23_n, vh_n;
axm_nor2  u_t01 (.a(take[0]), .b(take[1]), .y(t01_n));
axm_nor2  u_t23 (.a(take[2]), .b(take[3]), .y(t23_n));
axm_nand2 u_vh  (.a(m_valid_reg), .b(hold), .y(vh_n));
axm_nand3 u_v   (.a(t01_n), .b(t23_n), .c(vh_n), .y(valid_next));

                                                                         
                                                                          
                                          
                                                         
wire [S_COUNT-1:0] lock_next;
generate
    for (i = 0; i < S_COUNT; i = i + 1) begin : g_lock
        wire nlt;
        axm_nor2   u_nlt (.a(lock_reg[i]), .b(take[i]), .y(nlt));
        axm_a211oi u_l   (.a1(take[i]), .a2(tl[i]), .b1(rst), .c1(nlt), .y(lock_next[i]));
    end
endgenerate

                                                                           
                  
                                                                   
wire nl01, nl23, notv, ik_n, idle_next;
axm_a22oi u_nl01 (.a1(take[0]), .a2(tl[0]), .b1(take[1]), .b2(tl[1]), .y(nl01));
axm_a22oi u_nl23 (.a1(take[2]), .a2(tl[2]), .b1(take[3]), .b2(tl[3]), .y(nl23));
axm_nor4  u_notv (.a(tv[0]), .b(tv[1]), .c(tv[2]), .d(tv[3]), .y(notv));
axm_o21ai u_ik   (.a1(notv), .a2(hold), .b1(idle_reg), .y(ik_n));
axm_nand4 u_idle (.a(rst_n), .b(nl01), .c(nl23), .d(ik_n), .y(idle_next));

always @(posedge clk) begin
    m_pay_reg   <= pay_next;
    m_valid_reg <= valid_next;
    lock_reg    <= lock_next;
    idle_reg    <= idle_next;
end

assign m_axis_tdata  = m_pay_reg[DATA_WIDTH-1:0];
assign m_axis_tlast  = m_pay_reg[DATA_WIDTH];
assign m_axis_tuser  = m_pay_reg[DATA_WIDTH+1 +: USER_WIDTH];
assign m_axis_tvalid = m_valid_reg;
assign m_axis_tkeep  = {KEEP_WIDTH{1'b1}};
assign m_axis_tid    = {M_ID_WIDTH{1'b0}};
assign m_axis_tdest  = {DEST_WIDTH{1'b0}};

endmodule

`default_nettype wire
