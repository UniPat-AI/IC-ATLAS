                                                                              
                                                                               
                                                                 
                                      
  
                                                     
                                                                                    
  
            
                                                                           
                                                                                
                                                                            
                
                                                                            
                                                                              
                                                                              
                                                                               
                                                                               
                                                          
                                                                                 
                                                                             
                                                                                
                                 
  
                                                                              
                     
                                                                                
                                                                         
                                                                             
                                                                                
                                          
                                                                             
                                                      
                                                                         
                                              
                                                                                 
                                                                           
                                                                                  
                                                                                  
                                                                             
                                                                              
                                                                               
                                                                          
                                                                                 
                                                                    
                                 
                                                                                 
                                                                                
                                  
                                                                                
                                                                            
                                                                              
                                                                      
  
                     
                                                          
                                                        
                                                                      
                                                              
  
                                                                               
                                                                       
                                                                              

`timescale 1ns / 1ps
`default_nettype none

module reference_tb;

    localparam integer NP   = 4;                                
    localparam integer CKP  = 10;                                               
    localparam integer MAXF = 64;                                              
    localparam integer SLOTS = NP * MAXF;

                                                                            
    integer pass_count      = 0;
    integer total_count     = 0;
    integer total_op_cycles = 0;
    integer op_count        = 0;
                                                
    integer grading_count = 0;
    integer grading_passed = 0;
    integer grading_raw_start = 0;
    integer grading_errors_start = 0;
    task grading_section;
        input [8*64-1:0] group_id;
        input [8*64-1:0] check_id;
        reg ok;
        begin
            ok = total_count > grading_raw_start &&
                 total_count - pass_count == grading_errors_start;
            grading_count = grading_count + 1;
            if (ok) grading_passed = grading_passed + 1;
            if (ok)
                $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"%0s\",\"passed\":true}", group_id, check_id);
            else
                $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"%0s\",\"passed\":false}", group_id, check_id);
            grading_raw_start = total_count;
            grading_errors_start = total_count - pass_count;
        end
    endtask
                                              

    integer cyc = 0;

                                                                            
    reg              clk = 1'b0;
    reg              rst = 1'b1;

    reg  [31:0]      s_axis_tdata  = 32'h0000_0000;
    reg  [3:0]       s_axis_tkeep  = 4'hf;
    reg  [3:0]       s_axis_tvalid = 4'h0;
    wire [3:0]       s_axis_tready;
    reg  [3:0]       s_axis_tlast  = 4'h0;
    reg  [31:0]      s_axis_tid    = 32'h0000_0000;
    reg  [31:0]      s_axis_tdest  = 32'h0000_0000;
    reg  [3:0]       s_axis_tuser  = 4'h0;

    wire [7:0]       m_axis_tdata;
    wire [0:0]       m_axis_tkeep;
    wire             m_axis_tvalid;
    reg              m_axis_tready = 1'b0;
    wire             m_axis_tlast;
    wire [9:0]       m_axis_tid;
    wire [7:0]       m_axis_tdest;
    wire [0:0]       m_axis_tuser;

    axis_arb_mux dut (
        .clk           (clk),
        .rst           (rst),
        .s_axis_tdata  (s_axis_tdata),
        .s_axis_tkeep  (s_axis_tkeep),
        .s_axis_tvalid (s_axis_tvalid),
        .s_axis_tready (s_axis_tready),
        .s_axis_tlast  (s_axis_tlast),
        .s_axis_tid    (s_axis_tid),
        .s_axis_tdest  (s_axis_tdest),
        .s_axis_tuser  (s_axis_tuser),
        .m_axis_tdata  (m_axis_tdata),
        .m_axis_tkeep  (m_axis_tkeep),
        .m_axis_tvalid (m_axis_tvalid),
        .m_axis_tready (m_axis_tready),
        .m_axis_tlast  (m_axis_tlast),
        .m_axis_tid    (m_axis_tid),
        .m_axis_tdest  (m_axis_tdest),
        .m_axis_tuser  (m_axis_tuser)
    );

    always #(CKP/2) clk = ~clk;

                                                                             
                                                                            
                                                                         
                                                                                
                                                                          
                                         
    reg  [3:0]  sx  = 4'h0;                                                         
    reg         mx  = 1'b0;                                                 
    reg         mv  = 1'b0, mr = 1'b0;                                            
    reg  [7:0]  md  = 8'h00;
    reg         ml  = 1'b0, mu = 1'b0, mk = 1'b0;
    reg  [9:0]  mi  = 10'h000;
    reg  [7:0]  mds = 8'h00;
    integer     xcyc = 0;                                                      

    always @(posedge clk) begin
        cyc  <= cyc + 1;
        xcyc <= cyc;
        sx   <= s_axis_tvalid & s_axis_tready;
        mx   <= m_axis_tvalid & m_axis_tready;
        mv   <= m_axis_tvalid;
        mr   <= m_axis_tready;
        md   <= m_axis_tdata;
        ml   <= m_axis_tlast;
        mu   <= m_axis_tuser[0];
        mk   <= m_axis_tkeep[0];
        mi   <= m_axis_tid;
        mds  <= m_axis_tdest;
    end

                                                                             
    task chk;
        input        cond;
        input [8*80-1:0] msg;
        begin
            total_count = total_count + 1;
            if (cond === 1'b1) begin
                pass_count = pass_count + 1;
            end else begin
                $display("FAIL check=%0d cyc=%0d : %0s", total_count, cyc, msg);
            end
        end
    endtask

    task chk8;
        input [7:0] got;
        input [7:0] exp;
        input [8*80-1:0] msg;
        begin
            total_count = total_count + 1;
            if (got === exp) begin
                pass_count = pass_count + 1;
            end else begin
                $display("FAIL check=%0d cyc=%0d : %0s got=%02x exp=%02x",
                         total_count, cyc, msg, got, exp);
            end
        end
    endtask

    task chki;
        input integer got;
        input integer exp;
        input [8*80-1:0] msg;
        begin
            total_count = total_count + 1;
            if (got === exp) begin
                pass_count = pass_count + 1;
            end else begin
                $display("FAIL check=%0d cyc=%0d : %0s got=%0d exp=%0d",
                         total_count, cyc, msg, got, exp);
            end
        end
    endtask

                                                                             
                                                                          
                                                                               
                                                                                
                                             
    function [7:0] exp_data;
        input [7:0] tag;
        input integer b;
        begin
            exp_data = tag + b[7:0];
        end
    endfunction

                                                                      
    function [7:0] tagof;
        input integer port;
        input integer s;
        begin
            tagof = (port[1:0] << 6) | (s[5:0]);
        end
    endfunction

    function exp_user;
        input [7:0] tag;
        input integer b;
        begin
            exp_user = ^(tag ^ b[7:0]);
        end
    endfunction

                                                                             
                                                                              
                                                                               
                                                                           
                                                                                
                                                                                 
                                                                  
    localparam [31:0] LCG_SEED  = 32'h5EED_0BA5;
    localparam [31:0] PLCG_SEED = 32'h1D0F_2A57;
    reg [31:0] lcg  = LCG_SEED;
    reg [31:0] plcg = PLCG_SEED;

    task lcg_step;
        begin
            lcg = lcg * 32'h0019_660D + 32'h3C6E_F35F;
        end
    endtask

    task plcg_step;
        begin
            plcg = plcg * 32'h0019_660D + 32'h3C6E_F35F;
        end
    endtask

                                                                             
    reg  [7:0] q_tag   [0:SLOTS-1];
    integer    q_len   [0:SLOTS-1];
    reg        q_timed [0:SLOTS-1];
    integer    q_ocyc  [0:SLOTS-1];                                         
    integer    q_accepted [0:SLOTS-1];
    integer    q_wr    [0:NP-1];                                      
    integer    q_rd    [0:NP-1];                                              
    integer    q_tx    [0:NP-1];                                            

                   
    reg        d_act  [0:NP-1];
    integer    d_beat [0:NP-1];
    reg  [7:0] d_tag  [0:NP-1];
    integer    d_len  [0:NP-1];
    integer    d_slot [0:NP-1];
    integer    d_gap  [0:NP-1];                                               
    integer    seq    [0:NP-1];                                            

                    
    reg        m_inf  = 1'b0;
    reg  [7:0] m_tag  = 8'h00;
    integer    m_bi   = 0;
    integer    m_len  = 0;
    integer    m_port = 0;
    integer    m_slot = 0;
    integer    deliv_beats = 0;                                                   
    integer    accept_beats = 0;                                                 
    integer    stab_cyc = 0;                                               
    integer    stab_bad = 0;                                                
    reg        hold_v = 1'b0;                                                
    reg  [7:0] hold_d = 8'h00;                                                  
    reg        hold_l = 1'b0;
    reg        hold_u = 1'b0;
    reg        hold_k = 1'b0;

                       
    reg  [1:0] mr_mode      = 2'd0;                                                 
    reg        src_pause_en = 1'b0;
    reg        timed_now    = 1'b0;
    reg        garbage_side = 1'b0;                                                
    reg        ord_en       = 1'b0;
    reg  [7:0] ord_tag [0:15];
    integer    ord_n        = 0;
    reg        quiet_only   = 1'b0;                                               
    reg        flushing     = 1'b0;                                                   

    integer p, k, n, i;

                                                                             
                                                                             
                                                                               
                                                                                
                                                
    task tick;
        integer pp;
        integer nb;
        integer lat;
        reg [7:0] tg;
        begin
            @(negedge clk);

                                                                              
            // Only earlier edges can supply this output. Commit current inputs below.
            if (!flushing && m_inf && q_timed[m_slot] && mx !== 1'b1)
                chk(1'b0, "R-L3: bubble in a timed frame");
            if (mx === 1'b1 && !flushing) begin
                deliv_beats = deliv_beats + 1;
                if (quiet_only)
                    chk(1'b0, "output delivered a beat in a section that must stay quiet");
                chk(mk === 1'b1,      "m_axis_tkeep must read 1 on every delivered beat");
                chki({22'h0, mi}, 0,  "m_axis_tid must read 0 on every delivered beat");
                chk8(mds, 8'h00,      "m_axis_tdest must read 0 on every delivered beat");
                if (!m_inf) begin
                                                                  
                    m_tag  = md;
                    m_port = md[7:6];
                    m_slot = m_port * MAXF + q_rd[m_port];
                    m_bi   = 0;
                    if (q_rd[m_port] === q_wr[m_port]) begin
                        chk(1'b0, "output delivered a frame from a port with no frame outstanding");
                        m_len = 1;
                    end else begin
                        chk8(md, q_tag[m_slot],
                             "first beat must carry the tag of the oldest undelivered frame of its port");
                        m_len = q_len[m_slot];
                        chk(q_accepted[m_slot] > 0, "R-L2: first beat must follow acceptance");
                    end
                    chk(ml === (m_len == 1 ? 1'b1 : 1'b0),
                        "tlast must be high on the first beat of a single-beat frame and low otherwise");
                    chk(mu === exp_user(m_tag, 0),
                        "tuser of beat 0 must be the tuser the source drove with that beat");
                    m_inf = (m_len > 1);
                end else begin
                    m_bi = m_bi + 1;
                    if ((m_bi < q_accepted[m_slot]) !== 1'b1)
                        chk(1'b0, "R-L2: payload beat must follow acceptance");
                    chk8(md, exp_data(m_tag, m_bi),
                         "beat payload must be the byte the source drove for that beat");
                    chk(mu === exp_user(m_tag, m_bi),
                        "tuser must travel with its own beat, unaltered");
                    chk(ml === ((m_bi == m_len - 1) ? 1'b1 : 1'b0),
                        "tlast must be high on the last beat of the frame and on no other");
                    m_inf = (m_bi < m_len - 1);
                end
                if (!m_inf) begin
                                     
                    if (ord_en && ord_n < 16) begin
                        ord_tag[ord_n] = m_tag;
                        ord_n = ord_n + 1;
                    end
                    if (q_rd[m_port] !== q_wr[m_port]) begin
                        if (q_timed[m_slot]) begin
                            lat = xcyc - q_ocyc[m_slot] + 1;
                            total_op_cycles = total_op_cycles + lat;
                            op_count = op_count + 1;
                            chk(lat >= q_len[m_slot] + 1,
                                "a timed frame cannot be delivered faster than one cycle of latency");
                            chk(lat <= q_len[m_slot] + 3,
                                "a timed frame must be delivered within its length plus three cycles");
                        end
                        q_rd[m_port] = q_rd[m_port] + 1;
                    end
                end
            end

                                                                                
                                                                                 
                                                                            
                                                                  
              
                                                                               
                                                                             
                                                                               
                                                                               
                                                                 
            if (!flushing) begin
                if (hold_v === 1'b1) begin
                    stab_cyc = stab_cyc + 1;
                    if (mv !== 1'b1 || md !== hold_d || ml !== hold_l ||
                        mu !== hold_u || mk !== hold_k) begin
                        if (stab_bad < 6)
                            $display("NOTE cyc=%0d : held output beat changed or vanished, valid=%b data=%02x/%02x last=%b/%b user=%b/%b",
                                     xcyc, mv, md, hold_d, ml, hold_l, mu, hold_u);
                        stab_bad = stab_bad + 1;
                    end
                end
                hold_v = (mv === 1'b1 && mr === 1'b0);
                hold_d = md;
                hold_l = ml;
                hold_u = mu;
                hold_k = mk;
            end else begin
                                                                               
                hold_v = 1'b0;
            end

                                                                             
                                                                              
                                                                            
                                                                             
                      
            for (pp = 0; pp < NP; pp = pp + 1) begin
                if (d_act[pp] && sx[pp] === 1'b1) begin
                    accept_beats = accept_beats + 1;
                    q_accepted[d_slot[pp]] = d_beat[pp] + 1;
                    d_beat[pp] = d_beat[pp] + 1;
                    if (d_beat[pp] >= d_len[pp]) begin
                        d_act[pp] = 1'b0;
                        q_tx[pp]  = q_tx[pp] + 1;
                    end else if (src_pause_en) begin
                        lcg_step;
                        if (lcg[21]) d_gap[pp] = 1 + lcg[12];
                    end
                end
            end

            for (pp = 0; pp < NP; pp = pp + 1) begin
                if (!d_act[pp] && d_gap[pp] == 0 && q_tx[pp] < q_wr[pp]) begin
                    nb = 0;
                    if (src_pause_en) begin
                        lcg_step;
                        if (lcg[19]) nb = 1;
                    end
                    if (nb == 0) begin
                        d_act[pp]  = 1'b1;
                        d_slot[pp] = pp * MAXF + q_tx[pp];
                        d_tag[pp]  = q_tag[d_slot[pp]];
                        d_len[pp]  = q_len[d_slot[pp]];
                        d_beat[pp] = 0;
                        q_ocyc[d_slot[pp]] = cyc;
                    end
                end
            end

            for (pp = 0; pp < NP; pp = pp + 1) begin
                if (d_act[pp] && d_gap[pp] == 0) begin
                    nb = d_beat[pp];
                    tg = d_tag[pp];
                    s_axis_tdata[pp*8 +: 8] = exp_data(tg, nb);
                    s_axis_tuser[pp]        = exp_user(tg, nb);
                    s_axis_tlast[pp]        = (nb == d_len[pp] - 1);
                    s_axis_tvalid[pp]       = 1'b1;
                end else begin
                    s_axis_tvalid[pp]       = 1'b0;
                    s_axis_tlast[pp]        = 1'b0;
                    if (d_gap[pp] > 0)
                        d_gap[pp] = d_gap[pp] - 1;
                end
            end

                                                                             
                                                                                
                                                                                 
                                                 
            if (garbage_side) begin
                lcg_step;
                s_axis_tkeep = lcg[3:0];
                s_axis_tid   = {lcg[15:0], lcg[31:16]};
                s_axis_tdest = ~lcg;
            end

                                                                             
            case (mr_mode)
                2'd0:    m_axis_tready = 1'b1;
                2'd1:    begin lcg_step; m_axis_tready = lcg[7]; end
                default: m_axis_tready = 1'b0;
            endcase
        end
    endtask

    task ticks;
        input integer n_;
        integer t_;
        begin
            for (t_ = 0; t_ < n_; t_ = t_ + 1) tick;
        end
    endtask

                                                                             
    task push;
        input integer port;
        input integer len;
        integer sl;
        begin
            sl = port * MAXF + q_wr[port];
            q_tag[sl]   = tagof(port, seq[port]);
            q_len[sl]   = len;
            q_timed[sl] = timed_now;
            q_ocyc[sl]  = 0;
            q_accepted[sl] = 0;
            seq[port]   = seq[port] + 1;
            q_wr[port]  = q_wr[port] + 1;
        end
    endtask

    function all_drained;
        integer pp;
        begin
            all_drained = 1'b1;
            for (pp = 0; pp < NP; pp = pp + 1)
                if (q_rd[pp] !== q_wr[pp]) all_drained = 1'b0;
            if (m_inf) all_drained = 1'b0;
        end
    endfunction

                                                                       
    task drain;
        input integer budget;
        integer t_;
        begin
            t_ = 0;
            while (!all_drained() && t_ < budget) begin
                tick;
                t_ = t_ + 1;
            end
            chk(all_drained(),
                "every offered frame must be delivered; the design stalled or lost one");
        end
    endtask

                                                                          
                                                         
      
                                                                               
                                                                              
                                                                                
                                                              
    task do_reset;
        input integer n_;
        integer pp;
        begin
            src_pause_en = 1'b0;
            timed_now    = 1'b0;
            mr_mode      = 2'd2;
            tick;
            flushing     = 1'b1;
            mr_mode      = 2'd0;
            for (pp = 0; pp < NP; pp = pp + 1) begin
                d_act[pp] = 1'b0;
                d_gap[pp] = 0;
                q_wr[pp]  = 0;
                q_rd[pp]  = 0;
                q_tx[pp]  = 0;
                seq[pp]   = pp;                                                
            end
            s_axis_tvalid = 4'h0;
            s_axis_tlast  = 4'h0;
            m_inf         = 1'b0;
            rst           = 1'b1;
            ticks(n_);
            rst           = 1'b0;
            flushing      = 1'b0;
        end
    endtask

                                                                              
                                                                         
                              
    task quiesce;
        integer pp;
        integer t_;
        begin
            t_ = 0;
            while (!all_drained() && t_ < 500) begin
                tick;
                t_ = t_ + 1;
            end
            chk(all_drained(),
                "the design must have delivered everything before the next section starts");
            for (pp = 0; pp < NP; pp = pp + 1) begin
                q_wr[pp] = 0;
                q_rd[pp] = 0;
                q_tx[pp] = 0;
            end
            quiet_only = 1'b1;
            ticks(3);
            chk(m_axis_tvalid === 1'b0,
                "m_axis_tvalid must be low when no frame is in flight");
            chk((^s_axis_tready) !== 1'bx,
                "s_axis_tready must hold a defined value while the design is idle");
            quiet_only = 1'b0;
        end
    endtask

                                                                             
    initial begin
        #4_000_000;
        total_count = total_count + 1;
        $display("FAIL check=%0d cyc=%0d : global watchdog expired",
                 total_count, cyc);
        report;
        $finish;
    end

    task report;
        begin
            $display("IC_ATLAS_METRIC=pass_count=%0d",      pass_count);
            $display("IC_ATLAS_METRIC=total_count=%0d",     total_count);
            $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
            $display("IC_ATLAS_METRIC=op_count=%0d",        op_count);
        end
    endtask

                                                                             
    reg  [7:0] expect_ord [0:15];
    integer    len_tab    [0:4];
    integer    b_acc, b_del;

    initial begin
        len_tab[0] = 1;  len_tab[1] = 2;  len_tab[2] = 3;
        len_tab[3] = 5;  len_tab[4] = 9;

                                                                            
        do_reset(4);
        chk(m_axis_tvalid === 1'b0,
            "T0 m_axis_tvalid must be low in the first cycle after reset is released");
        quiet_only = 1'b1;
        for (k = 0; k < 8; k = k + 1) begin
            tick;
            chk(m_axis_tvalid === 1'b0,
                "T0 an idle design must not assert m_axis_tvalid");
        end
        quiet_only = 1'b0;
                                                                             
                                                                               
                                                                             
                                                                                 
                                                
        push(0, 1);
        drain(50);

                                                    
        grading_section("F01_reset_initialization", "initial_state");
                                                  
                                                                             
                                                                               
                                                                             
        garbage_side = 1'b1;
        for (p = 0; p < NP; p = p + 1) begin
            for (i = 0; i < 5; i = i + 1) begin
                quiesce;
                timed_now = 1'b1;
                push(p, len_tab[i]);
                timed_now = 1'b0;
                drain(200);
            end
        end
        garbage_side = 1'b0;

                                                    
        grading_section("F02_timed_frames", "single_port");
                                                  
                                                                             
        garbage_side = 1'b1;
        for (p = 0; p < NP; p = p + 1) begin
            quiesce;
            push(p, 4);
            push(p, 1);
            push(p, 7);
            push(p, 2);
            drain(400);
        end
        garbage_side = 1'b0;

                                                    
        grading_section("F03_back_to_back", "single_port");
                                                  
                                                                            
                                                                              
                                                                             
                                                                          
        quiesce;
        b_acc = accept_beats;
        b_del = deliv_beats;
        push(1, 48);
        drain(400);
        chki(deliv_beats - b_del, 48, "T3 a 48-beat frame must deliver 48 beats");
        chki(accept_beats - b_acc, 48, "T3 a 48-beat frame must accept 48 beats");

                                                    
        grading_section("F04_long_frame", "payload");
                                                  
                                                                            
                                                                          
                                                                           
        quiesce;
        mr_mode = 2'd1;
        for (i = 0; i < 6; i = i + 1) push(2, 1 + (i * 3));
        drain(2000);
        mr_mode = 2'd0;

                                                    
        grading_section("F05_backpressure", "random_sink");
                                                  
                                                                             
        quiesce;
        push(3, 12);
        ticks(6);                                                           
        mr_mode = 2'd2;                                                   
        ticks(10);
        chk(m_axis_tvalid === 1'b1,
            "T5 a design holding a beat must keep m_axis_tvalid high while tready is low");
        mr_mode = 2'd0;
        drain(400);

                                                    
        grading_section("F05_backpressure", "held_sink");
                                                  
                                                                            
        quiesce;
        src_pause_en = 1'b1;
        for (i = 0; i < 6; i = i + 1) push(0, 2 + i);
        drain(2000);
        src_pause_en = 1'b0;

                                                    
        grading_section("F06_source_pause", "paused_source");
                                                  
                                                                            
                                                                                
                                                                              
                                                       
        quiesce;
        ord_en = 1'b1;  ord_n = 0;
        for (p = 0; p < NP; p = p + 1) push(p, 3);
        for (p = 0; p < NP; p = p + 1) expect_ord[p] = tagof(p, seq[p] - 1);
        drain(400);
        ord_en = 1'b0;
        chki(ord_n, 4, "T7 four frames were offered and four must be delivered");
        for (p = 0; p < NP && p < ord_n; p = p + 1)
            chk8(ord_tag[p], expect_ord[p],
                 "T7 with every port eligible, frames must be delivered lowest port first");

                                                    
        grading_section("F07_priority", "all_ports");
                                                  
                                                                            
        quiesce;
        ord_en = 1'b1;  ord_n = 0;
        push(3, 2);
        push(1, 2);
        expect_ord[0] = tagof(1, seq[1] - 1);
        expect_ord[1] = tagof(3, seq[3] - 1);
        drain(400);
        ord_en = 1'b0;
        chki(ord_n, 2, "T8 two frames were offered and two must be delivered");
        for (i = 0; i < 2 && i < ord_n; i = i + 1)
            chk8(ord_tag[i], expect_ord[i],
                 "T8 port 1 outranks port 3 when both are eligible");

        quiesce;
        ord_en = 1'b1;  ord_n = 0;
        push(2, 4);
        push(3, 1);
        expect_ord[0] = tagof(2, seq[2] - 1);
        expect_ord[1] = tagof(3, seq[3] - 1);
        drain(400);
        ord_en = 1'b0;
        chki(ord_n, 2, "T8b two frames were offered and two must be delivered");
        for (i = 0; i < 2 && i < ord_n; i = i + 1)
            chk8(ord_tag[i], expect_ord[i],
                 "T8b port 2 outranks port 3 when both are eligible");

                                                    
        grading_section("F07_priority", "two_ports");
                                                  
                                                                            
                                                                               
                                                                               
                                                                           
                                                                                 
                                                                         
                                                                              
                                                              
                                                                                 
                                                                                 
                                                                                
                                                                                
        quiesce;
        ord_en = 1'b1;  ord_n = 0;
        push(2, 20);
        expect_ord[0] = tagof(2, seq[2] - 1);
        ticks(8);                                                                 
        push(0, 4);
        push(1, 4);
        push(3, 4);
        expect_ord[1] = tagof(0, seq[0] - 1);
        expect_ord[2] = tagof(1, seq[1] - 1);
        expect_ord[3] = tagof(3, seq[3] - 1);
        drain(600);
        ord_en = 1'b0;
        chki(ord_n, 4, "T9 four frames were offered and four must be delivered");
        for (i = 0; i < 4 && i < ord_n; i = i + 1)
            chk8(ord_tag[i], expect_ord[i],
                 "T9 a frame in progress finishes, then pending ports go lowest first");

                                                    
        grading_section("F07_priority", "hand_over");
                                                  
                                                                            
                                                                            
                                                                           
                                                                          
                                                                               
        quiesce;
        src_pause_en = 1'b1;
        mr_mode      = 2'd1;
        for (p = 0; p < NP; p = p + 1) begin
            for (i = 0; i < 10; i = i + 1) begin
                plcg_step;
                push(p, 1 + (plcg[27:24] % 12));
            end
        end
        drain(20000);
        src_pause_en = 1'b0;
        mr_mode      = 2'd0;

                                                    
        grading_section("F08_stress", "mixed");
                                                  
                                                                            
                                                                                
                                                                                
                                                                              
        quiesce;
        garbage_side = 1'b1;
        b_del = deliv_beats;
        n = 0;
        for (p = 0; p < NP; p = p + 1) begin
            for (i = 0; i < 6; i = i + 1) begin
                plcg_step;
                k = 1 + (plcg[27:24] % 8);
                n = n + k;
                push(p, k);
            end
        end
        drain(2000);
        garbage_side = 1'b0;
        chki(deliv_beats - b_del, n,
             "T11 the number of beats delivered must equal the number offered");

                                                    
        grading_section("F08_stress", "full_rate");
                                                  
                                                                            
                                                                                
                                                                              
                
                                                                               
                                                                               
                                                                              
                                              
        quiesce;
        push(2, 24);
        push(0, 24);
        b_del = deliv_beats;
        k = 0;
        while (deliv_beats - b_del < 6 && k < 200) begin
            tick;
            k = k + 1;
        end
        chki(deliv_beats - b_del, 6,
             "T12 six beats of a 24-beat frame must be delivered before the reset");
        chk(m_axis_tvalid === 1'b1,
            "T12 the rest of the frame must still be on the output");
        do_reset(3);
        chk(m_axis_tvalid === 1'b0,
            "T12 m_axis_tvalid must be low in the first cycle after reset is released");
        quiet_only = 1'b1;
        for (k = 0; k < 8; k = k + 1) begin
            tick;
            chk(m_axis_tvalid === 1'b0,
                "T12 no beat from before reset may be delivered after it");
        end
        quiet_only = 1'b0;
        push(1, 6);
        push(3, 6);
        drain(400);

                                                    
        grading_section("F09_reset_abort", "recovery");
                                                  
                                                                            
                                                                               
                                                                  
        garbage_side = 1'b1;
        for (p = 0; p < NP; p = p + 1) begin
            quiesce;
            timed_now = 1'b1;
            push(p, 4);
            timed_now = 1'b0;
            drain(200);
        end
        garbage_side = 1'b0;

                                                    
        grading_section("F02_timed_frames", "after_stress");
                                                  
                                                                            
                                                                              
                                                                              
                                                                                
                                               
        quiesce;
        timed_now = 1'b1;
        push(0, 24);
        timed_now = 1'b0;
        drain(300);

                                                    
        grading_section("F02_timed_frames", "long_frame");
                                                  
                                                                            
        quiesce;
        quiet_only = 1'b1;
        ticks(8);
        quiet_only = 1'b0;
        chk(op_count > 0, "T14 the run must have timed at least one frame");
        chk(stab_cyc > 0,
            "T14 the run must have stalled the sink at least once");
        chki(stab_bad, 0,
             "a beat offered on m_axis_* must not change or vanish before it is accepted");

                                                    
        grading_section("F10_idle_protocol", "quiet_and_hold");
        if (grading_count == 16)
            $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":%0d,\"passed_count\":%0d}", grading_count, grading_passed);
                                                  
        $display("SUMMARY pass=%0d total=%0d op_cycles=%0d ops=%0d",
                 pass_count, total_count, total_op_cycles, op_count);
        report;
        $finish;
    end

endmodule

`default_nettype wire
