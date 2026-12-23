# R1 Log8 weight reuse

A 1×1 SKY130 Tiny Tapeout design. See the [datasheet](docs/info.md) for
the pin protocol and a manual test. The [SKY template](https://github.com/TinyTapeout/ttsky-verilog-template/tree/9b7c4c5441c83268b3e53596b471a4e92a3e2ab5)
workflows, configuration, Makefile and testbench were adapted under
[Apache 2.0](LICENSE.template). The R1 design and driver use [MIT](LICENSE).

## Local simulation

Use Python 3.11+ and Docker with ghcr.io/librelane/librelane:3.0.17 available.

```sh
test/run_icarus.sh --verilator
python3 host/run_tiny_llm.py
python3 host/verify_deepseek_slice.py --fixture
# Optional local BF16 Qwen2/DeepSeek model.safetensors
python3 host/verify_deepseek_slice.py --model /path/to/model
```

The default decoder is an untrained deterministic micro-model. For a tied
llama2.c v0 stories260K float32 checkpoint add --checkpoint stories260K.bin
--steps 1. Full models require many pin transfers. Output uses token IDs.
Every projection uses per-row and per-vector absolute maximum scaling,
nearest eighth-octave encoding and zero on underflow. The reference checks
the same quantized model. Reported USB rates are configurable assumptions.
For cocotb install Icarus, make and test/requirements.txt, then run
`make -C test`. CI additionally runs gate simulation after hardening.

## Live USB

Use the matching [TT firmware](https://github.com/TinyTapeout/tt-micropython-firmware)
and board setup in the datasheet. Install pyserial and mpremote on the host.
Copy the bridge with `mpremote connect /dev/ttyACM0 fs cp host/rp2040_bridge.py :rp2040_bridge.py`.
At the board's normal MicroPython prompt with the initialized tt object run
`import rp2040_bridge; rp2040_bridge.serve(tt)`. Disconnect the terminal
without resetting the board (Ctrl-] in mpremote). Then run

```sh
python3 host/run_tiny_llm.py --backend rp2040 --port /dev/ttyACM0
python3 host/verify_deepseek_slice.py --fixture --backend rp2040 --port /dev/ttyACM0
```

Replace the port as needed. The bridge takes newline-terminated hex triples
(flags, ui, uio), at most 32 edges per line. Flag bits 0, 1 and 2 mean
rst_n, ena (always set) and last edge. Replies begin with @ and carry one hex
byte per edge. USB CDC uses a nominal 115200 setting. Stop with Ctrl-C at
the terminal before switching projects. Physical validation is pending.
