/*
 * Copyright 2010, Aleksander Osman, alfik@poczta.fm. All rights reserved.
 *
 * Redistribution and use in source and binary forms, with or without modification, are
 * permitted provided that the following conditions are met:
 *
 *  1. Redistributions of source code must retain the above copyright notice, this list of
 *     conditions and the following disclaimer.
 *
 *  2. Redistributions in binary form must reproduce the above copyright notice, this list
 *     of conditions and the following disclaimer in the documentation and/or other materials
 *     provided with the distribution.
 *
 * THIS SOFTWARE IS PROVIDED BY THE AUTHOR ``AS IS'' AND ANY EXPRESS OR IMPLIED
 * WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND
 * FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE AUTHOR OR
 * CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
 * CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
 * SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON
 * ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
 * NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF
 * ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
 */
/* Derived from the reference OCS audio RTL; interface and rule ordering preserved. */
/*! \file
 * \brief OCS audio implementation with WISHBONE master and slave interface.
 */

/*! \brief \copybrief ocs_audio.v

List of audio registers:
\verbatim
Implemented:
    AUD0LCH   +  0A0  W   A( E )  Audio channel 0 location (high 3 bits, 5 if ECS)
    AUD0LCL   +  0A2  W   A       Audio channel 0 location (low 15 bits) (horiz. position)
    AUD0LEN      0A4  W   P       Audio channel 0 length
    AUD0PER      0A6  W   P( E )  Audio channel 0 period
    AUD0VOL      0A8  W   P       Audio channel 0 volume
    AUD0DAT   &  0AA  W   P       Audio channel 0 data
    
    AUD1LCH   +  0B0  W   A       Audio channel 1 location (high 3 bits)
    AUD1LCL   +  0B2  W   A       Audio channel 1 location (low 15 bits)
    AUD1LEN      0B4  W   P       Audio channel 1 length
    AUD1PER      0B6  W   P       Audio channel 1 period
    AUD1VOL      0B8  W   P       Audio channel 1 volume
    AUD1DAT   &  0BA  W   P       Audio channel 1 data
    
    AUD2LCH   +  0C0  W   A       Audio channel 2 location (high 3 bits)
    AUD2LCL   +  0C2  W   A       Audio channel 2 location (low 15 bits)
    AUD2LEN      0C4  W   P       Audio channel 2 length
    AUD2PER      0C6  W   P       Audio channel 2 period
    AUD2VOL      0C8  W   P       Audio channel 2 volume
    AUD2DAT   &  0CA  W   P       Audio channel 2 data
    
    AUD3LCH   +  0D0  W   A       Audio channel 3 location (high 3 bits)
    AUD3LCL   +  0D2  W   A       Audio channel 3 location (low 15 bits)
    AUD3LEN      0D4  W   P       Audio channel 3 length
    AUD3PER      0D6  W   P       Audio channel 3 period
    AUD3VOL      0D8  W   P       Audio channel 3 volume
    AUD3DAT   &  0DA  W   P       Audio channel 3 data
\endverbatim
*/
module ocs_audio(
                             
          
    input           CLK_I,
    input           reset_n,
          
    
                             
          
    output reg      CYC_O,
    output reg      STB_O,
    output          WE_O,
    output [31:2]   ADR_O,
    output [3:0]    SEL_O,
    input [31:0]    master_DAT_I,
    input           ACK_I,
          
    
                            
          
    input           CYC_I,
    input           STB_I,
    input           WE_I,
    input [8:2]     ADR_I,
    input [3:0]     SEL_I,
    input [31:0]    slave_DAT_I,
    output reg      ACK_O,
          
    
                                
          
    input           pulse_color,
    input           line_start,
    
    input [10:0]    dma_con,
    input [14:0]    adk_con,
    
    output [3:0]    audio_irq,
          
    
                                 
          
    output [5:0] volume0,
    output [5:0] volume1,
    output [5:0] volume2,
    output [5:0] volume3,
    output [7:0] sample0,
    output [7:0] sample1,
    output [7:0] sample2,
    output [7:0] sample3
          
);

assign WE_O = 1'b0;
assign SEL_O = 4'b1111;

