module axis_arb_mux (clk,
    m_axis_tlast,
    m_axis_tready,
    m_axis_tvalid,
    rst,
    m_axis_tdata,
    m_axis_tdest,
    m_axis_tid,
    m_axis_tkeep,
    m_axis_tuser,
    s_axis_tdata,
    s_axis_tdest,
    s_axis_tid,
    s_axis_tkeep,
    s_axis_tlast,
    s_axis_tready,
    s_axis_tuser,
    s_axis_tvalid,
    VDD,
    VSS);
 input clk;
 output m_axis_tlast;
 input m_axis_tready;
 output m_axis_tvalid;
 input rst;
 output [7:0] m_axis_tdata;
 output [7:0] m_axis_tdest;
 output [9:0] m_axis_tid;
 output [0:0] m_axis_tkeep;
 output [0:0] m_axis_tuser;
 input [31:0] s_axis_tdata;
 input [31:0] s_axis_tdest;
 input [31:0] s_axis_tid;
 input [3:0] s_axis_tkeep;
 input [3:0] s_axis_tlast;
 output [3:0] s_axis_tready;
 input [3:0] s_axis_tuser;
 input [3:0] s_axis_tvalid;
 inout VDD;
 inout VSS;

 wire _000_;
 wire _001_;
 wire _002_;
 wire _003_;
 wire _004_;
 wire _005_;
 wire _006_;
 wire _007_;
 wire _008_;
 wire _009_;
 wire _010_;
 wire _011_;
 wire _012_;
 wire _013_;
 wire _014_;
 wire _015_;
 wire _016_;
 wire _017_;
 wire _018_;
 wire _019_;
 wire _020_;
 wire _021_;
 wire _022_;
 wire _023_;
 wire _024_;
 wire _025_;
 wire _026_;
 wire _027_;
 wire _028_;
 wire _029_;
 wire _030_;
 wire _031_;
 wire _032_;
 wire _033_;
 wire _034_;
 wire _035_;
 wire _036_;
 wire _037_;
 wire _038_;
 wire _039_;
 wire _040_;
 wire _041_;
 wire _042_;
 wire _043_;
 wire _044_;
 wire _045_;
 wire _046_;
 wire _047_;
 wire _048_;
 wire _049_;
 wire _050_;
 wire _051_;
 wire _052_;
 wire _053_;
 wire _054_;
 wire _055_;
 wire _056_;
 wire _057_;
 wire _058_;
 wire _059_;
 wire _060_;
 wire _061_;
 wire _062_;
 wire _063_;
 wire _064_;
 wire _065_;
 wire _066_;
 wire idle_next;
 wire ik_n;
 wire nl01;
 wire nl23;
 wire notv;
 wire rst_n;
 wire t01_n;
 wire t23_n;
 wire tie_rstb_n1;

 sky130_fd_sc_hd__fill_1 FILLER_0_0 ();
 sky130_fd_sc_hd__fill_4 FILLER_0_19 ();
 sky130_fd_sc_hd__fill_1 FILLER_0_23 ();
 sky130_fd_sc_hd__fill_8 FILLER_0_31 ();
 sky130_fd_sc_hd__fill_1 FILLER_0_39 ();
 sky130_fd_sc_hd__fill_2 FILLER_0_46 ();
 sky130_fd_sc_hd__fill_4 FILLER_0_54 ();
 sky130_fd_sc_hd__fill_2 FILLER_0_58 ();
 sky130_fd_sc_hd__fill_4 FILLER_0_61 ();
 sky130_fd_sc_hd__fill_1 FILLER_0_65 ();
 sky130_fd_sc_hd__fill_4 FILLER_0_72 ();
 sky130_fd_sc_hd__fill_2 FILLER_0_76 ();
 sky130_fd_sc_hd__fill_1 FILLER_0_78 ();
 sky130_fd_sc_hd__fill_2 FILLER_10_0 ();
 sky130_fd_sc_hd__fill_8 FILLER_10_11 ();
 sky130_fd_sc_hd__fill_2 FILLER_10_19 ();
 sky130_fd_sc_hd__fill_1 FILLER_10_21 ();
 sky130_fd_sc_hd__fill_2 FILLER_10_28 ();
 sky130_fd_sc_hd__fill_8 FILLER_10_31 ();
 sky130_fd_sc_hd__fill_2 FILLER_10_45 ();
 sky130_fd_sc_hd__fill_1 FILLER_10_78 ();
 sky130_fd_sc_hd__fill_2 FILLER_11_0 ();
 sky130_fd_sc_hd__fill_4 FILLER_11_11 ();
 sky130_fd_sc_hd__fill_2 FILLER_11_15 ();
 sky130_fd_sc_hd__fill_1 FILLER_11_17 ();
 sky130_fd_sc_hd__fill_2 FILLER_11_27 ();
 sky130_fd_sc_hd__fill_4 FILLER_11_32 ();
 sky130_fd_sc_hd__fill_2 FILLER_11_36 ();
 sky130_fd_sc_hd__fill_1 FILLER_11_38 ();
 sky130_fd_sc_hd__fill_4 FILLER_11_45 ();
 sky130_fd_sc_hd__fill_2 FILLER_11_49 ();
 sky130_fd_sc_hd__fill_2 FILLER_11_57 ();
 sky130_fd_sc_hd__fill_1 FILLER_11_59 ();
 sky130_fd_sc_hd__fill_4 FILLER_11_73 ();
 sky130_fd_sc_hd__fill_2 FILLER_11_77 ();
 sky130_fd_sc_hd__fill_2 FILLER_12_0 ();
 sky130_fd_sc_hd__fill_4 FILLER_12_16 ();
 sky130_fd_sc_hd__fill_2 FILLER_12_20 ();
 sky130_fd_sc_hd__fill_2 FILLER_12_28 ();
 sky130_fd_sc_hd__fill_8 FILLER_12_31 ();
 sky130_fd_sc_hd__fill_4 FILLER_12_55 ();
 sky130_fd_sc_hd__fill_1 FILLER_12_59 ();
 sky130_fd_sc_hd__fill_1 FILLER_12_61 ();
 sky130_fd_sc_hd__fill_2 FILLER_12_76 ();
 sky130_fd_sc_hd__fill_1 FILLER_12_78 ();
 sky130_fd_sc_hd__fill_8 FILLER_12_8 ();
 sky130_fd_sc_hd__fill_4 FILLER_1_16 ();
 sky130_fd_sc_hd__fill_2 FILLER_1_20 ();
 sky130_fd_sc_hd__fill_8 FILLER_1_29 ();
 sky130_fd_sc_hd__fill_1 FILLER_1_37 ();
 sky130_fd_sc_hd__fill_2 FILLER_1_44 ();
 sky130_fd_sc_hd__fill_1 FILLER_1_46 ();
 sky130_fd_sc_hd__fill_4 FILLER_1_54 ();
 sky130_fd_sc_hd__fill_2 FILLER_1_58 ();
 sky130_fd_sc_hd__fill_2 FILLER_1_61 ();
 sky130_fd_sc_hd__fill_2 FILLER_1_76 ();
 sky130_fd_sc_hd__fill_1 FILLER_1_78 ();
 sky130_fd_sc_hd__fill_4 FILLER_2_0 ();
 sky130_fd_sc_hd__fill_2 FILLER_2_12 ();
 sky130_fd_sc_hd__fill_4 FILLER_2_31 ();
 sky130_fd_sc_hd__fill_2 FILLER_2_35 ();
 sky130_fd_sc_hd__fill_1 FILLER_2_37 ();
 sky130_fd_sc_hd__fill_1 FILLER_2_4 ();
 sky130_fd_sc_hd__fill_2 FILLER_2_77 ();
 sky130_fd_sc_hd__fill_8 FILLER_3_14 ();
 sky130_fd_sc_hd__fill_4 FILLER_3_31 ();
 sky130_fd_sc_hd__fill_2 FILLER_3_57 ();
 sky130_fd_sc_hd__fill_1 FILLER_3_59 ();
 sky130_fd_sc_hd__fill_1 FILLER_3_6 ();
 sky130_fd_sc_hd__fill_2 FILLER_3_61 ();
 sky130_fd_sc_hd__fill_1 FILLER_3_78 ();
 sky130_fd_sc_hd__fill_4 FILLER_4_0 ();
 sky130_fd_sc_hd__fill_4 FILLER_4_21 ();
 sky130_fd_sc_hd__fill_1 FILLER_4_25 ();
 sky130_fd_sc_hd__fill_2 FILLER_4_34 ();
 sky130_fd_sc_hd__fill_1 FILLER_4_4 ();
 sky130_fd_sc_hd__fill_8 FILLER_4_52 ();
 sky130_fd_sc_hd__fill_2 FILLER_4_60 ();
 sky130_fd_sc_hd__fill_1 FILLER_4_62 ();
 sky130_fd_sc_hd__fill_2 FILLER_4_76 ();
 sky130_fd_sc_hd__fill_1 FILLER_4_78 ();
 sky130_fd_sc_hd__fill_2 FILLER_5_0 ();
 sky130_fd_sc_hd__fill_8 FILLER_5_13 ();
 sky130_fd_sc_hd__fill_1 FILLER_5_2 ();
 sky130_fd_sc_hd__fill_1 FILLER_5_21 ();
 sky130_fd_sc_hd__fill_4 FILLER_5_38 ();
 sky130_fd_sc_hd__fill_2 FILLER_5_42 ();
 sky130_fd_sc_hd__fill_2 FILLER_5_61 ();
 sky130_fd_sc_hd__fill_2 FILLER_6_0 ();
 sky130_fd_sc_hd__fill_4 FILLER_6_31 ();
 sky130_fd_sc_hd__fill_1 FILLER_6_35 ();
 sky130_fd_sc_hd__fill_2 FILLER_6_42 ();
 sky130_fd_sc_hd__fill_2 FILLER_6_53 ();
 sky130_fd_sc_hd__fill_4 FILLER_6_58 ();
 sky130_fd_sc_hd__fill_1 FILLER_6_62 ();
 sky130_fd_sc_hd__fill_8 FILLER_6_71 ();
 sky130_fd_sc_hd__fill_2 FILLER_7_0 ();
 sky130_fd_sc_hd__fill_1 FILLER_7_2 ();
 sky130_fd_sc_hd__fill_2 FILLER_7_29 ();
 sky130_fd_sc_hd__fill_4 FILLER_7_34 ();
 sky130_fd_sc_hd__fill_1 FILLER_7_44 ();
 sky130_fd_sc_hd__fill_4 FILLER_7_48 ();
 sky130_fd_sc_hd__fill_2 FILLER_7_52 ();
 sky130_fd_sc_hd__fill_1 FILLER_7_54 ();
 sky130_fd_sc_hd__fill_2 FILLER_7_65 ();
 sky130_fd_sc_hd__fill_2 FILLER_7_76 ();
 sky130_fd_sc_hd__fill_1 FILLER_7_78 ();
 sky130_fd_sc_hd__fill_2 FILLER_8_0 ();
 sky130_fd_sc_hd__fill_8 FILLER_8_11 ();
 sky130_fd_sc_hd__fill_4 FILLER_8_19 ();
 sky130_fd_sc_hd__fill_2 FILLER_8_23 ();
 sky130_fd_sc_hd__fill_1 FILLER_8_25 ();
 sky130_fd_sc_hd__fill_1 FILLER_8_29 ();
 sky130_fd_sc_hd__fill_1 FILLER_8_31 ();
 sky130_fd_sc_hd__fill_8 FILLER_8_47 ();
 sky130_fd_sc_hd__fill_4 FILLER_8_55 ();
 sky130_fd_sc_hd__fill_2 FILLER_8_63 ();
 sky130_fd_sc_hd__fill_2 FILLER_8_77 ();
 sky130_fd_sc_hd__fill_2 FILLER_9_0 ();
 sky130_fd_sc_hd__fill_8 FILLER_9_11 ();
 sky130_fd_sc_hd__fill_2 FILLER_9_19 ();
 sky130_fd_sc_hd__fill_4 FILLER_9_61 ();
 sky130_fd_sc_hd__fill_4 FILLER_9_74 ();
 sky130_fd_sc_hd__fill_1 FILLER_9_78 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_0_0 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_0_1 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_10_11 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_11_12 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_12_13 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_12_14 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_1_2 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_2_3 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_3_4 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_4_5 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_5_6 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_6_7 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_7_8 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_8_9 ();
 sky130_fd_sc_hd__tapvpwrvgnd_1 TAP_TAPCELL_ROW_9_10 ();
 sky130_fd_sc_hd__dfxtp_1 _067_ (.D(_019_),
    .Q(_018_),
    .CLK(clk));
 sky130_fd_sc_hd__dfxtp_1 _068_ (.D(_029_),
    .Q(_028_),
    .CLK(clk));
 sky130_fd_sc_hd__dfxtp_1 _069_ (.D(_037_),
    .Q(_036_),
    .CLK(clk));
 sky130_fd_sc_hd__dfxtp_1 _070_ (.D(_047_),
    .Q(_046_),
    .CLK(clk));
 sky130_fd_sc_hd__dfxtp_2 _071_ (.D(idle_next),
    .Q(_066_),
    .CLK(clk));
 sky130_fd_sc_hd__dfxtp_1 _072_ (.D(_031_),
    .Q(m_axis_tvalid),
    .CLK(clk));
 sky130_fd_sc_hd__dfxtp_1 _073_ (.D(_040_),
    .Q(m_axis_tdata[0]),
    .CLK(clk));
 sky130_fd_sc_hd__dfxtp_1 _074_ (.D(_038_),
    .Q(m_axis_tdata[1]),
    .CLK(clk));
 sky130_fd_sc_hd__dfxtp_1 _075_ (.D(_022_),
    .Q(m_axis_tdata[2]),
    .CLK(clk));
 sky130_fd_sc_hd__dfxtp_1 _076_ (.D(_065_),
    .Q(m_axis_tdata[3]),
    .CLK(clk));
 sky130_fd_sc_hd__dfxtp_1 _077_ (.D(_021_),
    .Q(m_axis_tdata[4]),
    .CLK(clk));
 sky130_fd_sc_hd__dfxtp_1 _078_ (.D(_053_),
    .Q(m_axis_tdata[5]),
    .CLK(clk));
 sky130_fd_sc_hd__dfxtp_1 _079_ (.D(_013_),
    .Q(m_axis_tdata[6]),
    .CLK(clk));
 sky130_fd_sc_hd__dfxtp_1 _080_ (.D(_012_),
    .Q(m_axis_tdata[7]),
    .CLK(clk));
 sky130_fd_sc_hd__dfxtp_1 _081_ (.D(_057_),
    .Q(m_axis_tlast),
    .CLK(clk));
 sky130_fd_sc_hd__dfxtp_1 _082_ (.D(_011_),
    .Q(m_axis_tuser[0]),
    .CLK(clk));
 sky130_fd_sc_hd__nand4_1 \g_id[1].u_id.u  (.A(m_axis_tready),
    .B(_066_),
    .C(s_axis_tvalid[1]),
    .D(_059_),
    .Y(_044_));
 sky130_fd_sc_hd__nand4_1 \g_id[2].u_id.u  (.A(_066_),
    .B(m_axis_tready),
    .C(s_axis_tvalid[2]),
    .D(_001_),
    .Y(_000_));
 sky130_fd_sc_hd__nand4_1 \g_id[3].u_id.u  (.A(_066_),
    .B(m_axis_tready),
    .C(s_axis_tvalid[3]),
    .D(_032_),
    .Y(_014_));
 sky130_fd_sc_hd__a211oi_1 \g_lock[0].u_l.u  (.A1(s_axis_tready[0]),
    .A2(s_axis_tlast[0]),
    .B1(rst),
    .C1(_058_),
    .Y(_019_));
 sky130_fd_sc_hd__nor2_1 \g_lock[0].u_nlt.u  (.A(_018_),
    .B(s_axis_tready[0]),
    .Y(_058_));
 sky130_fd_sc_hd__a211oi_1 \g_lock[1].u_l.u  (.A1(s_axis_tready[1]),
    .A2(s_axis_tlast[1]),
    .B1(rst),
    .C1(_056_),
    .Y(_029_));
 sky130_fd_sc_hd__nor2_1 \g_lock[1].u_nlt.u  (.A(_028_),
    .B(s_axis_tready[1]),
    .Y(_056_));
 sky130_fd_sc_hd__a211oi_1 \g_lock[2].u_l.u  (.A1(s_axis_tready[2]),
    .A2(s_axis_tlast[2]),
    .B1(rst),
    .C1(_055_),
    .Y(_037_));
 sky130_fd_sc_hd__nor2_1 \g_lock[2].u_nlt.u  (.A(_036_),
    .B(s_axis_tready[2]),
    .Y(_055_));
 sky130_fd_sc_hd__a211oi_1 \g_lock[3].u_l.u  (.A1(s_axis_tready[3]),
    .A2(s_axis_tlast[3]),
    .B1(rst),
    .C1(_054_),
    .Y(_047_));
 sky130_fd_sc_hd__nor2_1 \g_lock[3].u_nlt.u  (.A(_046_),
    .B(s_axis_tready[3]),
    .Y(_054_));
 sky130_fd_sc_hd__nand3_1 \g_pay[0].u_p.u  (.A(_052_),
    .B(_051_),
    .C(_050_),
    .Y(_040_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[0].u_pa.u  (.A1(s_axis_tready[0]),
    .A2(s_axis_tdata[0]),
    .B1(s_axis_tready[1]),
    .B2(s_axis_tdata[8]),
    .Y(_052_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[0].u_pb.u  (.A1(s_axis_tready[2]),
    .A2(s_axis_tdata[16]),
    .B1(s_axis_tready[3]),
    .B2(s_axis_tdata[24]),
    .Y(_051_));
 sky130_fd_sc_hd__nand2_1 \g_pay[0].u_ph.u  (.A(_039_),
    .B(m_axis_tdata[0]),
    .Y(_050_));
 sky130_fd_sc_hd__nand3_1 \g_pay[1].u_p.u  (.A(_043_),
    .B(_042_),
    .C(_041_),
    .Y(_038_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[1].u_pa.u  (.A1(s_axis_tready[0]),
    .A2(s_axis_tdata[1]),
    .B1(s_axis_tready[1]),
    .B2(s_axis_tdata[9]),
    .Y(_043_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[1].u_pb.u  (.A1(s_axis_tready[2]),
    .A2(s_axis_tdata[17]),
    .B1(s_axis_tready[3]),
    .B2(s_axis_tdata[25]),
    .Y(_042_));
 sky130_fd_sc_hd__nand2_1 \g_pay[1].u_ph.u  (.A(_039_),
    .B(m_axis_tdata[1]),
    .Y(_041_));
 sky130_fd_sc_hd__nand3_1 \g_pay[2].u_p.u  (.A(_035_),
    .B(_034_),
    .C(_033_),
    .Y(_022_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[2].u_pa.u  (.A1(s_axis_tready[0]),
    .A2(s_axis_tdata[2]),
    .B1(s_axis_tready[1]),
    .B2(s_axis_tdata[10]),
    .Y(_035_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[2].u_pb.u  (.A1(s_axis_tready[2]),
    .A2(s_axis_tdata[18]),
    .B1(s_axis_tready[3]),
    .B2(s_axis_tdata[26]),
    .Y(_034_));
 sky130_fd_sc_hd__nand2_1 \g_pay[2].u_ph.u  (.A(_039_),
    .B(m_axis_tdata[2]),
    .Y(_033_));
 sky130_fd_sc_hd__nand3_1 \g_pay[3].u_p.u  (.A(_025_),
    .B(_024_),
    .C(_023_),
    .Y(_065_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[3].u_pa.u  (.A1(s_axis_tready[0]),
    .A2(s_axis_tdata[3]),
    .B1(s_axis_tready[1]),
    .B2(s_axis_tdata[11]),
    .Y(_025_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[3].u_pb.u  (.A1(s_axis_tready[2]),
    .A2(s_axis_tdata[19]),
    .B1(s_axis_tready[3]),
    .B2(s_axis_tdata[27]),
    .Y(_024_));
 sky130_fd_sc_hd__nand2_1 \g_pay[3].u_ph.u  (.A(_039_),
    .B(m_axis_tdata[3]),
    .Y(_023_));
 sky130_fd_sc_hd__nand3_1 \g_pay[4].u_p.u  (.A(_017_),
    .B(_016_),
    .C(_015_),
    .Y(_021_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[4].u_pa.u  (.A1(s_axis_tready[0]),
    .A2(s_axis_tdata[4]),
    .B1(s_axis_tready[1]),
    .B2(s_axis_tdata[12]),
    .Y(_017_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[4].u_pb.u  (.A1(s_axis_tready[2]),
    .A2(s_axis_tdata[20]),
    .B1(s_axis_tready[3]),
    .B2(s_axis_tdata[28]),
    .Y(_016_));
 sky130_fd_sc_hd__nand2_1 \g_pay[4].u_ph.u  (.A(_039_),
    .B(m_axis_tdata[4]),
    .Y(_015_));
 sky130_fd_sc_hd__nand3_1 \g_pay[5].u_p.u  (.A(_007_),
    .B(_006_),
    .C(_005_),
    .Y(_053_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[5].u_pa.u  (.A1(s_axis_tready[0]),
    .A2(s_axis_tdata[5]),
    .B1(s_axis_tready[1]),
    .B2(s_axis_tdata[13]),
    .Y(_007_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[5].u_pb.u  (.A1(s_axis_tready[2]),
    .A2(s_axis_tdata[21]),
    .B1(s_axis_tready[3]),
    .B2(s_axis_tdata[29]),
    .Y(_006_));
 sky130_fd_sc_hd__nand2_1 \g_pay[5].u_ph.u  (.A(_039_),
    .B(m_axis_tdata[5]),
    .Y(_005_));
 sky130_fd_sc_hd__nand3_1 \g_pay[6].u_p.u  (.A(_063_),
    .B(_062_),
    .C(_061_),
    .Y(_013_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[6].u_pa.u  (.A1(s_axis_tready[0]),
    .A2(s_axis_tdata[6]),
    .B1(s_axis_tready[1]),
    .B2(s_axis_tdata[14]),
    .Y(_063_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[6].u_pb.u  (.A1(s_axis_tready[2]),
    .A2(s_axis_tdata[22]),
    .B1(s_axis_tready[3]),
    .B2(s_axis_tdata[30]),
    .Y(_062_));
 sky130_fd_sc_hd__nand2_1 \g_pay[6].u_ph.u  (.A(_039_),
    .B(m_axis_tdata[6]),
    .Y(_061_));
 sky130_fd_sc_hd__nand3_1 \g_pay[7].u_p.u  (.A(_049_),
    .B(_048_),
    .C(_045_),
    .Y(_012_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[7].u_pa.u  (.A1(s_axis_tready[0]),
    .A2(s_axis_tdata[7]),
    .B1(s_axis_tready[1]),
    .B2(s_axis_tdata[15]),
    .Y(_049_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[7].u_pb.u  (.A1(s_axis_tready[2]),
    .A2(s_axis_tdata[23]),
    .B1(s_axis_tready[3]),
    .B2(s_axis_tdata[31]),
    .Y(_048_));
 sky130_fd_sc_hd__nand2_1 \g_pay[7].u_ph.u  (.A(_039_),
    .B(m_axis_tdata[7]),
    .Y(_045_));
 sky130_fd_sc_hd__nand3_1 \g_pay[8].u_p.u  (.A(_030_),
    .B(_027_),
    .C(_026_),
    .Y(_057_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[8].u_pa.u  (.A1(s_axis_tready[0]),
    .A2(s_axis_tlast[0]),
    .B1(s_axis_tready[1]),
    .B2(s_axis_tlast[1]),
    .Y(_030_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[8].u_pb.u  (.A1(s_axis_tready[2]),
    .A2(s_axis_tlast[2]),
    .B1(s_axis_tready[3]),
    .B2(s_axis_tlast[3]),
    .Y(_027_));
 sky130_fd_sc_hd__nand2_1 \g_pay[8].u_ph.u  (.A(_039_),
    .B(m_axis_tlast),
    .Y(_026_));
 sky130_fd_sc_hd__nand3_1 \g_pay[9].u_p.u  (.A(_009_),
    .B(_008_),
    .C(_004_),
    .Y(_011_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[9].u_pa.u  (.A1(s_axis_tready[0]),
    .A2(s_axis_tuser[0]),
    .B1(s_axis_tready[1]),
    .B2(s_axis_tuser[1]),
    .Y(_009_));
 sky130_fd_sc_hd__a22oi_1 \g_pay[9].u_pb.u  (.A1(s_axis_tready[2]),
    .A2(s_axis_tuser[2]),
    .B1(s_axis_tready[3]),
    .B2(s_axis_tuser[3]),
    .Y(_008_));
 sky130_fd_sc_hd__nand2_1 \g_pay[9].u_ph.u  (.A(_039_),
    .B(m_axis_tuser[0]),
    .Y(_004_));
 sky130_fd_sc_hd__nand3_1 \g_take[0].u_lk.u  (.A(_018_),
    .B(m_axis_tready),
    .C(s_axis_tvalid[0]),
    .Y(_002_));
 sky130_fd_sc_hd__nand2_4 \g_take[0].u_tk.u  (.A(_002_),
    .B(_064_),
    .Y(s_axis_tready[0]));
 sky130_fd_sc_hd__nand3_1 \g_take[1].u_lk.u  (.A(_028_),
    .B(m_axis_tready),
    .C(s_axis_tvalid[1]),
    .Y(_010_));
 sky130_fd_sc_hd__nand2_4 \g_take[1].u_tk.u  (.A(_044_),
    .B(_010_),
    .Y(s_axis_tready[1]));
 sky130_fd_sc_hd__nand3_1 \g_take[2].u_lk.u  (.A(_036_),
    .B(m_axis_tready),
    .C(s_axis_tvalid[2]),
    .Y(_060_));
 sky130_fd_sc_hd__nand2_4 \g_take[2].u_tk.u  (.A(_060_),
    .B(_000_),
    .Y(s_axis_tready[2]));
 sky130_fd_sc_hd__nand3_1 \g_take[3].u_lk.u  (.A(_046_),
    .B(m_axis_tready),
    .C(s_axis_tvalid[3]),
    .Y(_003_));
 sky130_fd_sc_hd__nand2_4 \g_take[3].u_tk.u  (.A(_003_),
    .B(_014_),
    .Y(s_axis_tready[3]));
 sky130_fd_sc_hd__nand2_1 tie_g0 (.A(rst),
    .B(tie_rstb_n1),
    .Y(m_axis_tkeep[0]));
 sky130_fd_sc_hd__nor2_1 tie_g1 (.A(rst),
    .B(tie_rstb_n1),
    .Y(m_axis_tdest[0]));
 sky130_fd_sc_hd__nor2_1 tie_g10 (.A(rst),
    .B(tie_rstb_n1),
    .Y(m_axis_tid[1]));
 sky130_fd_sc_hd__nor2_1 tie_g11 (.A(rst),
    .B(tie_rstb_n1),
    .Y(m_axis_tid[2]));
 sky130_fd_sc_hd__nor2_1 tie_g12 (.A(rst),
    .B(tie_rstb_n1),
    .Y(m_axis_tid[3]));
 sky130_fd_sc_hd__nor2_1 tie_g13 (.A(rst),
    .B(tie_rstb_n1),
    .Y(m_axis_tid[4]));
 sky130_fd_sc_hd__nor2_1 tie_g14 (.A(rst),
    .B(tie_rstb_n1),
    .Y(m_axis_tid[5]));
 sky130_fd_sc_hd__nor2_1 tie_g15 (.A(rst),
    .B(tie_rstb_n1),
    .Y(m_axis_tid[6]));
 sky130_fd_sc_hd__nor2_1 tie_g16 (.A(rst),
    .B(tie_rstb_n1),
    .Y(m_axis_tid[7]));
 sky130_fd_sc_hd__nor2_1 tie_g17 (.A(rst),
    .B(tie_rstb_n1),
    .Y(m_axis_tid[8]));
 sky130_fd_sc_hd__nor2_1 tie_g18 (.A(rst),
    .B(tie_rstb_n1),
    .Y(m_axis_tid[9]));
 sky130_fd_sc_hd__nor2_1 tie_g2 (.A(rst),
    .B(tie_rstb_n1),
    .Y(m_axis_tdest[1]));
 sky130_fd_sc_hd__nor2_1 tie_g3 (.A(rst),
    .B(tie_rstb_n1),
    .Y(m_axis_tdest[2]));
 sky130_fd_sc_hd__nor2_1 tie_g4 (.A(rst),
    .B(tie_rstb_n1),
    .Y(m_axis_tdest[3]));
 sky130_fd_sc_hd__nor2_1 tie_g5 (.A(rst),
    .B(tie_rstb_n1),
    .Y(m_axis_tdest[4]));
 sky130_fd_sc_hd__nor2_1 tie_g6 (.A(rst),
    .B(tie_rstb_n1),
    .Y(m_axis_tdest[5]));
 sky130_fd_sc_hd__nor2_1 tie_g7 (.A(rst),
    .B(tie_rstb_n1),
    .Y(m_axis_tdest[6]));
 sky130_fd_sc_hd__nor2_1 tie_g8 (.A(rst),
    .B(tie_rstb_n1),
    .Y(m_axis_tdest[7]));
 sky130_fd_sc_hd__nor2_1 tie_g9 (.A(rst),
    .B(tie_rstb_n1),
    .Y(m_axis_tid[0]));
 sky130_fd_sc_hd__inv_1 tie_rstb (.A(rst),
    .Y(tie_rstb_n1));
 sky130_fd_sc_hd__nor2_2 \u_hold.u  (.A(m_axis_tready),
    .B(rst),
    .Y(_039_));
 sky130_fd_sc_hd__nand3_1 \u_id0.u  (.A(_066_),
    .B(m_axis_tready),
    .C(s_axis_tvalid[0]),
    .Y(_064_));
 sky130_fd_sc_hd__nand4_1 \u_idle.u  (.A(rst_n),
    .B(nl01),
    .C(nl23),
    .D(ik_n),
    .Y(idle_next));
 sky130_fd_sc_hd__o21ai_1 \u_ik.u  (.A1(notv),
    .A2(_039_),
    .B1(_066_),
    .Y(ik_n));
 sky130_fd_sc_hd__a22oi_1 \u_nl01.u  (.A1(s_axis_tready[0]),
    .A2(s_axis_tlast[0]),
    .B1(s_axis_tready[1]),
    .B2(s_axis_tlast[1]),
    .Y(nl01));
 sky130_fd_sc_hd__a22oi_1 \u_nl23.u  (.A1(s_axis_tready[2]),
    .A2(s_axis_tlast[2]),
    .B1(s_axis_tready[3]),
    .B2(s_axis_tlast[3]),
    .Y(nl23));
 sky130_fd_sc_hd__nor4_1 \u_notv.u  (.A(s_axis_tvalid[0]),
    .B(s_axis_tvalid[1]),
    .C(s_axis_tvalid[2]),
    .D(s_axis_tvalid[3]),
    .Y(notv));
 sky130_fd_sc_hd__inv_1 \u_pri1.u  (.A(s_axis_tvalid[0]),
    .Y(_059_));
 sky130_fd_sc_hd__nor2_1 \u_pri2.u  (.A(s_axis_tvalid[0]),
    .B(s_axis_tvalid[1]),
    .Y(_001_));
 sky130_fd_sc_hd__nor3_1 \u_pri3.u  (.A(s_axis_tvalid[0]),
    .B(s_axis_tvalid[1]),
    .C(s_axis_tvalid[2]),
    .Y(_032_));
 sky130_fd_sc_hd__inv_1 \u_rstn.u  (.A(rst),
    .Y(rst_n));
 sky130_fd_sc_hd__nor2_1 \u_t01.u  (.A(s_axis_tready[0]),
    .B(s_axis_tready[1]),
    .Y(t01_n));
 sky130_fd_sc_hd__nor2_1 \u_t23.u  (.A(s_axis_tready[2]),
    .B(s_axis_tready[3]),
    .Y(t23_n));
 sky130_fd_sc_hd__nand3_1 \u_v.u  (.A(t01_n),
    .B(t23_n),
    .C(_020_),
    .Y(_031_));
 sky130_fd_sc_hd__nand2_1 \u_vh.u  (.A(m_axis_tvalid),
    .B(_039_),
    .Y(_020_));
endmodule
