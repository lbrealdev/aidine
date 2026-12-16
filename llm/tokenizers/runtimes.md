# Runtimes

Same `tokenizer.json` can disagree with a GGUF vocab. Check both.

## Hugging Face `tokenizers`

Rust library, Python package `tokenizers`. `Tokenizer.from_file("tokenizer.json")` loads the JSON; 1.0 then needs `.compile()` before `encode` / `encode_batch`. Pin one thread with `RAYON_NUM_THREADS=1` (set before import) and `set_max_threads(1)` on 1.0. No model weights.

```shell
pip install tokenizers
```

```shell
python3 - <<'PY'
from tokenizers import Tokenizer, set_max_threads
set_max_threads(1)
tok = Tokenizer.from_file("tokenizer.json").compile()
enc = tok.encode("hello world")
print(enc.ids)
PY
```

`added_tokens` in the JSON have `normalized`. `true` means the runtime matches the token against **normalized** text, not the raw string. Ordinary words marked that way (see LFM2.5 in [fundamentals](fundamentals.md)) are easy to miss in a GGUF port.

`model.ignore_merges` (`true` on LFM3-1.7B, `false` on LFM2.5-350M and Gemma 4 26B-A4B in the Hub files): if a pretoken is an exact vocab key, emit that id and skip merges.

## llama.cpp

Implementation: [`src/llama-vocab.cpp`](https://github.com/ggml-org/llama.cpp/blob/master/src/llama-vocab.cpp). Key names in [`src/llama-arch.cpp`](https://github.com/ggml-org/llama.cpp/blob/master/src/llama-arch.cpp):

| GGUF key | Meaning |
| --- | --- |
| `tokenizer.ggml.model` | Vocab algorithm (`bpe`, `llama`, `gpt2`, ...) |
| `tokenizer.ggml.pre` | Named pre-tokenizer (`llama3`, `lfm2`, `gemma4`, ...) |

`llama_vocab::impl::load` reads those keys, then maps `tokenizer.ggml.pre` to a `LLAMA_VOCAB_PRE_TYPE_*` and flags.

Current `lfm2` branch (not collapsed into the `llama3` list):

- `pre_type = LLAMA_VOCAB_PRE_TYPE_LLAMA3` — same `cl100k`-style regex as Llama 3
- `ignore_merges = true`
- `add_bos = true`
- `clean_spaces = false`

Llama 3 itself (`llama3` / `llama-v3` / `llama-bpe`, ...) also sets `ignore_merges` and `add_bos`, without the `clean_spaces = false` extra.

`ignore_merges` in the BPE walker: after regex split, if `vocab.text_to_token(word)` hits, the whole pretoken is one symbol and merges do not run on it.

```c++
if (vocab.get_ignore_merges() && vocab.text_to_token(word) != LLAMA_TOKEN_NULL) {
    symbols.emplace_back(llm_symbol{-1, -1, word.c_str(), word.size()});
    offset = word.size();
}
```

`llama-tokenize` loads **vocab only** (`model_params.vocab_only = true`) from a GGUF. See [benchmarking](benchmarking.md).

## Compatibility

- **`ignore_merges`:** Hub JSON and GGUF `pre` can disagree. LFM2.5-350M JSON has `ignore_merges: false`; llama.cpp `pre = lfm2` forces it on. LFM3-1.7B JSON already has `ignore_merges: true`, so that pair matches.
- **`added_tokens.normalized`:** HF honors it; llama.cpp special-token partition matches raw fragments, not the HF normalizer. Tokens with `normalized: true` that are not obvious specials (LFM2.5 `Mathias`, `python`) are the mismatch to test.
- **Pre-tokenizer name vs JSON:** GGUF stores a short `pre` string, not the JSON tree. Confirm `pre = lfm2` against the Llama 3 regex, not against a different byte-level pattern.

## Links

- [huggingface/tokenizers](https://github.com/huggingface/tokenizers)
- [llama.cpp `llama-vocab.cpp`](https://github.com/ggml-org/llama.cpp/blob/master/src/llama-vocab.cpp)
- [llama.cpp `llama-arch.cpp` tokenizer keys](https://github.com/ggml-org/llama.cpp/blob/master/src/llama-arch.cpp)
- [llama-tokenize](https://github.com/ggml-org/llama.cpp/blob/master/tools/tokenize/tokenize.cpp)
