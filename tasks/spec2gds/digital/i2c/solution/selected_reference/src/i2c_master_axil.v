                                               
module i2c_master_axil #
(
    parameter DEFAULT_PRESCALE = 1,
    parameter FIXED_PRESCALE = 0,
    parameter CMD_FIFO = 1,
    parameter CMD_FIFO_DEPTH = 32,
    parameter WRITE_FIFO = 1,
    parameter WRITE_FIFO_DEPTH = 32,
    parameter READ_FIFO = 1,
    parameter READ_FIFO_DEPTH = 32
)
(
    input  wire        clk,
    input  wire        rst,

      
                     
       
    input  wire [3:0]  s_axil_awaddr,
    input  wire [2:0]  s_axil_awprot,
    input  wire        s_axil_awvalid,
    output wire        s_axil_awready,
    input  wire [31:0] s_axil_wdata,
    input  wire [3:0]  s_axil_wstrb,
    input  wire        s_axil_wvalid,
    output wire        s_axil_wready,
    output wire [1:0]  s_axil_bresp,
    output wire        s_axil_bvalid,
    input  wire        s_axil_bready,
    input  wire [3:0]  s_axil_araddr,
    input  wire [2:0]  s_axil_arprot,
    input  wire        s_axil_arvalid,
    output wire        s_axil_arready,
    output wire [31:0] s_axil_rdata,
    output wire [1:0]  s_axil_rresp,
    output wire        s_axil_rvalid,
    input  wire        s_axil_rready,

      
                    
       
    input  wire        i2c_scl_i,
    output wire        i2c_scl_o,
    output wire        i2c_scl_t,
    input  wire        i2c_sda_i,
    output wire        i2c_sda_o,
    output wire        i2c_sda_t
);

                                                                              
                  
                                                                              
reg        wack_r, bvalid_r, arready_r, rvalid_r;
reg [15:0] rdata_r;

                                                                            
                                                  
wire zero_r = wack_r & ~bvalid_r;

assign s_axil_awready = wack_r;
assign s_axil_wready  = wack_r;
assign s_axil_bresp   = {2{zero_r}};
assign s_axil_bvalid  = bvalid_r;
assign s_axil_arready = arready_r;
assign s_axil_rdata   = {{16{zero_r}}, rdata_r};
assign s_axil_rresp   = {2{zero_r}};
assign s_axil_rvalid  = rvalid_r;

wire        wr_acc = s_axil_awvalid & s_axil_wvalid & ~bvalid_r;
wire        rd_acc = s_axil_arvalid & ~rvalid_r;
wire [1:0]  wa = s_axil_awaddr[3:2];
wire [1:0]  ra = s_axil_araddr[3:2];
wire [31:0] wd = s_axil_wdata;
wire [3:0]  ws = s_axil_wstrb;

