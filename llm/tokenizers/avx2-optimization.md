# AVX2 Optimization

Chat inference is usually prefill + decode. Tokenization is a small slice unless the prompt is huge. Bulk corpus prep is the opposite: tokenize every row, no GPU step. AVX2 kernels matter there.

Halo track `opt-gemma` is a CPU tokenizer for Gemma 4 data prep. Code: [plotarmordev/halo `submission/opt-gemma`](https://github.com/plotarmordev/halo/tree/submission/opt-gemma). Writeup: [halo-gemma4-tokenization](https://huggingface.co/spaces/plotarmordev/halo-gemma4-tokenization). The notes below follow those sources, not a re-measure.

## 32-byte `pmovmskb` boundary scanning

[`native_bpe_bytelevel.c`](https://github.com/plotarmordev/halo/blob/submission/opt-gemma/halo/data/native_bpe_bytelevel.c) loads two 32-byte AVX2 vectors and `__builtin_ia32_pmovmskb256` (`ascii_piece_breaks`). Bit *i* is a piece boundary. Used on **O200K / Tekken** when the remaining document is long enough and the current byte is ASCII. Contractions and 1-3 digit groups are applied on the bitmask.

[`native_bpe_spiece.c`](https://github.com/plotarmordev/halo/blob/submission/opt-gemma/halo/data/native_bpe_spiece.c) does the same width for SentencePiece (`sp_classify` / `sp_ascii_splits`): space, newline, alpha, digit masks, then word splits. Unsafe bytes (`<`, `[`, high bit) block the tile.

## Whole-word memo (`2^21` slots)

[`native_bpe_internal.h`](https://github.com/plotarmordev/halo/blob/submission/opt-gemma/halo/data/native_bpe_internal.h): `WORD_BITS = 21`, `WORD_CAP = 1 << 21`. `halo_probe_piece` hashes a <=16-byte piece (AVX2 32-bit lane shuffle when available, else a scalar mix), multiplies by `0x9e3779b97f4a7c15`, **prefetches** the home record, and queues a `WordProbe`. [`native_bpe_memo.c`](https://github.com/plotarmordev/halo/blob/submission/opt-gemma/halo/data/native_bpe_memo.c) drains the batch: hit copies packed ids; miss runs BPE (or `ignore_merges` whole-word lookup) and publishes with an acquire/release `meta` word.

Shared memo is allocated only for O200K, Tekken, and SentencePiece (`halo_supports_shared_memo`). Not for CL100K.

## `merge_short_packed`

[`native_bpe_pairs.c`](https://github.com/plotarmordev/halo/blob/submission/opt-gemma/halo/data/native_bpe_pairs.c): rank-ordered BPE for pieces of length <= 24 when the merge table is packed. Scalar linked list of symbols, prefetch of packed slots, then `halo_packed_score_hashed`. Longer pieces go to `halo_run_bpe_merges_slow`. Shared by byte-level and SentencePiece once symbols exist.

## Work-stealing and zero-copy Parquet

[`native_bpe_driver.c`](https://github.com/plotarmordev/halo/blob/submission/opt-gemma/halo/data/native_bpe_driver.c) (file comment: work-stealing chunked Arrow tokenization): workers loop on `__atomic_fetch_add(&sh->next_task, 1)` until `n_tasks`. Each task is a row range over Arrow string buffers (offsets + values, no merged copy of the column).

[`native_parquet_decode.c`](https://github.com/plotarmordev/halo/blob/submission/opt-gemma/halo/data/native_parquet_decode.c) / [`native_parquet_reader.py`](https://github.com/plotarmordev/halo/blob/submission/opt-gemma/halo/data/native_parquet_reader.py): mmap the file, optional `zero_copy` page scan (`scan_data_page_chunk_zerocopy`), Python `ThreadPoolExecutor` over `_split_ranges`. Fallback to PyArrow when the layout is unsupported.

## What transfers to byte-level BPE (`CL100K`) vs SentencePiece

Dispatch in `tokenize_bl_segment`: `HALO_MODE_BYTELEVEL_CL100K` calls `halo_tokenize_bl_qwen_cl100k` in [`native_bpe_bytelevel_legacy.c`](https://github.com/plotarmordev/halo/blob/submission/opt-gemma/halo/data/native_bpe_bytelevel_legacy.c) (same helper as Qwen2, `max_digits = 3`). That path:

- Does **not** use the 32-byte O200K tile scanner or the shared `2^21` memo
- Scans with scalar class bits plus **16-byte SSE2** `pmovmskb128` alpha runs
- Still hits `halo_emit_bl_hot` -> caches, `ignore_merges` vocab probe, and `merge_short_packed`

SentencePiece (Gemma 4) gets the 32-byte tile scanner, shared memo, and space/`▁` splits. Byte fallback and added-token / unsafe tiles fall back to the Hugging Face tokenizer, as the writeup states.

## Links

- [Halo `submission/opt-gemma`](https://github.com/plotarmordev/halo/tree/submission/opt-gemma)
- [Writeup](https://huggingface.co/spaces/plotarmordev/halo-gemma4-tokenization)
- [`native_bpe_bytelevel.c`](https://github.com/plotarmordev/halo/blob/submission/opt-gemma/halo/data/native_bpe_bytelevel.c)
- [`native_bpe_bytelevel_legacy.c`](https://github.com/plotarmordev/halo/blob/submission/opt-gemma/halo/data/native_bpe_bytelevel_legacy.c)
- [`native_bpe_spiece.c`](https://github.com/plotarmordev/halo/blob/submission/opt-gemma/halo/data/native_bpe_spiece.c)
- [`native_bpe_memo.c`](https://github.com/plotarmordev/halo/blob/submission/opt-gemma/halo/data/native_bpe_memo.c)
- [`native_bpe_pairs.c`](https://github.com/plotarmordev/halo/blob/submission/opt-gemma/halo/data/native_bpe_pairs.c)
- [`native_bpe_driver.c`](https://github.com/plotarmordev/halo/blob/submission/opt-gemma/halo/data/native_bpe_driver.c)
- [`native_parquet_decode.c`](https://github.com/plotarmordev/halo/blob/submission/opt-gemma/halo/data/native_parquet_decode.c)
