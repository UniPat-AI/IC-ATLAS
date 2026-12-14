/*

Copyright (c) 2014-2018 Alex Forencich

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.

*/

// Language: Verilog 2001

`resetall
`timescale 1ns / 1ps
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

      
                        
       
    input  wire [S_COUNT*DATA_WIDTH-1:0]  s_axis_tdata,
    input  wire [S_COUNT*KEEP_WIDTH-1:0]  s_axis_tkeep,
    input  wire [S_COUNT-1:0]             s_axis_tvalid,
    output wire [S_COUNT-1:0]             s_axis_tready,
    input  wire [S_COUNT-1:0]             s_axis_tlast,
    input  wire [S_COUNT*S_ID_WIDTH-1:0]  s_axis_tid,
    input  wire [S_COUNT*DEST_WIDTH-1:0]  s_axis_tdest,
    input  wire [S_COUNT*USER_WIDTH-1:0]  s_axis_tuser,

      
                        
       
    output wire [DATA_WIDTH-1:0]          m_axis_tdata,
    output wire [KEEP_WIDTH-1:0]          m_axis_tkeep,
    output wire                           m_axis_tvalid,
    input  wire                           m_axis_tready,
    output wire                           m_axis_tlast,
    output wire [M_ID_WIDTH-1:0]          m_axis_tid,
    output wire [DEST_WIDTH-1:0]          m_axis_tdest,
    output wire [USER_WIDTH-1:0]          m_axis_tuser
);

localparam CL_S_COUNT = $clog2(S_COUNT);
localparam S_PAYLOAD_WIDTH = DATA_WIDTH+KEEP_WIDTH+1+S_ID_WIDTH+DEST_WIDTH+USER_WIDTH;
localparam M_PAYLOAD_WIDTH = DATA_WIDTH+KEEP_WIDTH+1+M_ID_WIDTH+DEST_WIDTH+USER_WIDTH;

wire [S_COUNT-1:0] request;
wire [S_COUNT-1:0] acknowledge;
wire [S_COUNT-1:0] grant;
wire [CL_S_COUNT-1:0] grant_encoded;

                                                                          
reg [S_COUNT*S_PAYLOAD_WIDTH-1:0] s_axis_payload_reg;
reg [S_COUNT-1:0] s_axis_tvalid_reg;
wire [S_COUNT-1:0] s_axis_tlast_reg;

reg [M_PAYLOAD_WIDTH-1:0] m_axis_payload_reg;
reg [M_PAYLOAD_WIDTH-1:0] temp_m_axis_payload_reg;
reg m_axis_tvalid_reg;
reg temp_m_axis_tvalid_reg;

                                                                            
wire [S_COUNT-1:0] input_pop = grant & {S_COUNT{!temp_m_axis_tvalid_reg}};
assign s_axis_tready = ~s_axis_tvalid_reg | input_pop;

reg [S_PAYLOAD_WIDTH-1:0] current_s_payload;
wire [DATA_WIDTH-1:0] current_s_tdata;
wire [KEEP_WIDTH-1:0] current_s_tkeep;
wire current_s_tlast;
wire [S_ID_WIDTH-1:0] current_s_tid;
wire [DEST_WIDTH-1:0] current_s_tdest;
wire [USER_WIDTH-1:0] current_s_tuser;
wire current_s_tvalid = |(s_axis_tvalid_reg & grant);

assign {current_s_tuser, current_s_tdest, current_s_tid,
        current_s_tlast, current_s_tkeep, current_s_tdata} = current_s_payload;

integer mux_index;
always @* begin
    current_s_payload = 0;
    for (mux_index = 0; mux_index < S_COUNT; mux_index = mux_index + 1) begin
        current_s_payload = current_s_payload |
            (s_axis_payload_reg[mux_index*S_PAYLOAD_WIDTH +: S_PAYLOAD_WIDTH] &
             {S_PAYLOAD_WIDTH{grant[mux_index]}});
    end
end

reg [M_ID_WIDTH-1:0] m_axis_tid_int;
always @* begin
    m_axis_tid_int = current_s_tid;
    if (UPDATE_TID && S_COUNT > 1) begin
        m_axis_tid_int[M_ID_WIDTH-1:M_ID_WIDTH-CL_S_COUNT] = grant_encoded;
    end
end

wire [M_PAYLOAD_WIDTH-1:0] m_axis_payload_int =
    {current_s_tuser, current_s_tdest, m_axis_tid_int,
     current_s_tlast, current_s_tkeep, current_s_tdata};

                   
