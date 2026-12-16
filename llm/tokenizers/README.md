# Tokenizers

How a model turns text into ids. Pipeline, runtimes, CPU kernels, and how to time them. Not a coding agent.

Sources: public Hugging Face `tokenizer.json` files, [huggingface/tokenizers](https://github.com/huggingface/tokenizers), [ggml-org/llama.cpp](https://github.com/ggml-org/llama.cpp) (`src/llama-vocab.cpp`), Halo [opt-gemma](https://github.com/plotarmordev/halo/tree/submission/opt-gemma).

## In this section

- [Fundamentals](fundamentals.md) — 4-stage pipeline; byte-level BPE vs SentencePiece BPE; inspecting `tokenizer.json`
- [Runtimes](runtimes.md) — llama.cpp GGUF metadata, HF `tokenizers`, compatibility
- [AVX2 Optimization](avx2-optimization.md) — when bulk prep pays; Halo `opt-gemma` kernels
- [Benchmarking](benchmarking.md) — standalone HF throughput; llama.cpp tokenize vs prefill/decode
