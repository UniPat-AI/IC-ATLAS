/*
	Copyright 2024 Efabless Corp.

	Author: Efabless Corp. (ip_admin@efabless.com)

	Licensed under the Apache License, Version 2.0 (the "License");
	you may not use this file except in compliance with the License.
	You may obtain a copy of the License at

	    http://www.apache.org/licenses/LICENSE-2.0

	Unless required by applicable law or agreed to in writing, software
	distributed under the License is distributed on an "AS IS" BASIS,
	WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
	See the License for the specific language governing permissions and
	limitations under the License.

*/
`timescale          1ns/1ps
`default_nettype    none
  
                                                                                  
                                                                                  
                                                                              

                                                                                   
                                                                           
                                

  
module FLASH_READER_QSPI #(parameter LINE_SIZE   = 16)(
    input   wire                        clk,
    input   wire                        rst_n,
    input   wire [23:0]                 addr,
    input   wire                        rd,
    output  wire                        done,
    output  wire [(LINE_SIZE*8)-1: 0]   line,      

    output  reg                         sck,
    output  reg                         ce_n,
    input   wire [3:0]                  din,
    output  wire [3:0]                  dout,
    output  wire                        douten
);
    localparam LINE_BYTES = LINE_SIZE;
    localparam COUNTER_WIDTH = $clog2(20 + LINE_BYTES * 2);
    localparam [COUNTER_WIDTH-1:0] LAST_COUNT = 19 + LINE_BYTES * 2;

    localparam  IDLE =  1'b0, 
                READ =  1'b1;

    reg         state, nstate;
    reg [COUNTER_WIDTH-1:0] counter;

    reg         first;

    always @*
        case (state)
                                                                            
            IDLE:   if(rd && !done)
                        nstate = READ; 
                    else 
                        nstate = IDLE;
            READ:   if(done) 
                        nstate = IDLE; 
                    else 
                        nstate = READ;
        endcase 

    always @ (posedge clk or negedge rst_n)
        if(!rst_n) first <= 1'b1;
        else if(first & done) first <= 0;

    
    always @ (posedge clk or negedge rst_n)
        if(!rst_n) state <= IDLE;
        else state <= nstate;

    always @ (posedge clk or negedge rst_n)
        if(!rst_n) sck <= 1'b0;
        else if(~ce_n) sck <= sck ^ 1'b1;
        else if(state == IDLE) sck <= 1'b0;

    always @ (posedge clk or negedge rst_n)
        if(!rst_n) ce_n <= 1'b1;
        else if(state == READ) ce_n <= 1'b0;
        else ce_n <= 1'b1;

    always @ (posedge clk or negedge rst_n)
        if(!rst_n) counter <= {COUNTER_WIDTH{1'b0}};
        else if(sck & ~done) counter <= counter + 1'b1;
        else if(state == IDLE) 
            if(first) counter <= {COUNTER_WIDTH{1'b0}};
            else counter <= 8;

                                                                           
    reg [3:0] dout_mux;
    always @* begin
        case (counter)
            0, 1, 2, 4, 6, 7: dout_mux = 4'h1;                   
            8:       dout_mux = addr[23:20];
            9:       dout_mux = addr[19:16];
            10:      dout_mux = addr[15:12];
            11:      dout_mux = addr[11:8];
            12:      dout_mux = addr[7:4];
            13:      dout_mux = addr[3:0];
            14:      dout_mux = 4'hA;
            15:      dout_mux = 4'h5;
            default: dout_mux = 4'h0;
        endcase
    end
    assign dout = dout_mux;
        
    assign douten   = (counter < 20);

    assign done     = (counter == LAST_COUNT);


    generate
        genvar i; 
        for(i=0; i<LINE_BYTES; i=i+1) begin : capture_byte
            localparam [COUNTER_WIDTH-2:0] BYTE_COUNT = 10 + i;
            reg [7:0] byte_data;
            wire byte_selected = (counter[COUNTER_WIDTH-1:1] == BYTE_COUNT);

                                                                            
                                                            
            always @(posedge clk) begin
                if(sck && byte_selected && !counter[0])
                    byte_data[7:4] <= din;
                if(sck && byte_selected && counter[0])
                    byte_data[3:0] <= din;
            end
            assign line[i*8+7: i*8] = byte_data;
        end
    endgenerate

endmodule

  
                                                                                 
                                                                               
                                                   
  
module FLASH_RESET #(parameter RESET_CYCLES=1023) (
    input   wire            clk,
    input   wire            rst_n,
    input   wire            start,
    output  wire            done,

    output  wire            sck,
    output  wire            ce_n,
    input   wire [3:0]      din,
    output  wire [3:0]      dout,
    output  wire            douten
);

    localparam COUNTER_WIDTH = (RESET_CYCLES < 32) ? 5 :
                               $clog2(RESET_CYCLES + 1);
    reg [COUNTER_WIDTH-1:0] counter;
    reg         ck;

    reg         idle;

    always @(posedge clk or negedge rst_n)
        if(!rst_n)  
            idle <= 1'b1;
        else if(start)   
            idle <= 1'b0;
    

    always @(posedge clk or negedge rst_n)
        if(!rst_n)
            ck <= 1'b0;
        else
            if(counter < RESET_CYCLES)
                ck <= ~ck;

    wire advance = !idle && (counter < RESET_CYCLES) && ck;
    generate
        if(COUNTER_WIDTH > 5) begin : split_counter
            reg carry;
                                                                          
                                                                              
            always @(posedge clk or negedge rst_n)
                if(!rst_n) carry <= 1'b0;
                else carry <= &counter[4:0];

            always @(posedge clk or negedge rst_n)
                if(!rst_n) counter <= {COUNTER_WIDTH{1'b0}};
                else if(advance) begin
                    counter[4:0] <= counter[4:0] + 1'b1;
                    counter[COUNTER_WIDTH-1:5] <=
                        counter[COUNTER_WIDTH-1:5] + carry;
                end
        end else begin : short_counter
            always @(posedge clk or negedge rst_n)
                if(!rst_n) counter <= {COUNTER_WIDTH{1'b0}};
                else if(advance) counter <= counter + 1'b1;
        end
    endgenerate

    wire send_66 = (counter > 0 && counter < 9);
    wire send_99 = (counter > 11 && counter < 20);
    reg ce_n_reg;
    reg d_o_reg;
    always @(posedge clk or negedge rst_n)
        if(!rst_n)begin
            ce_n_reg <= 1'b1;
            d_o_reg <= 1'b0;
        end
        else begin
            if (ck == 1'b1) begin
                ce_n_reg <= !(send_66 || send_99);
                                                                               
                d_o_reg <= (send_66 && counter[1]) ||
                           (send_99 && !(counter[1] ^ counter[0]));
            end
        end
            
    assign ce_n = ce_n_reg;
    wire d_o = d_o_reg;
    assign  dout    =   {3'b0, d_o};
                    
    assign  done    =   (counter == RESET_CYCLES);

    assign  douten  =   1'b1;

    assign  sck     =   ck & ~ce_n;

endmodule
            

  
                                 
  
module EF_QSPI_XIP_CTRL #( parameter    NUM_LINES   = 16, 
                                        LINE_SIZE   = 16,
                                        RESET_CYCLES= 1023 ) 
(
    input   wire                        clk,
    input   wire                        rst_n,
    input   wire [23:0]                 addr,
    input   wire                        rd,
    output  wire                        done,
    output  wire [(LINE_SIZE*8)-1: 0]   line,      

    output  wire                        sck,
    output  wire                        ce_n,
    input   wire [3:0]                  din,
    output  wire [3:0]                  dout,
    output  wire                        douten
);

    reg         first;
    reg         d_first;


    reg         rd_rd_;
    wire        rd_done;
    wire        rst_done;

    wire        rd_sck;
    wire        rd_ce_n;
    wire [3:0]  rd_din;
    wire [3:0]  rd_dout;
    wire        rd_douten;

    wire        rst_sck;
    wire        rst_ce_n;
    wire [3:0]  rst_din;
    wire [3:0]  rst_dout;
    wire        rst_douten;

    assign      done    = rd_done;

    assign      sck     = first ? rst_sck       :   rd_sck;
    assign      ce_n    = first ? rst_ce_n      :   rd_ce_n;
    assign      dout    = first ? rst_dout      :   rd_dout;
    assign      douten  = first ? rst_douten    :   rd_douten;
    
    assign      rd_din  = din;

    always @ (posedge clk or negedge rst_n)
        if(!rst_n) 
            rd_rd_ <= 1'b0;
        else if(rst_done) 
            rd_rd_ <= 1'b1;
        else if(rd_rd_) 
            rd_rd_ <= 1'b0; 

    wire    rd_rd = d_first ? rd_rd_ : rd;

    always @ (posedge clk or negedge rst_n)
        if(!rst_n) 
            first <= 1'b1;
        else if(rst_done) 
            first <= 1'b0;

    always @ (posedge clk or negedge rst_n)
        if(!rst_n) 
            d_first <= 1'b1;
        else 
            d_first <= first;

    FLASH_READER_QSPI #(.LINE_SIZE(LINE_SIZE)) 
    READER (
        .clk(clk),
        .rst_n(rst_n),
        .addr(addr),
        .rd(rd_rd),
        .done(rd_done),
        .line(line),
        .sck(rd_sck), 
        .ce_n(rd_ce_n), 
        .din(rd_din), 
        .dout(rd_dout), 
        .douten(rd_douten)  
    );

    FLASH_RESET #(.RESET_CYCLES(RESET_CYCLES))
    RESET (
        .clk(clk),
        .rst_n(rst_n),
        .start(rd),
        .done(rst_done),
        .sck(rst_sck), 
        .ce_n(rst_ce_n), 
        .din(rst_din), 
        .dout(rst_dout), 
        .douten(rst_douten)  
    );

endmodule
