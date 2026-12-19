# BenchLM 0.10.0 workspace performance

December 12, 2026 · Windows x64 · Python 3.12 · RTX 5070 Ti

The same [benchmark script](../../benchlm/perf.py) ran against a source snapshot of [0.9.1](https://github.com/bryanbans/Vulcaris/tree/b9e6eaf) and 0.10.0 on one PC. Both runs used temporary homes. Models, documents and timings here describe individual workloads. These measurements do not predict generation speed.

| Workload | 0.9.1 | 0.10.0 |
| --- | ---: | ---: |
| First Projects state, no thread selected | 10,433,799 bytes | 78,865 bytes |
| Unchanged Projects response | 10,433,799 bytes | 155 bytes |
| Rename an unselected thread, response after refresh | 10,433,792 bytes | 370 bytes |
| Rename and save, median | 48.40 ms | 6.74 ms |
| First document query | 78.03 ms | 93.33 ms |
| Repeat document query, median | 76.80 ms | 8.50 ms |
| Launch the same already-loaded model again | 2,702 ms | 88 ms |

**Projects.** The fixture has 500 threads of 10 messages each, each message with 2,040 characters of repeated text. Payloads are UTF-8 JSON before HTTP headers. First state measures a response after storage opens. It excludes migration and browser rendering. The idle request measures the response after the wait ends. The UI normally waits on a change notification with a four-second timeout. A selected thread still includes its messages when it changes. The server keeps the working history in memory. SQLite adds disk usage for the search index and a one-time import cost.

**Spaces.** The fixture has 1,000 short, repetitive pages in one document. Times cover retrieval with the source list already loaded, including building or reading the index. File import, OCR and model inference are separate. The first query paid about 15 ms to build the index. Results stayed identical on repeat. More diverse vocabulary can increase index size and cost.

**Model.** Qwen 2.5 Coder 7B Instruct Q4_K_M, 8,192-token context, placement comparison off. Each version launched once and then requested the same model again. The second request restarted llama-server in 0.9.1 and kept the same process in 0.10.0. This is a single pair of runs with 50 ms readiness polling. OS file caching can affect startup. No cold-start or tokens-per-second improvement is claimed.

## Reproduce

From a source checkout with dependencies installed, run the first command for synthetic cases. For the optional launch test, put llama-server on PATH and provide a local model.

```sh
python -m benchlm.perf
python -m benchlm.perf --model /path/to/model.gguf
```

The script reports medians of seven repeated operations and single first-query and launch observations. To compare an older checkout, copy the same script into its benchlm package. The [CI workflow](../../.github/workflows/workspace-performance.yml) tests consistency, initial and idle response size limits, search and index creation. It uploads timings as an artifact. Timing thresholds would be noisy on shared runners.

## Language decision

Keep Python for orchestration and BM25 ranking, SQLite for transactions and indexed substring search, and llama.cpp for inference. The largest observed gains came from avoiding repeated transfers, tokenization and restarts. A Rust extension would add another compilation target across the Windows, macOS and Linux packages. Revisit it if profiling representative large, varied collections shows a remaining CPU bottleneck after indexing.
