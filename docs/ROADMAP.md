# Vulcaris roadmap

**Help people choose an AI their computer can run, prove it works for their tasks, and turn it into a private assistant they can use every day.**

[Now: ready for first users](#now-ready-for-first-users) · [Pilot development](#pilot-development-priorities) · [Next Windows iteration](#next-windows-iteration) · [Recent releases](#recent-releases) · [Delivery order](#delivery-order) · [Windows release criteria](#windows-release-criteria) · [Long-term expansion](#long-term-expansion) · [Validation procedures](ROADMAP-VALIDATION.md)

This is the authoritative product plan. The [Windows release](https://github.com/bryanbans/Vulcaris/releases/tag/v0.46.0) is **v0.46.0**. The [Windows context study](GUIDE.md#long-context-accuracy-and-capacity) shipped in v0.18.0. Milestones describe outcomes and dependencies. They do not promise release dates.

## Product commitments

- **Local use stays free and complete.** After installing the engine and models, users can chat, work with documents, run local assistants and serve a local API without an account, subscription or internet connection. Optional services must never become prerequisites.
- **People control where data goes.** Start local. Never silently send a request, document, memory, tool result or fallback to another machine. Offline Lock takes precedence over every provider, assistant and workflow setting.
- **Explain the choice.** Basic mode gives one practical recommendation, its main trade-off and a way back. Power mode exposes the model, settings, permissions, evidence and alternatives. Both modes share the same underlying behavior.
- **Full quality by default, every setting shown.** The default profile runs the model file at full precision with every expert and layer. Never skip work, edit requests or reasoning, or lower precision to look faster. Show each setting in effect and label whether it can change answers. Speed claims come with task and tool-call pass rates.
- **Correctness comes first.** Preserve instructions, explicit settings and user data. A faster failure cannot win. Label estimates, measurements on similar hardware, measurements on this PC and independently validated results separately.
- **Keep the project open.** Maintain the [MIT license](../LICENSE), public source, reproducible builds and documented contribution paths. Keep the default local endpoint at `127.0.0.1:4141`. Offer configurable ports with conflict detection and client examples, including 1337. Neither relicensing nor a breaking port change is scheduled.

## Current platform priority

**Windows x64 is the only active development, packaging and automatic CI target.** Windows 11 with an RTX 5070 Ti is the primary physical test system. Windows 10 x64 remains a compatibility target requiring its own installation and recovery checks. A simulated VRAM budget on a 16 GiB card never qualifies a physical smaller GPU.

macOS and Linux remain paused. Preserve their code, validation history and [resumption instructions](PLATFORM-VALIDATION.md). Resume only on explicit direction. No Windows milestone depends on restarting either preview.

## Where Vulcaris stands

| Area | Available foundation | What remains open |
| --- | --- | --- |
| Local models | Verified catalog downloads across Qwen, Llama, Gemma and DeepSeek, Hugging Face discovery with split and dynamic quantizations, GGUF import, local switching and routing | More validated families, GPT-OSS inference qualification and vision repositories |
| Studio | Desktop chat, local history, Basic and Power modes, Private Spaces, memory, Working Briefs, OCR and citations | Organizing many conversations, reusable assistants and reliable long-context recommendations |
| Performance | Benchmark My PC, Optimize My PC, measured presets, every engine setting shown, adaptive MoE placement within 1% of llama.cpp's own, pinned expert loading, opt-in speculative decoding and a before/after-update check | Physical 8 and 12 GiB cards, more MoE models and recovery under memory pressure |
| Agents and developers | OpenAI- and Anthropic-compatible APIs, two parallel requests with a fair queue, a 12-task tool-calling suite, recovery of tool calls written as text, Projects, workflows and read-only MCP tools | Scoped actions, broader client tests and dependable multi-agent coordination |
| Connectivity | Local API serving, a connection center with checked client setups and optional external coding-client handoffs | Outbound commercial providers and mixed local/cloud chat remain planned |
| Distribution | Per-user installer and ZIP, signed update checksums, opt-in in-app updates, a fallback when an updated version fails its first start, engine updates checked for speed before switching, and a [GitHub Actions build](ROADMAP-EVIDENCE.md#windows-release-build-on-github-actions) from hash-pinned inputs that matches the local build. Published releases are still built locally | Executables are unsigned while a free code-signing application is reviewed. Clean-account, Windows 10 and physical AMD, Intel and laptop coverage remain open |

See the [user guide](README.md) for available workflows, [technical guide](GUIDE.md) for commands and [evidence record](ROADMAP-EVIDENCE.md) for results and limitations. Architecture recognition alone does not establish that a model runs correctly. Every result above comes from one Windows 11 PC with an RTX 5070 Ti unless its evidence says otherwise.

## Now: ready for first users

The next milestone is evidence from people trying Vulcaris for the first time. Invite a small Windows pilot and describe the unsigned installer up front. Run the [pilot development plan](ROADMAP-PILOT.md) alongside recruitment. Give first-run blockers, data protection and reliability fixes priority over added scope.

Before adding another featured example, ask first-time users which job they would trust Vulcaris to handle and what evidence changed their decision. Treat the following as pilot questions. No independent hardware or usability results are implied.

- **Hardware.** Can someone distinguish the wait for the first word from slow generation? Capture a baseline, a matched change and the task checks on the same PC. Record slower results too. Test physical 8 and 12 GiB cards separately from simulated budgets. The published pinned-memory comparison used v0.36.0. Repeat it on the current release before presenting it as current performance.
- **Private documents.** Use the [five-file review](../examples/project-review/README.md) to test whether visitors can ask a question, verify the $250 calculation and recover the missing deadline from the notes. Keep the [print shop](../examples/daily-sop/README.md) as a separate decision-tracking exercise. Can an owner verify both sides of a conflict, supply a decision and give staff a daily SOP without exposing the ledger? Check the four handoffs, all three release decisions, missing escalation steps, contradicted rules, incorrect citations and leaked amounts separately. Record local model time and human correction time. One 30B revision got all three statuses right but missed a notification. Three 7B first drafts each released one blocked job. Repeat with independent testers before generalizing. Keep the [claim letter](../examples/private-documents/README.md) as a shorter exercise. For a follow-up, build a synthetic 30-file folder with known conflicting requirements, superseded versions and non-conflicting pairs. Score conflicts found, false alarms, missed conflicts and correct citations on both sides. Publish the ground truth, model, context, hardware and elapsed time before making accuracy claims.
- **Coding agent.** Did OpenCode preserve the two signatures? Four tuned trials completed both writes, but only three passed file checks. Record tool completion, correctness and elapsed time separately. Ask whether the tester would merge the patch and why.

1. **A clean first run.** On a Windows account that has never run Vulcaris, time each step from download to a correct first answer: the publisher warning, install, engine download, model choice and download, cancellation and resume, then an offline restart and a packaged upgrade. Report hands-on steps separately from download time. Fix whatever makes a step unclear.
2. **A way to report back.** **Send feedback** in the sidebar and the setup wizard shows a short report to review and copy into a public [first-run](https://github.com/bryanbans/Vulcaris/issues/new?template=first-run.yml) or [problem](https://github.com/bryanbans/Vulcaris/issues/new?template=problem.yml) form. It names hardware models only and leaves out paths, user and computer names, chats and logs. Available in v0.42.0. Benchmark My PC already exports a reviewed result for the [hardware form](https://github.com/bryanbans/Vulcaris/issues/new?template=hardware-benchmark.yml).
3. **Trusted installation.** [Code signing](CODE-SIGNING.md) through the SignPath Foundation is under review. The release workflow has marked places to sign both executables and the installer once accepted.
4. **Test the opening message.** Ask new visitors how they would get their first AI chat running on their PC. Ask experienced users how they would test a larger model. Check whether both groups understand what stays local, how a scheduled draft differs from a connected agent and which permissions they control.
5. **One minute on a real PC.** Three 60-second recordings are live for [choosing and testing a model](https://bryanbans.github.io/Vulcaris/gpu.html), [asking about private files](https://bryanbans.github.io/Vulcaris/sop.html) and [drafting a weekly update in Basic](https://bryanbans.github.io/Vulcaris/agent.html). Each opening shows the result on screen for viewers watching without sound. The README leads with three everyday uses and small linked previews. [Behind the demos](DEMO-NOTES.md) preserves the detailed comparisons, model selection and update checks. GitHub Releases stores the MP4s. The [Basic example](../examples/weekly-review/README.md) uses v0.43.0 and shows both correct deadlines and a possible blocker missed in the draft. The first two videos use v0.42.1. Ask first-time testers to run the template, check the deposit and pause the schedule without help. Track where they hesitate. Keep [OpenCode](../examples/meeting-notes/README.md) optional. Next, record a matched [baseline and preset comparison](guide/models.md#benchmark-and-tune-your-pc) and a useful answer. Label time cuts and the build shown. Show the same model and task, settings changed, speed and correctness together. Keep a tie, slowdown or failed check visible. Add the steps and results to the [evidence record](ROADMAP-EVIDENCE.md) and link them from the video. Label simulated memory budgets on screen.
6. **Hardware from other people.** Treat first-user benchmark and setup reports as the start of [hardware qualification](#4-qualify-windows-hardware), especially physical 8 and 12 GiB NVIDIA cards, AMD and Intel GPUs, integrated graphics and CPU-only laptops.

**First milestone.** At least five new users install the Windows release, get a useful local answer and explain why they would use it, with no help beyond the documentation. Record where each person hesitated or stopped, including those who never reached chat.

### After the first answer

- **Observe a real task.** After the unaided attempt, ask what the person was trying to accomplish and how they normally do it. If they want to tune the model, watch whether they can find Benchmark My PC in Basic, explain the result and decide whether to keep a preset. Ask experienced testers to switch to Power and back and check that their model and conversation are intact.
- **Ask about repeat use.** With permission, follow up once after a week. Ask whether they reopened Vulcaris, what they did and what helped or got in the way. Record a concrete example of time saved, a task newly possible or a reason they went back to their usual workflow. Get separate permission before quoting anyone.
- **Report outcomes with denominators.** Of everyone who tried setup, report separately how many reached a useful answer unaided, needed help or stopped. Record assisted completions separately from unaided ones. Among those who tried a benchmark, report how many finished it. For repeat use, show how many replied out of those contacted and how many respondents returned. Keep missing replies unknown. Use voluntary reports without adding app telemetry. Release downloads cannot establish unique users or completed installs.

**Broader outreach review.** Aim for ten independent Windows first-run attempts in total, including the initial pilot and unsuccessful attempts. Review the five-user milestone, repeat-use evidence, installation blockers, [publisher signing](CODE-SIGNING.md) and physical hardware coverage before expanding promotion. Publish the builds tested, failures and limits alongside any results. The review does not qualify a device or replace the [Windows release criteria](#windows-release-criteria).

### Windows pilot checks

Packaged Studio access checks, saved chats, Projects, local inference and document extraction passed on the development PC. The Windows release workflow now checks a clean installation and upgrade from v0.45.1 on a fresh hosted runner. Independent Windows 10 and 11 user testing remains open.

**First-run pass after v0.45.0, released in v0.45.1.** A source walkthrough on the development PC started from an empty profile with no engine. It covered leaving setup partway, a message and an assistant before setup, adding the engine, importing a GGUF in the wizard, the test reply and first chat, an assistant reply, Private Session, Workflows with an empty Space, Power, a restart as a returning user and 420px. Fixed: the sidebar, header and setup test step treated the catalog default as a loaded model on an empty profile. Saved chats showed an imported model's full path. The diagnostics bundle kept full paths and the account name. File-only answer actions appeared in a Space without files. Escape did not close the privacy menu. The everyday-chat suggestion on 12 and 16 GiB was DeepSeek-R1 Distill 14B, a reasoning model picked by size alone. The catalog now marks it `reasoning`, and chat ranks direct-answer models after fit and support, so 12 and 16 GiB get Gemma 3 12B Vision. Coding and other sizes are unchanged (simulated budgets in unit tests). Live check, one run on the RTX 5070 Ti from a second empty profile: the wizard suggested Gemma at 9.4 GB, full GPU. A pause at 8.2% resumed from there, then download and verification completed. It loaded in about 5 s, answered the test prompt, and the 15-minute one-pan example streamed in 12.2 s with first text after 127 ms and no reasoning preamble. Not checked: physical 12 GiB cards and answer quality beyond that example.

**Scan to table, released in v0.46.0.** Receipts and invoices become a table whose values each point to where they were found. [scan_table.py](../vulcaris/scan_table.py) builds rows from two independent readings by the local vision model: the whole document as JSON, and overlapping strips transcribed one at a time. A value is kept as confirmed only when a strip contains it, and its location is where those strips overlap. Code re-adds the line items, subtotal and tax, checks dates and lists every failure in plain words. Twelve generated receipts ship with an answer key ([examples/receipts](../examples/receipts/README.md)). One prints a wrong total and one is faint and tilted. Live check with Qwen 2.5 VL 7B on the RTX 5070 Ti, one run each: a scripted pass over the same pipeline got 72 of 72 values right (vendor, date, subtotal, tax, total and every line list) in 39 s for all 12. In the app, the sample table finished in about 40 s including the model start. 11 rows passed every check and receipt 07 went to review with *Subtotal plus tax is $60.41, but the total says $60.12*. Correcting it re-ran the checks and the export noted the edit. Stopping after two receipts, reloading and continuing finished the rest from the saved images. In Private Session nothing was saved and the server refused to create a table. Without a model that reads images, the wizard opened on Images. Checked in Basic, Power, dark mode and 420px. Not checked: photos of real paper receipts, multi-page PDFs, other vision models and independent users.

**Model arena, released in v0.46.0.** Two installed models answer the same prompt blind and the owner votes. [arena.py](../vulcaris/arena.py) keeps votes locally, classifies each prompt with the routing rules and builds a preference leaderboard per kind of prompt, labelled as preferences rather than quality. Times and writing speed are measured per answer and kept apart from votes. With consent, a clear favourite (at least 3 votes, 60% preferred, no tie at the top) is ranked right after fit for everyday and reasoning prompts in Automatic. Fastest, Highest Quality, Manual and coding are unchanged, and the routing reason names the votes. Unit tests cover vote validation, the board, the thresholds, consent, deletion, Private refusal and routing with a favourite that fits and one that does not. Live check with Qwen 2.5 Coder 7B and Qwen 2.5 VL 7B: both answers streamed with names blurred, the vote revealed names and measured speed, and the leaderboard updated. With three votes for the VL model and the option on, `/api/route` picked it for *What should I cook tonight?* with *Your arena favourite for everyday prompts: preferred in 3 of 3 votes*. A coding prompt still went to the Coder model. Off, the pick was unchanged. Stop mid-answer saved nothing, and Private Session revealed the answers without saving the vote. Not checked: users comparing more than two models over many sessions.

**Result card, released in v0.46.0.** A Quick baseline offers a shareable picture of the measured result, built from the allowlisted report and hardware model names only. See [plan G](ROADMAP-PILOT.md#g-share-a-hardware-result).

**Packaged first-run pass, released in v0.46.0.** The CI installer for 28d5267, its hash matching the build's checksum list, was installed silently to a scratch folder on the development PC and run with an empty profile. It ran Scan to table, the arena and Benchmark with no engine or model and showed their empty states. From Scan to table, **Set up a model for images** opened setup on Images. The CUDA engine (762.7 MiB) installed in about a minute, setup suggested Gemma 3 12B Vision (9.4 GB) and downloaded and verified it in about 3 minutes. It loaded and answered the test prompt. The 12 sample receipts then read in about 2 minutes. 71 of 72 values matched the answer key; the one miss was the capitalisation of *Binder clips*. Receipt 07 went to review for its total. Receipt 03 also went to review: Gemma's strip readings invented text, so its tax was not found again. No wrong value was marked checked. A restart reopened without setup, kept the model and listed the saved table. Fixed afterwards in source and checked live on the same profile: setup's last step offered to return to an assistant, Benchmark My PC had no eligible model with only Gemma installed (its baseline now ran at 92.7 tokens/s, missing the arithmetic check because Gemma answers 17), and setup suggested a 3B download while Gemma was loaded. A first run on a separate Windows account later passed. Not covered: Windows 10, SmartScreen and the Start menu shortcut.

**First-run and Scan to table fixes, unreleased.** The published 0.46.0 setup, its hash matching the release, was run from an empty profile as a new user would. Ten generated receipts and six generated invoices, crumpled, tilted, dim, blurred or up to 60 lines long, were then read with Gemma 3 12B Vision on the development PC. In 0.46.0 one receipt was marked Checked with the wrong date and currency, eight of ten receipts waited for review, and the two longest invoices came back blank. After the fixes, Gemma had five receipts Checked with every value right, and each of the other five had a real reading error or a date only the owner can settle. No invoice was blank. Gemma still misreads the 36- and 60-line invoices, which stay in review. Qwen 2.5 VL 7B read both with every value right and the 60-line one was Checked, but it sent more of the receipts to review. Across both models no row was Checked with a wrong value. The 12 bundled samples gave 9 Checked and 3 in review with Gemma. If both readings make the same mistake in an invoice number, no sum can reveal it. The photos are generated, so real phone photos remain untested. The changes are listed in the [changelog](../CHANGELOG.md).

### Changes in v0.46.0

**Scan to table** turns receipts and invoices into a table whose values each point to where they were found, with totals re-added by code and uncertain rows under Needs review. **Model arena** compares two installed models blind and builds a personal leaderboard that can guide Automatic with consent. **Benchmark My PC** offers a shareable result card. See the [0.46.0 changelog](../CHANGELOG.md) and the [release checks](ROADMAP-EVIDENCE.md#windows-0460-release-checks).

### Changes in v0.45.1

Setup suggests a direct-answer model for everyday chat, Gemma 3 12B Vision on 12 and 16 GB cards instead of the DeepSeek-R1 reasoning model. Before setup, the app no longer names a model that is not installed. The diagnostics bundle and saved chats no longer show your folders, account or computer name. See the [0.45.1 changelog](../CHANGELOG.md) and the [release checks](ROADMAP-EVIDENCE.md#windows-0451-release-checks).

### Changes in v0.45.0

**Create my AI assistant** turns one plain description into a reviewed Private Space with a name, preset, answer mode, files, suggested questions and an optional review-first report, each choice shown with the words behind it. When the assistant needs a model or the engine, **Set up** opens the setup wizard on that task and returns to the assistant. Each assistant keeps its own model and answer mode. See the [0.45.0 changelog](../CHANGELOG.md) and the [release checks](ROADMAP-EVIDENCE.md#windows-0450-release-checks).

### Changes in v0.44.0

**Correct this answer** turns a wrong fact into a versioned local check that any installed model can run, with each miss explained and the correct answer kept out of the prompt. **Check first** runs your checks and the print-shop sample on the current and proposed performance profile before switching, recommends keeping the current one on a regression, and keeps the replaced setup so **Restore** can bring it back and check it again. See the [0.44.0 changelog](../CHANGELOG.md) and the [release checks](ROADMAP-EVIDENCE.md#windows-0440-release-checks).

### Changes in v0.43.0

Setup explains its suggested model, names the main limit on this PC and offers an alternative. Its final review separates estimated fit, a received reply and passed checks. **Run a benchmark** shows a report card for each run and compares two models on the same case, with correctness deciding before speed. In a Space, owners record decisions linked to exact passages, and staff copies need owner approval before export. See the [0.43.0 changelog](../CHANGELOG.md) and the [release checks](ROADMAP-EVIDENCE.md#windows-0430-release-checks).

Recruit separately for Windows first runs and Linux or macOS preview interest. Record physical hardware separately from simulated budgets, VMs and forced CPU runs. Exclude preview interest, repeat tests and maintainer checks from both pilot counts.

## Pilot development priorities

**First decision.** Help a new user answer “Which model should I try on this PC, and how will I know it works for me?” Start with the existing setup wizard, then connect it to task results. Preserve a direct path to Chat. Keep detailed controls in Power.

The [Windows pilot plan](ROADMAP-PILOT.md) defines the smallest useful changes, acceptance checks, code references and fallback scope. All seven entries below describe **planned additions** to v0.42.1. A1, A2, B1, B2 and C steps 1–2 shipped in v0.43.0. Track implementation, validation and release separately.

| Order | Outcome | Evidence to collect |
| --- | --- | --- |
| A · [Personalized setup](ROADMAP-PILOT.md#a-personalized-setup) | Explain why a model fits and offer an alternative before download | First useful answer without help, honest test labels, offline restart and unchanged default on cancel |
| B · [Personal AI report card](ROADMAP-PILOT.md#b-personal-ai-report-card) | Choose a setup using checks from the user’s work | Show failures, time and memory together. Reject unsupported comparisons and keep unverified results separate |
| C · [Private workspace decisions](ROADMAP-PILOT.md#c-decisions-in-private-spaces) | Turn conflicting documents into an approved daily procedure | Verify both sources, the three job decisions and a changed-source warning without disclosing ledger amounts |
| D · [Corrections as tests](ROADMAP-PILOT.md#d-turn-a-correction-into-a-test) | Save an approved correction as a repeatable local check | Reproduce a miss and a pass. Keep answers out of the prompt and respect private sessions |
| E · [Configuration protection](ROADMAP-PILOT.md#e-protect-a-working-configuration) | Keep a working setup when a faster one breaks a task | Show a regression before applying, restore after interruption and verify after restart |
| F · [Memory recovery](ROADMAP-PILOT.md#f-recover-from-memory-pressure) | Recover a draft and retry safely after a failed load | Demonstrate no lost work, duplicate actions or silent precision changes |
| G · [Community hardware results](ROADMAP-PILOT.md#g-share-a-hardware-result) | Share a reviewed, reproducible summary voluntarily | Prove redaction, provenance and local-only preview before inviting submissions |

**A, model selection and final review — released in v0.43.0.** Setup now shows one reason, the main constraint and an alternative, and its final review distinguishes estimated fit, a received reply and passed checks. See the [pilot record](ROADMAP-PILOT.md#a-personalized-setup) for what was verified and what remains. **B, a first report card — released in v0.43.0.** One installed model, the built-in print-shop case and a card that shows failures, timing and memory together. B step 2 adds a matched two-model comparison in which correctness decides before cost. **C, decisions in Private Spaces — steps 1 and 2 released in v0.43.0.** Owners record a rule linked to exact passages. Approved decisions reach chat in that Space, and a changed or removed file sends them back for review. A staff copy shows the rule behind each line, withholds private amounts and needs owner approval before export. **D, corrections as checks — step 1 released in v0.44.0.** **Correct this answer** saves one corrected fact as a versioned local check that any installed model can run, with the correct answer kept out of the prompt and each miss explained. **E, protecting a working configuration — step 1 released in v0.44.0.** **Check first** runs the same tasks on the current and proposed performance profile before switching, recommends keeping the current one on a regression, and keeps the replaced setup so it can be restored and checked again. **Create my AI assistant — released in v0.45.0.** One plain description becomes a reviewed Private Space with instructions, answer mode, files, suggested questions and an optional review-first report, and sets up a missing model through the setup wizard. **Current implementation target — first-run testing of Create my AI assistant with independent users, then E step 2 (model replacement and quantization changes) or B step 3.** Limit D and E to independently testable changes. Handle F whenever a reproducible failure threatens work. Start G with reviewed exports.

**Scope control.** First-run testing continues on the current release. New capabilities enter promotion only after validation in the distributed build. Keep the last working version available if a change is unfinished. Track first-run and repeat-use results against the [pilot targets](#after-the-first-answer), independently of feature completion.

## Next Windows iteration

**[Windows feature acceptance checks](WINDOWS-ACCEPTANCE.md)**

These engineering investigations support the [pilot priorities](#pilot-development-priorities). Continue them when they resolve a pilot blocker or after the two leading outcomes are validated. Every speedup must be lossless or clearly labelled and opt-in, and is measured with coding and tool-call pass rates beside tok/s.

1. **Large MoE models on 8 and 12 GiB.** [Re-measured on engine b13171](benchmarks/8-12-gib.md#re-measured-on-engine-b13171-december-18-2026), Vulcaris's placement is within 1% of llama.cpp's own for Qwen 3 30B-A3B and Qwen 2.5 Coder 7B, with matching or better coding and tool results and up to 0.8 GiB less VRAM. [Pinned expert loading](ROADMAP-EVIDENCE.md#faster-prompts-and-safer-gpu-headroom-for-moe-in-v0360) processes 12K-token prompts 34–39% faster on 8 and 12 GiB budgets. Next: more MoE models and physical 8 and 12 GiB cards; the budgets so far are simulated on a 16 GiB card. Compare adaptive placement, cache choices and CPU fallback against pinned baselines, keeping accuracy failures.
2. **Tool-calling reliability.** The [12-task suite](ROADMAP-EVIDENCE.md#tool-calling-suite-in-v0380) runs from the CLI and Compare profiles, and [text tool-call recovery](ROADMAP-EVIDENCE.md#tool-calls-written-as-text-in-v0390) raised Qwen 2.5 Coder 7B from 60% to 75% of runs. Next: report the suite in Benchmark My PC.
3. **Memory pressure and recovery.** Adapt when other apps take GPU memory or RAM, recover from out-of-memory errors without losing the conversation, and load very large models reliably. [Spill warnings](ROADMAP-EVIDENCE.md#spill-warnings-in-v0361) are the current foundation.
4. **Newer MoE architectures.** Validate memory estimates for hybrid MoE families such as Qwen 3 Next before listing them as tested.
5. **Lossless speedups.** Batch and expert-placement tuning that keeps results unchanged. A [small draft model](ROADMAP-EVIDENCE.md#draft-model-speculative-decoding) was measured and not adopted: on Qwen 3 30B-A3B it needed about 2.5 GiB more VRAM and slowed new text by 3–50%.
6. **Update safety.** Test profile and data compatibility when the previous version opens after a newer one has run. Repeat the [live in-app update](ROADMAP-EVIDENCE.md#live-in-app-update-from-v0390-to-v0400) on a clean account and on Windows 10. Later: winget and Microsoft Store packages.
7. **Client coverage.** Qualify real client versions and tasks, concurrent requests, cancellation isolation and optional Docker Desktop connectivity without exposing the service to the LAN. Keep arbitrary command execution out of the connectivity test. Qualify [parallel requests](ROADMAP-EVIDENCE.md#parallel-requests-in-v0310) on more models, larger contexts, lower-memory GPUs and real client workloads before enabling more than two slots by default.

**Open decision: when is a shorter GPU-resident context better than a longer one with CPU assistance?** The [context study](GUIDE.md#reproduce-the-windows-context-study) and [first FP16 screen](ROADMAP-EVIDENCE.md#windows-context-screen) found faster shared tasks at 8K, a missed citation, and longer material only the 16K plan could accept. The [reef comparison](ROADMAP-EVIDENCE.md#reef-survey) and [eclipse study](ROADMAP-EVIDENCE.md#eclipse-study) found no winning plan. The [desktop study](GUIDE.md#windows-desktop-responsiveness-study) found a large slowdown under simulated pressure. Keep the estimate provisional. Repeat with unseen documents across days and test recovery on a physically disconnected network. Resolve it with a predeclared, matched comparison that checks answers before speed, measures the whole interaction including Stop and recovery, repeats in reversed order and across days, and recommends a shorter context only for workloads it completes reliably. **Done when** a second tester can replay a sanitized report, see both successes and losses, and verify that no conversation or document was silently shortened.

## Recent releases

Each entry links to its method and results. Earlier milestones are in the [evidence record](ROADMAP-EVIDENCE.md) and the [engineering reference](ROADMAP-REFERENCE.md).

- [v0.46.0](ROADMAP-EVIDENCE.md#windows-0460-release-checks) adds Scan to table, Model arena and a shareable result card.
- [v0.45.1](ROADMAP-EVIDENCE.md#windows-0451-release-checks) suggests a direct-answer chat model, fixes empty-profile labels and keeps folders and account names out of diagnostics.
- [v0.45.0](ROADMAP-EVIDENCE.md#windows-0450-release-checks) creates an AI assistant from one plain description and sets up the model it needs.
- [v0.44.0](ROADMAP-EVIDENCE.md#windows-0440-release-checks) turns corrections into local checks and checks a performance profile before switching, with a restorable previous setup.
- [v0.43.0](ROADMAP-EVIDENCE.md#windows-0430-release-checks) explains setup choices, adds benchmark report cards and two-model comparison, and adds owner decisions and reviewed staff copies in Spaces.
- [v0.42.1](../CHANGELOG.md) tightens Studio access checks, shows setup progress and verifies engine downloads.
- v0.42.0 introduces Vulcaris, formerly BenchLM, and adds reviewable feedback reports. [Install the first Vulcaris release manually](guide/start.md#upgrade-or-uninstall).
- [v0.41.0](ROADMAP-EVIDENCE.md#fallback-after-a-failed-first-start-in-v0410) offers to open the previous version when the desktop closes or fails before its first window loads after an automatic update.
- [v0.40.0](ROADMAP-EVIDENCE.md#engine-updates-with-a-speed-check-in-v0400) updates the llama.cpp engine only when the new build is measured to be no slower on your PC, and rolls back in one step.
- [v0.39.0](ROADMAP-EVIDENCE.md#tool-calls-written-as-text-in-v0390) turns tool calls written as text into real tool calls, streamed or not.
- [v0.38.0](ROADMAP-EVIDENCE.md#tool-calling-suite-in-v0380) adds a repeated 12-task tool-calling suite to the CLI and Compare profiles.
- [v0.37.0](ROADMAP-EVIDENCE.md#speculative-decoding-in-v0370) adds opt-in speculative decoding from repeated text, labelled Wording may vary: 3.5–8.5× faster when a reply repeats the prompt and up to 4% slower when it does not.
- [v0.36.0](ROADMAP-EVIDENCE.md#faster-prompts-and-safer-gpu-headroom-for-moe-in-v0360) loads RAM-resident MoE experts into pinned memory and [compares each benchmark](ROADMAP-EVIDENCE.md#benchmark-check-after-updates) with the same setup measured before an update. [v0.36.1](ROADMAP-EVIDENCE.md#spill-warnings-in-v0361) fixes a false shared-memory warning.
- [v0.35.0](ROADMAP-EVIDENCE.md#own-files-pinned-downloads-and-reasoning-in-v0350) pins catalog downloads to Hub commits, recognizes every tensor format in the pinned engine and adds an opt-in reasoning cap.
- [v0.34.0](ROADMAP-EVIDENCE.md#settings-in-effect-in-v0340) lists every engine setting in effect, labelled full quality, wording may vary or reduced precision.
- [v0.33.0](ROADMAP-EVIDENCE.md#model-discovery-in-v0330) reviews split, folder and dynamic-quantization GGUF repositories and records each download's revision, license and per-part SHA-256.
- [v0.32.0](ROADMAP-EVIDENCE.md#acceleration-check-in-v0320) checks each GPU and the CPU with a real model and adds an optional Vulkan engine.
- [v0.31.0](ROADMAP-EVIDENCE.md#parallel-requests-in-v0310) runs two requests at once when both fit and queues the rest fairly by client.
- [v0.30.0](ROADMAP-EVIDENCE.md#live-resource-monitor-in-v0300) shows 10-minute CPU, memory, GPU, temperature, power, context, queue and request-speed history.
- v0.24.0–v0.29.0 added the [installer](ROADMAP-EVIDENCE.md#windows-installer), [model discovery](ROADMAP-EVIDENCE.md#windows-model-discovery-in-v0250), [signed updates](ROADMAP-EVIDENCE.md#windows-update-verification-in-v0260), [adaptive expert placement](ROADMAP-EVIDENCE.md#adaptive-expert-placement-in-v0270), an [experimental AMD HIP engine](ROADMAP-EVIDENCE.md#experimental-amd-hip-engine-in-v0280) and the [connection center](ROADMAP-EVIDENCE.md#connect-to-benchlm-in-v0290).

## Delivery order

The [pilot plan](ROADMAP-PILOT.md) sequences near-term work across these enduring milestones. A and B deliver parts of 1 and 2, C and D advance 3, E and F extend 1, and G helps collect evidence for 4. Completing a pilot feature does not close its full milestone.

| Priority | User outcome | Dependency |
| --- | --- | --- |
| Active · [Ready for first users](#now-ready-for-first-users) | Five people get a useful answer unaided. [Review repeat use and blockers](#after-the-first-answer) across the pilot. | Current release |
| Continuing · [1. Trust the recommendation](#1-trust-the-recommendation) | Know what this PC can sustain and undo a poor choice | Current Windows baseline |
| Qualifying · [2. Find and install models](#2-find-and-install-models) | Discover a compatible model and recover from setup problems | Fit and evidence labels from 1 |
| Next · [3. Build a private assistant](#3-build-a-private-assistant) | Reuse instructions, knowledge and permissions across chats | Stable local model identities and context limits |
| Continuous · [4. Qualify Windows hardware](#4-qualify-windows-hardware) | Know which devices and packages have actually passed | Collect now, qualify each claim independently |
| Following · [5. Connect tools and clients](#5-connect-tools-and-clients) | Complete useful work with bounded authority | Assistant scopes, isolation and recovery |
| Following · [6. Coordinate models](#6-coordinate-models) | Compare answers and delegate work without exhausting the PC | Per-task evidence and resource limits |
| Later · [7. Connect remote providers](#7-connect-remote-providers) | Use authorized remote models alongside local ones | Explicit data boundaries and a complete offline path |

Windows reliability, privacy, accessibility and regression testing apply throughout. Work on discovery and assistants can begin as their prerequisites land. Cloud, distributed execution and preview platforms do not block a stable local Windows release.

### 1. Trust the recommendation

Connect **Detect my PC → Choose a task → Benchmark → Optimize → Apply → Verify → Restore** into one workflow.

- Compare stock auto-fit, the shipped plan and an independently tuned native baseline. Keep tuning fixtures separate from confirmation. Retain failures, retries, cancellations, cold starts and tuning cost. Report uncertainty across fresh sessions and separate days.
- Rank chat, programming, document analysis, reasoning, vision, offline research and agent work independently. Keep functional correctness, output format and completion separate. Continue investigating recurring prediction failures with new examples and counterbalanced prompts.
- Explain effective device placement, context, cache precision, CPU threads, batch sizes, memory reserve and any runtime fallback. Revalidate stale presets after model, runtime or hardware changes. Save the last working setup atomically.
- Distinguish advertised context, loadable context and reliable recall. Test growing conversations, cached follow-ups, scanned pages and multiple files. Warn before pressure becomes unsafe and offer a reversible alternative.

**Done when** an ordinary user can verify a change after restart, see why a faster candidate failed and restore a known working setup after an interrupted write or failed launch. Follow the [comparison protocol](ROADMAP-VALIDATION.md#comparison-protocol), [optimization checks](ROADMAP-VALIDATION.md#stage-2-transparent-optimization), [adaptive inference checks](ROADMAP-VALIDATION.md#stage-3-adaptive-inference) and [long-context tests](ROADMAP-VALIDATION.md#stage-5-long-context).

### 2. Find and install models

Build a model library that answers **“Will this run here, and which file should I choose?”** before a large download.

- Implemented: curated catalog, local import, Hugging Face discovery with split, folder and dynamic-quantization files, license and revision records, pinned catalog commits and per-part SHA-256. Next: a live multi-part Hub download, model cards, compatible-file filtering across more families and vision repositories, installed models searchable offline, and a storage view of models, engines and caches.
- Recommend quantization, context and vision projectors using available RAM, VRAM, disk, task and backend. Qualify more projector families, extreme image aspect ratios and multi-day vision runs. Detect split files, missing components, incompatible templates, duplicate weights and partial downloads. Support resume, repair and safe removal.
- Qualify GPT-OSS first, then evaluate additional families such as Mistral, Mixtral and Phi. Record the exact architecture, quantization, runtime, license, tool behavior and hardware tested. Do not run downloaded repository code to inspect a model.
- Extend Hardware Lookup with workload-specific results, sample counts, recency, confidence and conflict handling. Offer a field-level preview before any benchmark export.

**Done when** a first-time user can choose a compatible file, interrupt and resume its download, verify it, get a first answer, disconnect and relaunch. A corrupt file or unsupported model must produce an actionable explanation. See [hardware intelligence checks](ROADMAP-VALIDATION.md#stage-7-hardware-intelligence).

### 3. Build a private assistant

Give people an **Assistant Studio** built on the existing modes, Private Spaces and memory. Start with a local assistant that can be created without writing a system prompt.

- Create, preview, save, duplicate, edit and delete named assistants. Support instructions, personality, conversation starters, preferred and fallback models, generation settings and optional icons.
- Attach knowledge collections, define memory scope and retention, and select allowed tools. Keep permissions visible. Support local-only assistants even when remote providers are configured.
- Search, pin, organize, archive and branch conversations. Preserve which assistant version and model produced each reply. Keep simultaneous chat sessions independent when switching models.
- Add portable, versioned templates with a preview of requested permissions. Exclude secrets, private files, memory and credentials by default. Imported assistants start without tool or network grants.
- Improve OCR, source refresh, citation inspection and encrypted backup and restore for private workspaces.

**Done when** a user can build a tutor from course notes and a coding assistant from a repository, switch between them, restart offline and verify that neither can access the other’s private material. Test export, import, revocation and deletion.

### 4. Qualify Windows hardware

Prioritize a CPU-only 8 GB laptop, integrated graphics with 16 GB shared RAM and physical 4–8 GB GPUs. Follow with 12 GB cards and larger workstations. Track CPU fallback, NVIDIA CUDA including older RTX cards, AMD and Intel Vulkan, Intel Arc, discrete Radeon and Ryzen AI Max shared memory with the experimental HIP engine, and publish results separately by device. Verify backend selection and actual acceleration on each claimed combination.

Measure clean installation, upgrades, offline setup, driver failure, storage pressure, AC and battery behavior, thermals, sustained performance and recovery. Record exact builds and drivers, and which monitor sensors (temperature, power, GPU memory) each device reports. Treat multi-GPU placement as experimental until per-device memory and failure handling are proven.

**Done per device** when the [physical qualification matrix](ROADMAP-VALIDATION.md#physical-qualification-matrix) links to a packaged install-to-answer run, a recovery test and a reproducible workload result. Keep untested rows visible.

### 5. Connect tools and clients

- Expand the local MCP connector into a permission manager. Support tool discovery, input preview, per-assistant grants, read-only defaults, revocation and reviewable history. Require confirmation before consequential actions.
- Give agents scoped folders, isolated worktrees, bounded runs, cancellation and reviewable changes. Preserve Windows AppContainer isolation for generated code. Stop safely if verification fails.
- Extend scheduled workflows, reusable skills and project automation with clear ownership and failure recovery. Test interrupted jobs, stale permissions and offline operation.
- Maintain OpenAI and Anthropic compatibility for local clients. Test streaming, tool IDs, malformed inputs, cancellation, authenticated access and concurrent requests. Preserve loopback defaults and existing integrations.

**Done when** a representative coding task passes executable tests through supported clients, denied actions stay denied, and a user can stop, inspect and undo work. Report first-attempt and eventual success using the [agent reliability suite](ROADMAP-VALIDATION.md#stage-6-agent-reliability).

### 6. Coordinate models

Extend Second Opinion into side-by-side comparison, review and synthesis. Start with sequential local execution on memory-limited PCs. Test concurrent loading only when the combined model, cache, workspace and desktop reserve fit. Show queue state, per-model timing and which model contributed each result.

Support manual selection, task-based routing and a user-approved handoff from a smaller model to a more capable one. Compare single-model and coordinated workflows on the same tasks, including failures, energy or resource cost where measurable, and time to a verified result.

**Done when** users can compare two models, cancel one independently, recover after memory pressure and inspect the handoff without losing work. Require evidence of a task benefit before enabling automatic coordination.

### 7. Connect remote providers

Start with explicitly configured local and self-hosted OpenAI-compatible endpoints. Then test hosted OpenAI-compatible services and provider-specific adapters. Candidate integrations include OpenAI, Anthropic, Gemini, Mistral, Groq, MiniMax and OpenRouter. Publish a capability matrix for each tested provider and model. A compatible API shape alone does not qualify an integration.

- Disable remote providers by default. Store credentials through the operating system. Support key rotation, revocation, usage reporting, spending limits and clear handling of missing price data.
- Identify the destination before sending. Preview outgoing history, instructions, attachments, memory and tool results. Keep local-only content excluded. Require explicit authorization to cross a provider boundary.
- Test revoked keys, outages, quota exhaustion, partial responses and attempts to bypass Offline Lock. Keep local chats usable through every failure. Never silently retry a private request with another provider.

**Done when** a user can compare an approved local and remote reply in one workspace, verify what left the PC, revoke access and continue offline. Verify the lock with network tests covering chat, tools, scheduled workflows and fallback paths.

## Windows release criteria

Define the supported scope of v1.0 from demonstrated user journeys. Record exclusions and open issues. Future capabilities can ship independently after meeting their own criteria.

- [ ] **First use.** Verify a clean Windows install, first local answer, offline restart, engine repair, model recovery and upgrade without losing chats, projects, models or profiles.
- [ ] **Trust.** Verify source and packaged isolation, loopback protections, privacy controls, sanitized exports, exact 17-package audit, dependency licenses and published checksums. Verify a signed installer before declaring stable distribution. The in-app update, previous-version fallback and engine rollback have passed live checks on one PC.
- [ ] **Reliability.** Exercise overnight sessions, concurrent clients, cancellation under pressure, interrupted writes and power loss. Compare against agreed per-device budgets for correctness, memory, startup, responsiveness and sustained performance.
- [ ] **Usability.** Review Basic and Power on laptop displays, high DPI and large text. Test keyboard-only navigation, screen readers, focus recovery, readable errors and empty states. Verify the packaged screens and main interactions.
- [ ] **Distribution.** Match version, release notes, documentation, screenshots and binaries. Smoke-test downloaded assets independently. Publish only with explicit authorization.

## Long-term expansion

| Direction | Entry condition | Evidence required |
| --- | --- | --- |
| [Advanced inference](ROADMAP-VALIDATION.md#stage-8-advanced-inference) | A reproducible single-PC bottleneck | Evaluate CPU/GPU overlap, expert placement, speculative decoding, cache strategies and alternative backends individually. Keep only repeatable gains that preserve quality and recovery |
| [Distributed inference](ROADMAP-VALIDATION.md#stage-9-distributed-computing) | A stable local baseline and explicit peer consent | Authenticate peers, bound transfer and memory, test disconnects and distinguish capacity gains from speed gains |
| Cross-platform desktop | Explicit authorization to resume | Requalify macOS Apple Silicon with Metal and Linux x64 with CPU, CUDA and Vulkan. Verify packaging, signing where applicable, offline use, isolation and recovery independently |
| Voice and companion devices | Stable local permissions and recovery | Evaluate local speech, opt-in pairing, revocation, sync conflicts and idle cost. Assess Windows and Linux ARM64 separately |

## Maintaining this plan

For each iteration, identify the user outcome, run the [engineering checks](ROADMAP-VALIDATION.md#every-iteration), and update this roadmap in the same commit. Record scope as **Planned → Implemented → Validated → Released**. Aim for about one stable release a week, so that users and code-signing approvals see fewer, fuller updates. Mark blocked prerequisites explicitly. A source change, a physical result on one PC and a published package are separate milestones.

Keep the next decision and unresolved risks here. Put detailed measurements, failed attempts, build identifiers and replay instructions in linked evidence records. Keep private evidence local. The [engineering reference](ROADMAP-REFERENCE.md) preserves earlier designs and history. Its provisional version numbers do not set this schedule.
