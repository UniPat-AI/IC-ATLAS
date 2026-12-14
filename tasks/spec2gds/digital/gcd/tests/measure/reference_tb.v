                                                                        
                                                                         
                                      
  
                                                                     
                                                                      
                                                                    
                                                                        
                                                                         
                                                                
                                                                       
  
                                                                        
                          
                                                                      
  
                                     
                                                             
                                                                
                                                                
                                                                     
                                                                          
  
                                                                         
                                                                       
                                                                       
                                                                       
                                                                    
                                                                        
                                         
  
                                                                       
                                                                       
                                                                      
                                                                   
                                                               
                                                                   
                                                                      
                                                                       
                                                                
  
                                                                         
                                                                         
             
                                                                        

`timescale 1ns/1ps

module reference_tb;

                                                                         
                                                     
    localparam integer REQ_TIMEOUT_CYC  = 1024;
    localparam integer RESP_TIMEOUT_CYC = 131072;
    localparam integer RESET_CYCLES     = 5;
    localparam integer N_RANDOM         = 64;
    localparam integer RANDOM_SEED      = 32'h0EDA_6CD1;
    localparam integer TRANSACTION_LIMIT = N_RANDOM + 44;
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
    integer i;
    integer seed;
    integer cyc;                                                 
    integer total_op_cycles;                                         
    integer op_count;
    integer t_start;
                                                
    integer grading_count = 0;
    integer grading_passed = 0;
    task grading_emit(input [8*40-1:0] group_id, input [8*64-1:0] member_id, input passed);
        begin
            grading_count = grading_count + 1;
            if (passed === 1'b1) grading_passed = grading_passed + 1;
            $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"%0s\",\"passed\":%0s}", group_id, member_id, (passed === 1'b1) ? "true" : "false");
        end
    endtask
                                              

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

                                                                        
                                                                         
                                                                        
                                                                         
                                                          
                                                                        
    function [15:0] golden_model (input [15:0] x, input [15:0] y);
        reg [15:0] a, b, t;
        begin
            a = x;
            b = y;
            while (b != 16'd0) begin
                t = a % b;
                a = b;
                b = t;
            end
            golden_model = a;
        end
    endfunction

                                                                        
                                                                     
                                                                        
    task accept_response;
        begin
            @(negedge clk);
            resp_rdy = 1'b1;
            @(posedge clk);                                          
            @(negedge clk);
            resp_rdy = 1'b0;
        end
    endtask

                                                                        
                                                            
                                                       
                                                                        
    task check_one (input [15:0] aa, input [15:0] bb, input [255:0] label);
        integer guard;
        reg [15:0] expect_v;
        reg [15:0] got;
                                                    
        integer grading_errors_before;
        reg [8*40-1:0] grading_group;
        reg [8*64-1:0] grading_member_id;
                                                  
        begin
                                                        
            grading_errors_before = errors;
            case (label)
                "z_0_0", "z_0_1", "z_1_0", "z_0_5", "z_5_0", "z_0_max", "z_max_0": grading_group="F02_zero_operands";
                "eq_1", "eq_2", "eq_7", "eq_max": grading_group="F03_equal_operands";
                "one_1_2", "one_2_1", "one_1_4096", "one_4096_1", "one_100_1": grading_group="F04_unit_operands";
                "cls_1071_462", "cls_462_1071", "cls_48_18", "cls_18_48", "cls_252_105", "cls_105_252", "cls_1769_551": grading_group="F05_worked_examples";
                "cop_13_17", "cop_17_13", "cop_255_254", "cop_12345_11111": grading_group="F06_coprime_pairs";
                "mul_12_8", "mul_8_12", "mul_9_6", "mul_60_48", "mul_270_192", "mul_100_75", "mul_30000_18000", "mul_1024_768", "mul_1024_2", "mul_32768_16384", "mul_65535_21845": grading_group="F07_common_factors";
                "max_iter": grading_group="F08_iteration_bound";
                "reset_abort_next": grading_group="F10_reset_abort";
                "random": grading_group="F11_random_operands";
                default: grading_group="UNKNOWN";
            endcase
                                                      
            expect_v = golden_model(aa, bb);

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
                                                        
            if (label == "random") begin
                $sformat(grading_member_id, "random_%0d", i);
                grading_emit(grading_group, grading_member_id, errors == grading_errors_before);
            end else
                grading_emit(grading_group, label, errors == grading_errors_before);
                                                      
        end
    endtask

                                                                        
                                                                        
                                                                       
                                                                        
                    
                                                                        
    task check_one_hold (input [15:0] aa, input [15:0] bb,
                         input integer hold, input [255:0] label);
        integer guard;
        integer k;
        reg [15:0] expect_v;
        reg [15:0] first_seen;
        reg        held;
                                                    
        reg grading_payload_ok;
        reg grading_hold_ok;
        reg [8*64-1:0] grading_member_id;
                                                  
        begin
                                                        
            grading_payload_ok = 1'b0;
            grading_hold_ok = 1'b0;
                                                      
            expect_v = golden_model(aa, bb);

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
                                                                
                    grading_payload_ok = (first_seen === expect_v);
                                                              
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
                                                                
                    grading_hold_ok = held;
                                                              
                    accept_response;
                end
            end
                                                        
            $sformat(grading_member_id, "%0s:payload", label);
            grading_emit("F09_backpressure", grading_member_id, grading_payload_ok);
            $sformat(grading_member_id, "%0s:hold", label);
            grading_emit("F09_backpressure", grading_member_id, grading_hold_ok);
                                                      
        end
    endtask

    reg [15:0] ra, rb;

    initial begin
                                                                         
        total           = 0;
        errors          = 0;
        cyc             = 0;
        total_op_cycles = 0;
        op_count        = 0;
        seed            = RANDOM_SEED;                                     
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
                                                    
        grading_emit("F01_reset_idle", "reset_resp_val", resp_val === 1'b0);
                                                  
        total = total + 1;
        if (req_rdy !== 1'b1) begin
            $display("MISMATCH reset_quiet_req_rdy: req_rdy=%b expect 1", req_rdy);
            errors = errors + 1;
        end
                                                    
        grading_emit("F01_reset_idle", "reset_req_rdy", req_rdy === 1'b1);
                                                  

                                                                         
                                                                      
        @(negedge clk);
        req_msg = {16'd9, 16'd6};
        req_val = 1'b0;
        repeat (8) @(posedge clk);
        #1;
        total = total + 1;
        if (resp_val !== 1'b0 || req_rdy !== 1'b1) begin
            $display("MISMATCH idle_no_val: req_rdy=%b resp_val=%b expect 1/0",
                     req_rdy, resp_val);
            errors = errors + 1;
        end
                                                    
        grading_emit("F01_reset_idle", "idle_no_val", resp_val === 1'b0 && req_rdy === 1'b1);
                                                  
        @(negedge clk);
        req_msg = 32'h0;

                                                                         

                                                                       
        check_one(16'd0,     16'd0,     "z_0_0");
        check_one(16'd0,     16'd1,     "z_0_1");
        check_one(16'd1,     16'd0,     "z_1_0");
        check_one(16'd0,     16'd5,     "z_0_5");
        check_one(16'd5,     16'd0,     "z_5_0");
        check_one(16'd0,     16'd65535, "z_0_max");
        check_one(16'd65535, 16'd0,     "z_max_0");

                         
        check_one(16'd1,     16'd1,     "eq_1");
        check_one(16'd2,     16'd2,     "eq_2");
        check_one(16'd7,     16'd7,     "eq_7");
        check_one(16'd65535, 16'd65535, "eq_max");

                                                    
        check_one(16'd1,     16'd2,     "one_1_2");
        check_one(16'd2,     16'd1,     "one_2_1");
        check_one(16'd1,     16'd4096,  "one_1_4096");
        check_one(16'd4096,  16'd1,     "one_4096_1");
        check_one(16'd100,   16'd1,     "one_100_1");

                                                                
        check_one(16'd1071,  16'd462,   "cls_1071_462");
        check_one(16'd462,   16'd1071,  "cls_462_1071");
        check_one(16'd48,    16'd18,    "cls_48_18");
        check_one(16'd18,    16'd48,    "cls_18_48");
        check_one(16'd252,   16'd105,   "cls_252_105");
        check_one(16'd105,   16'd252,   "cls_105_252");
        check_one(16'd1769,  16'd551,   "cls_1769_551");

        // coprime pairs
        check_one(16'd13,    16'd17,    "cop_13_17");
        check_one(16'd17,    16'd13,    "cop_17_13");
        check_one(16'd255,   16'd254,   "cop_255_254");
        check_one(16'd12345, 16'd11111, "cop_12345_11111");

                                              
        check_one(16'd12,    16'd8,     "mul_12_8");
        check_one(16'd8,     16'd12,    "mul_8_12");
        check_one(16'd9,     16'd6,     "mul_9_6");
        check_one(16'd60,    16'd48,    "mul_60_48");
        check_one(16'd270,   16'd192,   "mul_270_192");
        check_one(16'd100,   16'd75,    "mul_100_75");
        check_one(16'd30000, 16'd18000, "mul_30000_18000");
        check_one(16'd1024,  16'd768,   "mul_1024_768");
        check_one(16'd1024,  16'd2,     "mul_1024_2");
        check_one(16'd32768, 16'd16384, "mul_32768_16384");
        check_one(16'd65535, 16'd21845, "mul_65535_21845");

                                                                 
        check_one(16'd1,     16'd65535, "max_iter");

                                                                         
        check_one_hold(16'd12,    16'd8,  1, "bp_h1");
        check_one_hold(16'd1071,  16'd462, 4, "bp_h4");
        check_one_hold(16'd0,     16'd0,  9, "bp_h9");

                                                                            
                                                                          
                                                                        
                                                                         
                                                                         
                                                                      
                                                  
        @(negedge clk);
        req_msg = {16'd1, 16'd65535};                                    
        req_val = 1'b1;
        @(posedge clk);
        i = 0;
        while (req_rdy !== 1'b1 && i < REQ_TIMEOUT_CYC) begin
            @(posedge clk);
            i = i + 1;
        end
        @(negedge clk);
        req_val = 1'b0;
        req_msg = 32'h0;
        repeat (50) @(posedge clk);                                         
        @(negedge clk);
        reset = 1'b1;
        repeat (2) @(posedge clk);
        @(negedge clk);
        reset = 1'b0;
        repeat (2) @(posedge clk);
        #1;
        total = total + 1;
        if (resp_val !== 1'b0 || req_rdy !== 1'b1) begin
            $display("MISMATCH reset_abort: req_rdy=%b resp_val=%b expect 1/0 after reset during an operation",
                     req_rdy, resp_val);
            errors = errors + 1;
        end
                                                    
        grading_emit("F10_reset_abort", "reset_state", resp_val === 1'b0 && req_rdy === 1'b1);
                                                  
                                                                         
        check_one(16'd12, 16'd8, "reset_abort_next");

                                                                         
        for (i = 0; i < N_RANDOM; i = i + 1) begin
            ra = $random(seed) & 16'hFFFF;
            rb = $random(seed) & 16'hFFFF;
            check_one(ra, rb, "random");
        end

        total = total + 1;
        if (busy_ready_errors != 0) begin
            errors = errors + 1;
            $display("FAIL req_rdy asserted while an operation was in flight");
        end
        grading_emit("F12_request_exclusion", "busy_ready", busy_ready_errors == 0);

        $display("IC_ATLAS_METRIC=pass_count=%0d", total - errors);
        $display("IC_ATLAS_METRIC=total_count=%0d", total);
        $display("IC_ATLAS_METRIC=errors=%0d", errors);
        $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
        $display("IC_ATLAS_METRIC=op_count=%0d", op_count);
        if (errors == 0)
            $display("===========Your Design Passed===========");
        else
            $display("===========Your Design Failed=========== (errors=%0d)", errors);
                                                    
        $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":%0d,\"passed_count\":%0d}", grading_count, grading_passed);
                                                  
        $finish;
    end

                                                                    
    initial begin
        #(10 * GLOBAL_TIMEOUT_CYC);
        $display("GLOBAL TIMEOUT: suite did not complete");
        $display("IC_ATLAS_METRIC=pass_count=%0d", total - errors);
        $display("IC_ATLAS_METRIC=total_count=%0d", total + 1);
        $display("IC_ATLAS_METRIC=errors=%0d", errors + 1);
        $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
        $display("IC_ATLAS_METRIC=op_count=%0d", op_count);
        $display("===========Your Design Failed=========== (global timeout)");
        $finish;
    end

endmodule
