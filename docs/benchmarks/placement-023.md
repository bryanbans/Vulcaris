# BenchLM placement versus llama.cpp auto-fit

**Compare placement settings on the same model.** Across 20 launches, BenchLM recorded reply times and checked chat answers and generated code. Both configurations produced identical pass counts and similar median times. The accuracy checks must pass before BenchLM recommends a faster configuration.

![Each dot is one timed reply. The reply times overlap on both tasks.](../images/placement-023.png)

## What failed

- **Chat** passed 9 of 10 checks per side. Both missed the arithmetic check.
- **Coding** passed 9 of 15 checks per side. Both missed “Replace once”. All five generated Python functions per side passed the behavior tests inside Windows AppContainer. All ten violated the required plain-code format. We kept those failures.

The timed reply followed the checks. Every timed request reached its fixed 80-token limit. Times exclude model loading and the checks themselves. SD is the sample standard deviation. Each row has five measurements from one session.

| Task | Placement | Median ms | Range ms | SD ms | Sample variance ms² |
| --- | --- | ---: | ---: | ---: | ---: |
| Chat | llama.cpp auto-fit | 560.0 | 539.6–580.0 | 16.9 | 285.13 |
| Chat | BenchLM plan | 565.2 | 546.5–576.2 | 12.5 | 157.03 |
| Coding | llama.cpp auto-fit | 563.0 | 541.6–571.6 | 13.6 | 184.79 |
| Coding | BenchLM plan | 560.2 | 545.3–565.0 | 7.9 | 61.69 |

The [chat report](placement-023-chat.json) and [coding report](placement-023-coding.json) retain every pair, order, launch flags, check result and timing. Only the run ID and timestamp were removed. In each pair, `stock` means llama.cpp auto-fit and `candidate` means BenchLM placement. To recompute a row, take the last event’s `total_ms` from each pair for that arm. Earlier events are the graded checks.

## What changed between the two sides

On one Windows 11 desktop with a Ryzen 7 7800X3D, RTX 5070 Ti 16 GiB and 64 GB RAM, the v0.23.0 CLI launched the same CUDA llama-server b13171 with the same Qwen2.5 Coder 7B Q4_K_M weights. Both used 8,192 context, FP16 KV, eight threads, flash attention, temperature zero, seed 7 and prompt caching off. No simulated VRAM cap was applied.

The stock arm requested `-ngl auto --fit on --fit-target 1024`. BenchLM requested `-ngl 999`. Actual offloaded layer counts were unavailable. Both arms used the BenchLM harness. This isolates the choice of placement policy. It cannot establish frontend overhead, compare against hand-tuned settings or predict results on a different device. See the [separate native tuning study](../GUIDE.md#independently-tuned-native-comparisons).

## Repeat on Windows

Use the [v0.23.0 Windows ZIP](https://github.com/bryanbans/Vulcaris/releases/tag/v0.23.0), install the CUDA engine and the indicated catalog model, then exit Studio and close competing inference jobs. Open PowerShell in the extracted directory. Choose unused output filenames. The runtime hash pins the tested server and libraries. If your build differs, record its digest and treat it as a separate experiment.

```powershell
$runtime = "c484c804a09e2c671dee3a92ee429f81d05ee36c7e65b06550e3a5e7f07573e1"
$common = @("bench-hardware", "qwen2.5-coder-7b", "--paired", "--candidate", "plan",
            "--context", "8192", "--kv-quant", "f16", "--runtime-sha256", $runtime)
.\benchlm-cli.exe @common --paired-task coding --execute-checks --order-seed 723 --export coding.json
.\benchlm-cli.exe @common --paired-task chat --order-seed 724 --export chat.json
```

These screens are small. Background load and temperature may affect repeated launches. The misses disqualify the timing comparison under the [screening rules](../../benchlm/screening.py). To contribute evidence on a smaller machine, [run a Quick baseline](../guide/models.md#share-a-physical-pc-result) with a model that fits and review the export before sharing it.
