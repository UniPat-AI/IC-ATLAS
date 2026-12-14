                                
module jpeg_constants(input [5:0] k,
output reg [1:0] parity, output reg exact_term, exception_term,
output reg [184:0] weights);
always @* begin
case (k)
6'd0: begin parity=2'd0; exact_term=1'b1; exception_term=1'b0; weights=185'h00000000040100401004010040100401004010040100401; end
6'd1: begin parity=2'd1; exact_term=1'b0; exception_term=1'b0; weights=185'h04210004d1c1507144d1c1507144d1c1507144d1c150714; end
6'd2: begin parity=2'd2; exact_term=1'b0; exception_term=1'b0; weights=185'h04210004d1344d134705c1705c15054150541c5314c5314; end
6'd3: begin parity=2'd0; exact_term=1'b0; exception_term=1'b0; weights=185'h0840100731cc731cc5314c5314cf13c4f13c4d1344d1344; end
6'd4: begin parity=2'd3; exact_term=1'b0; exception_term=1'b0; weights=185'h0c188204373474340cd1c1c135074304d0714d0350c5305; end
6'd5: begin parity=2'd0; exact_term=1'b0; exception_term=1'b0; weights=185'h08401007314cf13447314cf13447314cf13447314cf1344; end
6'd6: begin parity=2'd1; exact_term=1'b0; exception_term=1'b0; weights=185'h0801104d0d3cc7141d0d3cc7141d0d3cc7141d0d3cc7141; end
6'd7: begin parity=2'd2; exact_term=1'b0; exception_term=1'b0; weights=185'h08210845c307437d0733134c7444cd4cf131143df0d4305; end
6'd8: begin parity=2'd1; exact_term=1'b0; exception_term=1'b0; weights=185'h08210845c1cc4cd0fc1f13531f043531f1350f4344c4705; end
6'd9: begin parity=2'd2; exact_term=1'b0; exception_term=1'b0; weights=185'h0801104d0f43d0f434f13c4f13cc731cc731c5054150541; end
6'd10: begin parity=2'd0; exact_term=1'b1; exception_term=1'b0; weights=185'h0000008004010040100c0300c0300c0300c030040100401; end
6'd11: begin parity=2'd3; exact_term=1'b0; exception_term=1'b0; weights=185'h06290a347343431f0701f04f10fc1d1cdc1c074304d0714; end
6'd12: begin parity=2'd0; exact_term=1'b0; exception_term=1'b0; weights=185'h080200444510cc3334433144f30cc113cc510ccf3044111; end
6'd13: begin parity=2'd3; exact_term=1'b0; exception_term=1'b0; weights=185'h06290a3471c0c1dd0d0df0473044313cdc3417c10f70314; end
6'd14: begin parity=2'd0; exact_term=1'b1; exception_term=1'b0; weights=185'h00000080040300c010040300c010040300c010040300c01; end
6'd15: begin parity=2'd1; exact_term=1'b0; exception_term=1'b0; weights=185'h0022080505344f1c1505344f1c1505344f1c1505344f1c1; end
6'd16: begin parity=2'd2; exact_term=1'b0; exception_term=1'b0; weights=185'h08210844d31cc713470743d0dc1507c3f0d41c513c4f314; end
6'd17: begin parity=2'd1; exact_term=1'b0; exception_term=1'b0; weights=185'h0821084d1305f41334c7504354cc4df0c1fc47310f5c311; end
6'd18: begin parity=2'd2; exact_term=1'b0; exception_term=1'b0; weights=185'h0821084d1131c4dccc17507c10ff410dc1d704cd4cf1311; end
6'd19: begin parity=2'd1; exact_term=1'b0; exception_term=1'b0; weights=185'h08210844d1c150714c7343f0d3cc7343f0d3c4d1c150714; end
6'd20: begin parity=2'd2; exact_term=1'b0; exception_term=1'b0; weights=185'h002208050541505414d1344d1344f13c4f13c705c1705c1; end
6'd21: begin parity=2'd0; exact_term=1'b0; exception_term=1'b0; weights=185'h08401005314c5314cd1344d1344731cc731ccf13c4f13c4; end
6'd22: begin parity=2'd3; exact_term=1'b0; exception_term=1'b0; weights=185'h082906174304d07144373474340701f04f10fcd1c1c1350; end
6'd23: begin parity=2'd0; exact_term=1'b0; exception_term=1'b0; weights=185'h08401007314cf1344d13c4531ccd13c4531cc7314cf1344; end
6'd24: begin parity=2'd3; exact_term=1'b0; exception_term=1'b0; weights=185'h0a098a070750cd10cd4305d013ccd340437704313cdc341; end
6'd25: begin parity=2'd0; exact_term=1'b0; exception_term=1'b0; weights=185'h084010073344d11cc533c4f114cf114c533c4d11cc73344; end
6'd26: begin parity=2'd3; exact_term=1'b0; exception_term=1'b0; weights=185'h08290617410d70334c13347c1c1d05d04f304c534043f50; end
6'd27: begin parity=2'd0; exact_term=1'b0; exception_term=1'b0; weights=185'h084010053344733c453344733c453344733c453344733c4; end
6'd28: begin parity=2'd1; exact_term=1'b0; exception_term=1'b0; weights=185'h04020844f141d0d344f141d0d344f141d0d344f141d0d34; end
6'd29: begin parity=2'd2; exact_term=1'b0; exception_term=1'b0; weights=185'h0821084c1fd05c10dc4f4473131533114cfc47c30543f50; end
6'd30: begin parity=2'd1; exact_term=1'b0; exception_term=1'b0; weights=185'h08210844cd70c15cc53307d4313f110d7c131c47d043f44; end
6'd31: begin parity=2'd2; exact_term=1'b0; exception_term=1'b0; weights=185'h0821084d0dc1707434f314c513cc71344d31c507c3f0d41; end
6'd32: begin parity=2'd1; exact_term=1'b0; exception_term=1'b0; weights=185'h0821084d0d3cc7141707144d3c3707144d3c3d0d3cc7141; end
6'd33: begin parity=2'd2; exact_term=1'b0; exception_term=1'b0; weights=185'h08210844cd4cf13115c307437d0c17507c10f733134c744; end
6'd34: begin parity=2'd1; exact_term=1'b0; exception_term=1'b0; weights=185'h0821084c1f13531f0f4344c47055c1cc4cd0f43531f1350; end
6'd35: begin parity=2'd2; exact_term=1'b0; exception_term=1'b0; weights=185'h04020844f13c4f13c5054150541d0f43d0f434d1344d134; end
6'd36: begin parity=2'd3; exact_term=1'b0; exception_term=1'b0; weights=185'h06290a2701f04f10f74304d071447343431f04373474340; end
6'd37: begin parity=2'd0; exact_term=1'b0; exception_term=1'b0; weights=185'h08020044433144f30ccf304411144510cc333cc113cc510; end
6'd38: begin parity=2'd3; exact_term=1'b0; exception_term=1'b0; weights=185'h08190a24313cdc341471c0c1dd0d4305d013cd0df047304; end
6'd39: begin parity=2'd0; exact_term=1'b1; exception_term=1'b1; weights=185'h00000080040300c0100c010040300c01004030040300c01; end
6'd40: begin parity=2'd3; exact_term=1'b0; exception_term=1'b0; weights=185'h08190a24311cd43434f1c0c15f0dc307d011cd05d04f304; end
6'd41: begin parity=2'd0; exact_term=1'b0; exception_term=1'b0; weights=185'h08020044433344730cc7304411344d10cc331cc111ccd10; end
6'd42: begin parity=2'd3; exact_term=1'b0; exception_term=1'b0; weights=185'h06290a2701d04710d7c304d0f344f341431d043f147c340; end
6'd43: begin parity=2'd1; exact_term=1'b0; exception_term=1'b0; weights=185'h0821084c1533d1170d414c4c7077c3c4c4d0d43f11733d0; end
6'd44: begin parity=2'd2; exact_term=1'b0; exception_term=1'b0; weights=185'h08210844c5ccd1313d410fc15f043570f4307533114cfc4; end
6'd45: begin parity=2'd1; exact_term=1'b0; exception_term=1'b0; weights=185'h0821084505344f1c1f0f1cc5343f0f1cc5343505344f1c1; end
6'd46: begin parity=2'd2; exact_term=1'b0; exception_term=1'b0; weights=185'h0821084507c3f0d414d31cc71344f314c513c70743d0dc1; end
6'd47: begin parity=2'd1; exact_term=1'b0; exception_term=1'b0; weights=185'h08210844c7504354c7310f5c311d1305f4133c4df0c1fc4; end
6'd48: begin parity=2'd2; exact_term=1'b0; exception_term=1'b0; weights=185'h0821084c17507c10f4cd4cf1311d1131c4dcc5c307437d0; end
6'd49: begin parity=2'd3; exact_term=1'b0; exception_term=1'b0; weights=185'h08190a1d4305d013c4313cdc34170750cd10c471c0c1dd0; end
6'd50: begin parity=2'd0; exact_term=1'b0; exception_term=1'b0; weights=185'h0840100533c4f114cd11cc7334473344d11ccf114c533c4; end
6'd51: begin parity=2'd3; exact_term=1'b0; exception_term=1'b0; weights=185'h0639860d05d04f3047410d703344f1c0c15f0c13347c1c1; end
6'd52: begin parity=2'd0; exact_term=1'b0; exception_term=1'b0; weights=185'h084010053344733c4f11ccd114cf11ccd114c53344733c4; end
6'd53: begin parity=2'd3; exact_term=1'b0; exception_term=1'b0; weights=185'h08190a1d410c7051cc153cd41c0d0370cd3074f341431d0; end
6'd54: begin parity=2'd1; exact_term=1'b0; exception_term=1'b0; weights=185'h08210844f141d0d34c53c37071cc53c37071c4f141d0d34; end
6'd55: begin parity=2'd2; exact_term=1'b0; exception_term=1'b0; weights=185'h0821084533114cfc4c1fd05c10dd410fc15f0c4f4473131; end
6'd56: begin parity=2'd1; exact_term=1'b0; exception_term=1'b0; weights=185'h082108453307d4313c47d043f444cd70c15ccf110d7c131; end
6'd57: begin parity=2'd2; exact_term=1'b0; exception_term=1'b0; weights=185'h08210844f314c513c507c3f0d41d0dc1707434d31cc7134; end
6'd58: begin parity=2'd3; exact_term=1'b0; exception_term=1'b0; weights=185'h06290a14f1c0c15f0d05d04f3044311cd43437410d70334; end
6'd59: begin parity=2'd0; exact_term=1'b0; exception_term=1'b0; weights=185'h0802004cc73044113cc111ccd10443334473044d10cc331; end
6'd60: begin parity=2'd3; exact_term=1'b0; exception_term=1'b0; weights=185'h06290a14f341431d0701d04710dc153cd41c07c304d0f34; end
6'd61: begin parity=2'd1; exact_term=1'b0; exception_term=1'b0; weights=185'h0821084d414c4c70743f11733d0c1533d11707c3c4c4d0d; end
6'd62: begin parity=2'd2; exact_term=1'b0; exception_term=1'b0; weights=185'h0821084d410fc15f0533114cfc44c5ccd1313c1fd05c10d; end
6'd63: begin parity=2'd3; exact_term=1'b0; exception_term=1'b0; weights=185'h04288e0c153cd41c04f341431d0d410c7051c701d04710d; end
default: begin parity=0; exact_term=0; exception_term=0; weights=0; end
endcase
end
endmodule