wire [3:0] dma_reqs;
wire [3:0] dma_grant;
wire [31:0] dma_address [0:3];
wire [31:1] selected_address;
wire [15:0] fetched_word;
wire [3:0] external_write;
wire [5:0] channel_volume [0:3];
wire [5:0] output_volume [0:3];
wire [7:0] channel_sample [0:3];
wire [15:0] channel_data [0:3];
wire [1:0] channel_update [0:3];
wire [3:0] is_modulator;
wire slave_write = CYC_I && STB_I && WE_I && (ADR_I[3:2] != 2'b11);
wire [5:0] clamped_volume = {6{slave_DAT_I[22]}} | slave_DAT_I[21:16];

                                                                      
assign dma_grant[0] = dma_reqs[0];
assign dma_grant[1] = !dma_reqs[0] && dma_reqs[1];
assign dma_grant[2] = !(|dma_reqs[1:0]) && dma_reqs[2];
assign dma_grant[3] = !(|dma_reqs[2:0]);
assign selected_address =
    ({31{dma_grant[0]}} & dma_address[0][31:1]) |
    ({31{dma_grant[1]}} & dma_address[1][31:1]) |
    ({31{dma_grant[2]}} & dma_address[2][31:1]) |
    ({31{dma_grant[3]}} & dma_address[3][31:1]);
assign ADR_O = selected_address[31:2];

                                                                               
assign fetched_word = selected_address[1] ? master_DAT_I[15:0] :
                                          master_DAT_I[31:16];

assign volume0 = output_volume[0];
assign volume1 = output_volume[1];
assign volume2 = output_volume[2];
assign volume3 = output_volume[3];
assign sample0 = channel_sample[0];
assign sample1 = channel_sample[1];
assign sample2 = channel_sample[2];
assign sample3 = channel_sample[3];

genvar c;
generate
    for(c = 0; c < 4; c = c + 1) begin: channels
        localparam [4:0] REGISTER_PAGE = 5'h0a + c;
        wire mod_period;
        wire mod_volume;
        wire [15:0] mod_data;

        assign external_write[c] = slave_write && (ADR_I[8:4] == REGISTER_PAGE);
        assign is_modulator[c] = adk_con[c] | adk_con[c+4];
        assign output_volume[c] = is_modulator[c] ? 6'd0 : channel_volume[c];

        if(c == 0) begin: no_predecessor
            assign mod_period = 1'b0;
            assign mod_volume = 1'b0;
            assign mod_data = 16'd0;
        end
        else begin: predecessor
            assign mod_period = channel_update[c-1][1] && adk_con[c+3] &&
                (!adk_con[c-1] || channel_update[c-1][0]);
            assign mod_volume = channel_update[c-1][1] && adk_con[c-1] &&
                (!adk_con[c+3] || !channel_update[c-1][0]);
            assign mod_data = channel_data[c-1];
        end

        sound_channel channel(
            .CLK_I(CLK_I),
            .reset_n(reset_n),
            .pulse_color(pulse_color),
            .line_start(line_start),
            .dma_ena(dma_con[9] && dma_con[c]),
            .dma_req(dma_reqs[c]),
            .dma_address(dma_address[c]),
            .dma_done(dma_grant[c] && ACK_I),
            .dma_data(fetched_word),
            .write_ena(external_write[c]),
            .write_address(ADR_I[3:2]),
            .write_data(slave_DAT_I),
            .write_sel(SEL_I),
            .write_volume(clamped_volume),
            .mod_period(mod_period),
            .mod_volume(mod_volume),
            .mod_data(mod_data),
            .irq(audio_irq[c]),
            .volume(channel_volume[c]),
            .sample(channel_sample[c]),
            .is_modulator_channel(is_modulator[c]),
            .data(channel_data[c]),
            .data_update(channel_update[c])
        );
    end
endgenerate

always @(posedge CLK_I or negedge reset_n) begin
    if(!reset_n) begin
        CYC_O <= 1'b0;
        STB_O <= 1'b0;
        ACK_O <= 1'b0;
    end
    else begin
        if(ACK_O)
            ACK_O <= 1'b0;
        else if((|external_write) || (CYC_I && STB_I && !WE_I))
            ACK_O <= 1'b1;

        if(!CYC_O && !STB_O && (|dma_reqs)) begin
            CYC_O <= 1'b1;
            STB_O <= 1'b1;
        end
        else if(CYC_O && STB_O && ACK_I) begin
            CYC_O <= 1'b0;
            STB_O <= 1'b0;
        end
    end
end

endmodule

module sound_channel(
    input               CLK_I,
    input               reset_n,
    input               pulse_color,
    input               line_start,
    input               dma_ena,
    output reg          dma_req,
    output reg [31:0]    dma_address,
    input               dma_done,
    input [15:0]        dma_data,
    input               write_ena,
    input [1:0]         write_address,
    input [31:0]        write_data,
    input [3:0]         write_sel,
    input [5:0]         write_volume,
    input               mod_period,
    input               mod_volume,
    input [15:0]        mod_data,
    output reg          irq,
    output reg [5:0]     volume,
    output reg [7:0]     sample,
    input               is_modulator_channel,
    output reg [15:0]    data,
    output reg [1:0]     data_update
);

reg [31:0] location;
reg [15:0] length;
reg [16:0] length_left;
reg [15:0] period;
reg [15:0] period_left;
reg even_word;
reg [15:0] data2;
reg [1:0] avail;
reg [1:0] state;

localparam [1:0]
    S_IDLE   = 2'd0,
    S_DIRECT = 2'd1,
    S_DMA    = 2'd2;

                                                                        
function [15:0] decrement16;
    input [15:0] value;
    begin
        decrement16[3:0] = value[3:0] - 4'd1;
        decrement16[7:4] = value[7:4] - {3'd0, ~|value[3:0]};
        decrement16[11:8] = value[11:8] - {3'd0, ~|value[7:0]};
        decrement16[15:12] = value[15:12] - {3'd0, ~|value[11:0]};
    end
endfunction

function [31:0] address_plus_two;
    input [31:0] value;
    begin
        address_plus_two[0] = value[0];
        address_plus_two[5:1] = value[5:1] + 5'd1;
        address_plus_two[10:6] = value[10:6] + {4'd0, &value[5:1]};
        address_plus_two[15:11] = value[15:11] + {4'd0, &value[10:1]};
        address_plus_two[20:16] = value[20:16] + {4'd0, &value[15:1]};
        address_plus_two[25:21] = value[25:21] + {4'd0, &value[20:1]};
        address_plus_two[31:26] = value[31:26] + {5'd0, &value[25:1]};
    end
endfunction

always @(posedge CLK_I or negedge reset_n) begin
    if(!reset_n) begin
        dma_req <= 1'b0;
        dma_address <= 32'd0;
        irq <= 1'b0;
        volume <= 6'd0;
        sample <= 8'd0;
        data <= 16'd0;
        data_update <= 2'b00;
        location <= 32'd0;
        length <= 16'd0;
        length_left <= 17'd0;
        period <= 16'd0;
        period_left <= 16'd0;
        even_word <= 1'b0;
        data2 <= 16'd0;
        avail <= 2'd0;
        state <= S_IDLE;
    end
    else begin
                                                               
        irq <= 1'b0;
        data_update <= 2'b00;

                                                                            
        if(state == S_IDLE && !dma_ena && write_ena &&
           write_address == 2'd2 && (|write_sel[1:0])) begin
            state <= S_DIRECT;
            length_left <= 17'd2;
            period_left <= period;
            even_word <= 1'b0;
            avail <= 2'd0;
        end
        else if((state == S_DIRECT && dma_ena) || (state == S_DMA && !dma_ena)) begin
            state <= S_IDLE;
        end
        else if(state == S_IDLE && dma_ena && line_start && (|length)) begin
            state <= S_DMA;
            dma_address <= location;
            length_left <= {length, 1'b0};
            period_left <= period;
            irq <= 1'b1;
            even_word <= 1'b0;
            avail <= 2'd0;
            dma_req <= 1'b1;
        end
        else if(state == S_DMA && line_start && avail < 2'd2) begin
            dma_req <= 1'b1;
        end
        else if(state == S_DMA && dma_done) begin
            dma_req <= 1'b0;
            avail <= avail + 2'd1;
            dma_address <= address_plus_two(dma_address);
        end

                                                                              
        if((state == S_DIRECT || state == S_DMA) && pulse_color) begin
            if(|period_left[15:1]) begin
                period_left <= decrement16(period_left);
            end
            else begin
                period_left <= period;
                if(!is_modulator_channel) data_update <= 2'b01;
                else if(!even_word)       data_update <= 2'b10;
                else                      data_update <= 2'b11;

                if(is_modulator_channel) even_word <= !even_word;
                sample <= length_left[0] ? data[7:0] : data[15:8];

                if((|avail) && (is_modulator_channel || length_left[0])) begin
                    if(avail == 2'd2) data <= data2;
                    avail <= avail - 2'd1;
                end

                if((~|length_left[16:2]) &&
                   (!length_left[1] || (is_modulator_channel && !length_left[0]))) begin
                    length_left <= 17'd0;
                    state <= S_IDLE;
                    if(state == S_DIRECT) irq <= 1'b1;
                end
                else begin
                                                                               
                                                                               
                    if(is_modulator_channel || !length_left[0])
                        length_left[16:1] <= decrement16(length_left[16:1]);
                    if(!is_modulator_channel)
                        length_left[0] <= !length_left[0];
                end
            end
        end

                                                                              
                                                                               
        if(write_ena) begin
            if(write_address == 2'd0 && write_sel[0]) location[7:0] <= write_data[7:0];
            if(write_address == 2'd0 && write_sel[1]) location[15:8] <= write_data[15:8];
            if(write_address == 2'd0 && write_sel[2]) location[23:16] <= write_data[23:16];
            if(write_address == 2'd0 && write_sel[3]) location[31:24] <= write_data[31:24];
            if(write_address == 2'd1 && write_sel[0]) period[7:0] <= write_data[7:0];
            if(write_address == 2'd1 && write_sel[1]) period[15:8] <= write_data[15:8];
            if(write_address == 2'd1 && write_sel[2]) length[7:0] <= write_data[23:16];
            if(write_address == 2'd1 && write_sel[3]) length[15:8] <= write_data[31:24];
            if(write_address == 2'd2 && write_sel[0]) data[7:0] <= write_data[7:0];
            if(write_address == 2'd2 && write_sel[1]) data[15:8] <= write_data[15:8];
            if(write_address == 2'd2 && write_sel[2]) volume <= write_volume;
        end
        else if(mod_period) begin
            period <= mod_data;
        end
        else if(mod_volume) begin
                                                                                
            volume <= 6'd0;
        end
        else if(dma_done) begin
            if(avail == 2'd0) data <= dma_data;
            else             data2 <= dma_data;
        end
    end
end

endmodule



