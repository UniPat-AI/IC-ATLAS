                                                                                         
                                                                                             
                                                                                     
module aes_sbox_dual(x, dec, y);
  input [7:0] x;
  wire [7:0] x;
  input dec;
  wire dec;
  output [7:0] y;
  wire [7:0] y;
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
  wire _067_;
  wire _068_;
  wire _069_;
  wire _070_;
  wire _071_;
  wire _072_;
  wire _073_;
  wire _074_;
  wire _075_;
  wire _076_;
  wire _077_;
  wire _078_;
  wire _079_;
  wire _080_;
  wire _081_;
  wire _082_;
  wire _083_;
  wire _084_;
  wire _085_;
  wire _086_;
  wire _087_;
  wire _088_;
  wire _089_;
  wire _090_;
  wire _091_;
  wire _092_;
  wire _093_;
  wire _094_;
  wire _095_;
  wire _096_;
  wire _097_;
  wire _098_;
  wire _099_;
  wire _100_;
  wire _101_;
  wire _102_;
  wire _103_;
  wire _104_;
  wire _105_;
  wire _106_;
  wire _107_;
  wire _108_;
  wire _109_;
  wire _110_;
  wire _111_;
  wire _112_;
  wire _113_;
  wire _114_;
  wire _115_;
  wire _116_;
  wire _117_;
  wire _118_;
  wire _119_;
  wire _120_;
  wire _121_;
  wire _122_;
  wire _123_;
  wire _124_;
  wire _125_;
  wire _126_;
  wire _127_;
  wire _128_;
  wire _129_;
  wire _130_;
  wire _131_;
  wire _132_;
  wire _133_;
  wire _134_;
  wire _135_;
  wire _136_;
  wire _137_;
  wire _138_;
  wire _139_;
  wire _140_;
  wire _141_;
  wire _142_;
  wire _143_;
  wire _144_;
  wire _145_;
  wire _146_;
  wire _147_;
  wire _148_;
  wire _149_;
  wire _150_;
  wire _151_;
  wire _152_;
  wire _153_;
  wire _154_;
  wire _155_;
  wire _156_;
  wire _157_;
  wire _158_;
  wire _159_;
  wire _160_;
  wire _161_;
  wire _162_;
  wire _163_;
  wire _164_;
  wire _165_;
  wire _166_;
  wire _167_;
  wire _168_;
  wire _169_;
  wire _170_;
  wire _171_;
  wire _172_;
  wire _173_;
  wire _174_;
  wire _175_;
  wire _176_;
  wire _177_;
  wire _178_;
  wire _179_;
  wire _180_;
  wire _181_;
  wire _182_;
  wire _183_;
  wire [3:0] \gi.d ;
  wire [3:0] \gi.di ;
  reg [3:0] \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279  [15:0];
  initial begin
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [0] = 4'h0;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [1] = 4'h1;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [2] = 4'h9;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [3] = 4'he;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [4] = 4'hd;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [5] = 4'hb;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [6] = 4'h7;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [7] = 4'h6;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [8] = 4'hf;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [9] = 4'h2;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [10] = 4'hc;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [11] = 4'h5;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [12] = 4'ha;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [13] = 4'h4;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [14] = 4'h3;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [15] = 4'h8;
  end
  assign \gi.di  = \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [\gi.d ];
  sky130_fd_sc_hd__xor2_1 _184_ (
    .A(_036_),
    .B(_068_),
    .X(_085_)
  );
  sky130_fd_sc_hd__clkinv_1 _185_ (
    .A(_078_),
    .Y(_086_)
  );
  sky130_fd_sc_hd__nor2_1 _186_ (
    .A(_015_),
    .B(_086_),
    .Y(_087_)
  );
  sky130_fd_sc_hd__nand2_1 _187_ (
    .A(_086_),
    .B(_015_),
    .Y(_088_)
  );
  sky130_fd_sc_hd__nand3b_1 _188_ (
    .A_N(_087_),
    .B(dec),
    .C(_088_),
    .Y(_089_)
  );
  sky130_fd_sc_hd__o21ai_0 _189_ (
    .A1(dec),
    .A2(_058_),
    .B1(_089_),
    .Y(_090_)
  );
  sky130_fd_sc_hd__xnor2_1 _190_ (
    .A(_085_),
    .B(_090_),
    .Y(y[3])
  );
  sky130_fd_sc_hd__xnor2_1 _191_ (
    .A(_078_),
    .B(_026_),
    .Y(_091_)
  );
  sky130_fd_sc_hd__clkinv_1 _192_ (
    .A(_091_),
    .Y(_092_)
  );
  sky130_fd_sc_hd__xnor2_1 _193_ (
    .A(_036_),
    .B(_080_),
    .Y(_093_)
  );
  sky130_fd_sc_hd__nand2_1 _194_ (
    .A(_093_),
    .B(_143_),
    .Y(_094_)
  );
  sky130_fd_sc_hd__xor2_1 _195_ (
    .A(_092_),
    .B(_094_),
    .X(y[2])
  );
  sky130_fd_sc_hd__xnor2_1 _196_ (
    .A(_051_),
    .B(_078_),
    .Y(_095_)
  );
  sky130_fd_sc_hd__nand2_1 _197_ (
    .A(_095_),
    .B(dec),
    .Y(_096_)
  );
  sky130_fd_sc_hd__xor2_1 _198_ (
    .A(_080_),
    .B(_085_),
    .X(_097_)
  );
  sky130_fd_sc_hd__xor2_1 _199_ (
    .A(_096_),
    .B(_097_),
    .X(y[1])
  );
  sky130_fd_sc_hd__nand2_1 _200_ (
    .A(_082_),
    .B(_078_),
    .Y(_098_)
  );
  sky130_fd_sc_hd__a21oi_1 _201_ (
    .A1(_081_),
    .A2(_086_),
    .B1(dec),
    .Y(_099_)
  );
  sky130_fd_sc_hd__nand2_1 _202_ (
    .A(_044_),
    .B(dec),
    .Y(_100_)
  );
  sky130_fd_sc_hd__o22ai_1 _203_ (
    .A1(_100_),
    .A2(_095_),
    .B1(_044_),
    .B2(_096_),
    .Y(_101_)
  );
  sky130_fd_sc_hd__a21oi_1 _204_ (
    .A1(_098_),
    .A2(_099_),
    .B1(_101_),
    .Y(y[0])
  );
  sky130_fd_sc_hd__nor2_1 _205_ (
    .A(_128_),
    .B(_173_),
    .Y(_102_)
  );
  sky130_fd_sc_hd__nor2_1 _206_ (
    .A(x[5]),
    .B(_140_),
    .Y(_103_)
  );
  sky130_fd_sc_hd__nand2_1 _207_ (
    .A(_157_),
    .B(_168_),
    .Y(_104_)
  );
  sky130_fd_sc_hd__xor2_1 _208_ (
    .A(_103_),
    .B(_104_),
    .X(_105_)
  );
  sky130_fd_sc_hd__nand2_1 _209_ (
    .A(_132_),
    .B(_150_),
    .Y(_106_)
  );
  sky130_fd_sc_hd__xnor2_1 _210_ (
    .A(_105_),
    .B(_106_),
    .Y(_107_)
  );
  sky130_fd_sc_hd__xor2_1 _211_ (
    .A(_102_),
    .B(_107_),
    .X(\gi.d [3])
  );
  sky130_fd_sc_hd__a22oi_1 _212_ (
    .A1(dec),
    .A2(_027_),
    .B1(_092_),
    .B2(_060_),
    .Y(_108_)
  );
  sky130_fd_sc_hd__nand3_1 _213_ (
    .A(_091_),
    .B(_143_),
    .C(_059_),
    .Y(_109_)
  );
  sky130_fd_sc_hd__nand2_1 _214_ (
    .A(_108_),
    .B(_109_),
    .Y(_110_)
  );
  sky130_fd_sc_hd__xor2_1 _215_ (
    .A(_068_),
    .B(_110_),
    .X(y[7])
  );
  sky130_fd_sc_hd__clkinv_1 _216_ (
    .A(x[1]),
    .Y(_111_)
  );
  sky130_fd_sc_hd__xnor2_1 _217_ (
    .A(x[7]),
    .B(x[2]),
    .Y(_112_)
  );
  sky130_fd_sc_hd__xor2_1 _218_ (
    .A(_111_),
    .B(_112_),
    .X(_113_)
  );
  sky130_fd_sc_hd__xnor2_1 _219_ (
    .A(x[4]),
    .B(x[3]),
    .Y(_114_)
  );
  sky130_fd_sc_hd__xor2_1 _220_ (
    .A(x[5]),
    .B(x[0]),
    .X(_115_)
  );
  sky130_fd_sc_hd__xor2_1 _221_ (
    .A(x[6]),
    .B(_115_),
    .X(_116_)
  );
  sky130_fd_sc_hd__xor2_1 _222_ (
    .A(_114_),
    .B(_116_),
    .X(_117_)
  );
  sky130_fd_sc_hd__or2_2 _223_ (
    .A(_113_),
    .B(_117_),
    .X(_118_)
  );
  sky130_fd_sc_hd__nand2_1 _224_ (
    .A(_117_),
    .B(_113_),
    .Y(_119_)
  );
  sky130_fd_sc_hd__nand2_1 _225_ (
    .A(_118_),
    .B(_119_),
    .Y(_120_)
  );
  sky130_fd_sc_hd__clkinv_1 _226_ (
    .A(_120_),
    .Y(_121_)
  );
  sky130_fd_sc_hd__clkinv_1 _227_ (
    .A(_114_),
    .Y(_122_)
  );
  sky130_fd_sc_hd__xnor2_1 _228_ (
    .A(x[5]),
    .B(x[2]),
    .Y(_123_)
  );
  sky130_fd_sc_hd__nand2_1 _229_ (
    .A(_123_),
    .B(dec),
    .Y(_124_)
  );
  sky130_fd_sc_hd__o21ai_0 _230_ (
    .A1(dec),
    .A2(_122_),
    .B1(_124_),
    .Y(_125_)
  );
  sky130_fd_sc_hd__or2_2 _231_ (
    .A(x[1]),
    .B(_125_),
    .X(_126_)
  );
  sky130_fd_sc_hd__nand2_1 _232_ (
    .A(_125_),
    .B(x[1]),
    .Y(_127_)
  );
  sky130_fd_sc_hd__nand2_1 _233_ (
    .A(_126_),
    .B(_127_),
    .Y(_128_)
  );
  sky130_fd_sc_hd__nand2_1 _234_ (
    .A(_121_),
    .B(_128_),
    .Y(_129_)
  );
  sky130_fd_sc_hd__clkinv_1 _235_ (
    .A(_128_),
    .Y(_130_)
  );
  sky130_fd_sc_hd__nand2_1 _236_ (
    .A(_120_),
    .B(_130_),
    .Y(_131_)
  );
  sky130_fd_sc_hd__nand2_1 _237_ (
    .A(_129_),
    .B(_131_),
    .Y(_132_)
  );
  sky130_fd_sc_hd__xor2_1 _238_ (
    .A(x[2]),
    .B(x[4]),
    .X(_133_)
  );
  sky130_fd_sc_hd__xnor2_1 _239_ (
    .A(x[3]),
    .B(x[1]),
    .Y(_134_)
  );
  sky130_fd_sc_hd__xnor2_1 _240_ (
    .A(x[5]),
    .B(x[7]),
    .Y(_135_)
  );
  sky130_fd_sc_hd__nand2_1 _241_ (
    .A(_135_),
    .B(dec),
    .Y(_136_)
  );
  sky130_fd_sc_hd__o21ai_0 _242_ (
    .A1(dec),
    .A2(_134_),
    .B1(_136_),
    .Y(_137_)
  );
  sky130_fd_sc_hd__or2_2 _243_ (
    .A(_133_),
    .B(_137_),
    .X(_138_)
  );
  sky130_fd_sc_hd__nand2_1 _244_ (
    .A(_137_),
    .B(_133_),
    .Y(_139_)
  );
  sky130_fd_sc_hd__nand2_1 _245_ (
    .A(_138_),
    .B(_139_),
    .Y(_140_)
  );
  sky130_fd_sc_hd__clkinv_1 _246_ (
    .A(_140_),
    .Y(_141_)
  );
  sky130_fd_sc_hd__nand2_1 _247_ (
    .A(_132_),
    .B(_141_),
    .Y(_142_)
  );
  sky130_fd_sc_hd__clkinv_1 _248_ (
    .A(dec),
    .Y(_143_)
  );
  sky130_fd_sc_hd__nand2_1 _249_ (
    .A(_122_),
    .B(_111_),
    .Y(_144_)
  );
  sky130_fd_sc_hd__nand2_1 _250_ (
    .A(_114_),
    .B(x[1]),
    .Y(_145_)
  );
  sky130_fd_sc_hd__nand3_1 _251_ (
    .A(_144_),
    .B(_143_),
    .C(_145_),
    .Y(_146_)
  );
  sky130_fd_sc_hd__o21ai_0 _252_ (
    .A1(_143_),
    .A2(x[6]),
    .B1(_146_),
    .Y(_147_)
  );
  sky130_fd_sc_hd__or2_2 _253_ (
    .A(_135_),
    .B(_147_),
    .X(_148_)
  );
  sky130_fd_sc_hd__nand2_1 _254_ (
    .A(_147_),
    .B(_135_),
    .Y(_149_)
  );
  sky130_fd_sc_hd__nand2_1 _255_ (
    .A(_148_),
    .B(_149_),
    .Y(_150_)
  );
  sky130_fd_sc_hd__nand2_1 _256_ (
    .A(_150_),
    .B(_130_),
    .Y(_151_)
  );
  sky130_fd_sc_hd__clkinv_1 _257_ (
    .A(_112_),
    .Y(_152_)
  );
  sky130_fd_sc_hd__nand2_1 _258_ (
    .A(_143_),
    .B(x[3]),
    .Y(_153_)
  );
  sky130_fd_sc_hd__o21ai_0 _259_ (
    .A1(_143_),
    .A2(_116_),
    .B1(_153_),
    .Y(_154_)
  );
  sky130_fd_sc_hd__or2_2 _260_ (
    .A(_152_),
    .B(_154_),
    .X(_155_)
  );
  sky130_fd_sc_hd__nand2_1 _261_ (
    .A(_154_),
    .B(_152_),
    .Y(_156_)
  );
  sky130_fd_sc_hd__nand2_1 _262_ (
    .A(_155_),
    .B(_156_),
    .Y(_157_)
  );
  sky130_fd_sc_hd__clkinv_1 _263_ (
    .A(_157_),
    .Y(_158_)
  );
  sky130_fd_sc_hd__xor2_1 _264_ (
    .A(x[4]),
    .B(_112_),
    .X(_159_)
  );
  sky130_fd_sc_hd__nor2_1 _265_ (
    .A(dec),
    .B(x[5]),
    .Y(_160_)
  );
  sky130_fd_sc_hd__a21oi_1 _266_ (
    .A1(_159_),
    .A2(dec),
    .B1(_160_),
    .Y(_161_)
  );
  sky130_fd_sc_hd__nand2_1 _267_ (
    .A(_158_),
    .B(_161_),
    .Y(_162_)
  );
  sky130_fd_sc_hd__xnor2_1 _268_ (
    .A(_151_),
    .B(_162_),
    .Y(_163_)
  );
  sky130_fd_sc_hd__xnor2_1 _269_ (
    .A(x[6]),
    .B(_123_),
    .Y(_164_)
  );
  sky130_fd_sc_hd__or2_2 _270_ (
    .A(_153_),
    .B(_164_),
    .X(_165_)
  );
  sky130_fd_sc_hd__nand3b_1 _271_ (
    .A_N(x[3]),
    .B(_164_),
    .C(_143_),
    .Y(_166_)
  );
  sky130_fd_sc_hd__nand2_1 _272_ (
    .A(_134_),
    .B(dec),
    .Y(_167_)
  );
  sky130_fd_sc_hd__nand3_1 _273_ (
    .A(_165_),
    .B(_166_),
    .C(_167_),
    .Y(_168_)
  );
  sky130_fd_sc_hd__clkinv_1 _274_ (
    .A(_168_),
    .Y(_169_)
  );
  sky130_fd_sc_hd__clkinv_1 _275_ (
    .A(_117_),
    .Y(_170_)
  );
  sky130_fd_sc_hd__xor2_1 _276_ (
    .A(x[1]),
    .B(_115_),
    .X(_171_)
  );
  sky130_fd_sc_hd__nand2_1 _277_ (
    .A(_171_),
    .B(_143_),
    .Y(_172_)
  );
  sky130_fd_sc_hd__o21ai_0 _278_ (
    .A1(_143_),
    .A2(_170_),
    .B1(_172_),
    .Y(_173_)
  );
  sky130_fd_sc_hd__xor2_1 _279_ (
    .A(_150_),
    .B(_173_),
    .X(_174_)
  );
  sky130_fd_sc_hd__nor2_1 _280_ (
    .A(_169_),
    .B(_174_),
    .Y(_175_)
  );
  sky130_fd_sc_hd__xnor2_1 _281_ (
    .A(_163_),
    .B(_175_),
    .Y(_176_)
  );
  sky130_fd_sc_hd__xor2_1 _282_ (
    .A(_142_),
    .B(_176_),
    .X(\gi.d [2])
  );
  sky130_fd_sc_hd__nand2_1 _283_ (
    .A(_130_),
    .B(_140_),
    .Y(_177_)
  );
  sky130_fd_sc_hd__xor2_1 _284_ (
    .A(_140_),
    .B(_150_),
    .X(_178_)
  );
  sky130_fd_sc_hd__nand2_1 _285_ (
    .A(_178_),
    .B(_169_),
    .Y(_179_)
  );
  sky130_fd_sc_hd__xor2_1 _286_ (
    .A(_177_),
    .B(_179_),
    .X(_180_)
  );
  sky130_fd_sc_hd__nand2_1 _287_ (
    .A(_174_),
    .B(_161_),
    .Y(_181_)
  );
  sky130_fd_sc_hd__nor2_1 _288_ (
    .A(_157_),
    .B(_132_),
    .Y(_182_)
  );
  sky130_fd_sc_hd__xor2_1 _289_ (
    .A(_181_),
    .B(_182_),
    .X(_183_)
  );
  sky130_fd_sc_hd__xor2_1 _290_ (
    .A(_180_),
    .B(_183_),
    .X(\gi.d [1])
  );
  sky130_fd_sc_hd__nand2_1 _291_ (
    .A(_168_),
    .B(_141_),
    .Y(_000_)
  );
  sky130_fd_sc_hd__clkinv_1 _292_ (
    .A(_150_),
    .Y(_001_)
  );
  sky130_fd_sc_hd__nand2_1 _293_ (
    .A(_001_),
    .B(_161_),
    .Y(_002_)
  );
  sky130_fd_sc_hd__xnor2_1 _294_ (
    .A(_000_),
    .B(_002_),
    .Y(_003_)
  );
  sky130_fd_sc_hd__nor2_1 _295_ (
    .A(_130_),
    .B(_157_),
    .Y(_004_)
  );
  sky130_fd_sc_hd__nor2_1 _296_ (
    .A(_173_),
    .B(_120_),
    .Y(_005_)
  );
  sky130_fd_sc_hd__xor2_1 _297_ (
    .A(_004_),
    .B(_005_),
    .X(_006_)
  );
  sky130_fd_sc_hd__xor2_1 _298_ (
    .A(_003_),
    .B(_006_),
    .X(\gi.d [0])
  );
  sky130_fd_sc_hd__nand2_1 _299_ (
    .A(_168_),
    .B(\gi.di [1]),
    .Y(_007_)
  );
  sky130_fd_sc_hd__nand2_1 _300_ (
    .A(_161_),
    .B(\gi.di [2]),
    .Y(_008_)
  );
  sky130_fd_sc_hd__nand2_1 _301_ (
    .A(_128_),
    .B(\gi.di [0]),
    .Y(_009_)
  );
  sky130_fd_sc_hd__xor2_1 _302_ (
    .A(_008_),
    .B(_009_),
    .X(_010_)
  );
  sky130_fd_sc_hd__xor2_1 _303_ (
    .A(_007_),
    .B(_010_),
    .X(_011_)
  );
  sky130_fd_sc_hd__clkinv_1 _304_ (
    .A(\gi.di [3]),
    .Y(_012_)
  );
  sky130_fd_sc_hd__clkinv_1 _305_ (
    .A(_132_),
    .Y(_013_)
  );
  sky130_fd_sc_hd__nor2_1 _306_ (
    .A(_012_),
    .B(_013_),
    .Y(_014_)
  );
  sky130_fd_sc_hd__xnor2_1 _307_ (
    .A(_011_),
    .B(_014_),
    .Y(_015_)
  );
  sky130_fd_sc_hd__clkinv_1 _308_ (
    .A(\gi.di [0]),
    .Y(_016_)
  );
  sky130_fd_sc_hd__nor2_1 _309_ (
    .A(_016_),
    .B(_150_),
    .Y(_017_)
  );
  sky130_fd_sc_hd__clkinv_1 _310_ (
    .A(_017_),
    .Y(_018_)
  );
  sky130_fd_sc_hd__clkinv_1 _311_ (
    .A(\gi.di [1]),
    .Y(_019_)
  );
  sky130_fd_sc_hd__nor2_1 _312_ (
    .A(_019_),
    .B(_140_),
    .Y(_020_)
  );
  sky130_fd_sc_hd__clkinv_1 _313_ (
    .A(\gi.di [2]),
    .Y(_021_)
  );
  sky130_fd_sc_hd__nor2_1 _314_ (
    .A(_021_),
    .B(_157_),
    .Y(_022_)
  );
  sky130_fd_sc_hd__xor2_1 _315_ (
    .A(_020_),
    .B(_022_),
    .X(_023_)
  );
  sky130_fd_sc_hd__nor2_1 _316_ (
    .A(_012_),
    .B(_174_),
    .Y(_024_)
  );
  sky130_fd_sc_hd__xnor2_1 _317_ (
    .A(_023_),
    .B(_024_),
    .Y(_025_)
  );
  sky130_fd_sc_hd__xor2_1 _318_ (
    .A(_018_),
    .B(_025_),
    .X(_026_)
  );
  sky130_fd_sc_hd__xnor2_1 _319_ (
    .A(_015_),
    .B(_026_),
    .Y(_027_)
  );
  sky130_fd_sc_hd__nand2_1 _320_ (
    .A(_168_),
    .B(_012_),
    .Y(_028_)
  );
  sky130_fd_sc_hd__o21ai_0 _321_ (
    .A1(\gi.di [2]),
    .A2(_168_),
    .B1(_028_),
    .Y(_029_)
  );
  sky130_fd_sc_hd__xor2_1 _322_ (
    .A(\gi.di [0]),
    .B(\gi.di [3]),
    .X(_030_)
  );
  sky130_fd_sc_hd__nand2_1 _323_ (
    .A(_161_),
    .B(_030_),
    .Y(_031_)
  );
  sky130_fd_sc_hd__nor2_1 _324_ (
    .A(_021_),
    .B(_128_),
    .Y(_032_)
  );
  sky130_fd_sc_hd__xor2_1 _325_ (
    .A(_031_),
    .B(_032_),
    .X(_033_)
  );
  sky130_fd_sc_hd__xor2_1 _326_ (
    .A(_029_),
    .B(_033_),
    .X(_034_)
  );
  sky130_fd_sc_hd__nand2_1 _327_ (
    .A(_132_),
    .B(\gi.di [1]),
    .Y(_035_)
  );
  sky130_fd_sc_hd__xnor2_1 _328_ (
    .A(_034_),
    .B(_035_),
    .Y(_036_)
  );
  sky130_fd_sc_hd__nor2_1 _329_ (
    .A(_021_),
    .B(_174_),
    .Y(_037_)
  );
  sky130_fd_sc_hd__nand2_1 _330_ (
    .A(_178_),
    .B(\gi.di [3]),
    .Y(_038_)
  );
  sky130_fd_sc_hd__nand2_1 _331_ (
    .A(_141_),
    .B(\gi.di [0]),
    .Y(_039_)
  );
  sky130_fd_sc_hd__nor2_1 _332_ (
    .A(_019_),
    .B(_157_),
    .Y(_040_)
  );
  sky130_fd_sc_hd__xor2_1 _333_ (
    .A(_039_),
    .B(_040_),
    .X(_041_)
  );
  sky130_fd_sc_hd__xor2_1 _334_ (
    .A(_038_),
    .B(_041_),
    .X(_042_)
  );
  sky130_fd_sc_hd__xor2_1 _335_ (
    .A(_037_),
    .B(_042_),
    .X(_043_)
  );
  sky130_fd_sc_hd__xor2_1 _336_ (
    .A(_036_),
    .B(_043_),
    .X(_044_)
  );
  sky130_fd_sc_hd__nor2_1 _337_ (
    .A(_019_),
    .B(_150_),
    .Y(_045_)
  );
  sky130_fd_sc_hd__nor2_1 _338_ (
    .A(_012_),
    .B(_157_),
    .Y(_046_)
  );
  sky130_fd_sc_hd__xor2_1 _339_ (
    .A(_045_),
    .B(_046_),
    .X(_047_)
  );
  sky130_fd_sc_hd__nand2_1 _340_ (
    .A(_141_),
    .B(\gi.di [2]),
    .Y(_048_)
  );
  sky130_fd_sc_hd__nand2_1 _341_ (
    .A(_173_),
    .B(\gi.di [0]),
    .Y(_049_)
  );
  sky130_fd_sc_hd__xor2_1 _342_ (
    .A(_048_),
    .B(_049_),
    .X(_050_)
  );
  sky130_fd_sc_hd__xnor2_1 _343_ (
    .A(_047_),
    .B(_050_),
    .Y(_051_)
  );
  sky130_fd_sc_hd__nor2_1 _344_ (
    .A(_016_),
    .B(_121_),
    .Y(_052_)
  );
  sky130_fd_sc_hd__nand2_1 _345_ (
    .A(_168_),
    .B(\gi.di [2]),
    .Y(_053_)
  );
  sky130_fd_sc_hd__nand2_1 _346_ (
    .A(_161_),
    .B(\gi.di [3]),
    .Y(_054_)
  );
  sky130_fd_sc_hd__nand2_1 _347_ (
    .A(_128_),
    .B(\gi.di [1]),
    .Y(_055_)
  );
  sky130_fd_sc_hd__xnor2_1 _348_ (
    .A(_054_),
    .B(_055_),
    .Y(_056_)
  );
  sky130_fd_sc_hd__xnor2_1 _349_ (
    .A(_053_),
    .B(_056_),
    .Y(_057_)
  );
  sky130_fd_sc_hd__xor2_1 _350_ (
    .A(_052_),
    .B(_057_),
    .X(_058_)
  );
  sky130_fd_sc_hd__xor2_1 _351_ (
    .A(_051_),
    .B(_058_),
    .X(_059_)
  );
  sky130_fd_sc_hd__nor2_1 _352_ (
    .A(dec),
    .B(_059_),
    .Y(_060_)
  );
  sky130_fd_sc_hd__a21oi_1 _353_ (
    .A1(_044_),
    .A2(dec),
    .B1(_060_),
    .Y(_061_)
  );
  sky130_fd_sc_hd__xor2_1 _354_ (
    .A(_027_),
    .B(_061_),
    .X(y[6])
  );
  sky130_fd_sc_hd__nor2_1 _355_ (
    .A(_012_),
    .B(_140_),
    .Y(_062_)
  );
  sky130_fd_sc_hd__nand2_1 _356_ (
    .A(_158_),
    .B(_030_),
    .Y(_063_)
  );
  sky130_fd_sc_hd__xnor2_1 _357_ (
    .A(_062_),
    .B(_063_),
    .Y(_064_)
  );
  sky130_fd_sc_hd__nand2_1 _358_ (
    .A(_178_),
    .B(\gi.di [2]),
    .Y(_065_)
  );
  sky130_fd_sc_hd__nor2_1 _359_ (
    .A(_019_),
    .B(_174_),
    .Y(_066_)
  );
  sky130_fd_sc_hd__xor2_1 _360_ (
    .A(_065_),
    .B(_066_),
    .X(_067_)
  );
  sky130_fd_sc_hd__xor2_1 _361_ (
    .A(_064_),
    .B(_067_),
    .X(_068_)
  );
  sky130_fd_sc_hd__nand2_1 _362_ (
    .A(_128_),
    .B(\gi.di [3]),
    .Y(_069_)
  );
  sky130_fd_sc_hd__nand2_1 _363_ (
    .A(_161_),
    .B(\gi.di [1]),
    .Y(_070_)
  );
  sky130_fd_sc_hd__nand2_1 _364_ (
    .A(_168_),
    .B(_030_),
    .Y(_071_)
  );
  sky130_fd_sc_hd__xnor2_1 _365_ (
    .A(_070_),
    .B(_071_),
    .Y(_072_)
  );
  sky130_fd_sc_hd__xnor2_1 _366_ (
    .A(_069_),
    .B(_072_),
    .Y(_073_)
  );
  sky130_fd_sc_hd__nor2_1 _367_ (
    .A(_021_),
    .B(_013_),
    .Y(_074_)
  );
  sky130_fd_sc_hd__clkinv_1 _368_ (
    .A(_074_),
    .Y(_075_)
  );
  sky130_fd_sc_hd__or2_2 _369_ (
    .A(_073_),
    .B(_075_),
    .X(_076_)
  );
  sky130_fd_sc_hd__nand2_1 _370_ (
    .A(_075_),
    .B(_073_),
    .Y(_077_)
  );
  sky130_fd_sc_hd__nand2_1 _371_ (
    .A(_076_),
    .B(_077_),
    .Y(_078_)
  );
  sky130_fd_sc_hd__nand2_1 _372_ (
    .A(_078_),
    .B(_143_),
    .Y(_079_)
  );
  sky130_fd_sc_hd__xor2_1 _373_ (
    .A(_068_),
    .B(_079_),
    .X(y[5])
  );
  sky130_fd_sc_hd__xor2_1 _374_ (
    .A(_058_),
    .B(_043_),
    .X(_080_)
  );
  sky130_fd_sc_hd__xor2_1 _375_ (
    .A(_080_),
    .B(_027_),
    .X(_081_)
  );
  sky130_fd_sc_hd__clkinv_1 _376_ (
    .A(_081_),
    .Y(_082_)
  );
  sky130_fd_sc_hd__nand2_1 _377_ (
    .A(_044_),
    .B(_143_),
    .Y(_083_)
  );
  sky130_fd_sc_hd__o21ai_0 _378_ (
    .A1(_143_),
    .A2(_082_),
    .B1(_083_),
    .Y(_084_)
  );
  sky130_fd_sc_hd__xnor2_1 _379_ (
    .A(_051_),
    .B(_084_),
    .Y(y[4])
  );
