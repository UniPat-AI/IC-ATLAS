                                                                        
                                                           
  
                                                                        
                                                                        
                                                                         
                                                                   
                                                                         
                                                                    
                                                                      
                                          
  
                                                                     
                                                                        
                                                                        
                                                                        
                                                                      
                                                                         
                                                                   
  
                                            
                                                                  
                                                                      
                                               
                                                                         
                                                                        
                                           
                                                                          
                                                    
                                                                        
                                                                         
                                                         
  
                 
                                                                           
                              
                                                                 
                                                                         
                              
  
                                                                     
                                                             
                                                                
                                                                
                                                                     
                                                                          
                                                                 
                                                                        
                          
  
                                                                        
                                                                        
                                                                       
                                                                       
                                                                         
                                                                        
                                         
  
                                                                         
                                                                  
                                                                    
  
                                                                       
                                                                       
                                                                  
                                                                       
                                                                      
                                                                
                                                                  
                                                     
  
                                                                         
                                                                         
             
                                                                        

`timescale 1ns/1ps

module smoke_tb;

                                                                       
                                                  
    localparam integer REQ_TIMEOUT_CYC  = 1024;
    localparam integer RESP_TIMEOUT_CYC = 131072;
    localparam integer RESET_CYCLES     = 5;
    localparam integer TRANSACTION_LIMIT = 16;
    localparam integer GLOBAL_TIMEOUT_CYC = TRANSACTION_LIMIT *
        (REQ_TIMEOUT_CYC + RESP_TIMEOUT_CYC + 16) + RESET_CYCLES + 64;

    reg         clk;
    reg         reset;
    reg  [31:0] req_msg;
    reg         req_val;
    wire        req_rdy;
    wire [15:0] resp_msg;
    reg         resp_rdy;
    wire        resp_val;

    integer total;
    integer errors;
    integer cyc;                                                 
    integer total_op_cycles;                                         
    integer op_count;
    integer t_start;

    always @(posedge clk) cyc <= cyc + 1;

    reg operation_inflight = 1'b0;
    integer busy_ready_errors = 0;
    always @(posedge clk) begin
        if (reset)
            operation_inflight <= 1'b0;
        else if (operation_inflight) begin
            if (req_rdy !== 1'b0) busy_ready_errors = busy_ready_errors + 1;
            if (resp_val === 1'b1 && resp_rdy === 1'b1)
                operation_inflight <= 1'b0;
        end else if (req_val === 1'b1 && req_rdy === 1'b1)
            operation_inflight <= 1'b1;
    end

    gcd dut (
        .clk      (clk),
        .req_msg  (req_msg),
        .req_rdy  (req_rdy),
        .req_val  (req_val),
        .reset    (reset),
        .resp_msg (resp_msg),
        .resp_rdy (resp_rdy),
        .resp_val (resp_val)
    );

    initial clk = 1'b0;
    always #5 clk = ~clk;                                                

                                                                        
                                                                     
                                                                        
    task accept_response;
        begin
            @(negedge clk);
            resp_rdy = 1'b1;
            @(posedge clk);                                          
            @(negedge clk);
            resp_rdy = 1'b0;
        end
    endtask

                                                                        
                                                                   
                                                       
                                                                        
    task check_one (input [15:0] aa, input [15:0] bb,
                    input [15:0] expect_v, input [255:0] label);
        integer guard;
        reg [15:0] got;
        begin
            @(negedge clk);
            req_msg = {aa, bb};
            req_val = 1'b1;

            guard = 0;
            @(posedge clk);
            while (req_rdy !== 1'b1 && guard < REQ_TIMEOUT_CYC) begin
                @(posedge clk);
                guard = guard + 1;
            end
            total = total + 1;
            if (guard >= REQ_TIMEOUT_CYC) begin
                $display("TIMEOUT %0s: req_rdy never asserted (a=%0d b=%0d)",
                         label, aa, bb);
                errors = errors + 1;
                @(negedge clk);
                req_val = 1'b0;
                req_msg = 32'h0;
            end else begin
                t_start = cyc;                                               
                @(negedge clk);
                req_val = 1'b0;
                req_msg = 32'h0;

                guard = 0;
                @(posedge clk);
                while (resp_val !== 1'b1 && guard < RESP_TIMEOUT_CYC) begin
                    @(posedge clk);
                    guard = guard + 1;
                end
                if (guard >= RESP_TIMEOUT_CYC) begin
                    $display("TIMEOUT %0s: resp_val never asserted (a=%0d b=%0d)",
                             label, aa, bb);
                    errors = errors + 1;
                end else begin
                    total_op_cycles = total_op_cycles + (cyc - t_start);
                    op_count = op_count + 1;
                    #1;                                                       
                    got = resp_msg;
                    if (got !== expect_v) begin
                        $display("MISMATCH %0s @t=%0t: a=%0d b=%0d got=%0d expect=%0d",
                                 label, $time, aa, bb, got, expect_v);
                        errors = errors + 1;
                    end
                    accept_response;
                end
            end
        end
    endtask

                                                                        
                                                                        
                                                                  
                                                                      
                                                                        
    task check_one_hold (input [15:0] aa, input [15:0] bb,
                         input [15:0] expect_v, input integer hold,
                         input [255:0] label);
        integer guard;
        integer k;
        reg [15:0] first_seen;
        reg        held;
        begin
            @(negedge clk);
            req_msg = {aa, bb};
            req_val = 1'b1;

            guard = 0;
            @(posedge clk);
            while (req_rdy !== 1'b1 && guard < REQ_TIMEOUT_CYC) begin
                @(posedge clk);
                guard = guard + 1;
            end
            total = total + 2;
            if (guard >= REQ_TIMEOUT_CYC) begin
                $display("TIMEOUT %0s: req_rdy never asserted (a=%0d b=%0d)",
                         label, aa, bb);
                errors = errors + 2;
                @(negedge clk);
                req_val = 1'b0;
                req_msg = 32'h0;
            end else begin
                t_start = cyc;
                @(negedge clk);
                req_val = 1'b0;
                req_msg = 32'h0;

                guard = 0;
                @(posedge clk);
                while (resp_val !== 1'b1 && guard < RESP_TIMEOUT_CYC) begin
                    @(posedge clk);
                    guard = guard + 1;
                end
                if (guard >= RESP_TIMEOUT_CYC) begin
                    $display("TIMEOUT %0s: resp_val never asserted (a=%0d b=%0d)",
                             label, aa, bb);
                    errors = errors + 2;
                end else begin
                    total_op_cycles = total_op_cycles + (cyc - t_start);
                    op_count = op_count + 1;
                    #1;
                    first_seen = resp_msg;
                    if (first_seen !== expect_v) begin
                        $display("MISMATCH %0s @t=%0t: a=%0d b=%0d got=%0d expect=%0d",
                                 label, $time, aa, bb, first_seen, expect_v);
                        errors = errors + 1;
                    end
                    held = 1'b1;
                    for (k = 0; k < hold; k = k + 1) begin
                        @(posedge clk);
                        #1;
                        if (resp_val !== 1'b1 || resp_msg !== first_seen)
                            held = 1'b0;
                    end
                    if (!held) begin
                        $display("HOLD FAIL %0s: resp_val/resp_msg did not hold for %0d edges with resp_rdy low (a=%0d b=%0d)",
                                 label, hold, aa, bb);
                        errors = errors + 1;
                    end
                    accept_response;
                end
            end
        end
    endtask

    initial begin
        total           = 0;
        errors          = 0;
        cyc             = 0;
        total_op_cycles = 0;
        op_count        = 0;
        req_msg         = 32'h0;
        req_val         = 1'b0;
        resp_rdy        = 1'b0;                                          
        reset           = 1'b1;

                                                                       
        repeat (RESET_CYCLES) @(posedge clk);
        @(negedge clk);
        reset = 1'b0;
        repeat (2) @(posedge clk);
        #1;

                                                          
        total = total + 1;
        if (resp_val !== 1'b0) begin
            $display("MISMATCH reset_quiet_resp_val: resp_val=%b expect 0", resp_val);
            errors = errors + 1;
        end
        total = total + 1;
        if (req_rdy !== 1'b1) begin
            $display("MISMATCH reset_quiet_req_rdy: req_rdy=%b expect 1", req_rdy);
            errors = errors + 1;
        end

                                                                          
        check_one(16'd1071,  16'd462,   16'd21,    "pub_1071_462");
        check_one(16'd462,   16'd1071,  16'd21,    "pub_462_1071");
        check_one(16'd48,    16'd18,    16'd6,     "pub_48_18");
        check_one(16'd252,   16'd105,   16'd21,    "pub_252_105");
        check_one(16'd1769,  16'd551,   16'd29,    "pub_1769_551");
        check_one(16'd13,    16'd17,    16'd1,     "pub_13_17");
        check_one(16'd12,    16'd8,     16'd4,     "pub_12_8");
        check_one(16'd0,     16'd0,     16'd0,     "pub_0_0");
        check_one(16'd7,     16'd0,     16'd7,     "pub_7_0");
        check_one(16'd0,     16'd9,     16'd9,     "pub_0_9");
        check_one(16'd1,     16'd1,     16'd1,     "pub_1_1");
        check_one(16'd1,     16'd4096,  16'd1,     "pub_1_4096");
        check_one(16'd65535, 16'd65535, 16'd65535, "pub_max_max");
        check_one(16'd65535, 16'd21845, 16'd21845, "pub_65535_21845");

                                                                         
        check_one_hold(16'd48,   16'd18,  16'd6,  3, "bp_48_18");
        check_one_hold(16'd252,  16'd105, 16'd21, 6, "bp_252_105");

        total = total + 1;
        if (busy_ready_errors != 0) begin
            errors = errors + 1;
            $display("FAIL req_rdy asserted while an operation was in flight");
        end

        $display("IC_ATLAS_METRIC=pass_count=%0d", total - errors);
        $display("IC_ATLAS_METRIC=total_count=%0d", total);
        $display("IC_ATLAS_METRIC=errors=%0d", errors);
        $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
        $display("IC_ATLAS_METRIC=op_count=%0d", op_count);
        if (errors == 0)
            $display("smoke_tb: all %0d public checks passed (this is not the scoring suite)", total);
        else
            $display("smoke_tb: %0d of %0d public checks FAILED",
                     errors, total);
        $finish;
    end

                      
    initial begin
        #(10 * GLOBAL_TIMEOUT_CYC);
        $display("smoke_tb: GLOBAL TIMEOUT, suite did not complete");
        $display("IC_ATLAS_METRIC=pass_count=%0d", total - errors);
        $display("IC_ATLAS_METRIC=total_count=%0d", total + 1);
        $display("IC_ATLAS_METRIC=errors=%0d", errors + 1);
        $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
        $display("IC_ATLAS_METRIC=op_count=%0d", op_count);
        $finish;
    end

endmodule
