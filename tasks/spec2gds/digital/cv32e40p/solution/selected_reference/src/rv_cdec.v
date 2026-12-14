                                                                             
                                                   
module rv_cdec (
  input  wire [15:0] c,
  output reg  [31:0] o,
  output reg         ill
);
  wire [4:0] rd   = c[11:7];
  wire [4:0] rs2  = c[6:2];
  wire [4:0] rdp  = {2'b01, c[4:2]};
  wire [4:0] rs1p = {2'b01, c[9:7]};
  wire [11:0] imm6 = {{6{c[12]}}, c[12], c[6:2]};
  wire [20:0] jimm = {{10{c[12]}}, c[8], c[10:9], c[6], c[7], c[2], c[11], c[5:3], 1'b0};
  wire [12:0] bimm = {{5{c[12]}}, c[6:5], c[2], c[11:10], c[4:3], 1'b0};
  wire [31:0] jal_e = {jimm[20], jimm[10:1], jimm[11], jimm[19:12], 12'd0};
  localparam OPIMM = 7'b0010011, OP = 7'b0110011, LOAD = 7'b0000011, STORE = 7'b0100011;

  always @(*) begin
    o   = 32'h0;
    ill = 1'b0;
    case (c[1:0])
      2'b00: case (c[15:13])
        3'b000: begin              
          o   = {2'b00, c[10:7], c[12:11], c[5], c[6], 2'b00, 5'd2, 3'b000, rdp, OPIMM};
          ill = (c[12:5] == 8'd0);
        end
        3'b010: o = {5'd0, c[5], c[12:10], c[6], 2'b00, rs1p, 3'b010, rdp, LOAD};               
        3'b110: o = {5'd0, c[5], c[12], rdp, rs1p, 3'b010, c[11:10], c[6], 2'b00, STORE};        
        default: ill = 1'b1;
      endcase
      2'b01: case (c[15:13])
        3'b000: o = {imm6, rd, 3'b000, rd, OPIMM};                                         
        3'b001: o = jal_e | {20'd0, 5'd1, 7'b1101111};                            
        3'b010: o = {imm6, 5'd0, 3'b000, rd, OPIMM};                             
        3'b011: begin
          if (rd == 5'd2) begin                                                        
            o   = {{3{c[12]}}, c[4:3], c[5], c[2], c[6], 4'd0, 5'd2, 3'b000, 5'd2, OPIMM};
            ill = ({c[12], c[6:2]} == 6'd0);
          end else begin                                                          
            o   = {{15{c[12]}}, c[6:2], rd, 7'b0110111};
            ill = ({c[12], c[6:2]} == 6'd0);
          end
        end
        3'b100: case (c[11:10])
          2'b00: begin o = {7'b0000000, c[6:2], rs1p, 3'b101, rs1p, OPIMM}; ill = c[12]; end          
          2'b01: begin o = {7'b0100000, c[6:2], rs1p, 3'b101, rs1p, OPIMM}; ill = c[12]; end          
          2'b10: o = {imm6, rs1p, 3'b111, rs1p, OPIMM};                                            
          default: begin
            ill = c[12];
            case (c[6:5])
              2'b00: o = {7'b0100000, rdp, rs1p, 3'b000, rs1p, OP};         
              2'b01: o = {7'b0000000, rdp, rs1p, 3'b100, rs1p, OP};         
              2'b10: o = {7'b0000000, rdp, rs1p, 3'b110, rs1p, OP};        
              default: o = {7'b0000000, rdp, rs1p, 3'b111, rs1p, OP};         
            endcase
          end
        endcase
        3'b101: o = jal_e | {20'd0, 5'd0, 7'b1101111};                          
        3'b110: o = {bimm[12], bimm[10:5], 5'd0, rs1p, 3'b000, bimm[4:1], bimm[11], 7'b1100011};          
        default: o = {bimm[12], bimm[10:5], 5'd0, rs1p, 3'b001, bimm[4:1], bimm[11], 7'b1100011};          
      endcase
      2'b10: case (c[15:13])
        3'b000: begin o = {7'b0000000, c[6:2], rd, 3'b001, rd, OPIMM}; ill = c[12]; end           
        3'b010: begin                                                                                
          o   = {4'd0, c[3:2], c[12], c[6:4], 2'b00, 5'd2, 3'b010, rd, LOAD};
          ill = (rd == 5'd0);
        end
        3'b100: begin
          if (!c[12]) begin
            if (rs2 == 5'd0) begin o = {12'd0, rd, 3'b000, 5'd0, 7'b1100111}; ill = (rd == 5'd0); end        
            else o = {7'd0, rs2, 5'd0, 3'b000, rd, OP};                                                      
          end else begin
            if (rs2 == 5'd0) begin
              if (rd == 5'd0) o = 32'h00100073;                                              
              else            o = {12'd0, rd, 3'b000, 5'd1, 7'b1100111};                   
            end else o = {7'd0, rs2, rd, 3'b000, rd, OP};                                 
          end
        end
        3'b110: o = {4'd0, c[8:7], c[12], rs2, 5'd2, 3'b010, c[11:9], 2'b00, STORE};          
        default: ill = 1'b1;
      endcase
      default: ill = 1'b1;
    endcase
  end
endmodule
