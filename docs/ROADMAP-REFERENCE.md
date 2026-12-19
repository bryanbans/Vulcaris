# Engineering reference through v0.16.0

> Historical snapshot from December 13, 2026, when Vulcaris was called BenchLM. Names, commands and paths such as `benchlm/` are from that time. The [active roadmap](ROADMAP.md) supersedes all schedules, priority numbers and proposed release gates below. Use this reference for implementation history, handoff notes and design detail.

**Project status update:** December 13, 2026

**Repository:** https://github.com/bryanbans/Vulcaris · [main](https://github.com/bryanbans/Vulcaris/tree/main) is the only branch. The merged `platform-setup`, `release-v0.8.2`, and `placement-check` branches were deleted on December 8, 2026.<br>
**This document:** `docs/ROADMAP.md` in the repository. Update it in the same commit as the change it describes.<br>
**User guide release check** · Update the [GitHub user guide](README.md) alongside changes to Studio. Check the Basic and Power paths, button names, example results, troubleshooting advice and chapter links against the release. Keep developer commands in the [technical reference](GUIDE.md).

**README release check** · For each major user-facing feature, explain the benefit near the top of the [README](../README.md), link to a concrete walkthrough, and show how to try it. Verify examples against the build, state relevant limitations and check the rendered links. See [hardware-aware intelligent routing](DEMO-NOTES.md#see-why-studio-picked-a-model).

**Canonical local clone:** `C:\Users\User\software-development\BenchLM` (tool-neutral location, moved December 8, 2026). The previous clone at `C:\Users\User\.gemini\antigravity\scratch\BenchLM` is retained untouched as a backup and is no longer used.<br>
**Archived build** **[v0.16.0](https://github.com/bryanbans/Vulcaris/releases/tag/v0.16.0)** · Windows x64 ZIP, Python wheel, source distribution, and `windows-SHA256SUMS.txt`.
**Platform previews:** The Apple Silicon DMG and Ubuntu 24.04 amd64 Debian package are built and smoke-tested by the **Cross-platform packages** CI workflow on main. They remain previews. [Build results](https://github.com/bryanbans/Vulcaris/actions/workflows/platform-packages.yml)
**Automated tests:** 200 tests (`python -m unittest discover -s tests -t .`). Every test run uses a throwaway `BENCHLM_HOME`. Historical source sandbox failures are environment-dependent. Check the packaged sandbox separately.
**Brand positioning:** *"Benchmark and tune local AI models for the PC you already own."*

---

## v0.16.0 • Benchmark and tune your PC

- [Setup wizard](guide/start.md#setup-wizard) opens on first use and can be rerun. Finish with chat, a benchmark or a tuning comparison. The task guide and optimizer also link to the speed test.
- [Benchmark My PC and Optimize My PC](guide/models.md#benchmark-and-tune-your-pc) cover quick and sustained tests, local diagnostics, measured recommendations, preset retests and versioned history. Basic and Power share the same workflow.
- Small pinned text and vision models, Linux AMD and Intel detection, guarded Vulkan cache options and revised CPU/GPU placement estimates improve low-memory planning. Physical budget-device measurements remain a priority.
- The Windows download includes the evidence modes developed for the earlier draft. The [release overview](../README.md) and user guide now show real Studio benchmark screens.

### Evidence-based answers (v0.15.0 draft, included in v0.16.0)

- [Chat response modes](guide/evidence.md) cover General, Grounded, Strict and Research. Studio records the mode and source count per answer.
- The Strict selector in benchlm/ui/evidence.js accepts only valid passage IDs. Research and Grounded expose retrieved references for manual review.
- Tested conflicting deadlines, missing budget evidence, citation navigation, chat restoration and narrow screens. Research can still infer unsupported agreement. Future work includes measuring selection relevance and claim support across models.

## v0.14.0 • Automated AI workflows

- [Workflow guide](guide/workflows.md) covers local scheduled and on-demand reports, review before generation, automatic consent, change tracking, cancellation, history and Markdown exports.
- `benchlm/workflows.py` owns the local scheduler, SQLite queue, document selection and bounded local inference. `benchlm/ui/workflows.js` provides templates, a source preview, approval controls, limits and report inspection. Private Session suspends execution.
- Studio must be running. Missed occurrences request review. Weekly comparisons prefer last calendar week and display the actual baseline. Larger multi-stage workflows and background service integration remain open.

## v0.13.0 • Living knowledge base

- [Folder walkthrough](guide/files.md#living-knowledge-base) covers one watched folder per Private Space, incremental sync, change inspection, pause, disconnect, page citations and local search before chat.
- `benchlm/knowledge.py` stores file versions, passages, FTS5 terms and vectors in separate SQLite files per Space. `benchlm/embeddings.py` runs the opt-in Nomic model with the existing local llama.cpp engine. `benchlm/ui/knowledge.js` manages the controls and source inspection. No new Python runtime dependencies.
- [2,003-file retrieval check](benchmarks/knowledge.md) covers an exact invoice ID and three paraphrases. Follow up with larger multilingual and Office collections. Background OCR and encrypted storage remain open.

## v0.12.0 • Private memory

- [Studio memory walkthrough](guide/privacy.md#private-memory) covers personal notes, separate Private Space workspaces, local project decisions, review, expiry, receipts and temporary sessions.
- Python SQLite storage in `benchlm/memory.py` and shared vanilla JS in `benchlm/ui/memory.js`. Explicit, bounded selection keeps inference free of background extraction and embeddings. Edited notes receive new IDs. Queued tasks revalidate IDs at execution.
- The database is unencrypted. Memory deletion cannot revoke details already generated in a reply. Separate evidence-only document answering remains open.

## v0.11.0 • Hardware-aware model routing

- [Studio Chat routing](GUIDE.md#model-routing) supports Automatic, Fastest, Highest Quality, and Manual in both workspaces. Selecting a model explicitly in the header pins the choice. Each new response records its model.
- Rules use the task, local calibration profiles and coding outcomes, available memory, reserve, context, and installed projector files. Automatic PDF import probes for scanned pages before starting vision. Projects and API callers keep explicit controls.
- Next, collect routing accuracy and switch latency across more hardware and languages. Test the [local intelligence roadmap](#local-intelligence-roadmap) against user workflows before extending its scope.

## v0.10.0 • Workspace performance and storage

- Projects uses transactional SQLite, FTS5 with a scan fallback, summary-first loading and revision-based long polling. [Upgrade and retention](PROJECTS.md#storage-and-upgrades) covers the preserved JSON backup.
- Private Spaces caches BM25 term counts for stored documents. Interactive launches can reuse a live model. GGUF discovery caches only bounded header metadata.
- [Measurements and language decision](benchmarks/workspace-0.10.md) cover the matched 0.9.1 comparison. CI records synthetic timings and gates payload sizes. Keep native SQLite and llama.cpp alongside Python. Profile diverse, large collections and server memory before adding another compiled dependency.

## December 12 · Workflow demos

The [README](../README.md) now shows the v0.9.1 Studio preview, cited workbook analysis and Projects queue using a local model. The [Nightshift example](../examples/nightshift/README.md) includes the recorded HTML, starter files and a repeatable coding benchmark. The external agent workflow is documented separately from the local API demo. These demos were recorded on v0.9.1.

## v0.9.1 • Studio and Projects usability

- Basic and Power are shared across Studio and Projects. The stored value for Power remains `advanced` for compatibility. Basic starts new project runs locally and hides coding controls. Power surfaces provider prerequisites before sending.
- Chat groups everyday tasks, sample files and developer tools. Models prioritizes installed and recommended options and adds search, task filters, ordering and empty-state recovery. Power distinguishes estimates from measurements.
- Projects adds a native folder picker with a browser path fallback, quick navigation, file filtering and larger diff previews. See the [workspace guide](PROJECTS.md).
- The network indicator describes connection and lock state. The UI no longer presents an unmeasured byte count. Chat deletion requires confirmation and defaults to Cancel.
- Browser checks covered light and dark themes, 375–390 px phone layouts, 960 × 640 and 1280 × 720 desktop layouts, keyboard navigation, project setup, model filters and cancellation. Remaining validation includes native picker behavior across operating systems, assistive technology testing, longer sessions with large project histories and live provider sign-in flows.

## v0.9.0 • Projects workspace

[Project guide](PROJECTS.md) • Server and job lifecycle in `benchlm/projects.py`, HTTP integration in `benchlm/server.py`, UI in `benchlm/ui/projects.html`, coverage in `tests/test_projects.py`.

- **Implemented** folder and scratch threads with a persistent FIFO queue, cancellation, restart approval, forks, search, pinning and archiving. Studio Chat and Spaces remain separate.
- **Implemented** text preview, excerpt insertion, repository status, tracked diffs, managed Git worktrees and guarded cleanup.
- **Implemented** local and opt-in external Codex/Claude Code calls, model overrides, editable handoffs, automated review and a bounded two-agent swarm with synthesis. Codex edits require a managed checkout. No provider credentials are stored by Projects.
- **Still open** live cross-provider compatibility testing, per-turn change attribution, CLI progress streaming, parallel local model loading, merge assistance and autonomous PM workflows. The later waves describe broader targets. The v0.9.0 features above supersede overlapping plans.
- **Validation** includes a real Qwen 2.5 Coder 7B reply, real Git checkout and cleanup checks, and simulated CLI and parallel execution tests. No live paid provider sessions were used.

## Quick Handoff Brief (For Continuing Development)

### Single source of truth and working locations

Several AI tools contribute to this project. To avoid divergent copies:

1. **GitHub `main` is the only source of truth.** Every tool commits and pushes there. Nothing is built or released from unpushed local work.
2. **Commit identity:** `git -c user.name=bryanbans -c user.email=252185257+bryanbans@users.noreply.github.com`. No AI co-author lines or attribution.
3. **Windows build and release folder:** `C:\Users\User\software-development\BenchLM`. It holds `.build-venv`, the audited inputs in `build\`, and release records in `dist\`. Fetch and fast-forward before each use. Never install extra packages into `.build-venv`.
4. **Engine runtime:** `C:\Users\User\.benchlm\bin` (llama.cpp b13041, commit `56354d960`). It is BenchLM's runtime folder, not a project copy.
5. **Cloud development clones** push to main and never edit the Windows folder directly.
6. Any AI tool still configured with the old antigravity path must be repointed to the canonical clone.

### Stack & Architectural Constraints
- **Runtime:** Python 3.10+ (tested on Python 3.12 Windows x64), stdlib `ThreadingHTTPServer`, vanilla HTML/CSS/JS frontend (`benchlm/ui/index.html` + `benchlm/ui/documents.js`), native OS WebView (`pywebview` / Edge WebView2 on Windows, WKWebView on macOS, GTK/WebKitGTK in the Ubuntu preview), and `llama.cpp` (`llama-server`) managed locally under `~/.benchlm/bin`.
- **Strict Dependency Discipline:** Runtime dependencies are intentionally minimal (`pypdf`, `Pillow`, `pypdfium2`, plus `pywebview` for desktop packaging). **`packaging/package_windows_release.py` asserts an exact set of 17 third-party packages and bundles their licenses** during audited Windows release builds. Prefer Python stdlib for new features unless a new dependency is explicitly approved and added to the packager audit.
- **Security & Privacy Invariants:**
  - Default bind is strictly loopback (`127.0.0.1:4141`); non-loopback binds auto-enable API key auth.
  - Same-origin (`Origin` header) checks guard sensitive control POST endpoints (`/api/airlock`, `/api/sandbox/execute`, `/api/activity/clear`, `/api/cases/dry-run`, `/api/settings/*`).
  - Untrusted/AI-generated Python executes **only** inside `benchlm/sandbox.py`. Windows uses a zero-capability AppContainer + Job Object and is verified in the packaged build. Linux `bwrap` and macOS `sandbox-exec` paths exist in source, but isolated Python is unavailable in the macOS and Ubuntu packages until the bundled worker is validated.
  - Offline Lock blocks non-loopback sockets inside the Python process only. It does not govern the `llama-server` child process.
  - `.gitattributes` marks `.pdf`, `.docx`, `.xlsx`, `.png`, `.gif`, `.ico`, `.gguf` as `binary` and `.sh` as LF. Source files have no explicit EOL rule, so editors that write CRLF show line-ending-only changes in Windows clones.
- **Verification Commands (Windows PowerShell, from the canonical clone):**
  - Full test suite: `.build-venv\Scripts\python.exe -m unittest discover -s tests -t . -v`
  - Standalone Windows executables: `powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1`
  - Audited release ZIP + SHA-256 sums: `python packaging\package_windows_release.py`
  - Packaged sandbox verification: `dist\benchlm-cli.exe sandbox-check`
  - Matched hardware benchmark: `benchlm bench-hardware qwen3-30b-a3b --budget 12 --headroom-gib 4.2 --llama-server C:/Users/User/.benchlm/bin/llama-server.exe` with pinned build b13041 and an installed model.
  - Wheel and sdist: [Python release packages](../.github/workflows/python-packages.yml) builds from main and verifies the installed wheel outside the checkout. Keep release tooling out of `.build-venv`.

### Release procedure (Windows)

1. Write `dist\release-<ver>.ps1` and a `.cmd` launcher in the canonical clone.
2. Start the `.cmd` from File Explorer.
3. The script updates to the release commit, runs tests, builds, packages, smoke-tests the packaged CLI including `benchlm-cli sandbox-check`, then runs `gh release create` (GitHub CLI signed in as `bryanbans`).
4. Status is written to `dist\release-<ver>-result.json` and `dist\release-<ver>.log`. Only the three known source-mode sandbox test failures are tolerated, and only when the packaged `sandbox-check` passes.

### Cross-platform package and recovery handoff

- Build the Apple Silicon DMG with `bash packaging/build_macos_dmg.sh` on native arm64 macOS and the Ubuntu 24.04 amd64 package with `bash packaging/build_linux_deb.sh` on Ubuntu. The **Cross-platform packages** workflow (`.github/workflows/platform-packages.yml`) verifies the package checksum, installs or mounts the artifact, and runs `packaging/smoke_first_inference.py` from a temporary BenchLM data directory. Each job has a 30-minute limit, and the Ubuntu job sometimes hits it on slow apt installs. [Build and validation guide](PLATFORM-VALIDATION.md)
- POSIX setup pins llama.cpp b13041 and its SHA-256 digests, preserves shared-library aliases, checks the staged executable before activation, and retains the previous installation. Ubuntu explicitly declares its engine runtime and CA certificate dependencies.
- Desktop startup or engine failure exposes the error and expandable local logs. Users can retry, try CPU with a shorter context, repair the engine, or choose another model. Shipped on Windows in v0.8.2. Playwright verified the recovery controls at 1,200 px and 390 px.
- The previews require Developer ID signing and notarization for public macOS distribution and a validated packaged sandbox worker for isolated Python execution. Isolated Python execution is unavailable in the two previews.

### Codebase Map
- **Core Server, Engine & Storage:** `benchlm/server.py`, `benchlm/engine.py`, `benchlm/storage.py`, `benchlm/cli.py`, `benchlm_desktop.py`, `benchlm/telemetry.py`
- **Spaces, Documents, Redaction & MCP:** `benchlm/spaces.py`, `benchlm/documents.py`, `benchlm/redactor.py`, `benchlm/sample_packs.py`, `benchlm/mcp_connector.py`, `benchlm/mcp_folder.py`, `benchlm/airlock.py`
- **Hardware, Models & Planner:** `benchlm/manifest.json`, `benchlm/manifest.py`, `benchlm/models.py`, `benchlm/hardware.py`, `benchlm/gguf.py`, `benchlm/gguf_check.py`, `benchlm/planner.py`, `benchlm/downloader.py`, `benchlm/setup_engine.py`, `benchlm/finder.py`, `benchlm/profiles.py`, `benchlm/runtime_profiles.py`
- **Sandbox, Benchmarks & Cases:** `benchlm/sandbox.py`, `benchlm/calibrate.py`, `benchlm/eval_coding.py`, `benchlm/eval_vision.py`, `benchlm/cases.py`, `benchlm/bench.py`, `benchlm/verify_tools.py`, `benchlm/eval_profiles.py`, `benchlm/hardware_bench.py`, `benchlm/benchmark_lookup.py`, `benchlm/placement.py`, `benchlm/benchmarks/` (bundled reports for the lookup)
- **Desktop UI:** `benchlm/ui/index.html`, `benchlm/ui/documents.js`, `benchlm/ui/logo.svg`, `benchlm/ui/benchlm.ico`
- **Packaging & CI:** `packaging/build_exe.ps1`, `packaging/package_windows_release.py`, `packaging/install_windows.ps1`, `packaging/build_macos_dmg.sh`, `packaging/build_linux_deb.sh`, `packaging/smoke_first_inference.py`, `packaging/collect_posix_licenses.py`, `packaging/exclude_system_runtime.py`, `.github/workflows/platform-packages.yml`
- **Tests (9 suites, 97 tests):** `tests/test_benchlm.py`, `tests/test_benchmark_lookup.py`, `tests/test_cases.py`, `tests/test_eval_coding_v2.py`, `tests/test_gguf_import.py`, `tests/test_mcp_connector.py`, `tests/test_milestone4.py` (occasionally flaky), `tests/test_placement.py`, `tests/test_spaces_airlock_docs.py`. `tests/__init__.py` sets a throwaway `BENCHLM_HOME`.
- **Docs & Visuals:** `README.md`, `docs/GUIDE.md`, `docs/PLATFORM-VALIDATION.md`, `docs/benchmarks/`, `docs/images/` (`workbench-showcase.png`, `social-preview.png`, `pillars-{dark,light}.svg`, `smart-secure-safe-{dark,light}.svg`, `logo-wordmark-{dark,light}.svg`, `guided-benchmark-demo.gif`, `codex-local-demo.gif`, `gguf-projector-demo.gif`, `offline-pdf-demo.gif`, `orbit-lab-demo.gif`, `terminal-activity.png`), `examples/`. The README highlights the desktop guides, paired coding-client quick starts, scanned-PDF OCR, and the current platform preview status. The Orbit Lab clip shows a locally generated spacecraft simulator responding to launch speed in Live Preview.

### CLI commands (v0.8.9)

`hardware`, `setup`, `list`, `inspect`, `lookup`, `placement`, `sandbox-check`, `plan`, `pull`, `rm`, `run`, `terminal`, `connect`, `chat`, `recommend`, `bench`, `bench-hardware`, `diagnostics`, `finder`, `calibrate`, `eval-coding`, `eval-vision`, `case` (`list`, `create-coding`, `import`, `export`, `run`), and `mcp-folder`.

---

## Release Progress Through v0.8.9

| Release | What shipped | Verification and evidence |
| --- | --- | --- |
| **[v0.5.1](https://github.com/bryanbans/Vulcaris/releases/tag/v0.5.1)** | GGUF-aware MoE planning uses actual per-layer expert tensor sizes and attention dimensions when available. Calibration reports runtime-measured prefill and generation separately, first-token latency, cold and warm turns, and peak memory. The CLI accepts a prompt file and GPU reserve. | One Qwen 3 30B-A3B run per configuration improved from 38.5 to 40.5 tok/s at the 8 GiB software budget and from 53.8 to 57.2 tok/s at 12 GiB, compared with the old BenchLM planner on an RTX 5070 Ti. 33 automated tests passed. |
| **[v0.6.0](https://github.com/bryanbans/Vulcaris/releases/tag/v0.6.0)** | The three-step wizard recommends a model, weight quantization, cache precision, and context window from available VRAM, RAM, and disk space. It can reuse installed weights and apply the plan automatically. Full-GPU placement is preferred when weights and runtime memory fit. Hybrid GPU/RAM placement supports larger models. Added verified-download Q3_K_M and Q5_K_M variants of Qwen 2.5 Coder 7B. | Verified live 7B full-GPU and 30B hybrid inference on the RTX 5070 Ti. Checked the wizard at desktop and mobile widths. 34 automated tests passed. |
| **[v0.7.0](https://github.com/bryanbans/Vulcaris/releases/tag/v0.7.0)** | **Quality** uses FP16 KV cache by default. **Balanced** (Q8_0) and **Max Speed** (Q4_0) are opt-in. The desktop shows the active profile, actual cache precision, context, and placement, including FP16 fallback. The profile comparison runs the same model across all three presets, records coding and tool outcomes alongside speed and memory, and restores the previous model and profile. | Qwen 2.5 Coder 7B at 8,192 context on the RTX 5070 Ti scored 1/3 coding and 1/2 tool checks in both Quality and Balanced. Max Speed saved 0.44 GiB versus Quality, ran at 132.4 versus 142.0 tok/s, and passed 0/3 coding tasks and 0/2 tool checks. All three profiles failed the multi-file task and Anthropic check. 35 automated tests passed. [Profile methodology and results](https://github.com/bryanbans/Vulcaris/blob/v0.7.0/docs/GUIDE.md#example-results) |
| **[v0.8.0](https://github.com/bryanbans/Vulcaris/releases/tag/v0.8.0)** | `bench-hardware` pairs decode speed, verified prompt length, VRAM and system RAM peaks, coding completion, and OpenAI/Anthropic tool round trips. The GitHub README, technical guide, and relevant CUDA setup wizard configurations link to the published results. Raw JSON and reproduction commands accompany the report. | Matched BenchLM placement against native auto-fit using the same pinned llama.cpp b13041 binary (commit `56354d960`), GGUF, FP16 KV cache, 16,384-token context, and shared API/test harness. 36 automated tests passed. [Hardware report and raw data](https://github.com/bryanbans/Vulcaris/blob/v0.8.0/docs/benchmarks/8-12-gib.md) |
| **[v0.8.1](https://github.com/bryanbans/Vulcaris/releases/tag/v0.8.1)** | Anthropic SSE reports `max_tokens` on truncation and emits a complete standalone text-form call as a single tool block. The benchmark disables thinking, uses automatic tool choice, replays the actual tool call and result, and asks for the exact pass count. | Both OpenAI and Anthropic checks passed in all four matched reruns. 39 tests passed. [Follow-up and raw reports](https://github.com/bryanbans/Vulcaris/blob/v0.8.1/docs/benchmarks/8-12-gib.md#tool-call-follow-up-in-v081) |
| **[v0.8.2](https://github.com/bryanbans/Vulcaris/releases/tag/v0.8.2)** | Desktop engine recovery on Windows: startup errors and local logs, with retry, CPU with a shorter context, engine repair, or another model. Setup checks the staged engine before replacing the existing installation. The POSIX installer pins the llama.cpp build and archive hashes. Build workflows for the macOS Apple Silicon and Ubuntu x86-64 previews. The README adds Claude Code setup, a hardware fit table, and badges. | Windows x64 ZIP, wheel, sdist, and checksum file published. macOS and Ubuntu builds remain preview artifacts. Includes the v0.8.1 tool-call fixes. [Platform build and validation guide](https://github.com/bryanbans/Vulcaris/blob/v0.8.2/docs/PLATFORM-VALIDATION.md) |
| **[v0.8.3](https://github.com/bryanbans/Vulcaris/releases/tag/v0.8.3)** | **Open your own GGUF** (`benchlm/gguf_check.py`, `benchlm-cli inspect`, `/api/models/check`, `/api/models/import`): pre-launch checks for incomplete downloads, missing split parts, unsupported architecture or tensor format, missing tokenizer or chat template, missing vision projector, and fit on this PC, each with a reason and next step. Imported models are remembered, and removing one never deletes the file. **Hardware lookup** (`benchlm/benchmark_lookup.py`, `benchlm-cli lookup`, `/api/benchmarks`): filter tested configurations by GPU, VRAM, OS, model, context, and completed workload, and compare two or three side by side. Local `bench-hardware` runs appear as This PC. **Fixes:** AMD and Intel GPUs on Windows report full VRAM instead of the 4 GiB `AdapterRAM` cap. Quantization names for llama.cpp file types 19 and above are correct. **`benchlm-cli sandbox-check`** verifies the packaged sandbox for release. | Release script ran 73 tests (the 3 known source-mode sandbox failures only), built and packaged, confirmed `benchlm 0.8.3`, and passed the packaged `sandbox-check` (AppContainer starts, verified, network blocked, user files blocked). Published as Latest with ZIP, wheel, sdist, and `windows-SHA256SUMS.txt`. |
| **[v0.8.4](https://github.com/bryanbans/Vulcaris/releases/tag/v0.8.4)** | **Faster placement check** (`benchlm/placement.py`, `benchlm-cli placement`, Model settings switch): on the first start of a model that spills to RAM, BenchLM times its own placement and llama.cpp's `--fit on`, keeps the fit only when it decodes at least 2% faster, and saves the winner per model file, settings, GPU, and engine build. A saved fit that stops starting is forgotten. Benchmarks and evaluations keep BenchLM placement. Every test run uses a throwaway `BENCHLM_HOME`. | On the RTX 5070 Ti, Qwen 3 30B-A3B at 16K with FP16 cache decoded 71.8 tok/s with BenchLM placement and 85.9 tok/s with llama.cpp fit, which was kept. The next start used the saved result, and the 7B skipped the check. Release script ran 86 tests (only the 3 known source-mode sandbox failures), confirmed `benchlm 0.8.4`, and passed the packaged `sandbox-check`. |
| **[v0.8.5](https://github.com/bryanbans/Vulcaris/releases/tag/v0.8.5)** | **Faster prompt processing on hybrid placements** (`benchlm/hardware.py`, `benchlm/planner.py`, `benchlm/hardware_bench.py`, `benchlm/benchmark_lookup.py`, CLI, UI): detects physical CPU cores on Windows, macOS, and Linux for `-t` thread sizing; adds `-b 2048 -ub 2048` (capped at context, reserving 0.50 GiB compute VRAM) for RAM-spilling hybrid placements only; records `prefill_tok_per_sec` per row in `bench-hardware` reports and displays prefill speed in `benchlm lookup` and the desktop Hardware Lookup table and compare view. `--n-cpu-moe` and `-tb 16` were measured and not adopted because they did not beat `-ot` and physical-core `-t`. | Measured on RTX 5070 Ti + Ryzen 7 7800X3D (8C/16T) with ~8K-token prompts (`cache_prompt: false`, 2 runs): Qwen 3 30B-A3B MoE hybrid prefill rose from 1,577.3 to 3,241.4 tok/s (+105%) with decode unchanged (67.9 vs 68.3 tok/s, +215 MiB VRAM); Qwen 2.5 Coder 7B dense spill (`-ngl 18`) prefill rose from 2,845.3 to 4,845.6 tok/s (+70%, decode 19.4 vs 19.3 tok/s, +489 MiB VRAM). Live `BenchEngine` launch verified. 90 tests in 9 suites. |
| **[v0.8.6](https://github.com/bryanbans/Vulcaris/releases/tag/v0.8.6)** | **Codex CLI integration.** The loopback API serves OpenAI Responses, including streaming function calls and token counting. The coding tools panel and `benchlm connect` provide a Codex configuration, and the activity ledger identifies Codex CLI traffic. | Codex CLI 0.174.0 with Qwen3 30B-A3B (16K context) on Windows x64 and RTX 5070 Ti read and edited a Python file via shell tools, ran its unit test, then correctly reported the passing result. Regression tests cover the native stream, usage and tool-call telemetry, token counts, and recovery when the engine is unavailable. [Setup guide](https://github.com/bryanbans/Vulcaris/blob/main/docs/GUIDE.md#codex-cli). |
| **[v0.8.7](https://github.com/bryanbans/Vulcaris/releases/tag/v0.8.7)** | **Local scanned-PDF support.** Chat and Private Spaces use the running vision model for pages without selectable text. OCR text retains its source page number and original preview. Up to eight pages without selectable text per import. | On Windows 11 with an RTX 5070 Ti and Qwen2.5-VL 7B, BenchLM read a rasterized catalog page in a mixed PDF with Offline Lock enabled, answered a question with the scanned page citation, and displayed the original. A scan-only PDF also passed Private Space import and preview. Regression tests cover page order, import limits, and unavailable or incomplete OCR. [Setup guide](https://github.com/bryanbans/Vulcaris/blob/main/docs/GUIDE.md#read-a-scanned-pdf-locally). |
| **[v0.8.8](https://github.com/bryanbans/Vulcaris/releases/tag/v0.8.8)** | **Desktop guides.** Connect Codex CLI or Claude Code, prepare files and recover OCR, or evaluate one or two installed models on a benchmark case. Detailed controls remain reachable. | [Guided workflows](https://github.com/bryanbans/Vulcaris/blob/main/docs/GUIDE.md#guided-workflows). |
| **[v0.8.9](https://github.com/bryanbans/Vulcaris/releases/tag/v0.8.9)** | **Terminal workspace.** Start or attach to the existing loopback engine, follow keyboard-guided model setup, stream chat, inspect activity and logs, and read local coding-client settings from the shell. | Windows console verification covered a real local reply, live activity, and detaching without stopping the shared engine. [Terminal guide](https://github.com/bryanbans/Vulcaris/blob/main/docs/GUIDE.md#terminal-workspace). |

### What the Published Hardware Benchmarks Show

| Software VRAM budget | Model and placement | Median coding decode | Longest verified prompt | Peak VRAM / system RAM | Coding and tool checks (v0.8.0) |
| --- | --- | ---: | ---: | --- | --- |
| 8 GiB | Qwen 2.5 Coder 7B, BenchLM | 140.7 tok/s | 12,238 tokens | 7.40 / 19.4 GiB | 1/3 coding, multi-file failed, 1/2 tools |
| 8 GiB | Qwen 2.5 Coder 7B, llama.cpp auto-fit | 141.1 tok/s | 12,238 tokens | 7.42 / 20.3 GiB | 2/3 coding, multi-file passed, 1/2 tools |
| 12 GiB | Qwen 3 30B-A3B, BenchLM | 42.8 tok/s | 12,221 tokens | 9.92 / 33.8 GiB | 2/3 coding, multi-file passed, 1/2 tools |
| 12 GiB | Qwen 3 30B-A3B, llama.cpp auto-fit | 46.5 tok/s | 12,221 tokens | 11.17 / 32.7 GiB | 2/3 coding, multi-file passed, 1/2 tools |

These were single paired runs on a 16 GiB-class RTX 5070 Ti with a Ryzen 7 7800X3D and 64 GB DDR5-4800. The first 30B runs exceeded both nominal VRAM targets. The 12 GiB pair shown above used 4.2 GiB of requested headroom. Verified prompt lengths reflect recall on the tested fixture. Memory peaks are system-wide. In these v0.8.0 rows the OpenAI edit passed and the Anthropic round trip failed. The v0.8.1 reruns below passed both. Validation on physical 8 to 12 GiB cards remains open. [Full protocol and over-budget results](https://github.com/bryanbans/Vulcaris/blob/v0.8.0/docs/benchmarks/8-12-gib.md)

**v0.8.1 follow-up.** The sandbox-graded OpenAI edit and Anthropic SSE round trip both passed for the 7B at the 8 GiB software target and the 30B at 12 GiB, each under BenchLM and llama.cpp auto-fit. The same pinned runtime, model digests, FP16 KV cache, and 16,384-token context were used. The Anthropic result used simulated pytest output. One earlier 30B auto-fit attempt exited during startup. The complete benchmark rerun passed. [Matched v0.8.1 reruns](https://github.com/bryanbans/Vulcaris/blob/v0.8.1/docs/benchmarks/8-12-gib.md#tool-call-follow-up-in-v081)

### Workspace Features Shipped in v0.5.0

| Feature | How it helps |
| :--- | :--- |
| **Private Spaces & Office files** | Keep PDFs, Word (`.docx`), Excel (`.xlsx`), emails (`.eml`), and notes together. Search and ask about them across conversations with on-device BM25 page retrieval and clickable `[Source: file, p. X]` citations. |
| **Reusable assistants** | Give a Space standing instructions, such as how to review SOPs or quiz a student, and copy them to another Space. |
| **Working Briefs** | Save findings, questions, and checklists from a chat in one place you can revisit, mask personal IDs locally, export, or print. |
| **Guided sample Spaces** | Try construction, law school, and retirement workflows with fictional `.pdf`/`.docx`/`.xlsx` files before bringing in your own. |
| **Airlock controls** | Use **Offline Lock** to block non-loopback sockets inside BenchLM and **Ephemeral Mode** (Private Session) to keep a conversation out of saved disk history. |
| **Local MCP connectors** | Pull in text from a selected local folder or trusted local MCP server (`benchlm/mcp_connector.py`, `benchlm/mcp_folder.py`), and preview the result before attaching it to your chat. |

---

## Complete Feature Inventory (v0.8.9)

### 1. Desktop Studio, Onboarding & GitHub Presence
- **Terminal workspace:** Interactive `benchlm terminal` entry point for keyboard-first users. Views share the loopback engine and telemetry while this workspace runs entirely in the shell.
- **Task guides:** Connect a coding tool, ask about files, or run a benchmark from the chat start screen or persistent Guides menu.
- **Native Desktop App (`BenchLM.exe`) & CLI (`benchlm-cli.exe`):** Zero-terminal desktop window via `pywebview`, clean `llama-server` shutdown on close.
- **Basic & Advanced Workspace Modes:** Clean **Basic mode** for everyday use; **Advanced mode** for hardware planner, benchmarks, live telemetry, engine logs, and coding-tool API controls.
- **Guided 3-Step Setup Wizard:** Checks engine/models, runs 1-click `llama-server` install, recommends a model, weight quantization, cache precision, and realistic context from available memory and storage, and applies the chosen launch settings automatically. Installed models can be reused, and relevant CUDA configurations link to the published 8 to 12 GiB results.
- **Engine Recovery (v0.8.2):** Startup and engine failures show the error and local logs, with retry, CPU with a shorter context, engine repair, or another model.
- **GitHub Page & Launch Kit:** The README leads with BenchLM's local workflows, links to the latest published release, and includes Claude Code setup, a hardware fit table, and two captured dark-mode demos covering offline PDF citations and an interactive color mixer in Live Preview. The launch kit and social preview asset remain in the repository. [Current GitHub README](https://github.com/bryanbans/Vulcaris#readme)

### 2. Chat, Reasoning & Verification
- **Purpose-Built Modes:** *Everyday assistant*, *Personal tutor (quiz & cite)*, *Prepare questions & figures*, *Spot gaps & build checklist*, *Coding assistant*, *Image & scan analyst*, and *Concise answers*.
- **1-Click "Second Opinion":** Cross-check any assistant reply inline against a second installed local model on the same prompt and retrieved pages, with an automatic numbers/citations diff summary.
- **Persistent Chat History & Export:** Searchable local history under `~/.benchlm/chats` with `.md` and PII-redacted `.md` export.

### 3. Private Spaces, Reusable Assistants, Office Files, Working Briefs & Local MCP
- **Scanned PDF OCR:** With a local vision model running, attach scans in chat or a Space and check OCR text against the original cited page.
- **Private Spaces (`benchlm/spaces.py`):** Persistent local document/image collections with 1-click **Guided Sample Spaces** (Construction Ops, Law School Tutor, Retirement Prep) and **Reusable Assistants** (standing per-Space instructions copyable across Spaces).
- **Native Document Extraction (`benchlm/documents.py`):** Pure-stdlib + `pypdf`/`pypdfium2` extraction for **PDF** (with original PDF page previews), **Word (`.docx`)**, **Excel (`.xlsx`)**, **Email (`.eml`)**, **CSV/TSV**, Markdown, code, and images.
- **On-Device BM25 + Phrase Page Retrieval:** Automatically selects the most relevant pages within the active model's context budget while preserving 1-based page numbers for clickable citations.
- **Working Briefs & 1-Click Local Personal-ID Masking (`benchlm/redactor.py`):** Right-hand checklist/brief drawer with checkboxes, clean Print / `.md` export, and deterministic local scrubbing of SSNs, EINs, account/policy/member IDs, Luhn-verified cards, emails, phone numbers, and custom terms.
- **Local MCP Connectors (`benchlm/mcp_connector.py`, `benchlm/mcp_folder.py`):** Connect a local folder or trusted local MCP server, browse resources or read-only tool outputs, preview text before attaching, and add it directly to chat.

### 4. Code, Live Preview, Kernel Sandbox & External Coding Tools
- **Live Interactive HTML/Canvas/SVG Split Preview:** Auto-renders HTML/SVG code blocks in a CSP-locked split pane.
- **1-Click Isolated Python Runner (`benchlm/sandbox.py`):** Runs chat Python blocks inside a zero-capability Windows AppContainer + Job Object with zero network, zero user-folder access, 512 MiB memory cap, and read-only mounting of attached CSV/text tables. Linux `bwrap` and macOS `sandbox-exec` paths exist in source but are not yet available in the POSIX packages. `benchlm-cli sandbox-check` reports whether the sandbox starts, is verified, and blocks network and user files.
- **Dual Local APIs (`benchlm/server.py`):** Loopback **OpenAI** (`/v1/chat/completions` SSE + vision + tools) and **Anthropic** (`/v1/messages` SSE + `tool_use` + `count_tokens`) endpoints for **Claude Code, Continue, Cline, and Aider**, plus in-memory metadata-only API telemetry (`benchlm/telemetry.py`).

### 5. Security, Offline Physics, Hardware Planning & Benchmarks
- **Airlock Controls (`benchlm/airlock.py`):** Live top-bar privacy pill, socket-level **Offline Lock** blocking all non-`127.0.0.1` connections in Python, zero-packet offline detection, and RAM-only **Private Session** mode.
- **Verified Resumable Downloader (`benchlm/downloader.py`):** Multi-artifact queue (weights + vision `mmproj`), pause/resume/cancel/delete, disk preflight, HTTP 416 / corrupt-partial recovery, and pinned SHA-256 verification.
- **Authoritative Manifest & Tiered Planner (`benchlm/manifest.json`, `benchlm/planner.py`):** Nine catalog entries across seven curated models (`Qwen 2.5 Coder 7B`, `Qwen 2.5 VL 7B`, `Gemma 3 12B Vision`, `DeepSeek-R1 Distill 14B`, `Qwen 3 30B-A3B MoE`, `Qwen 2.5 Coder 32B`, `Llama 3.3 70B`) with Q3_K_M, Q4_K_M, and Q5_K_M offerings for Qwen 2.5 Coder 7B. Custom GGUF inspection, measured expert tensor sizes, and attention metadata inform GPU → RAM → SSD `--mmap` placement. The planner accounts for context, KV cache, vision projector memory, and configurable GPU headroom. MoE tensor offload uses `-ot`, and launch retries can adjust placement after an allocation failure.
- **Bring Your Own GGUF (`benchlm/gguf_check.py`, v0.8.3):** Open any `.gguf` from Models, the home screen, or `benchlm-cli inspect` (exit code 2 when the file can't run). Pre-launch checks cover completeness, split parts, architecture and tensor format, tokenizer and chat template, vision projector, and fit. Engine startup errors are translated into plain reasons.
- **Hardware Lookup (`benchlm/benchmark_lookup.py`, v0.8.3):** **Can My PC Run It? → Tested configurations** and `benchlm-cli lookup` filter every published and local `bench-hardware` run by GPU, VRAM, OS, model, context, and completed workload, with side-by-side comparison of two or three results. Also served at `/api/benchmarks`.
- **Hardware Detection (`benchlm/hardware.py`):** NVIDIA CUDA and Apple Metal detection. On Windows, AMD and Intel VRAM is read from the 64-bit `HardwareInformation.qwMemorySize` registry value (v0.8.3). On Linux, AMD and Intel GPUs are not yet detected and fall back to CPU.
- **Performance Profiles (`benchlm/runtime_profiles.py`):** Quality is the default FP16 cache baseline. Balanced and Max Speed are opt-in quantized-cache profiles. The desktop reports actual cache precision, context and placement. `eval_profiles.py` compares the presets on coding and tool checks and saves the results locally.
- **Calibration & Benchmarks:** Runtime-measured prefill and decode, first-token latency, cold and warm turns, and peak memory. The suite includes the vision schedule eval, three-task Night Signals coding benchmark, OpenAI and Anthropic tool checks, personal Q&A and coding cases with portable bundles, and redacted diagnostics.
- **Faster Placement Check (`benchlm/placement.py`, v0.8.4):** BenchLM is never slower than llama.cpp's own fit on the user's PC. The first start of a model that spills to RAM times both placements and keeps the faster. Results are saved and shown in the sidebar. `benchlm-cli placement` lists, checks, resets, or turns off the check.
- **Matched Hardware Benchmarks (`benchlm/hardware_bench.py`):** `bench-hardware` runs a controlled comparison against pinned llama.cpp native auto-fit on one CUDA GPU. Reports record model and executable SHA-256, placement policy, generation speed, verified prompt length, memory, coding completion, and tool checks. The report flags nominal VRAM overshoots and shows the placement and headroom settings used.

---

## Platform Preview Validation

| Environment | Result |
| --- | --- |
| GitHub-hosted macOS 15.8.2, arm64 | DMG mounted, app ad hoc signature verified, and the copied CLI installed the pinned runtime and generated `OK` in CPU mode. Native Mac desktop interaction and physical Metal inference remain pending. |
| GitHub-hosted Ubuntu 24.04 amd64 and minimal Ubuntu container | Debian package installed, engine and archive verified, and first CPU inference generated `OK`. The minimal image installed the CA certificates from the package dependencies and completed the download with TLS validation. |
| Ubuntu container on WSL2 | Confirmed the GTK desktop window and live CPU inference. A CUDA 12.8 engine run with RTX 5070 Ti passthrough generated a response. |
| Physical Windows 11, RTX 5070 Ti | With an installed engine, a deliberately invalid model produced a startup error. Retrying with valid Qwen 2.5 Coder 7B weights reached live inference. The v0.8.3 release script passed the packaged `sandbox-check`. The packaged installation-to-inference retest remains open. |

Both platform build jobs passed and the preview package SHA-256 checks matched. Remaining physical coverage includes Apple Silicon with Metal and native Ubuntu with CPU, NVIDIA CUDA, AMD Radeon Vulkan, and Intel Arc Vulkan. The physical 8 to 12 GiB benchmark work remains separate from the software-budget runs. [Build results](https://github.com/bryanbans/Vulcaris/actions/workflows/platform-packages.yml) · [Physical validation protocol](https://github.com/bryanbans/Vulcaris/blob/main/docs/PLATFORM-VALIDATION.md)

## Mac and Linux Product Test Plan

Use release-candidate packages from the same Git commit. Check SHA-256 before opening each package. Start with a fresh OS user or disposable test profile, with no BenchLM configuration, engine, or model downloaded. Keep a separate profile for testing upgrades. Use synthetic files and record the model digests and settings so another tester can repeat the run. [Build commands and prior results](https://github.com/bryanbans/Vulcaris/blob/main/docs/PLATFORM-VALIDATION.md)

### Test machines

| Environment | What it establishes |
| --- | --- |
| Physical Apple Silicon Mac, starting with the 16 GB M4 Mac mini on macOS 15 | Install the arm64 DMG, launch from Applications, and verify live Metal inference. A rented bare-metal Mac with remote desktop is suitable. Add an older or lower-memory Apple Silicon Mac before claiming support for that configuration. |
| Native Ubuntu 24.04 x86-64 on physical hardware | Test CPU-only operation and run separate GPU cases for NVIDIA CUDA, AMD Radeon Vulkan, and Intel Arc Vulkan. The RTX 5070 Ti workstation can cover native CUDA if booted into Ubuntu. Record the specific GPU and driver for each case. |
| GitHub-hosted macOS and Ubuntu, plus Docker or WSL2 | Repeat package, checksum, and first-inference smoke tests. Label these results by environment. They supplement the physical runs and any GPU-passthrough results should be reported as such. |

### Run the product checks on each target

1. **Install and open the desktop app.** On macOS, download the DMG in a browser, mount it, copy BenchLM to Applications, and launch it from Finder. Record any Gatekeeper message. For public release, repeat with the Developer ID–signed, notarized package on a clean Mac. On Ubuntu, install the `.deb` with `sudo apt install ./BenchLM-<version>-linux-amd64.deb`, confirm APT resolves dependencies, and launch BenchLM from the desktop menu. Record the desktop session type and smoke-test the bundled CLI on both platforms.
2. **Complete guided setup and verify first inference.** Let the wizard detect hardware, install the engine, and download a catalog text model. Use a model that fits the smallest target for the common smoke test, then a representative 7B model on suitable machines. Send a prompt and check for a live streamed response. Save engine logs showing the actual backend and offloaded layers. For the CPU case, confirm CPU is the expected backend. Check that desktop status agrees with the logs.
3. **Exercise everyday workflows.** Hold a multi-turn chat, stop a response and send another prompt, attach a sample PDF and open its cited page, analyze a sample image with a supported vision model, and interact with an HTML preview. Where supported, run an OpenAI or Anthropic tool-call round trip against the local API. Quit the desktop app, confirm the engine stops, and relaunch to check that saved chats, settings, and model downloads are still usable.
4. **Check offline behavior and recovery.** After setup, enable Offline Lock, run another prompt, and confirm an engine download is blocked. On a locally accessible machine, also disconnect the network and repeat inference. On a rented Mac, keep the network connection up for remote access and record the Offline Lock result separately. In a disposable profile, trigger a startup failure with an invalid test model. Verify the reason and logs are visible, the chat draft is retained, and a recovery option restores live inference with existing valid weights.
5. **Check upgrades and platform limits.** Install the candidate over the prior available package in the upgrade profile. Check that chats, Spaces, settings, and downloaded models survive the update. Verify that the isolated Python capability is clearly marked unavailable in the current POSIX previews. Before enabling it for a package, run its isolation self-check and verify file and network isolation. Confirm that keyboard navigation works through setup and recovery.

### Record results and decide release readiness

Record the Git commit, package SHA-256, OS build, CPU, RAM, GPU, driver, engine build, model SHA-256, context, and actual backend. Mark each check **Pass**, **Fail**, **Blocked**, or **Not applicable**, and attach sanitized logs and reproduction steps for failures. Keep one result per machine and package.

Publish support claims only for configurations whose required checks passed. A silent CPU fallback on a GPU target, failed clean launch, first-inference failure, lost data on upgrade, or failed isolation for a claimed sandbox capability blocks sign-off for that configuration. Keep targets with unrun checks marked as previews. Run throughput and long-context recall benchmarks after the product smoke tests, and report them with the exact tested settings.

## Roadmap Progress & Path to v1.0

| Phase | Scope | Status | Remaining for v1.0 |
| :--- | :--- | :--- | :--- |
| **Phase 1. Compatibility Contract** | Manifest, pinned comparison protocol, and physical test matrix | **Benchmark protocol and hardware lookup shipped (v0.8.0, v0.8.3). Platform smoke checks pass.** | Run physical install-to-inference checks and repeat matched benchmarks on 8 to 12 GiB NVIDIA devices. Validate native Linux CPU, CUDA and Vulkan, and Apple Silicon Metal. |
| **Phase 2. Recoverable Setup & Updates** | Automatic recommender, verified downloads, startup diagnostics, and recovery | **Wizard shipped. Engine verification and desktop recovery shipped in v0.8.2. GGUF pre-launch checks shipped in v0.8.3.** | Verify recovery on physical devices. Add signed installers and a staged in-app updater with health check and rollback. |
| **Phase 3. Hardware Tuning & Profiles** | Hardware Finder, calibration, MoE placement, performance profiles, and matched benchmarks | **Initial implementation shipped in v0.5.1 to v0.8.5.** | Expand physical-device coverage, detect AMD and Intel GPUs on Linux, correct speed estimates for large dense models spilling to RAM, investigate budget overshoot and long-context stalls, and repeat comparisons across models and backends. |
| **Phase 4. Repeatable Daily Workflows** | Coding client workflow, local document/media analysis, offline/privacy controls | **Complete (v0.5.0)** | Shipped Spaces, Reusable Assistants, Office files, Working Briefs, Local MCP connectors, Second Opinion, Airlock, Sandbox runner, and dual coding APIs. |
| **Phase 5. Graduate Stable v1.0** | Cross-platform packages, signed distribution, soak tests, accessibility, and reliability | **macOS arm64 and Ubuntu amd64 previews built and smoke-tested in CI. Packaged Windows sandbox verified at release.** | Complete physical first-inference and recovery checks, macOS notarization, the POSIX packaged sandbox, overnight soak and accessibility checks, CI reliability, and release sign-off. |

---

## Local intelligence roadmap

BenchLM will use measured performance on the owner’s computer to guide model choice. Later milestones are proposals, subject to testing and user feedback.

| Priority | Capability | What a user should be able to do | Acceptance check |
| --- | --- | --- | --- |
| 1 | Model routing · shipped in v0.11.0 | Choose Automatic, Fastest, Highest Quality, or Manual. Route local requests by task, available memory, and this computer’s benchmarks. | Show the reason, distinguish measurements from estimates, preserve manual choices, and never download or call a provider automatically. |
| 2 | Private memory · shipped in v0.12.0 | Approve, select and audit scoped notes. | Enforce isolation, expiration and Private Session exclusion. |
| 2a | Document query mode · shipped in v0.16.0 | Request answers strictly from cited evidence. | Test unsupported questions and verify citations. |
| 3 | Semantic retrieval and document sync · shipped in v0.13.0 | Combine local embeddings with BM25. Watch selected folders and inspect changes. | Benchmark paraphrases and exact identifiers. Preserve page citations and clear deleted content from both indexes. |
| 4 | Scheduled reports and workflow editor · shipped in v0.14.0 | Build a recurring report from changed files and review the run history. | Include a dry run, explicit permissions, resource limits, missed-run handling, and cancellation. |
| 5 | Custom skills, tool selection, and voice | Select relevant tools from an approved set and dictate or hear responses locally. | Measure context savings and routing errors. Require confirmation for side effects and keep microphone use visible. |

Before v1.0, prioritize reliability, offline behavior, accessibility, and packaging over adding more features. Revisit hosted widgets, branding, and multi-user administration only if shared deployments become a product goal.

## Roadmap Candidates

Record a candidate's suggested phase, validation criteria, and decision. Use **Proposed**, **Validating**, **Planned**, **Deferred**, or **Closed** to track its disposition. For a planned or closed candidate, add the decision date and link to the relevant roadmap item, issue, or test results when available.

| Candidate | Roadmap phase | Evidence for a decision | Decision |
| :--- | :--- | :--- | :--- |
| **Hardware-aware placement for local MoE** | Phases 1 and 3 | GGUF-aware expert sizing and automatic full-GPU or hybrid placement shipped. v0.8.0 documents nominal-budget overshoots and a headroom-adjusted 30B comparison. Extend validation to physical NVIDIA devices, AMD/Intel Vulkan, and Apple Silicon. | **Closed for implementation (December 7, 2026)**. [v0.5.1](https://github.com/bryanbans/Vulcaris/releases/tag/v0.5.1), [v0.6.0](https://github.com/bryanbans/Vulcaris/releases/tag/v0.6.0), [benchmarks](https://github.com/bryanbans/Vulcaris/blob/v0.8.0/docs/benchmarks/8-12-gib.md). |
| **Hardware recommendations and standard GGUF support** | Phases 2 and 3 | The wizard applies a model, quantization, context, and placement recommendation and can reuse installed weights. v0.8.3 adds opening any GGUF from disk with pre-launch compatibility and fit checks. Broader architecture validation and 64K to 128K measurements remain open. | **Closed for the wizard (December 7, 2026) and GGUF import (December 8, 2026)**. [v0.6.0](https://github.com/bryanbans/Vulcaris/releases/tag/v0.6.0), [v0.8.3](https://github.com/bryanbans/Vulcaris/releases/tag/v0.8.3). |
| **Quality and speed profiles with visible settings** | Phases 2 and 3, with Phase 5 accessibility validation | Quality defaults to FP16 KV. Balanced and Max Speed are opt-in and display their effective settings. BenchLM records coding outcomes and tool-call checks next to speed and memory. Expand coverage across models and complete the accessibility audit. | **Closed for the three profiles (December 7, 2026)**. [v0.7.0](https://github.com/bryanbans/Vulcaris/releases/tag/v0.7.0), [profile evidence](https://github.com/bryanbans/Vulcaris/blob/v0.7.0/docs/GUIDE.md#example-results). |
| **Searchable performance and quality results** | Phases 1, 3, and 5 | v0.8.3 ships a filterable hardware lookup over every published and local `bench-hardware` run, with settings shown and side-by-side comparison. More physical runs are needed to grow the collection. | **Closed for the lookup (December 8, 2026); data collection continues**. [v0.8.3](https://github.com/bryanbans/Vulcaris/releases/tag/v0.8.3), [v0.8.0 results](https://github.com/bryanbans/Vulcaris/blob/v0.8.0/docs/benchmarks/8-12-gib.md). |
| **Predictable cross-platform setup** | Phases 1, 2 and 5 | macOS and Ubuntu packages, verified engine install, and desktop startup recovery are on main. Windows recovery shipped in v0.8.2. Hosted and container first-inference checks passed. | **Validating (December 8, 2026).** [Platform preview and physical matrix](https://github.com/bryanbans/Vulcaris/blob/main/docs/PLATFORM-VALIDATION.md) |
| **Opt-in inference across local machines** | Pre-v1 prototype (current priority 3) | The pinned engine (b13041) already supports this: `llama-server --rpc host:port` and `ggml-rpc-server.exe` (default `127.0.0.1:50052`, `-c` caches weights on the remote) are installed on the Windows workstation. Measure whether a two-PC split runs models neither PC can run alone at usable speed. `ggml-rpc-server` has no authentication or encryption, and Offline Lock does not cover engine processes, so the prototype stays opt-in and LAN-bound. Preserve loopback defaults and authentication for non-loopback binds. | **Validating (December 8, 2026)**. Second PC hardware and network link still to be recorded. |
| **Never slower than native llama.cpp** | Phase 3 (current priority 1) | BenchLM-verified gap: BenchLM placement decoded slower than native auto-fit in every published pair (40.0 vs 44.0, 53.5 vs 60.0, 42.8 vs 46.5 tok/s). The placement check now times both on first start and keeps the faster. On the RTX 5070 Ti, Qwen 3 30B-A3B at 16K ran 71.8 tok/s with BenchLM placement and 85.9 tok/s with llama.cpp fit, which was kept. | **Closed (December 8, 2026)**. [v0.8.4](https://github.com/bryanbans/Vulcaris/releases/tag/v0.8.4) |
| **Faster prompt processing on hybrid placements** | Phase 3 (current priority 2) | Measured on RTX 5070 Ti + Ryzen 7 7800X3D with ~8K-token prompts: `-b 2048 -ub 2048` doubled Qwen 3 30B-A3B MoE prefill (1,577.3 to 3,241.4 tok/s, +215 MiB VRAM) and raised Qwen 2.5 Coder 7B dense spill prefill by 70% (2,845.3 to 4,845.6 tok/s, +489 MiB VRAM) with decode unchanged. `-tb 16` and `--n-cpu-moe` did not measure faster. Shipped physical-core detection, hybrid-only `-b 2048 -ub 2048` with compute-buffer VRAM accounting, and `prefill_tok_per_sec` in `bench-hardware` and the lookup. | **Closed (December 8, 2026)**. [v0.8.5](https://github.com/bryanbans/Vulcaris/releases/tag/v0.8.5) |
| **Quality-neutral acceleration** | Phase 3 | Speculative decoding with a small draft model (`-md`) speeds dense models without changing the output distribution. Ship any speed feature only with unchanged coding and tool-check results recorded beside its speed. | Proposed |
| **Low-end hardware evidence and community submissions** | Phases 1 and 5 | Lookup data comes from one RTX 5070 Ti with software budgets. Collect physical runs on 8 GB RTX 3060/4060, RX 6600, Apple Silicon, and CPU-only DDR4. Add a redacted `bench-hardware` export and a GitHub issue template so the lookup can ingest community results. | Proposed |
| **Long-context guidance (32K to 128K)** | Phases 1 and 3 | The longest verified prompt is 12K. Extend recall probes to 32K, 64K, and 128K and show the longest verified context per configuration in the lookup and planner. | Proposed |
| **Current MoE model catalog** | Phase 3 | The catalog has one MoE model. The engine recognizes `qwen3next`, `gpt-oss`, and `glm4moe` through GGUF import only. Add pinned-digest entries such as Qwen 3 Coder 30B-A3B, Qwen3-Next 80B-A3B, gpt-oss 20B and 120B, and GLM-4.5-Air after each runs on b13041. Check GGUF availability and engine support for Qwen 3.8 Flash Next and 35B-A3B. | Proposed |
| **Parallel requests for agent workflows** | Phase 3 (v1.0 pre-work for v1.x) | The server runs one slot (`-np 1`), so parallel agent requests queue. Allow two slots when VRAM permits; directly prepares the engine for v1.1 side-by-side execution and v1.2 Swarm. | Planned (December 9, 2026) |
| **Model flexibility & side-by-side execution** | Post-v1.0 · Wave A (v1.1) | Extend local-only inference to opt-in cloud/remote providers and generalize *Second Opinion* into a parallel multi-model / multi-agent harness while keeping Offline Lock as a hard boundary. Unlocks heterogeneous models and unified usage telemetry for later waves. | Proposed (December 9, 2026) |
| **Automatic git worktree management** | Post-v1.0 · Wave A (v1.1) | Automatically provision and bind isolated `git worktree` checkouts per coding chat or worker thread via stdlib `subprocess` + system `git`, with pre-merge conflict detection and safe cleanup. Foundation for conflict-free PM Bot and Swarm workers. | Proposed (December 9, 2026) |
| **Seamless background browser capability** | Post-v1.0 · Wave A (v1.1) | Headless/background Chromium control via CDP using the system browser (no bundled 300+ MB runtime) with isolated profiles, localhost verification under Offline Lock, and human-in-the-loop gates. Tool primitive for chats, PM Bots, and Swarm verifiers. | Proposed (December 9, 2026) |
| **Built-in Project Manager (PM) bots** | Post-v1.0 · Wave B (v1.2) | Assign one project-scoped PM bot per repo/Space to track threads, check CI/PR status, dispatch isolated workers, and gate merges. Builds on Wave A (multi-model + worktrees + background browser) and creates the single control plane for Mobile and Voice. | Proposed (December 9, 2026) |
| **Swarm (coordinator-driven parallel agents)** | Post-v1.0 · Wave B (v1.2) | Coordinator AI decomposes tasks into parallel worker slices across isolated git worktrees with a shared local message board, heterogeneous local/cloud models, concurrency/cost caps, and automated verification. Builds on Wave A + PM Bot patterns. | Proposed (December 9, 2026) |
| **Dedicated mobile app & multi-device sync** | Post-v1.0 · Wave C (v1.3) | QR-code pairing across multiple PCs, remote thread/PM-bot messaging, and unified local + cloud subscription usage tracking. Stage 1 via authenticated mobile PWA + LAN/Tailscale; Stage 2 via native iOS/Android app. Builds on PM Bots + usage telemetry. | Proposed (December 9, 2026) |
| **Voice mode (control & communication)** | Post-v1.0 · Wave C (v1.3) | Local-first STT (`whisper.cpp` sidecar) and TTS (Piper/Kokoro/OS fallback) plus opt-in cloud voice APIs for push-to-talk, conversational barge-in, live transcripts, and voice control of BenchLM, PM bots, and mobile sessions. | Proposed (December 9, 2026) |

---

## Current Development Priorities (v0.16.0 → v1.0)

**Active development (December 13, 2026)**

BenchLM’s core mission is to benchmark local models and optimize them for everyday PCs, including CPU-only laptops, integrated graphics and entry-level 4–8 GB gaming GPUs. Workspace, agent and multi-model features can advance alongside this work. The v1.x waves describe release targets. Development can begin now.

1. **Ship each iteration to GitHub.** Start from GitHub `main`, verify the changes, commit and push to `main` at the end of each iteration. Check the impact of significant features on low-end hardware and document any remaining validation gaps.
2. **Min-spec catalog added (December 13).** Qwen 2.5 Coder 1.5B and 3B support coding and chat. Qwen 2.5 VL 3B adds vision. The catalog pins SHA-256 digests for the weights and vision projector. Physical performance validation belongs to priority 5.
3. **Budget-PC planner implemented (December 13).** Physical AMD, Intel and low-end GPU coverage remains open under priority 5.
   - Vulkan plans allow flash attention and `q8_0`/`q4_0` for matching 64- or 128-wide key/value heads with GPU offload. Presets retry failed quantized startup with FP16 and automatic attention. Linux probes `vulkaninfo` for AMD/Intel devices and local heaps, then DRM sysfs if needed. Shared heaps draw from system RAM. Unknown heap sizes receive no GPU budget.
   - Dense hybrid decode estimates use serial CPU and GPU weight reads. The assumed effective bandwidth ranges (12-40 GiB/s host, 80-240 GiB/s discrete GPU) are heuristics awaiting physical calibration.
   - Native MoE placement finds the longest contiguous run of routed experts that fits. For measured CUDA GGUFs it accounts for host input embeddings and overlapping compute allowances. A single CUDA card with measured sizes and no requested reserve keeps a 512 MiB free-memory margin plus the existing total-memory cap.
   - **Local comparison:** Windows, RTX 5070 Ti, Ryzen 7 7800X3D, llama-server b13171, Qwen3-30B-A3B Q4_K_M, 16,384 context, FP16 KV, 8 threads, batch/ubatch 2048. Using `placement.measure_upstream` after warm-up (median of five 128-token turns per arm), the original plan decoded 72.7 tok/s against 79.6 with fit. The revised plan kept 33 of 48 expert blocks on GPU and decoded **81.6 tok/s** with `--fit off` against **79.9 tok/s** with `--fit on` (1024 MiB target). Prefill was 1384 vs 1302 tok/s. This closes the previously reported gap on this run only. Free VRAM and timings vary.
4. **Optimize My PC, first version implemented.** Basic and Power Studio now offer a guided local comparison. Recommend installed models by task, then compare memory-safe combinations of model quantization, context, CPU threads, cache and offload. Show startup, first token, decode, peak memory and task checks. Save measured Fastest, Balanced and Best Quality choices locally, with explicit launch and a way back to manual settings. Never substitute demo output for measurements.
   - The first version tests chat and coding on up to two installed models. It compares feasible 2K, 4K and 8K configurations and reports median timings from three replies after two correctness checks. It saves one comparison per workload. Choosing a preset applies it for the session. GPU placement adapts to current free memory.
   - Follow with document and vision workloads, repeated stability trials and broader task suites. Distinguish a short correctness probe from a general quality evaluation.
   - **Measured recommendations implemented.** Studio setup and CLI `recommend` prefer a matching local chat or coding winner for the selected performance profile. Both short checks must pass. Recheck the file identities, hardware, memory reserve, cache and actual placement before quoting a speed. An explicit cache override or a mismatch restores the estimated recommendation. Studio rechecks before launch.
   - **Sustained performance tests implemented.** Studio and CLI can run continuous one- or five-minute decode tests. Compare first-token delay, generation speed and system memory in three time windows. Both accuracy checks run before and after the workload. History and preset retests compare matching durations. Community submissions remain on the quick protocol.
   - Next, validate the thresholds on physical low-end PCs and broaden task quality checks before using tuning results for automatic request routing.
5. **Collect real physical low-end hardware benchmarks and enable community submissions.** Expand beyond the single RTX 5070 Ti software-budget runs with physical measurements on CPU-only 8–16 GB DDR4/DDR5, 4–8 GB NVIDIA/AMD gaming GPUs (e.g., RTX 3050/3060/4060, RX 6600), and Intel/AMD iGPUs. The redacted `bench-hardware MODEL_ID --export FILE` workflow and GitHub issue form are available. Version 1 records two chat checks and nine short timed replies on the local runtime.
   - **Benchmark My PC in Studio implemented.** Basic and Power users can run the same local test, monitor progress, cancel, compare fixed baselines and review a redacted JSON report before saving or manually sharing it.
   - **Preset retesting implemented.** Benchmark My PC carries the selected model into Optimize My PC. A saved chat or coding winner can rerun the chosen chat workload against a matching session baseline. Compare speed, latency, startup, system memory peaks and checks, then export the pair locally. Community submissions continue to use standalone baselines.
   - **Local performance diagnostics implemented.** Studio explains memory pressure, CPU and hybrid placement, shared graphics, slow replies, performance changes and missed checks. Users can review setup, compare settings or browse smaller chat models. The guidance thresholds are provisional. Validate them on physical budget PCs before using them for automatic decisions.
   - **Local benchmark history implemented.** Compare the latest 100 Studio runs across sessions, review trends and possible regressions for matching configurations, and start previously successful settings after revalidation. Private Session skips this archive. Use the same hardware and comparable load to investigate changes after updates.
   - Next, review physical submissions and add a separate native chat view to Hardware Lookup. Keep these measurements out of matched coding comparisons. Validate longer runs on low-end hardware before drawing sustained-load conclusions.
   - Gate releases on regressions in startup time, first token, sustained decode, peak memory, failures and task correctness. Establish physical baselines before setting thresholds. Measure the whole app during retrieval, OCR and indexing. Load expensive services on demand and leave room for everyday applications.
6. **Lead onboarding and the README with tuning (implemented in source).** The replayable [Setup wizard](guide/start.md#setup-wizard) checks hardware, previews engine and model downloads, starts a model, offers a local test prompt and hands off to chat or Optimize My PC. Models links installed chat and coding models directly to tuning. Keep the wizard available in both Basic and Power. Validate packaged first-run and repeat setup on the physical hardware matrix in priority 5. Show what they can do next with offline documents, coding clients and workflows. Review the low-end resource impact of every significant feature before expanding the workspace.

### Remaining v1.0 Stabilization & Distribution Gates

*(Carried forward from December 9, 2026; priorities 1–2 from December 8—faster placement check and hybrid prefill speedup—shipped in [v0.8.4](https://github.com/bryanbans/Vulcaris/releases/tag/v0.8.4) and [v0.8.5](https://github.com/bryanbans/Vulcaris/releases/tag/v0.8.5), followed by Codex CLI, scanned-PDF OCR, desktop guides, terminal workspace, Projects, routing, memory, knowledge base, workflows, and evidence modes through [v0.16.0](https://github.com/bryanbans/Vulcaris/releases/tag/v0.16.0))*:

7. **Monitor CI and source-mode sandbox tests.** The last two v0.8.9 packaging runs passed. Reproduce historical failures before changing isolation. Previous plan follows. Fix the **Cross-platform packages** Ubuntu job timeout (slow apt installs) and make source-mode sandbox tests pass when Python lives under the user profile (for example, by copying the minimal runtime into `%TEMP%` the way the frozen build does). Doing this first keeps every subsequent PR and release fast and trustworthy.
8. **Finish cross-platform packages and physical validation.** Complete macOS Developer ID signing/notarization, the POSIX packaged sandbox worker, and physical install-to-inference + recovery checks across Apple Silicon Metal, native Ubuntu (CPU/CUDA/Vulkan), and 8–12 GiB NVIDIA GPUs. See [docs/PLATFORM-VALIDATION.md](https://github.com/bryanbans/Vulcaris/blob/main/docs/PLATFORM-VALIDATION.md).
9. **Parallel local inference slots (`-np 2` when VRAM permits).** The server currently runs one slot (`-np 1`), queuing concurrent agent requests. Enabling two slots when VRAM headroom permits immediately unblocks parallel coding-client traffic and prepares the engine for v1.1 side-by-side execution and v1.2 Swarm.
10. **Two-machine inference prototype (`llama-server --rpc`).** Measure whether splitting a model across two PCs unlocks models neither can run alone at usable speed (and inform v1.3 multi-PC fleet routing):
    - Record both machines (GPU, VRAM, RAM, OS) and the link speed and round-trip time.
    - A stdlib-only probe launches `llama-server --rpc` with a tensor split and reuses the existing timed-turn measurement for prefill, decode, first-token latency, VRAM, and load time.
    - Matrix: Qwen 2.5 Coder 32B Q4_K_M and Llama 3.3 70B Q4_K_M, with Qwen 3 30B-A3B as a control, each against the best single-machine placement.
    - Proposed pass rule: at least 8 tok/s decode and at least 1.5x the best single-machine result, with the 4K and 12K prompt recall checks passing.
    - Keep it CLI-only and opt-in, bind the RPC server to a specific LAN address, and publish raw JSON before any product decision.
11. **v1.0 Release Gates & Distribution Hardening.** Ship signed Windows installer and staged in-app updater (with health check and rollback), run overnight soak tests (multi-turn chat, SSE cancellation under VRAM pressure, concurrent external coding client load), complete a full keyboard and screen-reader accessibility pass, expand Anthropic round-trip coverage, and upload `docs/images/social-preview.png` to GitHub Settings → Social preview.

### Follow-ups (opportunistic alongside v1.0 or early v1.x)

Details and evidence are in **Roadmap Candidates**.

- **Current MoE catalog** with pinned digests, verified on b13041.
- **Long-context verification** at 32K, 64K, and 128K, surfaced in the lookup and planner.
- **Physical low-end evidence and community submissions:** 8 GB RTX 3060/4060, RX 6600, Apple Silicon, and CPU-only DDR4 runs, plus a redacted `bench-hardware` export and issue template.
- **Quality-neutral acceleration:** speculative decoding with a small draft model, shipped only with unchanged coding and tool results.
- **Scanned-PDF OCR coverage:** extend v0.8.7 verification to low-resolution scans, rotated pages, handwriting, and additional vision models.
- **Encrypted Portable Space Backups & MCP refresh:** optional password-encrypted single-file Space export/import and automatic incremental refresh for linked MCP resources. Direct folder sync shipped in v0.13.0.
- **Housekeeping:** add `text eol=lf` rules for source files in `.gitattributes`, and retire the antigravity backup clone once no tool references it.

---

## Post-v1.0 Vision: Multi-Model Harness, Agents, Voice & Mobile (v1.x)

These seven planned capabilities expand BenchLM from a single-machine local AI studio into a full local-first multi-model, voice-enabled, and multi-agent engineering harness while preserving its core security invariants (loopback default, Offline Lock, minimal audited dependencies, and zero mandatory vendor cloud).

They are ordered into three build-forward waves so each capability delivers standalone value while laying the exact foundation needed by the next wave:

| Wave | Target | Features | Why this order |
| :--- | :--- | :--- | :--- |
| **Wave A. Core Harness Primitives** | v1.1 | 1. Model Flexibility & Side-by-Side Execution<br>2. Automatic Git Worktree Management<br>3. Seamless Background Browser | Builds the three foundational building blocks—unified local/cloud models, isolated git checkouts, and headless UI verification—that every higher-level agent workflow depends on. |
| **Wave B. Autonomous Orchestration** | v1.2 | 4. Built-In Project Manager (PM) Bots<br>5. Swarm (Coordinator-Driven Parallel Agents) | Composes Wave A's primitives into project-level control planes and parallel multi-agent execution without branch collisions or single-model limits. |
| **Wave C. Anywhere Access & Voice** | v1.3 | 6. Dedicated Mobile App & Multi-Device Sync<br>7. Voice Mode (Control & Communication) | Exposes the completed harness (multi-model, PM bots, Swarms, unified usage telemetry) across phones, multi-PC fleets, and hands-free voice control. |

---

### Wave A — Core Harness Primitives (v1.1)

#### 1. Model Flexibility and Side-by-Side Execution

**Goal:** Let users run *any* model—local GGUF (`llama-server`), other local OpenAI/Anthropic-compatible runtimes, or opt-in cloud providers (OpenAI, Anthropic, Google Gemini, OpenRouter, custom endpoints)—and execute multiple models or coding agents side by side within the same BenchLM harness.

- **Unified Provider & Model Registry:**
  - Extend the model catalog and selector so local GGUF models sit alongside user-configured remote/cloud endpoints behind BenchLM's existing OpenAI and Anthropic adapters.
  - Store cloud API credentials locally (OS keyring or encrypted local secret store) and never log them in diagnostics or activity records.
- **Side-by-Side Multi-Model & Multi-Agent Harness:**
  - Generalize the existing 1-click **Second Opinion** into a first-class multi-pane execution view in both the Desktop UI and `benchlm terminal`.
  - Dispatch a single prompt, Space document query, or coding task simultaneously to 2–4 targets (e.g., local Qwen 3 30B vs. Claude vs. GPT/Codex, or distinct agent/system-prompt profiles).
  - Stream outputs, unified code diffs, tool-call traces, token counts, latency, and estimated API cost side by side, with 1-click promotion of the winning answer or patch into the main thread or Working Brief.
- **Hybrid & Multi-Slot Routing:**
  - Pair with the `-np` parallel-slots work for concurrent local inference, and support user-defined routing rules (for example, local model for private drafts and quick sub-tasks, cloud model for heavy synthesis on approved prompts).
- **Security, Privacy & Dependency Constraints:**
  - **Strict Opt-In & Airlock Enforcement:** Cloud providers are disabled by default. When **Offline Lock** is active, all non-loopback provider targets are hard-blocked and clearly marked offline while local panes continue uninterrupted.
  - **Pre-Flight PII Protection:** Offer optional automatic local scrubbing via `benchlm/redactor.py` (or a diff preview) before any prompt or Space excerpt leaves the machine.
  - **Zero-Bloat Transport:** Implement provider HTTP/SSE clients using Python stdlib (`http.client`/`urllib`) to preserve the audited Windows package dependency list.
- **Validation Criteria:** A side-by-side run combining at least one local model and one cloud model streams accurately with per-pane telemetry; toggling Offline Lock blocks outbound cloud requests while local execution succeeds; local-only startup and packaged dependency audits remain unchanged.

#### 2. Automatic Git Worktree Management

**Goal:** Automatically isolate every new coding chat, feature thread, or agent worker in its own `git worktree` and branch so parallel work never collides in the main working directory and merges cleanly without conflicts.

- **Zero-Friction Provisioning:**
  - When starting a coding thread or spawning a worker against a git repository, BenchLM automatically runs `git worktree add` to create an isolated checkout under a managed path (e.g., `~/.benchlm/worktrees/<repo>/<thread-slug>` or a configurable repo-sibling folder) on a dedicated branch (`benchlm/<slug>`), leaving the user's primary checkout clean.
- **Thread & Client Binding:**
  - Bind the worktree path as the working directory for that thread's tools, sandboxed runs, and connected external coding clients (Codex CLI, Claude Code, Aider).
  - Display branch name, ahead/behind counts, and dirty file counts inline in the thread header and `benchlm terminal`.
- **Proactive Conflict Detection & Clean Merge Flow:**
  - Track modified file sets across active worktrees for the same repo and warn early when two threads touch overlapping files.
  - Before merging back to `main` (or opening a PR), run a non-destructive merge check (`git merge-tree` / dry-run rebase), present a clear diff/conflict summary, and offer 1-click squash-merge, standard merge, or PR creation.
- **Safe Cleanup & Windows Compatibility:**
  - Provide a Worktrees management view to open a worktree in an editor/terminal, inspect diffs, or prune merged/abandoned checkouts.
  - Never delete a worktree with uncommitted changes without explicit user confirmation; gracefully handle Windows long paths and locked file handles before `git worktree remove`.
- **Implementation Approach:**
  - Drive the user's installed `git` CLI directly via Python stdlib `subprocess`—no third-party git libraries required.
- **Validation Criteria:** Two concurrent coding threads editing the same repository never interfere with each other's working trees; overlapping edits to the same file trigger a pre-merge conflict warning; pruning a clean merged worktree leaves no orphaned git metadata; dirty worktrees are protected from accidental deletion.

#### 3. Seamless Background Browser Capability

**Goal:** Give BenchLM chats, coding agents, and PM bots an isolated, background browser engine that can inspect local dev servers (`localhost`), read JS-rendered docs or dashboards, capture screenshots, and complete web workflows without stealing focus from the user's main browser or violating Offline Lock.

- **Headless Background Execution with Optional Live Peek:**
  - Run browser tabs silently in the background while surfacing an optional live preview / screenshot timeline in the Desktop UI (and status/screenshot links in `benchlm terminal`) so users can observe or take over a session at any time.
- **DOM, Console, Network & Visual Inspection:**
  - Provide structured DOM inspection, click/type/scroll/select actions, console and network error capture, scoped file uploads/downloads, and screenshot capture that pairs directly with BenchLM's local vision models (or opt-in cloud vision models) for visual UI verification.
- **Localhost-First & External Research Modes:**
  - Inspect and verify locally hosted apps (`127.0.0.1` / `localhost`) even when **Offline Lock** is active.
  - When Offline Lock is off, allow controlled external web browsing subject to per-Space domain allowlists and action policies.
- **Isolated Profiles & Human-in-the-Loop Takeover:**
  - Launch each Space or project with a dedicated, isolated browser profile—never reading the user's personal Chrome/Edge cookies, history, or saved passwords by default.
  - Automatically pause and hand control to the user for authentication/2FA, payment flows, or anti-bot/CAPTCHA checks (never attempting to bypass bot checks).
- **Implementation Approach (Buy vs. Build & Dependency Discipline):**
  - Drive the system's existing Edge/Chrome/Chromium binary over loopback **Chrome DevTools Protocol (CDP)** (or an optional external CDP/Playwright sidecar) rather than bundling a 300+ MB browser runtime into `BenchLM.exe`, preserving the audited Windows release footprint.
- **Security & Privacy Invariants:**
  - Under **Offline Lock**, background browser navigation is strictly restricted to loopback (`127.0.0.1` / `localhost`); all external origins are blocked.
  - Downloads are confined to a per-session staging folder; destructive or external form submissions require explicit confirmation unless pre-approved for that Space.
- **Validation Criteria:** An agent opens a local web app in the background, reads console errors, and captures a screenshot while Offline Lock is enabled; external URLs fail closed under Offline Lock; auth/payment pages pause cleanly for user takeover; core Windows executable size and audited package list remain unchanged.

---

### Wave B — Autonomous Orchestration (v1.2)

#### 4. Built-In Project Manager (PM) Bots

**Goal:** Provide an optional, project-scoped **Project Manager Bot** (similar in spirit to Hermes Agents or GrokBots) per repository or Private Space so users have one conversational control plane to track active threads, check status, merge pull requests, and spin up new work without jumping between dozens of individual chats.

- **Project-Scoped Control Plane:**
  - Bind one persistent PM bot to a project root (git repository and/or Private Space), maintaining a live registry of active threads, assigned branches/worktrees, open PRs, and Working Briefs.
- **Thread Monitoring & Status Aggregation:**
  - Continuously track worker states (`running`, `idle`, `blocked on approval`, `tests failing`, `ready to merge`) and surface a single-pane summary in Desktop, `benchlm terminal`, or chat commands (e.g., *"status"*, *"what is blocked?"*, *"summarize today's changes"*).
- **Task Dispatch & Worker Lifecycle:**
  - Spin up new coding threads or sub-agents directly from the PM bot with scoped briefs, model selection (local or cloud via Feature 1), automatic worktree assignment (Feature 2), and optional background-browser verification (Feature 3).
  - Detect stalled workers, surface failing test output, and coordinate handoffs between sequential tasks.
- **PR, CI & Merge Orchestration:**
  - Inspect branch diffs, trigger local verification/test commands, query GitHub PR and CI check status (via `gh` CLI or GitHub API), and prepare or merge ready PRs.
- **Model-Agnostic Execution:**
  - Run the PM bot on a local model for private/offline repositories or an opt-in cloud model when coordinating large multi-thread workflows.
- **Safety, Approval Gates & Auditability:**
  - **Human-in-the-Loop Defaults:** Read-only inspection, summaries, and draft reviews run automatically; state-changing or external actions (`git push`, PR merge, branch deletion, spawning paid cloud workers) require explicit user approval unless the user enables a scoped per-project rule (e.g., auto-merge only after CI and local tests pass).
  - **Activity Ledger:** Log every PM bot action, spawned worker, and git/PR operation in `benchlm/telemetry.py`.
- **Validation Criteria:** A PM bot accurately tracks at least three concurrent worker threads on a test repository, dispatches a new worker into an isolated worktree, surfaces a failing test, and executes an approval-gated merge with state surviving an app restart.

#### 5. Swarm (Coordinator-Driven Parallel Multi-Agent Execution)

**Goal:** Provide a native **Swarm** mode where a **Coordinator AI** breaks a complex task into scoped, independent pieces and assigns them to multiple **Worker AI agents** running in parallel—combining BenchLM's model flexibility, automatic git worktrees, background browser, and sandboxed verification into a unified multi-agent workflow.

- **Coordinator Decomposition & Shared Task Board:**
  - The Coordinator analyzes the user's objective, splits it into parallelizable work slices plus integration/verification steps, and posts explicit worker briefs to a shared local message board visible in Desktop UI, `benchlm terminal`, and mobile.
- **Heterogeneous Parallel Workers:**
  - Launch multiple workers concurrently, each with an assigned role (e.g., researcher, implementer, verifier, reviewer), model (local GGUF via multi-slot `-np` / multi-PC RPC or opt-in cloud models via Feature 1), and scoped tool permissions (read-only vs. write/sandbox/browser).
- **Automatic Worktree Isolation for Authors:**
  - Every worker that edits files automatically receives its own isolated `git worktree` and branch (Feature 2), eliminating merge-in-place conflicts while read-only researchers and verifiers share the base workspace.
- **Coordination, Stall Detection & Verified Integration:**
  - Workers report progress, blockers, and artifacts to the shared board; lightweight stall detection flags stuck or looping workers for Coordinator intervention or user input.
  - When parallel slices complete, the Coordinator (or a dedicated Verifier worker) integrates the branches, runs automated tests, sandbox checks, and optional background-browser checks (Feature 3), and presents a consolidated diff and summary for user review.
- **Resource, Concurrency & Cost Guardrails:**
  - Enforce configurable caps on maximum concurrent workers, local VRAM/slot usage, per-swarm token/cost budgets, and per-worker timeouts so parallel execution never exhausts GPU memory or API spend unexpectedly.
- **Security, Privacy & Implementation Constraints:**
  - **Local-First & Stdlib Orchestration:** Implement the coordinator loop, message board, and worker state machine using Python stdlib + local storage (`~/.benchlm/swarms/`), avoiding heavy external orchestration frameworks.
  - **Airlock & Sandbox Preservation:** Untrusted code runs strictly inside `benchlm/sandbox.py`; external git pushes, PR merges, and paid cloud bursts honor user approval gates; 100% local swarms continue working under **Offline Lock** while cloud workers are blocked.
- **Validation Criteria:** A Coordinator decomposes a multi-file coding task into at least three parallel worker slices in isolated git worktrees, integrates their outputs cleanly, runs automated verification, enforces configured concurrency and token/cost limits, and cleanly stops all workers and removes temporary worktrees on completion or cancellation.

---

### Wave C — Anywhere Access & Natural Interface (v1.3)

#### 6. Dedicated Mobile App and Multi-Device Sync

**Goal:** Let users monitor threads and Swarms, message Project Manager bots, track subscription and API usage across plans, and connect multiple computers (e.g., desktop GPU workstation, laptop, home server) via QR code or a dedicated mobile companion view.

- **QR-Code Pairing & Multi-Computer Fleet:**
  - Generate a short-lived pairing QR code in BenchLM Desktop and `benchlm terminal` to connect a phone or secondary computer.
  - Switch between paired machines from one view, inspect each host's hardware state (GPU, VRAM, loaded model, active threads), and dispatch new tasks to a chosen machine (e.g., send a heavy local-model task to the desktop RTX workstation from a laptop or phone).
- **Mobile Thread Monitoring & PM Bot Control:**
  - View live streamed progress of active threads and Swarms, receive notifications when tasks finish or block on approval, chat directly with Project Manager bots (Feature 4), and approve/reject gated actions (merges, tool calls, worker launches) remotely.
- **Unified Usage & Subscription Tracking:**
  - Combine BenchLM's local telemetry (tokens, throughput, active hours) with usage and plan-quota tracking across connected cloud providers and coding subscriptions (Feature 1—e.g., OpenAI/Codex, Anthropic/Claude, Gemini) in a single dashboard with configurable spend/quota alerts.
- **Phased Rollout (Buy vs. Build):**
  - **Stage 1 — Authenticated Mobile Web App (PWA) + LAN / Tailscale:** Serve a responsive, mobile-first web view directly from `benchlm/server.py` secured by BenchLM's per-device auth, paired via QR code over local LAN or an existing private overlay network (such as Tailscale's free personal tier). Avoids building and operating custom NAT-traversal or cloud relay servers early while delivering core mobile monitoring, PM bot chat, and multi-PC switching quickly.
  - **Stage 2 — Dedicated Native Mobile App + Optional E2E Relay:** Ship a dedicated iOS/Android companion app for native push notifications, biometric unlock, background status refresh, and multi-host fleet management, with an optional end-to-end encrypted relay only for users who prefer not to use LAN/VPN/Tailscale.
- **Security & Privacy Invariants:**
  - Strictly opt-in; BenchLM's default server bind remains loopback (`127.0.0.1:4141`).
  - QR pairing tokens are single-use and short-lived; paired devices receive revocable scoped credentials; all remote connections require TLS or encrypted tunnel transport (e.g., WireGuard/Tailscale).
  - Enabling **Offline Lock** immediately disables remote listeners and outbound usage polling.
- **Validation Criteria:** Scanning a pairing QR code on LAN or Tailscale authenticates and renders live thread status within 5 seconds; revoking a paired device immediately returns HTTP 401; Offline Lock severs remote access; usage dashboard accurately reconciles local telemetry alongside at least one configured cloud plan.

#### 7. Voice Mode (Control and Communication via Voice)

**Goal:** Enable hands-free, low-latency voice conversation and command control across BenchLM Desktop, `benchlm terminal`, and the mobile companion view—so users can talk to local or cloud models, dictate prompts, direct Project Manager bots, and listen to spoken summaries without touching the keyboard.

- **Local-First STT & TTS (with Opt-In Cloud Voice):**
  - Support on-device speech-to-text via a pinned, SHA-256-verified `whisper.cpp` sidecar under `~/.benchlm/bin` (mirroring how `llama-server` is installed and verified) and fast local neural text-to-speech (e.g., Piper, Kokoro, or OS native speech fallback) so voice mode runs 100% offline with zero audio leaving the PC.
  - Allow opt-in cloud realtime/voice endpoints (e.g., OpenAI Realtime, Gemini Live) when Offline Lock is off and explicitly enabled.
- **Push-to-Talk, Hands-Free VAD & Barge-In:**
  - Default to push-to-talk (configurable global/window hotkey) with optional voice-activity detection (VAD) for natural back-and-forth sessions and instant barge-in (stopping spoken playback as soon as the user starts speaking).
- **Voice Control for BenchLM, PM Bots & Swarms:**
  - Route spoken instructions to both chat and BenchLM actions/PM bots (e.g., *"check status on BenchLM"*, *"switch to Qwen 30B"*, *"summarize the last benchmark"*, *"approve PR 42"*), working identically from Desktop, Terminal, and Mobile (Feature 6).
- **Live Transcripts & Editable History:**
  - Stream live STT transcripts into the active chat or terminal view so every voice turn is visible, editable, searchable, and recorded alongside text messages.
- **Security, Privacy & Safety Invariants:**
  - **Visible Mic State & RAM-Only Audio:** Always show a clear active-microphone indicator; never run silent always-on listening; keep raw audio buffers in RAM unless the user explicitly saves a recording.
  - **Offline Lock Compliance:** Local STT/TTS operates fully offline; cloud voice providers are hard-blocked under Offline Lock.
  - **Confirmation on High-Impact Commands:** Spoken commands that trigger merges, pushes, deletions, or paid cloud spend require explicit verbal or on-screen confirmation.
- **Validation Criteria:** Local push-to-talk STT → local LLM → local TTS completes a full round trip with Offline Lock enabled; barge-in interrupts playback cleanly; destructive voice commands require confirmation; downloaded voice binaries verify pinned SHA-256 digests before activation.
