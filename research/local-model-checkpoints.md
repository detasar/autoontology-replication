# Model roles and local checkpoints

The answer model or decision profile is shared by the two arms within each comparison. The table records the generation routes and the rule used to score each comparison.

| Comparison | Catalog or graph construction | Answering or search decisions | Scoring used for the reported comparison |
| --- | --- | --- | --- |
| BIRD | GPT-6.1 Sol via Responses for compilation | GPT-6.1 Sol via Responses | Read-only SQLite execution |
| Fixed-reader BEAM | GPT-6.1 Sol via Responses | GPT-6.1 Sol via Responses | Blinded GPT-6.1 Terra through Codex |
| AMA-Bench | Local GPT-OSS 20B | Local GPT-OSS 20B | Blinded GPT-6.1 Terra through Codex, with the original incomplete local judge reported separately |
| Spanish MultiSpider and Turkish TURSpider | Local Qwen3.8 27B | Local Qwen3.8 27B | Read-only SQLite execution and separate author scoring |
| Agent-controlled BEAM | Reused the fixed-reader BEAM graph | GPT-6.1 Terra at low effort through Codex, with local search | Registered blinded GPT-6.1 Terra at high effort on both arms and a separate Astra sensitivity |

Local EmbeddingGemma supplies 768-dimensional retrieval vectors. Qwen's SQL role and GPT-OSS's AMA role were qualified separately in the local pilot. The fictional agent-search qualification led to the Terra amendment before real navigation began. [Historical BIRD receipts](../results/bird/receipt-summary.json) · [Fixed-reader BEAM receipts](../results/beam/initial-judging/metered-usage.json) · [Local qualification and model selection](full-local-study.md) · [Navigation decision profile](agentic-beam-decision-amendment.json)

## Installed checkpoints

| Installed alias | Source used to create it | Full registered SHA-256 |
| --- | --- | --- |
| `aobench-qwen38:local-pilot` | [Unsloth Qwen3.8 27B GGUF](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF), `UD-Q5_K_S` | `e659f6ae5a1027f672bdf549b00260aad68c44863192a4a10aea1542e2c52a1b` |
| `aobench-gpt-oss:local-pilot` | [Ollama GPT-OSS 20B](https://ollama.com/library/gpt-oss:20b) | `107fa291b399e9d4da203f8e797628cd5b71dc2968ec389fef999d664641cc68` |
| `aobench-gemma4:local-pilot` | [Ollama Gemma 4 12B](https://ollama.com/library/gemma4:12b) | `16e2290d9f56e7b93a279340bb2b1ed94888d5a1217b2fd2c5448041ab26bc44` |
| `embeddinggemma:latest` | [Ollama EmbeddingGemma](https://ollama.com/library/embeddinggemma) | `85462619ee721b466c5927d109d4cb765861907d5417b9109caebc4e614679f1` |

The registered Qwen and GPT-OSS aliases used a context setting of 24,576 and Gemma used 12,288. All three alias recipes specified temperature 0 and seed 20261128. The source specifications were `hf.co/unsloth/Qwen3.8-27B-GGUF:UD-Q5_K_S`, `gpt-oss:20b`, and `gemma4:12b`. For example, the GPT-OSS alias used this Modelfile.

```text
FROM gpt-oss:20b
PARAMETER num_ctx 24576
PARAMETER temperature 0
PARAMETER seed 20261128
```

A fresh installation can use the same recipe with the corresponding source and context parameters. Prepare the alias before running an experiment, then verify the **full** installed digest. A public registry tag can resolve to a different release or packaging. The digest is the authority for an exact rerun. Save the runtime version and the locally returned model family with the digest. The study used Ollama 0.40.19.

```sh
curl --fail --silent http://127.0.0.1:11434/api/tags |
  python -c 'import json, sys; [print(m["name"], m["digest"]) for m in json.load(sys.stdin)["models"]]'
```

Ollama reports the Qwen3.8 27B model under runtime family `qwen35`. The SQL profile sets `reasoning_effort: "none"` for that family. The verified GPT-OSS adapter uses low reasoning. A model or quantization change calls for a new comparison with that model held fixed in both arms. The local judge's early termination is reported separately from the later blinded scores. [Verified one-prompt pilot](codex-replication.md) · [Original benchmark data](../DATA.md)
