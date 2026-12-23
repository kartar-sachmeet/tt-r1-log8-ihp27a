"""Greedy Llama decoder with a shared embedding table and integer Log8 projections."""

import math
import random
import struct
import time

from protocol import Driver, options, oracle, quantize


def norm(x, gain):
    rms = math.sqrt(sum(v * v for v in x) / len(x) + 1e-5)
    return [v * g / rms for v, g in zip(x, gain, strict=True)]


def add(x, y):
    return [a + b for a, b in zip(x, y, strict=True)]


def rope(x, pos, size):
    for i in range(0, len(x), 2):
        theta = pos / 10000 ** ((i % size) / size)
        c, s = math.cos(theta), math.sin(theta)
        a, b = x[i : i + 2]
        x[i : i + 2] = a * c - b * s, a * s + b * c
    return x


class Model:
    """Read the original llama2.c float32 layout or construct a seeded micro-model."""

    def __init__(self, file=None):
        rng = random.Random(730)
        if file:
            d, hidden, layers, heads, kv, vocab, context = struct.unpack(
                "<7i", file.read(28)
            )
        else:
            d, hidden, layers, heads, kv, vocab, context = 8, 16, 1, 2, 1, 16, 64
        if (
            min(d, hidden, layers, heads, kv, vocab, context) < 1
            or heads % kv
            or d % (2 * heads)
        ):
            raise ValueError("expected a tied llama2.c model with even head size")
        self.context, self.heads, self.kv = context, heads, kv
        self.size = d // heads

        def row(n, gain=False):
            if file:
                return struct.unpack(f"<{n}f", file.read(4 * n))
            return [1.0 if gain else rng.gauss(0, n**-0.5) for _ in range(n)]

        def matrices(out, width):
            return [[quantize(row(width)) for _ in range(out)] for _ in range(layers)]

        self.embedding = [row(d) for _ in range(vocab)]
        self.output = list(map(quantize, self.embedding))
        self.att_norm = [row(d, True) for _ in range(layers)]
        self.q = matrices(d, d)
        self.k = matrices(kv * self.size, d)
        self.v = matrices(kv * self.size, d)
        self.o = matrices(d, d)
        self.ff_norm = [row(d, True) for _ in range(layers)]
        self.gate = matrices(hidden, d)
        self.down = matrices(d, hidden)
        self.up = matrices(hidden, d)
        self.final = row(d, True)

    def attention(self, q, cache):
        result = []
        for head in range(self.heads):
            start = (head * self.kv // self.heads) * self.size
            query = q[head * self.size : (head + 1) * self.size]
            scores = [
                sum(v * k[start + i] for i, v in enumerate(query))
                / math.sqrt(self.size)
                for k, _ in cache
            ]
            peak = max(scores)
            probs = [math.exp(s - peak) for s in scores]
            total = sum(probs)
            for i in range(start, start + self.size):
                result.append(sum(p * v[i] for p, (_, v) in zip(probs, cache)) / total)
        return result

    def generate(self, project, steps, token):
        def linear(matrix, x):
            encoded, scale = quantize(x)
            weights, scales = zip(*matrix)
            sums = project(weights, encoded)
            return [v * s * scale / 16384 for v, s in zip(sums, scales, strict=True)]

        caches = [[] for _ in self.q]
        history = []
        for pos in range(steps):
            x = self.embedding[token]
            for i, cache in enumerate(caches):
                h = norm(x, self.att_norm[i])
                q = rope(linear(self.q[i], h), pos, self.size)
                k = rope(linear(self.k[i], h), pos, self.size)
                cache.append((k, linear(self.v[i], h)))
                x = add(x, linear(self.o[i], self.attention(q, cache)))
                h = norm(x, self.ff_norm[i])
                gate, up = linear(self.gate[i], h), linear(self.up[i], h)
                swiglu = [a * b / (1 + math.exp(-a)) for a, b in zip(gate, up)]
                x = add(x, linear(self.down[i], swiglu))
            logits = linear(self.output, norm(x, self.final))
            token = max(range(len(logits)), key=logits.__getitem__)
            history.append((token, struct.pack(f"<{len(logits)}d", *logits)))
        return history


def main():
    parser = options()
    parser.add_argument("--checkpoint", help="tied llama2.c v0 float32 file")
    parser.add_argument("--steps", type=int, default=4)
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--edge-us", type=float, default=100)
    parser.add_argument("--frame-ms", type=float, default=2)
    parser.add_argument("--usb-Bps", type=float, default=100000)
    args = parser.parse_args()
    if args.checkpoint:
        with open(args.checkpoint, "rb") as f:
            model = Model(f)
    else:
        model = Model()
    if not 0 < args.steps <= model.context or not 0 <= args.start < len(
        model.embedding
    ):
        parser.error("invalid step count or initial token")
    expected = model.generate(oracle, args.steps, args.start)
    with Driver(args.backend, args.port) as driver:
        start = time.perf_counter()
        actual = model.generate(driver.project, args.steps, args.start)
        elapsed = time.perf_counter() - start
    if actual != expected:
        raise SystemExit("logit or token mismatch")
    print(
        f"bit-exact logits={args.steps * len(model.embedding)} tokens={[t for t, _ in actual]}"
    )
    n, f = driver.cycles, driver.frames
    print(
        f"{args.backend} cycles={n} frames={f} measured={args.steps / elapsed:.4g} tok/s"
    )
    # ASCII hex: 6 request + 2 response bytes per edge, LF, @ and CRLF per frame.
    seconds = (
        n * args.edge_us * 1e-6
        + f * args.frame_ms * 1e-3
        + (8 * n + 4 * f) / args.usb_Bps
    )
    print(
        f"50 MHz pin-only ceiling={args.steps * 50e6 / n:.4g} tok/s, "
        f"RP2040 estimate={args.steps / seconds:.4g} tok/s "
        f"({args.edge_us} us/edge, {args.frame_ms} ms/frame, {args.usb_Bps} B/s)"
    )


if __name__ == "__main__":
    main()