arbiter #(
    .PORTS(S_COUNT),
    .ARB_TYPE_ROUND_ROBIN(ARB_TYPE_ROUND_ROBIN),
    .ARB_BLOCK(1),
    .ARB_BLOCK_ACK(1),
    .ARB_LSB_HIGH_PRIORITY(ARB_LSB_HIGH_PRIORITY)
)
arb_inst (
    .clk(clk),
    .rst(rst),
    .request(request),
    .acknowledge(acknowledge),
    .grant(grant),
    .grant_valid(),
    .grant_encoded(grant_encoded)
);

assign request = s_axis_tvalid | (s_axis_tvalid_reg & ~grant);
assign acknowledge = input_pop & s_axis_tvalid_reg &
    (LAST_ENABLE ? s_axis_tlast_reg : {S_COUNT{1'b1}});

generate
    genvar input_index;
    for (input_index = 0; input_index < S_COUNT; input_index = input_index + 1) begin : input_buffer
        assign s_axis_tlast_reg[input_index] =
            s_axis_payload_reg[input_index*S_PAYLOAD_WIDTH+DATA_WIDTH+KEEP_WIDTH];

        always @(posedge clk) begin
            if (s_axis_tvalid[input_index] && s_axis_tready[input_index]) begin
                s_axis_payload_reg[input_index*S_PAYLOAD_WIDTH +: S_PAYLOAD_WIDTH] <=
                    {s_axis_tuser[input_index*USER_WIDTH +: USER_WIDTH],
                     s_axis_tdest[input_index*DEST_WIDTH +: DEST_WIDTH],
                     s_axis_tid[input_index*S_ID_WIDTH +: S_ID_WIDTH],
                     s_axis_tlast[input_index],
                     s_axis_tkeep[input_index*KEEP_WIDTH +: KEEP_WIDTH],
                     s_axis_tdata[input_index*DATA_WIDTH +: DATA_WIDTH]};
            end
        end
    end
endgenerate

always @(posedge clk) begin
    if (rst) begin
        s_axis_tvalid_reg <= 0;
    end else begin
        s_axis_tvalid_reg <= s_axis_tvalid | (s_axis_tvalid_reg & ~input_pop);
    end
end

wire [KEEP_WIDTH-1:0] m_axis_tkeep_reg;
wire m_axis_tlast_reg;
wire [M_ID_WIDTH-1:0] m_axis_tid_reg;
wire [DEST_WIDTH-1:0] m_axis_tdest_reg;
wire [USER_WIDTH-1:0] m_axis_tuser_reg;

assign {m_axis_tuser_reg, m_axis_tdest_reg, m_axis_tid_reg,
        m_axis_tlast_reg, m_axis_tkeep_reg, m_axis_tdata} = m_axis_payload_reg;
assign m_axis_tkeep  = KEEP_ENABLE ? m_axis_tkeep_reg : {KEEP_WIDTH{1'b1}};
assign m_axis_tvalid = m_axis_tvalid_reg;
assign m_axis_tlast  = LAST_ENABLE ? m_axis_tlast_reg : 1'b1;
assign m_axis_tid    = ID_ENABLE   ? m_axis_tid_reg   : {M_ID_WIDTH{1'b0}};
assign m_axis_tdest  = DEST_ENABLE ? m_axis_tdest_reg : {DEST_WIDTH{1'b0}};
assign m_axis_tuser  = USER_ENABLE ? m_axis_tuser_reg : {USER_WIDTH{1'b0}};

wire output_available = m_axis_tready || !m_axis_tvalid_reg;
wire transfer_input = current_s_tvalid && !temp_m_axis_tvalid_reg;
wire store_axis_int_to_output = transfer_input && output_available;
wire store_axis_int_to_temp = transfer_input && !output_available;
wire store_axis_temp_to_output = temp_m_axis_tvalid_reg && m_axis_tready;

always @(posedge clk) begin
    if (rst) begin
        m_axis_tvalid_reg <= 1'b0;
        temp_m_axis_tvalid_reg <= 1'b0;
                                                                                            
        m_axis_payload_reg <= 0;
    end else begin
        m_axis_tvalid_reg <= (m_axis_tvalid_reg && !m_axis_tready) ||
            temp_m_axis_tvalid_reg || current_s_tvalid;
        temp_m_axis_tvalid_reg <= !m_axis_tready &&
            (temp_m_axis_tvalid_reg || (m_axis_tvalid_reg && current_s_tvalid));

        if (store_axis_int_to_output) begin
            m_axis_payload_reg <= m_axis_payload_int;
        end else if (store_axis_temp_to_output) begin
            m_axis_payload_reg <= temp_m_axis_payload_reg;
        end

        if (store_axis_int_to_temp) begin
            temp_m_axis_payload_reg <= m_axis_payload_int;
        end
    end
end

endmodule

`resetall
