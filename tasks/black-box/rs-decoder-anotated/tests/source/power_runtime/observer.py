"""Private passive own-wave observer renderer; never drives a DUT or TB pin.

The original native testbench is a separate unchanged compilation input. This
source is added as one extra root only; two actual compiled artifacts retain
separate identities. No functional verdict or power arithmetic lives here.
"""
import hashlib
import re
from pathlib import Path

MODULE='chip_own_wave_observer'

def source(scope,precision_fs=1):
    if not isinstance(scope,str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*(?:/[A-Za-z_][A-Za-z0-9_]*)+',scope):
        raise ValueError('explicit canonical TB/DUT component scope required')
    if type(precision_fs)is not int or precision_fs not in (1,1000):
        raise ValueError('first native observer supports actual global precision 1fs or1ps')
    unit='1fs' if precision_fs==1 else '1ps'
    target=scope.replace('/','.')
    return '`timescale '+unit+'/'+unit+'\n'+'''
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
      if(chip_start_fs%'''+str(precision_fs)+'''!=0 || (chip_has_end && chip_end_fs%'''+str(precision_fs)+'''!=0))
        $fatal(1,"own-wave boundary exceeds actual simulator precision");
      #(chip_start_fs/'''+str(precision_fs)+''');
      $dumpfile(chip_wave_path);
      $dumpvars(0,'''+target+''');
      if(chip_has_end)begin #((chip_end_fs-chip_start_fs)/'''+str(precision_fs)+''');$dumpoff;end
    end
  end
endmodule
'''

def source_sha256(scope,precision_fs=1):return hashlib.sha256(source(scope,precision_fs).encode()).hexdigest()

def write(scope,path,precision_fs=1):
    path=Path(path)
    if path.exists():raise ValueError('new observer source path required')
    path.write_text(source(scope,precision_fs));return {'path':str(path.resolve()),'sha256':source_sha256(scope,precision_fs)}
