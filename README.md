<h1 align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/images/horizon-mobile.webp">
    <img src="docs/images/horizon.webp" alt="Vulcaris — Local AI, from first chat to full control.">
  </picture>
</h1>

## Private AI on your own PC that shows its evidence.

Vulcaris is a free, open-source Windows app. Ask about a letter and open the exact page behind the answer. Turn a pile of receipts into a table where every value points to its place in the photo, the sums are re-added by code and anything doubtful waits for you.

Your files stay on your computer. There’s no account, and once it’s set up it works with the internet turned off.

<p align="center">
  <a href="#put-local-ai-to-work">Watch demos</a> · <a href="docs/guide/files.md#turn-receipts-into-a-table">Scan to table</a> · <a href="#quick-start">Get started</a> · <a href="#hardware">Will it run?</a>
</p>

<a id="smart-secure-safe"></a><a id="choose-what-stays-private"></a><a id="keep-control-of-your-data-and-your-setup"></a><a id="document-analysis"></a><a id="chat-with-your-documents-completely-offline"></a><a id="evidence-based-answers"></a><a id="living-knowledge-base"></a><a id="private-memory"></a><a id="automated-ai-workflows"></a><a id="follow-an-answer-back-to-the-source"></a><a id="put-local-ai-to-work"></a><a id="put-private-local-ai-to-work"></a>
# Did you know you can run AI on your own PC?

You might already have everything you need. Vulcaris checks what your PC can handle, helps you choose an AI model and walks you through your first chat. You can even get started without a dedicated graphics card.

**Already running AI locally?** Vulcaris can split larger models between your graphics card and system memory. Use **Optimize My PC** to try different settings, then check whether faster replies still get the answers right.

<p align="center">
  <a href="https://bryanbans.github.io/Vulcaris/gpu.html"><img src="docs/images/watch-gpu.webp" alt="Watch in 60 seconds — Choose a model, start chatting and find the settings you can tune"></a>
</p>

