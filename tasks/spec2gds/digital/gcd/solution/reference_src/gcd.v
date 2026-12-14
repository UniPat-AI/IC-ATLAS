module gcd
(
  input  wire clk,
  input  wire [  31:0] req_msg,
  output wire req_rdy,
  input  wire req_val,
  input  wire reset,
  output wire [  15:0] resp_msg,
  input  wire resp_rdy,
  output wire resp_val
);

  reg [15:0] a;
  reg [15:0] b;
  reg calculating;
  reg result_valid;

  wire b_zero = ~|b;
  assign req_rdy = ~(calculating | result_valid);
  assign resp_val = result_valid;
                                                                          
  assign resp_msg = a;

                                                                       
                                                                   
                                                            
  wire [15:0] generate_borrow = ~a & b;
  wire [15:0] propagate_borrow = ~a | b;
  wire [3:0] group_generate;
  wire [3:0] group_propagate;
  wire [16:0] borrow;
  wire [15:0] difference = a ^ b ^ borrow[15:0];

  assign borrow[0] = 1'b0;
  assign borrow[4] = group_generate[0];
  assign borrow[8] = group_generate[1]
                  | (group_propagate[1] & group_generate[0]);
  assign borrow[12] = group_generate[2]
                   | (group_propagate[2] & group_generate[1])
                   | (group_propagate[2] & group_propagate[1]
                      & group_generate[0]);
  assign borrow[16] = group_generate[3]
                   | (group_propagate[3] & group_generate[2])
                   | (group_propagate[3] & group_propagate[2]
                      & group_generate[1])
                   | (group_propagate[3] & group_propagate[2]
                      & group_propagate[1] & group_generate[0]);

  genvar k;
  generate
    for (k = 0; k < 4; k = k + 1) begin : borrow_block
      wire [3:0] g = generate_borrow[4*k +: 4];
      wire [3:0] p = propagate_borrow[4*k +: 4];
      wire incoming = borrow[4*k];

      assign group_propagate[k] = &p;
      assign group_generate[k] = g[3]
                               | (p[3] & g[2])
                               | (p[3] & p[2] & g[1])
                               | (p[3] & p[2] & p[1] & g[0]);
      assign borrow[4*k+1] = g[0] | (p[0] & incoming);
      assign borrow[4*k+2] = g[1] | (p[1] & g[0])
                          | (p[1] & p[0] & incoming);
      assign borrow[4*k+3] = g[2] | (p[2] & g[1])
                          | (p[2] & p[1] & g[0])
                          | (p[2] & p[1] & p[0] & incoming);
    end
  endgenerate

  wire load = req_rdy & req_val;
  wire swap = calculating & borrow[16];
  wire subtract = calculating & ~borrow[16];
  wire hold_a = ~(load | calculating);
  wire hold_b = ~(load | swap);

                                                                        
                                                                              
  always @(posedge clk) begin
    a <= ({16{load}} & req_msg[31:16])
       | ({16{swap}} & b)
       | ({16{subtract}} & difference)
       | ({16{hold_a}} & a);
    b <= ({16{load}} & req_msg[15:0])
       | ({16{swap}} & a)
       | ({16{hold_b}} & b);
  end

                                                                            
                                                                            
  always @(posedge clk) begin
    if (reset) begin
      calculating <= 1'b0;
      result_valid <= 1'b0;
    end else begin
      calculating <= load | (calculating & ~b_zero);
      result_valid <= (calculating & b_zero)
                    | (result_valid & ~resp_rdy);
    end
  end

endmodule
