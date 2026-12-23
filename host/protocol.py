"""One request record per rising edge. All sums stay in integer Q14."""

import argparse
import math
import struct
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "ghcr.io/librelane/librelane:3.0.17"
FRAME = 32  # bound both the USB line buffer and simulator pipes


def quantize(row):
    scale = max(map(abs, row)) or 1.0

    def encode(value):
        if not value:
            return 0
        code = 1 + round(-8 * math.log2(abs(value) / scale))
        return (code | (128 if value < 0 else 0)) if code <= 127 else 0

    return bytes(map(encode, row)), scale


def product(x, w):
    if not (x & 127 and w & 127):
        return 0
    octave, fraction = divmod((x & 127) + (w & 127) - 2, 8)
    magnitude = round(16384 * 2 ** (-fraction / 8)) >> octave
    return -magnitude if (x ^ w) & 128 else magnitude


def oracle(weights, x):
    return [sum(product(a, b) for a, b in zip(x, row, strict=True)) for row in weights]


def transactions(weights, vectors):
    """Yield (ui, uio, rst_n) for a cold bank followed by overlapping reloads."""
    yield 0, 0, 0
    for i, bank in enumerate(weights):
        if not i:
            for w in bank:
                yield w, 3, 1
        yield 0, 9, 1
        for j, vector in enumerate(vectors[i]):
            yield 0, 1, 1
            for x in vector:
                yield x, 2, 1
            yield 0, 0, 1
            yield 0, 8, 1
            reload = i + 1 < len(weights) and j + 1 == len(vectors[i])
            for b in range(8):
                read = (b // 4 << 4) | (4 + b % 4)
                yield (
                    (weights[i + 1][b] if reload else 0),
                    read | (128 if reload else 0),
                    1,
                )


class Driver:
    def __init__(self, backend="sim", port=None):
        self.cycles = self.frames = self.wire_bytes = 0
        self.proc = None
        if backend == "sim":
            self.proc = subprocess.Popen(
                [
                    "docker",
                    "run",
                    "--rm",
                    "-i",
                    "--network",
                    "none",
                    "-v",
                    f"{ROOT}:/tt:ro",
                    "-w",
                    "/tt",
                    IMAGE,
                    "sh",
                    "-ec",
                    "iverilog -g2012 -s stream -o /tmp/s src/*.sv host/stream.sv && exec vvp /tmp/s",
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
            )
        elif backend == "rp2040" and port:
            import serial

            self.usb = serial.Serial(port, 115200, timeout=5, write_timeout=5)
            self.usb.reset_input_buffer()
        else:
            raise ValueError("use sim or rp2040 with --port")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        if self.proc:
            self.proc.communicate(timeout=10)
            if self.proc.returncode and not exc[0]:
                raise RuntimeError("RTL simulator failed")
        else:
            self.usb.close()

    def exchange(self, cycles):
        """Send (ui_in, uio_in, rst_n) records with ena held high."""
        results = bytearray()
        for offset in range(0, len(cycles), FRAME):
            frame = cycles[offset : offset + FRAME]
            packet = bytearray()
            for i, (ui, uio, rst) in enumerate(frame):
                if rst not in (0, 1):
                    raise ValueError("invalid reset")
                packet.extend((2 | rst | (4 if i == len(frame) - 1 else 0), ui, uio))
            if self.proc:
                self.proc.stdin.write(packet.hex(" ", 3).encode() + b"\n")
                self.proc.stdin.flush()
                reply = self.proc.stdout.readline()
            else:
                request = packet.hex().encode() + b"\n"
                self.usb.write(request)
                reply = self.usb.readline()
                while reply and not reply.startswith(b"@"):
                    reply = self.usb.readline()  # firmware log
                reply = reply[1:]
                self.wire_bytes += len(request) + len(reply) + 1
            if not reply.endswith(b"\n") or len(reply.strip()) != 2 * len(frame):
                raise OSError(f"bad pin response {reply!r}")
            results.extend(bytes.fromhex(reply.decode()))
            self.cycles += len(frame)
            self.frames += 1
        return results

    def run(self, banks, batches):
        """Each eight-byte bank serves a batch of four-byte vectors."""
        banks = list(map(bytes, banks))
        batches = [list(map(bytes, batch)) for batch in batches]
        if not banks or len(banks) != len(batches) or any(len(b) != 8 for b in banks):
            raise ValueError("need one 2x4 bank per batch")
        if any(not batch or any(len(x) != 4 for x in batch) for batch in batches):
            raise ValueError("need nonempty batches of four terms")
        data = self.exchange(list(transactions(banks, batches)))
        if data[:9] != b"\xb0" + bytes(8):
            raise OSError("reset/load failed")
        pos = 9
        sums = []
        for batch in batches:
            if data[pos] != 8:
                raise OSError("incomplete bank")
            pos += 1
            for _ in batch:
                if data[pos : pos + 7] != bytes(5) + b"\xb3\x04":
                    raise OSError("invalid start, done or count")
                sums.append(struct.unpack_from("<ii", data, pos + 7))
                pos += 15
        return sums

    def project(self, weights, x):
        """Pad tails with Log8 zero. Accumulate partials without requantizing."""
        if not len(x) or not weights or any(len(row) != len(x) for row in weights):
            raise ValueError("invalid matrix/vector dimensions")
        width = (len(x) + 3) // 4 * 4
        x = bytes(x).ljust(width, b"\0")
        result = []
        for i in range(0, len(weights), 2):
            a = bytes(weights[i]).ljust(width, b"\0")
            b = (
                bytes(weights[i + 1]).ljust(width, b"\0")
                if i + 1 < len(weights)
                else bytes(width)
            )
            banks = [a[j : j + 4] + b[j : j + 4] for j in range(0, width, 4)]
            batches = [[x[j : j + 4]] for j in range(0, width, 4)]
            result.extend(map(sum, zip(*self.run(banks, batches))))
        return result[: len(weights)]


def options():
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", choices=["sim", "rp2040"], default="sim")
    parser.add_argument("--port")
    return parser