We ran a **17.28 GiB model** with a **16 GiB graphics card** by using some of the PC’s main memory. It reached a median speed of 92 tokens per second across nine short replies and passed one of two exact-answer checks. [See how we tested it](docs/DEMO-NOTES.md#running-a-larger-model)

<a id="turn-your-files-into-a-private-knowledge-base"></a>
# Your data. Your AI. Your rules.

Ever wanted to ask AI about a bank statement, a medical bill or a personal letter, then stopped because you didn’t want to upload it?

If you’ve used ChatGPT or Claude, the conversation will feel familiar. Ask a question, follow up and check the original passages. Your PC does the work, so you don’t have to send your files to an AI service. With **Offline Lock** on, Vulcaris can’t connect to the internet.

<p align="center">
  <a href="https://bryanbans.github.io/Vulcaris/sop.html"><img src="docs/images/watch-sop.webp" alt="Watch in 60 seconds — Ask about a fictional insurance letter and verify the answer on your PC"></a>
</p>

We asked whether mailing an appeal on the last day was enough. The AI said no, but Vulcaris couldn’t verify its follow-up reference. We opened the original letter from the first reply and checked the wording.

[Try the fictional letter](examples/private-documents/README.md) · [Download the five sample files](https://github.com/bryanbans/Vulcaris/releases/download/v0.42.1/Vulcaris-project-review.zip) · [Try the demo and check the answers](examples/project-review/README.md)

<a id="build-and-test"></a><a id="projects"></a><a id="take-an-idea-from-conversation-to-working-code"></a><a id="coding-tools"></a><a id="claude-code-on-your-own-gpu"></a><a id="claude-code"></a><a id="codex-cli"></a><a id="bring-local-ai-to-your-development-tools"></a>
<a id="your-own-ai-agent-no-subscription"></a>
# Your own AI assistant. No subscription.

What if you could hand off a job you do every Friday? Give Vulcaris your notes and let it pull together what changed, who’s doing what and what’s due next.

Set it up once in **Basic mode**. Each week, add your latest notes and approve the next draft. It all happens on your PC, with no extra app to install.

<p align="center">
  <a href="https://bryanbans.github.io/Vulcaris/agent.html"><img src="docs/images/watch-agent.webp" alt="Watch in 60 seconds — Turn two notes into a weekly update in Vulcaris Basic"></a>
</p>

We tried it with two notes from a food drive. **Both assignments and both deadlines were right.** The draft said nothing was blocking the van booking. One click on **Inspect** showed the rental office was still waiting for a deposit.

[Try it with the sample notes](examples/weekly-review/README.md) · [Download both notes](https://github.com/bryanbans/Vulcaris/releases/download/v0.43.0/Vulcaris-weekly-review.zip) · [See what we checked](docs/DEMO-NOTES.md#checking-the-weekly-update)

<a id="why-benchlm"></a><a id="what-benchlm-does"></a><a id="what-you-can-do"></a><a id="who-is-benchlm-for"></a><a id="quick-start"></a><a id="guided-workflows"></a><a id="up-and-running-in-3-steps"></a><a id="see-it-in-action"></a><a id="get-started-on-windows"></a><a id="start-your-first-local-session"></a>
## Get started on Windows

<p align="center">
  <a href="https://github.com/bryanbans/Vulcaris/releases/download/v0.46.0/Vulcaris-0.46.0-windows-x64-setup.exe"><img src="docs/images/get-windows.png" width="256" height="48" alt="Download Vulcaris 0.46.0 for Windows x64"></a><br>
  <strong>v0.46.0</strong> ·
  <a href="https://github.com/bryanbans/Vulcaris/releases/download/v0.46.0/Vulcaris-0.46.0-windows-x64.zip">Portable ZIP</a>
</p>

> **Before installing**, [verify your download](docs/guide/start.md#verify-the-windows-download). The Windows installer and executables are unsigned, so Windows may show an unknown-publisher warning.

1. **Install Vulcaris** or extract the portable ZIP. Open Studio in **Basic** mode.
2. **Pick a task** in the [setup wizard](docs/guide/start.md#setup-wizard). Review the download sizes, then install the engine and model. Already have a compatible [GGUF model file](docs/GUIDE.md#open-your-own-gguf)? Open it in place.
3. **Start the model** and turn on **Offline Lock**. Attach the [sample letter](examples/private-documents/README.md) in Chat and ask “Why was the claim denied, and when must the appeal arrive?” Open the citations to check both answers.
4. **Turn receipts into a table.** Choose **Scan to table** in the sidebar, then **Try 12 sample receipts**. One prints a wrong total on purpose. See if Vulcaris catches it.

[Installation guide](docs/guide/start.md) · [Troubleshooting](docs/guide/help.md)

<a id="basic-or-power"></a>
## Why Vulcaris?

**Already using LM Studio or Ollama?** Bring a task you know well. Vulcaris helps you decide which model and settings you’d trust with that task on your PC.

- **Find a fit.** See which models fit in graphics memory and which can use system memory too.
- **Check what you gain.** Run **Benchmark My PC**, try **Optimize My PC**, then compare speed and answer checks side by side.
- **Use the result.** Take the setup you chose into a private document review or connect your coding tools. Switch to **Power** to inspect requests and memory use.

In [our coding comparison](docs/DEMO-NOTES.md#choosing-between-two-models) with a simulated 8 GiB graphics memory limit, the smaller model generated code **over three times as fast**. Both passed the same tests and missed the same edge case. We’d pick the smaller model for that job.

<a id="hardware"></a><a id="models"></a><a id="will-it-run-on-my-pc"></a><a id="a-model-that-fits-your-pc"></a><a id="model-fit"></a><a id="bring-your-hardware-and-your-models"></a><a id="your-own-models"></a><a id="use-the-gguf-files-you-already-own"></a>
## Hardware requirements

**Windows x64** is the supported release. You can start without a dedicated graphics card. Studio checks available memory and storage before you download a model.

| Free system RAM | Models to try first |
| --- | --- |
| Around 4 GiB | A small 1.5B model |
| 8 GiB or more | Explore 3B or 7B models |

These estimates assume a 4,096-token context. Longer conversations need more memory. A 7B model has roughly seven billion parameters.

**Have a graphics card?** Vulcaris supports NVIDIA CUDA and compatible Vulkan GPUs, including AMD and Intel. The demos used an RTX 5070 Ti with 16 GiB of graphics memory and 63 GiB of usable system memory.

[Check your hardware](docs/guide/models.md) · [Linux and macOS preview status](docs/PLATFORM-VALIDATION.md)

## Privacy and limitations

- **Offline Lock** blocks remote connections from Vulcaris. Other apps and coding agents control their own network access.
- **Private Session** keeps new messages out of saved chat history. Existing files remain on disk. Saved local databases are **unencrypted**.
- **Check important answers.** A model can miss a rule or break working code. Open the source passages and test edits before relying on them.

[Privacy and storage](docs/guide/privacy.md) · [What the AI missed](docs/DEMO-NOTES.md#checking-five-files)

<a id="for-developers"></a>
## Documentation

<a id="benchmarks"></a><a id="what-can-my-pc-run"></a><a id="coding-results"></a><a id="a-30b-model-an-8-gib-gpu-memory-budget"></a><a id="run-bigger-models-within-your-memory-budget"></a><a id="run-a-30b-model-at-816-gib-vram-targets"></a><a id="benchmark-your-own-pc"></a><a id="compare-a-tuning-preset-with-your-baseline"></a><a id="track-performance-across-sessions"></a><a id="make-the-setup-your-own"></a><a id="find-your-pcs-sweet-spot"></a><a id="benchmarks-that-measure-speed-and-completed-work"></a><a id="full-quality"></a><a id="full-quality-with-every-setting-shown"></a><a id="your-model-your-quality-settings"></a><a id="full-model-quality-comes-first"></a><a id="full-quality-by-default-every-setting-explained"></a><a id="monitor"></a><a id="live-monitor"></a><a id="model-routing"></a><a id="terminal-workspace"></a><a id="see-what-your-pc-is-doing"></a><a id="plan-before-you-send"></a><a id="a-real-control-room-for-power-users"></a><a id="see-your-hardware-working-in-real-time"></a><a id="safe-updates"></a><a id="update-without-losing-a-working-setup"></a>
- **Learn** — [User guide](docs/README.md) · [Sample workflows](examples/README.md) · [Behind the demos](docs/DEMO-NOTES.md)
- **Tune** — [Compare models](docs/DEMO-NOTES.md#choosing-between-two-models) · [Benchmark your PC](docs/DEMO-NOTES.md#compare-settings-on-your-own-pc) · [Quality settings](docs/DEMO-NOTES.md#did-a-faster-setting-change-the-answer)
- **Manage** — [Automatic model selection](docs/DEMO-NOTES.md#see-why-studio-picked-a-model) · [Live monitoring](docs/DEMO-NOTES.md#find-out-why-a-reply-slowed-down) · [Engine updates and rollback](docs/DEMO-NOTES.md#should-you-keep-the-new-engine)
- **Build** — [Connect coding tools](docs/GUIDE.md#connect-coding-tools) · [CLI and API reference](docs/GUIDE.md) · [Build from source](docs/GUIDE.md#quick-start-from-source) · [Projects](docs/PROJECTS.md)

## Community and feedback

The published GPU results come from one PC. If you have a laptop, integrated graphics or a physical 8 or 12 GiB card, your experience can help the next person decide what to try.

[Report your first run](https://github.com/bryanbans/Vulcaris/issues/new?template=first-run.yml) · [Share a hardware benchmark](https://github.com/bryanbans/Vulcaris/issues/new?template=hardware-benchmark.yml) · [See the roadmap](docs/ROADMAP.md)

GitHub reports are public. Remove personal details from exports and screenshots before posting.

Vulcaris is independently built and free under the [MIT license](LICENSE). Star the repository to bookmark it or [buy Bryan a coffee](https://buymeacoffee.com/bryanbans) to help test more laptops and affordable GPUs.

[Report an issue](https://github.com/bryanbans/Vulcaris/issues/new) · [Bryan on GitHub](https://github.com/bryanbans) · [Hardware partnerships and collaborations on LinkedIn](https://www.linkedin.com/in/bryanbans/)
