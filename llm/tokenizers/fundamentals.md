# Fundamentals

A Hugging Face `tokenizer.json` is a 4-stage pipeline plus a `model` object. Load the file alone; model weights are not required.

## Pipeline

1. **Normalizer** — rewrite the whole string (NFC, lowercase, `Replace`). May be `null`.
2. **Pre-tokenizer** — cut the string into pretokens (`Split` regex, `ByteLevel`, `Metaspace`, or a `Sequence` of those).
3. **Subword model** — map pretokens to ids. For BPE: `vocab` plus ordered `merges`. `ignore_merges` skips merges when the whole pretoken is already a vocab key. `byte_fallback` emits byte ids for unknown pieces (SentencePiece-style).
4. **Post-processor** — wrap the id sequence (`ByteLevel`, `TemplateProcessing` for BOS/EOS).

Inspect without the `tokenizers` package:

```shell
python3 - <<'PY'
import json
from pathlib import Path

t = json.loads(Path("tokenizer.json").read_text())
m = t["model"]
print("normalizer", t.get("normalizer"))
print("pre_tokenizer", t.get("pre_tokenizer"))
print("model.type", m.get("type"))
print("vocab", len(m.get("vocab") or {}))
print("merges", len(m.get("merges") or []))
print("ignore_merges", m.get("ignore_merges"))
print("byte_fallback", m.get("byte_fallback"))
print("post_processor", t.get("post_processor"))
print("added_tokens", len(t.get("added_tokens") or []))
PY
```

Or encode with Hugging Face `tokenizers` (still no weights):

```shell
python3 - <<'PY'
from tokenizers import Tokenizer
tok = Tokenizer.from_file("tokenizer.json").compile()
print(tok.encode("hello world").ids)
PY
```

## Byte-level BPE vs SentencePiece BPE

**Byte-level BPE** (GPT-2 / Llama 3 / `cl100k` family) maps UTF-8 bytes to the 256-byte alphabet, then merges. The pre-tokenizer is a regex, then `ByteLevel` with `use_regex: false` so the regex is not applied twice. The `cl100k`-style pattern groups digits in runs of 1-3 and splits contractions:

```text
(?i:'s|'t|'re|'ve|'m|'ll|'d)|[^\r\n\p{L}\p{N}]?\p{L}+|\p{N}{1,3}| ?[^\s\p{L}\p{N}]+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s+
```

**SentencePiece BPE** (Gemma / Llama SentencePiece exports) does not use that regex. Spaces become `▁` (`U+2581`), pieces split on that mark, and unknown characters fall back to byte tokens. In `tokenizer.json` the model `type` is still `BPE`.

## Public examples

Counts below are from the Hub `tokenizer.json` files named. Advertised `vocab_size` is from the matching `config.json`. Dropped anything not in those files.

### LFM3-1.7B — byte-level BPE

[LiquidAI/LFM3-1.7B](https://huggingface.co/LiquidAI/LFM3-1.7B) `tokenizer.json`:

- `config.json` `vocab_size`: 128000
- `model.vocab` entries: 124893
- `model.merges`: 293320
- `normalizer`: `null`
- `pre_tokenizer`: `Sequence` of `Split` (the `cl100k` regex above, `Isolated`) then `ByteLevel` (`use_regex: false`)
- `ignore_merges`: `true`
- `byte_fallback`: `false`
- 140 `added_tokens` (ids 124893-125032), all `normalized: false`

### LFM2.5-350M — same regex, smaller vocab

[LiquidAI/LFM2.5-350M](https://huggingface.co/LiquidAI/LFM2.5-350M) `tokenizer.json`:

- `config.json` `vocab_size`: 65536
- `model.vocab` entries: 64400
- same `cl100k` `Split` + `ByteLevel` pre-tokenizer; `normalizer` `null`
- `ignore_merges`: `false` in this JSON (llama.cpp `pre = lfm2` still turns merges off — see [runtimes](runtimes.md))
- two `added_tokens` with `normalized: true` (`Mathias`, `python`); the rest are `false`

### Gemma 4 26B-A4B — SentencePiece BPE

[google/gemma-4-26B-A4B](https://huggingface.co/google/gemma-4-26B-A4B) `tokenizer.json`:

- `text_config.vocab_size` / `model.vocab` entries: 262144
- `model.merges`: 514906
- `normalizer`: `Replace` string `' '` -> `▁`
- `pre_tokenizer`: `Split` on `' '` (`MergedWithPrevious`)
- `byte_fallback`: `true`
- `post_processor`: `TemplateProcessing` inserting `<bos>`
- decoder: `Replace` `▁` -> space, then `ByteFallback`, then `Fuse`

## Links

- [huggingface/tokenizers](https://github.com/huggingface/tokenizers)
- [HF tokenizers pipeline](https://huggingface.co/docs/tokenizers/pipeline)
- [LiquidAI/LFM3-1.7B](https://huggingface.co/LiquidAI/LFM3-1.7B)
- [LiquidAI/LFM2.5-350M](https://huggingface.co/LiquidAI/LFM2.5-350M)
- [google/gemma-4-26B-A4B](https://huggingface.co/google/gemma-4-26B-A4B)
