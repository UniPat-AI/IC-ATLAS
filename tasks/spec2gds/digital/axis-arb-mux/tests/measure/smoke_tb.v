// ---------------------------------------------------------------------------
// smoke_tb.v — public smoke test for the 4-input AXI4-Stream arbitrated
//              multiplexer described by /app/spec/functional.md and
//              /app/spec/interface.md.
//
// Both this suite and reference_tb.v participate in functional grading.
// Passing this suite alone is not sufficient. The specification is the contract.
//
// How to run it:
//     iverilog -g2012 -o smoke.vvp <your source files> /app/tb/smoke_tb.v
//     vvp smoke.vvp
// The testbench instantiates the top module by the name frozen in
// /app/spec/interface.md and connects it by port name, so it compiles against
// any conforming source.
//
// Vector provenance
//   Every stimulus pattern below is taken from the public cocotb testbench that
//   ships with the upstream module of this class, tb/axis_arb_mux/
//   test_axis_arb_mux.py, Copyright (c) 2021 Alex Forencich, MIT licence, and
//   each borrowing is cited at the point of use. Two adaptations are needed and
//   both are noted where they occur: that testbench elaborates the design with
//   ID_ENABLE=1, DEST_ENABLE=1 and UPDATE_TID=1, whereas the configuration
//   frozen in /app/spec/interface.md carries neither an id nor a destination, so
//   (a) frames are identified by their payload instead of by tid, and (b) the
//   checks on m_axis_tid and m_axis_tdest are the constant-value checks that
//   /app/spec/functional.md requires rather than upstream's id comparisons.
//   Expected outputs are computed here from the AXI4-Stream protocol (ARM
//   IHI 0051A: VALID/READY handshake sections 2.1-2.2, packet boundary via
//   TLAST section 2.3.2) and from the frames this testbench itself decided to
//   send. No expected value is ever read back out of the design.
//
// Timing definitions (identical, word for word, in the public smoke testbench
// and in this suite)
//   * `cyc` is a free-running cycle counter incremented on every rising edge of
//     clk; cycle N is the cycle that begins at the rising edge which set
//     `cyc` to N. All stimulus is applied on the falling edge of clk and all
//     outputs of the design under test are sampled at the rising edge, which is
//     the edge at which they take effect.
//   * A BEAT TRANSFERS on an interface in cycle N when tvalid and tready are
//     both high at the rising edge that ends cycle N.
//   * A FRAME is the run of beats transferred on one interface up to and
//     including the beat whose tlast is high.
//   * The design is QUIESCENT in cycle N when no frame is in flight in cycle N-1
//     (in flight = from the cycle beat 0 is accepted to the cycle tlast is
//     delivered) and m_axis_tvalid was 0 in cycles N-1 and N. Arrivals in cycle N
//     cannot defeat it. A frame is TIMED when it is delivered in a timed section:
//     one input port used, m_axis_tready high throughout, no testbench pause
//     between beats, and the design quiescent in the cycle beat 0 is offered.
//     Other frames are checked for correctness and contribute no cycle totals.
//   * For a timed frame f, O(f) is the cycle in which the testbench first
//     asserts s_axis_tvalid for beat 0 of f, D(f) is the cycle in which the beat
//     carrying tlast of f transfers on m_axis_*, and the latency is
//         L(f) = D(f) - O(f) + 1
//     counted inclusively at both ends. total_op_cycles is the sum of L over all
//     timed frames; op_count is the number of timed frames. One op is one timed
//     frame, whatever its length.
//   * A design that registers the boundary once and sustains one beat per cycle
//     gives L = K + 1 for a K-beat frame; one that registers it twice gives
//     L = K + 2. L = K is not reachable by a conforming design, because every
//     beat must be delivered at least one cycle after it is accepted.
//
// Reported counters:
//     IC_ATLAS_METRIC=pass_count       checks that passed
//     IC_ATLAS_METRIC=total_count      checks attempted
//     IC_ATLAS_METRIC=total_op_cycles  sum of L over all timed frames
//     IC_ATLAS_METRIC=op_count         number of timed frames
//
// Every comparison is made with === against an expected value, so an X or Z on
// a checked output fails the check rather than passing it by accident.
// ---------------------------------------------------------------------------

`timescale 1ns / 1ps
`default_nettype none

