                                                                        
                                                                        
  
                                                                        
                                                                       
                                                                  
  
                  
                                                                         
                                                                       
                                                                        
                                                                      
                                                                         
                                                                        
                                                                  
                                                  
  
                   
                                                                       
                                                                    
                                         
                                                                      
                                                                     
                                                              
                                                
                                        
  
           
                                                                   
                                                                    
                                                                  
                             
  
                          
                                                                   
                                                                        
                                                                      
                            
  
          
                                                                 
                                                                   
                                                                  
                                                                        
                                                                      
                                                                      
                                                               
  
                 
                                                                     
                                                                  
                                             
                                                                        

module reference_tb;

  parameter HALF   = 500;                                             
  parameter NB     = 41;                          
  parameter NS     = 1004;                                      
  parameter GAP    = 200;                                                    
  parameter WDOG   = 40000;                          

                                                                        
                                       
                                                                        
  reg         clk = 1'b0;
  reg         rst, ena, dstrb;
  reg  [7:0]  din;
  reg  [7:0]  qnt_val;

  wire [5:0]  qnt_cnt;
  wire [3:0]  size, rlen;
  wire [11:0] amp;
  wire        douten;

  jpeg_encoder dut (
    .clk     (clk),
    .ena     (ena),
    .rst     (rst),
    .dstrb   (dstrb),
    .din     (din),
    .qnt_val (qnt_val),
    .qnt_cnt (qnt_cnt),
    .size    (size),
    .rlen    (rlen),
    .amp     (amp),
    .douten  (douten)
  );

  always #HALF clk = ~clk;

  reg [7:0]  qrom [0:3][0:63];
  integer    qsel_cur = 0;
  always @(posedge clk)
    if (ena) qnt_val <= qrom[qsel_cur][qnt_cnt];

                                                                        
               
                                                                        
  reg [511:0] blk  [0:NB-1];
  reg [19:0]  esym [0:NS-1];
  integer     nsym [0:NB-1];
  integer     qsel [0:NB-1];
  integer     mode [0:NB-1];
  integer     dstrb_cyc [0:NB-1];

                                                                           
                                                                    
  initial begin
    blk[ 0] = 512'h08080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808;            
    blk[ 1] = 512'hf8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8f8;            
    blk[ 2] = 512'h40404040404040404040404040404040404040404040404040404040404040404040404040404040404040404040404040404040404040404040404040404040;             
    blk[ 3] = 512'h80808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080;              
    blk[ 4] = 512'h7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f;              
    blk[ 5] = 512'h20202020202020202020202020202020202020202020202020202020202020202020202020202020202020202020202020202020202020202020202020202020;             
    blk[ 6] = 512'h0000000000000000000000000000000000000000000000000000007f000000000000000000000000000000000000000000000000000000000000000000000000;              
    blk[ 7] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000080000000000000000000000000000000000000000000000000000000;              
    blk[ 8] = 512'h7f000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000;              
    blk[ 9] = 512'h00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000080;              
    blk[10] = 512'h0000000000000000000000000000000000000000000000000000000000000000000000000000000000007f000000000000000000000000000000000000000000;              
    blk[11] = 512'h80a0c0e00020406080a0c0e00020406080a0c0e00020406080a0c0e00020406080a0c0e00020406080a0c0e00020406080a0c0e00020406080a0c0e000204060;          
    blk[12] = 512'h8080808080808080a0a0a0a0a0a0a0a0c0c0c0c0c0c0c0c0e0e0e0e0e0e0e0e00000000000000000202020202020202040404040404040406060606060606060;          
    blk[13] = 512'h1200310e6e63685125086cf7535ef062342a0a41f7f5f6f251275cf728606e2b482b28653af55a091f3b0e455c203d386f54f86a2e575a1c4d4f06600b19544e;         
    blk[14] = 512'h9ea7a5ecbbded0c699b8fef4ef01d49997ed07e1f1fcbabdcccb96bde3bcb2ecbe02faedeaec02b9f606cf0dd70fea0406e9040cc8e3bad40adfddf8dfc50ded;         
    blk[15] = 512'h2c114e6900f368322b21686955162b1653f30018fa3df73469535d5561124d08f9126e27325f3d5b5249582b46f73719430a2634380f006b6b0648015916f53b;         
    blk[16] = 512'hccddaaf50ab7a7a195f6da9fc8ecd6bcabd3c696d2d5c1badfdaefa6e6f3cfbdcf09d7a6dc91dadfc1f9fcd9fe03b9cbded29ba49b06d708e7b5c2a1f9c300d6;         
    blk[17] = 512'h314bf7672ffd180c4f682f510a2ff32758371e53180213611011f0f125271a1a3a4022241e22523cf54c5a1a153300443df046003f4a3e6b401f6b681dfe31f5;         
    blk[18] = 512'ha40cd29990b508efe195d50dc2f9a8c1d3a6fce5a7ecf8d001a8c2daa89bc3ec0cc197eccefeddebaea6c2add4dfc2f10bc9b3c593c0bb94e5deeff0f3dab00d;         
    blk[19] = 512'h30303030313131313030303131313132303031313131323230313131313232323131313132323232313131323232323331313232323233333132323232333333;            
    blk[20] = 512'hc1c1c1c1c2c2c2c2c1c1c1c2c2c2c2c3c1c1c2c2c2c2c3c3c1c2c2c2c2c3c3c3c2c2c2c2c3c3c3c3c2c2c2c3c3c3c3c4c2c2c3c3c3c3c4c4c2c3c3c3c3c4c4c4;            
    blk[21] = 512'h52525252535353535252525353535354525253535353545452535353535454545353535354545454535353545454545553535454545455555354545454555555;            
    blk[22] = 512'h1200310e6e63685125086cf7535ef062342a0a41f7f5f6f251275cf728606e2b482b28653af55a091f3b0e455c203d386f54f86a2e575a1c4d4f06600b19544e;          
    blk[23] = 512'h9ea7a5ecbbded0c699b8fef4ef01d49997ed07e1f1fcbabdcccb96bde3bcb2ecbe02faedeaec02b9f606cf0dd70fea0406e9040cc8e3bad40adfddf8dfc50ded;          
    blk[24] = 512'h2c114e6900f368322b21686955162b1653f30018fa3df73469535d5561124d08f9126e27325f3d5b5249582b46f73719430a2634380f006b6b0648015916f53b;          
    blk[25] = 512'h60606060606060606060606060606060606060606060606060606060606060606060606060606060606060606060606060606060606060606060606060606060;              
    blk[26] = 512'h1200310e6e63685125086cf7535ef062342a0a41f7f5f6f251275cf728606e2b482b28653af55a091f3b0e455c203d386f54f86a2e575a1c4d4f06600b19544e;          
    blk[27] = 512'h9ea7a5ecbbded0c699b8fef4ef01d49997ed07e1f1fcbabdcccb96bde3bcb2ecbe02faedeaec02b9f606cf0dd70fea0406e9040cc8e3bad40adfddf8dfc50ded;          
    blk[28] = 512'h80808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080808080;               
    blk[29] = 512'h0000000000000000000000000000000000000000000000000000007f000000000000000000000000000000000000000000000000000000000000000000000000;           
    blk[30] = 512'h7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f7f;               
    blk[31] = 512'h80a0c0e00020406080a0c0e00020406080a0c0e00020406080a0c0e00020406080a0c0e00020406080a0c0e00020406080a0c0e00020406080a0c0e000204060;           
    blk[32] = 512'hccddaaf50ab7a7a195f6da9fc8ecd6bcabd3c696d2d5c1badfdaefa6e6f3cfbdcf09d7a6dc91dadfc1f9fcd9fe03b9cbded29ba49b06d708e7b5c2a1f9c300d6;          
    blk[33] = 512'h636763201f691f08623d1407fa556318f300fff9202df7664360222b3b6ff1056537580531402a39f7010b560b3a5201f4f02625fd6850555b02223546063f45;          
    blk[34] = 512'h09d4e9b4f192ef0bd605ca90b500eeb9e6c59fc3a3e6f7a6949fc9a7fc01acfcb2e0b99dbba5f6fb080af297a5c1d2ebecf2dfadd0cce5edefbd97f1fe9896c8;          
    blk[35] = 512'h323a1f2b15291f1102263bf75e10f336150533635f13314b2b6c5d4d5e400e4833621260611d3b231d4b304f65333755116d2c2c214d11025e6653f05cfb2914;          
    blk[36] = 512'hc0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0;          
    blk[37] = 512'h1a5b5b386a27691e2cf0f34e5d01152b2bfa5f5861f8446f0d4ef517060ff5641947566c161ff9682c032225020f6953234715583a4d6352416c5234f607186e;         
    blk[38] = 512'hb3ce9602bfaee8a4cbd49ce1bdfe9c95d3dffbc0beac9fe3e5d2bff4dfb4d7d5bffe9ce798fbd0d8f8f5bfdeeff596dcfefda6a701eba9fef79ec2cdf691a805;          
    blk[39] = 512'h3a05f43e5c514b11213461f32864f60b056f5bf55e4bfe24f94e1c274c4e384005691d6b62191e1d42220d05095df93637440b4e393e642732160b0e6e2c4414;          
    blk[40] = 512'hf3680c5414fb130c2b1315f8ff122b625924070ef55747222444544d2f25275afffd1e4b12241550f7066027255e4e2144286bfa33463b45556b4026083e1d3b;            
  end

                                                                 
                                       
  initial begin
    esym[   0]=20'h03004; esym[   1]=20'h00000;
                                       
    esym[   2]=20'h037fb; esym[   3]=20'h00000;
                                       
    esym[   4]=20'h06020; esym[   5]=20'h00000;
                                        
    esym[   6]=20'h077bf; esym[   7]=20'h00000;
                                         
    esym[   8]=20'h07040; esym[   9]=20'h00000;
                                         
    esym[  10]=20'h05010; esym[  11]=20'h00000;
                                        
    esym[  12]=20'h01001; esym[  13]=20'h227fd; esym[  14]=20'h127fd; esym[  15]=20'h017fe;
    esym[  16]=20'h217fe; esym[  17]=20'h01001; esym[  18]=20'h12002; esym[  19]=20'h11001;
    esym[  20]=20'h21001; esym[  21]=20'h01001; esym[  22]=20'h11001; esym[  23]=20'h217fe;
    esym[  24]=20'h117fe; esym[  25]=20'hf0000; esym[  26]=20'h11001; esym[  27]=20'h00000;
                                          
    esym[  28]=20'h017fe; esym[  29]=20'h21001; esym[  30]=20'h12002; esym[  31]=20'h017fe;
    esym[  32]=20'h217fe; esym[  33]=20'h017fe; esym[  34]=20'h127fd; esym[  35]=20'h117fe;
    esym[  36]=20'h21001; esym[  37]=20'h01001; esym[  38]=20'h11001; esym[  39]=20'h21001;
    esym[  40]=20'h11001; esym[  41]=20'hf0000; esym[  42]=20'h11001; esym[  43]=20'h00000;
                                          
    esym[  44]=20'h01001; esym[  45]=20'h02002; esym[  46]=20'h02002; esym[  47]=20'h01001;
    esym[  48]=20'h02003; esym[  49]=20'h02002; esym[  50]=20'h01001; esym[  51]=20'h02002;
    esym[  52]=20'h02002; esym[  53]=20'h01001; esym[  54]=20'h01001; esym[  55]=20'h02002;
    esym[  56]=20'h02002; esym[  57]=20'h01001; esym[  58]=20'h01001; esym[  59]=20'h11001;
    esym[  60]=20'h01001; esym[  61]=20'h01001; esym[  62]=20'h01001; esym[  63]=20'h01001;
    esym[  64]=20'h21001; esym[  65]=20'h01001; esym[  66]=20'h01001; esym[  67]=20'h00000;
                                          
    esym[  68]=20'h017fe; esym[  69]=20'h02002; esym[  70]=20'h02002; esym[  71]=20'h027fd;
    esym[  72]=20'h027fc; esym[  73]=20'h027fd; esym[  74]=20'h01001; esym[  75]=20'h02002;
    esym[  76]=20'h02002; esym[  77]=20'h01001; esym[  78]=20'h017fe; esym[  79]=20'h027fd;
    esym[  80]=20'h027fd; esym[  81]=20'h017fe; esym[  82]=20'h017fe; esym[  83]=20'h11001;
    esym[  84]=20'h01001; esym[  85]=20'h01001; esym[  86]=20'h01001; esym[  87]=20'h01001;
    esym[  88]=20'h117fe; esym[  89]=20'h017fe; esym[  90]=20'h017fe; esym[  91]=20'h017fe;
    esym[  92]=20'h00000;
                                          
    esym[  93]=20'h01001; esym[  94]=20'h01001; esym[  95]=20'h017fe; esym[  96]=20'h017fe;
    esym[  97]=20'h017fe; esym[  98]=20'h017fe; esym[  99]=20'h017fe; esym[ 100]=20'h117fe;
    esym[ 101]=20'h02002; esym[ 102]=20'h017fe; esym[ 103]=20'h01001; esym[ 104]=20'h11001;
    esym[ 105]=20'h017fe; esym[ 106]=20'h317fe; esym[ 107]=20'h017fe; esym[ 108]=20'h417fe;
    esym[ 109]=20'h00000;
                                           
    esym[ 110]=20'h047f7; esym[ 111]=20'h067ca; esym[ 112]=20'h437fb; esym[ 113]=20'h00000;
                                      
    esym[ 114]=20'h047f7; esym[ 115]=20'h167ce; esym[ 116]=20'h637fb; esym[ 117]=20'ha17fe;
    esym[ 118]=20'h00000;
                                      
    esym[ 119]=20'h0501a; esym[ 120]=20'h027fd; esym[ 121]=20'h037fb; esym[ 122]=20'h02002;
    esym[ 123]=20'h037fb; esym[ 124]=20'h01001; esym[ 125]=20'h02002; esym[ 126]=20'h027fd;
    esym[ 127]=20'h037fa; esym[ 128]=20'h02003; esym[ 129]=20'h02002; esym[ 130]=20'h037fb;
    esym[ 131]=20'h21001; esym[ 132]=20'h01001; esym[ 133]=20'h017fe; esym[ 134]=20'h127fd;
    esym[ 135]=20'h027fd; esym[ 136]=20'h01001; esym[ 137]=20'h017fe; esym[ 138]=20'h017fe;
    esym[ 139]=20'h01001; esym[ 140]=20'h01001; esym[ 141]=20'h117fe; esym[ 142]=20'h22002;
    esym[ 143]=20'h017fe; esym[ 144]=20'h417fe; esym[ 145]=20'h01001; esym[ 146]=20'h11001;
    esym[ 147]=20'h31001; esym[ 148]=20'h017fe; esym[ 149]=20'h217fe; esym[ 150]=20'h61001;
    esym[ 151]=20'h01001; esym[ 152]=20'h31001; esym[ 153]=20'h017fe; esym[ 154]=20'h217fe;
    esym[ 155]=20'h00000;
                                      
    esym[ 156]=20'h057ed; esym[ 157]=20'h147f6; esym[ 158]=20'h017fe; esym[ 159]=20'h037fa;
    esym[ 160]=20'h037f8; esym[ 161]=20'h137f9; esym[ 162]=20'h11001; esym[ 163]=20'h027fc;
    esym[ 164]=20'h017fe; esym[ 165]=20'h217fe; esym[ 166]=20'h117fe; esym[ 167]=20'h11001;
    esym[ 168]=20'h027fd; esym[ 169]=20'h027fd; esym[ 170]=20'h01001; esym[ 171]=20'h11001;
    esym[ 172]=20'h417fe; esym[ 173]=20'h11001; esym[ 174]=20'h21001; esym[ 175]=20'hc1001;
    esym[ 176]=20'h517fe; esym[ 177]=20'h017fe; esym[ 178]=20'h317fe; esym[ 179]=20'h00000;
                                      
    esym[ 180]=20'h05019; esym[ 181]=20'h03004; esym[ 182]=20'h127fc; esym[ 183]=20'h017fe;
    esym[ 184]=20'h017fe; esym[ 185]=20'h027fc; esym[ 186]=20'h027fd; esym[ 187]=20'h12002;
    esym[ 188]=20'h02002; esym[ 189]=20'h027fd; esym[ 190]=20'h01001; esym[ 191]=20'h017fe;
    esym[ 192]=20'h02003; esym[ 193]=20'h01001; esym[ 194]=20'h017fe; esym[ 195]=20'h017fe;
    esym[ 196]=20'h017fe; esym[ 197]=20'h017fe; esym[ 198]=20'h117fe; esym[ 199]=20'h01001;
    esym[ 200]=20'h127fc; esym[ 201]=20'h01001; esym[ 202]=20'h01001; esym[ 203]=20'h01001;
    esym[ 204]=20'h01001; esym[ 205]=20'h017fe; esym[ 206]=20'h117fe; esym[ 207]=20'h11001;
    esym[ 208]=20'h117fe; esym[ 209]=20'h017fe; esym[ 210]=20'h01001; esym[ 211]=20'h117fe;
    esym[ 212]=20'h217fe; esym[ 213]=20'h117fe; esym[ 214]=20'hf0000; esym[ 215]=20'h11001;
    esym[ 216]=20'h017fe;
                                      
    esym[ 217]=20'h057e7; esym[ 218]=20'h127fc; esym[ 219]=20'h017fe; esym[ 220]=20'h02003;
    esym[ 221]=20'h01001; esym[ 222]=20'h02003; esym[ 223]=20'h037fa; esym[ 224]=20'h027fd;
    esym[ 225]=20'h02003; esym[ 226]=20'h12002; esym[ 227]=20'h017fe; esym[ 228]=20'h017fe;
    esym[ 229]=20'h027fd; esym[ 230]=20'h027fd; esym[ 231]=20'h11001; esym[ 232]=20'h027fd;
    esym[ 233]=20'h02002; esym[ 234]=20'h417fe; esym[ 235]=20'h01001; esym[ 236]=20'h21001;
    esym[ 237]=20'h21001; esym[ 238]=20'h317fe; esym[ 239]=20'h117fe; esym[ 240]=20'h01001;
    esym[ 241]=20'h01001; esym[ 242]=20'h81001; esym[ 243]=20'h417fe; esym[ 244]=20'h01001;
    esym[ 245]=20'h517fe; esym[ 246]=20'h00000;
                                      
    esym[ 247]=20'h05015; esym[ 248]=20'h03004; esym[ 249]=20'h027fd; esym[ 250]=20'h02002;
    esym[ 251]=20'h03004; esym[ 252]=20'h02002; esym[ 253]=20'h027fc; esym[ 254]=20'h01001;
    esym[ 255]=20'h03005; esym[ 256]=20'h127fd; esym[ 257]=20'h027fd; esym[ 258]=20'h027fc;
    esym[ 259]=20'h01001; esym[ 260]=20'h01001; esym[ 261]=20'h12002; esym[ 262]=20'h017fe;
    esym[ 263]=20'h227fd; esym[ 264]=20'h127fd; esym[ 265]=20'h017fe; esym[ 266]=20'h11001;
    esym[ 267]=20'h317fe; esym[ 268]=20'h01001; esym[ 269]=20'h017fe; esym[ 270]=20'h01001;
    esym[ 271]=20'h11001; esym[ 272]=20'h01001; esym[ 273]=20'h21001; esym[ 274]=20'h117fe;
    esym[ 275]=20'h117fe; esym[ 276]=20'h417fe; esym[ 277]=20'h417fe; esym[ 278]=20'h00000;
                                      
    esym[ 279]=20'h057e7; esym[ 280]=20'h017fe; esym[ 281]=20'h017fe; esym[ 282]=20'h01001;
    esym[ 283]=20'h027fd; esym[ 284]=20'h03005; esym[ 285]=20'h22002; esym[ 286]=20'h027fc;
    esym[ 287]=20'h02002; esym[ 288]=20'h027fd; esym[ 289]=20'h127fd; esym[ 290]=20'h01001;
    esym[ 291]=20'h01001; esym[ 292]=20'h027fd; esym[ 293]=20'h027fd; esym[ 294]=20'h02002;
    esym[ 295]=20'h127fc; esym[ 296]=20'h01001; esym[ 297]=20'h01001; esym[ 298]=20'h02002;
    esym[ 299]=20'h01001; esym[ 300]=20'h017fe; esym[ 301]=20'h01001; esym[ 302]=20'h01001;
    esym[ 303]=20'h017fe; esym[ 304]=20'h117fe; esym[ 305]=20'h017fe; esym[ 306]=20'h11001;
    esym[ 307]=20'h017fe; esym[ 308]=20'h917fe; esym[ 309]=20'h117fe; esym[ 310]=20'h017fe;
    esym[ 311]=20'h217fe; esym[ 312]=20'h00000;
                                      
    esym[ 313]=20'h05019; esym[ 314]=20'h017fe; esym[ 315]=20'h00000;
                                        
    esym[ 316]=20'h057e0; esym[ 317]=20'h00000;
                                        
    esym[ 318]=20'h0602a; esym[ 319]=20'h017fe; esym[ 320]=20'h017fe; esym[ 321]=20'h00000;
                                        
    esym[ 322]=20'h05018; esym[ 323]=20'h017fe; esym[ 324]=20'h027fd; esym[ 325]=20'h01001;
    esym[ 326]=20'h027fd; esym[ 327]=20'h11001; esym[ 328]=20'h017fe; esym[ 329]=20'h027fd;
    esym[ 330]=20'h01001; esym[ 331]=20'h117fe; esym[ 332]=20'h617fe; esym[ 333]=20'h217fe;
    esym[ 334]=20'h417fe; esym[ 335]=20'h21001; esym[ 336]=20'h61001; esym[ 337]=20'h11001;
    esym[ 338]=20'h31001; esym[ 339]=20'hf1001; esym[ 340]=20'h017fe; esym[ 341]=20'h217fe;
    esym[ 342]=20'h00000;
                                       
    esym[ 343]=20'h057ee; esym[ 344]=20'h137f9; esym[ 345]=20'h127fc; esym[ 346]=20'h027fc;
    esym[ 347]=20'h127fc; esym[ 348]=20'h217fe; esym[ 349]=20'h917fe; esym[ 350]=20'h21001;
    esym[ 351]=20'h61001; esym[ 352]=20'hf1001; esym[ 353]=20'h517fe; esym[ 354]=20'h017fe;
    esym[ 355]=20'h317fe; esym[ 356]=20'h00000;
                                       
    esym[ 357]=20'h05017; esym[ 358]=20'h02002; esym[ 359]=20'h127fd; esym[ 360]=20'h217fe;
    esym[ 361]=20'h017fe; esym[ 362]=20'h11001; esym[ 363]=20'h41001; esym[ 364]=20'h617fe;
    esym[ 365]=20'h217fe; esym[ 366]=20'h01001; esym[ 367]=20'h01001; esym[ 368]=20'h11001;
    esym[ 369]=20'h617fe; esym[ 370]=20'h017fe; esym[ 371]=20'h01001; esym[ 372]=20'h617fe;
    esym[ 373]=20'hf0000; esym[ 374]=20'h11001; esym[ 375]=20'h017fe;
                                       
    esym[ 376]=20'h0602d; esym[ 377]=20'h00000;
                                          
    esym[ 378]=20'h0919e; esym[ 379]=20'h057ee; esym[ 380]=20'h067d3; esym[ 381]=20'h06021;
    esym[ 382]=20'h067d0; esym[ 383]=20'h04008; esym[ 384]=20'h06025; esym[ 385]=20'h067dd;
    esym[ 386]=20'h067c1; esym[ 387]=20'h06030; esym[ 388]=20'h0602a; esym[ 389]=20'h077bb;
    esym[ 390]=20'h03007; esym[ 391]=20'h037f8; esym[ 392]=20'h05011; esym[ 393]=20'h06021;
    esym[ 394]=20'h067df; esym[ 395]=20'h03005; esym[ 396]=20'h067cd; esym[ 397]=20'h067d2;
    esym[ 398]=20'h0501d; esym[ 399]=20'h077be; esym[ 400]=20'h057ed; esym[ 401]=20'h05017;
    esym[ 402]=20'h05015; esym[ 403]=20'h05010; esym[ 404]=20'h067c2; esym[ 405]=20'h057e6;
    esym[ 406]=20'h02003; esym[ 407]=20'h07073; esym[ 408]=20'h067da; esym[ 409]=20'h0400f;
    esym[ 410]=20'h017fe; esym[ 411]=20'h05010; esym[ 412]=20'h02003; esym[ 413]=20'h067d2;
    esym[ 414]=20'h0603d; esym[ 415]=20'h047f5; esym[ 416]=20'h07042; esym[ 417]=20'h067dd;
    esym[ 418]=20'h057ea; esym[ 419]=20'h05014; esym[ 420]=20'h07050; esym[ 421]=20'h057e2;
    esym[ 422]=20'h057e1; esym[ 423]=20'h0602c; esym[ 424]=20'h067d1; esym[ 425]=20'h057e0;
    esym[ 426]=20'h057ec; esym[ 427]=20'h027fc; esym[ 428]=20'h05018; esym[ 429]=20'h0501b;
    esym[ 430]=20'h057e9; esym[ 431]=20'h06029; esym[ 432]=20'h0602a; esym[ 433]=20'h047f0;
    esym[ 434]=20'h02002; esym[ 435]=20'h06028; esym[ 436]=20'h0603d; esym[ 437]=20'h067c0;
    esym[ 438]=20'h047f0; esym[ 439]=20'h057eb; esym[ 440]=20'h077b5; esym[ 441]=20'h067d0;
                                       
    esym[ 442]=20'h096e1; esym[ 443]=20'h037fb; esym[ 444]=20'h0778e; esym[ 445]=20'h047f4;
    esym[ 446]=20'h067c9; esym[ 447]=20'h077b8; esym[ 448]=20'h047f7; esym[ 449]=20'h077a7;
    esym[ 450]=20'h037fb; esym[ 451]=20'h05014; esym[ 452]=20'h067cc; esym[ 453]=20'h047f2;
    esym[ 454]=20'h027fc; esym[ 455]=20'h03005; esym[ 456]=20'h057ee; esym[ 457]=20'h0400a;
    esym[ 458]=20'h067dc; esym[ 459]=20'h037fb; esym[ 460]=20'h0400c; esym[ 461]=20'h067db;
    esym[ 462]=20'h067c8; esym[ 463]=20'h0501b; esym[ 464]=20'h0400c; esym[ 465]=20'h06037;
    esym[ 466]=20'h04009; esym[ 467]=20'h05013; esym[ 468]=20'h057e3; esym[ 469]=20'h037f9;
    esym[ 470]=20'h067d4; esym[ 471]=20'h0400d; esym[ 472]=20'h07040; esym[ 473]=20'h037fa;
    esym[ 474]=20'h0400e; esym[ 475]=20'h0602c; esym[ 476]=20'h057e1; esym[ 477]=20'h05013;
    esym[ 478]=20'h06021; esym[ 479]=20'h0501b; esym[ 480]=20'h037fb; esym[ 481]=20'h06021;
    esym[ 482]=20'h05019; esym[ 483]=20'h0400d; esym[ 484]=20'h02002; esym[ 485]=20'h027fc;
    esym[ 486]=20'h037f9; esym[ 487]=20'h0400d; esym[ 488]=20'h0603d; esym[ 489]=20'h017fe;
    esym[ 490]=20'h067d1; esym[ 491]=20'h057e4; esym[ 492]=20'h02002; esym[ 493]=20'h057e6;
    esym[ 494]=20'h067ca; esym[ 495]=20'h067cd; esym[ 496]=20'h05017; esym[ 497]=20'h05016;
    esym[ 498]=20'h057ee; esym[ 499]=20'h067c4; esym[ 500]=20'h03006; esym[ 501]=20'h047f0;
    esym[ 502]=20'h057e1; esym[ 503]=20'h057e6; esym[ 504]=20'h03007; esym[ 505]=20'h05010;
                                       
    esym[ 506]=20'h0b3ff; esym[ 507]=20'h02002; esym[ 508]=20'h02002; esym[ 509]=20'h02002;
    esym[ 510]=20'h02002; esym[ 511]=20'h02002; esym[ 512]=20'h02002; esym[ 513]=20'h02002;
    esym[ 514]=20'h02002; esym[ 515]=20'h02002; esym[ 516]=20'h12002; esym[ 517]=20'h02002;
    esym[ 518]=20'h02002; esym[ 519]=20'h12002; esym[ 520]=20'h02002; esym[ 521]=20'h02002;
    esym[ 522]=20'h02002; esym[ 523]=20'h02002; esym[ 524]=20'h02002; esym[ 525]=20'h02002;
    esym[ 526]=20'h02002; esym[ 527]=20'h02002; esym[ 528]=20'h02002; esym[ 529]=20'h02002;
    esym[ 530]=20'h02002; esym[ 531]=20'h02002; esym[ 532]=20'h02002; esym[ 533]=20'h02002;
    esym[ 534]=20'h02002; esym[ 535]=20'h02002; esym[ 536]=20'h02002; esym[ 537]=20'h02002;
    esym[ 538]=20'h02002; esym[ 539]=20'h02002; esym[ 540]=20'h02002; esym[ 541]=20'h02002;
    esym[ 542]=20'h02002; esym[ 543]=20'h01001; esym[ 544]=20'h02002; esym[ 545]=20'h02002;
    esym[ 546]=20'h02002; esym[ 547]=20'h02002; esym[ 548]=20'h02002; esym[ 549]=20'h02002;
    esym[ 550]=20'h02002; esym[ 551]=20'h02002; esym[ 552]=20'h02002; esym[ 553]=20'h02002;
    esym[ 554]=20'h02002; esym[ 555]=20'h02002; esym[ 556]=20'h02002; esym[ 557]=20'h02002;
    esym[ 558]=20'h02002; esym[ 559]=20'h02002; esym[ 560]=20'h02002; esym[ 561]=20'h02002;
    esym[ 562]=20'h02002; esym[ 563]=20'h02002; esym[ 564]=20'h02002; esym[ 565]=20'h02002;
    esym[ 566]=20'h02002; esym[ 567]=20'h02002;
                                            
    esym[ 568]=20'h05010; esym[ 569]=20'h03004; esym[ 570]=20'h03004; esym[ 571]=20'h057ea;
    esym[ 572]=20'h01001; esym[ 573]=20'h057ea; esym[ 574]=20'h047f2; esym[ 575]=20'h037f9;
    esym[ 576]=20'h037f9; esym[ 577]=20'h047f2; esym[ 578]=20'h05010; esym[ 579]=20'h037fb;
    esym[ 580]=20'h0501b; esym[ 581]=20'h037fb; esym[ 582]=20'h05010; esym[ 583]=20'h05013;
    esym[ 584]=20'h03004; esym[ 585]=20'h05010; esym[ 586]=20'h05010; esym[ 587]=20'h03004;
    esym[ 588]=20'h05013; esym[ 589]=20'h047f6; esym[ 590]=20'h03005; esym[ 591]=20'h057ea;
    esym[ 592]=20'h0400a; esym[ 593]=20'h057ea; esym[ 594]=20'h03005; esym[ 595]=20'h047f6;
    esym[ 596]=20'h057e8; esym[ 597]=20'h027fc; esym[ 598]=20'h057e6; esym[ 599]=20'h047f2;
    esym[ 600]=20'h047f2; esym[ 601]=20'h057e6; esym[ 602]=20'h027fc; esym[ 603]=20'h057e8;
    esym[ 604]=20'h037f8; esym[ 605]=20'h0400b; esym[ 606]=20'h047f0; esym[ 607]=20'h05010;
    esym[ 608]=20'h047f0; esym[ 609]=20'h0400b; esym[ 610]=20'h037f8; esym[ 611]=20'h0501d;
    esym[ 612]=20'h03007; esym[ 613]=20'h05013; esym[ 614]=20'h05013; esym[ 615]=20'h03007;
    esym[ 616]=20'h0501d; esym[ 617]=20'h05011; esym[ 618]=20'h047f6; esym[ 619]=20'h05016;
    esym[ 620]=20'h047f6; esym[ 621]=20'h05011; esym[ 622]=20'h057e8; esym[ 623]=20'h047f4;
    esym[ 624]=20'h047f4; esym[ 625]=20'h057e8; esym[ 626]=20'h057e5; esym[ 627]=20'h03005;
    esym[ 628]=20'h057e5; esym[ 629]=20'h0400c; esym[ 630]=20'h0400c; esym[ 631]=20'h0501f;
                                        
    esym[ 632]=20'h0a3f8; esym[ 633]=20'h027fd; esym[ 634]=20'h027fd; esym[ 635]=20'h027fd;
    esym[ 636]=20'h027fd; esym[ 637]=20'h027fd; esym[ 638]=20'h027fd; esym[ 639]=20'h027fd;
    esym[ 640]=20'h027fd; esym[ 641]=20'h027fd; esym[ 642]=20'h127fd; esym[ 643]=20'h027fd;
    esym[ 644]=20'h027fd; esym[ 645]=20'h127fd; esym[ 646]=20'h027fd; esym[ 647]=20'h027fd;
    esym[ 648]=20'h027fd; esym[ 649]=20'h027fd; esym[ 650]=20'h027fd; esym[ 651]=20'h027fd;
    esym[ 652]=20'h027fd; esym[ 653]=20'h027fd; esym[ 654]=20'h027fd; esym[ 655]=20'h027fd;
    esym[ 656]=20'h027fd; esym[ 657]=20'h027fd; esym[ 658]=20'h027fd; esym[ 659]=20'h027fd;
    esym[ 660]=20'h027fd; esym[ 661]=20'h027fd; esym[ 662]=20'h027fd; esym[ 663]=20'h027fd;
    esym[ 664]=20'h027fd; esym[ 665]=20'h027fd; esym[ 666]=20'h027fd; esym[ 667]=20'h027fd;
    esym[ 668]=20'h027fd; esym[ 669]=20'h017fe; esym[ 670]=20'h027fd; esym[ 671]=20'h027fd;
    esym[ 672]=20'h027fd; esym[ 673]=20'h027fd; esym[ 674]=20'h027fd; esym[ 675]=20'h027fd;
    esym[ 676]=20'h027fd; esym[ 677]=20'h027fd; esym[ 678]=20'h027fd; esym[ 679]=20'h027fd;
    esym[ 680]=20'h027fd; esym[ 681]=20'h027fd; esym[ 682]=20'h027fd; esym[ 683]=20'h027fd;
    esym[ 684]=20'h027fd; esym[ 685]=20'h027fd; esym[ 686]=20'h027fd; esym[ 687]=20'h027fd;
    esym[ 688]=20'h027fd; esym[ 689]=20'h027fd; esym[ 690]=20'h027fd; esym[ 691]=20'h027fd;
    esym[ 692]=20'h027fd; esym[ 693]=20'h027fd;
                                            
    esym[ 694]=20'h0877f; esym[ 695]=20'h0a5b7; esym[ 696]=20'h467c2; esym[ 697]=20'h857ed;
    esym[ 698]=20'hc37fa; esym[ 699]=20'h00000;
                                       
    esym[ 700]=20'h0873c; esym[ 701]=20'h027fd; esym[ 702]=20'h057ea; esym[ 703]=20'h047f6;
    esym[ 704]=20'h05015; esym[ 705]=20'h03004; esym[ 706]=20'h05016; esym[ 707]=20'h067dc;
    esym[ 708]=20'h047f0; esym[ 709]=20'h05012; esym[ 710]=20'h03004; esym[ 711]=20'h05015;
    esym[ 712]=20'h037f9; esym[ 713]=20'h037fa; esym[ 714]=20'h057e6; esym[ 715]=20'h067d5;
    esym[ 716]=20'h037f9; esym[ 717]=20'h05010; esym[ 718]=20'h057ed; esym[ 719]=20'h05013;
    esym[ 720]=20'h017fe; esym[ 721]=20'h03005; esym[ 722]=20'h027fc; esym[ 723]=20'h027fd;
    esym[ 724]=20'h047f2; esym[ 725]=20'h05015; esym[ 726]=20'h047f4; esym[ 727]=20'h037f9;
    esym[ 728]=20'h05011; esym[ 729]=20'h047f2; esym[ 730]=20'h0400e; esym[ 731]=20'h05011;
    esym[ 732]=20'h02003; esym[ 733]=20'h02002; esym[ 734]=20'h0400e; esym[ 735]=20'h057e6;
    esym[ 736]=20'h037fb; esym[ 737]=20'h067dc; esym[ 738]=20'h05014; esym[ 739]=20'h0501d;
    esym[ 740]=20'h047f5; esym[ 741]=20'h047f5; esym[ 742]=20'h037fb; esym[ 743]=20'h047f6;
    esym[ 744]=20'h047f5; esym[ 745]=20'h0400c; esym[ 746]=20'h05010; esym[ 747]=20'h02003;
    esym[ 748]=20'h0501e; esym[ 749]=20'h047f6; esym[ 750]=20'h05011; esym[ 751]=20'h04008;
    esym[ 752]=20'h057e9; esym[ 753]=20'h057ea; esym[ 754]=20'h0501e; esym[ 755]=20'h05014;
    esym[ 756]=20'h027fd; esym[ 757]=20'h05010; esym[ 758]=20'h127fc; esym[ 759]=20'h057e7;
    esym[ 760]=20'h0400e; esym[ 761]=20'h057ec; esym[ 762]=20'h037fb;
                                       
    esym[ 763]=20'h05016; esym[ 764]=20'h027fd; esym[ 765]=20'h02002; esym[ 766]=20'h02002;
    esym[ 767]=20'h03007; esym[ 768]=20'h02003; esym[ 769]=20'h02003; esym[ 770]=20'h02002;
    esym[ 771]=20'h017fe; esym[ 772]=20'h02003; esym[ 773]=20'h03005; esym[ 774]=20'h02002;
    esym[ 775]=20'h02002; esym[ 776]=20'h02002; esym[ 777]=20'h027fd; esym[ 778]=20'h127fd;
    esym[ 779]=20'h117fe; esym[ 780]=20'h03006; esym[ 781]=20'h017fe; esym[ 782]=20'h017fe;
    esym[ 783]=20'h017fe; esym[ 784]=20'h317fe; esym[ 785]=20'h01001; esym[ 786]=20'h017fe;
    esym[ 787]=20'h11001; esym[ 788]=20'h017fe; esym[ 789]=20'h117fe; esym[ 790]=20'h317fe;
    esym[ 791]=20'h21001; esym[ 792]=20'hf0000; esym[ 793]=20'h317fe; esym[ 794]=20'h11001;
    esym[ 795]=20'h00000;
                                       
    esym[ 796]=20'h057e7; esym[ 797]=20'h017fe; esym[ 798]=20'h01001; esym[ 799]=20'h02002;
    esym[ 800]=20'h027fc; esym[ 801]=20'h0400a; esym[ 802]=20'h01001; esym[ 803]=20'h01001;
    esym[ 804]=20'h03005; esym[ 805]=20'h03004; esym[ 806]=20'h017fe; esym[ 807]=20'h02002;
    esym[ 808]=20'h11001; esym[ 809]=20'h117fe; esym[ 810]=20'h027fd; esym[ 811]=20'h13004;
    esym[ 812]=20'h027fd; esym[ 813]=20'h01001; esym[ 814]=20'h117fe; esym[ 815]=20'h017fe;
    esym[ 816]=20'h027fd; esym[ 817]=20'h02002; esym[ 818]=20'h21001; esym[ 819]=20'h217fe;
    esym[ 820]=20'h017fe; esym[ 821]=20'h11001; esym[ 822]=20'h42002; esym[ 823]=20'hd1001;
    esym[ 824]=20'h41001; esym[ 825]=20'h317fe; esym[ 826]=20'h00000;
                                       
    esym[ 827]=20'h0501a; esym[ 828]=20'h03004; esym[ 829]=20'h037fb; esym[ 830]=20'h037f9;
    esym[ 831]=20'h037fb; esym[ 832]=20'h037fa; esym[ 833]=20'h017fe; esym[ 834]=20'h017fe;
    esym[ 835]=20'h02003; esym[ 836]=20'h12002; esym[ 837]=20'h017fe; esym[ 838]=20'h02003;
    esym[ 839]=20'h017fe; esym[ 840]=20'h01001; esym[ 841]=20'h027fd; esym[ 842]=20'h01001;
    esym[ 843]=20'h01001; esym[ 844]=20'h12003; esym[ 845]=20'h01001; esym[ 846]=20'h01001;
    esym[ 847]=20'h11001; esym[ 848]=20'h01001; esym[ 849]=20'h017fe; esym[ 850]=20'h117fe;
    esym[ 851]=20'h11001; esym[ 852]=20'h417fe; esym[ 853]=20'h81001; esym[ 854]=20'h217fe;
    esym[ 855]=20'h617fe; esym[ 856]=20'h41001; esym[ 857]=20'h117fe; esym[ 858]=20'h00000;
                                       
    esym[ 859]=20'h067df; esym[ 860]=20'h00000;
                                      
    esym[ 861]=20'h05019; esym[ 862]=20'h037fb; esym[ 863]=20'h017fe; esym[ 864]=20'h03004;
    esym[ 865]=20'h017fe; esym[ 866]=20'h02002; esym[ 867]=20'h037f8; esym[ 868]=20'h037f9;
    esym[ 869]=20'h02002; esym[ 870]=20'h01001; esym[ 871]=20'h117fe; esym[ 872]=20'h017fe;
    esym[ 873]=20'h02002; esym[ 874]=20'h02003; esym[ 875]=20'h11001; esym[ 876]=20'h02002;
    esym[ 877]=20'h017fe; esym[ 878]=20'h02003; esym[ 879]=20'h01001; esym[ 880]=20'h01001;
    esym[ 881]=20'h017fe; esym[ 882]=20'h01001; esym[ 883]=20'h01001; esym[ 884]=20'h017fe;
    esym[ 885]=20'h117fe; esym[ 886]=20'h317fe; esym[ 887]=20'h017fe; esym[ 888]=20'h21001;
    esym[ 889]=20'h317fe; esym[ 890]=20'h117fe; esym[ 891]=20'h01001; esym[ 892]=20'h01001;
    esym[ 893]=20'h117fe; esym[ 894]=20'h017fe; esym[ 895]=20'h017fe; esym[ 896]=20'h017fe;
    esym[ 897]=20'h517fe; esym[ 898]=20'h61001; esym[ 899]=20'h00000;
                                      
    esym[ 900]=20'h057e6; esym[ 901]=20'h02003; esym[ 902]=20'h037fa; esym[ 903]=20'h027fc;
    esym[ 904]=20'h01001; esym[ 905]=20'h01001; esym[ 906]=20'h02002; esym[ 907]=20'h037fb;
    esym[ 908]=20'h017fe; esym[ 909]=20'h01001; esym[ 910]=20'h017fe; esym[ 911]=20'h017fe;
    esym[ 912]=20'h017fe; esym[ 913]=20'h017fe; esym[ 914]=20'h02003; esym[ 915]=20'h017fe;
    esym[ 916]=20'h027fd; esym[ 917]=20'h01001; esym[ 918]=20'h017fe; esym[ 919]=20'h027fd;
    esym[ 920]=20'h01001; esym[ 921]=20'h32002; esym[ 922]=20'h01001; esym[ 923]=20'h01001;
    esym[ 924]=20'h117fe; esym[ 925]=20'h017fe; esym[ 926]=20'h117fe; esym[ 927]=20'h017fe;
    esym[ 928]=20'h917fe; esym[ 929]=20'h01001; esym[ 930]=20'h11001; esym[ 931]=20'h117fe;
    esym[ 932]=20'h417fe; esym[ 933]=20'h017fe; esym[ 934]=20'h61001; esym[ 935]=20'h00000;
                                       
    esym[ 936]=20'h05017; esym[ 937]=20'h017fe; esym[ 938]=20'h117fe; esym[ 939]=20'h01001;
    esym[ 940]=20'h037f9; esym[ 941]=20'h03005; esym[ 942]=20'h027fd; esym[ 943]=20'h027fd;
    esym[ 944]=20'h017fe; esym[ 945]=20'h01001; esym[ 946]=20'h11001; esym[ 947]=20'h117fe;
    esym[ 948]=20'h027fd; esym[ 949]=20'h017fe; esym[ 950]=20'h02003; esym[ 951]=20'h01001;
    esym[ 952]=20'h027fd; esym[ 953]=20'h01001; esym[ 954]=20'h017fe; esym[ 955]=20'h027fd;
    esym[ 956]=20'h017fe; esym[ 957]=20'h01001; esym[ 958]=20'h01001; esym[ 959]=20'h017fe;
    esym[ 960]=20'h21001; esym[ 961]=20'h01001; esym[ 962]=20'h01001; esym[ 963]=20'h31001;
    esym[ 964]=20'h31001; esym[ 965]=20'h01001; esym[ 966]=20'h21001; esym[ 967]=20'h817fe;
    esym[ 968]=20'h017fe; esym[ 969]=20'h817fe; esym[ 970]=20'h00000;
                                       
    esym[ 971]=20'h05016; esym[ 972]=20'h027fd; esym[ 973]=20'h037f9; esym[ 974]=20'h017fe;
    esym[ 975]=20'h13004; esym[ 976]=20'h027fc; esym[ 977]=20'h01001; esym[ 978]=20'h03005;
    esym[ 979]=20'h027fc; esym[ 980]=20'h127fd; esym[ 981]=20'h02002; esym[ 982]=20'h017fe;
    esym[ 983]=20'h027fd; esym[ 984]=20'h11001; esym[ 985]=20'h137fb; esym[ 986]=20'h02002;
    esym[ 987]=20'h02002; esym[ 988]=20'h11001; esym[ 989]=20'h017fe; esym[ 990]=20'h027fd;
    esym[ 991]=20'h017fe; esym[ 992]=20'h11001; esym[ 993]=20'h017fe; esym[ 994]=20'h017fe;
    esym[ 995]=20'h017fe; esym[ 996]=20'h117fe; esym[ 997]=20'h017fe; esym[ 998]=20'h51001;
    esym[ 999]=20'h117fe; esym[1000]=20'h017fe; esym[1001]=20'h917fe; esym[1002]=20'h117fe;
    esym[1003]=20'h00000;
                                         
  end

                                                                        
                                                                        
                                                                            
  initial begin
    nsym[ 0]=   2; qsel[ 0]=0; mode[ 0]=0;            
    nsym[ 1]=   2; qsel[ 1]=0; mode[ 1]=0;            
    nsym[ 2]=   2; qsel[ 2]=0; mode[ 2]=0;             
    nsym[ 3]=   2; qsel[ 3]=0; mode[ 3]=0;              
    nsym[ 4]=   2; qsel[ 4]=0; mode[ 4]=0;              
    nsym[ 5]=   2; qsel[ 5]=0; mode[ 5]=0;             
    nsym[ 6]=  16; qsel[ 6]=0; mode[ 6]=0;              
    nsym[ 7]=  16; qsel[ 7]=0; mode[ 7]=0;              
    nsym[ 8]=  24; qsel[ 8]=0; mode[ 8]=0;              
    nsym[ 9]=  25; qsel[ 9]=0; mode[ 9]=0;              
    nsym[10]=  17; qsel[10]=0; mode[10]=0;              
    nsym[11]=   4; qsel[11]=0; mode[11]=0;          
    nsym[12]=   5; qsel[12]=0; mode[12]=0;          
    nsym[13]=  37; qsel[13]=0; mode[13]=0;         
    nsym[14]=  24; qsel[14]=0; mode[14]=0;         
    nsym[15]=  37; qsel[15]=0; mode[15]=0;         
    nsym[16]=  30; qsel[16]=0; mode[16]=0;         
    nsym[17]=  32; qsel[17]=0; mode[17]=0;         
    nsym[18]=  34; qsel[18]=0; mode[18]=0;         
    nsym[19]=   3; qsel[19]=0; mode[19]=0;            
    nsym[20]=   2; qsel[20]=0; mode[20]=0;            
    nsym[21]=   4; qsel[21]=0; mode[21]=0;            
    nsym[22]=  21; qsel[22]=1; mode[22]=0;          
    nsym[23]=  14; qsel[23]=1; mode[23]=0;          
    nsym[24]=  19; qsel[24]=1; mode[24]=0;          
    nsym[25]=   2; qsel[25]=1; mode[25]=0;              
    nsym[26]=  64; qsel[26]=2; mode[26]=0;          
    nsym[27]=  64; qsel[27]=2; mode[27]=0;          
    nsym[28]=  62; qsel[28]=2; mode[28]=0;               
    nsym[29]=  64; qsel[29]=2; mode[29]=0;           
    nsym[30]=  62; qsel[30]=2; mode[30]=0;               
    nsym[31]=   6; qsel[31]=2; mode[31]=0;           
    nsym[32]=  63; qsel[32]=3; mode[32]=0;          
    nsym[33]=  33; qsel[33]=0; mode[33]=1;          
    nsym[34]=  31; qsel[34]=0; mode[34]=1;          
    nsym[35]=  32; qsel[35]=0; mode[35]=1;          
    nsym[36]=   2; qsel[36]=0; mode[36]=1;          
    nsym[37]=  39; qsel[37]=0; mode[37]=2;         
    nsym[38]=  36; qsel[38]=0; mode[38]=3;          
    nsym[39]=  35; qsel[39]=0; mode[39]=4;          
    nsym[40]=  33; qsel[40]=0; mode[40]=5;            
  end

                                                                         
  initial begin
    qrom[0][ 0]=8'd 16; qrom[0][ 1]=8'd 11; qrom[0][ 2]=8'd 12; qrom[0][ 3]=8'd 14; qrom[0][ 4]=8'd 12; qrom[0][ 5]=8'd 10; qrom[0][ 6]=8'd 16; qrom[0][ 7]=8'd 14;
    qrom[0][ 8]=8'd 13; qrom[0][ 9]=8'd 14; qrom[0][10]=8'd 18; qrom[0][11]=8'd 17; qrom[0][12]=8'd 16; qrom[0][13]=8'd 19; qrom[0][14]=8'd 24; qrom[0][15]=8'd 40;
    qrom[0][16]=8'd 26; qrom[0][17]=8'd 24; qrom[0][18]=8'd 22; qrom[0][19]=8'd 22; qrom[0][20]=8'd 24; qrom[0][21]=8'd 49; qrom[0][22]=8'd 35; qrom[0][23]=8'd 37;
    qrom[0][24]=8'd 29; qrom[0][25]=8'd 40; qrom[0][26]=8'd 58; qrom[0][27]=8'd 51; qrom[0][28]=8'd 61; qrom[0][29]=8'd 60; qrom[0][30]=8'd 57; qrom[0][31]=8'd 51;
    qrom[0][32]=8'd 56; qrom[0][33]=8'd 55; qrom[0][34]=8'd 64; qrom[0][35]=8'd 72; qrom[0][36]=8'd 92; qrom[0][37]=8'd 78; qrom[0][38]=8'd 64; qrom[0][39]=8'd 68;
    qrom[0][40]=8'd 87; qrom[0][41]=8'd 69; qrom[0][42]=8'd 55; qrom[0][43]=8'd 56; qrom[0][44]=8'd 80; qrom[0][45]=8'd109; qrom[0][46]=8'd 81; qrom[0][47]=8'd 87;
    qrom[0][48]=8'd 95; qrom[0][49]=8'd 98; qrom[0][50]=8'd103; qrom[0][51]=8'd104; qrom[0][52]=8'd103; qrom[0][53]=8'd 62; qrom[0][54]=8'd 77; qrom[0][55]=8'd113;
    qrom[0][56]=8'd121; qrom[0][57]=8'd112; qrom[0][58]=8'd100; qrom[0][59]=8'd120; qrom[0][60]=8'd 92; qrom[0][61]=8'd101; qrom[0][62]=8'd103; qrom[0][63]=8'd 99;
                
    qrom[1][ 0]=8'd 17; qrom[1][ 1]=8'd 18; qrom[1][ 2]=8'd 18; qrom[1][ 3]=8'd 24; qrom[1][ 4]=8'd 21; qrom[1][ 5]=8'd 24; qrom[1][ 6]=8'd 47; qrom[1][ 7]=8'd 26;
    qrom[1][ 8]=8'd 26; qrom[1][ 9]=8'd 47; qrom[1][10]=8'd 99; qrom[1][11]=8'd 66; qrom[1][12]=8'd 56; qrom[1][13]=8'd 66; qrom[1][14]=8'd 99; qrom[1][15]=8'd 99;
    qrom[1][16]=8'd 99; qrom[1][17]=8'd 99; qrom[1][18]=8'd 99; qrom[1][19]=8'd 99; qrom[1][20]=8'd 99; qrom[1][21]=8'd 99; qrom[1][22]=8'd 99; qrom[1][23]=8'd 99;
    qrom[1][24]=8'd 99; qrom[1][25]=8'd 99; qrom[1][26]=8'd 99; qrom[1][27]=8'd 99; qrom[1][28]=8'd 99; qrom[1][29]=8'd 99; qrom[1][30]=8'd 99; qrom[1][31]=8'd 99;
    qrom[1][32]=8'd 99; qrom[1][33]=8'd 99; qrom[1][34]=8'd 99; qrom[1][35]=8'd 99; qrom[1][36]=8'd 99; qrom[1][37]=8'd 99; qrom[1][38]=8'd 99; qrom[1][39]=8'd 99;
    qrom[1][40]=8'd 99; qrom[1][41]=8'd 99; qrom[1][42]=8'd 99; qrom[1][43]=8'd 99; qrom[1][44]=8'd 99; qrom[1][45]=8'd 99; qrom[1][46]=8'd 99; qrom[1][47]=8'd 99;
    qrom[1][48]=8'd 99; qrom[1][49]=8'd 99; qrom[1][50]=8'd 99; qrom[1][51]=8'd 99; qrom[1][52]=8'd 99; qrom[1][53]=8'd 99; qrom[1][54]=8'd 99; qrom[1][55]=8'd 99;
    qrom[1][56]=8'd 99; qrom[1][57]=8'd 99; qrom[1][58]=8'd 99; qrom[1][59]=8'd 99; qrom[1][60]=8'd 99; qrom[1][61]=8'd 99; qrom[1][62]=8'd 99; qrom[1][63]=8'd 99;
                
    qrom[2][ 0]=8'd  1; qrom[2][ 1]=8'd  1; qrom[2][ 2]=8'd  1; qrom[2][ 3]=8'd  1; qrom[2][ 4]=8'd  1; qrom[2][ 5]=8'd  1; qrom[2][ 6]=8'd  1; qrom[2][ 7]=8'd  1;
    qrom[2][ 8]=8'd  1; qrom[2][ 9]=8'd  1; qrom[2][10]=8'd  1; qrom[2][11]=8'd  1; qrom[2][12]=8'd  1; qrom[2][13]=8'd  1; qrom[2][14]=8'd  1; qrom[2][15]=8'd  1;
    qrom[2][16]=8'd  1; qrom[2][17]=8'd  1; qrom[2][18]=8'd  1; qrom[2][19]=8'd  1; qrom[2][20]=8'd  1; qrom[2][21]=8'd  1; qrom[2][22]=8'd  1; qrom[2][23]=8'd  1;
    qrom[2][24]=8'd  1; qrom[2][25]=8'd  1; qrom[2][26]=8'd  1; qrom[2][27]=8'd  1; qrom[2][28]=8'd  1; qrom[2][29]=8'd  1; qrom[2][30]=8'd  1; qrom[2][31]=8'd  1;
    qrom[2][32]=8'd  1; qrom[2][33]=8'd  1; qrom[2][34]=8'd  1; qrom[2][35]=8'd  1; qrom[2][36]=8'd  1; qrom[2][37]=8'd  1; qrom[2][38]=8'd  1; qrom[2][39]=8'd  1;
    qrom[2][40]=8'd  1; qrom[2][41]=8'd  1; qrom[2][42]=8'd  1; qrom[2][43]=8'd  1; qrom[2][44]=8'd  1; qrom[2][45]=8'd  1; qrom[2][46]=8'd  1; qrom[2][47]=8'd  1;
    qrom[2][48]=8'd  1; qrom[2][49]=8'd  1; qrom[2][50]=8'd  1; qrom[2][51]=8'd  1; qrom[2][52]=8'd  1; qrom[2][53]=8'd  1; qrom[2][54]=8'd  1; qrom[2][55]=8'd  1;
    qrom[2][56]=8'd  1; qrom[2][57]=8'd  1; qrom[2][58]=8'd  1; qrom[2][59]=8'd  1; qrom[2][60]=8'd  1; qrom[2][61]=8'd  1; qrom[2][62]=8'd  1; qrom[2][63]=8'd  1;
                
    qrom[3][ 0]=8'd  2; qrom[3][ 1]=8'd  2; qrom[3][ 2]=8'd  2; qrom[3][ 3]=8'd  2; qrom[3][ 4]=8'd  2; qrom[3][ 5]=8'd  2; qrom[3][ 6]=8'd  2; qrom[3][ 7]=8'd  2;
    qrom[3][ 8]=8'd  2; qrom[3][ 9]=8'd  2; qrom[3][10]=8'd  2; qrom[3][11]=8'd  2; qrom[3][12]=8'd  2; qrom[3][13]=8'd  2; qrom[3][14]=8'd  2; qrom[3][15]=8'd  2;
    qrom[3][16]=8'd  2; qrom[3][17]=8'd  2; qrom[3][18]=8'd  2; qrom[3][19]=8'd  2; qrom[3][20]=8'd  2; qrom[3][21]=8'd  2; qrom[3][22]=8'd  2; qrom[3][23]=8'd  2;
    qrom[3][24]=8'd  2; qrom[3][25]=8'd  2; qrom[3][26]=8'd  2; qrom[3][27]=8'd  2; qrom[3][28]=8'd  2; qrom[3][29]=8'd  2; qrom[3][30]=8'd  2; qrom[3][31]=8'd  2;
    qrom[3][32]=8'd  2; qrom[3][33]=8'd  2; qrom[3][34]=8'd  2; qrom[3][35]=8'd  2; qrom[3][36]=8'd  2; qrom[3][37]=8'd  2; qrom[3][38]=8'd  2; qrom[3][39]=8'd  2;
    qrom[3][40]=8'd  2; qrom[3][41]=8'd  2; qrom[3][42]=8'd  2; qrom[3][43]=8'd  2; qrom[3][44]=8'd  2; qrom[3][45]=8'd  2; qrom[3][46]=8'd  2; qrom[3][47]=8'd  2;
    qrom[3][48]=8'd  2; qrom[3][49]=8'd  2; qrom[3][50]=8'd  2; qrom[3][51]=8'd  2; qrom[3][52]=8'd  2; qrom[3][53]=8'd  2; qrom[3][54]=8'd  2; qrom[3][55]=8'd  2;
    qrom[3][56]=8'd  2; qrom[3][57]=8'd  2; qrom[3][58]=8'd  2; qrom[3][59]=8'd  2; qrom[3][60]=8'd  2; qrom[3][61]=8'd  2; qrom[3][62]=8'd  2; qrom[3][63]=8'd  2;
                
  end

                                                                        
                             
                                                                        
  integer cyc = 0;
  integer pass_count = 0, total_count = 0, total_op_cycles = 0, op_count = 0;
  integer x_events = 0, extra_syms = 0, err_shown = 0;
  integer sym_ptr = 0;                                    
  integer blk_idx = 0;                                   
  integer sym_in_blk = 0;                                            
  integer i, j, k;
  reg [63:0] qseen  = 64'b0;
  reg [63:0] digest = 64'hcbf29ce484222325;
                                              
  integer grading_count = 0, grading_passed = 0;
  integer grading_reset = 0, grading_mid_reset = 0;
  task grading_record;
    input cond;
    input [511:0] label;
    reg [511:0] group_id, check_id;
    begin
      group_id = "F11_stream_protocol";
      check_id = label;
      case (label)
        "symbol": begin
          if (blk_idx <= 5) group_id = "F01_constant_blocks";
          else if (blk_idx <= 10) group_id = "F02_impulses";
          else if (blk_idx <= 12) group_id = "F03_ramps";
          else if (blk_idx <= 18) group_id = "F04_random_blocks";
          else if (blk_idx <= 21) group_id = "F05_smooth_blocks";
          else if (blk_idx <= 32) group_id = "F06_quantisation_tables";
          else if (blk_idx <= 36) group_id = "F07_back_to_back";
          else if (blk_idx <= 39) group_id = "F08_clock_enable";
          else group_id = "F09_post_reset";
          $sformat(check_id, "block_%0d:symbol_%0d", blk_idx, sym_in_blk);
        end
        "douten low during reset": begin
          group_id = "F10_reset_output";
          $sformat(check_id, "initial_%0d", grading_reset);
          grading_reset = grading_reset + 1;
        end
        "douten low during mid-stream reset": begin
          group_id = "F10_reset_output";
          $sformat(check_id, "midstream_%0d", grading_mid_reset);
          grading_mid_reset = grading_mid_reset + 1;
        end
        "all blocks accounted for": check_id = "block_count";
        "expected symbol count": check_id = "symbol_count";
        "no symbols beyond the expected stream": check_id = "no_extra_symbols";
        "no unresolved output bits in enabled cycles": check_id = "defined_outputs";
        "every quantisation address visited": check_id = "table_addresses";
        "block latency bound": begin
          group_id = "F12_block_latency";
          $sformat(check_id, "block_%0d", blk_idx);
        end
      endcase
      grading_count = grading_count + 1;
      if (cond === 1'b1) begin
        grading_passed = grading_passed + 1;
        $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"%0s\",\"passed\":true}", group_id, check_id);
      end else
        $display("IC_ATLAS_FUNCTIONAL_CHECK={\"group_id\":\"%0s\",\"check_id\":\"%0s\",\"passed\":false}", group_id, check_id);
    end
  endtask
                                            

  always @(posedge clk) if (ena) cyc = cyc + 1;

  task chk(input cond, input [511:0] label);
    begin
                                                  
      grading_record(cond, label);
                                                
      total_count = total_count + 1;
      if (cond === 1'b1) pass_count = pass_count + 1;
      else begin
        if (err_shown < 40) $display("FAIL [%0s] at cyc=%0d", label, cyc);
        err_shown = err_shown + 1;
      end
    end
  endtask

  task count_op(input integer lat);
    begin
      chk(lat >= 0 && lat <= 240, "block latency bound");
      total_op_cycles = total_op_cycles + lat;
      op_count = op_count + 1;
    end
  endtask

  task fold(input [19:0] v);
    begin
      digest = (digest ^ {44'b0, v}) * 64'h100000001b3;
    end
  endtask

                                                                        
                                                                     
                                                                    
                             
                                                                        
  reg [19:0] obs;
  always @(negedge clk) if (ena) begin
    if (douten !== 1'b0 && douten !== 1'b1) begin
      x_events = x_events + 1;
    end
    else if (douten === 1'b1) begin
      obs = {rlen, size, amp};
      if (^obs === 1'bx) x_events = x_events + 1;
      fold(obs);
      if (sym_ptr < NS) begin
        chk(obs === esym[sym_ptr], "symbol");
        if (obs !== esym[sym_ptr] && err_shown <= 40)
          $display("  block %0d symbol %0d: got %h expected %h",
                   blk_idx, sym_in_blk, obs, esym[sym_ptr]);
        sym_ptr = sym_ptr + 1;
        sym_in_blk = sym_in_blk + 1;
        if (sym_in_blk == nsym[blk_idx]) begin
          count_op(cyc - dstrb_cyc[blk_idx]);
          blk_idx = blk_idx + 1;
          sym_in_blk = 0;
        end
      end
      else begin
        extra_syms = extra_syms + 1;
      end
    end
    if (^qnt_cnt !== 1'bx) qseen = qseen | (64'b1 << qnt_cnt);
  end

                                                                        
             
                                                                        
  task feed(input integer bi, input integer gap,
            input integer freeze_at, input integer flen);
    begin
      qsel_cur = qsel[bi];
                                                                        
                                                                      
                                                                           
      dstrb <= 1'b1;
      dstrb_cyc[bi] = cyc + 1;
      @(negedge clk);
      dstrb <= 1'b0;
      for (i = 0; i < 64; i = i + 1) begin
        din <= blk[bi][(63-i)*8 +: 8];
        if (freeze_at >= 0 && i == freeze_at) begin
          ena <= 1'b0;
          repeat (flen) @(negedge clk);
          ena <= 1'b1;
        end
        @(negedge clk);
      end
      din <= 8'h00;
      repeat (gap) @(negedge clk);
    end
  endtask

  integer gap_i;
  initial begin : main
    rst   = 1'b0;
    ena   = 1'b1;
    dstrb = 1'b0;
    din   = 8'h00;
    qnt_val = 8'h00;

                                                                         
                                                                     
                                    
    repeat (4) begin
      @(negedge clk);
      chk(douten === 1'b0, "douten low during reset");
    end
    rst = 1'b1;
    repeat (4) @(negedge clk);

    for (j = 0; j < NB; j = j + 1) begin
      gap_i = (mode[j] == 1) ? 0 : GAP;
      case (mode[j])
        2: feed(j, gap_i,  0, 5);
        3: feed(j, gap_i, 20, 7);
        4: feed(j, gap_i, 63, 9);
        5: begin
                                                                  
             rst <= 1'b0;
             repeat (3) begin
               @(negedge clk);
               chk(douten === 1'b0, "douten low during mid-stream reset");
             end
             rst <= 1'b1;
             repeat (4) @(negedge clk);
             feed(j, gap_i, -1, 0);
           end
        default: feed(j, gap_i, -1, 0);
      endcase
    end

                                                                        
    repeat (300) @(negedge clk);

    chk(blk_idx == NB, "all blocks accounted for");
    chk(sym_ptr == NS, "expected symbol count");
    chk(extra_syms == 0, "no symbols beyond the expected stream");
    chk(x_events == 0, "no unresolved output bits in enabled cycles");
    chk(qseen === 64'hffff_ffff_ffff_ffff, "every quantisation address visited");
                                                
    if (grading_count == 1016 + NB && sym_ptr == NS && blk_idx == NB)
      $display("IC_ATLAS_FUNCTIONAL_SUITE_END={\"schema_version\":1,\"check_count\":%0d,\"passed_count\":%0d}", grading_count, grading_passed);
                                              

    $display("IC_ATLAS_DIGEST=%h", digest);
    $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
    $display("IC_ATLAS_METRIC=total_count=%0d", total_count);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d", total_op_cycles);
    $display("IC_ATLAS_METRIC=op_count=%0d", op_count > 0 ? op_count : 1);
    $finish;
  end

  initial begin : watchdog
    wait (cyc >= WDOG);
    $display("FAIL [watchdog] cyc=%0d blocks=%0d symbols=%0d", cyc, blk_idx, sym_ptr);
    $display("IC_ATLAS_DIGEST=%h", digest);
    $display("IC_ATLAS_METRIC=pass_count=%0d", pass_count);
    $display("IC_ATLAS_METRIC=total_count=%0d", total_count);
    $display("IC_ATLAS_METRIC=total_op_cycles=%0d",
             (total_op_cycles > 0) ? total_op_cycles : WDOG);
    $display("IC_ATLAS_METRIC=op_count=%0d", op_count > 0 ? op_count : 1);
    $finish;
  end

endmodule
