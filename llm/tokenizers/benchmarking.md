# Benchmarking

Two measurements. Commands in this page are the source of truth. [scripts/bench-tokenizer.py](../../scripts/bench-tokenizer.py) is a helper for (1) only. Do not treat a single host's times as portable; record your own.

## 1. Standalone HF `tokenizers`

Load **only** `tokenizer.json`. One Rayon thread. Bulk UTF-8 throughput, then latency of one short prompt (~600 characters).

```shell
pip install tokenizers
```

Fetch a public tokenizer (example: LFM2.5-350M; any Hub `tokenizer.json` works):

```shell
curl -fsSL -o tokenizer.json \
  https://huggingface.co/LiquidAI/LFM2.5-350M/resolve/main/tokenizer.json
```

Corpus: line-delimited UTF-8. FineWeb-Edu text rows are a typical bulk mix; any large `.txt` is fine.

```shell
# optional: a few FineWeb-Edu rows via datasets, text column dumped one row per line
# pip install datasets
python3 - <<'PY'
from datasets import load_dataset
ds = load_dataset("HuggingFaceFW/fineweb-edu", "sample-10BT", split="train", streaming=True)
n = 0
with open("corpus.txt", "w", encoding="utf-8") as f:
    for row in ds:
        text = (row.get("text") or "").replace("\n", " ").strip()
        if not text:
            continue
        f.write(text + "\n")
        n += 1
        if n >= 200:
            break
PY
```

Short prompt (~600 characters) in `prompt.txt`. Then:

```shell
RAYON_NUM_THREADS=1 python3 scripts/bench-tokenizer.py \
  --tokenizer-json tokenizer.json \
  --corpus corpus.txt \
  --prompt-file prompt.txt
```

The helper sets `RAYON_NUM_THREADS=1` before importing `tokenizers` if the variable is unset. `--help` lists flags. Repeat, pin the process if you need less noise, and omit warmup from the reported mean if you discard it.

Read: bulk line is UTF-8 bytes (and token ids) per second on `encode_batch`. Prompt line is milliseconds per `encode` of that one string. Compare tokenizers or hosts with the same files; do not paste a VM's numbers into notes.

## 2. llama.cpp tokenize vs prefill vs decode

`llama-bench` times **prefill (`pp`)** and **decode (`tg`)** on random token ids. It does **not** include tokenization ([llama-bench README](https://github.com/ggml-org/llama.cpp/blob/master/tools/llama-bench/README.md)). `llama-tokenize` times the vocab path, including GGUF load. Subtract an empty-prompt load to isolate tokenize.

`llama-tokenize` refuses a missing prompt, but `-f` on an empty file is a valid empty prompt after load ([tokenize.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/tokenize/tokenize.cpp): `vocab_only = true`).

```shell
: > empty.txt
/usr/bin/time -f '%e' llama-tokenize -m model.gguf -f empty.txt --ids --show-count
```

That wall time is load (+ a no-op tokenize). Repeat and keep the median.

Build prompts that encode to about 100, 2000, and 32000 tokens (HF `tokenizers` on the matching `tokenizer.json` is enough to size them):

```shell
python3 - <<'PY'
from tokenizers import Tokenizer
tok = Tokenizer.from_file("tokenizer.json").compile()
block = ("The quick brown fox jumps over the lazy dog. ") * 200
for name, target in [("p100.txt", 100), ("p2k.txt", 2000), ("p32k.txt", 32000)]:
    text = block
    while len(tok.encode(text).ids) < target:
        text += block
    ids = tok.encode(text).ids[:target]
    # trim by characters until llama.cpp is measured; size in HF ids is a start
    with open(name, "w", encoding="utf-8") as f:
        f.write(tok.decode(ids))
    print(name, len(tok.encode(open(name, encoding="utf-8").read()).ids))
PY
```

```shell
/usr/bin/time -f '%e' llama-tokenize -m model.gguf -f p100.txt --ids --show-count
/usr/bin/time -f '%e' llama-tokenize -m model.gguf -f p2k.txt --ids --show-count
/usr/bin/time -f '%e' llama-tokenize -m model.gguf -f p32k.txt --ids --show-count
```

`tokenize_s ~ time_prompt - time_empty`. Confirm `--show-count` matches the intended length.

Prefill and decode from `llama-bench` (same GGUF). `-p` is prompt tokens (pp), `-n` is generated tokens (tg):

```shell
llama-bench -m model.gguf -p 100,2048,32768 -n 128
```

Reported t/s is tokens per second. For a prompt of `P` tokens and a generation of `G` tokens:

```text
prefill_s = P / pp_tok_per_s
decode_s  = G / tg_tok_per_s
share     = tokenize_s / (tokenize_s + prefill_s + decode_s)
```

Use the `pp P` row whose `P` matches the prompt you tokenized, and a `tg G` row for the decode length you care about (often 128). `share` is the fraction of (tokenize + prefill + decode) spent in the tokenizer, **not** including sampling. On short chat turns `share` is usually tiny; on a 32k-token prompt it can show up. If `pp` t/s is measured at a different `P` than your file, do not mix them.

## Links

- [scripts/bench-tokenizer.py](../../scripts/bench-tokenizer.py)
- [huggingface/tokenizers](https://github.com/huggingface/tokenizers)
- [llama-tokenize](https://github.com/ggml-org/llama.cpp/blob/master/tools/tokenize/tokenize.cpp)
- [llama-bench README](https://github.com/ggml-org/llama.cpp/blob/master/tools/llama-bench/README.md)
- [HuggingFaceFW/fineweb-edu](https://huggingface.co/datasets/HuggingFaceFW/fineweb-edu)