endmodule

module aes_sbox_fwd(x, y);
  input [7:0] x;
  wire [7:0] x;
  output [7:0] y;
  wire [7:0] y;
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
  wire _067_;
  wire _068_;
  wire _069_;
  wire _070_;
  wire _071_;
  wire _072_;
  wire _073_;
  wire _074_;
  wire _075_;
  wire _076_;
  wire _077_;
  wire _078_;
  wire _079_;
  wire _080_;
  wire _081_;
  wire _082_;
  wire _083_;
  wire _084_;
  wire _085_;
  wire _086_;
  wire _087_;
  wire _088_;
  wire _089_;
  wire _090_;
  wire _091_;
  wire _092_;
  wire _093_;
  wire _094_;
  wire _095_;
  wire _096_;
  wire _097_;
  wire _098_;
  wire _099_;
  wire _100_;
  wire _101_;
  wire _102_;
  wire _103_;
  wire _104_;
  wire _105_;
  wire _106_;
  wire _107_;
  wire _108_;
  wire _109_;
  wire _110_;
  wire _111_;
  wire _112_;
  wire _113_;
  wire _114_;
  wire _115_;
  wire _116_;
  wire _117_;
  wire _118_;
  wire _119_;
  wire _120_;
  wire _121_;
  wire _122_;
  wire _123_;
  wire _124_;
  wire _125_;
  wire _126_;
  wire _127_;
  wire _128_;
  wire _129_;
  wire _130_;
  wire _131_;
  wire _132_;
  wire _133_;
  wire _134_;
  wire _135_;
  wire _136_;
  wire _137_;
  wire _138_;
  wire _139_;
  wire _140_;
  wire _141_;
  wire _142_;
  wire _143_;
  wire _144_;
  wire _145_;
  wire _146_;
  wire [3:0] \gi.d ;
  wire [3:0] \gi.di ;
  reg [3:0] \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279  [15:0];
  initial begin
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [0] = 4'h0;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [1] = 4'h1;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [2] = 4'h9;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [3] = 4'he;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [4] = 4'hd;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [5] = 4'hb;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [6] = 4'h7;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [7] = 4'h6;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [8] = 4'hf;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [9] = 4'h2;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [10] = 4'hc;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [11] = 4'h5;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [12] = 4'ha;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [13] = 4'h4;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [14] = 4'h3;
    \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [15] = 4'h8;
  end
  assign \gi.di  = \$flatten\gi.$auto$proc_rom.cc:155:do_switch$279 [\gi.d ];
  sky130_fd_sc_hd__clkinv_1 _147_ (
    .A(x[5]),
    .Y(_075_)
  );
  sky130_fd_sc_hd__xnor2_1 _148_ (
    .A(x[3]),
    .B(x[2]),
    .Y(_076_)
  );
  sky130_fd_sc_hd__clkinv_1 _149_ (
    .A(_076_),
    .Y(_077_)
  );
  sky130_fd_sc_hd__nand2_1 _150_ (
    .A(_077_),
    .B(x[7]),
    .Y(_078_)
  );
  sky130_fd_sc_hd__clkinv_1 _151_ (
    .A(x[7]),
    .Y(_079_)
  );
  sky130_fd_sc_hd__nand2_1 _152_ (
    .A(_076_),
    .B(_079_),
    .Y(_080_)
  );
  sky130_fd_sc_hd__nand2_1 _153_ (
    .A(_078_),
    .B(_080_),
    .Y(_081_)
  );
  sky130_fd_sc_hd__nor2_1 _154_ (
    .A(_075_),
    .B(_081_),
    .Y(_082_)
  );
  sky130_fd_sc_hd__xor2_1 _155_ (
    .A(x[5]),
    .B(x[6]),
    .X(_083_)
  );
  sky130_fd_sc_hd__or2_2 _156_ (
    .A(_083_),
    .B(_077_),
    .X(_084_)
  );
  sky130_fd_sc_hd__nand2_1 _157_ (
    .A(_077_),
    .B(_083_),
    .Y(_085_)
  );
  sky130_fd_sc_hd__nand2_1 _158_ (
    .A(_084_),
    .B(_085_),
    .Y(_086_)
  );
  sky130_fd_sc_hd__clkinv_1 _159_ (
    .A(x[4]),
    .Y(_087_)
  );
  sky130_fd_sc_hd__xnor2_1 _160_ (
    .A(x[1]),
    .B(x[3]),
    .Y(_088_)
  );
  sky130_fd_sc_hd__or2_2 _161_ (
    .A(_087_),
    .B(_088_),
    .X(_089_)
  );
  sky130_fd_sc_hd__nand2_1 _162_ (
    .A(_088_),
    .B(_087_),
    .Y(_090_)
  );
  sky130_fd_sc_hd__nand2_1 _163_ (
    .A(_089_),
    .B(_090_),
    .Y(_091_)
  );
  sky130_fd_sc_hd__clkinv_1 _164_ (
    .A(_091_),
    .Y(_092_)
  );
  sky130_fd_sc_hd__nor2_1 _165_ (
    .A(x[5]),
    .B(x[7]),
    .Y(_093_)
  );
  sky130_fd_sc_hd__nor2_1 _166_ (
    .A(_075_),
    .B(_079_),
    .Y(_094_)
  );
  sky130_fd_sc_hd__nor2_1 _167_ (
    .A(_093_),
    .B(_094_),
    .Y(_095_)
  );
  sky130_fd_sc_hd__nand2_1 _168_ (
    .A(_092_),
    .B(_095_),
    .Y(_096_)
  );
  sky130_fd_sc_hd__o21ai_0 _169_ (
    .A1(_094_),
    .A2(_093_),
    .B1(_091_),
    .Y(_097_)
  );
  sky130_fd_sc_hd__nand2_1 _170_ (
    .A(_096_),
    .B(_097_),
    .Y(_098_)
  );
  sky130_fd_sc_hd__nor2_1 _171_ (
    .A(_086_),
    .B(_098_),
    .Y(_099_)
  );
  sky130_fd_sc_hd__nor2_1 _172_ (
    .A(x[2]),
    .B(_091_),
    .Y(_100_)
  );
  sky130_fd_sc_hd__clkinv_1 _173_ (
    .A(_100_),
    .Y(_101_)
  );
  sky130_fd_sc_hd__nand2_1 _174_ (
    .A(_101_),
    .B(_097_),
    .Y(_102_)
  );
  sky130_fd_sc_hd__nand2_1 _175_ (
    .A(_099_),
    .B(_100_),
    .Y(_103_)
  );
  sky130_fd_sc_hd__o21ai_0 _176_ (
    .A1(_099_),
    .A2(_102_),
    .B1(_103_),
    .Y(_104_)
  );
  sky130_fd_sc_hd__xor2_1 _177_ (
    .A(_082_),
    .B(_104_),
    .X(_105_)
  );
  sky130_fd_sc_hd__xnor2_1 _178_ (
    .A(x[1]),
    .B(x[0]),
    .Y(_106_)
  );
  sky130_fd_sc_hd__nor2_1 _179_ (
    .A(x[5]),
    .B(_106_),
    .Y(_107_)
  );
  sky130_fd_sc_hd__clkinv_1 _180_ (
    .A(_106_),
    .Y(_108_)
  );
  sky130_fd_sc_hd__nor2_1 _181_ (
    .A(_075_),
    .B(_108_),
    .Y(_109_)
  );
  sky130_fd_sc_hd__nor2_1 _182_ (
    .A(_107_),
    .B(_109_),
    .Y(_110_)
  );
  sky130_fd_sc_hd__nor2_1 _183_ (
    .A(_110_),
    .B(_086_),
    .Y(_111_)
  );
  sky130_fd_sc_hd__nand2_1 _184_ (
    .A(_091_),
    .B(x[2]),
    .Y(_112_)
  );
  sky130_fd_sc_hd__nand2_1 _185_ (
    .A(_101_),
    .B(_112_),
    .Y(_113_)
  );
  sky130_fd_sc_hd__clkinv_1 _186_ (
    .A(_113_),
    .Y(_114_)
  );
  sky130_fd_sc_hd__xor2_1 _187_ (
    .A(x[4]),
    .B(x[6]),
    .X(_115_)
  );
  sky130_fd_sc_hd__xnor2_1 _188_ (
    .A(_115_),
    .B(_081_),
    .Y(_116_)
  );
  sky130_fd_sc_hd__clkinv_1 _189_ (
    .A(_116_),
    .Y(_117_)
  );
  sky130_fd_sc_hd__nand2_1 _190_ (
    .A(_117_),
    .B(_110_),
    .Y(_118_)
  );
  sky130_fd_sc_hd__clkinv_1 _191_ (
    .A(_110_),
    .Y(_119_)
  );
  sky130_fd_sc_hd__nand2_1 _192_ (
    .A(_116_),
    .B(_119_),
    .Y(_120_)
  );
  sky130_fd_sc_hd__nand2_1 _193_ (
    .A(_118_),
    .B(_120_),
    .Y(_121_)
  );
  sky130_fd_sc_hd__nor2_1 _194_ (
    .A(_114_),
    .B(_121_),
    .Y(_122_)
  );
  sky130_fd_sc_hd__xor2_1 _195_ (
    .A(_111_),
    .B(_122_),
    .X(_123_)
  );
  sky130_fd_sc_hd__xor2_1 _196_ (
    .A(_105_),
    .B(_123_),
    .X(\gi.d [2])
  );
  sky130_fd_sc_hd__nor2_1 _197_ (
    .A(_075_),
    .B(_098_),
    .Y(_124_)
  );
  sky130_fd_sc_hd__nand2_1 _198_ (
    .A(_124_),
    .B(_101_),
    .Y(_125_)
  );
  sky130_fd_sc_hd__o21ai_0 _199_ (
    .A1(_101_),
    .A2(_094_),
    .B1(_125_),
    .Y(_126_)
  );
  sky130_fd_sc_hd__nor2_1 _200_ (
    .A(_081_),
    .B(_091_),
    .Y(_127_)
  );
  sky130_fd_sc_hd__clkinv_1 _201_ (
    .A(_086_),
    .Y(_128_)
  );
  sky130_fd_sc_hd__nand2_1 _202_ (
    .A(_113_),
    .B(_128_),
    .Y(_129_)
  );
  sky130_fd_sc_hd__xor2_1 _203_ (
    .A(_127_),
    .B(_129_),
    .X(_130_)
  );
  sky130_fd_sc_hd__xor2_1 _204_ (
    .A(_126_),
    .B(_130_),
    .X(_131_)
  );
  sky130_fd_sc_hd__xor2_1 _205_ (
    .A(_109_),
    .B(_099_),
    .X(_132_)
  );
  sky130_fd_sc_hd__nand2_1 _206_ (
    .A(_121_),
    .B(_076_),
    .Y(_133_)
  );
  sky130_fd_sc_hd__o21ai_0 _207_ (
    .A1(x[7]),
    .A2(_121_),
    .B1(_133_),
    .Y(_134_)
  );
  sky130_fd_sc_hd__xor2_1 _208_ (
    .A(_132_),
    .B(_134_),
    .X(_135_)
  );
  sky130_fd_sc_hd__xor2_1 _209_ (
    .A(_131_),
    .B(_135_),
    .X(\gi.d [1])
  );
  sky130_fd_sc_hd__xnor2_1 _210_ (
    .A(_124_),
    .B(_118_),
    .Y(_136_)
  );
  sky130_fd_sc_hd__xor2_1 _211_ (
    .A(_130_),
    .B(_136_),
    .X(\gi.d [0])
  );
  sky130_fd_sc_hd__nand2_1 _212_ (
    .A(_121_),
    .B(_091_),
    .Y(_137_)
  );
  sky130_fd_sc_hd__nand3_1 _213_ (
    .A(_118_),
    .B(_092_),
    .C(_120_),
    .Y(_138_)
  );
  sky130_fd_sc_hd__nand2_1 _214_ (
    .A(_137_),
    .B(_138_),
    .Y(_139_)
  );
  sky130_fd_sc_hd__nor2_1 _215_ (
    .A(_098_),
    .B(_139_),
    .Y(_140_)
  );
  sky130_fd_sc_hd__nand2_1 _216_ (
    .A(_113_),
    .B(_075_),
    .Y(_141_)
  );
  sky130_fd_sc_hd__nor2_1 _217_ (
    .A(_091_),
    .B(_110_),
    .Y(_142_)
  );
  sky130_fd_sc_hd__clkinv_1 _218_ (
    .A(_081_),
    .Y(_143_)
  );
  sky130_fd_sc_hd__nor2_1 _219_ (
    .A(_143_),
    .B(_086_),
    .Y(_144_)
  );
  sky130_fd_sc_hd__xor2_1 _220_ (
    .A(_142_),
    .B(_144_),
    .X(_145_)
  );
  sky130_fd_sc_hd__xor2_1 _221_ (
    .A(_141_),
    .B(_145_),
    .X(_146_)
  );
  sky130_fd_sc_hd__xor2_1 _222_ (
    .A(_117_),
    .B(_146_),
    .X(_000_)
  );
  sky130_fd_sc_hd__xor2_1 _223_ (
    .A(_140_),
    .B(_000_),
    .X(\gi.d [3])
  );
  sky130_fd_sc_hd__clkinv_1 _224_ (
    .A(\gi.di [0]),
    .Y(_001_)
  );
  sky130_fd_sc_hd__nor2_1 _225_ (
    .A(\gi.di [3]),
    .B(_001_),
    .Y(_002_)
  );
  sky130_fd_sc_hd__clkinv_1 _226_ (
    .A(\gi.di [3]),
    .Y(_003_)
  );
  sky130_fd_sc_hd__nor2_1 _227_ (
    .A(\gi.di [0]),
    .B(_003_),
    .Y(_004_)
  );
  sky130_fd_sc_hd__nor2_1 _228_ (
    .A(_002_),
    .B(_004_),
    .Y(_005_)
  );
  sky130_fd_sc_hd__nor2_1 _229_ (
    .A(_005_),
    .B(_081_),
    .Y(_006_)
  );
  sky130_fd_sc_hd__xnor2_1 _230_ (
    .A(\gi.di [3]),
    .B(\gi.di [2]),
    .Y(_007_)
  );
  sky130_fd_sc_hd__clkinv_1 _231_ (
    .A(_007_),
    .Y(_008_)
  );
  sky130_fd_sc_hd__nand2_1 _232_ (
    .A(_113_),
    .B(_008_),
    .Y(_009_)
  );
  sky130_fd_sc_hd__xnor2_1 _233_ (
    .A(_006_),
    .B(_009_),
    .Y(_010_)
  );
  sky130_fd_sc_hd__nor2_1 _234_ (
    .A(\gi.di [2]),
    .B(_098_),
    .Y(_011_)
  );
  sky130_fd_sc_hd__clkinv_1 _235_ (
    .A(\gi.di [1]),
    .Y(_012_)
  );
  sky130_fd_sc_hd__nor2_1 _236_ (
    .A(_012_),
    .B(_119_),
    .Y(_013_)
  );
  sky130_fd_sc_hd__a211oi_1 _237_ (
    .A1(_012_),
    .A2(_098_),
    .B1(_013_),
    .C1(_011_),
    .Y(_014_)
  );
  sky130_fd_sc_hd__a21oi_1 _238_ (
    .A1(_011_),
    .A2(_013_),
    .B1(_014_),
    .Y(_015_)
  );
  sky130_fd_sc_hd__xor2_1 _239_ (
    .A(_010_),
    .B(_015_),
    .X(_016_)
  );
  sky130_fd_sc_hd__nor2_1 _240_ (
    .A(_005_),
    .B(_086_),
    .Y(_017_)
  );
  sky130_fd_sc_hd__nor2_1 _241_ (
    .A(_075_),
    .B(_012_),
    .Y(_018_)
  );
  sky130_fd_sc_hd__nor2_1 _242_ (
    .A(_003_),
    .B(_091_),
    .Y(_019_)
  );
  sky130_fd_sc_hd__xor2_1 _243_ (
    .A(_018_),
    .B(_019_),
    .X(_020_)
  );
  sky130_fd_sc_hd__xor2_1 _244_ (
    .A(_017_),
    .B(_020_),
    .X(_021_)
  );
  sky130_fd_sc_hd__clkinv_1 _245_ (
    .A(\gi.di [2]),
    .Y(_022_)
  );
  sky130_fd_sc_hd__nor2_1 _246_ (
    .A(_022_),
    .B(_139_),
    .Y(_023_)
  );
  sky130_fd_sc_hd__xor2_1 _247_ (
    .A(_021_),
    .B(_023_),
    .X(_024_)
  );
  sky130_fd_sc_hd__xor2_1 _248_ (
    .A(_016_),
    .B(_024_),
    .X(y[5])
  );
  sky130_fd_sc_hd__nor2_1 _249_ (
    .A(_003_),
    .B(_081_),
    .Y(_025_)
  );
  sky130_fd_sc_hd__nor2_1 _250_ (
    .A(_012_),
    .B(_098_),
    .Y(_026_)
  );
  sky130_fd_sc_hd__xor2_1 _251_ (
    .A(_025_),
    .B(_026_),
    .X(_027_)
  );
  sky130_fd_sc_hd__nand2_1 _252_ (
    .A(_119_),
    .B(\gi.di [0]),
    .Y(_028_)
  );
  sky130_fd_sc_hd__nand2_1 _253_ (
    .A(_113_),
    .B(\gi.di [2]),
    .Y(_029_)
  );
  sky130_fd_sc_hd__xor2_1 _254_ (
    .A(_028_),
    .B(_029_),
    .X(_030_)
  );
  sky130_fd_sc_hd__xnor2_1 _255_ (
    .A(_027_),
    .B(_030_),
    .Y(_031_)
  );
  sky130_fd_sc_hd__nand2_1 _256_ (
    .A(_143_),
    .B(\gi.di [2]),
    .Y(_032_)
  );
  sky130_fd_sc_hd__nor2_1 _257_ (
    .A(_005_),
    .B(_098_),
    .Y(_033_)
  );
  sky130_fd_sc_hd__xor2_1 _258_ (
    .A(_032_),
    .B(_033_),
    .X(_034_)
  );
  sky130_fd_sc_hd__nor2_1 _259_ (
    .A(_003_),
    .B(_110_),
    .Y(_035_)
  );
  sky130_fd_sc_hd__nand2_1 _260_ (
    .A(_113_),
    .B(\gi.di [1]),
    .Y(_036_)
  );
  sky130_fd_sc_hd__xor2_1 _261_ (
    .A(_035_),
    .B(_036_),
    .X(_037_)
  );
  sky130_fd_sc_hd__xor2_1 _262_ (
    .A(_034_),
    .B(_037_),
    .X(_038_)
  );
  sky130_fd_sc_hd__nor2_1 _263_ (
    .A(_001_),
    .B(_121_),
    .Y(_039_)
  );
  sky130_fd_sc_hd__nand2_1 _264_ (
    .A(x[5]),
    .B(\gi.di [3]),
    .Y(_040_)
  );
  sky130_fd_sc_hd__nor2_1 _265_ (
    .A(_012_),
    .B(_091_),
    .Y(_041_)
  );
  sky130_fd_sc_hd__nor2_1 _266_ (
    .A(_022_),
    .B(_086_),
    .Y(_042_)
  );
  sky130_fd_sc_hd__xor2_1 _267_ (
    .A(_041_),
    .B(_042_),
    .X(_043_)
  );
  sky130_fd_sc_hd__xor2_1 _268_ (
    .A(_040_),
    .B(_043_),
    .X(_044_)
  );
  sky130_fd_sc_hd__xnor2_1 _269_ (
    .A(_039_),
    .B(_044_),
    .Y(_045_)
  );
  sky130_fd_sc_hd__xor2_1 _270_ (
    .A(_038_),
    .B(_045_),
    .X(_046_)
  );
  sky130_fd_sc_hd__xor2_1 _271_ (
    .A(_031_),
    .B(_046_),
    .X(_047_)
  );
  sky130_fd_sc_hd__xor2_1 _272_ (
    .A(y[5]),
    .B(_047_),
    .X(y[7])
  );
  sky130_fd_sc_hd__nand2_1 _273_ (
    .A(_128_),
    .B(\gi.di [1]),
    .Y(_048_)
  );
  sky130_fd_sc_hd__nand2_1 _274_ (
    .A(x[5]),
    .B(\gi.di [2]),
    .Y(_049_)
  );
  sky130_fd_sc_hd__nor2_1 _275_ (
    .A(_001_),
    .B(_091_),
    .Y(_050_)
  );
  sky130_fd_sc_hd__xor2_1 _276_ (
    .A(_049_),
    .B(_050_),
    .X(_051_)
  );
  sky130_fd_sc_hd__xor2_1 _277_ (
    .A(_048_),
    .B(_051_),
    .X(_052_)
  );
  sky130_fd_sc_hd__nor2_1 _278_ (
    .A(_003_),
    .B(_139_),
    .Y(_053_)
  );
  sky130_fd_sc_hd__xor2_1 _279_ (
    .A(_052_),
    .B(_053_),
    .X(_054_)
  );
  sky130_fd_sc_hd__xor2_1 _280_ (
    .A(_054_),
    .B(_047_),
    .X(y[6])
  );
  sky130_fd_sc_hd__nor2_1 _281_ (
    .A(_005_),
    .B(_114_),
    .Y(_055_)
  );
  sky130_fd_sc_hd__nor2_1 _282_ (
    .A(_007_),
    .B(_098_),
    .Y(_056_)
  );
  sky130_fd_sc_hd__nand2_1 _283_ (
    .A(_143_),
    .B(\gi.di [1]),
    .Y(_057_)
  );
  sky130_fd_sc_hd__nand2_1 _284_ (
    .A(_119_),
    .B(\gi.di [2]),
    .Y(_058_)
  );
  sky130_fd_sc_hd__xnor2_1 _285_ (
    .A(_057_),
    .B(_058_),
    .Y(_059_)
  );
  sky130_fd_sc_hd__xnor2_1 _286_ (
    .A(_056_),
    .B(_059_),
    .Y(_060_)
  );
  sky130_fd_sc_hd__xor2_1 _287_ (
    .A(_055_),
    .B(_060_),
    .X(_061_)
  );
  sky130_fd_sc_hd__clkinv_1 _288_ (
    .A(_061_),
    .Y(_062_)
  );
  sky130_fd_sc_hd__nor2_1 _289_ (
    .A(_007_),
    .B(_086_),
    .Y(_063_)
  );
  sky130_fd_sc_hd__nor2_1 _290_ (
    .A(_075_),
    .B(_005_),
    .Y(_064_)
  );
  sky130_fd_sc_hd__nor2_1 _291_ (
    .A(_022_),
    .B(_091_),
    .Y(_065_)
  );
  sky130_fd_sc_hd__xnor2_1 _292_ (
    .A(_064_),
    .B(_065_),
    .Y(_066_)
  );
  sky130_fd_sc_hd__xor2_1 _293_ (
    .A(_063_),
    .B(_066_),
    .X(_067_)
  );
  sky130_fd_sc_hd__nand3_1 _294_ (
    .A(_137_),
    .B(\gi.di [1]),
    .C(_138_),
    .Y(_068_)
  );
  sky130_fd_sc_hd__xor2_1 _295_ (
    .A(_067_),
    .B(_068_),
    .X(_069_)
  );
  sky130_fd_sc_hd__xor2_1 _296_ (
    .A(_031_),
    .B(_069_),
    .X(_070_)
  );
  sky130_fd_sc_hd__xor2_1 _297_ (
    .A(_062_),
    .B(_070_),
    .X(y[4])
  );
  sky130_fd_sc_hd__clkinv_1 _298_ (
    .A(_069_),
    .Y(_071_)
  );
  sky130_fd_sc_hd__xor2_1 _299_ (
    .A(_016_),
    .B(_045_),
    .X(_072_)
  );
  sky130_fd_sc_hd__xor2_1 _300_ (
    .A(_071_),
    .B(_072_),
    .X(y[3])
  );
  sky130_fd_sc_hd__xor2_1 _301_ (
    .A(_024_),
    .B(_046_),
    .X(_073_)
  );
  sky130_fd_sc_hd__xor2_1 _302_ (
    .A(_062_),
    .B(_073_),
    .X(_074_)
  );
  sky130_fd_sc_hd__xor2_1 _303_ (
    .A(_071_),
    .B(_074_),
    .X(y[2])
  );
  sky130_fd_sc_hd__xor2_1 _304_ (
    .A(_062_),
    .B(y[3]),
    .X(y[1])
  );
  sky130_fd_sc_hd__xor2_1 _305_ (
    .A(_054_),
    .B(_074_),
    .X(y[0])
  );
endmodule
