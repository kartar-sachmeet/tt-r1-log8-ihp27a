## How it works

Two parallel lanes each hold four Log8 weights. Both lanes consume the same
four activations. The host can reuse the bank across vectors and load the next
bank while reading the last pair of sums. For longer rows, add signed partial
sums on the host before scaling. There is no on-chip model or floating point.

Bit 7 is the sign. Low seven bits m encode magnitude 2^((1-m)/8) for m
from 1 to 127. Both signed zeros have m = 0. For nonzero inputs compute
k = mx + mw - 2. Round 16384 times 2^(-(k mod 8)/8) to nearest integer,
shift right by floor(k/8), then apply the XOR sign. A small lookup table
and shifter implement this product. Divide each signed sum by 16384 to
convert from Q14. Restore any external input and weight scales separately.

Set ui[7:0] to the payload byte. Drive uio[3:0] with the opcode, uio[6:4]
with lane 0 or 1 and uio[7] with reload. The chip never drives uio.
Hold inputs stable through one rising clock edge and sample uo[7:0]
after it settles, before changing inputs. A held command repeats on every
edge. Synchronous low rst_n clears counts and flags even when deselected.
Low ena holds state outside reset and forces uo to zero.

| Opcode | Operation |
|---|---|
| 0 | Status bits 7 to 4 are 1011. Bits 3 to 0 are active, zero, full, done. |
| 1 | Start with ui bit 0 clear, full bank and idle. Clears done and activation count. |
| 2 | Broadcast one activation while active. First replaces old sums. Fourth sets done and ends active. |
| 3 | Append a weight when idle, lane 0 first, four bytes per lane. A full bank wraps to byte zero. |
| 4 to 7 | Read one signed 32-bit sum least significant byte first. With reload set, append ui on each valid read. |
| 8 | Accepted activation count, 0 to 4. |
| 9 | Resident byte count, 0 to 8. |
| 10 to 15 | Reserved, return zero. |

Writes return zero. Early reads and invalid lanes return zero and cannot
reload. Replacement preserves done and results but blocks start until full.
Clear reload on retries. Finish both reads before starting another vector.

## How to test

Select tt_um_kartar_r1_log8 on the demo board with RP2040 control, automatic
clock stopped and all switches off. Set all eight bidirectional pins to
RP2040 outputs. Pulse the project clock once per command.

1. Assert reset for one pulse, release and read status B0 (hex).
2. Send opcode 3 eight times with hex payloads 01 01 01 01 81 81 81 81.
   Opcode 9 returns 08 and status is B2.
3. Send opcode 1 with 00. Status becomes BA. Send opcode 2 four times
   with 01. Expect status B3 and count 04.
4. Drive uio hex 04 05 06 07 then 14 15 16 17. Expect 00 00 01 00
   then 00 00 FF FF, representing +4 and -4. Repeat from step 3 to reuse.
5. For automated testing use the repository's host/rp2040_bridge.py
   and host/run_tiny_llm.py over USB. Start with single pulses. Official
   shuttle hardening qualifies the 50 MHz (20 ns) project clock target.

## External hardware

Tiny Tapeout demo board with the matching shuttle ASIC and firmware, USB
data cable and host computer. Disconnect external drivers from ui and uio.
