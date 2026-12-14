                                                                        
                                                                
  
                                                                        
                                                                        
                                                                         
                                                                   
                                                                         
                                                                    
                                                                      
                                          
  
                                                                          
                                                                   
                                                                        
                                                                      
                                                                        
                                                                 
                                                                    
                                                 
  
                                                                     
                                                 
  
                                                                       
                                                    
                                          
                                                                
                                                                
                                                                        
                                                                       
                                                                     
                                           
  
                                                                  
                                                                    
                                                                   
                                                                      
                                          
  
                                                                   
                                                                       
                                                                     
                                           
  
                                                           
  
                 
                                                                           
                              
                                                                 
                                                                         
                              
                                                                        
        
  
                                                                          
                                                                
                                                           
                                                                  
                                                           
  
                                                                     
                                                             
                                                                
                                                                
                                                                              
                                                                         
                                                                 
                                                                         
                                                                        
                                  
  
                                                                         
                                                             
                                                                          
                                                                    
                                                                          
                                                                     
                                                                          
                 
  
                                                              
                                                                          
                                                                
                                                                    
                                                                       
                                                                  
                                                                   
                                                                        

`timescale 1ns/1ps

module smoke_tb;

                                                                          
    localparam integer PHASE_WIDTH   = 32;
    localparam integer OUTPUT_WIDTH  = 16;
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

                                                                       
    integer seen_i;
    integer seen_q;

                                                                         
                                                                     
                                                                         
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

                                                                          
            seen_i = 0;
            seen_q = 0;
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
                seen_i     = mi;
                seen_q     = mq;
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
        end
    endtask

                                                                         
                                                                          
                                                                        
                                                                          
                  
    task constellation_point;
        input [PHASE_WIDTH-1:0] p;
        input integer           want_i;
        input integer           want_q;
        integer di, dq;
        begin
            load_phase(p);
            quiet_beats(LATENCY_BEATS);                                       
            di = seen_i - want_i;  if (di < 0) di = -di;
            dq = seen_q - want_q;  if (dq < 0) dq = -dq;
            total = total + 1;
            if (di > TOL || dq > TOL) begin
                errors = errors + 1;
                $display("  FAIL published point PHI=%h X=%0d: got (%0d,%0d), sect. 9.1 says (%0d,%0d)",
                         p, phase_index(p), seen_i, seen_q, want_i, want_q);
            end else begin
                $display("    PHI=%h X=%6d -> (%6d,%6d)  [Iref,Qref = (%6d,%6d), err (%0d,%0d), +/-%0d allowed]",
                         p, phase_index(p), seen_i, seen_q, want_i, want_q,
                         di, dq, TOL);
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
        seen_i          = 0;
        seen_q          = 0;
        for (k = 0; k < LATENCY_BEATS; k = k + 1) m_pipe[k] = 0;

        rst                     = 1'b1;
        input_phase_tdata       = 32'h0;
        input_phase_tvalid      = 1'b0;
        input_phase_step_tdata  = 32'h0;
        input_phase_step_tvalid = 1'b0;
        output_sample_tready    = 1'b1;

                                                                             
                                                                         
                                                                        
                                                                  
        start_vector("reset-and-park");
        do_cycle(1'b1, 32'h0, 1'b0, 32'h0, 1'b0, 1'b1);
        do_cycle(1'b1, 32'h0, 1'b0, 32'h0, 1'b0, 1'b0);
        do_cycle(1'b1, 32'h0, 1'b0, 32'h0, 1'b0, 1'b1);
        do_cycle(1'b1, 32'h0, 1'b0, 32'h0, 1'b0, 1'b1);
        quiet_beats(16);
        end_vector("reset-and-park");

                                                                             
                                                                           
                                                                         
                                                                          
                                                                       
        start_vector("constellation");
        apply_reset();
        quiet_beats(LATENCY_BEATS + 2);
        constellation_point(32'h00200000,  32767,      0);
        constellation_point(32'h20200000,  23169,  23169);
        constellation_point(32'h40200000,      0,  32767);
        constellation_point(32'h60200000, -23169,  23169);
        constellation_point(32'h80200000, -32767,      0);
        constellation_point(32'hA0200000, -23169, -23169);
        constellation_point(32'hC0200000,      0, -32767);
        constellation_point(32'hE0200000,  23169, -23169);
        constellation_point(32'h00000000,  32766,   -100);
        constellation_point(32'hFFFFC000,  32766,   -101);
        end_vector("constellation");

                                                                             
                                                                            
        start_vector("ramp");
        apply_reset();
        write_step(32'h01000000);
        quiet_beats(64);
        end_vector("ramp");

                                                                             
                                                                         
                                                               
        start_vector("wrap");
        apply_reset();
        quiet_beats(3);
        load_phase(32'hFFFF0000);
        write_step(32'h00010000);
        quiet_beats(20);
        end_vector("wrap");

                                                                             
                                                                           
                                                                    
                                                       
        start_vector("backpressure");
        apply_reset();
        write_step(32'h00400000);
        quiet_beats(10);
        stall_cycles(6);
        quiet_beats(4);
        stall_cycles(1);
        quiet_beats(1);
        stall_cycles(3);
        quiet_beats(8);
        end_vector("backpressure");

                                                                             
                                                                           
                                                                          
        start_vector("rst-glitch");
        apply_reset();
        write_step(32'h02000000);
        quiet_beats(10);
        rst_glitch;
        quiet_beats(12);
        rst_glitch;
        quiet_beats(12);
        end_vector("rst-glitch");

                                                                             
                                                                       
                                                                        
                                                                            
                                                                            
        start_vector("throughput");
        apply_reset();
        write_step(32'h00010000);
        quiet_beats(LATENCY_BEATS);
        meas_on = 1;
        vi      = 0;
        while (meas_on && vi < 4 * THROUGHPUT_SAMPLES + 64) begin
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

                                                                             
        startup_timing_checks;
        $display("IC_ATLAS_METRIC=pass_count=%0d", total - errors);
        $display("IC_ATLAS_METRIC=total_count=%0d", total);
        $display("IC_ATLAS_METRIC=errors=%0d", errors);
        $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
        $display("IC_ATLAS_METRIC=op_count=%0d", op_count);
        if (errors == 0)
            $display("smoke_tb: all %0d checks passed (this is the PUBLIC smoke suite, not the scoring suite)", total);
        else
            $display("smoke_tb: %0d of %0d checks FAILED", errors, total);
        $finish;
    end

                                                                      
                                                                         
    initial begin
        #4_000_000;
        $display("IC_ATLAS_METRIC=pass_count=%0d", total - errors);
        $display("IC_ATLAS_METRIC=total_count=%0d", total + 1);
        $display("IC_ATLAS_METRIC=errors=%0d", errors + 1);
        $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
        $display("IC_ATLAS_METRIC=op_count=%0d", op_count);
        $display("smoke_tb: global timeout -- the design never finished the suite");
        $finish;
    end

endmodule
