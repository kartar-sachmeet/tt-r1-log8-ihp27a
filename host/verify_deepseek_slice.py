"""Read just the leading BF16 rectangle from layer zero, without loading the model."""

import json
import random
import struct
from pathlib import Path

from protocol import Driver, options, oracle, quantize

DEFAULT = Path("/tmp/r1-timing.DRR1XM/model")
KEY = "model.layers.0.self_attn.q_proj.weight"


def read_slice(path, rows, cols):
    with path.open("rb") as f:
        (size,) = struct.unpack("<Q", f.read(8))
        entry = json.loads(f.read(size))[KEY]
        height, width = entry["shape"]
        start, end = entry["data_offsets"]
        if (
            entry["dtype"] != "BF16"
            or height < rows
            or width < cols
            or end - start != height * width * 2
        ):
            raise ValueError(f"invalid slice for {entry}")
        for i in range(rows):
            f.seek(8 + size + start + i * width * 2)
            raw = f.read(cols * 2)
            yield [
                struct.unpack("<f", b"\0\0" + raw[j : j + 2])[0]
                for j in range(0, cols * 2, 2)
            ]


def main():
    parser = options()
    parser.add_argument("--model", type=Path)
    parser.add_argument("--fixture", action="store_true")
    args = parser.parse_args()
    rng = random.Random(417)
    rows, cols = 8, 128
    x, _ = quantize([rng.gauss(0, 1) for _ in range(cols)])
    path = (args.model or DEFAULT) / "model.safetensors"
    if not args.fixture and (args.model or path.exists()):
        source = f"{path} {KEY}"
        matrix = read_slice(path, rows, cols)
    else:
        source = "fixture"
        matrix = [[rng.gauss(0, 1) for _ in range(cols)] for _ in range(rows)]
    weights = [quantize(row)[0] for row in matrix]
    with Driver(args.backend, args.port) as driver:
        actual = driver.project(weights, x)
    expected = oracle(weights, x)
    bits = sum(
        ((a ^ b) & 0xFFFFFFFF).bit_count()
        for a, b in zip(actual, expected, strict=True)
    )
    print(source, f"{rows}x{cols} cycles={driver.cycles} differing_bits={bits}", actual)
    if actual != expected:
        raise SystemExit(f"expected {expected}")


if __name__ == "__main__":
    main()
