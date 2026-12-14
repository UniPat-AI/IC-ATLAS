import zlib
from public_sim import check

INPUTS = "rst data_in:8 data_in_valid"
OUTPUTS = "crc_out:32"


def run(dut, **kwargs):
    dut.step(4,rst=1)
    dut.step(rst=0)
    dut.begin()
    checksum=0
    for i in range(512):
        value = ((73*i+29*i*i) ^ (i>>2)) % 256 if i>=16 else b"example header 1"[i]
        dut.step(data_in=value, data_in_valid=1)
        checksum=zlib.crc32(bytes([value]),checksum)
        check(dut.read("crc_out")==checksum, "CRC data mismatch")
        if i%64==63 and i<511:
            dut.step(3,data_in_valid=0)
            check(dut.read("crc_out")==checksum, "CRC changed during a gap")
