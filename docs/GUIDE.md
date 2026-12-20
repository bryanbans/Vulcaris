# Vulcaris technical guide

[User guide](README.md) · [Project overview](../README.md)

[Install](#install) · [Models](#models) · [Your own GGUF](#open-your-own-gguf) · [Hardware](#hardware) · [Coding tools](#connect-coding-tools) · [Build from source](#quick-start-from-source)

## Install

### Windows desktop

1. [Download the Windows x64 installer or ZIP](https://github.com/bryanbans/Vulcaris/releases/latest) and [verify the checksum](guide/start.md#verify-the-windows-download). Version 0.46.0 is unsigned.
2. Select **Install and open** or extract the ZIP and open **Vulcaris.exe**. [Upgrade and uninstall](guide/start.md#upgrade-or-uninstall).
3. Ask a question or use **+** to attach a file. To replay setup, open the [five-step setup wizard](guide/start.md#setup-wizard) in the sidebar.

The ZIP also includes the CLI, license notices, and **WINDOWS-NOTICES.md** with links to the Microsoft Visual C++ and WebView2 prerequisites. [Verify the ZIP’s SHA-256 checksum](https://github.com/bryanbans/Vulcaris/releases/latest/download/windows-SHA256SUMS.txt).

### Build the Windows installer

Use a clean Windows x64 build checkout with Python 3.12 and [Inno Setup](https://jrsoftware.org/isinfo.php) 6.7.3. Run these commands from the repository root, substituting the path to your compiler.

~~~powershell
.\packaging\build_exe.ps1
.\.build-venv\Scripts\python.exe packaging\package_windows_release.py
.\.build-venv\Scripts\python.exe packaging\build_installer.py "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
~~~

The last step reads the audited ZIP in `dist/github`, checks its digest, packages its complete contents and adds the installer digest to the Windows manifest. It refuses to overwrite an existing installer. Verify installed files against the ZIP in a disposable Windows profile. Exercise a running-app upgrade, restart, downgrade rejection and uninstall before publication.

### Windows terminal

The same ZIP includes a standalone terminal executable:

~~~powershell
.\vulcaris-cli.exe hardware
.\vulcaris-cli.exe setup --dry-run
.\vulcaris-cli.exe recommend --workload chat
~~~

[Build from source](#quick-start-from-source) · [Desktop and CLI packaging](#standalone-executables-no-python-required)

## Guided workflows

Open **Guides** in either workspace, or choose a task from the start of a new chat.

- **Connect to Vulcaris.** Open the connection center in Basic or Power for VS Code, Continue, Claude Code, Codex CLI, OpenCode, Open WebUI and compatible applications. Test the local API and check for a completed external request before sharing project files. [Connection guide](guide/tools.md#verify-a-coding-client).
- **Ask about files.** Choose documents, scans, or images and review which files are ready. If a scan needs a vision model, start it and retry from the guide. If weights or a projector are missing, use **Open Models**, then return to the guide in the same chat. Your draft stays in the composer.
- **Run a benchmark.** Choose a case and one or two compatible installed models. The guide shows what the case checks and gives a time estimate when previous passing runs are available. Results show checks passed, elapsed time, and peak GPU memory when measured. Use **Advanced benchmarks** for run details and export.

Use the **Power** workspace for the full navigation, tuning, and diagnostics.

## Terminal workspace

On Windows, open PowerShell or Windows Terminal in the extracted release folder and run `.\vulcaris-cli.exe terminal`. For the Python package or a platform preview with the CLI installed, run `vulcaris terminal`. The workspace stays in the shell.

- **Chat.** Type a prompt and press **Enter**. Replies stream in the terminal. Use `/cancel` to stop at the next streamed event and `/clear` to clear this session's in-memory chat.
- **Models.** Press **Enter** with an empty prompt to take the next suggested setup step, or use `/setup`, `/recommend`, `/pull MODEL`, and `/start MODEL`. Pause or resume a download with `/pause MODEL` and `/resume MODEL`. Use `/offline on` or `/offline off` to change Offline Lock. If launch fails, inspect **Logs**, try `/cpu` for the active model, or run `/repair` to reinstall the engine.
- **Activity, Logs, and Connect.** Inspect local API requests, available GPU and RAM readings, engine output, and setup snippets for Codex CLI and Claude Code.

Press **Tab** to cycle through views, **Up/Down** to scroll, and **Ctrl+C** or `/quit` to exit. Use `--no-color` for plain text colors and `--port PORT` for a different loopback port. The terminal stops a server it started. With `vulcaris terminal --attach`, it leaves the existing server running and engine setup stays with the original session.

## Models

Open **Models** to see download sizes, available local weights, and estimated memory fit. Start with a model suited to your task.

| Model | Use it for | Weight download |
| --- | --- | ---: |
| Qwen 2.5 Coder 7B | Local coding help and general text chat | 4.36 GB |
| Qwen 2.5 VL 7B | Images, screenshots, and text chat | 5.15 GB + vision projector |
| DeepSeek-R1 Distill Qwen 14B | Text reasoning and technical workflows | 8.37 GB |
| Qwen3 30B-A3B | Exploring a larger model with GPU and system RAM offload | 17.28 GB |

Weight size excludes scratch space and runtime memory. [See the full model and compatibility manifest](../vulcaris/manifest.json).

## Model routing

In local Studio Chat, choose **Model** beside the prompt in Basic or Power. The default is **Automatic**. Studio remembers this preference in the current browser. Selecting a model from the header or applying custom tuning switches to **Manual**. The response style menu controls instructions independently. The runtime profile controls cache precision for a particular launch.

**See why a model ran.** Expand the selection above the message box. It shows the task category, memory placement, context window, cache precision, and free GPU memory when reported. New replies record the model name in the conversation. A multi-model conversation may take time to switch because Studio keeps one model loaded.

- **Automatic** uses local rules based on the request, response style, and attachments. Simple questions favor small models. Coding prompts favor local test results. For ordinary documents the router also estimates how much context is useful. A scan or image requires a vision model and matching projector. A PDF with selectable text does not need OCR. The existing limit of eight scanned pages per import applies.
- **Fastest** ranks GPU residency before generation speed. A median of successful local calibration runs provides the speed estimate for measured models. Generation speed excludes model switching time. Cache precision can drop to Q4 where supported.
- **Highest Quality** favors evidence for code and otherwise uses context, model capacity, and cache precision as estimates. A larger model is no guarantee of a better answer. It may split work across GPU and RAM.
- **Manual** leaves the selection to you. Use this for repeatable comparisons or when a request is misclassified. If a scan needs vision, start a compatible model first.

**Teach the router about your hardware.** Run the following from the extracted Windows folder with Studio closed. Substitute an installed model ID and repeat for each model. Calibration measures speed. The coding suite measures independently checked tasks and requires working Python isolation.

```powershell
.\vulcaris-cli.exe calibrate qwen2.5-coder-7b
.\vulcaris-cli.exe eval-coding qwen2.5-coder-7b
```

The router checks the installation and GPU name before using results. It ignores demos and unverified imported measurements. For coding it prefers models with passing tasks on the current full suite, then ranks the fraction passed across those runs. Personal coding cases can provide evidence where suite data is missing. A partial score describes individual tasks. Review the actual checks before trusting a fix. Without passing results, the decision is labeled as an estimate.

**Memory and scope.** Automatic modes consider available RAM, GPU memory, the GPU reserve, and the estimated size of the conversation and sources. They allow for memory released by unloading the current model. They can adjust the context window and cache precision, and avoid plans requiring disk spill. Token counts and memory fit are estimates. If no candidate fits, shorten the conversation or use Manual to tune the model yourself. If a run is busy, wait and retry. Routing never downloads weights, invokes an external agent, or changes queued Projects assignments. API clients and terminal sessions have their own model controls.

## Hardware

| Platform | What you can use today |
| --- | --- |
| Windows x64 with NVIDIA CUDA | Downloadable app and CLI. Live inference, document chat, and API activity have been exercised on a GeForce RTX 5070 Ti. |
| AMD and Intel | Vulkan is an engine path. Windows x64 also has an [experimental native AMD HIP setup](guide/models.md#try-native-amd-hip-on-windows). An integrated Radeon passed the [acceleration check](#acceleration-check) with Vulkan. Radeon discrete, Ryzen AI Max and Intel Arc are not yet checked. |
| Apple Silicon | The repository includes a macOS build script and a Metal engine path. The current release’s desktop download is for Windows x64. |
| CPU | A CPU backend is available for compatible models. Check the model’s RAM needs and expect speed to depend on the host. |

Vulcaris detects physical CPU cores on Windows, macOS, and Linux to size `llama-server` threads (`-t`) instead of halving logical threads. When a model spills from GPU VRAM into system RAM, Vulcaris raises the prompt batch size (`-b 2048 -ub 2048`, capped at the context length) and reserves compute-buffer VRAM so long prompts process faster without hurting decode speed. Full-GPU and CPU-only launches keep the default batch size.

Vulcaris shows estimates before you download. For actual results on your machine, switch to **Power**, open **Hardware & benchmarks**, and run a calibration or a repeatable task. [See the benchmark and sandbox details](#multi-task-coding-benchmark-eval-coding-v2).

### Faster placement check

When part of a model has to sit in system RAM, the split between GPU and RAM sets the speed. The first time such a model starts, Vulcaris times its own placement and llama.cpp's built-in fit (`--fit on`) with the same engine, weights, context, and cache. It keeps llama.cpp's fit only when that decodes at least 2% faster, and it saves the result for that model file, those settings, that GPU, and that engine build. Later starts use the saved winner right away. If a saved llama.cpp fit stops starting, for example because less VRAM is free, Vulcaris forgets it and starts with its own placement.

The check adds one or two extra model loads to that first start. Models that fit entirely in VRAM, or that run on the CPU, skip it. The result appears in the sidebar and under **Model settings**, where **Start with the faster placement** turns the check off. From the terminal:

```powershell
.\vulcaris-cli.exe placement                                   # setting and saved results
.\vulcaris-cli.exe placement --check qwen3-30b-a3b --context 16384  # start with the faster placement now
.\vulcaris-cli.exe placement --reset                           # measure again on the next start
.\vulcaris-cli.exe placement --off                             # always use Vulcaris placement
```

Benchmarks and evaluations always use Vulcaris placement, so their results stay comparable.

### Acceleration check

An engine can list a GPU and still run slowly or wrongly on it. The acceleration check shows what works on your PC. Open **Hardware & benchmarks** and select **Check acceleration**. Vulcaris stops the current model, then loads it on each device in turn: each GPU your engines can use, then the CPU. For each device it:

- confirms every layer was placed on that device,
- asks a question with one right answer (17 + 25), and
- times a 128-token reply after a warm-up, using the engine's own timings.

| Result | Meaning |
| --- | --- |
| Verified on this PC | Every layer ran on the device and the answer was correct. |
| Partly on the GPU | The answer was correct, but some layers ran on the CPU. |
| Failed | The engine did not start, gave a wrong answer or reported no GPU placement. The reason is shown. |
| Experimental | Windows lists the adapter, but it has not been checked. |

Each GPU result is compared with the CPU for the same model, so a GPU that works but is slower than the CPU is flagged. Results are saved per engine build, device and driver, so a driver or engine update shows up as a new row. Cancelling keeps earlier results. A check takes a few minutes. Most of that is the CPU and slower GPUs.

The main engine sees the GPUs its backend supports. CUDA engines see NVIDIA GPUs only. To also check AMD, Intel and integrated GPUs on a PC with a CUDA engine, select **Add Vulkan engine**. This downloads llama.cpp's official Vulkan build b13171 (39 MB), checks its SHA-256 and installs it beside the main engine, which stays unchanged. Offline Lock blocks the download.

```powershell
.\vulcaris-cli.exe acceleration                       # saved results
.\vulcaris-cli.exe acceleration --install vulkan      # add the pinned Vulkan engine
.\vulcaris-cli.exe acceleration --check               # check every device with the smallest model
.\vulcaris-cli.exe acceleration --check --model C:\Models\model.gguf
```

Results describe one model on one PC. A larger model can fail on a device where a small one passes.

## Live resource monitor

In **Power**, open **Monitor & Logs**. **Live resources** samples this PC every 2 seconds while the page or the status bar is visible. Sampling stops 30 seconds after the last reader.

| Reading | Source | When unavailable |
| --- | --- | --- |
| CPU load | Windows performance counters | Shown as unavailable with the reason |
| System memory and committed memory | Windows memory status | Unavailable |
| GPU load, VRAM, temperature and power | NVIDIA driver (NVML) | Temperature and power are unavailable for GPUs whose driver does not report them to Vulcaris |
| Dedicated and shared GPU memory, GPU load for other vendors | Windows GPU performance counters | Unavailable when Windows counters are disabled |
| Engine dedicated and shared GPU memory, working set, CPU | The running llama-server process | Hidden until a model is loaded |
| Context in use, prompt progress and generation | llama-server slot state. With several slots, the fullest one | Shown after a model is loaded |
| Running and waiting requests | Vulcaris's local API | Always available |
| Prompt and generation speed | llama-server timing for each completed request | A dash when the engine reports no timing |

Charts cover the last 10 minutes. Gaps show periods without samples, and nothing is interpolated. Hover a chart, or focus it and use the arrow, Home and End keys, to read values at a point in time. Each chart has a data table.

Warnings appear when the measured value crosses a threshold:

| Warning | Threshold |
| --- | --- |
| GPU memory nearly full | Dedicated memory 95% or higher on a discrete GPU |
| Engine spilling to shared memory | llama-server has 1 GiB or more of shared GPU memory on a discrete GPU, not counting experts copied into RAM |
| Low system memory | Less than 10% or 2 GiB available |
| Committed memory high | 90% of the Windows commit limit |
| GPU hot | 85 °C or higher |
| Context nearly full | 90% of the context window |
| Requests waiting | A waiting request in two consecutive samples |
| Power limit, CPU busy | Three samples at 97% of the power limit; five samples at 95% CPU |

`GET /api/monitor?since=<sequence>` returns the same samples, sensor status and warnings as JSON from the loopback server. Each sample reports how long it took to collect.

## Parallel requests

Vulcaris can run more than one chat or coding request at once. Each running request has its own engine slot with the full context window, so two conversations never share or cut into each other's context. In **Power**, **Parallel requests** sets how many:

| Setting | What Vulcaris does |
| --- | --- |
| Auto (default) | Adds a second slot only when the whole model stays on the GPU and the single-request plan keeps the same context, cache precision and GPU layers. Otherwise one request runs at a time. |
| 1 | One request at a time, as in earlier versions. |
| Up to 2, Up to 4 | Uses the most slots, up to that number, that fit under the same rule. |

The setting takes effect the next time a model starts. The model status explains the choice and the extra memory it uses. If the engine runs out of GPU memory at startup, Vulcaris retries with one slot before changing anything else. Benchmarks, studies and saved-launch recovery always use one slot.

Requests beyond the free slots wait in Vulcaris's queue. When a slot frees, the next request comes from the client whose last turn was longest ago, so one tool sending many requests cannot hold up another. Clients are told apart by their User-Agent. The queue holds up to 32 requests and 16 from one client. A request that does not fit, or that waits 10 minutes, gets HTTP 429 with a `Retry-After` header. A client that disconnects while it waits gives up its place without reaching the engine. One that disconnects during a reply stops only its own request.

**Requests in progress** on the Monitor page lists running and waiting requests. **Cancel** stops one at once: a waiting request gets HTTP 400 with error type `cancelled`, and a running one stops at the engine. **Clear prompt cache** erases the saved prompts of idle slots, so the next request reads its whole prompt again. Running requests keep theirs.

These administration endpoints answer only this computer, and same-origin Vulcaris pages when a browser asks. When Vulcaris has an API key, they also need it.

| Endpoint | Action |
| --- | --- |
| `GET /api/requests` | Slots, running and waiting requests in turn order, and how many were turned away |
| `POST /api/requests/<id>/cancel` | Cancel one request |
| `POST /api/engine/cache/clear` | Clear the prompt cache of idle slots |

At temperature 0, a reply's wording can change with whether the engine reused a cached prompt. This also happens with one slot. On an RTX 5070 Ti, replies sent together matched the same request sent alone when the cache state was the same. See the [measurements](ROADMAP-EVIDENCE.md#parallel-requests-in-v0310).

## Open your own GGUF

Use any `.gguf` you already have, from any folder. In the desktop app, open **Models → Open GGUF from disk**, or choose **Already have a .gguf model?** on the home screen. Pick the file, or paste its path.

Before anything launches, Vulcaris reads the file header (not the weights) and checks:

| Check | What a failure means | Next step Vulcaris shows |
| --- | --- | --- |
| Integrity | The download stopped early, or a split part is missing | Download again, or fetch the missing `-0000N-of-0000M.gguf` parts |
| Split files | You opened part 2 or later | One click opens part 1 |
| Architecture | Vision projector, embedding model, or an architecture the engine doesn't list | Open the language model, a chat model, or update the engine |
| Tensor format | Retired ARM repacks (`Q4_0_4_4`, `Q4_0_4_8`, `Q4_0_8_8`) | Download Q4_0 or Q4_K_M |
| Tokenizer | No vocabulary, or no chat template | Download a complete or Instruct build |
| Vision projector | No `mmproj` file beside a vision model, or one made for another model | Put the matching `mmproj-*.gguf` in the same folder |
| Memory | The model doesn't fit in GPU, RAM, and disk together | Choose a smaller quantization |
| Engine | The local engine isn't installed | Set up the engine |

Warnings, such as very low precision or running partly from SSD, don't block a launch. Vulcaris recognizes every tensor format in its engine build, including NVFP4, Q1_0, Q2_0 and F8_E4M3. A format newer than that is a warning, not a block: Vulcaris tries the file and lets the engine decide, and its memory estimate leaves those tensors out. The file is opened where it is. Vulcaris never copies, converts or repacks it. Imported models appear in **Models** with a **Your file** badge. **Remove from list** forgets the model without touching the file. Vulcaris never deletes files you opened from your own folders.

If the engine still refuses a file, the recovery panel translates the engine log into a reason and a next step, such as an unsupported architecture or pre-tokenizer.

**Available since v0.18.1.** After a completed local Studio reply, Vulcaris can save the launch settings and local model, projector and runtime fingerprints. **Restore last working launch** rechecks those artifacts, the hardware and available memory before starting. Desktop restart uses that record when the saved preferences still match; if preferences were changed, it starts from the current defaults instead. Private Session never updates the record. The record is stored locally without prompts or replies. Hashing large model and runtime files can take time. An automatic placement is planned again against current resources; review its displayed effective settings after recovery.

From the terminal:

~~~powershell
.\vulcaris-cli.exe inspect "D:\Models\my-model-Q4_K_M.gguf"
.\vulcaris-cli.exe inspect "D:\Models\my-model-Q4_K_M.gguf" --json
~~~

`inspect` exits with code 2 when the file can't run, so scripts can check models before use.

## Connect coding tools

Switch to **Power**, then open **Coding tools & API** for endpoint details and configuration examples. Vulcaris serves OpenAI-compatible chat completions and Responses, plus Anthropic-compatible messages on loopback. Use a client that supports custom endpoints. Keep client networking and storage settings in mind when working with private data.

~~~powershell
.\vulcaris-cli.exe connect
~~~

**Monitor & Logs** shows whether requests reached Vulcaris, along with response timing, tool-call counts, and available GPU headroom. [How API activity is measured](#external-coding-client-activity).

<img src="images/activity.png" width="952" alt="Vulcaris API activity card showing local request timing and GPU headroom">

### OpenCode

[Try a local request on Windows](../examples/opencode/README.md) with a separate provider configuration and tool use denied. Studio reports these requests as **External client**.

### Codex CLI

1. Start a tool-capable local model in Vulcaris. The Responses API requires llama.cpp build b13041 or a compatible build.
2. Add the following to your Codex configuration at `~/.codex/config.toml`. Put the model and web-search settings above the first TOML table. Match the model ID and port shown by Vulcaris.
3. Run `codex` from the project folder. In Vulcaris, open **Monitor & Logs** and look for **Codex CLI** activity on **OpenAI Responses**.

~~~toml
model = "qwen3-30b-a3b"
model_provider = "vulcaris"
model_reasoning_effort = "none"
web_search = "disabled"

[model_providers.vulcaris]
name = "Vulcaris"
base_url = "http://127.0.0.1:4141/v1"
wire_api = "responses"
~~~

If you set an API key in Vulcaris, add `env_key = "VULCARIS_API_KEY"` under `[model_providers.vulcaris]` and set `VULCARIS_API_KEY` in the shell that launches Codex. This setup uses the local model for inference. Codex handles workspace permissions and tool execution. Check your Codex configuration for any other enabled integrations. [Codex configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference#model_providersidwire_api)

Verified with Codex CLI 0.174.0 and local Qwen3 30B-A3B at 16K context on Windows x64 with an RTX 5070 Ti. Codex read a Python file, applied a requested edit through its shell, ran the unit test, and reported the passing result. Start with a small edit and ask Codex to run a specific test.

## Use an MCP connector

1. To share a folder of text or source files, run the bundled folder server and leave its terminal open.

   ```powershell
   .\vulcaris-cli.exe mcp-folder "C:\Projects\MyProject"
   ```

2. Open a Private Space and select **MCP connector**. Paste the loopback URL printed by the terminal and choose **Connect and browse**.
3. Choose a resource or a tool marked read-only by the server. For a tool, enter its inputs, then select **Preview result**. Choose **Add to chat** to attach the preview as a text source.

The endpoint is saved in that Space. **Disconnect** removes it. The bundled folder server lists up to 200 text files and skips hidden files, common build folders, and filesystem links. Close the terminal to stop sharing. The endpoint includes a temporary access token. Treat it like a password.

You can also use a trusted local **Streamable HTTP** MCP server. Vulcaris sends only the inputs you enter in the connector dialog. Each read or tool call starts with your click. Tool annotations come from the server, so connect only to servers you trust. The panel supports text resources and eligible tools using MCP Streamable HTTP over loopback HTTP. [MCP transport specification](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)

## Product direction

Vulcaris aims to make local AI approachable on consumer hardware from NVIDIA, AMD, Intel, and Apple. A first-time user should be able to install the app, get a model recommendation for their task, see the expected download size and memory needs, and get a useful answer without learning runtime flags. The [compatibility manifest](../vulcaris/manifest.json) tracks backend support by verification status. Hardware coverage, model capabilities, and third-party client behavior vary.

| Workflow | What users should be able to do |
| --- | --- |
| Private chat and content creation | Ask questions, brainstorm, draft emails, and revise or generate text. |
| Files and images | Summarize meeting notes, extract action items, inspect images with a vision-capable model, and analyze PDFs with links back to source pages. |
| Coding | Explain code, debug changes, write scripts, and connect compatible tools to Vulcaris's local OpenAI or Anthropic API. |
| Research and learning | Explore unfamiliar topics, organize notes, and turn supplied material into study guides. |
| Model exploration | Discover and run compatible local models, compare quality and speed, and understand memory limits before downloading larger weights. |

Model recommendations, memory planning, and benchmarks help people decide what to run on their hardware. Coding-client telemetry helps them confirm that their tool is using the intended local model. Put advanced controls and benchmark details where users can find them when needed, and keep the everyday chat and file workflows simple.

Prioritize the first useful offline session. A milestone should make it easier to install Vulcaris, choose and run a suitable model, complete an everyday task, or connect and verify a local coding tool. Expand hardware and client coverage using reproducible checks, and label measured results and estimates clearly.

Releases, current priorities, and the path to v1.0 are tracked in the [roadmap](ROADMAP.md).

## External coding-client activity

Connect a tool using the settings in **Advanced → Coding tools & API**. Its connection summary shows recent external responses and requests in flight. In **Monitor & Logs**, expand a row under **Recent API & Coding-Client Activity** for its protocol, model, message and tool counts, prompt and generation speeds, response timings, and sampled NVIDIA VRAM headroom. Known client families are inferred from the User-Agent. Generic clients appear as **External client**.

The ledger keeps up to 50 finished requests in memory and discards them when you clear activity or restart Vulcaris. It does not save prompts, source code, tool arguments, credentials, or raw User-Agent strings. TTFT is measured from request arrival to the first delivered stream content or tool call. Generation speed uses llama-server timing when available. Eligible streams without upstream timing show an estimate marked with ≈. Demo requests are labeled and excluded from performance medians. VRAM is a device-wide headroom sample (cached for up to three seconds), and unavailable values are shown as a dash or “unavailable.”

### Tool calls written as text

Some models answer a tool request by writing the call as text, such as fenced JSON or a `<function name="…" arguments='…'/>` tag, instead of in the engine's tool-call format. The engine then returns plain text and the client cannot run the call. Vulcaris converts such a reply into a real tool call for OpenAI and Anthropic requests, streamed or not, when all of these hold:

- the request declared tools, and the reply has no structured tool calls;
- the call names a declared tool and its arguments are a complete JSON object;
- for a streamed reply, the reply starts with the call. Vulcaris holds a streamed reply back only while its start looks like a call, so ordinary text and code blocks in other languages stream as usual;
- for a reply cut off at the token limit, the request required a tool call (`tool_choice` required or a named tool, or Anthropic `any` or `tool`).

Only the first run of consecutive calls is used. Any text after it is dropped, including further calls a model invents while rambling on. Everything else is returned exactly as the engine sent it. Each request in **API activity** shows how many calls were recovered from text.

With Vulcaris running, use `vulcaris diagnostics --port 4141` for aggregate activity counts and medians alongside the existing diagnostics. Pass the server's actual loopback port if it differs. When the server is unavailable or the request cannot be authenticated, the CLI reports the activity source as offline. The bundle replaces the Vulcaris folder with `<vulcaris-home>` and the home folder with `~`, keeps only the file name of other absolute paths and masks the account and computer names. It sets `paths_redacted` to `true`.

## Multi-file Python coding cases

In **Hardware & benchmarks → Case library → New coding case**, attach, drop, or add Python files. **Make a benchmark** can also prefill up to six Python attachments from the current chat. Choose **Editable by model** for one to four files and mark callers or helpers **Read-only caller / helper**. Use qualified check expressions such as `desk.lamp() == 9` when multiple files define similarly named functions. **Test starter code against checks** runs the draft inside the isolated sandbox without inference or saving the case. Individual pass and fail results help distinguish a working reference implementation from a starter that still needs a fix.

```powershell
vulcaris case create-coding --name "Signal scale" --prompt "Correct the scale without changing the desk caller." --file scale.py --readonly-file desk.py --check "desk.lamp() == 9" --dry-run
```

Repeat `--file` and `--readonly-file` to add modules. Use `--editable` to select editable targets explicitly. `--dry-run` prints check results to stderr and saves the case after a completed run, even when checks fail. The case ID is printed to stdout. If the sandbox cannot produce a verified result, the command exits without saving.

## Read a scanned PDF locally

1. Start a local vision model with its matching projector. Qwen2.5-VL 7B is the verified option.
2. Attach a PDF in chat or add it to a Private Space. Vulcaris extracts selectable text directly and uses the running model on pages with no selectable text. Give scan pages time to finish before sending your question.
3. Ask a question and open a page citation. Pages marked **OCR text** contain a model transcription. Choose **View original PDF page** to check names, numbers, tables, or faint text against the scan.

Each import can read up to eight pages without selectable text. Split longer scanned PDFs into sections. If a mixed PDF has unread pages, Vulcaris keeps the readable pages and reports the gap. If a scan can't be read, start the vision model or try a clearer copy and attach it again. The PDF limits also apply to mixed files (20 MiB, 300 pages, and 400,000 extracted characters).

## Local cases and source inspection

Choose **Solve the festival schedule** to read a two-page programme, a schedule-change memo and a lobby-board image with an installed vision model. Click a citation to inspect the cited page or image. PDF sources support original-page previews. Chat history retains sources for follow-up questions and Markdown exports retain the references.

**Make a benchmark** saves either exact field-value checks (`field = expected answer`) for document/image Q&A or AST-validated **Python coding assertions** (`expr == expected`, `assert ...`, or `raises ValueError: ...`) from a chat or directly via **Hardware & benchmarks → Case library → New coding case**. Expected values and Python assertions are withheld from the model during inference, and coding cases execute exclusively inside the isolated sandbox. Choose one or two installed models to compare side by side; Vulcaris records checks, submitted answers/patches, elapsed time, and sampled whole-GPU peak usage, generating an assertion-based comparison takeaway. The recommended setup has the lowest median peak among observed configurations that passed every recorded run of the selected case and met any measured headroom target. The tuning menu lets you reserve GPU memory for other apps. The reserve is a planning target and live headroom varies with other processes.

Exporting a bundle includes a case fingerprint and redacted results. Built-in cases replay by version. To share a custom runnable case, explicitly include its question, checks and source contents. Imported figures appear as unverified community reports and are excluded from local recommendations. All exchange uses local files.

```powershell
python -m pip install -e .
python vulcaris.py eval-vision --variant saturday
python vulcaris.py case list
python vulcaris.py case run night-signals-v1/matinee qwen2.5-vl-7b --reserve-gb 4
python vulcaris.py case create-coding --name "Duration parser" --prompt "Write parse_duration(text: str) -> int in solution.py returning total minutes for strings like '1h 30m' or '45m', raising ValueError on negative or empty inputs." --check "parse_duration('1h 30m') == 90" --check "parse_duration('45m') == 45" --check "raises ValueError: parse_duration('-5m')"
python vulcaris.py case export night-signals-v1/saturday festival.json
python vulcaris.py case import festival.json
```

## Local placement screening

```powershell
vulcaris bench-hardware qwen2.5-coder-7b --paired --export dense.json
vulcaris bench-hardware qwen3-30b-a3b --paired --candidate plan --order-seed 42 --export experts.json
vulcaris bench-hardware qwen2.5-coder-7b --paired --candidate balanced --paired-task coding --order-seed 42 --export coding.json
```

Use a new output path for each run. Both arms use the installed engine and the same SHA-256 checked catalog GGUF. Stock uses native auto-fit with a target margin of at least 1024 MiB. The default candidate follows the configured placement check, including existing placement measurements. New placement choices stay in the screening worker. These exploratory runs are separate from pinned coding comparisons and community submissions.

**How Balanced chooses threads (source).** Optimize My PC now tries a smaller CPU thread count even when the model fits entirely on the GPU. For otherwise identical settings, Balanced prefers fewer threads if the estimated 80-token time is within 2% of the leading Balanced result and their sample ranges overlap. This is a preference for leaving CPU resources available, not a statistical tie or a measured improvement in desktop responsiveness. Fastest still ranks by decode rate.

The short screen estimates reply time from first-token delay and decode rate for three replies in one launch. The range shows variation within that launch. Vulcaris rejects inconsistent sample medians, failed checks and recorded available RAM below 1.5 GiB. Older presets without samples can still be used but provide less evidence. Run a paired study to compare across launches.

Choose `--candidate plan` for the fixed planner or `balanced`, `max_speed` or `quality` for a saved Balanced, Fastest or Context & Precision preset. Run Optimize My PC first for that model and task. Both arms inherit its context, cache and threads. Changing context or cache on the command line is rejected. This isolates placement in the same llama-server harness. It cannot establish whether the selected cache or context beats other values, or measure Studio overhead against a separate client.

Use `--paired-task coding` for ten Python output predictions held out of tuning. Vulcaris checks short text answers without executing generated code. The timed coding prompt repeats the tuning prompt. These checks do not measure project-level coding ability. Chat is the default.

For a Windows source checkout, add `--execute-checks` to see whether the model can also write working functions. For example, with Qwen2.5 Coder 7B installed, run

```powershell
python -m vulcaris.cli bench-hardware qwen2.5-coder-7b --paired --paired-task coding --execute-checks --order-seed 42 --export functions.json
```

This opt-in screen verifies AppContainer isolation before running generated Python. Each configuration gets ten case-sensitive predictions and five functions covering signal peaks, counter resets, packet runs, missing IDs and rolling sums. Each function gets 192 tokens and up to five seconds for isolated grading. The separate 80-token reply supplies the timing comparison.

Read the three function counts together. Completed means nonempty output with a normal stop. Unfenced means the completed answer contains no triple backticks. Vulcaris can remove a single Python fence for behavior tests, so a working function can still miss the format requirement. Each event records `completed`, `format_ok` and `semantic_ok`. A null value means the check was unavailable. Any miss blocks the speed verdict. Exports omit generated code and grader output. Use a fresh filename for each attempt. For repeated sessions with an independently tuned baseline, see the executable batch study below.


Record the source revision, power mode and background load. Repeat with the same options, a fresh output path and `--runtime-sha256` set to the report's `protocol.runtime_sha256`. This checks the executable and adjacent llama and ggml libraries before launch. Drivers and other dependencies remain outside that digest. Compare model and fixture hashes, requested settings, launch flags and the recorded order. The order seed controls which side starts first in two or three pairs. Omit it for fresh randomized sessions. MAD is the median absolute deviation from the median. Eligible reports include all five stock-minus-candidate time differences, their median and MAD. Positive differences favor the candidate.

Each of five randomized pairs starts both policies separately. Two exact-answer requests precede an 80-token warm reply cap. The `chat-placement-v2` workload keeps the original fact and arithmetic controls in pair one. Pairs two through five use eight distinct checks held out of tuning. Each requires the expected short answer and a normal stop within 32 tokens. Extra text, truncation and missing finish signals fail the check. The median for correct checks excludes misses, whose total time is reported separately. Different pass sets can make those medians incomparable. Screening uses temperature zero, seed 7, thinking disabled and prompt caching requested off. The schema 1 JSON separates requested settings, final process arguments, observed offload where logged, load seconds, first generated and visible content latency, total stream milliseconds, token counts, finish reason, runtime rates and sampled system peaks in GiB. A layer argument of 999 requests maximum offload. Only observed layers indicate the logged count. Null means unavailable.

Studio retains up to 100 paired screens separately from 100 ordinary runs in local SQLite. The latest complete screen for each model reopens with Quick. Failed and cancelled pairs do not replace it. Check timestamps and builds before interpreting older results. A missing available-RAM reading for a launch or a sampled minimum below the planner's 1.5 GiB desktop reserve prevents a timing conclusion. Sampling can miss short pressure spikes and does not detect paging.

Studio separates protocol fingerprints, including preset evidence, and groups screens by workload, model digest, local hardware and file fingerprint, engine build, backend, request, sampling and launch settings. It takes the median of five paired warm time differences (stock minus Vulcaris), then the median of those runs within each Studio session. Repeating in one session gives one observation. With at least six qualifying sessions, Studio reports a two-sided distribution-free 95% interval for the median using binomial order statistics. At six sessions the interval spans the sample extremes. Zero inside the interval leaves direction uncertain. Matching failed, cancelled or invalid runs in retained history block the interval. Ordinary CLI exports describe one run. The opt-in CLI study below keeps its sessions in a separate file.

The interval assumes independent, comparable sessions and a fixed sample size. Restarting alone cannot establish independence. Avoid repeated testing until a favorable result appears. These screens cannot establish general answer quality, sustained performance or desktop responsiveness.

### Independently tuned native comparisons

After saving a coding preset in Optimize My PC, run the following from the extracted Windows folder. For a Python installation, replace .\vulcaris-cli.exe with vulcaris. Keep other model servers idle and use a new file for each study.

~~~powershell
.\vulcaris-cli.exe bench-hardware qwen2.5-coder-7b --paired --candidate balanced --paired-task coding --native-study 6 --order-seed 180 --export coding-study.json
~~~

Choose 6 to 30 sessions before starting. Six sessions require 60 confirmation launches plus native tuning. The seed determines the tuning order and each successive seed determines one session's paired order. Use --runtime-sha256 with the previous report's native.identity.runtime to require the same runtime. A fresh search can select a different winner.

**Thread-only study.** Native llama.cpp uses auto-fit and tests half the physical cores (rounded down, at least one), all physical cores, all logical CPUs and the preset thread count, skipping duplicates. The fastest eligible median of three warm replies wins, with ties favoring fewer threads. Each setting must pass both tuning checks, retain at least 1.5 GiB of sampled available RAM and finish three 80-token replies at the cap. Vulcaris uses its existing saved plan. The model, context, cache and requested reserve stay fixed. This search covers CPU threads only. It cannot establish the fastest possible native configuration.

**Batch study.** To test longer inputs with a preset of at least 2,048 tokens, add --batch-study. For example, run

~~~powershell
.\vulcaris-cli.exe bench-hardware qwen2.5-coder-7b --paired --candidate balanced --paired-task coding --native-study 6 --batch-study --order-seed 240 --export batch-study.json
~~~

Each thread count is tested with the inherited launch flags and two explicit batch / microbatch pairs, 512 / 128 and 1024 / 512. The batch limits tokens processed together. The microbatch limits how many of those tokens run in one physical step. Missing flags mean llama.cpp resolves its own defaults. Selection minimizes median warm completion time over three replies, including prompt processing. With three thread counts, allow for nine search launches plus ten launches per confirmation session. The preset keeps its own batch settings. The report shows the gap between the two lowest eligible medians and whether their three-reply ranges overlap. This flags selection uncertainty. It is separate from the confirmation interval.

Both phases use 83 synthetic records and require more than 1,024 input tokens. The confirmation records and timed request differ from the tuning request. Compare total time alongside first-token latency and prefill rate. The latter two are descriptive medians over all timed confirmation replies. The candidate and native settings can differ in placement, threads and batching, so this comparison cannot isolate the effect of any one setting. Keep short and long prompt studies separate.

Coding batch studies retain the ten Python output questions and add five covering aliasing, stable sort, negative slicing, iterator consumption and a default argument. Only the exact case-sensitive answer after trimming surrounding whitespace passes with a normal stop. The report distinguishes wrappers, case differences, extra text, mismatches and incomplete replies. A matching fragment does not prove semantic correctness. Vulcaris never executes these answers. The timed generation measures latency only. Neither it nor these short checks establishes real repository editing ability.

**Executable batch study on Windows (source).** First save a measured coding preset with Optimize My PC. From the repository, run

~~~powershell
python -m vulcaris.cli bench-hardware qwen2.5-coder-7b --paired --candidate balanced --paired-task coding --native-study 6 --batch-study --execute-checks --order-seed 311 --export executable-study.json
~~~

This opts into running generated Python inside verified Windows AppContainer. The native search runs three separately shuffled rounds. With three thread counts and three batch settings, that means 27 tuning launches. Each launch uses two tuning checks and three timed replies. Only settings that qualified in all three rounds compete. The lowest median of the three launch medians wins, with ties favoring fewer threads.

Check `summary.repeatability` for each round’s leader and the full eligible ranking. Vulcaris withholds a speed recommendation unless at least two settings qualified and the winner’s slowest launch median beats every alternative’s fastest launch median. This conservative screen checks repeatability within this search. It cannot establish that a setting will win on another day.

Once settings are frozen, each fresh session runs five launch pairs. Each side gets 15 original predictions, five functions and 15 prediction variants. The 35 checks all count toward accuracy. A successful variant cannot cancel a missed original. A function that passes its tests but includes Markdown still misses the strict format requirement. With six sessions that gives 210 checks per side and six paired timing observations.

Read `summary.stock` for tuned native and `summary.candidate` for Vulcaris. Under `contrasts`, each of four recurring misses and one previously passing control (Default argument) has an original score. The wording variant changes only the output instruction. The spacing variant changes only whitespace in the Python. The equivalent example changes input values while keeping the operation and answer instruction fixed. Each variant records passes, original misses recovered and original passes lost within the same session and configuration. All requests use separate conversations with the same sampling settings. The fixed prompt order and repeated seed make this a sensitivity check on these examples. The counts cannot establish why a model failed or predict general coding accuracy.

The `functions` counts distinguish completed replies, unfenced replies and passed behavior tests. The timed reply remains separate from generation and grading of the checks. Use a new export name for each attempt and keep `native-executable-v2` separate from older v1 and prediction-only studies. Any accuracy miss withholds the qualified interval and speed recommendation.


**What stays separate.** The winning configuration is frozen before confirmation. Each session starts in a fresh process, verifies the same model, runtime, hardware fingerprint and preset, then runs five randomized pairs. Both sides use a new timed prompt held out of tuning. The same checks per side repeat across sessions (35 for executable v2, 15 for prediction-only batch coding, ten otherwise). A six-session score of 54/60 can represent the same missed question six times. Review the individual check names. The local JSON checkpoints completed sessions and excludes the private hardware fingerprint. A failed or interrupted study cannot qualify.

**Reading the result.** Within each pair, subtract Vulcaris warm milliseconds from tuned native milliseconds. Positive values favor Vulcaris. Each process contributes one median of five differences to the distribution-free 95% interval. The median of paired differences can differ from subtracting the two reported arm medians. Mismatched launches or token work invalidate timing. An accuracy miss on either side keeps the timing estimate for diagnosis and withholds the accuracy-qualified interval. An interval spanning zero leaves the direction unresolved. Consecutive processes can share temperature, disk cache and background load. Repeat on separate days and machines before generalizing.

To recompute the summary offline from a completed export, set the filename below to your export and run this Python snippet in the checkout. It reads the stored events and launches no models.

~~~python
import json
from pathlib import Path
from vulcaris.native_study import review_batch, summarize

study = json.loads(Path("coding-study.json").read_text(encoding="utf8"))
assert study["outcome"] == "complete"
if study["schema"] == "native-batch-v2":
    result = review_batch(study)
else:
    assert study["schema"] == "native-threads-v1"
    result = summarize(study["sessions"], study["planned"], study["native"]["identity"]["task"])
assert result == study["summary"]
print(result)
~~~

## Why a local reply can take longer to start

In the Windows development build, Setup explains when a dense CUDA model would need the CPU for each token. With automatic Quality settings, Vulcaris checks whether a shorter context can keep the model entirely on a discrete GPU. It keeps the largest tested full-GPU context that retains at least half the default and at least 4,096 tokens. Cache precision and the GPU reserve stay fixed. If you need the longer window, select it explicitly. This estimate does not replace a measured preset or apply to vision and routed-expert models.

**Testing the server queue from source**

~~~powershell
python -m vulcaris.cli queue-study qwen2.5-coder-7b --export queue.json
~~~

Use an installed catalog text model, a new filename and a compatible Windows llama-server (tested with b13171). The diagnostic starts a separate single-slot server with timestamped debug output. It uses only synthetic prompts, discards raw log lines and exports numeric task evidence. Normal chat logging is unchanged. After warm-up it alternates the order of six free-slot requests and six requests sent while a blocker occupies the slot. Each request must reach 96 generated tokens with matching prompt work.

- `prepare_ms` measures the ready-engine check, message normalization, JSON encoding and request construction before opening the connection.
- `queue_ms` measures the server’s task post through slot start, including dispatch and slot setup. Deferred requests must have matching task IDs and deferral evidence. Missing, reordered or ambiguous records fail the study.
- `headers_ms` measures opening the local HTTP request through response headers. It can overlap the server queue. Do not add these durations together.
- `prompt_ms` is server prompt processing. `first_ms` runs from the client call to the first visible content. Verbose tracing adds overhead. Compare conditions within this diagnostic.

**Measuring the Studio composer on Windows**

For manual developer QA, use a Python environment with the optional Playwright package and installed Microsoft Edge. Provide a trusted test installation containing `bin` and `models` with Qwen2.5 Coder 7B Q4_K_M. Allow room for a temporary copy. The test uses an isolated home and starts the real Studio server.

~~~powershell
python -m tests.studio_latency --source C:\Vulcaris-test --export studio.json
python -m tests.studio_latency --source C:\Vulcaris-test --reverse --export studio-reverse.json
~~~

The test needs at least eight CPU threads and a GPU where a **simulated 12 GiB reserve** changes full placement to hybrid. It types the same 28 characters with Edge automation before and during a streaming reply, checks that the reply grew and verifies that Stop preserved the draft. It measures input-event to second animation callback and frame gaps in headless Edge. These are browser scheduling measurements. They exclude physical keyboard and monitor latency. Each run keeps failures separate and refuses to replace an existing export.

## Long-context accuracy and capacity

**Available in 0.18.0.** In the extracted Windows folder, replace `python -m vulcaris.cli` below with `.\vulcaris-cli.exe`.

Budget for the whole rendered conversation, including system instructions, history, template and reply. For example, a 7,900-token input and a 512-token reply exceed an 8,192-token window. Check the estimate without launching a model or changing saved settings.

```powershell
python -m vulcaris.cli plan qwen2.5-coder-7b --context 8192 --input-tokens 7900 --output-tokens 512
```

Both counts must be positive. An insufficient window returns exit code 2. Consider a larger context, a smaller model or retrieval over the relevant sections. A larger window can move layers to the CPU. Fitting the input says nothing about recall.

### Plan for a specific request

![Studio estimates 302 image tokens alongside 109 text tokens](images/studio-context-023.png)

Select **Plan** beside your draft in Studio or choose **Plan context for a task** in Settings. **Back to draft** returns to your message without starting a model. Escape returns to the control that opened the planner. Select an installed model. Studio runs the same local retrieval step as Send. It counts your draft, instructions, applicable prior turns, selected document passages, linked folder matches and memory you chose for this turn. Previewing keeps one-time selections available. Strict and Research exclude recalled memory. Paused links and Private Session restrictions still apply.

The retrieval minimum keeps the window used to select passages, expanding it if the current window lacks retrieval space. Count again after changing the model, context, draft, sources or memory. Routing, folder updates and changes in the selected passages can change final usage. The loaded model provides the tokenizer. Studio labels rough character estimates when it is unavailable or the preview exceeds 160,000 JSON bytes. For Qwen2.5-VL, Studio estimates each supported local image from its dimensions using a 28-pixel grid calibrated on the Windows runtime. Other projectors or unreadable dimensions use a rough 1,024-token allowance per image. These estimates can differ from actual encoding costs.

Automatic, Fastest and Highest Quality preview a route without loading a model. Selecting a model in the planner previews it without changing your routing mode. An unloaded model uses estimated text counts. Studio refreshes automatic counts when a new model becomes ready. The reply footer shows actual prompt tokens when the runtime reports them. A failed search offers a retry or manual entry.

Edit **Prompt tokens** to keep a manual override across previews in the current session. **Auto count** returns to the draft. Answer tokens stay under your control. Studio estimates how many layers can run on your GPU using the active performance profile, GPU setting and reserve. The bar shows prompt, answer and remaining space.

**Cancel** or **Escape** dismisses the preview. **Start** replaces the running model with the selected model and context. Recheck as the conversation grows. For a fixed window, use the existing advanced context selector.

Count the rendered prompt with your model’s tokenizer, including instructions, history, documents, tool definitions and chat template. Reserve enough answer tokens for reasoning and output. For example, a 12,705-token prompt plus a 96-token answer needs 12,801 tokens.

```powershell
.\vulcaris-cli.exe recommend --workload coding --model-id qwen2.5-coder-7b --input-tokens 12705 --output-tokens 96 --kv-quant f16
```

Use `--json` for automation. The equivalent local request is `GET /api/recommend?workload=coding&model_id=qwen2.5-coder-7b&input_tokens=12705&output_tokens=96&kv_quant=f16`. Optional `--reserve-gb` maps to `reserve_gb`. Omitting the model allows catalog selection. Supply both counts together. No prompt text is required.

Vulcaris compares a 512-token increment (minimum 2,048 where supported) with a roomier power of two up to 32K. Above 32K it uses the rounded request size. Both respect the model limit. The smaller window wins if it improves the memory tier or keeps more dense layers on GPU in a hybrid plan. Otherwise you keep room for follow-ups. Check `can_start` before acting. Placement is an estimate, even if a different workload has measured presets. Recount as history grows. No launch or saved setting changes. Use `plan --context` to check a fixed window.

### Reproduce the Windows context study

Version 0.18.3 added an eclipse archive to the reef survey. Fixture v4 asks for raw JSON without Markdown on structured tasks only. Compare with earlier prompts separately. Each archive tests three evidence positions. On the reef survey, the model must ignore a superseded proposal and a nearby reef, cite the final log and page, and leave missing visibility null. Duplicate keys fail. Correct values inside Markdown fences still fail strict JSON and appear separately in the summary. Omit `--cases` for the original 18 or use `--cases all` for all 24.

```powershell
foreach ($size in "control","matched","extended") {
    $cases = "eclipse-beginning,eclipse-middle,eclipse-end"
    if ($size -eq "matched") { $cases += ",reef-beginning,reef-middle,reef-end" }
    python -m vulcaris.cli long-context qwen2.5-coder-7b --budget-gib 6.4 --cases $cases --windows $size --runs 2 --export "eclipse-$size.json"
}
```

Use an installed catalog model with a known SHA-256 and a local llama.cpp server supporting `/apply-template`, `/tokenize` and `/slots`. Close other inference jobs first. The following comparison needs one GPU with at least 6.4 GiB free. This value limits the planner's view of free memory. It does not enforce a hardware limit. Omit the budget for physical planning. Each export needs a new filename.

```powershell
python -m vulcaris.cli long-context-fixtures
$model = "qwen2.5-coder-7b"
$cases = "mr-altitude-begin,rn-delay-middle,mr-evac-end"
foreach ($size in "control","medium") {
    python -m vulcaris.cli long-context $model --budget-gib 6.4 --windows $size --cases $cases --export "$size.json"
}
python -m vulcaris.cli long-context $model --budget-gib 6.4 --runs 2 --export matched.json
python -m vulcaris.cli long-context $model --budget-gib 6.4 --windows extended --cases $cases --export extended.json
python -m vulcaris.cli long-context $model --configs max-f16 --windows scale --cases $cases --export scale32.json
python -m vulcaris.cli long-context $model --cancellation --iterations 2 --export stop.json
```

The default 18 cases span rescue, railway and spacecraft records. One coding task runs in the Windows AppContainer sandbox. The default pair requests 8,192 and 16,384 tokens with FP16 KV, zero added reserve and the same hardware snapshot. Inspect the recorded launch flags and tier for each session. A configuration name cannot establish placement. The 32K check runs separately on available hardware. The runner caps requests at 32K and checks the model limit.

Control, medium, matched and extended use fixed fictional archives targeting roughly 2K, 4K, 8K and 16K. Read actual rendered counts in each turn. Scale builds different archives for different windows. The runner never trims an archive to fit. The v3 summary counts each case once and reports both all-run and any-run passes alongside trial totals. A correct abstention counts as a pass. Launch errors are listed separately. Only successful pairs with identical turn fingerprints, matching precision, thread settings and GPU reserve enter paired timing. Different reserves appear separately in `different_reserve_pairs` with both values recorded. Positive deltas mean the longer plan took more time. Check all failures and ungraded rows before interpreting those deltas. Follow-up latency measures the last turn. Time through grading also includes earlier turns and harness overhead.

The cancellation check uses one configuration (8K by default) and the local server stream. It observes slot progress, disconnects, polls for idle and checks a new answer. A nonzero exit signals a study error, interruption or unverified cancellation. A completed study can contain wrong answers. Reports omit prompt and reply text by default. Use `--include-responses` only for local diagnosis of synthetic trials.

To check Stop through Studio itself, use a source checkout with an isolated `VULCARIS_HOME` that already holds the engine and one verified model, plus Playwright and Edge. The script stops one generation and one prompt ingestion, then reports browser disconnect, observed slot idle and a verified next request. It also checks that the unsent draft and earlier turns survive and that the saved chat flags both replies as stopped. Use a new export name.

```powershell
python tests/studio_stop.py --export studio-stop.json
```

## Windows desktop responsiveness study

To check whether sharing work with the CPU changes message delay or the wait for a reply, run this from a Windows x64 source checkout. Use one discrete CUDA GPU and an installed dense text model that fits fully on it. Stop other inference jobs and keep background activity similar. Run the commands one at a time with new export names.

~~~powershell
python -m vulcaris.cli desktop-study qwen2.5-coder-7b --export desktop.json
python -m vulcaris.cli desktop-study qwen2.5-coder-7b --reverse --export desktop-reverse.json
~~~

Each study checks the model checksum, samples idle message delivery for four seconds, runs six fresh server launches and samples idle delivery again. The phases are normal GPU placement, a **simulated VRAM budget** and a return to normal. Each phase tests half and all physical CPU cores (logical count if physical is unavailable). The second command reverses thread and prompt order. The model runs on the actual PC throughout. Vulcaris refreshes free memory and requests a temporary reserve to aim for about 55% of dense layer weights on GPU, allowing for cache and batch buffers. It never fills memory artificially or changes saved settings. This measures replanning between launches. It does not move a running conversation between devices.

- **Message delivery.** A sender waits 20 ms between requests and posts only to a private Windows message queue. `messages.dispatch_ms` measures posting through receipt, including Python scheduling. `wake_and_dispatch_lateness_ms` includes timer wake-up delay. `interval_ms` and `gaps_over_50_ms` show gaps between samples, including the first wait. Check idle values before interpreting p95. Windows can round the requested wait upward. No mouse or keyboard events are recorded. These are scheduling probes, not screen frame rates or end-to-end typing latency.
- **First token.** After two accuracy checks, each launch alternates four short and four long requests in a fixed balanced order. The longer prompt adds synthetic records to the same instruction. Both use 2048 context, f16 cache, seed 7, temperature zero, prompt caching off and 80 generated tokens. Compare `latency.short` and `latency.long`. The client measures first stream data, first generated content (including reasoning) and first visible text. The server reports `prompt_ms`. The per-request residual is first content time minus server prompt time. It includes other processing and delivery, so it cannot identify a specific bottleneck. Missing server timings stay unavailable. With four requests, nearest-rank p95 is the maximum.
- **Placement.** Check `planned_gpu_layers`, launch flags and `observed_layers` when available. Layer counts describe the plan unless runtime evidence is present. `ram` and `vram` are sampled system-wide peaks in GiB across loading and generation. The simulated budget is a planning input, not a cap on system-wide use. Hybrid placement may also change batch flags.
- **Evidence.** The local report preserves timed events, misses and incomplete launches without storing generated text. A completed diagnostic can still contain accuracy failures. It never applies settings or recommends a winner.

## Matched hardware benchmarks

Vulcaris's [8–12 GiB benchmark results](benchmarks/8-12-gib.md) pair runtime-reported coding decode speed, the longest successful context probe, peak VRAM and system RAM, coding success, and OpenAI and Anthropic tool-call checks. Each comparison uses the same model file and pinned llama.cpp build in both arms. The benchmark varies placement policy.

On a single CUDA GPU, install the required weights and run the commands below. They use the engine Vulcaris installs, [llama.cpp build b13171](https://github.com/ggml-org/llama.cpp/releases/tag/b13171). Pass `--llama-server` to point at another copy of the same build.

```powershell
vulcaris bench-hardware qwen3-30b-a3b --budget 8
vulcaris bench-hardware qwen3-30b-a3b --budget 12 --headroom-gib 4.2
vulcaris bench-hardware qwen2.5-coder-7b --budget 8
```

The command defaults to a 16,384-token context and FP16 cache. Use `--json` for structured output and `--output-dir` to select the report location. GPU budgets on a larger card are software targets. The report records the physical GPU and sampled peak VRAM and flags runs that exceed the nominal target. Increase `--headroom-gib` when a run crosses that target.

### Look up tested configurations

Every published run and every `bench-hardware` run on your PC feeds a hardware lookup. Open **Can My PC Run It? → Tested configurations** and filter by GPU, VRAM, operating system, model, and minimum context length. Pick a workload (model started, full coding suite, multi-file refactor, tool calls, 12K-token prompt, or stayed within the VRAM budget), then turn on **Only configurations that completed the workload**. Each result lists decode and prefill speed alongside the settings it was tested with: quantization, context, KV cache, placement policy, headroom, llama.cpp build, and Vulcaris version. Select two or three rows and choose **Compare selected** to see them side by side, with differing settings highlighted. By default only the newest run of each configuration is shown. Turn on **Include older runs** to see superseded ones.

The same lookup works from the terminal:

```powershell
vulcaris lookup --vram 12 --workload tool_calls --completed
vulcaris lookup --model qwen3 --all-runs --json
```

## Performance profiles

Open **Model settings** in the desktop toolbar, choose a profile, then select **Apply profile**. Vulcaris shows the running profile, actual KV cache precision, context window, and memory placement. The choice is saved for future launches.

| Profile | KV cache | Trade-off |
| --- | --- | --- |
| **Quality (lossless)** (default) | FP16 | Full precision. Runs the model file as published, with every expert and layer and your sampling settings. Vulcaris keeps the target context when it fits across GPU and RAM. |
| **Balanced** | Q8_0 | Uses less cache memory. Generated code and tool calls can change. |
| **Max Speed** | Q4_0 | Uses the least cache memory and can help a model fit more of its workload on the GPU. It can also reduce correctness, sometimes severely: on engine b13171 it made Qwen 2.5 Coder 7B fail every coding and tool task. Compare profiles before relying on it. |

Switching profiles keeps the same model weights and sampling settings. GPU and RAM placement can change with the cache footprint. Vulcaris falls back to FP16 when the selected quantized cache is unavailable and shows the actual cache in the desktop. Automatic Quality recommendations skip the compact Q3 option. You can still select an installed GGUF manually.

### See every setting in effect

Below the profile, **Model settings** lists each engine setting from the command that is running, not the plan. `vulcaris-cli status` prints the same list and the exact `llama-server` command, and `vulcaris-cli plan` shows it for a plan before launch. The Monitor's command box switches from **Planned** to **Running** once a model starts, including after a placement check or out-of-memory retry changes the command.

| Label | Meaning |
| --- | --- |
| Full quality | Placement, flash attention, batch size, threads, chat template, context size. These change speed or memory, not the model's math. |
| Wording may vary | Parallel requests, prompt-cache reuse and speculative decoding. Precision is unchanged, but batched or cached work can round differently, so identical temperature-0 prompts may be worded slightly differently. |
| Reduced precision | Q8_0 or Q4_0 KV cache from **Balanced** or **Max Speed**. |
| Can change answers | A reasoning limit you chose: **Off** or a token budget. |

**Reasoning.** Models that think before answering reason until they finish by default. Vulcaris never stops them early or adds "wrap up" text. In **Model settings → Reasoning** you can turn thinking off or cap it at 1,024, 4,096 or 16,384 tokens for every model at once. A cap ends the thinking at that length and the model then answers. It can still work through the problem in the visible reply. The choice applies the next time a model starts and shows in the settings list. On Qwen3 30B-A3B with a long counting question, the default thought for all 2,998 tokens allowed, a 1,024 cap stopped thinking at 1,023 tokens, and Off answered with no thinking.

**Speculative decoding.** Off by default. In **Model settings → Speculative decoding**, **Reuse repeated text** lets the engine propose the next tokens from text already in the conversation and check them in one step. It needs no extra model or download. The model checks every proposed token and keeps only what it would have written, so it helps most when a reply repeats what you sent, such as returning a pasted file with a small edit, and does little for new text. Checking several tokens at once can round differently, so long replies may be worded slightly differently late in the text. Each request in **API activity** shows how many proposed tokens were accepted. The setting applies the next time a model starts, and Benchmark My PC always measures with it off.

| Measured on an RTX 5070 Ti, temperature 0 | Normal | Reuse repeated text | Accepted |
| --- | ---: | ---: | ---: |
| Qwen 2.5 Coder 7B, return a 150-line file with one rename | 148 tok/s | 1,250 tok/s | 649 of 701 |
| Qwen 2.5 Coder 7B, write new code or prose | 154 tok/s | 154–155 tok/s | few or none |
| Qwen 3 30B-A3B, return a 150-line file with one rename | 81 tok/s | 286 tok/s | 649 of 701 |
| Qwen 3 30B-A3B, write new code | 84 tok/s | 81 tok/s | 38 of 242 |

[Method, all modes tried and where answers differed](ROADMAP-EVIDENCE.md#speculative-decoding-in-v0370)

Vulcaris never skips experts or layers, changes sampling settings or caps reply length. API requests reach the model as sent; the Anthropic adapter only translates the format. Replies change in one case, described under [Tool calls written as text](#tool-calls-written-as-text). Studio chat adds the assistant style you pick and, when sources are attached, citation instructions. Prompts longer than the context are rejected rather than cut, because context shifting stays off.

### Compare profiles on your machine

Open **Model settings → Compare profiles**, pick an installed coding model, then select **Compare 3 profiles**. The comparison uses the same model weights, context window, GPU reserve, and two-attempt limit for all three runs. It grades the full coding suite in the sandbox and checks OpenAI and Anthropic tool round trips. The previous profile and model are restored afterward.

Each profile also runs the tool suite three times (below). The report separates task, tool round-trip and tool-suite pass counts, median runtime-reported decode speed, elapsed coding and tool time, and peak VRAM. Failed attempts count toward elapsed time, so read the pass counts alongside timings.

### Tool-calling suite

The tool suite measures how reliably a model drives tools the way coding clients do. It has 12 tasks, 6 over the OpenAI API and 6 over the Anthropic API: exact and typed arguments, choosing one tool from five, answering without tools when none is needed, two independent calls, finding and reading a file, recovering from a tool error, forced and required tool choice, finding one value in a large result, and reading, editing and writing back a file. Tool results are fixed, so a task fails only because of the model's choices or the API translation. Code the model writes in the edit task is tested in the isolated sandbox. Without the sandbox, that task is reported as ungraded rather than failed.

Each task runs several times. The first run is at temperature 0. Later runs sample at temperature 0.7, as many clients do. OpenAI requests use fixed seeds. The Anthropic API has no seed, so its sampled runs can differ between suites. A task's score is how many of its runs passed.

With a model running, `vulcaris-cli tool-suite --repeats 5` runs the suite from the command line, prints a pass count for each task and saves the full report, including every call and reply, in the evals folder. Add `--json` for the report itself. **Compare profiles** runs it three times per profile.

| Measured on an RTX 5070 Ti, engine b13171, 5 runs per task, v0.39.0 | Runs passed | Tasks passed every run |
| --- | ---: | ---: |
| Qwen 3 30B-A3B | 55 of 60 (92%) | 11 of 12 |
| Qwen 2.5 Coder 7B | 45 of 60 (75%) | 8 of 12 |

[Method and failure details](ROADMAP-EVIDENCE.md#tool-calling-suite-in-v0380) · [Text tool-call recovery in v0.39.0](ROADMAP-EVIDENCE.md#tool-calls-written-as-text-in-v0390)

### Example results

One Windows run used Qwen 2.5 Coder 7B Q4_K_M, an 8,192-token context, and a GeForce RTX 5070 Ti. All three profiles kept inference fully on the GPU.

| Profile | Coding tasks | Tool round trips | Median decode | Coding time | Peak VRAM |
| --- | ---: | ---: | ---: | ---: | ---: |
| Quality | 1/3 | 1/2 | 142.0 tok/s | 27.0 s | 7.07 GiB |
| Balanced | 1/3 | 1/2 | 135.5 tok/s | 27.7 s | 7.02 GiB |
| Max Speed | 0/3 | 0/2 | 132.4 tok/s | 62.8 s | 6.63 GiB |

The multi-file task and Anthropic round trip failed across all three profiles. Quality and Balanced passed the OpenAI edit. Max Speed used less VRAM and completed fewer tasks. Results depend on the model, context, and hardware.

## Multi-Task Coding Benchmark (`eval-coding` v2)

Vulcaris includes a reproducible three-task coding suite (**`night-signals-ops` v2.0.0**) designed to answer whether a local model on your PC can handle realistic software maintenance and what it costs in wall time and GPU memory:

1. **`single_file_bugfix`** (`box_office.py`) — Fix inclusive discount threshold boundaries (`>=`), voucher clamping, and negative-input validation.
2. **`multifile_refactor`** (`venue_rules.py` + `booking.py`, read-only `festival_desk.py`) — Extract venue fee and capacity policy across two modules while preserving an existing caller contract.
3. **`edge_case_algorithm`** (`scheduler.py`) — Repair an optimal festival itinerary selector across unsorted screenings, exact walking handoffs, symmetric/missing routes, and deterministic tie-breakers.

### Scoring semantics, report storage, and execution isolation

- **Independent scoring:** Each task runs in a fresh ephemeral workspace with authoritative grading tests kept outside the editable directory (`RX`-only ACL). Editing tests, read-only callers, or paths outside the task allowlist is rejected as an `invalid_edit`.
- **Windows execution prerequisite & boundary:** On Windows 10/11, live grading runs inside a zero-capability **Windows AppContainer** (`PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES`) paired with a **Windows Job Object** (512 MiB memory cap, process cap, UI isolation, 10 s per-run timeout). Outbound/loopback network access and reads/writes to user directories (`~/.vulcaris`, project repos, chats, profiles, models) are blocked by the Windows kernel. If verified isolation is unavailable on a host, Vulcaris preserves generated patches for inspection and marks execution as unavailable instead of running untrusted code directly.
- **Reports & historical compatibility:** Versioned JSON reports save to `~/.vulcaris/evals/` (or `%VULCARIS_HOME%\evals`). Each report records per-task pass/fail, attempts, check-level diagnostics, model load time, total wall time, time-to-green, effective settings, and sampled whole-GPU peak VRAM (`null` / `unmeasured` when unavailable, never `0`). Historical v1 single-task reports (`private_repo_ledger_fix` v1.0.0) remain readable in the UI and CLI without being reinterpreted as 3-task v2 suite passes. Scoped setup recommendations require passing all 3 tasks (`3/3`) on `llama-server` on this installation while meeting any configured VRAM headroom target.

```powershell
# Run the full 3-task v2 coding suite on one model
python vulcaris.py eval-coding qwen2.5-coder-7b

# Compare two installed models back-to-back on the same suite version
python vulcaris.py eval-coding qwen2.5-coder-7b --compare qwen3-30b-a3b

# Iterate on a single task or set a GPU headroom target
python vulcaris.py eval-coding qwen2.5-coder-7b --task multifile_refactor --reserve-gb 2

# View saved coding benchmark history (v2 suites, single tasks, and legacy v1 runs)
python vulcaris.py eval-coding --history
```

## Core Capabilities

- **One Authoritative Compatibility Manifest** ([manifest.json](../vulcaris/manifest.json)) — Single source of truth for CLI, Desktop UI, API, and recommender (`tested` / `packaged` / `experimental` backend matrix, download + scratch space, vision sidecar metadata).
- **One-Command Engine Bootstrap (`vulcaris setup`)** — Resolves and installs the matching official prebuilt `llama.cpp` (`llama-server`) binary for your OS and GPU (`cuda`, `metal`, `vulkan`, `cpu`) into `~/.vulcaris/bin`.
- **Deterministic First-Run Recommendation (`vulcaris recommend`)** — Recommends a single best-fit model and practical context for your workload (`coding`, `chat`, `vision`), showing VRAM, RAM, SSD, and total disk footprint before downloading.
- **Tiered Memory Planner (`vulcaris plan`) & GQA-Aware GGUF Inspector (`vulcaris inspect`)** — Parses local `.gguf` v2/v3 headers (`block_count`, `head_count`, `head_count_kv`, `context_length`) and computes GPU VRAM → System RAM → SSD `--mmap` splits with configurable context and KV-cache quantization (`f16`, `q8_0`, `q4_0`).
- **Dual Local APIs + Streaming Desktop UI (`vulcaris run`)** — Serves a desktop workbench (`http://127.0.0.1:4141`, or chromeless `--app` window on Windows) with live GPU VRAM / System RAM telemetry, single-slot full-context KV prefix caching (`-np 1 --cache-reuse 256`), Markdown + live HTML/SVG preview, Stop Generation with instant upstream slot abort, **OpenAI-compatible** `/v1/chat/completions` (SSE + vision + tools), and **Anthropic-compatible** `/v1/messages` (live SSE + `tool_use` + `/v1/messages/count_tokens`).
- **Queued Resumable Multi-Artifact Downloader (`vulcaris pull`, `vulcaris rm`)** — Downloads main GGUF weights + vision `mmproj` projectors with pinned SHA-256 hashes, corrupt-partial auto-recovery, pause/resume/delete UI controls, disk-space preflight, and live MB/s + ETA.
- **Local Benchmarks & Redacted Diagnostics (`vulcaris bench`, `vulcaris diagnostics`)** — Reproducible cold/warm local benchmark runner and credential-redacted diagnostics export.

## Quick start from source

Use Python 3.12 for the tested Windows configuration. In a terminal:

~~~powershell
git clone https://github.com/bryanbans/Vulcaris.git
cd Vulcaris
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\vulcaris.exe run --app
~~~

Follow the setup guide to install the local engine and download a model. Use the Windows build instructions below for the native desktop executable. Keep the server on loopback for personal use.

## Standalone Executables (No Python Required)

Vulcaris ships both a **windowed desktop executable** (native WebView2/WKWebView window, zero terminal) and a **standalone terminal CLI executable**:

- **Windows Build:**
  ```powershell
  powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1
  ```
  Outputs:
  - `dist\Vulcaris.exe` — Double-click Desktop App (zero terminal window)
  - `dist\vulcaris-cli.exe` — Standalone Terminal CLI (`dist\vulcaris-cli.exe finder`, `hardware`, `calibrate`, `eval-coding`, `run`)

- **Windows Per-User Install (adds `vulcaris` to PATH + Start Menu shortcut, no admin required):**
  ```powershell
  powershell -ExecutionPolicy Bypass -File packaging\install_windows.ps1
  ```

- **macOS `.dmg` + CLI Build (run on macOS):**
  ```sh
  sh packaging/build_macos_dmg.sh
  ```
  Outputs `dist/Vulcaris-macos.dmg` (`Vulcaris.app`) and `dist/vulcaris` (CLI).

## Check the code sandbox

`vulcaris sandbox-check` runs the same isolation self-check the coding tools use and exits with code 1 unless generated code starts in the OS sandbox with the network and your files blocked. Run it with the packaged `vulcaris-cli.exe` to check what users get.

## Running Tests

```powershell
python -m unittest discover -s tests -t . -v
```

Run from the repository root in a virtual environment with the project installed. The test package creates a temporary Vulcaris home. Source CI runs discovery on Windows, Ubuntu and macOS with Python 3.12. The separate workspace performance job checks resource budgets.

Windows tests require verified AppContainer isolation. On Linux and macOS, tests that execute generated Python skip when the OS isolation probe fails. Checks for hidden assertions, redacted exports and refusal to execute without isolation still run. A skipped test provides no evidence of sandbox support. The packaged Ubuntu and macOS previews keep isolated Python disabled.

## Workspace performance in 0.10.0

- **Projects** loads summaries first. See [storage and upgrades](PROJECTS.md#storage-and-upgrades) before moving your history.
- **Spaces** saves page term counts in an unencrypted `.bm25` file beside the saved Space when ranking is needed. The index can reveal document words. Vulcaris checks the ordered page names and text before reuse. Adding or removing a source invalidates the index. Deleting the Space removes the index. Private mode and requests with temporary chat attachments skip persistent indexing. With Vulcaris closed, you can discard the index to rebuild it on the next ranked query.
- **Model loading** reuses a matching running or starting model in Studio. A ready process must answer its health check. Changing launch settings or replacing model files triggers a new launch. Stop and launch again to clear the process, or pass `"force_reload": true` to `/api/launch`. Benchmarks keep independent launches. The discovery cache holds up to 64 parsed GGUF headers, without holding weights open.

[Performance measurements and reproduction instructions](benchmarks/workspace-0.10.md)
