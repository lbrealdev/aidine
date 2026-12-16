#!/usr/bin/env python3
# Mirrors llm/tokenizers/benchmarking.md — Standalone HF tokenizers throughput.
"""Time Hugging Face tokenizers encode_batch / encode. Markdown remains authoritative."""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path


def usage() -> str:
    return """\
Usage: bench-tokenizer.py --tokenizer-json PATH [--corpus PATH] [--prompt-file PATH]
                          [--prompt TEXT] [--warmup N] [--repeat N]

Load only tokenizer.json (no model weights). Pin one Rayon thread unless
RAYON_NUM_THREADS is already set. Print bulk UTF-8 throughput from a
line-delimited corpus and latency of one short prompt.

  --tokenizer-json PATH   tokenizer.json
  --corpus PATH           UTF-8 text, one document per line (skip blank lines)
  --prompt-file PATH      short prompt (~600 characters in the notes)
  --prompt TEXT           prompt string (overrides --prompt-file)
  --warmup N              discarded runs (default: 1)
  --repeat N              timed runs (default: 3)
  --help                  this message

See llm/tokenizers/benchmarking.md.
"""


def die(msg: str) -> None:
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("-h", "--help", action="store_true")
    p.add_argument("--tokenizer-json")
    p.add_argument("--corpus")
    p.add_argument("--prompt-file")
    p.add_argument("--prompt")
    p.add_argument("--warmup", type=int, default=1)
    p.add_argument("--repeat", type=int, default=3)
    args = p.parse_args()
    if args.help:
        print(usage(), end="")
        sys.exit(0)
    if not args.tokenizer_json:
        die("missing --tokenizer-json\n\n" + usage())
    if args.warmup < 0 or args.repeat < 1:
        die("--warmup must be >= 0 and --repeat >= 1")
    return args


def mean(xs: list[float]) -> float:
    return sum(xs) / len(xs)


def main() -> None:
    args = parse_args()
    os.environ.setdefault("RAYON_NUM_THREADS", "1")

    from tokenizers import Tokenizer

    try:
        from tokenizers import set_max_threads

        set_max_threads(1)
    except ImportError:
        pass

    path = Path(args.tokenizer_json)
    if not path.is_file():
        die(f"tokenizer.json not found: {path}")
    tok = Tokenizer.from_file(str(path))
    # tokenizers 1.0: compile() then encode. 0.x: encode on Tokenizer.
    runner = tok.compile() if hasattr(tok, "compile") else tok

    prompt = args.prompt
    if prompt is None and args.prompt_file:
        pf = Path(args.prompt_file)
        if not pf.is_file():
            die(f"prompt file not found: {pf}")
        prompt = pf.read_text(encoding="utf-8")
    if prompt is None:
        prompt = (
            "Tokenizers map text to ids before the model runs. "
            "This short prompt is about six hundred characters so a single "
            "encode() call is in the chat-turn range rather than a bulk dump. "
            "Use a real prompt file when comparing hosts; keep the same bytes. "
            "The helper does not print a recommended number; record your own. "
            "FineWeb-Edu rows are a typical bulk mix; this string is only latency. "
            "A chat turn is a few sentences: a question, a bit of code, maybe a "
            "stack trace. Six hundred characters is that size, not a document. "
            "Keep the prompt fixed when you compare two tokenizer.json files "
            "on the same corpus (~600 chars)."
        )

    if args.corpus:
        cf = Path(args.corpus)
        if not cf.is_file():
            die(f"corpus not found: {cf}")
        docs = [ln.strip() for ln in cf.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if not docs:
            die("corpus has no non-empty lines")
        nbytes = sum(len(d.encode("utf-8")) for d in docs)
        for _ in range(args.warmup):
            runner.encode_batch(docs)
        times: list[float] = []
        n_ids = 0
        for _ in range(args.repeat):
            t0 = time.perf_counter()
            batch = runner.encode_batch(docs)
            times.append(time.perf_counter() - t0)
            n_ids = sum(len(enc.ids) for enc in batch)
        dt = mean(times)
        print(
            f"bulk\tdocs={len(docs)}\tutf8_bytes={nbytes}\ttoken_ids={n_ids}\t"
            f"s={dt:.6f}\tbytes_per_s={nbytes / dt:.1f}\tids_per_s={n_ids / dt:.1f}"
        )

    nchars = len(prompt)
    for _ in range(args.warmup):
        runner.encode(prompt)
    ptimes: list[float] = []
    n_ids = 0
    for _ in range(args.repeat):
        t0 = time.perf_counter()
        enc = runner.encode(prompt)
        ptimes.append(time.perf_counter() - t0)
        n_ids = len(enc.ids)
    dt = mean(ptimes)
    print(
        f"prompt\tchars={nchars}\tutf8_bytes={len(prompt.encode('utf-8'))}\t"
        f"token_ids={n_ids}\ts={dt:.6f}\tms={dt * 1000:.3f}"
    )


if __name__ == "__main__":
    main()
