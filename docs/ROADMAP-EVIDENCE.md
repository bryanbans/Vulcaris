# Vulcaris development evidence

Vulcaris was called BenchLM through v0.41.0. Earlier reports retain the names, commands and measurements used at the time.

[Active roadmap](ROADMAP.md) · [Validation procedures](ROADMAP-VALIDATION.md) · [Earlier engineering history](ROADMAP-REFERENCE.md)

This is a historical record of the first optimization work, Windows releases and subsequent source experiments. It retains the original findings, failed attempts and follow-up notes. The [active roadmap](ROADMAP.md#next-windows-iteration) sets priorities. Stage identifiers here refer to the [engineering checks](ROADMAP-VALIDATION.md). Later entries may resolve earlier failures. Source checks do not establish packaged behavior.

## Windows installer

Windows x64 v0.24.0, Windows 11, RTX 5070 Ti. An interactive install into an isolated path with a space opened the desktop after a single confirmation. The first profile had no settings or chats. The verified engine and Qwen2.5 Coder 7B were already on disk. Edge exercised the installed Studio interface. The optional example appeared unsent in the composer and received a local answer after Send. The setup capture script initially matched the instruction label as well as the button. Selecting the exact button fixed the test.

The upgrade fixture wrapped the published v0.23.2 payload in a test installer. There was no public v0.23.2 installer. The current installer blocked replacement while the old desktop was running, upgraded after exit and rejected a downgrade. All 80 installed payload files matched their ZIP entries. The earlier profile retained 32 conversations, its saved default and Offline Lock. The installer left 40 non-binary profile files byte-identical. Qwen2.5 VL 7B answered 23 × 17 with 391 before and after upgrade. Uninstall preserved the profile and a user-created file. A fresh installation refused the unrelated nonempty directory.

The installed CLI completed five paired coding runs. All ten functions passed AppContainer behavior checks. Both configurations scored 9/15 overall, retaining formatting and replacement failures. The source suite passed 321 tests. This connected PC does not establish disconnected operation, clean OS prerequisite installation, fresh downloads, upgrade rollback or Windows 10 coverage.

## Document page identifiers

Windows x64 v0.23.2, Windows 11, RTX 5070 Ti. Offline Lock was enabled on a connected PC. Edge exercised Studio served by the extracted desktop executable in an isolated home. The prior conversation remained intact.

Qwen2.5 Coder 7B previously wrote `Field guide. pdf` for `Field guide.pdf`. Studio correctly withheld the link. A first short-ID prototype produced all requested links in only 3 of 6 runs. Outputs included parentheses, omitted IDs and a different citation prefix. We kept exact matching and placed the question and permitted labels after the passages. Strict extractive verification is unchanged.

| PDF fixture and question | Qwen2.5 Coder 7B, Basic | Qwen2.5 VL 7B, Power |
| --- | --- | --- |
| Field guide.pdf, meeting place and time | Pine Ridge overlook, 9:15 PM, page 1 | Pine Ridge overlook, 9:15 PM, page 1 |
| Ferry.v2.pdf, last Westport departure | 6:45 PM, Pier 17, page 2 | 6:45 PM, Pier 17, page 2 |
| Both files, ask for both times with citations | Both times and both pages | Both times and both pages |

The revised source and packaged runs each completed six questions. In the packaged run all eight links opened the expected file and page, the extracted passages contained the expected times, and all six saved answers contained the expanded citations. The ferry PDF had an unrelated first page. These are small synthetic fixtures, one run per case per build. Link checks establish navigation, not factual accuracy across arbitrary documents.

## Studio draft planning

Windows x64 v0.23.1 on Windows 11 with an RTX 5070 Ti. The extracted desktop package restored the saved chat and Offline Lock in an isolated home. The network remained connected. The first test assumed a coding model would resume, but the previous working launch was vision. The repeat explicitly started Qwen2.5 Coder 7B before testing the route to Qwen2.5 VL 7B.

In Edge against the packaged app, attach a 560 × 420 solid red PNG and ask “Name the dominant color in one word.” Open Plan with Enter and check that Escape returns focus to Plan. Reopen and choose Back to draft. Check focus and text, set a manual 3,333-token input, switch planner models, verify the override and resume automatic counting. Review at 390 pixels and in both Basic and Power. The preview must leave the running model alone until send.

The first repeat incorrectly required the loaded count before loading. With the coding model active, the vision preview estimated 468 tokens. After routing, the server reported 411. With vision already loaded, the preview and server both showed 411. These are two requests with one fixture, not an accuracy guarantee. The local source suite passed 318 tests.

## December 15 · Routed process reuse (source)

A routed request could reuse an automatic launch with matching effective context, reserve and profile even when other launch inputs differed. The source now also compares the remaining launch inputs and file identities before reuse. A simulated process regression checks both reuse of a matching automatic plan and replacement when GPU offload differs. This does not validate physical inference, failed-launch recovery or packaged behavior; those checks remain open.

The first Windows CI run for this follow-up failed the existing Stop test: activity showed an error instead of cancellation, although the next request succeeded. An upstream read can raise after the disconnect watcher closes its socket, bypassing the normal cancellation classification. The exception path now checks whether the client was already observed leaving; a deterministic test exercises that ordering. This does not prove the cause of every possible Stop failure or establish physical GPU quiescence.

The separate Hermes checkout contains experimental changes that were not integrated: local PDF dependency stubs return dummy content, the proposed restart clears its saved launch before using it, and its context evidence contains placeholder values. Its committed and uncommitted work and the primary checkout's stashes were retained for review. These placeholders are not benchmark measurements.

**Hermes audit follow-up.** The two local commits add a placeholder study and PDF stubs, remove the engine reuse-key initialization, and make mostly formatting and import changes across the remaining files. The uncommitted study equates disabling GPU offload with hybrid placement, samples the Python process rather than the inference server, lacks failure timeouts, and writes to a lookalike evidence filename. It is not a valid comparison. The stashes also revert release metadata and replace strict JSON and equal-reserve comparisons with relaxed rules. Their Q8 claims have not been independently replayed; the existing evidence already labels earlier unequal-reserve experiments. None of these changes was applied. The checkout, commits and stashes remain available as historical material.

**Recovery preflight · Windows source.** On the RTX 5070 Ti desktop, an isolated home used the installed CUDA runtime and Qwen2.5 Coder 7B Q4_K_M at 4,096 context, FP16 KV and 0.5 GiB reserve. With Offline Lock enabled, a loopback inference returned the requested marker; an invalid negative reserve was rejected while the original process remained alive, and another inference succeeded. An injected configuration replacement failure left the prior bytes and lock setting intact. A new engine instance loaded the unchanged config and produced another answer. Initial and second launch plus answer took 3.05 and 2.69 seconds respectively; these are single functional observations, not performance comparisons. The socket guard blocked a direct external connection. This did not restart the desktop application or exercise an asynchronous engine startup failure, power loss, or recovery from an already-corrupt file.

Configuration changes now stage and flush a same-directory temporary file before replacement. The Offline Lock API reports save failures: it keeps the guard enabled when an attempted unlock cannot be saved, and enables the guard immediately if saving a new lock fails. In the latter case the error is essential because the previous on-disk setting remains in effect after restart. Mocked failure tests cover both directions; this is not a disk-crash durability guarantee.

**Startup failure follow-up (source).** Missing explicitly selected model and projector paths are rejected before the current process is stopped. A Windows CUDA check with the same 7B model confirmed both rejections left the live process running and the next reply succeeded. A separate mocked process-creation failure exposed a Demo Runtime fallthrough when no upstream URL existed. Non-streaming and streaming requests now report that failure instead; the regression injects the process error and fails if demo generation is invoked. The later recovery implementation is described below.

**Desktop recovery implementation (source).** A completed local Studio response can record its launch settings without saving prompts or replies. The model, projector and runtime are hashed; the record is atomically replaced and is not updated in Private Session. Restore checks the hashes, hardware and available memory and can be cancelled while files are being checked. Desktop startup uses the record only if the saved preferences still match. Automatic placement is planned again, so its effective placement can differ with available resources. Changed or missing artifacts produce an error instead of an unannounced substitute.

**Physical Windows check.** On the RTX 5070 Ti with Qwen2.5 Coder 7B Q4_K_M and the installed CUDA runtime, an isolated source desktop recorded a completed 4,096-context, FP16-KV launch with 0.5 GiB reserve. A deliberately corrupt GGUF caused a real asynchronous llama-server startup exit. The restore action loaded the recorded launch and the model answered; a separate desktop process then restarted with Offline Lock enabled, restored the same context, KV precision and reserve, preserved a synthetic saved conversation, and answered again. The machine remained network-connected; this establishes the application's Offline Lock state, not a physically disconnected network test. The desktop process was terminated after explicitly stopping its engine; this is not a power-loss or packaged-upgrade test.

Reproduce on a Windows test PC with the verified catalog model and a working CUDA runtime using `python tests/desktop_recovery.py --source-home <existing-benchlm-home>`. The harness checks the model hash, requires port 4141 free, creates a separate temporary home and hard-links the runtime on the same volume, injects its own corrupt fixture, and uses a random local API key. It does not modify the source home. Recovery hashes the engine executable, adjacent runtime libraries and receipt as well as the model and projector. The exact GPU driver and wider hardware matrix remain separate qualification work.

**v0.18.1 release.** Release commit [941889e](https://github.com/bryanbans/Vulcaris/commit/941889ed69ba887c0952fe13192aeec8f2cd10de) passed Windows source CI (311 tests), workspace-performance CI and Python-package CI. The 17-package Windows audit passed. The extracted desktop repeated the corrupt-start, restore, Offline Lock restart, saved-conversation and real-inference check; the extracted CLI generated a local answer and passed the packaged Windows AppContainer network and user-file isolation checks. The wheel and source distribution were installed separately. After publication, all five downloaded assets matched the staged copies and their applicable checksums. The Windows ZIP SHA-256 is `0480d2e727d6af892cba575cb69fbba4ac57d90f4181f88ebeb428ff11012f5e`. The binaries are unsigned. These checks do not qualify physical disconnection, power loss, packaged upgrades or other GPU classes.

An additional packaged desktop sandbox run executed a synthetic script in Windows AppContainer: socket creation and reading a private marker file were both blocked. The first probe stopped at socket creation as intended but did not catch that exception; the corrected probe caught it and checked both boundaries in one run.

## Original comparison scope

Deliver one complete before-and-after comparison through the existing Benchmark My PC and Optimize My PC flows. Keep changes small enough to verify and publish independently.

- **1A · Capture the baseline.** Audit timing in `calibrate.py`, placement in `placement.py` and saved runs. Add a versioned result with a run ID, effective launch settings, workload identity, timing events and outcome. Read legacy history without inventing missing values.
- **2A · Show what ran.** Share an effective-settings view across Studio and CLI. Compare requested and actual settings after startup, including retries. Label existing short checks as screening. Replace “Best Quality” with a description of the current context and precision preference until measured quality supports ranking.
- **1B · Prove the comparison.** Run the same installed GGUF with stock auto-fit and the shipped plan. Test a dense model and a routed-expert model. Replay deterministic fixtures for ties, slowdowns, failure, cancellation, missing metrics and dissimilar runs. Preserve raw timings locally.
- **1C · Reproduce the tool failure.** Convert the [historical Anthropic round-trip miss](benchmarks/8-12-gib.md) into a fixture. Trace template, streaming events, tool IDs and finish reason. Fix confirmed adapter defects and distinguish model failures. Run the OpenAI equivalent as a control.
- **2B · Close the loop.** Show baseline, candidate, correctness, memory and uncertainty together. Apply a passing candidate, restart, verify the active plan and restore the prior one. A failed or cancelled test must leave the prior configuration usable.

**Exit evidence** — A new user completes setup, sees a real comparison and can reproduce or undo it after restart. Include a case where the faster option loses on correctness. Record physical hardware still outstanding. This first slice does not certify general answer quality.

### December 14 · First iteration evidence (v0.17.0)

Implementation commit [d2173fe](https://github.com/bryanbans/Vulcaris/commit/d2173fe). The scope below is narrower than the stage exit criteria.

| Item | Status and evidence | Next validation |
| --- | --- | --- |
| 1A | Implemented for Studio chat history and local paired screening. Versioned launch and stream events separate reasoning onset, visible text and completion. Legacy records retain unknown fields. | Extend failed-start and retry traces to all benchmark paths. |
| 2A | Implemented for screening. Studio and CLI share final process flags. Logged offload can be unavailable. Older quality presets map to Context & Precision. | Verify backend-resolved defaults, Vulkan fallback and retry presentation in normal chat. |
| 1B | Screened dense and routed weights on one Windows CUDA desktop. See measurements below. Deterministic tests cover ties, losses, missing metrics, mismatches, interruptions and a faster candidate that fails correctness. | Repeat independent batch searches across days, verify backend-resolved defaults and measure paging and responsiveness. |
| 1C | Historical 7B record lacks final text and stop reason. Synthetic replay separates a summary miss from a protocol error. Current 7B Anthropic SSE passed with tool_use then end_turn at 16,384 context. OpenAI made two calls and edited the file, but isolated grading did not pass. | Replay b13041 with a working isolated grader. Root cause remains open. |
| 2B | Validated a narrow restore path. Applied passing 7B coding presets with 0 and 0.5 GiB reserves. Reopened Studio and restored 0 through history. Checked responsive results and raw timing disclosure in Edge. | Test interrupted writes, automatic recovery after failed launches, projector models and a clean packaged setup. |

**1B, 2A and 3 · Queue attribution, live Studio interaction and placement cost (0.18.0.dev0)**

[Reproduction commands](GUIDE.md#why-a-local-reply-can-take-longer-to-start) · Windows 11, Ryzen 7 7800X3D, RTX 5070 Ti 16 GB, Qwen2.5 Coder 7B Q4_K_M, b13171, 2048 context, f16. The published Windows release remains v0.17.0.

**Request timing** · Three synthetic runs, each with six free and six deliberately blocked requests plus warm-up and blockers. Free-slot median post-to-slot times ranged from 0.204 to 0.244 ms across runs. Occupied medians ranged from 628.247 to 653.558 ms. The final run recorded 0.040 vs 0.028 ms preparation, 15.875 vs 15.865 ms server prompt time and 29.922 vs 680.879 ms to visible content. Slot contention explains most of this induced difference. Neither preparation nor the free queue explains all the earlier idle variation. The HTTP header interval overlaps server work. Debug tracing runs only in this diagnostic.

**Studio** · After an initial focus timeout, two complete four-launch runs reversed the configuration order in headless Edge 159. Four and eight threads were tested with full placement and a simulated 12 GiB reserve (two or three of 28 layers on GPU). Across launches, input-to-second-frame p95 was 31.3–32.3 ms idle and 30.0–32.5 ms streaming. Streaming frame gap p95 was 16.8–17.0 ms. All eight drafts survived Stop. These short samples do not establish a thread advantage, physical input latency or performance under actual VRAM exhaustion.

**Recommendation** · For automatic Quality on dense discrete CUDA models, test a shorter full-GPU context before accepting hybrid placement. Preserve at least 4K and half the default window, cache precision, explicit limits and reserve. Setup explains the trade-off. A simulated 6.2 GiB free on this card changed 7B from hybrid at 16K to full GPU at 8K. This is a fit estimate. Next, validate the context trade-off with long-document accuracy and repeat Studio measurements on smaller physical GPUs.

**1B and 3 · Windows message delivery, first-token delay and allocation recovery (source)**

[Desktop study](GUIDE.md#windows-desktop-responsiveness-study) samples a private Win32 message queue at idle and during timed replies. It separates the server’s prompt duration from client first stream data, first generated content and visible text. Each fresh launch checks free memory and applies a temporary reserve only during the simulated phase. The study does not change presets.

**Window of evidence** · Windows 11, Ryzen 7 7800X3D, RTX 5070 Ti 16 GB, Qwen2.5 Coder 7B Q4_K_M, CUDA b13171, 2048 context, f16. A development pilot exercised all six launches. Two v2 studies reversed thread and prompt order relative to each other, with 12 launches and 96 timed 80-token replies in total. Each cell below is the median of 16 requests at the specified prompt length. The 3.36 GiB planning budget is simulated. The GPU hardware stayed the same.

| Phase | Planned GPU layers | First token, 46 tokens | Server prompt, 46 tokens | First token, 1408 tokens | Server prompt, 1408 tokens | Long decode |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 28/28 | 37.65 ms | 15.76 ms | 204.95 ms | 188.86 ms | 148.16 tok/s |
| Simulated pressure | 15/28 | 155.75 ms | 132.04 ms | 329.55 ms | 313.77 ms | 21.41 tok/s |
| Recovery | 28/28 | 31.80 ms | 15.63 ms | 203.25 ms | 188.80 ms | 148.50 tok/s |

**Interpretation** · The additional wait under hybrid placement tracked longer prompt processing. On short baseline prompts, server time ranged from 15.09 to 16.67 ms while first content ranged from 20.7 to 55.1 ms. The first stream event preceded content by at most 0.1 ms across timed replies. The variable remainder could include server scheduling, transport and client work. Runtime layer counters were unavailable. Launch flags matched the plans, and hybrid batch flags also differed. Peak system VRAM fell from 5.83–6.29 GiB to 4.52–4.98 GiB, then returned to 5.81–6.13 GiB.

Idle queue dispatch p95 was 0.086–0.106 ms. In the simulated phase it was 0.114 and 0.131 ms with four threads versus 0.205 and 0.200 ms with eight. No sample gaps exceeded 50 ms. Timer cadence varied and the queue does not measure perceived typing delay or rendering. Fact lookup passed and arithmetic missed in every launch. Keep these timings diagnostic. Next, instrument request setup and server queue time separately, validate actual Studio interaction delay and repeat under physical memory contention before changing automatic placement.

**1B, 2A and 3 · Thread selection and equivalent coding examples (Windows source)**

Balanced tests a reduced thread count even for GPU-only placement. For the same model, context, cache, placement and reserve, it favors fewer threads when estimated 80-token times are within 2% and their sample ranges overlap. This heuristic aims to leave CPU capacity available. The message probe above provides initial scheduling evidence. End-to-end Studio responsiveness remains open. Recommendations explain the three-reply range and reject inconsistent sample medians or recorded RAM headroom below 1.5 GiB. A short screen remains provisional.

**Thread investigation** · The previous seed 310 and 311 searches reversed the four versus 16 thread ordering at batch 1024/512. The new `native-executable-v2` study repeats the whole grid three times in shuffled order, requires three eligible launches and ranks by median launch time. A speed recommendation also requires the selected setting’s launch medians to be strictly faster than every competing eligible range.

Windows 11, Ryzen 7 7800X3D, RTX 5070 Ti 16 GB, CUDA b13171, Qwen2.5 Coder 7B Q4_K_M, 8192 context, f16, seed 412. All nine settings qualified. Across 27 native launches, the leaders used four, four and 16 threads respectively, all at 1024/512. Four threads won overall (719.7 ms), overlapping eight (728.1 ms). At that batch, four versus 16 first-token medians were 190.3 vs 205.6, 189.3 vs 210.9 and 200.8 vs 192.0 ms. The ordering reversed with first-token delay. These measurements cannot identify a hardware cause or a stable thread optimum.

**Confirmation** · Search took 158.875 s versus 57.734 s in the earlier single-round study. Total time was 496.094 s. Six fresh sessions, 30 pairs, native 749.80 ms vs eight-thread Balanced 760.35 ms. Paired native minus BenchLM median −7.90 ms, 95% timing interval −15.90 to +19.00 ms. Selection uncertainty and accuracy failures each block a speed recommendation.

Both sides passed 90/210 strict checks. All 30 functions per side passed behavior and missed formatting. New input values preserved the stable-sort and replace-once failures in all six sessions. The negative-slice example contained the expected fragment with extra text each time, insufficient to establish correctness. Rewording still recovered Shared list in 6/6 sessions per side. Default argument passed every variant. Next, separate first-token variation from decode variation across days and counterbalance prompt order on a wider set of examples.

**1B and 2A · Executable native confirmation and prompt sensitivity (Windows source)**

`--native-study 6 --batch-study --paired-task coding --execute-checks` adds five AppContainer-graded functions and ten controlled variants to the 15 held-out predictions per side. The native search never sees these tasks. The `native-executable-v1` review checks the fixture digest, token limits, isolation mechanism and grading evidence. All 30 checks count. See the [source command and interpretation](GUIDE.md#local-placement-screening).

**Physical check** · Windows 11, RTX 5070 Ti 16 GB, Qwen2.5 Coder 7B Q4_K_M, CUDA b13171, 8192 context, f16, order seed 311. All nine native settings qualified. Search took 57.734 s and selected four threads, batch 1024, microbatch 512 against the eight-thread Balanced preset. The two lowest medians differed by 10.5 ms with overlapping ranges. Six consecutive fresh sessions (30 pairs) took 391.828 s including search. Native median 749.75 ms, BenchLM 755.20 ms. Paired native minus BenchLM median −5.70 ms, 95% timing interval −21.00 to +3.50 ms. All sessions missed accuracy checks. No speed or parity conclusion.

**What changed with the prompt** · Both configurations passed 84/180 strict checks. Each passed 66/90 original predictions and 30/30 function behavior tests, with every function fenced. Changing “Return only the printed output” to “Reply with exactly what appears on stdout” recovered Shared list from 0/6 to 6/6 per side. Spacing alone recovered none. Stable sort, Negative index and Replace once stayed at 0/6 for all three prompts. Default argument stayed at 6/6 throughout. These repeated deterministic requests show sensitivity on one example. They do not explain the remaining failures.

**Attempt history** · Development seed 310 selected 16 native threads and saved six sessions before summary generation failed on a misplaced control. The failed export remains separate. The corrected run above started from a fresh search. Next, counterbalance prompt order, test new examples of the same operations and repeat tuning across days before relying on the selected settings.

**1B and 2A · Executable paired coding screen (Windows source)**

The opt-in `--execute-checks` screen adds five isolated Python tasks to ten strict predictions. Verified AppContainer grading separates normal completion, Markdown fences and behavior. Unverified results and misses block speed recommendations. The original native study remains a separate protocol.

Two five-pair Windows CUDA screens on the RTX 5070 Ti used Qwen2.5 Coder 7B Q4_K_M, b13171, seed 42 and 2048 context. Stock and default BenchLM both scored 9/15 each time. All five functions passed behavior per side but all were fenced. Replace once also missed. Stock versus BenchLM warm medians were 557.1 vs 566.2 ms and 548.5 vs 553.0 ms. These development checks establish neither a speed advantage nor parity.

The packaged study's four recurring mismatches have correct Python targets (Negative index `hLM`, Replace once `xba`, Shared list `2`, Stable sort `B`). Redacted results leave their cause unresolved. Next, test equivalent prompt variants separately and extend independent native confirmation with versioned executable checks.

**1B and 2A · Independent batch tuning and coding validation (source)**

The [batch study](GUIDE.md#independently-tuned-native-comparisons) searches native threads, logical batch and physical microbatch with longer inputs. A local audit rechecks the selected trial and confirmation flags. The coding screen retains all ten original questions and adds five Python checks. Responses must match case and output format. Generated text is never executed.

Windows 11, Ryzen 7 7800X3D, 64 GiB RAM, RTX 5070 Ti 16 GiB, b13171, Qwen2.5 Coder 7B Q4_K_M, Balanced coding preset, 8192 context, FP16 cache and 0.5 GiB requested reserve. Seed 240 tested three replies at each setting on a 1,406-token input. Warm medians in milliseconds follow.

| Native threads | Inherited batch | 512 / 128 | 1024 / 512 |
|---:|---:|---:|---:|
| 4 | 734.7 | 784.3 | 729.8 |
| 8 | 753.0 | 772.8 | 737.0 |
| 16 | 738.1 | 782.9 | 732.8 |

All nine trials qualified. The two fastest ranges overlapped. The four-thread selection with 1024 / 512 was frozen before comparing it to the eight-thread preset with omitted batch flags. These results cannot isolate the effect of batching alone.

Six consecutive fresh sessions (seeds 241–246, five pairs each) used a held-out 1,412-token input and 80 generated tokens. Median session times were 736.15 ms native and 743.25 ms BenchLM. The median paired difference (native minus BenchLM) was −1.85 ms, MAD 5.8 ms. The nominal 95% interval [−15.0, +8.4] ms includes zero. Both sides passed 66/90, with the same four mismatches in all sessions (Shared list, Stable sort, Negative index, Replace once). No accuracy-qualified recommendation. Development activity continued during these runs. The final CLI summary and launch audit were replayed against the recorded events.

Next, repeat the full search on separate days and add independent, executable coding tasks with verified isolation. Preserve these cases for regression checks. Physical CPU-only and smaller GPU results remain open.

**1B · Independent native thread tuning and six-session confirmation (source)**

The [CLI study](GUIDE.md#independently-tuned-native-comparisons) separates selection from confirmation. A development harness ran the study worker on Windows 11, Ryzen 7 7800X3D, 64 GiB RAM, RTX 5070 Ti 16 GiB, llama-server b13171. Qwen2.5 Coder 7B Q4_K_M used the Balanced coding preset, 8192 context, FP16 cache and 0.5 GiB requested reserve. Seed 180 selected the native test order. Native auto-fit warm medians over three replies were 541.0 ms at eight threads, 554.9 at sixteen and 553.4 at four. All qualified. Native retained eight threads for confirmation, matching the saved preset.

Six consecutive fresh processes (seeds 181–186) each ran five randomized pairs on a held-out 80-token queue prompt. The session medians of native minus BenchLM milliseconds were −1.7, +8.6, +3.0, +0.8, −6.8 and −5.8. The median was **−0.45 ms**, MAD 4.4 ms. The nominal two-sided 95% timing interval **[−6.8, +8.6] ms** includes zero. Both sides scored 54/60, missing Replace once every session. No accuracy-qualified interval or speed recommendation. Repeated questions and shared desktop conditions limit inference. A separate runtime-pin rejection check ran during the fifth session. No sessions were dropped.

The follow-up batch study above retained the original misses and added five unseen questions. Cross-day testing remains open.

**1B and 2A · Replayable placement comparisons (source)**

The CLI can compare native llama.cpp auto-fit with a fixed plan, configured placement or a saved recommendation. Studio can check a saved preset directly. The [protocol](GUIDE.md#local-placement-screening) records fixture and runtime hashes, balanced launch order, timing dispersion and tuning provenance. Matched preset cards show the latest check results. Misses block speed conclusions.

Development runs on one Windows RTX 5070 Ti 16 GiB desktop with b13171, Q4_K_M, eight threads, FP16 KV and order seed 42. Each row covers five pairs. Warm times exclude loading. MAD denotes median absolute deviation. Background activity varied.

| Model and task | Candidate | Native median (MAD) | BenchLM median (MAD) | Exact checks per side |
|---|---|---:|---:|---|
| Qwen2.5 Coder 7B, coding, 8192 tokens | Saved Balanced, 0.5 GiB reserve | 567.5 (4.6) ms | 546.4 (0.3) ms | 9/10, both missed Replace once |
| Qwen3 30B A3B, chat, 2048 tokens | Fixed planner | 933.6 (14.4) ms | 897.7 (7.5) ms | 6/10, both missed Arithmetic, Spare seats, Elapsed time and Parcel filter |

The 7B preset had passed both tuning checks. The ten new Python questions exposed a miss. A second 7B Balanced screen in Studio (seed 3771113627) repeated the same miss on both sides and reversed the timing order. Native median was 547.7 ms (MAD 2.7), BenchLM 558.9 ms (MAD 5.1). None of these runs qualifies for a speed claim. These runs isolate placement under shared settings. The follow-up study adds native thread tuning. Physical testing on other hardware remains open.

**Measured screening** · RTX 5070 Ti 16 GiB, installed llama-server b13171, Q4_K_M weights, 2,048 context, FP16 KV, eight threads. Each row gives median warm 80-token reply time over five randomized pairs. Checks count two short answers per launch. Times exclude startup. These development runs overlap other desktop work and are excluded from the public matched dataset.

| Run | Stock auto-fit | BenchLM default | Checks per arm |
| --- | ---: | ---: | ---: |
| Qwen2.5 Coder 7B, initial | 562.1 ms | 553.2 ms | 5/10 |
| Qwen2.5 Coder 7B, CLI repeat | 549.6 ms | 553.1 ms | 5/10 |
| Qwen2.5 Coder 7B, Studio repeat | 563.3 ms | 555.4 ms | 5/10 |
| Qwen3 30B A3B, initial | 958.3 ms | 980.5 ms | 5/10 |

Both policies missed arithmetic. No winner qualifies. CPU-only laptops, integrated graphics and physical 4, 6, 8, 10 and 12 GiB GPUs remain untested in this iteration. See the [screening protocol](GUIDE.md#local-placement-screening).

**Windows source tests** · 214 discovered, 209 passed, two skipped, two failures and one error. The three unsuccessful cases also failed on unchanged faf84df in the same environment. AppContainer could not start its source-mode grading worker. Isolation requirements remain unchanged.

### December 14 · Distinct checks and session evidence (v0.17.0)

**1B and 2A · Implemented** in **Measure ten distinct placement checks and bound session comparisons**. Workload `chat-placement-v2` retains both tuning controls and adds eight held-out checks. Studio separates warm reply latency from time to correct completion, shows time spent on misses and flags low sampled RAM. Per-check results identify extra text, truncation and mismatches without retaining replies. Legacy v1 screens remain separate. The [interval protocol](GUIDE.md#local-placement-screening) counts repeated runs within a session once.

**Measured** on the same RTX 5070 Ti desktop with b13171, 2,048 context, FP16 KV and eight threads. Medians are milliseconds. Each cell lists stock then BenchLM. These exploratory runs overlap desktop activity.

| Run | Warm reply | Correct checks only | Passed | Minimum available RAM (GiB) |
| --- | ---: | ---: | ---: | ---: |
| Qwen2.5 Coder 7B CLI | 562.2 / 549.9 | 100.4 / 101.0 | 9/10 each | 45.3 / 45.3 |
| Qwen2.5 Coder 7B Studio | 555.6 / 558.1 | 99.6 / 101.0 | 9/10 each | 44.8 / 44.7 |
| Qwen3 30B A3B CLI | 944.6 / 950.6 | 660.0 / 663.55 | 6/10 each | 33.0 / 33.0 |

No qualifying winner. Both 7B policies missed arithmetic. In a separate 30B replay, arithmetic, spare seats and parcel filtering ended with the expected result plus extra text. Elapsed time hit the 32-token limit. Exact-answer requirements remain unchanged. The new scores use different questions from v1 and cannot demonstrate a quality gain.

**Validation** · 219 Windows source tests, 214 passed, two skipped and the same three source AppContainer issues as the first iteration. Edge desktop and narrow layouts exercised with a live 7B run. The session interval has deterministic test coverage only. No physical session series qualifies yet. Next, separate semantic correctness from output-format compliance on held-out tasks and measure paging and UI delay. Physical budget hardware coverage, independent tuning, fixed planner controls and the historical tool failure remain open.

### December 14 · Source isolation and test coverage (v0.17.0)

**1C follow-up · Windows source validated** in **Launch AppContainer workers directly from Windows virtual environments and run full source CI**. On this Windows 11 desktop the base Python 3.12 interpreter passed the isolation probe while the virtual environment launcher failed to start its child. Starting the base interpreter directly inside the same single-process job restored live grading. The worker no longer needs a read grant on the virtual environment. The packaged worker path is unchanged.

- All 223 tests passed locally in the Windows build environment with zero skips. The isolation probe verified that network and user files were blocked. This supersedes the earlier source failures for this environment.
- Both live tool checks passed with Qwen2.5 Coder 7B, 16,384 context, FP16 KV and b13171. OpenAI made two tool calls and passed the isolated edit assertion. Anthropic emitted tool_use then end_turn and passed the summary check. The earlier b13041 failure still needs a matched replay.
- Full discovery now runs in a separate [source test matrix](https://github.com/bryanbans/Vulcaris/actions/workflows/tests.yml). Windows requires verified isolation. On POSIX, unavailable live isolation is reported as a skip. Portable checks still exercise withheld assertions, archive redaction and refusal to execute. Preview package restrictions remain in force.
- Keep same-model performance evidence separate from cross-model coding examples. The v2 screening results above still show no qualifying speed win. Next, repeat the native comparison on physical everyday hardware and separate semantic accuracy from format compliance.

**Portability follow-up · Keep Offline Lock independent of hostname resolution**. The first hosted Windows and Ubuntu source suites passed. On macOS, a request enabling Offline Lock and Private Session timed out. The locked snapshot now skips network detection entirely. Unlocked macOS checks local interface addresses with a one-second timeout. An unavailable reading stays unknown. All 225 Windows source tests passed locally, including the new no-lookup and interface tests. Toggling the lock in Studio was verified in Edge. The original timeout alone does not establish its root cause.

## Release checkpoints

### Windows release evidence · v0.17.0

The extracted Windows x64 ZIP passed the dependency and license audit, archive integrity check and SHA-256 comparison. Both executables are unsigned. The packaged CLI reported 0.17.0, verified AppContainer network and user-file isolation and rejected an incorrect runtime digest in a separate study worker. The desktop executable installed the b13269 CPU engine in a temporary home and generated “OK” with the checksum-verified Qwen2.5 0.5B model and zero GPU layers.

Studio served by the extracted CLI completed the five-pair Balanced coding comparison on Qwen2.5 Coder 7B and restored the previous verified preset. Both arms scored 9/10 and Studio withheld a speed conclusion. All 237 local tests passed. These checks used an existing Windows 11 development PC. Clean-machine onboarding and physical budget hardware remain open.

### Windows release evidence · v0.16.0

**Validated for a narrow scope** in **Verify Windows release onboarding and clarify hardware coverage**. The local [v0.16.0 Windows ZIP](https://github.com/bryanbans/Vulcaris/releases/tag/v0.16.0) matched both the release asset digest and [published checksum](https://github.com/bryanbans/Vulcaris/releases/download/v0.16.0/windows-SHA256SUMS.txt). Authenticode reported both executables unsigned. The packaged CLI passed `sandbox-check`, including network and user-file isolation.

On a Windows 11 x64 Ryzen 7 7800X3D desktop with 64 GB RAM and RTX 5070 Ti, a fresh extraction and temporary data directory produced a live “OK” response from Qwen2.5 0.5B Q4_K_M with the b13265 CPU engine and zero offloaded layers. The test used the desktop app's local endpoints. It did not exercise browser download warnings, the wizard's individual controls or a clean OS. This desktop run qualifies no laptop or budget GPU. The smoke harness now closes the Windows launcher and its child. Repeat with the exact next release artifact.

From the source checkout, run `packaging/smoke_first_inference.py` with the extracted desktop executable path and `--desktop --backend cpu`. Separately run `benchlm-cli.exe sandbox-check` in the extracted folder.

**Source verification** · 222 tests discovered, 217 passed, two skipped and three previously reproduced source AppContainer issues. The packaged sandbox check is a separate result.

## Windows context screen

**15 December 2026 · development source.** On this machine, 8K finished shared successful jobs faster. It missed a requested section title twice and could not accept the longer archives. Keep automatic placement provisional. Check the whole rendered input plus reply allowance first.

[Replay instructions](GUIDE.md#reproduce-the-windows-context-study) · Windows 11 x64, Ryzen 7 7800X3D, 64 GB RAM, RTX 5070 Ti 16 GiB, CUDA b13171, Qwen2.5 Coder 7B Instruct Q4_K_M. GGUF SHA-256 `509287f78cb4d4cf6b3843734733b914b2c158e43e22a7f4bf5e963800894d3c`, server SHA-256 `8f3d4c007ce18d85ceb1258030510c4270a4a6d4cc6273a29ac348d4a580f9a9`. One slot, eight threads, FP16 KV, flash attention, embedded chat template, temperature 0, seed 7, no thinking, cache off except follow-ups. Each case reserves its declared answer allowance.

Both plans used 6.4 GiB simulated free VRAM and zero extra reserve. The main snapshot observed 13.74 GiB physically free. The 8K launch requested all layers (`-ngl 999`, 28 planned). The 16K launch requested 22 and specified batch and microbatch 2,048. These are whole-plan measurements. Effective layer counters were unavailable.

| Archive | Rendered tokens | 8K | 16K |
|---|---:|---:|---:|
| Short control | 1,867–2,120 | 3/3 | 3/3 |
| Medium control | 3,700–3,969 | 3/3 | 3/3 |
| All 18 cases, two fresh sessions per plan | 6,447–6,944 | 30/36 | 32/36 |
| Extended control | 13,229–13,469 | 3 over capacity, none sent | 3/3 |

Controls tested ridge elevation, corrected train delay and revised evacuation time at the beginning, middle and end. A separate 32K FP16 launch on physical memory passed those three controls at 25,733–25,895 tokens. This establishes neither reliable 32K recall nor a maximum loadable window. The model lists 32,768 tokens. Larger windows were excluded.

**Matched results.** Order was 8K, 16K, 16K, 8K. All 72 trials finished. The 8K response named MR-04 but omitted the section title in both sessions. Both plans failed strict JSON and coding twice. A separate diagnostic replay showed correct numbers inside Markdown fences and code that unpacked dictionary keys as timestamps and reported 5.25 hours instead of 1.75. No scores were changed. All four follow-ups reported 6,905 cached tokens out of 6,944.

| Median across 30 identical-input pairs passing both graders | 8K | 16K |
|---|---:|---:|
| Server prefill | 1,005 ms | 1,299 ms |
| First streamed content | 1,062 ms | 1,348 ms |
| Decode | 132.3 tokens/s | 27.6 tokens/s |
| Final request | 1,332 ms | 2,629 ms |
| Through grading, including harness and prior turns | 1,497 ms | 2,834 ms |

Median paired extra time at 16K was 1,287 ms. Session medians were 1,229 and 1,315 ms. Two same-day sessions cannot support a confidence claim. Launches took 2.61 s at 8K and 2.21 s at 16K. Sampled whole-system RAM/VRAM peaks were 23.8/6.71 GiB and 24.1/6.47 GiB respectively. The harness subsequently shortened sampler shutdown, so repeat before comparing grading overhead across versions. The extended 16K session recorded 508 Windows messages, p95 dispatch 0.14 ms and one interval above 50 ms. Screen paint, Studio typing, paging, disk I/O and server queue time remain unmeasured here.

**Disconnect and recovery.** With one 8K slot, an initial four trials reached idle but failed the exact reply check. A diagnostic reproduced `OK.` for a prompt ending in `OK.`. A separate probe explicitly requested two letters without punctuation and retained the strict grader. All four new replies passed. Ingestion disconnects after 2,048 of 3,395 tokens reached observed idle in 283–314 ms and verified recovery in 346–390 ms. Generation disconnects reached idle in 16–32 ms and verified recovery in 89–101 ms. Another local study was active during this repeat. Do not attribute memory deltas or latency differences to cancellation alone. Slot polling cannot verify GPU quiescence. Studio drafts, restart and offline restoration remain open.

**Isolated repeat.** After the competing process exited, a fresh 8K run on the pushed source passed all four recovery probes. Ingestion stop-to-idle was 259–283 ms and verified recovery took 314–336 ms. Generation stop-to-idle was 15–18 ms and recovery took 84–87 ms. All four post-recovery samples were 0.02 GiB VRAM and 0.2 GiB RAM above the loaded baseline. This small sample cannot rule out a slow leak.

**Studio Stop (development source, FP16 8K, one GPU, headless Edge).** The two checks above disconnected directly from llama.cpp. Stopping from Studio exposed two defects. First, Stop during prompt ingestion did not reach the engine. No bytes flow back while the prompt is read, so BenchLM's proxy only noticed the departure when a write failed. The slot stayed busy for 2.8 s in the first sample. The proxy now watches the client socket and closes the engine connection. Three later samples took 1.32, 1.37 and 1.45 s, still slower than the 0.26–0.31 s direct disconnects. This test used a longer prompt and a different path, so the residual gap is unexplained. Treat it as unverified. Generation Stop reached observed idle in 0.22–0.35 s. Second, Studio saved the display note “(Generation stopped)” inside the stored answer and sent it to the model on the next turn. A stopped reply is now stored as its partial text with a `stopped` flag. The model is told that the reply was cut short. An answer stopped before any text appeared is stored empty. Each run then sent a new request that returned `OK`, kept the earlier turns and unsent draft and showed the stop note again after reopening the chat. Slot polling cannot prove GPU work stopped. Responses API streaming and sessions after an app restart were not tested.

**Earlier trials.** An exploratory Q8 run with different reserves recorded 12 passes, five wrong and one ungraded per plan. The initial harness misclassified an output limit as capacity, missed valid abstention and arithmetic wording, and paired the coding question with the wrong archive. Later Q8 work included an interrupted CPU-only launch and a retry with different reserves. The Q8 retry passed 48 of 54 trials per plan with 0 and 8.5 GiB extra reserve respectively. Other local work overlapped. These runs do not qualify as matched FP16 evidence. An overlapping FP16 smoke run was excluded from timing. The corrected study uses runtime tokenization for each turn, explicit source requirements, strict JSON, varied executable inputs and separate failure categories.

## Reef survey

December 15, 2026 (Windows 11, RTX 5070 Ti). [Replay commands](GUIDE.md#reproduce-the-windows-context-study) and [sanitized trial records](benchmarks/reef-screen.jsonl). Source still carried 0.18.1 during measurement. The released 0.18.1 lacks these fixtures. A preliminary run used an incomplete grader update and omitted the required source field from the requested schema. All 12 failed and are excluded from comparison.

Qwen2.5 Coder 7B Q4_K_M, FP16 KV, simulated 6.4 GiB free on the same physical card, zero extra reserve, eight threads. Two fresh launches per plan per size in reversed order. The 8K plan requested full offload and 16K requested 22 layers with explicit batching. Compare whole plans. One synthetic question moved the final log between three positions.

| Input tokens | 8K | 16K |
| --- | --- | --- |
| 2,052 | 6 format failures | 6 format failures |
| 6,788 | 6 format failures | 6 format failures |
| 13,280 | 6 rejected before generation | 6 format failures |

All 30 completed responses had the correct source, page, measurements and null inside Markdown fences. None satisfied the JSON contract. No speed ranking or change to placement follows. The extended session overlapped test preparation. Repeat across days with independent questions before generalizing.

## Packaged upgrade

The published 0.18.1 Windows ZIP matched its recorded SHA-256. Its desktop and the 0.18.2 candidate (ef60a75) ran sequentially with one fresh isolated home, a copied runtime and Qwen2.5 Coder 7B. Both returned exactly OK at 8,192 context tokens with Offline Lock enabled. Automatic startup in the new package restored the launch and the saved message list matched exactly. The machine remained connected. This exercised desktop HTTP endpoints with Studio headers, not UI clicks.

A generic API probe did not create a Studio recovery record. A subsequent explicit restore during automatic loading was rejected as busy. The clean repeat waited for automatic startup. The extracted CLI reproduced the fenced JSON failure and passed AppContainer network and user-file isolation. The final CLI summary uses singular wording for a single failed trial.

**Published v0.18.2** at `8f652e6`. Local discovery passed 313 tests before the wording change. All 32 focused tests and Windows source, workspace performance and Python CI passed on the final revision. The exact 17-package audit passed. The final extracted desktop reopened the same isolated upgrade home, restored 8K automatically, retained the messages and Offline Lock and answered OK. The CLI passed AppContainer isolation and reported the single fenced failure. Separate wheel and source installs passed dependency checks. All five downloaded assets matched staging byte for byte and all three packages matched their published checksums. Windows ZIP SHA-256 `60180735e4c0a7d3d0788799de498945cb6b14f5ff2a7ac4bf62419d265222df`. Executables remain unsigned.

## Eclipse study

[Replay fixture v4](GUIDE.md#reproduce-the-windows-context-study). The only intervention on the existing structured questions was an explicit raw JSON instruction. No constrained decoding, retries, fence removal or grading changes. On the same model and runtime the matched reef result moved from 0/12 to 12/12. The previously unused eclipse archive also passed 12/12 at 6,770 input tokens, including page, missing observation and rejection of forecast values.

Windows 11 RTX 5070 Ti, Qwen2.5 Coder 7B, FP16 KV, 6.4 GiB simulated free, no additional reserve. Two launches each in reversed order. Median milliseconds across three eclipse positions per session follow.

| Plan | First content | Request complete | Through grading |
| --- | --- | --- | --- |
| 8K full GPU | 1053 / 1068 | 1388 / 1402 | 1410 / 1426 |
| 16K hybrid, 22 layers | 1355 / 1340 | 2886 / 2934 | 2943 / 2962 |

These are whole plans with different batching on one PC. Local test and development activity was possible. Three positions repeat one question. Keep recommendations provisional pending independent workloads and days.

[Sanitized trial records](benchmarks/eclipse-screen.jsonl) retain all 48 outcomes. The 1,962-token control passed 12/12. At 12,705 tokens the 16K plan passed 6/6 and 8K rejected 6/6 before generation. Build and test activity overlapped secondary runs. Use those for accuracy and capacity only.

Published v0.18.3 at `d2c8335`. Local discovery passed 314 tests. All three Windows CI jobs passed without annotations. The 17-package audit, packaged isolation, both packaged CLI tasks, desktop recovery with saved messages and Offline Lock on a connected machine, wheel and source installs passed. All five downloads matched staging and all package checksums verified. Windows ZIP SHA-256 `21cbfb0f1459b7af0d8394a9ffba1688452672318495b3c82ea1e658e5143a21`.

## Adaptive context

For the [workload planner](GUIDE.md#plan-for-a-specific-request), the 12,705-token eclipse prompt plus 96 answer tokens requires 12,801. On the unconstrained RTX 5070 Ti the planner retained 16,384 and estimated full GPU placement. With a simulated 6.4 GiB budget, the smaller 13,312 window keeps one extra layer on GPU and leaves 511 tokens beyond the requested answer. Both options use the same FP16 cache precision and zero extra reserve.

```powershell
python -m benchlm.cli long-context qwen2.5-coder-7b --budget-gib 6.4 --cases eclipse-beginning,eclipse-middle,eclipse-end --windows extended --configs fit13-f16,long-f16 --runs 2 --export fit13.json
```

| Context | GPU layers | Strict passes | Median request ms by session | Through grading ms |
| --- | --- | --- | --- | --- |
| 13,312 | 23/28 | 6/6 | 4402 / 4341 | 4433 / 4372 |
| 16,384 | 22/28 | 6/6 | 4604 / 4576 | 4617 / 4605 |

[All trial records](benchmarks/adaptive-context.jsonl) include a separate exploratory run using the custom context syntax, which defaults to Q8. Exclude that unequal-precision pair from timing comparisons. Both studies ran before the source version bump. Launch order reversed in session two. These are repeated positions of one known question on one Windows PC. Timing differences do not establish long-context accuracy on other tasks or physical smaller cards.

**Published v0.19.0** at `e3afe29`. All 316 local tests and the three main Windows CI jobs passed. The exact 17-package audit, extracted CLI isolation and 13,312-token eclipse run passed. The packaged desktop API rejected a partial budget and recommended 16,384 for the complete one while the restored 8,192 session, saved messages and Offline Lock remained intact. The next reply was OK. The network was connected. Wheel and source installs passed dependency checks. All five downloaded assets matched staging and all three package hashes verified. Unsigned Windows ZIP SHA-256 `0900bb2620ecc325e14c632c9765f5a8061023cf8ebe7a5e4c5c0dca4204fc78`.

## Studio context planner

Published v0.20.0 at `c3e6934`. The extracted desktop restored an 8K session and retained the saved test messages. Edge exercised the packaged Studio server at 1280×820 and 390×760. The 12,705 + 96 preview showed 16,384 tokens. Zero input disabled Start. Escape dismissed the preview. Starting with 3,000 + 96 launched Qwen2.5 Coder 7B at 4,096 with llama-server and returned exactly OK. Offline Lock was enabled on a connected machine. This was a browser interaction test against the packaged server, not a native WebView accessibility audit.

All 316 local tests and three Windows main CI jobs passed. The extracted CLI passed the extended eclipse middle task at 13,312 with a simulated 6.4 GiB budget and AppContainer network and user-file checks. The exact 17-package audit and separate Python package installs passed. All five downloads matched staging and all package hashes verified. Unsigned Windows ZIP SHA-256 `bb33f4bcf378c23f25b7f75c32646b6e8c291aeda2d1e4c0696698e48557178e`.

## Studio token counts

Published v0.21.0 at `0ff085d`. On the Windows 11 RTX 5070 Ti, Edge exercised the extracted Studio server with Qwen2.5 Coder 7B and Offline Lock on a connected machine. The preview counted 39 tokens for a new prompt and 152 for a follow-up with two prior messages and one text page. Replaying the actual Studio messages through non-streaming local inference returned matching prompt usage in both cases. The document answer identified 61 tiles. These examples do not validate all templates or retrieval modes.

The first upgrade harness picked the wrong synthetic chat and was corrected to use the saved ID. A candidate let the automatic count arrive during manual entry, producing 3,212,705 instead of 12,705. The final build prevents editing until the count completes. The repeat verified 12,705 exactly, a retained 3,141 override, Auto count restoration, a 4K launch and an OK reply.

Local discovery passed 317 tests before the input timing fix. Six focused tests and Windows source, workspace performance and Python CI passed on the final revision. The exact 17-package audit, AppContainer checks, extended eclipse CLI task and both Python installs passed. Five downloaded assets matched staging and all package checksums verified. Unsigned Windows ZIP SHA-256 `afc09c4e84b1dec88449b2b0b9d63122494b3760e9f41000b7988a262cd676cc`.

## Retrieval-aware Studio counts

Published v0.22.0 at `c061abb`. Edge exercised the packaged desktop server with Qwen2.5 Coder 7B on Windows 11 and an RTX 5070 Ti. The first probe checked the plan before startup completed. The repeat waited for the restored 8K plan. With Offline Lock on and the network connected, the linked folder query counted 156 tokens. The follow-up counted 229 including two prior messages, one document passage, one folder match and one approved memory. Replaying the actual outbound messages through local inference matched both counts. The follow-up contained the selected memory and returned both expected facts, 17 coral samples and 61 tiles. The manual override survived reopening and Auto count restored the retrieved count. A separate manual launch reached 4K and answered OK. These checks cover one synthetic workspace. Changed search results or routing may change usage.

All 317 local tests and three main CI jobs passed. The exact 17-package audit, packaged CLI extended eclipse check, AppContainer isolation and separate Python installs passed. After upload retries, the draft hashes matched before publication. All five downloaded files matched staging and all package checksums verified. Unsigned Windows ZIP SHA-256 `cdacdc9790a0a204071630c5bdf7a8131d84695a98d1f565fe6ed17a7e9a3fc7`.

## Image budgets and routing

Windows 11 RTX 5070 Ti, Qwen2.5-VL 7B Q4_K_M and Q8 projector, both matching catalog SHA-256. With an 8K window, each solid red PNG elicited Red. The text-only template for “Name this color in one word.” counted 26 tokens. Subtracting that baseline from reported usage gives the following incremental counts, including image delimiters.

| Pixels | Added tokens | Pixels | Added tokens |
| --- | ---: | --- | ---: |
| 28×28 | 11 | 560×420 | 302 |
| 56×56 | 11 | 700×1050 | 952 |
| 100×100 | 18 | 1024×768 | 1001 |
| 224×224 | 66 | 1280×720 | 1198 |
| 512×512 | 326 | 1680×1050 | 2090 |
| 1400×1400 | 2118 | 1920×1080 | 2076 |
| 2048×2048 | 2118 | 3840×2160 | 2076 |

These sizes informed the 28-pixel grid estimate. They are calibration data, not independent validation. Extreme shapes, other projectors and changed runtime settings remain unqualified.

In Edge against the packaged Studio server, Automatic previewed vision for a 560×420 PNG while Qwen2.5 Coder 7B remained active. A 3,333-token override survived model selection. Auto count estimated 166 text plus 302 image tokens before routing. Send switched to vision and showed 411 reported prompt tokens, 57 fewer than the preview. With vision loaded, the same fresh request previewed 109 text plus 302 image tokens and reported 411. Offline Lock stayed enabled on a connected PC.

Published v0.23.0 at `2c9315a`. All 318 local tests and three Windows main CI jobs passed. The exact 17-package audit, extended eclipse CLI task, AppContainer checks and both Python package installs passed. All five downloaded assets matched staging and all package checksums verified. Unsigned Windows ZIP SHA-256 `d59db797158568b6b10baa09f3e716ac56bda41d7437cb8f80a5ef7e1c507276`.

## Launch review of v0.23.0

[Stock comparison and raw reports](benchmarks/placement-023.md). The chat and coding screens each ran five pairs. Neither qualified. The published Windows ZIP matched SHA-256 `d59db797158568b6b10baa09f3e716ac56bda41d7437cb8f80a5ef7e1c507276`. Edge exercised the extracted desktop server using fresh settings and copies of the local CUDA runtime and verified 7B GGUF. The first wizard test received a response and saved the default, but the immediate automated chat check timed out. Two repeats waited for wizard dismissal, the second without an added delay. Both saved the choice, received OK and reported 40 prompt tokens. The first timeout remains unexplained. This checks a fresh data directory with preinstalled dependencies on the existing PC. It does not cover downloads, a clean OS or a different GPU.

## Windows model discovery in v0.25.0

On one Windows 11 RTX 5070 Ti PC, upgraded an isolated per-user v0.24.0 installation to v0.25.0. All 80 files matched each corresponding portable archive. Reused an existing runtime and catalog model. Checked the Models screen at 1240 and 430 pixels wide and exercised all five task choices. Offline Lock disabled search. With the lock off, searched Hugging Face and reviewed bartowski/Qwen2.5-0.5B-Instruct-GGUF at revision 41ba88dbac95fed2528c92514c131d73eb5a174b.

The initial source run picked Q4_0 because duplicate hashes suppressed Q4_K_M. After the fix, the installed app suggested and downloaded Q4_K_M. Independently hashed 397,808,192 bytes as SHA-256 6eb923e7d26e9cea28811e1a8e852009b21242fb157b26149d3b188f3a8c8653. With Offline Lock enabled, Qwen2.5 Coder 7B and the downloaded 0.5B model each returned exactly 5 for 2 plus 3 through llama-server with a 4096-token context. These are startup and inference checks on a connected machine. Physical disconnection, additional publishers and other GPUs remain open.

Packaged CLI paired coding run, Qwen2.5 Coder 7B, 8192 context, f16 cache, seed 723. Both policies passed 9/15 strict checks and 5/5 behavior tests with 0/5 unfenced functions. Both missed Signal peaks, Counter resets, Packet runs, Replace once, Missing IDs and Rolling sums. Median latency was 551.3 ms stock and 556.7 ms planned. No speed claim.

## Windows update verification in v0.26.0

Windows 11, RTX 5070 Ti, isolated installation and data profile on a connected PC. 333 source tests passed. Verified a signed test message with Windows CryptoAPI and rejected altered signatures, changed content and a changed staged installer. A deliberately failing startup fixture caused Setup to exit with code 7 before activation. The existing v0.25.0 shortcut was byte-identical and its 80 packaged files still matched.

Since v0.25.0 has no updater, the harness supplied v0.26.0 metadata and local release bytes to the updater with the installed version set to v0.25.0. It verified the real signed checksums, staged the installer and launched Setup. All 80 installed files matched the new ZIP. Config, one chat fixture and three GGUF hashes were unchanged. An initial staging design left an installer in the app directory after uninstall. Moving staging into the profile cache fixed this. A UI check initially read the prior status before the network request finished. Waiting for the completed GitHub response confirmed the live check. Tested enable, disable and Offline Lock controls. Confirmed cleanup on restart and removal of the application folder on uninstall with the chat fixture preserved.

With Offline Lock enabled, Qwen2.5 Coder 7B and Qwen2.5 0.5B returned exactly 5 for 2 plus 3 through the installed desktop at 4096 context. The previous-version Start shortcut targeted the v0.25.0 executable. Running that target against the same profile also returned 5 with the 0.5B model. This is application fallback, with no reversal of data changes. A public automatic upgrade from v0.26.0, post-activation crash recovery, clean-account testing and physical disconnection remain open.

Packaged CLI AppContainer checks blocked network and user files. Paired coding benchmark with Qwen2.5 Coder 7B, 8192 context, f16 cache, seed 723. Each policy passed 9/15 strict and 5/5 behavior checks with 0/5 unfenced functions. Both missed Signal peaks, Counter resets, Packet runs, Replace once, Missing IDs and Rolling sums. Median latency was 540.7 ms stock and 557.1 ms planned.

## Adaptive expert placement in v0.27.0

One Windows 11 RTX 5070 Ti with 16 GiB VRAM. Qwen3-30B-A3B-Q4_K_M.gguf (18,556,686,912 bytes, catalog SHA-256 9f1a24700a339b09c06009b729b5c809e0b64c213b8af5b711b3dbdfd0c5ba48), CUDA llama-server build 13171, executable SHA-256 8f3d4c007ce18d85ceb1258030510c4270a4a6d4cc6273a29ac348d4a580f9a9. Isolated data directory with verified existing model and runtime.

The controlled comparison used **simulated 14 GiB free** for planning, a 1.25 GiB reserve, 16,384 context, FP16 cache, eight CPU threads and a 2,048-token logical batch. All three plans ran on the physical GPU. Temperature zero, thinking off. Each answered the arithmetic, identifier retrieval and exact JSON prompts correctly. Single samples from runtime logs, with no speed claim.

| Plan | GPU expert blocks | Microbatch | GPU model buffer | GPU compute buffer | 1,399-token prompt |
| --- | ---: | ---: | ---: | ---: | ---: |
| v0.26.0 | 27/48 | 2,048 | 10,175.93 MiB | 461.55 MiB | 751 ms |
| v0.27.0 | 28/48 | 1,024 | 10,301.93 MiB | 317.53 MiB | 1,028 ms |
| Retry budget | 24/48 | 2,048 | 9,104.93 MiB | 477.55 MiB | 858 ms |

The GPU KV buffer was 1,536 MiB throughout. The compact plan spent most of its compute-buffer savings on another expert block. Long prompt processing was slower. The retry used an injected allocation ceiling 1 GiB below the failed-plan estimate. The out-of-memory event was simulated in a separate test. No physical out-of-memory event was required.

An initial packaged 32K launch chose native fit after comparing speeds. A sample showed 1,300 MiB free against a 2 GiB reserve. The final version bypasses that comparison for explicit reserves and compact expert placements.

On the final Windows package with the saved native speed results still present, both launches retained the requested FP16 cache and BenchLM placement. At 16,384 context and 1.25 GiB reserve the plan put 28 expert blocks on the GPU. At 32,768 context and 2 GiB reserve it put 21 there. Both used the larger microbatch with live memory readings. NVIDIA free memory sampled after replies was 1,762 and 2,574 MiB respectively. Both returned the correct arithmetic result and exact JSON with Offline Lock enabled on a connected PC. Prompts were only 30 and 33 tokens. These runs verify launch capacity, not full-window accuracy or minimum free memory.

The original CLI quick benchmark timed loading notices at 1 ms and reported 10,000 tokens/s. Those results are invalid. A subsequent incomplete run was rejected. With the final readiness and completion checks, the packaged CLI reported 215 and 273 generated tokens in 2,793.4 and 3,333.8 ms on the two turns. These are raw end-to-end times without a correctness grade. Windows AppContainer blocked network and user files. An isolated v0.26.0 upgrade matched all 80 ZIP entries. The full local suite passed 340 tests.

## Experimental AMD HIP engine in v0.28.0

Windows 11 RTX 5070 Ti test PC. Downloaded the official `llama-b13171-bin-win-rocm-10.0-x64.zip` (316,299,118 bytes), independently verified SHA-256 `75b04c93683dc9c6389e926721102867857aed4e330b74b218badda69c8c64a9`, extracted and ran `--version`. It reported build 13171, commit 88405c1af. The real `--list-devices` probe returned no usable ROCm device on this system. Reused those verified bytes for a staged installation test. Activation was rejected and the previous-engine fixture remained byte-identical. This is a negative installation test on NVIDIA, with no AMD inference measurement.

Synthetic Radeon RX 7900 XT and Radeon 8060S device reports exercised the discrete and shared-memory paths, zero and multiple-device rejection, exact pinned download preview and one-pool memory accounting. The source Studio preview was exercised in Edge in Basic at 1240 pixels and Power at 430 pixels using simulated Radeon hardware. The preview showed 301.6 MiB, the experimental label and AMD runtime prerequisite. These checks do not qualify HIP computation or ROCm driver compatibility.

For the existing CUDA path, copied the installed build 13171 into an isolated profile and independently verified Qwen2.5 Coder 7B Q4_K_M (`509287f78cb4d4cf6b3843734733b914b2c158e43e22a7f4bf5e963800894d3c`). At 4,096 context with FP16 cache, Offline Lock enabled and the network connected, it answered exactly 5 for 2 plus 3, reporting 43 prompt and 2 completion tokens. The first diagnostic expected observed offload at normal log verbosity, which build 13171 omits. A repeat with verbosity 4 recorded 29 offloaded layers and the same answer. HIP launches now request that startup evidence explicitly and reject a reported CPU-only offload. No comparative speed claim.

AMD RX 6000/7000/9000, AI PRO and Ryzen AI Max physical install, inference, sustained memory pressure, cancellation and restart remain outstanding. The dedicated [feature acceptance checklist](WINDOWS-ACCEPTANCE.md) tracks these and adjacent product gaps.

All 345 source tests passed. The audited Windows ZIP included the exact 17-package audit, SHA-256 `88158389d1f038a8ab47d11b454256931bd39b9f86e6be9726552da510c8d667`. The unsigned installer SHA-256 was `ba069ff07370aaa37efefa90d847df2ef2f6cee872ce9704cada65e9dc10391f`. The publisher's existing update key signed the Windows checksums and verification succeeded. Installed v0.27.0 and upgraded to v0.28.0 in an isolated application directory and profile. All 80 ZIP entries matched in both installations. The installed CLI returned 5 at 4,096 context with Offline Lock active (43 prompt and 2 completion tokens), blocked HIP setup over the local API, and passed AppContainer network and user-file isolation. The previous-version shortcut existed and uninstall preserved a synthetic chat fixture. Clean Windows account and physical AMD checks remain open.

Published v0.28.0 at `34dcf1c`. Source Tests, Workspace Performance and Python Release Packages passed on main. Both the wheel and source distribution installed in separate fresh virtual environments and resolved the pinned HIP preview. All seven independently downloaded public release assets matched staging byte for byte, all four package hashes verified and the Windows RSA update signature verified.

## Connect to BenchLM in v0.29.0

On the Windows 11 RTX 5070 Ti, the source connection center accessed Qwen2.5 Coder 7B Q4_K_M (catalog SHA-256 `509287f78cb4d4cf6b3843734733b914b2c158e43e22a7f4bf5e963800894d3c`) through llama-server build 13171 at 4,096 context, FP16 cache and Offline Lock enabled. The test used an isolated profile and an API key, with a connected network. The unloaded-model and incorrect-key checks reported failure. The authenticated model list contained the active model. Chat Completions, Anthropic Messages and OpenAI Responses each completed the synthetic arithmetic prompt with the expected reply, 5. A separate external Responses request with a synthetic client identifier was detected by endpoint, model and completion status. This is genuine local inference through all three protocols, with synthetic external identity in that specific check.

Reviewed desktop and narrow Edge screenshots in Basic (1240 px) and Power (430 px). Checked the client selector, copyable settings, key placeholder, activity and external-response check. The initial narrow harness attempted to change modes through the settings control on the authenticated profile and timed out when the view returned to chat. Repeated visual review via the Power renderer with the connection view explicitly reopened. Full authenticated settings-mode switching remains outside this check. Source tests passed 347 cases. Current VS Code, Continue, OpenCode and Open WebUI configuration formats follow the linked client documentation. Physical client qualification remains separate from API verification.

Published v0.29.0 at `6aee652`. All three Windows main CI workflows passed. The exact 17-package Windows audit and AppContainer isolation passed. The unsigned Windows ZIP SHA-256 is `6e3e94b05e8dede32dc304d82b3dae7fb9cc82a158f6b92e1dfa5c7d33b02410` and the installer SHA-256 is `2f3fdb0b27005acdb3dad7716f0efe1c87e0c963307a7cd131c7e16af14e656c`. The first signing attempt found the existing local v0.28.0 signature in shared staging. Signed the newly built checksums in a separate release directory and verified them with the existing publisher key. No published asset was replaced.

An isolated v0.28.0-to-v0.29.0 installer upgrade matched all 80 ZIP entries for each version. At 8,192 context the installed CLI answered 5 for 2 plus 3 (43 prompt and 2 completion tokens) and Offline Lock blocked HIP setup. The generated OpenCode 1 configuration was used with the actual OpenCode 1.19.6 executable, separate client data and tools denied. It returned exactly 391 for 17 × 23 and the local API recorded a successful Chat Completions request with zero tool calls. No coding-task reliability or unsupported client-version claim. The uninstall retained the test chat. In Edge against the packaged CLI server, the authenticated Chat Completions test passed and the Basic and Power layouts were reviewed at 1240 and 430 pixels. The public wheel and source distribution installed in separate fresh virtual environments and generated the new connection snippets. All seven independently downloaded public release assets matched staging byte for byte, all four package hashes and the RSA update signature verified.

## Live resource monitor in v0.30.0

Windows 11, AMD Ryzen 7 7800X3D, 63.1 GiB RAM, RTX 5070 Ti 16 GiB. Source build in an isolated profile reusing the verified llama-server build 13171 and Qwen2.5 Coder 7B Q4_K_M (`509287f78cb4d4cf6b3843734733b914b2c158e43e22a7f4bf5e963800894d3c`) at 8,192 context with FP16 cache. All readings below are physical measurements on this PC.

**Sources.** CPU load and dedicated/shared GPU memory per adapter and per process come from Windows performance counters. NVIDIA load, VRAM, temperature and power come from the driver's NVML library. Context, prompt progress and decoding come from llama-server `/slots`, which build 13171 serves without extra launch flags. `/metrics` requires `--metrics` and is not used, so launch commands are unchanged. Prompt speed is taken from the engine's per-request timing.

**Agreement.** Under generation, NVML reported 94–95% GPU load and the Windows engine counters 93.3–94.1% on the same adapter. Windows dedicated usage read 0.29 GiB below NVML throughout. With the model loaded, the engine process held 4.87 GiB dedicated and 0.11 GiB shared GPU memory. Six concurrent streamed requests produced the waiting-request note and context, phase and per-request prompt speeds (median 297 tok/s) and generation speeds (median 148.4 tok/s). AMD, Intel and integrated-GPU readings rely on the same Windows counters but were not physically tested.

**Overhead.** A sample took 1.8 ms with no model loaded and a median of 13–19 ms with the engine loaded, mostly waiting on `/slots`. Over 60 s, BenchLM used 0.078% of one core with the monitor polled every 2 s and 0.052% with the sampler stopped. The previous 3 s hardware refresh used 0.102% plus an `nvidia-smi` child process per refresh. The status bar now reads the live sample, and the full hardware scan runs every 15 s.

**Generation impact.** 512-token temperature-0 replies with the sampler on and off, alternating order. The first full-stack design always rested the GPU 34 s before the sampler-off runs and showed a 1.7–2.2% gap (two runs of 6 and 8 pairs). With equal 31–34 s rest before both conditions, the medians were 154.6 and 155.5 tok/s and the median paired difference was +0.1 tok/s, within a run-to-run range of 149.7–157.7 tok/s. Separate direct engine tests found no difference from `/slots` polling every 2 s (156.06 vs 155.96 tok/s, 8 pairs), NVML (155.92 vs 155.90) or Windows counters (155.92 vs 155.92). These short runs cannot exclude an effect below about 1%.

**Interface.** Reviewed in Edge at 1024 px in light and dark themes and at 430 px in Power. No horizontal overflow. Keyboard focus stays on a chart across refreshes. Arrow, Home and End keys move the reading, and leaving the chart clears it. Light-theme series colors were validated for color-vision separation. The orange series falls below 3:1 contrast on white, so charts carry direct end labels and data tables. Missing sensors were exercised with simulated counter and driver failures in tests, which return unavailable readings and no warnings. No screen reader review yet.

Published v0.30.0 at `b731952`. All three Windows main CI workflows passed and 368 source tests passed locally. The existing build environment was used without reinstalling packages and the exact 17-package Windows audit passed. The installer was built with Inno Setup 6.7.3 from its official release (Authenticode valid). The unsigned Windows ZIP SHA-256 is `25b567e9f865212887f50de6f230e3033100eab2dc4097894fc77f82f5dfe8fd` and the installer SHA-256 is `284525de3b2eb12a48e39f257780c7264c6f0868977b5ace2b8d1d10a0f1e6ee`. The checksums were signed in a separate release directory with the existing publisher key and verified by the client verification code, which rejected a modified copy.

An isolated v0.29.0-to-v0.30.0 installer upgrade matched all 80 ZIP entries for each version, with current and previous-version shortcuts. At 8,192 context with Offline Lock enabled, the installed CLI server answered 5 for 2 plus 3 (43 prompt and 2 completion tokens). Its monitor reported 4.87 GiB dedicated and 0.11 GiB shared engine GPU memory, context and NVIDIA sensors, and the Monitor page rendered in Edge. The extracted ZIP passed AppContainer start, network and user-file isolation. Uninstall removed the program files and shortcuts and kept the test chat. The CI wheel and source distribution installed in separate fresh virtual environments with the monitor assets. All seven independently downloaded public release assets matched staging byte for byte, all four package hashes and the RSA update signature verified.

## Parallel requests in v0.31.0

Same PC, engine build, model and isolated profile as the live monitor measurements, at 8,192 context per slot with FP16 cache. All readings below are physical measurements on this PC. Replies are temperature 0.

**Engine slots.** Direct llama-server runs, three single 512-token replies and three rounds of concurrent fixed-length replies per setting:

| Slots | Added engine VRAM | One reply | Concurrent replies | Combined generation | Time for the round |
| --- | --- | --- | --- | --- | --- |
| 1 | 4,966 MiB | 156.1 tok/s | 2 (second waits) | 155.5 tok/s | 6.59 s |
| 2, separate caches | 5,446 MiB | 155.4 tok/s | 2 | 290.3 tok/s | 3.53 s |
| 2, one shared cache | 4,990 MiB | 153.5 tok/s | 2 | 294.8 tok/s | 3.47 s |
| 4, separate caches | 6,391 MiB | 156.7 tok/s | 4 | 541.0 tok/s | 3.79 s |

A shared cache uses less memory, but one long conversation can then take context from another. BenchLM gives each slot its own full context instead.

**Through BenchLM.** With Parallel requests on Auto, BenchLM chose two slots for this model. Two 400-token replies sent together finished in 2.78 s, against 2.67–2.69 s for one reply alone (287.6 tok/s combined). With one slot, the same pair finished at 2.57 s and 5.14 s (155.7 tok/s combined). The engine held 5.31 GiB dedicated GPU memory with two slots and 4.87 GiB with one. The planner estimated the difference as 0.44 GiB, which matches the measurement.

**Queue and cancellation.** With both slots busy, one client sent four requests and a second client sent one 0.4 s later. The second client's request started next, ahead of the first client's remaining two. One client sending 20 requests at once had 18 served and 2 refused with HTTP 429 and `Retry-After: 1`, the 16-request limit for one client. A streaming client that disconnected after 20 chunks stopped only its own reply; the other reply completed. Cancelling a running streamed request from the requests list stopped it after 596–612 characters, and it was recorded as cancelled. Testing found that a cancelled or disconnected non-streamed request still ran to the end at the engine. Those requests now hold their engine connection like streamed ones: a cancel returned `cancelled` 3.05 s after the request started and freed its slot, and a client that disconnected freed its slot within 3 s. Clearing the prompt cache erased both idle slots. The list now updates rows in place, so a Cancel click is not lost when the list refreshes.

**Independent conversations.** Two different conversations sent together returned the same text as each sent alone. Repeating one request, streamed or not, returned identical text when the engine's cached prompt was in the same state. After the cache was cleared, the same request returned different but consistent wording. This also happens with one slot, so comparisons should note whether the prompt was cached.

**Planning fix.** Starting the server with `--gguf` and no model name previously labelled and planned the file as the first catalog model. On this PC, that planned a 7B file as the 1.5B model and underestimated its cache memory by half. A named model is now used only with its own file, and other files are planned from their own GGUF metadata.

**System stability.** This PC stopped responding about 90 seconds after an earlier build of this release started the app with two slots, and was restarted. Windows recorded no blue screen, crash dump, GPU driver reset or hardware error. Windows had recorded similar unclean shutdowns on this PC in August and November, before this work. All later live runs used a separate sensor log written every second. They completed with at least 45 GiB of RAM available, at most 7.2 of 15.9 GiB VRAM in use and at most 65 °C on the GPU. The cause of the hang is not established.

Published v0.31.0 at `3fd5f07`. All three Windows main CI workflows passed there, and 382 source tests passed locally. The Windows executables were built from `df2e9e4`, which differs from the tag only in a test file. The existing build environment was used without reinstalling packages, and the exact 17-package Windows audit passed. The unsigned Windows ZIP SHA-256 is `f806fbb3c298e9985aec0c3af7305986a2294ce7caafd90526204e78206d2006` and the installer SHA-256 is `d31d408f2060eb4f2d20f74e91dffec044aee42d3b5a8de727da331f46ed6a39`. The checksums were signed with the existing publisher key and verified by the client verification code, which rejected a modified copy.

An isolated v0.30.0-to-v0.31.0 installer upgrade matched all 80 ZIP entries for each version, with current and previous-version shortcuts. With Offline Lock enabled, the installed CLI server chose two slots for the 7B model, answered 5 for 2 plus 3 (43 prompt and 2 completion tokens), ran two requests at once, and the Monitor page showed the requests list and setting. The extracted ZIP passed AppContainer start, network and user-file isolation. Uninstall removed the program files, shortcuts and uninstall entry, and kept the test chat. The CI wheel installed in a fresh virtual environment with the scheduler and requests panel. The source distribution's 81 package files matched the wheel byte for byte. All seven independently downloaded public release assets matched staging byte for byte, all four package hashes and the RSA update signature verified.

## Acceleration check in v0.32.0

Same Windows 11 PC: Ryzen 7 7800X3D with its integrated AMD Radeon (driver 31.0.22044.1), GeForce RTX 5070 Ti 16 GiB (driver 32.0.16.1088) and 63.1 GiB RAM. Engines were the installed CUDA 12.4 build 13171 and the official `llama-b13171-bin-win-vulkan-x64.zip` (39,010,051 bytes, SHA-256 `71436f810fce3195ce5f90603184cc14da31f5401c60d1624ef8c723ff74a0cd`, verified independently and again by the BenchLM installer). Model: Qwen2.5 Coder 7B Instruct Q4_K_M at 2,048 context, one slot, FP16 cache. Every reading is a physical measurement from the engine's own timings. Each check ran under a resource watchdog. Readings from the check started in the app:

| Device | Engine | Layers on the device | 17 + 25 | Prompt (451 tokens) | Generation (128 tokens) | Compared with the CPU |
| --- | --- | --- | --- | --- | --- | --- |
| RTX 5070 Ti (CUDA0) | CUDA | 29 of 29 | 42 | 6,664.6 tok/s | 147.4 tok/s | 12.7× |
| RTX 5070 Ti (Vulkan0) | Vulkan | 29 of 29 | 42 | 5,467.9 tok/s | 146.4 tok/s | 12.6× |
| Integrated Radeon (Vulkan1) | Vulkan | 29 of 29 | 42 | 35.7 tok/s | 3.7 tok/s | 0.3× |
| CPU, 8 threads | CUDA build, `--device none` | 0 | 42 | 116.5 tok/s | 11.6 tok/s | — |

All four were verified. The integrated Radeon placed the 4,168 MiB of model weights in shared memory, and BenchLM flags it as slower than the CPU for this model. An earlier run from the terminal gave the same results to within 3% (151.3, 149.3, 3.7 and 11.4 tok/s generation). These numbers describe one small model on one PC. They are not a ranking of GPU families.

**Placement evidence.** Build 13171 prints layer placement and per-device buffer sizes only at log level 4. At the default level, the first run had no placement evidence and the check correctly refused to verify any GPU. Checks now request level 4. A GPU without placement evidence is never reported as verified.

**Engine folder.** With the Vulkan folder as the working directory, the CUDA engine also listed the Vulkan devices. ggml loads backend libraries from the working directory as well as the engine folder. Every BenchLM engine start, version check and device probe now runs from the engine's own folder, so it loads only that engine's backends.

**Cancel.** Cancelling one second into a check stopped it within one second and kept the four earlier results. A cancelled check is never saved.

Remaining: discrete Radeon with HIP and Vulkan, Ryzen AI Max shared memory, Intel Arc, 4–8 GiB NVIDIA cards, larger models and longer contexts. No lower-memory or non-NVIDIA discrete result is claimed.

Published v0.32.0 at `3a4f844`. Source Tests, Workspace Performance and Python Release Packages passed there, and 393 source tests passed locally. The existing build environment was used without reinstalling packages, and the exact 17-package Windows audit passed. The unsigned Windows ZIP SHA-256 is `5790803a2bff120e3227b7ca2ea892aac249ddb5912d8caefa2ceced66d9e833` and the installer SHA-256 is `fff927070694a5d2aa1a88da2d70a1370f5600e0aafe7e2126e11cc357cb2b75`. The checksums were signed with the existing publisher key and verified by the client verification code, which rejected a modified copy.

An isolated v0.31.0-to-v0.32.0 installer upgrade matched all 80 ZIP entries for each version, with current and previous-version shortcuts. With Offline Lock enabled, the installed CLI refused the Vulkan engine download and repeated all four device checks (151.2, 149.9, 3.6 and 11.6 tok/s generation, all verified). The extracted ZIP passed AppContainer start, network and user-file isolation. Uninstall removed the program files, shortcuts and uninstall entry, and kept the test chat. The CI wheel installed in a fresh virtual environment, and the source distribution's 82 package files matched the wheel byte for byte. Two release uploads failed with a TLS error on the ZIP and left no release or tag. The assets were then uploaded to a draft one at a time and compared byte for byte before publishing. All seven public release assets matched staging byte for byte after publication, all four package hashes and the RSA update signature verified.

## Model discovery in v0.33.0

Same PC, engine build 13171 (CUDA 12.4) and RTX 5070 Ti. Every reading below is a physical measurement on this PC, at temperature 0, with 256-token fixed-length replies timed by the engine. Each run used an isolated profile under a resource watchdog.

**Split GGUF files.** llama.cpp's own `llama-gguf-split` split two local models. Later parts carry only split metadata, with no architecture. Before this release, BenchLM listed each later part as a separate model. The models folder now lists a split model once, by its first part, with the total size, and hides it until every part is present.

| Model | Parts | Planned placement | 17 + 25 | Generation, three replies |
| --- | --- | --- | --- | --- |
| Qwen2.5 Coder 7B Q4_K_M, 8,192 context | 3 | Full GPU | 42 | 156.3 tok/s (one reply) |
| Qwen3 30B A3B Q4_K_M, single file, 16,384 context | 1 | MoE hybrid, 14.25 GiB GPU | 42 | 89.8, 88.6, 92.6 tok/s |
| The same model split | 4 | MoE hybrid, 14.25 GiB GPU | 42 | 89.9, 87.4, 91.2 tok/s |

The split MoE gave the same per-layer expert sizes as the single file (17,553,162,240 bytes in 48 layers), so adaptive expert placement plans it identically. Speed matched within run-to-run variation.

**Hugging Face downloads.** Each file was the review's recommended pick for this PC (13.7 GiB usable GPU memory after reserves). Each was downloaded through `benchlm discover --download recommended`, pinned to the listed revision and checked against the publisher's SHA-256. Each then ran with BenchLM's automatic plan at 8,192 context:

| Repository, revision | File | Architecture | 17 + 25 | Generation, three replies |
| --- | --- | --- | --- | --- |
| unsloth/gemma-3-1b-it-GGUF, `f0b45be0aac4` | Q6_K, 0.94 GiB | gemma3 | 42 | 345.3, 342.3, 342.6 tok/s |
| unsloth/Qwen3-1.7B-GGUF, `d7f544eead69` | Q6_K, 1.32 GiB | qwen3 | 42 | 368.7, 375.1, 376.3 tok/s |
| bartowski/Llama-3.2-1B-Instruct-GGUF, `067b946cf014` | Q6_K, 0.95 GiB | llama | 42 | 526.3, 528.7, 524.0 tok/s |
| unsloth/gpt-oss-20b-GGUF, `d449b42d93e1` | Q6_K, 11.21 GiB | gpt-oss | 42 | 225.8, 225.7, 225.0 tok/s |

All four ran fully on the GPU. For gpt-oss the plan estimated 12.31 GiB. The GPU showed 13.05 GiB in use, including about 1.1 GiB used by the desktop when idle. Each download's source record and the Models page listed the repository, revision, license and checked SHA-256. These four architectures and the catalog's Qwen 2 and Qwen 3 MoE are now labelled tested. One model was run for each architecture, except Qwen 2.

**Recommendation.** For the same repositories, with 13.7 GiB usable GPU memory, the review picked Q4_K_M for Qwen3 30B A3B and Qwen3 32B, which then run partly from RAM, rather than a 2- or 3-bit file that would fit on the GPU. With a simulated 6 GiB GPU and 14 GiB RAM it picked IQ4_XS for Qwen3 30B A3B and Q3_K_M, labelled lower accuracy, for Qwen3 32B. Simulated rows are planning results only.

Not tested: a real multi-part download from the Hub. Split sets on the Hub were reviewed from live metadata, for example the 2-part Q6_K and Q5_K_M sets in `bartowski/Llama-3.3-70B-Instruct-GGUF`. The per-part download and checks are covered by unit tests. The split runtime was tested with local split files.

Published v0.33.0 at `1400a6f`. Source Tests, Workspace Performance and Python Release Packages passed there, and 403 source tests passed locally. The first CI run at `dc366f8` failed one new test, because the runner's temporary folder has a short 8.3 name. The fix changed only that test. The Windows executables were built from `dc366f8`, which differs from the tag only in that test file. The existing build environment was used without reinstalling packages, and the exact 17-package Windows audit passed. The unsigned Windows ZIP SHA-256 is `91069b8ae9a3e416896ebed193f28b95ac0658fb2428d994b91ec968717ab578` and the installer SHA-256 is `e79b7eda9308ed6b1d391cbe484abe4e8b9e53e8ddaa3bc21969ed43f45559b2`. The checksums were signed with the existing publisher key and verified by the client verification code, which rejected a modified copy.

An isolated v0.32.0-to-v0.33.0 installer upgrade matched all 80 ZIP entries for each version, with current and previous-version shortcuts. With Offline Lock enabled, the installed CLI refused Hugging Face search and answered 42 with the 7B model at 156.2 tok/s. Without the lock it reviewed the 70B repository's split sets from live metadata. Models downloaded before this release showed "Source not recorded". The extracted ZIP passed AppContainer start, network and user-file isolation. Uninstall removed the program files, shortcuts and uninstall entry, and kept the test chat. The Python packages were rebuilt at the tag. Their package files matched the earlier build and each other byte for byte, and the wheel installed in a fresh virtual environment. All seven public release assets were uploaded to a draft, compared byte for byte with staging, published, and compared again after download. All four package hashes and the RSA update signature verified. The test models (split copies and the four Hugging Face downloads, about 37 GiB) were deleted after testing.

## Settings in effect in v0.34.0

The engine status now carries the exact `llama-server` command that is running, recorded at launch and after a placement swap, and each setting it contains labelled *Full quality*, *Wording may vary* or *Reduced precision*. Studio's Model settings, `benchlm-cli status` and `benchlm-cli plan` show the list. The Monitor's command box shows the running command and falls back to the plan only before launch. The default profile is now **Quality (lossless)**.

A code review before the change checked what BenchLM sends to the engine. The Quality profile uses FP16 cache with every layer and expert. OpenAI-format requests reach the engine with their own sampling settings, and BenchLM adds only `cache_prompt`, the engine's default. The Anthropic adapter translates fields and disables thinking only when the client asks. Studio chat sends no temperature or reply cap and adds the selected assistant style and, with sources attached, citation instructions. Context shifting is off in engine build b13171, so over-long prompts are rejected instead of cut. Every production planner call passes the saved profile, so no automatic plan picks a quantized cache on its own.

Two display bugs were reproduced on the RTX 5070 Ti with Qwen 2.5 Coder 7B started from its file, and are fixed. The Monitor showed "—" for the active command, and the toolbar and settings panel named Qwen 2.5 Coder 1.5B, the first catalog entry, because the running model's file ID did not match its catalog ID. Studio now matches the running model by file path. After the fix the same launch showed the 7B, a *Running* command with `-np 2`, and eight labelled settings: FP16 cache, flash attention, all layers on the GPU, threads, chat template and context as full quality, and two parallel requests and prompt-cache reuse as wording may vary.

Published v0.34.0 at `443f701`. Source Tests, Workspace Performance and Python Release Packages passed there, and 409 source tests passed locally. An isolated v0.33.0-to-v0.34.0 installer upgrade matched all 80 ZIP entries for v0.34.0, with current and previous-version shortcuts. The installed `benchlm-cli status` showed the running command and settings, the installed app answered 17+25 correctly, the sandbox check passed and the uninstaller removed the scratch installation. All seven published files matched the local build byte for byte, and the signed checksum file verified. SHA-256: ZIP `7df5ba68346c223fac85e871ee69cf0a5a45f317d7eb6e2d1910d03bf7ad62d3`, installer `33cfe5faa044d12e9341437ad32591eb15390d60d94e858926c0b3a77b0c3d9d`, wheel `de99624464447c43410156a56f492ecf60b6b9e3d68426296d914603982eb953`, sdist `6b04c6e2270081c11bead21d99fdcb11abef3876f24c0a4f1e94686ba5d2cb6a`.

## Own files, pinned downloads and reasoning in v0.35.0

**Tensor formats.** The pinned engine (b13171, `88405c1af`) defines ggml types 40–43: NVFP4, Q1_0, Q2_0 and F8_E4M3. BenchLM's pre-launch check did not know them and refused such files as an unrecognized format. Block sizes were taken from that commit's `ggml.c` and `ggml-common.h`: NVFP4 is 36 bytes per 64 values, Q1_0 18 per 128, Q2_0 18 per 64 and F8_E4M3 1 per value. Matching file types 39–42 come from `llama.h`. Tests write a GGUF of each type and check that it passes, with the right label and a complete-file check. A tensor type newer than the list is now a warning that the memory estimate leaves those tensors out, and the engine decides. Hub discovery lists NVFP4, MXFP4, F8_E4M3, Q1_0 and Q2_0 files, and the 1- and 2-bit ones are marked lower accuracy. No NVFP4 model was run on this PC.

**Catalog pins.** Catalog downloads had used `resolve/main` with fixed SHA-256 values, so a later upstream re-upload would have failed the check after a full download. On December 18 all 15 catalog files matched the live Hub. Each of the 12 entries now records the commit those hashes were checked against, and the license from the model card. A pinned URL resolved (HTTP 302). Catalog source records now carry that revision and license instead of `main`. A remaining mismatch is reported as damage in transit.

**Temporary folders.** The one-file executables unpack to `%TEMP%\_MEI…`. On this PC, closing the desktop window and normal CLI exits removed their folders. 94 BenchLM folders (3.3 GB) remained from force-stopped test runs between December 14 and 18. Startup now renames and deletes BenchLM's own folders that are at least 10 minutes old. Windows refuses to rename a folder whose DLLs a running copy has loaded, so folders in use are skipped. The uninstaller does the same. Tests cover stale, current, fresh, foreign and in-use folders. The packaged desktop build removed 74 of the 94 folders on first start. The other 20 were empty folder trees left by interrupted cleanups, which the sweep now also removes; a re-run cleared them. Another application's extraction folder was left alone.

**Reasoning.** BenchLM leaves the engine's reasoning default (`--reasoning-budget -1`, unrestricted) unless the user chooses **Off** (`--reasoning off`) or a 1,024, 4,096 or 16,384 token cap. The choice is global and saved, applies at the next model start, and appears in the settings list as *Can change answers*. Qwen3 30B-A3B Q4_K_M on the RTX 5070 Ti was asked a long counting question at temperature 0 with a 3,000-token reply cap:

| Setting | Reasoning tokens | Finish |
| --- | ---: | --- |
| Model default | 2,998 | Reply cap reached while still thinking |
| 1,024 cap | 1,023 | Reply cap reached; the model kept working in the visible answer |
| Off | 0 | Stopped after a 1,990-token answer |

One prompt per setting. The answers were not graded. The matched hardware benchmark always runs with the model default.

Published v0.35.0 at `e8b54e1`. Source Tests, Workspace Performance and Python Release Packages passed there, and 421 source tests passed locally. An isolated v0.34.0-to-v0.35.0 installer upgrade matched all 80 ZIP entries for each version, with current and previous-version shortcuts. The installed CLI showed unrestricted reasoning in `plan` and `status`, the installed app answered 17+25 correctly, and the sandbox check passed. The installed app was then force-stopped, which left an extraction folder in `%TEMP%`, and the uninstaller removed that folder with the scratch installation and shortcuts. All seven published files matched the local build byte for byte, and the signed checksum file verified. SHA-256: ZIP `ff1784fd3b2f143f4cfc684225fa0eaf8b679145621dc46c57cc93c729e2f2ed`, installer `4359d9b1850bd8608918496eaf9dcd2daebc97f0506d8fa5ab8f2818dca53101`, wheel `2df4f650f3f8724d494946ad2bb37c049e942f04501935a62760156e63f44aff`, sdist `a5dcbecf66c05bfbd945f50e966db99d8aa27116d16c16fcc15028a6edf75a1b`.

## Benchmark check after updates

Shipped in v0.36.0. Benchmark My PC now finds the newest saved run of the same setup made on a different BenchLM version or engine build and shows both results side by side. The same setup means the same PC, model file (SHA-256), context, cache, preset, GPU reserve and test length. Settings BenchLM chooses itself, such as GPU layers, placement and threads, are listed when they differ but are not required to match, because a placement change is one of the things an update can cause. A run counts as slower when generation speed drops at least 10%, the first token takes at least 25% and 100 ms longer, loading takes at least 50% and 2 s longer, or fewer chat checks pass. Studio offers the check once after a version or engine change, and `benchlm-cli update-check` prints it for every benchmarked setup, exiting 2 on a slowdown. Unit tests cover matching, thresholds and the pending list.

Measured on the test PC (RTX 5070 Ti, engine b13171) with Qwen 2.5 Coder 7B, one quick baseline each in a scratch profile: the published v0.35.0 build gave 155.73 tok/s, 27.7 ms to first token and 2.33 s to load; the 0.36.0 source gave 155.63 tok/s, 26.6 ms and 2.31 s. The check reported "About the same", with no planner changes. Both runs passed 1 of 2 chat checks, which matches between versions, so the check did not flag it. A slowdown was not produced on real hardware, so the slower path is covered only by unit tests.

## Faster prompts and safer GPU headroom for MoE in v0.36.0

The goal was to use spare GPU memory for more Qwen3 30B-A3B experts. Measurements on the test PC (RTX 5070 Ti 16 GiB, Ryzen 7 7800X3D, 63 GiB RAM, engine b13171, 16K context, FP16 cache) found no spare memory and two other problems, both fixed.

**No spare memory inside a budget.** At the 12 GiB budget the planner estimated 7.76 GiB and the engine used 8.11 GiB, including about 0.3 GiB of driver context. llama.cpp's own fit kept 13 whole expert blocks on the GPU and BenchLM kept 15. Choosing the smaller blocks first also fitted only 15. In three alternating rounds, BenchLM's layout had the fastest 12K-prompt generation (44.2 tok/s median, against 43.3 for llama.cpp's fit and 42.8 for the fit's layout applied by hand). An earlier single run that showed the fit 4% ahead did not replicate.

**Windows spills past a full card silently.** On the whole 16 GiB card, each extra expert block raised generation about 5%. But when less than about 0.5 GiB stayed free, Windows moved allocations into shared system memory and prompt processing fell from about 4,400 to 210–1,350 tok/s, with no error. The v0.35.0 default, which aimed to keep 0.5 GiB free, ended with 0.56 GiB free and spilled in 2 of 6 measured launches (prefill 760–1,338 tok/s). BenchLM now aims to keep 0.9 GiB free. Through BenchLM's own engine over two rounds, that kept 33 instead of 35 blocks on the GPU, left 0.98–0.99 GiB free and never spilled. Generation was 4–5% slower than an unspilled v0.35.0 launch (84.2 against 88.8 tok/s on short prompts).

**Experts in RAM load into pinned memory.** BenchLM memory-mapped the model file, so the GPU read RAM-resident experts through pageable memory during prompt processing. When at least 4 GiB of RAM (or 15% of total RAM, if larger) stays free afterwards, BenchLM now starts CUDA MoE models with `--load-mode none`, which copies those experts into pinned memory. The same expert blocks stay in the same places. Through BenchLM's engine, two launches each:

| Budget | Mapped prefill (12K prompt) | Pinned prefill | Generation, short / 12K |
| --- | ---: | ---: | --- |
| 8 GiB | 2,741 tok/s | 3,670 tok/s (+34%) | 42.9 → 44.0 / 41.4 → 42.0 |
| 12 GiB | 2,744 tok/s | 3,826 tok/s (+39%) | 45.8 → 47.1 / 44.5 → 43.7 |
| 16 GiB (0.9 GiB margin) | 4,288 tok/s | 5,142 tok/s (+20%) | 84.2 → 84.6 / 76.1 → 74.5 |

At temperature 0, three prompts (code, prose and a 300-function file) produced identical 300-token answers memory-mapped and pinned at the 12 GiB budget. Generation differences are within run-to-run variation. One 12K run in each of several arms, mapped and pinned alike, fell to 55–60 tok/s once. On the whole card, pinned loading raised RAM use by 5.4 GiB where memory-mapping raised it by 13.8 GiB. Adding `--no-host` slowed prompt processing about ninefold and is not used. If a pinned launch fails to start, BenchLM retries that model memory-mapped. Model settings lists the mode as **Model loading: Copied into RAM**, labelled full quality. The 8–12 GiB comparison tool keeps llama.cpp's default memory-mapped loading in its llama.cpp arm.

Measurement caveats: an Ollama engine loaded on the same GPU during one exploratory round, and that round was excluded. Load times were measured with the model file already in the Windows file cache. Physical 8 and 12 GiB cards were not tested.

Published v0.36.0 at `55cdff8`. Source Tests, Workspace Performance and Python Release Packages passed there, and 431 source tests passed locally. An isolated v0.35.0-to-v0.36.0 installer upgrade matched all 80 ZIP entries for each version, with current and previous-version shortcuts. The installed CLI reported 0.36.0, `plan` for Qwen3 30B-A3B listed **Model loading: Copied into RAM** and a correctly rendered Placement separator, `update-check` ran, the sandbox check passed and the installed app answered 17+25 correctly. Uninstalling removed the scratch installation, its shortcuts and its temporary extraction folders. All seven published files matched the local build byte for byte, and the signed checksum file verified while a tampered copy was rejected. SHA-256: ZIP `5c3fc69067663ce4b5ab514acf8c707a6a546afd7c69c7176f50c37e916927df`, installer `f6a9c44e14140d76cbbde4a7b3447b3b5a0883d76016eb2985f54f3757f80cc6`, wheel `cf8610a3cc43e2c2db38c6f0878deb6cb1e36aa05cfe592cbd65863c25e4397a`, sdist `6c25b2841c99fca24ff44494a661c594b737045416bd47affeb938ade4ac6772`.

## Spill warnings in v0.36.1

Experts that v0.36.0 copies into pinned RAM are mapped for the GPU, so Windows counts them as the engine's shared GPU memory. The monitor warned about a spill at 1 GiB of shared memory, so it raised a false warning on every pinned launch. The 12 GiB-budget launches used 11.73 GiB of shared memory. Across the seven verification launches, shared memory beyond the pinned experts was 0.20–0.21 GiB whenever prompts ran at normal speed, mapped or pinned. It was 0.26 GiB in the one launch that spilled and processed prompts at 1,315–1,338 tok/s instead of about 4,300. In the earlier layout tests, it was 0.44–0.52 GiB in a launch that processed prompts at 211 tok/s. Shared-memory size therefore cannot separate a small but costly spill from normal use. Dedicated GPU use did: every spilled launch had 96.5–97.9% of the card in use, and every launch with v0.36.0's 0.9 GiB margin stayed at 93.8%.

v0.36.1 subtracts the planned pinned experts before applying the 1 GiB spill threshold, and the GPU-memory-full warning (95% or more) now explains that Windows may move model data into slower shared memory. In a live launch of Qwen3 30B-A3B with experts copied into RAM, the monitor reported 5.71 GiB of pinned experts and 5.91 GiB of engine shared memory, and raised no warnings. Automatic restart after a spill is not included. The only reliable signal is a nearly full card, and restarting on it would reload the model mid-session.

Published v0.36.1 at `8b5f228`, which changed only the README after `6151d64`. Source Tests, Workspace Performance and Python Release Packages passed at `6151d64`, Python Release Packages passed at `8b5f228`, and 432 source tests passed locally. An isolated v0.36.0-to-v0.36.1 installer upgrade matched all 80 ZIP entries for each version, with current and previous-version shortcuts. The installed CLI reported 0.36.1, the sandbox check passed, the installed app answered 17+25 correctly, and uninstalling removed the scratch installation, its shortcuts and its temporary extraction folders. All seven published files matched the local build byte for byte, and the signed checksum file verified while a tampered copy was rejected. SHA-256: ZIP `b404eb5eb2c7e90daa6a99addfd61c66ca55e0e2051e635c601e9afaf7290285`, installer `b4bb3d4d65f57eba907ea1e0e60986c16db8adfacc7828e041372df153267ede`, wheel `82c8040977522271d4bac553565786f6e8ff90f555dd4847fb33e80a0eb3dd1c`, sdist `26301fca6976c607a78dabff495199aa2740f6ea13f3ea9aff8c0486170f07fe`.

## Speculative decoding in v0.37.0

Engine b13171 offers draft-model and draft-free speculative decoding. A draft model must share the main model's tokenizer and needs a separate download, so v0.37.0 evaluated the draft-free modes, which propose tokens from n-grams already in the conversation. Each mode was launched with BenchLM's own plan for a 16K context on an RTX 5070 Ti, then given three temperature-0 tasks of up to 700 tokens with prompt caching off: return `benchlm/update_check.py` with one function renamed ("edit"), write an LRU cache with five tests ("new code"), and explain hash maps in about 300 words ("prose"). There were two rounds, the second in reverse order. Speeds are the engine's own generation timings, as medians. Every run of a given mode and task produced the same text in both rounds.

| Model | Mode | Edit | New code | Prose | Same text as normal decoding |
| --- | --- | ---: | ---: | ---: | --- |
| Qwen 2.5 Coder 7B | off | 147.6 | 154.0 | 154.3 | — |
| | ngram-simple | 1,200.3 (+713%) | 153.2 | 152.3 | all tasks |
| | **ngram-map-k** | 1,250.1 (+747%) | 155.2 | 153.9 | all tasks |
| | ngram-mod | 883.5 (+499%) | 155.8 | 153.7 | all tasks |
| | ngram-cache | 605.7 (+310%) | 155.4 | 140.5 (−9%) | edit only |
| Qwen 3 30B-A3B | off | 81.1 | 83.8 | 82.0 | — |
| | ngram-simple | 286.9 (+254%) | 78.3 (−7%) | 83.7 | edit, prose |
| | **ngram-map-k** | 285.6 (+252%) | 80.7 (−4%) | 83.7 | edit, prose |
| | ngram-mod | 269.6 (+233%) | 81.8 (−2%) | 82.3 | edit, prose |

The engine accepted 649 of 701 proposed tokens in every edit run except ngram-mod (616 of 706) and ngram-cache (585 of 700). On the 30B model's new-code task, all three modes changed the reply late in the text, after character 2,733–2,883 of 2,937, in the closing sentence about running the tests, and did so identically in both rounds. The weights and cache precision are unchanged. Checking a batch of proposed tokens rounds differently from generating one at a time, which can flip a near-tie between two tokens. The guarantee that speculative decoding always reproduces normal output therefore does not hold on this engine, so BenchLM labels it **Wording may vary**, like parallel requests and prompt-cache reuse. v0.37.0 also relabels a draft model, if one appears in an engine command, from Full quality to Wording may vary for the same reason.

v0.37.0 adds **Model settings → Speculative decoding**, off by default, whose **Reuse repeated text** choice adds `--spec-type ngram-map-k`. That mode was fastest on edits for both models and reproduced normal output on all 7B tasks. Benchmark My PC and placement checks always run with it off. Each API request records the engine's proposed and accepted token counts. Through BenchLM with the setting on, the 7B edit task ran at 1,227.6 tok/s with 649 of 701 accepted. An identical streamed request right after it reported 649 of 649 at 1,108.6 tok/s. Running the same pair directly against the engine gave the same counts, so the n-gram history the engine keeps between requests made its proposals more precise.

Not measured: a draft model, multi-request load with speculation on, contexts beyond 16K, or other GPUs. The 30B new-code slowdown (2–7%) shows that turning it on costs a little when replies don't repeat the prompt.

Published v0.37.0 at `a49a11e`. Source Tests, Workspace Performance and Python Release Packages passed there, and 436 source tests passed locally. An isolated v0.36.1-to-v0.37.0 installer upgrade matched all 80 ZIP entries for each version, with current and previous-version shortcuts. With Reuse repeated text saved, the installed `plan` and the running app both listed Speculative decoding as Wording may vary, the sandbox check passed, the installed app answered 17+25 correctly, and uninstalling removed the scratch installation, its shortcuts and its temporary extraction folders. All seven published files matched the local build byte for byte, and the signed checksum file verified while a tampered copy was rejected. SHA-256: ZIP `37c817e7ce9c5564c2105eb9a23ebc5fd1fce1e739b2f90f17a13bce9800778a`, installer `d4dcc72ce329a141d3f9c4ca16a7c308376b9f4c6826f7dbfaecf35628efca4a`, wheel `901b441eff531736bf09b24549ee8366d5c3ec5153107a771a4ec14dc07c3d0d`, sdist `ec11dde709abfd1cd6ac2a074b04c818e557c11b15d1f5d69e958fe3f90e7765`.

## Draft-model speculative decoding

After v0.37.0, draft-model speculation was measured with Qwen3-0.6B Q8_0 from the Qwen/Qwen3-0.6B-GGUF repository (639,446,688 bytes, SHA-256 `9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031`, matching the repository's record). It used the same three tasks, two rounds in alternating order, engine b13171 and RTX 5070 Ti as the [v0.37.0 comparison](#speculative-decoding-in-v0370). Engine b13171 rejected it as a draft for Qwen 2.5 Coder 7B, reporting that the target and draft vocabularies are not compatible, so only Qwen 3 30B-A3B was measured. The draft model has no separate context setting, so its KV cache follows the 16K main context. Every arm, including the baseline, was planned with the same 2.8 GiB GPU reserve so the draft fit without a shared-memory spill. With the draft loaded, 15.05–15.15 GiB of the card was in use, against 12.49 GiB without it.

| Arm | Edit | New code | Prose | Accepted (edit / new code / prose) | Same text as baseline |
| --- | ---: | ---: | ---: | --- | --- |
| Off (2.8 GiB reserve) | 60.6 | 62.8 | 62.7 | — | — |
| Draft, 3 tokens | 74.2 (+22%) | 61.0 (−3%) | 44.3 (−29%) | 522/529, 480/655, 195/441 | edit only |
| Draft, 8 tokens | 92.3 (+52%) | 55.9 (−11%) | 31.0 (−50%) | 620/625, 535/1,080, 248/1,224 | edit only |
| Draft, 3 tokens + repeated text | 206.2 (+240%) | 58.1 (−7%) | 45.0 (−28%) | 675/728, 484/913, 195/441 | edit only |

Each arm produced the same text in both rounds. The draft model was not adopted. It slowed new code and prose, the cases it was meant to speed up. Its roughly 2.5 GiB of VRAM also moves experts off the GPU: the reserve alone lowered the baseline from about 82 tok/s to 62 tok/s. On edits it was slower than the repeated-text mode alone at the normal reserve (286 tok/s). Qwen 3 30B-A3B activates only about 3B parameters per token, so a 0.6B draft is not much cheaper than the main model, and checking several proposed tokens at once touches more experts, many of them in system RAM. The draft model was deleted after testing. Not measured: dense main models with a compatible draft, or other GPUs.

## Tool-calling suite in v0.38.0

v0.38.0 adds `benchlm/tool_suite.py`: 12 tool tasks, 6 over BenchLM's OpenAI endpoint and 6 over its Anthropic endpoint, each answered with fixed tool results and graded on the calls and final reply. The first run of each task is at temperature 0. Later runs sample at temperature 0.7, with fixed seeds on OpenAI requests. The Anthropic API has no seed field. The three multi-step tasks use an autonomous-agent system prompt like those coding clients send. In early runs without it, Qwen 3 30B-A3B correctly found `src/config.yaml` after reading a missing `config.yml`, then stopped to ask the user whether to read it. Code the model writes in the edit task runs in BenchLM's isolated sandbox against two unit tests.

Measured through the source app with `benchlm-cli tool-suite --repeats 5` on an RTX 5070 Ti, engine b13171, 16K context, Quality profile:

| Task | API | Qwen 3 30B-A3B | Qwen 2.5 Coder 7B |
| --- | --- | ---: | ---: |
| Exact arguments with an enum | OpenAI | 5/5 | 4/5 |
| Pick the right tool from five | Anthropic | 5/5 | 4/5 |
| Answer directly when no tool is needed | OpenAI | 5/5 | 5/5 |
| Two independent calls | OpenAI | 5/5 | 4/5 |
| Integer, array and boolean arguments | Anthropic | 5/5 | 5/5 |
| Find a file, then read it | OpenAI | 1/5 | 0/5 |
| Recover from a tool error | Anthropic | 5/5 | 2/5 |
| Decimal number and currency codes | OpenAI | 5/5 | 5/5 |
| Honour a forced tool choice | Anthropic | 5/5 | 0/5 |
| Call a tool when one is required | OpenAI | 5/5 | 0/5 |
| Find one value in a large result | Anthropic | 5/5 | 3/5 |
| Read, edit and write back a file | Anthropic | 5/5 | 1/5 |
| **Total** | | **56/60 (93%)** | **33/60 (55%)** |

An earlier 5-run suite with the same tasks, grading the edit in-process instead of in the sandbox, gave 56/60 and 36/60. The 7B's differences came from its unseeded sampled Anthropic runs.

The failures were the model's. Qwen 3 30B-A3B's "find a file" failures searched for `retries\s*=\s*\d+`, which misses YAML's `retries: 7`, then gave up. Qwen 2.5 Coder 7B guessed a path instead of searching, stopped to ask the user, wrote a placeholder instead of the edited file, or wrote calls as `<function …>` or fenced JSON text that the engine does not parse as a tool call. With `tool_choice` set to required or to a named tool, the 7B wrote the call as text every time, both through BenchLM and directly against llama-server. On b13171, this model's chat template does not force a structured call, so BenchLM passes the request on unchanged and the suite counts what clients would receive.

Compare profiles now runs the suite three times per profile and adds a Tool suite column. On Qwen 2.5 Coder 7B at an 8K context, Quality passed 21 of 36 runs, Balanced (Q8_0 cache) 20 of 36, and Max Speed (Q4_0 cache) 0 of 36. Under Max Speed the 7B also failed both tool round trips and all 3 coding tasks, and asked for 12 × 12 at temperature 0 it replied "I is only." The guide's Max Speed description now says so. The suite added about 58 seconds per profile on the 7B, and 85 seconds under Max Speed, where replies ran long.

Not yet included: the suite in Benchmark My PC, other models or GPUs, and contexts beyond 16K.

Published v0.38.0 at `386bba5`. Source Tests, Workspace Performance and Python Release Packages passed there, and 447 source tests passed locally. An isolated v0.37.0-to-v0.38.0 installer upgrade matched all 80 ZIP entries for each version, with current and previous-version shortcuts. The installed CLI reported 0.38.0 and the sandbox check passed. The installed app answered 17+25 correctly. Its `tool-suite --repeats 1` on Qwen 2.5 Coder 7B passed 7 of 12 tasks, the same temperature-0 result as the source app, with the edit task graded in the sandbox. Uninstalling removed the scratch installation, its shortcuts and its temporary extraction folders. All seven published files matched the local build byte for byte, and the signed checksum file verified while a tampered copy was rejected. SHA-256: ZIP `182d6c29f5fdc9ede681b575dccf728381b190fcfd39332e1c32410bff25cf88`, installer `74abd863be0a815e3c22b79b3d48c01633e693f819bf171656baab20f2ebed50`, wheel `229fff3f372ba22ba99e403922c6349c93fc14d42e796aa2ea5f8e884fcb182a`, sdist `4df2275016dd6c2754f77f029aebe563887996cd96316cc213664159668578ee`.

## Tool calls written as text in v0.39.0

The v0.38.0 suite showed Qwen 2.5 Coder 7B writing many tool calls as text that engine b13171 returned unparsed: fenced JSON, `<function name="…" arguments='…'/>` tags, and JSON wrapped in `<response>` tags. BenchLM already converted some of these in non-streamed replies, but not the tag forms, not replies cut off at the token limit, and not streamed OpenAI replies. With `tool_choice` set to required, the 7B wrote the call and then kept writing until the 1,024-token limit, so the old check, which skipped cut-off replies, left the call as text.

v0.39.0 adds `benchlm/tool_text.py`, used by the OpenAI and Anthropic routes, streamed and not. A call is recovered only if the request declared tools, the reply has no structured calls, the call names a declared tool and has complete JSON object arguments, and a streamed reply starts with it. A cut-off reply is converted only when the request required a tool. Only the first run of consecutive calls counts. An early version took every call in the reply. In a streamed required-tool test, the 7B wrote one correct `list_dir` call, then rambled to the token limit and invented ten `read_file` calls for `example.txt`, and all eleven were returned. With the first-run rule, only `list_dir` was returned, and the same held for a streamed Anthropic request with a forced tool. A streamed reply that starts like a call is held until it ends, so the client got that required-tool response after 7.1 seconds instead of streaming. Ordinary replies, such as `144` or a Python code block, stream as before.

Suite version 2 also fixes a grader bug in "Honour a forced tool choice". It required the digit 1 in the summary, so it failed correct replies such as "one test has failed" and replies that named the failing test without a count. A reply now passes if it reports a failure and either gives the count or names the failing test.

Suite v2, 5 runs per task, RTX 5070 Ti, engine b13171, 16K context, Quality profile. The "before" column ran the current suite against a v0.38.0 source checkout:

| Task | API | 7B, v0.38.0 | 7B, v0.39.0 | 30B, v0.39.0 |
| --- | --- | ---: | ---: | ---: |
| Exact arguments with an enum | OpenAI | 4/5 | 5/5 | 5/5 |
| Pick the right tool from five | Anthropic | 5/5 | 4/5 | 5/5 |
| Answer directly when no tool is needed | OpenAI | 5/5 | 5/5 | 5/5 |
| Two independent calls | OpenAI | 4/5 | 5/5 | 5/5 |
| Integer, array and boolean arguments | Anthropic | 5/5 | 5/5 | 5/5 |
| Find a file, then read it | OpenAI | 0/5 | 0/5 | 0/5 |
| Recover from a tool error | Anthropic | 2/5 | 1/5 | 5/5 |
| Decimal number and currency codes | OpenAI | 5/5 | 5/5 | 5/5 |
| Honour a forced tool choice | Anthropic | 0/5 | 5/5 | 5/5 |
| Call a tool when one is required | OpenAI | 0/5 | 5/5 | 5/5 |
| Find one value in a large result | Anthropic | 5/5 | 5/5 | 5/5 |
| Read, edit and write back a file | Anthropic | 1/5 | 0/5 | 5/5 |
| **Total** | | **36/60 (60%)** | **45/60 (75%)** | **55/60 (92%)** |

The seeded OpenAI tasks give the cleanest comparison for the 7B: 18 of 30 runs before, 25 of 30 after. The Anthropic tasks sample without a seed. Three earlier development runs of the 7B, each with an intermediate grader or recovery version, scored 44 to 49 of 60, with edit-task scores of 1 to 3 of 5. The remaining 7B edit failures wrote placeholders such as `<content>` or changed `i.price` to `item['price']`. Recovery never ran during the 30B suite (0 of its last 50 requests), and its one change from v0.38.0, "Find a file" from 1/5 to 0/5, is run-to-run variation.

Published v0.39.0 at `0495ae5`. Source Tests and Workspace Performance passed at `4ad789d`, the last code change. `0495ae5` changed only this file, and Python Release Packages passed there. 458 source tests passed locally. An isolated v0.38.0-to-v0.39.0 installer upgrade matched all 80 ZIP entries for each version, with current and previous-version shortcuts. The installed CLI reported 0.39.0 and the sandbox check passed. The installed app answered 17+25 correctly. With streaming on, it converted Qwen 2.5 Coder 7B's text tool calls into one `list_dir` call for a required tool and a `get_weather` call, and into one `run_tests` call for an Anthropic forced tool. It streamed an ordinary answer, 144, normally. Uninstalling removed the scratch installation, its shortcuts and its temporary extraction folders. All seven published files matched the local build byte for byte, and the signed checksum file verified while a tampered copy was rejected. SHA-256: ZIP `409995e2eefdd6dffc89876145af442cbdea6a0c85653b1943e5fc15f1220b94`, installer `64cf9cb142ec9ce0461b66ef18dcaca1a103dfde78c7dea36eaad0e955854c20`, wheel `9c64d64a375d003674b3bd26a7b1e100c2b8e788187fd4492353c2e4bbbaa851`, sdist `aa2ebb23a0cac919f529220377b195a29b9e3f4e5a6568e5740043f9e96c7e6e`.

## Engine updates with a speed check in v0.40.0

`benchlm-cli engine update` updated a copy of the installed engine in a scratch BenchLM home on the RTX 5070 Ti PC, from b13171 to b13468, the newest llama.cpp build on December 18, 2026. llama.cpp marks every build as a prerelease, so BenchLM selects by build number and requires a published SHA-256 for both the engine and CUDA runtime archives (750.4 MiB together). Both downloads verified, and b13468 reported `version: 1.2.0-dev (build 13468, commit 87a9305f0)`. The whole update, including downloads and four benchmark runs, took 1 minute 59 seconds.

Each engine ran Benchmark My PC's standard chat test with Qwen 2.5 Coder 7B Q4_K_M at a 2,048-token context and F16 cache:

| Run | Engine | Generation (tok/s) | First token (ms) | Load (s) | Chat checks |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | b13171 | 156.46 | 28.6 | 2.30 | 1/2 |
| 2 | b13468 | 157.77 | 23.4 | 26.26 | 1/2 |
| 3 | b13468 | 158.48 | 27.1 | 2.28 | 1/2 |
| 4 | b13171 | 155.26 | 27.6 | 2.28 | 1/2 |

The new build's first load took 26 seconds, likely while CUDA prepared GPU code for the new build, so the first comparison counted it as slower and BenchLM measured both builds again. Comparing each engine's best result, b13468 was about the same (+1% generation speed) and was installed. b13171 moved to `bin-previous`. Rolling back switched to b13171, and rolling back again switched to b13468, with each step recorded in `engine-history.json`. The source app then loaded the 7B from the swapped engine folder on b13468 and answered 17+25 with 42.

The failed chat check was the model's, on both builds: asked for the total after buying 3 packs of 4 pens and giving away 5, the 7B answered 17. A build that passed fewer checks would be rejected.

Only the CLI path ran with a real download. The app's Privacy & network controls were checked live for status and the update check; their update and rollback job, including restarting the running model afterwards, is covered by unit tests. The installed engine on this PC stays b13171, the build behind earlier measurements. An engine folder kept from before BenchLM recorded versions can still be rolled back to; the CLI shows it as "kept, version unknown" and the app as **Roll back** without a build number.

Published v0.40.0 at `f2be71b`. Source Tests, Workspace Performance and Python Release Packages passed there. 471 source tests passed locally in four full runs. A fifth, earlier run reported one failure that did not recur, and its output was not kept, so the test is unidentified. The 13 engine update tests passed 15 runs in a row. An isolated v0.39.0-to-v0.40.0 installer upgrade matched all 80 ZIP entries for each version, with current and previous-version shortcuts. The installed CLI reported 0.40.0, the sandbox check passed, and `engine status` and `engine check` reported b13171 with b13468 available. The installed app answered 17+25 correctly and its engine endpoint reported the installed build. Uninstalling removed the scratch installation, its shortcuts and its temporary extraction folders. All seven published files matched the local build byte for byte, and the signed checksum file verified while a tampered copy was rejected. SHA-256: ZIP `1a6a56dc081293d839692523bdce05f9911a5efeeeac4314a5aed066c310c0a3`, installer `5bc13f3fae119fb7c0459b69e916b17df11834e528c4b508f9ea738a1147d5f3`, wheel `d8842970edc712348d6e2294fa6a77aa1b4faf0ad9177d8a8ea9e8dfd34309f9`, sdist `b56bd6e5b51ed7b02ffa9b5931e49b25d9758c98fe1cc7656a4ec2d229100fc8`.

## Windows release build on GitHub Actions

The Windows ZIP and installer can now be built by the [Windows release build](../.github/workflows/windows-release.yml) workflow from the repository source, as SignPath Foundation requires before it signs a project's files. It runs on GitHub's `windows-2022` image with Python 3.12.10 and OpenSSL 3.0.16, the same versions as the local release builds. It installs the 17 audited packages, plus pip, from [hash-pinned requirements](../packaging/windows-build.txt) generated from the local build environment. A fresh environment built from those pins on the development PC listed exactly the same packages and versions. The WebView2 SDK, the OpenSSL and proxy_tools license texts and Inno Setup 6.7.3 are downloaded and checked against the SHA-256 of the copies used for earlier releases; the Inno Setup hash matches the one its GitHub release publishes. The existing release audit then runs unchanged: no bundled system runtime, the same `libssl-3.dll`, the WebView2 DLL hashes and the exact package set.

Run [50409740111](https://github.com/bryanbans/Vulcaris/actions/runs/50409740111), at `7c274f7`, built v0.40.0 from unchanged application code. Compared with the published local v0.40.0 build, all 80 ZIP entries were present. Every entry except the two executables was byte-identical. Inside both executables, every bundled file, all 807 and 478 Python modules, and all 155 members of `base_library.zip` were identical. The executables themselves differ only in the order of the members of `base_library.zip`, so their SHA-256 differs. The first run, [50409357391](https://github.com/bryanbans/Vulcaris/actions/runs/50409357391), differed in 21 text files only by CRLF line endings from the runner's Git checkout; the workflow now keeps LF. The CI-built CLI reported 0.40.0 and passed the sandbox check. The CI-built installer installed, ran the CLI and uninstalled cleanly.

The workflow does not sign anything yet; it has marked places for signing the executables before packaging and the installer afterwards. The checksum file is still signed offline with the update key, which never leaves the maintainer's PC. Published releases up to v0.40.0 were built locally.

## Live in-app update from v0.39.0 to v0.40.0

On December 18, 2026, the published v0.39.0 installer (SHA-256 `64cf9cb1…`, matching its release checksum file) was installed per-user into a scratch folder on the test PC and started with a separate, empty BenchLM home. No engine or model was present. The test used the app's own update controls against the live GitHub release, not a local copy.

| Step | Result |
| --- | --- |
| Check for updates in v0.39.0 | Found v0.40.0, downloaded and verified the signed checksum file and the installer in about 6 s: "v0.40.0 verified. Close BenchLM to install." The cached installer's SHA-256 was `5bc13f3f…`, the published v0.40.0 installer |
| Close the window | The app started the cached installer silently; the registered version changed to 0.40.0 within 10 s and no BenchLM process remained |
| Installed files | All 80 files in `versions/0.40.0` were byte-identical to the v0.40.0 ZIP. `versions/0.39.0` was kept |
| Start menu | `BenchLM` opened 0.40.0; `BenchLM (previous version)` opened 0.39.0 |
| Open v0.40.0 | Reported "Updated to v0.40.0.", removed the cached installer and the update record. A new check reported the latest stable version |
| Open the previous version | v0.39.0 started from its own folder with the same home and data. It does not offer updates while a newer version is registered |
| Uninstall | Removed both versions, both shortcuts and the registry entry. No BenchLM extraction folders were left in `%TEMP%`. The home folder was kept |

Limitations: one PC and one Windows account that had run BenchLM before, so this is not a clean-account check. The update was started by the app's local API, which the desktop window calls, and the window was closed by sending it a close message, the same message as clicking the close button. A failed post-activation start was not tested here.

## Fallback after a failed first start in v0.41.0

Setup already starts the new desktop with an empty temporary profile before it switches versions. That check cannot see failures that depend on the user's own data or settings. From v0.41.0, a version installed by the automatic updater keeps the update record until its window has loaded once and the page answers the same readiness check setup uses. A start that ends before then, by a crash or a startup error, leads to a Windows dialog offering the newest earlier version kept in the install folder. **Yes** opens that version with the same data. **No** retries the new version. Manual installs and versions without a kept previous build never ask.

On December 18, 2026, the published v0.40.0 installer was installed per-user into a scratch folder with an empty BenchLM home. The local v0.41.0 installer was then run exactly as the updater runs it: the update record written, the installer copied into the home's `updates` folder and started with `/BENCHLMAUTO=yes /SILENT`. Setup kept `versions/0.40.0` and registered 0.41.0.

| Step | Result |
| --- | --- |
| Start 0.41.0 and end it before its window loads | The trial record appeared after about 0.6 s; the process tree was then ended. The update record stayed |
| Start 0.41.0 again | The dialog read "BenchLM 0.41.0 did not finish starting after the update." and offered 0.40.0 |
| Answer **Yes** | 0.41.0 exited; 0.40.0 started from its own folder with the same home |
| Start 0.41.0 again and answer **No** | 0.41.0 opened its window; the trial and update records were removed within 3 s; it reported "Updated to v0.41.0." |
| Start 0.41.0 normally | No dialog within 12 s |
| Uninstall | Both versions, shortcuts and the registry entry were removed; no extraction folders left |

The crash was simulated by ending the process tree, not by a real defect. The dialog was answered by sending it the standard Yes or No command. The path for a Python error during startup is covered by unit tests only. Data written by the new version is not reverted when the previous version opens; profile compatibility after data migrations remains open.

Published v0.41.0 at `06f18b3`. Source Tests, Workspace Performance and Python Release Packages passed there, and 480 source tests passed locally. An isolated v0.40.0-to-v0.41.0 installer upgrade matched all 80 ZIP entries, with current and previous-version shortcuts. The installed CLI reported 0.41.0, the sandbox check passed, `engine status` reported b13171, and the CLI answered 17+25 as `42` with Qwen 2.5 Coder 7B. Uninstalling removed the scratch installation, its shortcuts and its temporary extraction folders. All seven published files matched the local build byte for byte, and the signed checksum file verified with the update key; a changed copy was rejected. ZIP SHA-256 `d4c5402a…`, installer `9690696d…`, wheel `9e455309…`, sdist `a8f1ae4f…`.

## Windows 0.42.1 release checks

The [fresh Windows Server 2022 runner](https://github.com/bryanbans/Vulcaris/actions/runs/50434446736) at `f127d01` installed and started 0.42.1, uninstalled it, installed 0.42.0 and upgraded to 0.42.1. It checked the previous-version shortcut and retained settings and chat fixtures through uninstall. This is hosted automation. Independent Windows 10 and 11 first runs remain open.

The locally built installer also passed a disposable 0.41.0 → 0.42.0 → 0.42.1 upgrade. An invalid desktop in a test-only installer failed the startup probe and left 0.42.0 usable. The correct installer preserved the previous desktop, refused a downgrade and passed reinstallation. The installed payload matched the ZIP. Config, chat, model and benchmark history hashes stayed unchanged. The installed sandbox check passed. The 0.42.0 updater staged the signed 0.42.1 installer using local responses. Verification rejected altered checksums and an incorrect payload.

The runner and local build had different archive and executable hashes. All 78 non-executable ZIP entries matched byte for byte. The two executables had matching extracted resources and Python code objects (809 desktop modules, 479 CLI modules and 155 base library entries per executable). The publisher signature covers the local Windows checksum file. The executables and installer are unsigned.

## Windows 0.46.0 release checks

Published v0.46.0 at `139f960`. The Windows installer and ZIP come from the [Windows release build](https://github.com/bryanbans/Vulcaris/actions/runs/50661877764) on a fresh Windows Server 2022 runner at that commit, which installed and started 0.46.0, uninstalled it, installed the published 0.45.1 and upgraded to 0.46.0. The wheel and sdist come from the [Python release packages](https://github.com/bryanbans/Vulcaris/actions/runs/50661875781) run at the same commit. All 300 sdist source files and all 122 `vulcaris/` files in the wheel match `git show 139f960` byte for byte. 599 source tests passed on the development PC from a fresh isolated home.

On the development PC (Windows 11, RTX 5070 Ti), the published 0.45.1 installer and then the runner's 0.46.0 installer were installed silently into a scratch folder. Both versions were present, and all 80 installed 0.46.0 files matched the ZIP. The uninstaller removed the whole installation folder.

**Installed build reading the samples.** The installed 0.46.0 Studio ran from an isolated profile pointed at the development PC's models. Scan to table read the 12 sample receipts with Qwen 2.5 VL 7B in one run. Every vendor, date, line item, subtotal, tax and total matched the answer key, and receipts without a tax line had none. 11 rows passed every check. Receipt 07, which prints a wrong total, went to review with *Subtotal plus tax is $60.41, but the total says $60.12*. The CSV export had all 12 rows. The GPU peaked at 65 °C. An earlier packaged candidate's empty-profile run with Gemma 3 12B Vision is in the [roadmap](ROADMAP.md#windows-pilot-checks). The maintainer's first run on a separate Windows account passed. Windows 10, SmartScreen and the Start menu shortcut were not checked.

The signed `windows-SHA256SUMS.txt` verified with the update key, and an altered copy was rejected. All seven published files matched the staged files byte for byte. Against the published release, the updater's release and signature checks, run with the installed version set to 0.45.1, offered v0.46.0 and verified the downloaded installer. With the version set to 0.46.0 it offered nothing. The executables and installer are unsigned. ZIP SHA-256 `e4aef44f…`, installer `8f32d9cd…`, wheel `89698038…`, sdist `a8a9d4ac…`.

## Windows 0.45.1 release checks

Published v0.45.1 at `cfad508`. The Windows installer and ZIP come from the [Windows release build](https://github.com/bryanbans/Vulcaris/actions/runs/50542578434) on a fresh Windows Server 2022 runner at that commit, which installed and started 0.45.1, uninstalled it, installed the published 0.45.0 and upgraded to 0.45.1. The wheel and sdist come from the [Python release packages](https://github.com/bryanbans/Vulcaris/actions/runs/50542576506) run at the same commit. All 281 sdist files and all 107 `vulcaris/` files in the wheel match `git show cfad508` byte for byte. 568 source tests passed on the development PC from a fresh isolated home.

On the development PC (Windows 11, RTX 5070 Ti), the published 0.45.0 installer and then the runner's 0.45.1 installer were installed silently into a scratch folder. Both versions were present, and all 80 installed 0.45.1 files matched the ZIP. The uninstaller removed the whole installation folder.

**Installed build with existing data.** The installed 0.45.1 Studio opened a profile created by the source build, with setup done, one saved chat and Gemma 3 12B Vision downloaded. It reported 0.45.1, kept the chat, suggested Gemma for everyday chat, and produced a diagnostics bundle with `paths_redacted` and no user or computer name. Gemma loaded and answered *What is 17 times 23?* with 391. Development checks, including the empty-profile walkthrough and the paused and resumed Gemma download, are in the [roadmap](ROADMAP.md#windows-pilot-checks).

The signed `windows-SHA256SUMS.txt` verified with the update key, and an altered copy was rejected. All seven published files matched the staged files byte for byte. Against the published release, the updater's release and signature checks, run with the installed version set to 0.45.0, offered v0.45.1 and verified the downloaded installer. With the version set to 0.45.1 it offered nothing. The executables and installer are unsigned. ZIP SHA-256 `881dd949…`, installer `febfed63…`, wheel `20b5df62…`, sdist `f0fdd1ce…`.

## Windows 0.45.0 release checks

Published v0.45.0 at `cfabc2c`. The Windows installer and ZIP come from the [Windows release build](https://github.com/bryanbans/Vulcaris/actions/runs/50520881106) on a fresh Windows Server 2022 runner at that commit. The runner installed and started 0.45.0, uninstalled it, installed the published 0.44.0 and upgraded to 0.45.0, keeping a saved chat and the config unchanged and adding the previous-version shortcut. The wheel and sdist come from the [Python release packages](https://github.com/bryanbans/Vulcaris/actions/runs/50520881949) run at the same commit. All 279 sdist files and all 107 `vulcaris/` files in the wheel match `git show cfabc2c` byte for byte. 564 source tests passed on the runner and locally.

On the development PC (Windows 11, RTX 5070 Ti), the published 0.44.0 installer and then the runner's 0.45.0 installer were installed silently into a scratch folder. Both versions were present. The Start menu shortcuts pointed to 0.45.0 and, for the previous version, to 0.44.0, and the installed CLI reported 0.45.0. All 80 installed files matched the ZIP. The uninstaller removed every file and both shortcuts.

**Assistant in the installed build.** The installed 0.45.0 Studio ran from an isolated profile in Basic mode. *Quiz me on my biology notes before the exam* became *Biology notes · Study coach* with Grounded answers. With one notes file it was created and opened, and Qwen 2.5 Coder 7B answered *What makes ATP, according to my notes?* from the file, citing it. Before release, the runner's build at `b455385` created *Shop procedures · Checklist assistant* with a Strict Friday 15:00 report. Its starter question returned a quoted procedure line with its source, and deleting the Space removed the report. Development checks are in the [pilot record](ROADMAP-PILOT.md#create-my-ai-assistant-basic-mode). One run each.

The signed `windows-SHA256SUMS.txt` verified with the update key, and an altered copy was rejected. All seven published files matched the staged files byte for byte. The installer and checksum file resolved from the `latest` download links. Against the published release, the updater's release and signature checks, run with the installed version set to 0.44.0, offered v0.45.0 and verified the downloaded installer. With the version set to 0.45.0 it offered nothing. The executables and installer are unsigned. ZIP SHA-256 `f34b94dd…`, installer `5be0206e…`, wheel `59232466…`, sdist `99af9bf1…`.

## Windows 0.44.0 release checks

Published v0.44.0 at `052b450`. The Windows installer and ZIP come from the [Windows release build](https://github.com/bryanbans/Vulcaris/actions/runs/50515538179) on a fresh Windows Server 2022 runner at that commit. The runner installed and started 0.44.0, uninstalled it, installed the published 0.43.0 and upgraded to 0.44.0, keeping a saved chat and the config unchanged and adding the previous-version shortcut. The wheel and sdist come from the [Python release packages](https://github.com/bryanbans/Vulcaris/actions/runs/50515529457) run at the same commit. All 277 sdist files match `git show 052b450` byte for byte. 558 source tests passed on the runner and locally.

On the development PC (Windows 11, RTX 5070 Ti), the published 0.43.0 installer and then the runner's 0.44.0 installer were installed silently into a scratch folder. Both versions were present. The Start menu shortcuts pointed to 0.44.0 and, for the previous version, to 0.43.0, and the installed CLI reported 0.44.0. All 80 installed files matched the ZIP. The uninstaller removed every file and both shortcuts.

**Profile check in the installed build.** The installed 0.44.0 Studio ran from an isolated profile with Qwen 2.5 Coder 7B at 8,192 tokens. **Check first** from Quality to Balanced ran the print-shop sample on both profiles. Both passed, with 140.1 and 138.9 tokens/s, a first token at 202 and 211 ms, 3.1 s loading each and 6.5 against 6.2 GB peak GPU memory. It recommended switching and then reloaded Quality with the FP16 cache. Switching saved the Quality setup and changed the profile to Balanced. After Studio was stopped and started again, the model resumed with the 8-bit cache. **Restore** brought back Quality with FP16, the sample passed as before the change, and the corrections API answered. One run per profile.

The signed `windows-SHA256SUMS.txt` verified with the update key, and an altered copy was rejected. `python-SHA256SUMS.txt` was added after publishing; it lists the wheel and sdist hashes as in 0.43.0. All seven published files matched the staged files byte for byte. The installer and both checksum files also matched from the `latest` download links. Against the published release, the updater's release and signature checks, run with the installed version set to 0.43.0, offered v0.44.0 and verified the downloaded installer, which matched the staged file.

## Windows 0.43.0 release checks

Published v0.43.0 at `f2afeac`. The Windows installer and ZIP come from the [Windows release build](https://github.com/bryanbans/Vulcaris/actions/runs/50500062227) on a fresh Windows Server 2022 runner at `949d148`. That commit differs from the tag only in the Python packages workflow. The runner installed and started 0.43.0, uninstalled it, installed 0.42.1 and upgraded to 0.43.0. It checked the previous-version shortcut and retained settings and chat fixtures through uninstall. Source Tests, Workspace Performance and both package workflows passed, and 538 source tests passed locally.

The first package run converted text files to Windows line endings because its checkout lacked the setting the Windows build already used. `f2afeac` adds that setting. The rebuilt sdist matches `f2afeac` byte for byte, and the wheel's `vulcaris/` files match the sdist.

A local build at `949d148` matched all 78 non-executable ZIP entries of the runner's ZIP. The two executables differ, as in 0.42.1. On the development PC (Windows 11, RTX 5070 Ti), the published 0.42.1 installer and then the runner's 0.43.0 installer were installed silently into a scratch folder. Both versions and the previous-version shortcut were present, the installed CLI reported 0.43.0, and the installed files contained all 80 ZIP entries. Uninstalling removed the registration, the shortcuts and the installed versions.

**Offline restart of decisions and staff copies.** The installed 0.43.0 Studio ran from an isolated profile with Offline Lock on. It created the Print shop sample Space, approved decision D-1 with its passages, and approved a staff copy. Export was refused before approval. After Studio was stopped and started again, Offline Lock was still on. D-1 was still approved and current, and the staff copy was still approved. Its export contained the rule and no amounts or rationale, and Space retrieval passed D-1 as owner instructions. Qwen 2.5 Coder 7B then held P-102 for its uncleared deposit, the job the same model released without the decision during C step 1. One run. The model also tagged P-101 and P-103 with D-1, more than the decision covers.

The signed `windows-SHA256SUMS.txt` verified with the update key, and an altered copy was rejected. All seven published files matched the staged files byte for byte, both from the release and from the `latest` download links. Against the published release, the updater's release and signature checks, run with the installed version set to 0.42.1, offered v0.43.0 and verified the downloaded installer against its signed checksum. A live in-app update from 0.42.1 was not run. The executables and installer are unsigned. ZIP SHA-256 `31481108…`, installer `7389602f…`, wheel `38510b3d…`, sdist `b5befd4a…`.
