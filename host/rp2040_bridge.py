"""On the Tiny Tapeout MicroPython REPL run import rp2040_bridge; rp2040_bridge.serve(tt)."""

import binascii
import sys

from ttboard.mode import RPMode


def serve(tt):
    tt.mode = RPMode.ASIC_RP_CONTROL
    tt.clock_project_stop()
    tt.uio_oe_pico.value = 0
    if not tt.shuttle.tt_um_kartar_r1_log8.enable():
        raise RuntimeError("Project selection failed")
    tt.clock_project_stop()
    tt.pins.project_clk_driven_by_RP2(True)
    tt.clk(0)
    tt.uio_oe_pico.value = 255
    reset = None
    try:
        while True:
            line = sys.stdin.readline()
            if not line:
                break
            frame = binascii.unhexlify(line.strip())
            if not 0 < len(frame) <= 96 or len(frame) % 3:
                raise ValueError("bad frame length")
            result = bytearray()
            for i in range(0, len(frame), 3):
                flags = frame[i]
                if (flags & 0xFE) != (6 if i + 3 == len(frame) else 2):
                    raise ValueError("bad flags")
                if reset != (flags & 1):
                    reset = flags & 1
                    tt.reset_project(reset == 0)
                tt.ui_in.value = frame[i + 1]
                tt.uio_in.value = frame[i + 2]
                tt.clk(1)
                tt.clk(0)
                result.append(int(tt.uo_out.value))
            print("@" + binascii.hexlify(result).decode())
    finally:
        tt.uio_oe_pico.value = 0
        tt.clock_project_stop()