wire wr_status = wr_acc & (wa == 2'd0);
wire wr_cmd    = wr_acc & (wa == 2'd1);
wire wr_data   = wr_acc & (wa == 2'd2);
wire wr_pre    = wr_acc & (wa == 2'd3);

            
reg [6:0]  cmd_addr_r;
reg [4:0]  cmd_flags_r;
                                                                          
                                                                              
reg [15:0] pre_w;
reg        pre_w_is1;                
reg        pre_set;
wire [15:0] prescale_r = pre_set ? pre_w : DEFAULT_PRESCALE;
wire        pre_is1    = pre_set ? pre_w_is1 : (DEFAULT_PRESCALE == 1);
wire [15:0] pre_new    = {ws[1] ? wd[15:8] : prescale_r[15:8],
                          ws[0] ? wd[7:0]  : prescale_r[7:0]};
reg        miss_ack_r, cmd_ovf_r, wr_ovf_r;

                                                         
                                                           
                                   
                                             
wire [4:0] f      = wd[12:8];
wire       f_rd   = f[1];
wire       f_wr   = f[2] | f[3];
wire       f_xfer = f_rd ^ f_wr;
wire [3:0] push_kind = {f_xfer & f_wr,
                        f_xfer & (f[1] | f[3]),
                        f_xfer & f[0],
                        f[4] & (f_xfer | ~(f[1] | f[2] | f[3]))};
wire [6:0] push_addr = ws[0] ? wd[6:0] : cmd_addr_r;

wire cmd_push = wr_cmd & ws[1] & (|f);
wire wrq_push = wr_data & ws[0];

                                                                          
                                                                      
wire       sel_cmd = s_axil_awvalid & s_axil_wvalid & (wa == 2'd1) & ws[1];
wire       sel_wrq = s_axil_awvalid & s_axil_wvalid & (wa == 2'd2) & ws[0];
wire [10:0] cmd_din = {push_addr, push_kind} & {11{sel_cmd}};
wire [8:0]  wrq_din = {wd[7:0], ws[1] & wd[9]} & {9{sel_wrq}};

         
wire        cmd_empty, cmd_full, wrq_empty, wrq_full, rdq_empty, rdq_full;
wire [10:0] cmd_head;
wire [8:0]  wrq_head, rdq_head;
wire        cmd_pop, wrq_pop, rdq_push;
wire [8:0]  rdq_din;
wire        rdq_pop = rd_acc & (ra == 2'd2) & ~rdq_empty;

i2c_fifo #(.W(11), .AW(5), .HEAD(1)) u_cmdq (
    .clk(clk), .rst(rst),
    .push(cmd_push), .din(cmd_din),
    .pop(cmd_pop), .dout(cmd_head),
    .empty(cmd_empty), .full(cmd_full)
);

i2c_fifo #(.W(9), .AW(5)) u_wrq (
    .clk(clk), .rst(rst),
    .push(wrq_push), .din(wrq_din),
    .pop(wrq_pop), .dout(wrq_head),
    .empty(wrq_empty), .full(wrq_full)
);

i2c_fifo #(.W(9), .AW(5)) u_rdq (
    .clk(clk), .rst(rst),
    .push(rdq_push), .din(rdq_din),
    .pop(rdq_pop), .dout(rdq_head),
    .empty(rdq_empty), .full(rdq_full)
);

                                                                              
             
                                                                              
localparam [3:0]
    ST_IDLE   = 4'd0,                                         
    ST_WBUS   = 4'd1,                                                      
    ST_HOLDW  = 4'd2,                                                      
    ST_HOLDR  = 4'd3,                                            
    ST_DISP   = 4'd4,                                                   
    ST_WDATA  = 4'd5,                                   
    ST_RDPUSH = 4'd6,                             
    ST_START  = 4'd8,                                  
    ST_RS     = 4'd9,                    
    ST_STOP   = 4'd10,                       
    ST_ADDR   = 4'd11,                          
    ST_WR     = 4'd12,                             
    ST_RD     = 4'd13,                            
    ST_ACK    = 4'd14;                                    

localparam [1:0] PD_STOP = 2'd0, PD_RS = 2'd1, PD_READ = 2'd2;

reg [3:0]  st;
reg [1:0]  ph;
reg [15:0] cnt;
reg [3:0]  bitcnt;
reg [7:0]  sh;
reg [6:0]  c_addr;
reg [1:0]  c_type;
reg        c_stop;
reg        last_r;
reg        ackbit;
reg [1:0]  pend;
reg        d_stop, d_rs, ctx_rd;
reg        scl_o_r, sda_o_r;
reg        bus_cont_r, bus_act_r;
reg        scl_r, sda_r;

assign i2c_scl_o = scl_o_r;
assign i2c_scl_t = scl_o_r;
assign i2c_sda_o = sda_o_r;
assign i2c_sda_t = sda_o_r;

wire busy = ~(st == ST_IDLE || st == ST_WBUS || st == ST_HOLDW);

wire [6:0] h_addr  = cmd_head[10:4];
wire [1:0] h_type  = cmd_head[3:2];
wire       h_start = cmd_head[1];
wire       h_stop  = cmd_head[0];
wire       c_read  = (c_type == 2'b01);
wire       h_read  = (h_type == 2'b01);

wire tick  = (ph != 2'd2) | scl_r;
                                                                    
reg  tdone_r;
wire tdone = tdone_r;

reg sda_val;
always @* begin
    case (st)
        ST_RS:   sda_val = 1'b1;
        ST_STOP: sda_val = 1'b0;
        ST_RD:   sda_val = 1'b1;
        ST_ACK:  sda_val = ackbit;
        default: sda_val = bitcnt[3] | sh[7];
    endcase
end

wire cmd_avail = ~cmd_empty;
wire in_hold   = (st == ST_HOLDW) | (st == ST_HOLDR);

assign cmd_pop  = ((st == ST_IDLE) | in_hold) & cmd_avail;
assign wrq_pop  = (st == ST_WDATA) & ~wrq_empty;
assign rdq_push = (st == ST_RDPUSH) & ~rdq_full;
assign rdq_din  = {sh, c_stop};

reg set_miss;

always @(posedge clk) begin
    scl_r <= i2c_scl_i;
    sda_r <= i2c_sda_i;
end

always @(posedge clk) begin
    set_miss <= 1'b0;
    if (rst) begin
        st         <= ST_IDLE;
        ph         <= 2'd0;
        scl_o_r    <= 1'b1;
        sda_o_r    <= 1'b1;
        bus_cont_r <= 1'b0;
        set_miss   <= 1'b0;
    end else if (!st[3]) begin
                                                                   
                                                    
        if (st != ST_IDLE && !in_hold) begin
            cnt     <= prescale_r;
            tdone_r <= pre_is1;
        end
        ph      <= 2'd0;
        case (st)
            ST_IDLE: begin
                if (cmd_avail && h_type != 2'b00) begin
                    c_addr <= h_addr;
                    c_type <= h_type;
                    c_stop <= h_stop;
                    st     <= ST_WBUS;
                end
            end
            ST_WBUS: begin
                if (!bus_act_r) begin
                    st <= ST_START;
                    ph <= 2'd2;
                end
            end
            ST_HOLDW, ST_HOLDR: begin
                ctx_rd <= (st == ST_HOLDR);
                if (cmd_avail && (h_type != 2'b00 || h_stop)) begin
                    st     <= ST_DISP;
                    d_stop <= (h_type == 2'b00);
                    d_rs   <= h_start | (h_addr != c_addr) | (h_read != c_read);
                    if (h_type != 2'b00) begin
                        c_addr <= h_addr;
                        c_type <= h_type;
                        c_stop <= h_stop;
                    end
                end
            end
            ST_DISP: begin
                if (ctx_rd) begin
                    ackbit <= d_stop | d_rs;
                    pend   <= d_stop ? PD_STOP : (d_rs ? PD_RS : PD_READ);
                    st     <= ST_ACK;
                end else begin
                    st <= d_stop ? ST_STOP : (d_rs ? ST_RS : ST_WDATA);
                end
            end
            ST_WDATA: begin
                bitcnt <= 4'd0;
                if (!wrq_empty) begin
                    sh     <= wrq_head[8:1];
                    last_r <= wrq_head[0];
                    st     <= ST_WR;
                end
            end
            ST_RDPUSH: begin
                if (!rdq_full) begin
                    if (c_stop) begin
                        ackbit <= 1'b1;
                        pend   <= PD_STOP;
                        st     <= ST_ACK;
                    end else begin
                        st <= ST_HOLDR;
                    end
                end
            end
            default: st <= ST_IDLE;
        endcase
    end else if (tick) begin
        if (!tdone) begin
            cnt     <= cnt - 1'b1;
            tdone_r <= (cnt == 16'd2);
        end else begin
            cnt     <= prescale_r;
            tdone_r <= pre_is1;
            ph      <= ph + 1'b1;
            case (ph)
                2'd0: sda_o_r <= sda_val;
                2'd1: scl_o_r <= 1'b1;
                2'd2: begin
                    case (st)
                        ST_START, ST_RS: sda_o_r <= 1'b0;
                        ST_STOP: begin
                            sda_o_r    <= 1'b1;
                            bus_cont_r <= 1'b0;
                            st         <= ST_IDLE;
                            ph         <= 2'd0;
                        end
                        ST_ADDR, ST_WR: begin
                            if (bitcnt[3])
                                set_miss <= sda_r;
                            else
                                sh <= {sh[6:0], sda_r};
                        end
                        ST_RD: sh <= {sh[6:0], sda_r};
                        default: ;
                    endcase
                end
                2'd3: begin
                    scl_o_r <= 1'b0;
                    bitcnt  <= bitcnt + 1'b1;
                    case (st)
                        ST_START, ST_RS: begin
                            bus_cont_r <= 1'b1;
                            st         <= ST_ADDR;
                            bitcnt     <= 4'd0;
                            sh         <= {c_addr, c_read};
                        end
                        ST_ADDR: begin
                            if (bitcnt[3]) begin
                                bitcnt <= 4'd0;
                                st     <= c_read ? ST_RD : ST_WDATA;
                            end
                        end
                        ST_WR: begin
                            if (bitcnt[3]) begin
                                if (c_type[0] && !last_r)
                                    st <= ST_WDATA;
                                else if (c_stop)
                                    st <= ST_STOP;
                                else
                                    st <= ST_HOLDW;
                            end
                        end
                        ST_RD: begin
                            if (bitcnt == 4'd7)
                                st <= ST_RDPUSH;
                        end
                        ST_ACK: begin
                            bitcnt <= 4'd0;
                            case (pend)
                                PD_STOP: st <= ST_STOP;
                                PD_RS:   st <= ST_RS;
                                default: st <= ST_RD;
                            endcase
                        end
                        default: ;
                    endcase
                end
            endcase
        end
    end
end

                                      
wire start_det = i2c_scl_i & scl_r & sda_r & ~i2c_sda_i;
wire stop_det  = i2c_scl_i & scl_r & ~sda_r & i2c_sda_i;

always @(posedge clk)
    bus_act_r <= ~rst & (start_det | (bus_act_r & ~stop_det));

                                                                              
                
                                                                              
always @(posedge clk) begin
    if (rst) begin
        pre_set    <= 1'b0;
        miss_ack_r <= 1'b0;
        cmd_ovf_r  <= 1'b0;
        wr_ovf_r   <= 1'b0;
    end else if (wr_acc | set_miss) begin
                                                                  
                                                  
        miss_ack_r <= set_miss | (miss_ack_r & ~(wr_status & ws[0] & wd[3]));
        cmd_ovf_r  <= ~(wr_status & ws[1] & wd[10]) & (cmd_ovf_r | (cmd_push & cmd_full));
        wr_ovf_r   <= ~(wr_status & ws[1] & wd[13]) & (wr_ovf_r | (wrq_push & wrq_full));
        pre_set    <= pre_set | (wr_pre && FIXED_PRESCALE == 0);
    end
end

always @(posedge clk) begin
    if (wr_pre && FIXED_PRESCALE == 0) begin
        pre_w     <= pre_new;
        pre_w_is1 <= (pre_new == 16'd1);
    end
end

always @(posedge clk) begin
    if (wr_cmd) begin
        if (ws[0]) cmd_addr_r  <= wd[6:0];
        if (ws[1]) cmd_flags_r <= wd[12:8];
    end
end

wire [15:0] status = {rdq_full, rdq_empty, wr_ovf_r, wrq_full, wrq_empty,
                      cmd_ovf_r, cmd_full, cmd_empty,
                      4'b0000, miss_ack_r, bus_act_r, bus_cont_r, busy};

always @(posedge clk) begin
    if (rst) begin
        wack_r    <= 1'b0;
        bvalid_r  <= 1'b0;
        arready_r <= 1'b0;
        rvalid_r  <= 1'b0;
    end else begin
        wack_r    <= wr_acc;
        bvalid_r  <= wr_acc | (bvalid_r & ~s_axil_bready);
        arready_r <= rd_acc;
        rvalid_r  <= rd_acc | (rvalid_r & ~s_axil_rready);
    end
end

always @(posedge clk) begin
    if (rd_acc) begin
        case (ra)
            2'd0: rdata_r <= status;
            2'd1: rdata_r <= {3'b000, cmd_flags_r, 1'b0, cmd_addr_r};
            2'd2: rdata_r <= {6'd0, rdq_head[0], ~rdq_empty, rdq_head[8:1]};
            2'd3: rdata_r <= prescale_r;
        endcase
    end
end

endmodule
