`timescale 1ps/1ps

module chip_own_wave_observer;
  reg [8191:0] chip_wave_path;
  reg [63:0] chip_start_fs,chip_end_fs;
  integer chip_has_end;
  initial begin
    if ($value$plusargs("CHIP_OWN_VCD=%s",chip_wave_path)) begin
      if (!$value$plusargs("CHIP_OWN_START_FS=%d",chip_start_fs))
        $fatal(1,"own-wave start absent");
      chip_has_end=$value$plusargs("CHIP_OWN_END_FS=%d",chip_end_fs);
      if (chip_has_end && chip_end_fs<=chip_start_fs)
        $fatal(1,"own-wave window invalid");
      if(chip_start_fs%1000!=0 || (chip_has_end && chip_end_fs%1000!=0))
        $fatal(1,"own-wave boundary exceeds actual simulator precision");
      #(chip_start_fs/1000);
      $dumpfile(chip_wave_path);
      $dumpvars(0,tb.u);
      if(chip_has_end)begin #((chip_end_fs-chip_start_fs)/1000);$dumpoff;end
    end
  end
endmodule