module smoke_tb;

    localparam integer NP   = 4;                                
    localparam integer CKP  = 10;                                               
    localparam integer PQD  = 8;                                                 
    localparam integer NSL  = 64;                                                

                                                                            
    integer pass_count      = 0;
    integer total_count     = 0;
    integer total_op_cycles = 0;
    integer op_count        = 0;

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

                                                                             
                                               
                                                                           
                                                                   
                                                                              
                                                                              
                                                                               
                                                                     
                                        
    function [7:0] pay;
        input integer start;
        input integer b;
        begin
            pay = (start + b) & 8'hff;
        end
    endfunction

                                                                             
    integer f_start [0:NSL-1];                                    
    integer f_len   [0:NSL-1];                               
    reg     f_user  [0:NSL-1];                                                 
    reg     f_timed [0:NSL-1];
    integer f_port  [0:NSL-1];
    integer f_ocyc  [0:NSL-1];                                              
    integer f_facc  [0:NSL-1];                                                
    integer f_lacc  [0:NSL-1];
    reg     f_started [0:NSL-1];
    reg     window_order = 1'b0;
    integer order_base = 0;
    integer previous_frame = -1;
    integer previous_delivery = -1;
    integer nsl = 0;

                                                                           
    integer pq  [0:NP*PQD-1];
    integer pqw [0:NP-1];
    integer pqr [0:NP-1];

                                          
    integer eq  [0:NSL-1];
    integer eqw = 0;
    integer eqr = 0;
    integer dpos = 0;                                                            

    integer acc_frames [0:NP-1];                                                   
    integer deliv_beats = 0;                                                    

                                                                             
    integer d_slot [0:NP-1];
    integer d_beat [0:NP-1];
    reg     d_busy [0:NP-1];
    reg     d_gap  [0:NP-1];                                                    

    reg     src_pause = 1'b0;                                                     
    reg     snk_pause = 1'b0;                                                    
    integer phase     = 0;                                                        
    reg     flushing  = 1'b1;                                                   
    reg     quiet_only = 1'b0;

                                                                                 
                                                                            
    integer stab_cyc = 0;
    integer stab_bad = 0;
    reg        hold_v = 1'b0;
    reg  [7:0] hold_d = 8'h00;
    reg        hold_l = 1'b0, hold_u = 1'b0;
    reg        hold_k = 1'b0;

                                                                             
    task mkf;                                                              
        input  integer port;
        input  integer len;
        input  integer start;
        input          user;
        input          timed;
        output integer sl;
        begin
            sl = nsl;
            nsl = nsl + 1;
            f_port [sl] = port;
            f_len  [sl] = len;
            f_start[sl] = start;
            f_user [sl] = user;
            f_timed[sl] = timed;
            f_ocyc [sl] = 0;
            f_facc [sl] = 0;
            f_lacc [sl] = -1;
            f_started[sl] = 1'b0;
        end
    endtask

    task enq;                                                                 
        input integer sl;
        begin
            pq[f_port[sl]*PQD + (pqw[f_port[sl]] % PQD)] = sl;
            pqw[f_port[sl]] = pqw[f_port[sl]] + 1;
        end
    endtask

    task expct;                                                                   
        input integer sl;
        begin
            eq[eqw % NSL] = sl;
            eqw = eqw + 1;
        end
    endtask

    task send;                                                                    
        input  integer port;
        input  integer len;
        input  integer start;
        input          user;
        input          timed;
        integer sl;
        begin
            mkf(port, len, start, user, timed, sl);
            enq(sl);
            expct(sl);
        end
    endtask

                                                                             
    task tick;
        integer pp;
        integer sl;
        integer lat;
        integer candidate;
        integer chosen;
        integer chosen_index;
        integer scan;
        reg order_ok;
        begin
            @(negedge clk);

                                                                              
            if (mx === 1'b1 && !flushing) begin
                if (quiet_only)
                    chk(1'b0, "output delivered a beat in a section that must stay quiet");
                deliv_beats = deliv_beats + 1;
                if (eqr == eqw) begin
                    chk(1'b0, "output delivered a beat with no frame outstanding");
                end else begin
                    if (window_order && dpos == 0) begin
                        chosen = -1;
                        chosen_index = eqr;
                        for (scan = eqr; scan < eqw; scan = scan + 1) begin
                            candidate = eq[scan % NSL];
                            if (md === pay(f_start[candidate], 0)) begin
                                chosen = candidate;
                                chosen_index = scan;
                            end
                        end
                        order_ok = chosen >= 0;
                        if (chosen >= 0) begin
                            for (candidate = order_base; candidate < nsl; candidate = candidate + 1) begin
                                if (!f_started[candidate] && candidate != chosen && f_ocyc[candidate] > 0) begin
                                    if (f_port[candidate] == f_port[chosen] && candidate < chosen)
                                        order_ok = 1'b0;
                                    if (f_ocyc[candidate] == f_ocyc[order_base] &&
                                        f_ocyc[chosen] == f_ocyc[order_base] &&
                                        f_port[candidate] < f_port[chosen])
                                        order_ok = 1'b0;
                                    if (previous_frame >= 0 &&
                                        f_lacc[previous_frame] >= 0 &&
                                        f_ocyc[candidate] <= f_lacc[previous_frame] - 3 &&
                                        f_ocyc[candidate] <= previous_delivery &&
                                        f_port[candidate] < f_port[chosen])
                                        order_ok = 1'b0;
                                end
                            end
                            candidate = eq[eqr % NSL];
                            eq[eqr % NSL] = chosen;
                            eq[chosen_index % NSL] = candidate;
                        end
                    end else order_ok = 1'b1;
                    sl = eq[eqr % NSL];
                    if (dpos == 0) begin
                                                                                 
                                                                           
                        chk(order_ok && md === pay(f_start[sl], 0),
                             "the next frame delivered must be the one the contract selects");
                        f_started[sl] = 1'b1;
                        chk(xcyc >= f_facc[sl] + 1,
                            "a beat cannot be delivered in the same cycle it is accepted");
                    end else begin
                        chk8(md, pay(f_start[sl], dpos), "delivered payload byte");
                    end
                    chk(ml === ((dpos == f_len[sl] - 1) ? 1'b1 : 1'b0),
                        "m_axis_tlast must mark exactly the last beat of the frame");
                    chk(mu === f_user[sl],
                        "m_axis_tuser must carry the value offered with the beat");
                    chk(mk === 1'b1,
                        "m_axis_tkeep must be constant 1 in this configuration");
                    chki(mi, 0, "m_axis_tid must be constant 0 in this configuration");
                    chki(mds, 0, "m_axis_tdest must be constant 0 in this configuration");

                    dpos = dpos + 1;
                    if (dpos >= f_len[sl]) begin
                        if (f_timed[sl]) begin
                            lat = xcyc - f_ocyc[sl] + 1;
                            total_op_cycles = total_op_cycles + lat;
                            op_count        = op_count + 1;
                            chk(lat >= f_len[sl] + 1,
                                "a timed frame cannot be delivered faster than one cycle of latency");
                            chk(lat <= f_len[sl] + 3,
                                "a timed frame must be delivered within its length plus three cycles");
                        end
                        dpos = 0;
                        previous_frame = sl;
                        previous_delivery = xcyc;
                        eqr  = eqr + 1;
                    end
                end
            end

                                                                              
            if (!flushing) begin
                if (hold_v === 1'b1) begin
                    stab_cyc = stab_cyc + 1;
                    if (mv !== 1'b1 || md !== hold_d || ml !== hold_l || mu !== hold_u || mk !== hold_k) begin
                        if (stab_bad < 4)
                            $display("NOTE cyc=%0d a held output beat changed: valid=%b data=%02x last=%b user=%b, was data=%02x last=%b user=%b",
                                     xcyc, mv, md, ml, mu, hold_d, hold_l, hold_u);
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
                if (d_busy[pp] && sx[pp] === 1'b1) begin
                    d_beat[pp] = d_beat[pp] + 1;
                    if (d_beat[pp] == 1)
                        f_facc[d_slot[pp]] = xcyc;
                    if (d_beat[pp] >= f_len[d_slot[pp]]) begin
                        f_lacc[d_slot[pp]] = xcyc;
                        d_busy[pp]    = 1'b0;
                        acc_frames[pp] = acc_frames[pp] + 1;
                    end
                                                                               
                                                                                 
                                                                                
                    d_gap[pp] = src_pause && (phase != 3);
                end

                if (!d_busy[pp] && pqr[pp] < pqw[pp]) begin
                    d_slot[pp] = pq[pp*PQD + (pqr[pp] % PQD)];
                    pqr[pp]    = pqr[pp] + 1;
                    d_beat[pp] = 0;
                    d_busy[pp] = 1'b1;
                    d_gap[pp]  = 1'b0;
                end

                if (d_busy[pp] && !d_gap[pp]) begin
                    sl = d_slot[pp];
                    s_axis_tdata [pp*8 +: 8] = pay(f_start[sl], d_beat[pp]);
                    s_axis_tlast [pp]        = (d_beat[pp] == f_len[sl] - 1);
                    s_axis_tuser [pp]        = f_user[sl];
                    s_axis_tvalid[pp]        = 1'b1;
                    if (d_beat[pp] == 0 && f_ocyc[sl] == 0)
                        f_ocyc[sl] = cyc;
                end else begin
                    s_axis_tvalid[pp] = 1'b0;
                    s_axis_tlast [pp] = 1'b0;
                    if (d_gap[pp]) d_gap[pp] = 1'b0;
                end
            end

                                                                             
            m_axis_tready = snk_pause ? (phase == 3) : 1'b1;
            phase         = (phase + 1) % 4;
        end
    endtask

    task ticks;
        input integer n_;
        integer t_;
        begin
            for (t_ = 0; t_ < n_; t_ = t_ + 1) tick;
        end
    endtask

                                                                             
                                                                               
                                                                  
    task do_reset;
        integer pp;
        begin
            flushing      = 1'b1;
            m_axis_tready = 1'b0;
            s_axis_tvalid = 4'h0;
            s_axis_tlast  = 4'h0;
            s_axis_tuser  = 4'h0;
            rst           = 1'b1;
            for (pp = 0; pp < NP; pp = pp + 1) begin
                d_busy[pp] = 1'b0;
                d_gap[pp]  = 1'b0;
                d_beat[pp] = 0;
                d_slot[pp] = 0;
                pqw[pp]    = 0;
                pqr[pp]    = 0;
                acc_frames[pp] = 0;
            end
            eqw = 0; eqr = 0; dpos = 0; nsl = 0;
            hold_v = 1'b0;
            @(negedge clk);
            @(negedge clk);
            rst = 1'b0;
            flushing = 1'b0;
            phase = 0;
        end
    endtask

                                                                             
    task quiesce;
        integer guard;
        begin
            src_pause = 1'b0;
            snk_pause = 1'b0;
            guard = 0;
            while (eqr < eqw && guard < 2000) begin
                tick;
                guard = guard + 1;
            end
            chk(eqr == eqw, "every offered frame must eventually be delivered");
            quiet_only = 1'b1;
            ticks(3);
            chk(m_axis_tvalid === 1'b0,
                "m_axis_tvalid must be low when the design has nothing to deliver");
            chk((^s_axis_tready) !== 1'bx,
                "s_axis_tready must hold a defined value while the design is idle");
            quiet_only = 1'b0;
        end
    endtask

    task report;
        begin
            $display("IC_ATLAS_METRIC=pass_count=%0d",      pass_count);
            $display("IC_ATLAS_METRIC=total_count=%0d",     total_count);
            $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
            $display("IC_ATLAS_METRIC=op_count=%0d",        op_count);
        end
    endtask

                                                                             
    integer len_tab [0:3];
    integer p, k, sl4, guard, a_base, b_del;

    initial begin
                                  
                                                              
                                                                                
                                                                                 
                                                                                 
                                                     
        len_tab[0] = 1;
        len_tab[1] = 2;
        len_tab[2] = 3;
        len_tab[3] = 4;

                                                                             
        do_reset;
        quiet_only = 1'b1;
        ticks(4);
        chk(m_axis_tvalid === 1'b0,
            "m_axis_tvalid must be low after reset without any input offered");
        quiet_only = 1'b0;

                                                                                
                                                                           
                                                                         
        send(0, 1, 8'h00, 1'b0, 1'b0);
        quiesce;

                                                                             
                                                        
                                                            
                                                                              
                                                                              
                              
        for (p = 0; p < NP; p = p + 1) begin
            for (k = 0; k < 4; k = k + 1) begin
                quiesce;
                send(p, len_tab[k], 16 * (p * 4 + k), 1'b0, 1'b1);
                guard = 0;
                while (eqr < eqw && guard < 200) begin
                    tick;
                    guard = guard + 1;
                end
            end
        end
                                                                             
                                                                       
                                                                                 
                                                                               
                                                                             
                          
        quiesce;
        send(0, 16, 16 * 3, 1'b0, 1'b1);
        guard = 0;
        while (eqr < eqw && guard < 200) begin
            tick;
            guard = guard + 1;
        end
        quiesce;
        chki(op_count, 17, "S1 must time seventeen frames");

                                                                             
                                                               
                                                                    
                                                                             
                                                                             
                                                       
        src_pause = 1'b1;
        snk_pause = 1'b1;
        for (k = 0; k < 4; k = k + 1)
            send(1, len_tab[k], 16 * (8 + k), 1'b0, 1'b0);
        guard = 0;
        while (eqr < eqw && guard < 600) begin
            tick;
            guard = guard + 1;
        end
        src_pause = 1'b0;
        snk_pause = 1'b0;
        quiesce;

                                                                             
                                                                              
                                                             
                                                         
        send(2, 32, 16 * 13, 1'b1, 1'b0);
        guard = 0;
        while (eqr < eqw && guard < 400) begin
            tick;
            guard = guard + 1;
        end
        quiesce;

                                                                             
                                                                           
                                                                                 
                                                                           
                                                                           
                                                                           
                                                                                
        window_order = 1'b1;
        order_base = nsl;
        previous_frame = -1;
        mkf(0, 16, 16 *  0, 1'b0, 1'b0, sl4); enq(sl4); expct(sl4);             
        mkf(1, 16, 16 *  4, 1'b0, 1'b0, sl4); enq(sl4); expct(sl4);             
        mkf(1, 16, 16 *  8, 1'b0, 1'b0, sl4); enq(sl4); expct(sl4);             
        mkf(1, 16, 16 * 12, 1'b0, 1'b0, sl4);                                    
        mkf(0, 16, 16 *  2, 1'b0, 1'b0, sl4);                                    
        expct(nsl - 1);                                                      
        expct(nsl - 2);                                                           
        enq(nsl - 2);                                                                      

        a_base = acc_frames[1];
        guard  = 0;
        while (acc_frames[1] < a_base + 1 && guard < 400) begin                      
            tick;
            guard = guard + 1;
        end
        ticks(8);                                                                   
        enq(nsl - 1);                                                                   
        guard = 0;
        while (eqr < eqw && guard < 600) begin
            tick;
            guard = guard + 1;
        end
        quiesce;

                                                                             
        order_base = nsl;
        previous_frame = -1;
                                                                                
                                                                    
                                                                                 
                                                                            
                                                                                 
                                                                                 
                                                                                
                                           
        mkf(2, 16, 16 * 1, 1'b0, 1'b0, sl4); enq(sl4); expct(sl4);
        b_del = deliv_beats;
        guard = 0;
        while (deliv_beats - b_del < 2 && guard < 400) begin
            tick;
            guard = guard + 1;
        end
        chki(deliv_beats - b_del, 2, "the streaming frame must have started before the others arrive");
        mkf(0, 3, 16 *  5, 1'b0, 1'b0, sl4); enq(sl4); expct(sl4);
        mkf(1, 3, 16 *  9, 1'b0, 1'b0, sl4); enq(sl4); expct(sl4);
        mkf(3, 3, 16 * 15, 1'b0, 1'b0, sl4); enq(sl4); expct(sl4);
        guard = 0;
        while (eqr < eqw && guard < 600) begin
            tick;
            guard = guard + 1;
        end
        quiesce;

                                                                            
        chk(op_count > 0, "the run must have timed at least one frame");
        chk(stab_cyc > 0, "the run must have stalled the sink at least once");
        chki(stab_bad, 0,
             "a beat offered on m_axis_* must not change or vanish before it is accepted");

        $display("SUMMARY pass=%0d total=%0d op_cycles=%0d ops=%0d",
                 pass_count, total_count, total_op_cycles, op_count);
        report;
        $finish;
    end

                                                                             
    initial begin
        #500_000;
        $display("FAIL watchdog : the design stopped making progress at cyc=%0d", cyc);
        chk(1'b0, "the run must finish within the watchdog window");
        $display("SUMMARY pass=%0d total=%0d op_cycles=%0d ops=%0d",
                 pass_count, total_count, total_op_cycles, op_count);
        report;
        $finish;
    end

endmodule

`default_nettype wire
