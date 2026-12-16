---
name: local-llm-ops
description: Use for local or hybrid LLM deployment, quantization VRAM sizing (MLX, llama.cpp, vLLM, Unsloth), multi-provider API gateway routing (CC Switch), and model throughput/quality evaluation.
---

# Local LLM & Model Routing Operations

1. **Pin hardware and memory math before recommending a model**:
   - Compute weight footprint (`params_billions × bits_per_weight / 8`), KV cache (`2 × layers × kv_heads × head_dim × context_len × precision_bytes`), and runtime overhead (~10–15%).
   - On Apple Silicon unified memory, prefer `MLX` (`mlx-lm` / `vllm-mlx`) or `llama.cpp` Metal builds and keep total footprint inside 75% of physical RAM. Estimate decode ceiling from memory bandwidth (`bandwidth_GBps / active_weights_GB`).
   - For fine-tuning (`Unsloth` / LoRA / QLoRA), specify exact base checkpoint on Hugging Face (`hf-cli`), rank/alpha, target modules, sequence length, packing, and export target (`GGUF` vs `MLX` vs `safetensors`).
2. **Verify model gateway routing with real traffic evidence**:
   - When inspecting local proxy/aggregator setups (such as CC Switch on `127.0.0.1:15721`), distinguish saved UI config, generated client catalogs (`~/.codex`, `~/.claude`), and actual upstream forwarding logs.
   - Never probe powered-off home nodes once Candy marks them offline; label them `offline / unverified`.
3. **Evaluate quality and speed with `benchmark-checklist`**:
   - Measure prefill (`tok/s`), decode (`tok/s`), TTFT, and task pass rate on Candy's real prompt distribution across at least 5 interleaved runs before declaring one model or quantization better.
