"""Exercise the same pin contract in both RTL and gate-level CI."""

import cocotb
from cocotb.triggers import Timer


@cocotb.test()
async def reuse(dut):
    async def edge(op, payload=0, expected=0, enable=1, reset=0):
        dut.clk.value = 0
        dut.ena.value = enable
        dut.rst_n.value = 1 - reset
        dut.ui_in.value = payload
        dut.uio_in.value = op
        await Timer(20, unit="ns")
        dut.clk.value = 1
        await Timer(19, unit="ns")
        assert int(dut.uo_out.value) == expected, (op, payload, expected)
        assert int(dut.uio_out.value) == int(dut.uio_oe.value) == 0
        await Timer(1, unit="ns")

    await edge(0, reset=1, enable=0)
    await edge(0, expected=0xB0)
    await edge(1)
    await edge(0x84, 99)
    await edge(9)
    for weight in [1] * 4 + [129] * 4:
        await edge(3, weight)
    await edge(9, expected=8)
    await edge(1, 1)
    await edge(0, expected=0xB2)
    for iteration, sums in enumerate([(65536, -65536), (15024, -8192)]):
        await edge(1)
        await edge(0, expected=0xBA)
        await edge(3, 42)
        await edge(2, 129, enable=0)
        for _ in range(4):
            await edge(2, 1)
        await edge(8, expected=4)
        await edge(0, expected=0xB3)
        await edge(0xA4, 12)
        await edge(9, expected=8)
        for i, weight in enumerate([2, 0, 128, 0, 137, 0, 0, 0]):
            op = (i // 4 << 4) | (4 + i % 4)
            value = (sums[i // 4] >> (8 * (i % 4))) & 255
            await edge(op if iteration else op | 128, weight, value)
            if not iteration and not i:
                await edge(1)
                await edge(0, expected=0xB1)
                await edge(9, expected=1)
    await edge(0, reset=1, expected=0xB0)
