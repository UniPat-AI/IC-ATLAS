                                                                        
                                                                          
                                          
  
// Drives the three streams of a direct digital synthesiser and checks
                                                                    
                                                                          
                                                                       
  
                                                                             
                    
                                                                             
                                                                     
                                                                       
                                       
                                                             
                                                             
                                                                         
  
                                                                         
                                                                          
                                                                 
                                                                         
                                                                         
                                                               
                                                              
                                                                       
                                                                
                                                                      
                                                                       
                                                                        
                                                                     
                    
  
                                                                          
                                                                       
                                                                       
                                                             
  
                                                                        
                          
                                                                             
                                                                        
        
  
                                                                          
                                                         
                                                            
                                                          
                                                                        
                                   
  
                                     
                                                             
                                                                
                                                                
                                                                              
                                                                         
  
                                                                           
                                                                         
                                                             
                                                                          
                                                                    
                                                                          
                                                                     
                                                                           
                                                                           
                                                                   
  
                                                              
                                                                          
                                                                           
                                                                        
                                                                         
                                                                           
                                                  
  
                                                                     
                                                                        
                                                                       
                                                                        
                                                                      
                                                                       
                                                                    
                                                                        

`timescale 1ns/1ps

module reference_tb;

                                                                          
    localparam integer PHASE_WIDTH   = 32;
    localparam integer OUTPUT_WIDTH  = 16;
    localparam integer INDEX_WIDTH   = 18;                      
    localparam integer INDEX_SHIFT   = 14;                               
    localparam integer PHASE_OFFSET  = 128;                     
    localparam integer AMPLITUDE     = 32767;
    localparam integer TOL           = 2;           
    localparam integer LATENCY_BEATS = 6;           

    localparam integer CLK_HALF_NS        = 5;
    localparam integer DRIVE_NS           = 1;                                   
    localparam integer SETTLE_NS          = 2;                               
    localparam integer THROUGHPUT_SAMPLES = 256;
    localparam integer RESET_CYCLES       = 4;

    localparam real TWO_PI = 6.283185307179586476925286766559;

                                                                          
    reg                     clk;
    reg                     rst;
    reg  [PHASE_WIDTH-1:0]  input_phase_tdata;
    reg                     input_phase_tvalid;
    wire                    input_phase_tready;
    reg  [PHASE_WIDTH-1:0]  input_phase_step_tdata;
    reg                     input_phase_step_tvalid;
    wire                    input_phase_step_tready;
    wire [OUTPUT_WIDTH-1:0] output_sample_i_tdata;
    wire [OUTPUT_WIDTH-1:0] output_sample_q_tdata;
    wire                    output_sample_tvalid;
    reg                     output_sample_tready;

    sine_dds dut (
        .clk                     (clk),
        .rst                     (rst),
        .input_phase_tdata       (input_phase_tdata),
        .input_phase_tvalid      (input_phase_tvalid),
        .input_phase_tready      (input_phase_tready),
        .input_phase_step_tdata  (input_phase_step_tdata),
        .input_phase_step_tvalid (input_phase_step_tvalid),
        .input_phase_step_tready (input_phase_step_tready),
        .output_sample_i_tdata   (output_sample_i_tdata),
        .output_sample_q_tdata   (output_sample_q_tdata),
        .output_sample_tvalid    (output_sample_tvalid),
        .output_sample_tready    (output_sample_tready)
    );

    initial clk = 1'b0;
    always #(CLK_HALF_NS) clk = ~clk;

                                                                          
    integer total;
    integer errors;
    integer total_op_cycles;
    integer op_count;
                                                
    integer grading_count = 0;
    integer grading_passed = 0;
    task grading_emit(input [8*40-1:0] group_id, input [8*40-1:0] member_id, input passed);
        begin
            grading_count = grading_count + 1;
            if (passed === 1'b1) grading_passed = grading_passed + 1;
            $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"%0s\",\"passed\":%0s}", group_id, member_id, (passed === 1'b1) ? "true" : "false");
        end
    endtask
                                              

                                                                          
    reg  [PHASE_WIDTH-1:0] m_phi;                
    reg  [PHASE_WIDTH-1:0] m_step;                
    reg  [PHASE_WIDTH-1:0] m_pipe [0:LATENCY_BEATS-1];
    integer                m_beats;                                     

                                                                          
    reg     hs_ok;                                                            
    reg     hold_ok;                                                            
    reg     edge_ok;                                                 
    integer meas_on;                                   

                                                                      
    reg  [OUTPUT_WIDTH-1:0] last_i;
    reg  [OUTPUT_WIDTH-1:0] last_q;
    reg                     last_ok;
    integer vec_checks;                                                  
    integer vec_errors;                                                 
    integer k;
    integer vi;
    reg  [15:0] lfsr;

                                                                         
                   
                                                                         
    function integer phase_index;
        input [PHASE_WIDTH-1:0] phi;
        begin
            phase_index = phi >> INDEX_SHIFT;
        end
    endfunction

    function real theta_of;
        input integer x;
        begin
            theta_of = TWO_PI * (x - PHASE_OFFSET) / 262144.0;
        end
    endfunction

    function integer gold_i;
        input [PHASE_WIDTH-1:0] phi;
        begin
            gold_i = $rtoi($cos(theta_of(phase_index(phi))) * 32767.0);
        end
    endfunction

    function integer gold_q;
        input [PHASE_WIDTH-1:0] phi;
        begin
            gold_q = $rtoi($sin(theta_of(phase_index(phi))) * 32767.0);
        end
    endfunction

                                                                         
                                                                        
                                           
                                                                         
    task do_cycle;
        input                    i_rst;
        input [PHASE_WIDTH-1:0]  i_ph;
        input                    i_phv;
        input [PHASE_WIDTH-1:0]  i_st;
        input                    i_stv;
        input                    i_sr;

        reg   [PHASE_WIDTH-1:0]  exp_phi;
        reg                      is_beat;
        reg                      exp_valid;
        reg   [OUTPUT_WIDTH-1:0] pre_i;
        reg   [OUTPUT_WIDTH-1:0] pre_q;
        reg                      xfer;
        reg                      bad;
        integer                  mi, mq, gi, gq, di, dq;
        begin
            @(negedge clk);
            #DRIVE_NS;
            rst                     = i_rst;
            input_phase_tdata       = i_ph;
            input_phase_tvalid      = i_phv;
            input_phase_step_tdata  = i_st;
            input_phase_step_tvalid = i_stv;
            output_sample_tready    = i_sr;

            #SETTLE_NS;

                                                                          
            if (output_sample_tvalid    !== 1'b1) hs_ok = 1'b0;
            if (input_phase_step_tready !== 1'b1) hs_ok = 1'b0;
            if (input_phase_tready      !== i_sr) hs_ok = 1'b0;

            pre_i = output_sample_i_tdata;
            pre_q = output_sample_q_tdata;

                                                                      
                                                                          
            if (last_ok) begin
                if ((pre_i !== last_i) || (pre_q !== last_q)) edge_ok = 1'b0;
            end

                                                                          
            is_beat   = (i_rst === 1'b0) && (i_sr === 1'b1);
            exp_phi   = m_pipe[LATENCY_BEATS-1];
            exp_valid = is_beat && ((m_beats + 1) >= LATENCY_BEATS);
            xfer      = (output_sample_tvalid === 1'b1) && (i_sr === 1'b1);

            @(posedge clk);
            #SETTLE_NS;

                                                                          
            if (i_rst === 1'b1) begin
                m_phi   = 0;
                m_step  = 0;
                m_beats = 0;
                for (k = 0; k < LATENCY_BEATS; k = k + 1)
                    m_pipe[k] = 0;
            end else begin
                if (is_beat) begin
                    m_beats = m_beats + 1;
                    if (i_phv === 1'b1) m_phi = i_ph;
                    else                m_phi = m_phi + m_step;
                    for (k = LATENCY_BEATS-1; k > 0; k = k - 1)
                        m_pipe[k] = m_pipe[k-1];
                    m_pipe[0] = m_phi;
                end
                if (i_stv === 1'b1) m_step = i_st;
            end

                                                                          
            if (exp_valid) begin
                gi  = gold_i(exp_phi);
                gq  = gold_q(exp_phi);
                bad = 1'b0;
                if ((^output_sample_i_tdata === 1'bx) ||
                    (^output_sample_q_tdata === 1'bx)) begin
                    bad = 1'b1;
                    mi  = 0;
                    mq  = 0;
                    di  = 0;
                    dq  = 0;
                end else begin
                    mi = $signed(output_sample_i_tdata);
                    mq = $signed(output_sample_q_tdata);
                    di = mi - gi;  if (di < 0) di = -di;
                    dq = mq - gq;  if (dq < 0) dq = -dq;
                    if (di > TOL || dq > TOL) bad = 1'b1;
                end
                total      = total      + 1;
                vec_checks = vec_checks + 1;
                if (bad) begin
                    errors     = errors     + 1;
                    vec_errors = vec_errors + 1;
                    if (vec_errors <= 4)
                        $display("  MISMATCH beat %0d  PHI=%h X=%0d  got (%0d,%0d)  want (%0d,%0d)  err (%0d,%0d)",
                                 m_beats, exp_phi, phase_index(exp_phi),
                                 mi, mq, gi, gq, di, dq);
                end
            end

                                                                          
            if ((i_rst === 1'b0) && (is_beat === 1'b0)) begin
                if ((output_sample_i_tdata !== pre_i) ||
                    (output_sample_q_tdata !== pre_q)) hold_ok = 1'b0;
            end

                                                                         
            if (meas_on) begin
                if (xfer || op_count > 0)
                    total_op_cycles = total_op_cycles + 1;
                if (xfer)
                    op_count = op_count + 1;
                if (op_count >= THROUGHPUT_SAMPLES)
                    meas_on = 0;
            end

                                                                           
            last_i  = output_sample_i_tdata;
            last_q  = output_sample_q_tdata;
            last_ok = 1'b1;
        end
    endtask

                                                                         
    task quiet_beats;                                                 
        input integer n;
        integer j;
        begin
            for (j = 0; j < n; j = j + 1)
                do_cycle(1'b0, 32'h0, 1'b0, 32'h0, 1'b0, 1'b1);
        end
    endtask

    task stall_cycles;                                          
        input integer n;
        integer j;
        begin
            for (j = 0; j < n; j = j + 1)
                do_cycle(1'b0, 32'h0, 1'b0, 32'h0, 1'b0, 1'b0);
        end
    endtask

    task apply_reset;
        integer j;
        begin
            for (j = 0; j < RESET_CYCLES; j = j + 1)
                do_cycle(1'b1, 32'h0, 1'b0, 32'h0, 1'b0, 1'b1);
        end
    endtask

    task write_step;                                                          
        input [PHASE_WIDTH-1:0] s;
        begin
            do_cycle(1'b0, 32'h0, 1'b0, s, 1'b1, 1'b1);
        end
    endtask

    task load_phase;                                               
        input [PHASE_WIDTH-1:0] p;
        begin
            do_cycle(1'b0, p, 1'b1, 32'h0, 1'b0, 1'b1);
        end
    endtask

                                                                       
                                                                        
                                                                         
                                                                         
                                             
      
                                                                       
                                                                       
                                                                          
                                                                         
    task rst_glitch;
        begin
            #1;
            rst = 1'b1;
            #1;
            rst = 1'b0;
        end
    endtask

    task startup_timing_checks;
        integer saved_op_count, saved_op_cycles;
        begin
            saved_op_count = op_count;
            saved_op_cycles = total_op_cycles;
            start_vector("startup-timing");
            do_cycle(1'b1, 32'h11, 1'b0, 32'h0, 1'b0, 1'b1);
            do_cycle(1'b1, 32'h22, 1'b0, 32'h0, 1'b0, 1'b0);
            do_cycle(1'b0, 32'h33, 1'b0, 32'h0, 1'b0, 1'b0);
            do_cycle(1'b0, 32'h44, 1'b0, 32'h0, 1'b0, 1'b0);
            do_cycle(1'b0, 32'h55, 1'b1, 32'h0, 1'b0, 1'b1);
            do_cycle(1'b0, 32'h66, 1'b0, 32'h0, 1'b0, 1'b0);
            do_cycle(1'b0, 32'h77, 1'b1, 32'h0, 1'b0, 1'b1);
            end_vector("startup-timing");
            op_count = saved_op_count;
            total_op_cycles = saved_op_cycles;
        end
    endtask

    task start_vector;
        input [8*28:1] name;
        begin
            hs_ok      = 1'b1;
            hold_ok    = 1'b1;
            edge_ok    = 1'b1;
            vec_checks = 0;
            vec_errors = 0;
            $display("--- vector: %0s", name);
        end
    endtask

    task end_vector;
        input [8*28:1] name;
                                                    
        reg [8*40-1:0] grading_data_group;
                                                  
        begin
            total = total + 1;
            if (!hs_ok) begin
                errors = errors + 1;
                $display("  FAIL handshake rule (R011/R012/R013) in vector %0s", name);
            end
            total = total + 1;
            if (!hold_ok) begin
                errors = errors + 1;
                $display("  FAIL data-hold rule (R015) in vector %0s", name);
            end
            total = total + 1;
            if (!edge_ok) begin
                errors = errors + 1;
                $display("  FAIL sample pair moved between rising edges (R002/R015) in vector %0s", name);
            end
            $display("    %0d data checks, %0d mismatches", vec_checks, vec_errors);
                                                        
            grading_emit("F01_handshake", name, hs_ok);
            grading_emit("F02_data_hold", name, hold_ok);
            grading_emit("F03_rising_edge", name, edge_ok);
            if (name != "reset-handshake" && name != "startup-timing") begin
                case (name)
                    "parked-at-zero", "constellation": grading_data_group="F04_numeric_constellation";
                    "ramp-1024", "ramp-1", "ramp-sub-index", "tone-100", "tone-10000", "wrap-2p32": grading_data_group="F05_accumulator_numeric";
                    "offset-midstream", "load-beats-increment", "load-while-stalled": grading_data_group="F06_phase_load";
                    "backpressure-block", "random-flow": grading_data_group="F07_stalled_numeric";
                    "step-while-stalled", "step-timing": grading_data_group="F08_step_updates";
                    "midstream-reset", "rst-glitch": grading_data_group="F09_reset_recovery";
                    "throughput": grading_data_group="F10_throughput";
                    default: grading_data_group="UNKNOWN";
                endcase
                grading_emit(grading_data_group, name, vec_checks>0 && vec_errors==0);
            end
                                                      
        end
    endtask

                                                                         
                   
                                                                         
    initial begin
        total           = 0;
        errors          = 0;
        total_op_cycles = 0;
        op_count        = 0;
        meas_on         = 0;
        m_phi           = 0;
        m_step          = 0;
        m_beats         = 0;
        vec_checks      = 0;
        vec_errors      = 0;
        hs_ok           = 1'b1;
        hold_ok         = 1'b1;
        edge_ok         = 1'b1;
        last_i          = {OUTPUT_WIDTH{1'b0} };
        last_q          = {OUTPUT_WIDTH{1'b0} };
        last_ok         = 1'b0;
        lfsr            = 16'hACE1;
        for (k = 0; k < LATENCY_BEATS; k = k + 1) m_pipe[k] = 0;

        rst                     = 1'b1;
        input_phase_tdata       = 32'h0;
        input_phase_tvalid      = 1'b0;
        input_phase_step_tdata  = 32'h0;
        input_phase_step_tvalid = 1'b0;
        output_sample_tready    = 1'b1;

                                                                          
                                                                      
        start_vector("reset-handshake");
        do_cycle(1'b1, 32'hDEADBEEF, 1'b1, 32'hFFFFFFFF, 1'b1, 1'b1);
        do_cycle(1'b1, 32'hDEADBEEF, 1'b1, 32'hFFFFFFFF, 1'b1, 1'b0);
        do_cycle(1'b1, 32'h12345678, 1'b0, 32'h0000FFFF, 1'b1, 1'b1);
        do_cycle(1'b1, 32'h0,        1'b0, 32'h0,        1'b0, 1'b0);
        do_cycle(1'b1, 32'h0,        1'b0, 32'h0,        1'b0, 1'b1);
        end_vector("reset-handshake");

                                                                          
                                                                         
        start_vector("parked-at-zero");
        quiet_beats(24);
        end_vector("parked-at-zero");

                                                                          
                                                                   
        start_vector("constellation");
        load_phase(32'h00200000);  quiet_beats(9);                                      
        load_phase(32'h20200000);  quiet_beats(9);                                      
        load_phase(32'h40200000);  quiet_beats(9);                                      
        load_phase(32'h60200000);  quiet_beats(9);                                      
        load_phase(32'h80200000);  quiet_beats(9);                                      
        load_phase(32'hA0200000);  quiet_beats(9);                                      
        load_phase(32'hC0200000);  quiet_beats(9);                                      
        load_phase(32'hE0200000);  quiet_beats(9);                                      
        load_phase(32'h00000000);  quiet_beats(9);                                      
        load_phase(32'hFFFFC000);  quiet_beats(9);                                      
        end_vector("constellation");

                                                                          
        start_vector("ramp-1024");
        write_step(32'h01000000);
        quiet_beats(48);
        end_vector("ramp-1024");

                                                                          
                                                                           
        start_vector("ramp-1");
        apply_reset;
        write_step(32'h00004000);
        quiet_beats(48);
        end_vector("ramp-1");

                                                                         
                                                                         
                                                                      
        start_vector("ramp-sub-index");
        apply_reset;
        write_step(32'h00001234);
        quiet_beats(48);
        end_vector("ramp-sub-index");

                                                                          
        start_vector("tone-100");
        apply_reset;
        write_step(32'h028F5C29);            // floor(2**32 / 100)
        quiet_beats(120);
        end_vector("tone-100");

                                                                          
        start_vector("tone-10000");
        apply_reset;
        write_step(32'h00068DB9);                                   
        quiet_beats(40);
        end_vector("tone-10000");

                                                                         
                                                     
        start_vector("wrap-2p32");
        apply_reset;
        write_step(32'h00010000);
        load_phase(32'hFFFF0000);
        quiet_beats(24);
        end_vector("wrap-2p32");

                                                                         
        start_vector("offset-midstream");
        apply_reset;
        write_step(32'h028F5C29);
        quiet_beats(20);
        load_phase(32'h40000000);                           
        quiet_beats(20);
        load_phase(32'hC0000000);                                  
        quiet_beats(20);
        end_vector("offset-midstream");

                                                                         
                                                                            
                                                                      
        start_vector("load-beats-increment");
        apply_reset;
        write_step(32'h10000000);
        quiet_beats(4);
        load_phase(32'h00200000);                                               
        quiet_beats(10);
        load_phase(32'h40200000);
        quiet_beats(10);
        end_vector("load-beats-increment");

                                                                          
                                                                           
        start_vector("backpressure-block");
        apply_reset;
        write_step(32'h00400000);
        quiet_beats(10);
        stall_cycles(3);
        quiet_beats(4);
        stall_cycles(1);
        quiet_beats(2);
        stall_cycles(7);
        quiet_beats(12);
        end_vector("backpressure-block");

                                                                          
                                                                           
                                                                     
        start_vector("load-while-stalled");
        apply_reset;
        write_step(32'h00400000);
        quiet_beats(10);
        do_cycle(1'b0, 32'h80200000, 1'b1, 32'h0, 1'b0, 1'b0);                        
        do_cycle(1'b0, 32'h80200000, 1'b1, 32'h0, 1'b0, 1'b0);
        do_cycle(1'b0, 32'h80200000, 1'b1, 32'h0, 1'b0, 1'b0);
        quiet_beats(16);
        end_vector("load-while-stalled");

                                                                         
                                                              
        start_vector("step-while-stalled");
        apply_reset;
        write_step(32'h00400000);
        quiet_beats(10);
        do_cycle(1'b0, 32'h0, 1'b0, 32'h0,        1'b0, 1'b0);
        do_cycle(1'b0, 32'h0, 1'b0, 32'h04000000, 1'b1, 1'b0);                        
        do_cycle(1'b0, 32'h0, 1'b0, 32'h0,        1'b0, 1'b0);
        quiet_beats(20);
        end_vector("step-while-stalled");

                                                                         
                                                                           
        start_vector("step-timing");
        apply_reset;
        write_step(32'h00100000);
        quiet_beats(6);
        write_step(32'h00800000);                                                  
        quiet_beats(10);
                                                                               
        write_step(32'h00200000);
        write_step(32'h00080000);
        quiet_beats(12);
        end_vector("step-timing");

                                                                         
        start_vector("random-flow");
        apply_reset;
        write_step(32'h0011FFFF);
        for (vi = 0; vi < 160; vi = vi + 1) begin
            lfsr = {lfsr[14:0], lfsr[15] ^ lfsr[13] ^ lfsr[12] ^ lfsr[10]};
            if (lfsr[3] && lfsr[7] && !lfsr[1])
                do_cycle(1'b0, 32'h20200000 + lfsr, 1'b1, 32'h0, 1'b0, lfsr[0] | lfsr[2]);
            else if (lfsr[5] && !lfsr[6])
                do_cycle(1'b0, 32'h0, 1'b0, 32'h00030000 + lfsr, 1'b1, lfsr[0] | lfsr[2]);
            else
                do_cycle(1'b0, 32'h0, 1'b0, 32'h0, 1'b0, lfsr[0] | lfsr[2]);
        end
        end_vector("random-flow");

                                                                         
        start_vector("midstream-reset");
        apply_reset;
        write_step(32'h028F5C29);
        quiet_beats(20);
        do_cycle(1'b1, 32'h0, 1'b0, 32'h0, 1'b0, 1'b1);                        
        quiet_beats(24);                                                       
        write_step(32'h00400000);
        quiet_beats(20);
        end_vector("midstream-reset");

                                                                         
                                                                    
                                                                        
                                                                       
                                                                        
                                                    
        start_vector("rst-glitch");
        apply_reset;
        write_step(32'h02000000);                                     
        quiet_beats(10);
        rst_glitch;
        quiet_beats(14);
        rst_glitch;
        quiet_beats(4);
        rst_glitch;
        quiet_beats(14);
        end_vector("rst-glitch");

                                                                         
        start_vector("throughput");
        apply_reset;
        write_step(32'h00123456);
        quiet_beats(6);                                                        
        meas_on = 1;
        vi      = 0;
        while (meas_on && vi < 4*THROUGHPUT_SAMPLES) begin
            do_cycle(1'b0, 32'h0, 1'b0, 32'h0, 1'b0, 1'b1);
            vi = vi + 1;
        end
        meas_on = 0;
        total = total + 1;
        if (op_count !== THROUGHPUT_SAMPLES ||
            total_op_cycles !== THROUGHPUT_SAMPLES) begin
            errors = errors + 1;
            $display("  FAIL throughput (R032): op_count=%0d total_op_cycles=%0d, both must be %0d",
                     op_count, total_op_cycles, THROUGHPUT_SAMPLES);
        end
        end_vector("throughput");
                                                    
        grading_emit("F10_throughput", "transfers", op_count === THROUGHPUT_SAMPLES && total_op_cycles === THROUGHPUT_SAMPLES);
                                                  

                                                                         
        startup_timing_checks;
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
        #4_000_000;
        $display("IC_ATLAS_METRIC=pass_count=%0d", total - errors);
        $display("IC_ATLAS_METRIC=total_count=%0d", total + 1);
        $display("IC_ATLAS_METRIC=errors=%0d", errors + 1);
        $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
        $display("IC_ATLAS_METRIC=op_count=%0d", op_count);
        $display("===========Your Design Failed=========== (global timeout)");
        $finish;
    end

endmodule
