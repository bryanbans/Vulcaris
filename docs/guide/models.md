[Vulcaris](../../README.md) / [User guide](../README.md) / **Models**

# Choose a model and measure performance

[Start](start.md) · [Files](files.md) · **Models** · [Projects](code.md) · [Tools](tools.md) · [Privacy](privacy.md) · [Help](help.md)

**Automatic** is the default for local Studio Chat. With one model installed, you can start working immediately. With several, Vulcaris can switch models as the task changes. It only chooses installed models.

## Try native AMD HIP on Windows

AMD Radeon and Ryzen AI Max users can try the experimental HIP engine on Windows x64. Check [AMD's Windows compatibility matrix](https://rocm.docs.amd.com/projects/radeon-ryzen/en/latest/docs/compatibility/compatibilityryz/windows/windows_compatibility.html) and install the matching AMD driver and ROCm 10 runtime using [AMD's llama.cpp guide](https://rocm.docs.amd.com/projects/ai-ecosystem/en/latest/inference/llamacpp.html).

1. Stop any model running in Studio. With Offline Lock off, open **Setup wizard → Check engine**. If an engine is installed, choose **Change engine**.
2. Select **AMD HIP / ROCm · Experimental**, check the download size, then install. Vulcaris verifies the pinned llama.cpp archive and checks that exactly one ROCm GPU reports usable memory before activation. A failed probe keeps the existing engine.
3. Choose a small text model, test a reply, then try a larger model only if the memory estimate fits. On a Ryzen AI Max integrated GPU, the planner budgets shared RAM once using the reported GPU memory and available system RAM.
4. Inspect the model's launch information and GPU offload in **Monitor & Logs**. Enable Offline Lock after installing the engine and models. If HIP fails, return to setup and choose Vulkan or CPU only.

Alternatively, with Studio closed, use `vulcaris setup --backend rocm --dry-run` and `vulcaris setup --backend rocm` (use `vulcaris-cli.exe` from the Windows portable folder). The HIP path is experimental. Physical AMD inference, multi-GPU, full-window accuracy and speed claims remain unqualified. No driver or system settings are changed by Vulcaris.

## Benchmark and tune your PC

1. Open **Setup wizard** in the sidebar. For CPU-only laptops and shared graphics, start with Qwen 2.5 Coder 1.5B for chat or code. Try 3B if memory allows. For images, Qwen 2.5 VL 3B also needs a projector. Use a verified text model for the baseline test.
2. Choose **Save and benchmark**, or open **Benchmark My PC** in Basic or Power. Select the model, choose **Quick** and press **Run baseline**. This unloads the active model. Check the speed, delay before the first token, system memory use and both short answers.
3. Open **Optimize My PC**. Choose **Everyday chat** or **Coding** and press **Run comparison**. Each trial changes settings such as CPU threads, context size and cache precision. Only trials passing both checks can win a preset. More context leaves room for longer inputs but uses memory.
4. Select **Fastest**, **Balanced** or **Context & Precision**, then **Compare with baseline**. Retest the preset using the same test length. The baseline retest uses chat. The five-pair comparison below follows the saved task. A fast model can still miss an answer.
5. Start a passing preset from **Optimize My PC**. Use [a task benchmark](#compare-models-on-a-task) for a document or coding problem that matters to you.

Vulcaris uses **Context & Precision** to describe a preference for context length and cache precision. The short checks cannot establish overall quality.

![Studio presents measured settings and the trials used to select a preset.](../images/optimize-my-pc.png)

### Check a profile before switching

Open the model settings menu, choose a different **Performance profile** and select **Check first**. Vulcaris runs the print-shop sample and up to four of your newest [saved checks](#turn-a-correction-into-a-check) on the current profile and the new one, with the model and context you have loaded, then loads the current profile again. Each run reloads the model, so allow a few minutes. Checks from a Space that need review are left out. **Stop after this run** ends early and restores your setup.

The result compares cache precision, load time, time to the first word, generation rate and peak GPU memory, with each task's result on both sides. Vulcaris recommends keeping your setup if a task stops passing, if a reply runs to the token limit, or if generation is 10% slower, the first word 25% and 100 ms later, or loading 50% and 2 seconds longer. It reports not enough evidence when a run could not happen, a measurement is missing, or the new profile could not use its cache on this model. Each side runs each task once, so treat small speed differences as noise.

**Switch** keeps a copy of your current setup first, and changes nothing if it cannot save it. The menu then offers **Restore**, which works after a restart. It loads the earlier profile, runs the same tasks again and says whether they pass as they did before the change and whether your saved chats, Spaces and Space files are still there. Restoring changes the profile only. Engine updates and earlier app versions are restored from their own screens.

### Compare placement and restore a preset

To check a saved recommendation, open **Optimize My PC**, choose the preset and select **Compare with baseline**. In **Quick screening**, choose the five-pair llama.cpp comparison directly. It supplies its own native reference. Coding uses ten new Python questions. Return to the preset to see how many checks each side passed when the latest screen matches those settings. A miss blocks a speed conclusion. Starting the preset remains your choice.

With **Quick screening** selected and no preset attached, choose **Compare Vulcaris with llama.cpp auto-fit**. Allow time for ten launches. The order varies in each pair. The results show the median and range for five warm replies per side, plus ten distinct exact-answer checks per side. Open **Review all ten checks** to see whether a reply missed the answer, added text or hit the token limit. The time for correct answers excludes misses. Compare the pass lists before comparing times. Earlier screens repeated two questions and are labeled separately.

Studio shows the lowest available system RAM it sampled. If it falls below 1.5 GiB, close heavy apps or choose a smaller model. A timing interval requires six or more comparable Studio sessions and passing checks. Repeating a run without restarting counts toward the same session.

Open **Launch settings and raw timings** for the command settings and individual measurements. A lower time with a missed check is a reason to investigate. This screen never applies a winner.

Start a passing catalog text preset in **Optimize My PC**. After the model starts, Vulcaris checks the launch against the measured settings. Open **Benchmark history → Verified launches** to restart the latest or restore the previous distinct preset, even after reopening Studio. Check the model, task, precision and GPU reserve before switching. Private sessions do not add entries. Older runs without launch evidence retain the original compatibility checks.

## Sustained tests and history

Choose **Sustained** for one or five minutes to measure repeated replies. Compare speed, first-token time and system memory in the early, middle and late windows. Keep power mode and background apps consistent. The final reply and repeated accuracy checks can finish after the timer. If results look worse, repeat under the same conditions before changing settings.

Open **Benchmark history** to compare saved runs of the same length. Select a bar to change the reference when at least three matching runs are available. **Start selected settings** requires passing checks and a compatible engine, model, hardware and placement. If a file changed, run a new benchmark.

Studio retains up to 100 completed summaries in a local, unencrypted database. Private Session skips history. [Compare settings against a baseline](../DEMO-NOTES.md#compare-settings-on-your-own-pc).

## Share a physical PC result

A report from a CPU-only laptop, integrated GPU or 4–8 GB card helps others judge what fits. On the actual device, install a catalog text model that fits. Open **Benchmark My PC**, choose **Quick**, run the baseline and review the JSON under **Save or share results**. For the Windows ZIP, you can also open PowerShell in the extracted folder and run this example with the listed model installed.

```powershell
.\vulcaris-cli.exe bench-hardware qwen2.5-coder-1.5b --export result.json
```

Image models from the catalog, such as Gemma 3 12B Vision, run the baseline with their image projector loaded, the way they run in chat. Comparisons with presets and Optimize My PC use text models.

To post a result as a picture, open **Save or share results** after a Quick baseline. The **Result card** shows the model, measured speed, first token, load time, chat checks, hardware models, memory and settings. **Save image** writes a PNG, **Copy image** and **Copy as text** use the clipboard, and **Show GPU and CPU model names** can be turned off. A missed chat check stays on the card.

Review the file yourself. A [hardware report](https://github.com/bryanbans/Vulcaris/issues/new?template=hardware-benchmark.yml) is optional and public. Include the actual hardware, OS, runtime, power mode and any limits you imposed. Use a standalone Quick baseline. Leave out private paths, usernames, logs and screenshots containing personal details. If setup failed before a report was created, describe the failing step and error with identifying information removed.

## Choose a priority

Use **Model** beside the message box in Basic or Power. Studio remembers the setting in this browser.

| Mode | When to use it | What affects the choice |
| --- | --- | --- |
| **Automatic** | You alternate between short questions, code and files. | The request, attachments, local coding results and available memory. |
| **Fastest** | You want rapid drafts. | GPU fit comes first, then measured generation speed or an estimate. Loading time is separate. |
| **Highest Quality** | You can wait for a more capable model. | Coding results, available context, model capacity and cache precision. These signals cannot guarantee accuracy. |
| **Manual** | You need repeatable comparisons. | Choose a model in the header. Custom tuning also switches you to Manual. |

## Watch a routing decision

1. Ask a short question in Automatic. Look beneath the answer for the model name.
2. Follow up with *“Write a Python function that counts complete exposures in a fixed time budget. Test the exact boundary.”*
3. Expand the model explanation above the message box. Check the task, available GPU memory, placement and context window. Compare the model names under both replies.

On our test PC, the router moved from a 7B model to a 30B model for code. The larger model passed two local coding checks out of three. The smaller one passed one. [See measured results](../benchmarks/8-12-gib.md). Staying on the same model can be correct if it still fits best.

**Why can a long chat slow down?** The model and the text it needs to remember share memory. Vulcaris can adjust cache precision or split work between GPU and CPU. A fresh chat with just the relevant excerpts can leave more room. Studio loads one model at a time, so switching can delay the first word.

## Compare two models blind

Open **Model arena** in the sidebar. Choose two installed models, write a prompt or pick an example, and choose **Compare blind**. Both models answer in turn, one loaded after the other. The answers appear in random order as Answer 1 and Answer 2, and model names in the sidebar and header are blurred until you vote. After your vote, each answer shows its model, total time, time to first text and writing speed. These are measured on this PC. Writing speed is left out for answers under 20 tokens.

The leaderboard counts your votes overall and by kind of prompt, using the same rules as [Automatic](#choose-a-priority). **Preferred** counts a tie as half a win. It records what you liked, not a test score. Turn on **Let my clear favourites guide Automatic** to let a favourite with at least 3 votes and 60% preference win Automatic for everyday and reasoning prompts. A model that fits this PC better still comes first, and coding prompts keep using [measured results](#give-routing-better-evidence). [Watch a routing decision](#watch-a-routing-decision) to see *Your arena favourite* when your votes decided. In Power, **Recent votes** lets you delete one vote or all of them.

## Compare models on a task

Open **Guides → Run a benchmark**. Choose a case and one or two compatible installed models. Compare checks passed first, then elapsed time and peak GPU memory when available. A fast invoice answer is useful only if it extracts the right amounts.

**Your report card.** Each run shows how many checks passed out of those attempted, which ones were missed, answer time and time to the first word with model loading listed separately, peak GPU memory or *not measured*, the settings used and a one-sentence next step. Open **Expected and received** to compare each value with the answer key and read the full answer on this PC. A run that stops before scoring says so and is not counted as a wrong answer. The latest saved result for each model reappears when you reopen the guide, including after a restart. A result recorded against an earlier version of a case is marked outdated. A card describes only the named checks under those settings, not the model in general.

**Compare two models.** **Compare with** starts at **One model only**, because a second model means another load. After a single run, the card offers **Compare with** another installed model. With two results on the same case, a summary appears above the cards. A model that misses a required check is never preferred, however fast it is. If neither passes, both sets of misses are listed and neither is recommended. If both pass, Vulcaris compares peak GPU memory and answer time. Differences within about 10% of time or 0.25 GiB of memory count as ties, memory not measured on either side is not compared, and a model that exceeded your memory reserve is not preferred. It notes that each side ran once. Runs that did not finish, runs from an earlier case version and runs recorded on another installation are not compared. **What changed** lists the model, context, cache precision, reserve and engine differences. Case runs allow a 4,096-token reply so reasoning models can finish. A reply cut off at that limit is reported as unfinished, not wrong.

**Print shop / Release decisions** is a built-in text case that any installed chat model can run. It uses the five [print-shop files](../../examples/daily-sop/README.md), states the owner’s decision that there is no rush exception, and checks four answers: RELEASE or HOLD for P-101, P-102 and P-103, and who to notify when a test sheet does not match. Capitalization and spacing do not affect the score. The answer key is never sent to the model. The setup wizard offers **Save and check a task** to open it with your new model selected.

![A guided comparison shows correctness, elapsed time and memory for two models.](../images/guided-benchmark-demo.gif)

To check one wrong fact, use [Correct this answer](#turn-a-correction-into-a-check). To repeat a larger failure, switch to **Power** and choose **Make a benchmark** in Chat. Enter the values a document answer must contain or assertions a Python solution must pass. Vulcaris keeps the expected answers out of the prompt. [Try the camera timing case](../../examples/nightshift/README.md#benchmark-a-fix).

### Turn a correction into a check

When a reply gets one fact wrong, choose **Correct this answer** under it. Highlight the wrong part first to fill in **The wrong answer it gave**.

1. Check the question. Name what to check, such as *P-102 verdict*, and enter the correct answer.
2. Choose how to compare. **Same words** ignores capitals, spacing and end punctuation. **Exact text** does not. **Same number** reads `$1,200.00` as 1200. **Includes these words** accepts a longer answer that contains them.
3. Choose the files to send with the check. Pick the passage that shows the correct answer: choose **Show page**, select the sentence and choose **Use selected text**.
4. Open **What the model receives** to see the request. The correct and wrong answers are not in it. They are used only to score the reply.
5. Tick **I checked the correct answer and the passage**, then choose **Approve and save check**.

Vulcaris refuses a comparison that would accept the wrong answer you recorded, such as **Same words** for *hold* against *HOLD*. Run the saved check on the model that made the mistake and, under **Also run on**, on another installed model. Each card explains a miss in plain words. A model's answer can vary from run to run, so one pass does not prove it will never repeat the mistake.

Saving a check does not retrain or change a model. Choose **Edit** to change it. Each edit becomes a new version, and results from an earlier version are marked outdated. A check made in a Space is listed in that Space's Working Brief, belongs to it only and is deleted with it. If one of its files changes or is removed, the check is marked **Needs review**. Runs keep using the copy saved with the check until you edit it. Other checks are listed under **Guides → Run a benchmark**. Checks and their results are stored in `corrections` inside Vulcaris home and are not included in benchmark exports or shared results.

## Give routing better evidence

For **Fastest**, measure model speed in **Power → Hardware & benchmarks → Measure Selected Model Speed**. Repeat for each candidate. For coding, choose **Run Coding Benchmark** on the same screen or use the [local coding suite](../GUIDE.md#model-routing) with working Python isolation. A document benchmark helps you compare answers yourself. It does not establish coding ability.

[Open your own GGUF](../GUIDE.md#open-your-own-gguf) · [Inspect hardware fit](../GUIDE.md#hardware)

---

[← Files](files.md) · [All topics](../README.md) · [Next → Build an app and review code](code.md)

## Discover models

In **Models**, choose a task and select **Recommend**. Try **Use less memory** on a busy PC. Recommendations use the built-in catalog and work with Offline Lock enabled. Review the suggestion before choosing a download or changing the running model.

For more options, open the Hugging Face search and enter a public model name. Online search sends your query to Hugging Face. Reviewing a repository requests its file metadata. Vulcaris compares sizes locally against free disk space, available RAM and dedicated GPU memory after reserves. Shared GPU memory counts only once. Actual capacity depends on context, cache and runtime overhead. Check the Studio planner after download.

Search lists IQ, K-quant, MXFP4, NVFP4 and 16-bit files. NVFP4 and MXFP4 are listed but never the automatic pick.

**Which file to download.** Vulcaris marks one file as recommended:

- If a file of 4-bit precision or better fits on your GPU, the highest quality one that fits, up to Q6_K. Q8_0 and 16-bit files are larger and slower for little gain, so they are never the automatic pick.
- Otherwise the file closest to Q4_K_M that fits in GPU memory and RAM together. Part of the model then runs from RAM, where a smaller file is faster.
- A file below 4 bits only when nothing else fits. Those files are marked **Lower accuracy**.

**Split models.** Large models are often published in parts, such as `model-Q6_K-00001-of-00002.gguf`, sometimes in a folder per quantization. Vulcaris lists a complete set as one model with its total size, downloads each part, and checks the size and SHA-256 of every part. Sets with a missing part are not offered. Split files you add to the models folder yourself also appear once, by their first part, after every part is present. Deleting the model deletes every part.

**Architecture.** The review says whether Vulcaris has tested the model's architecture. Tested architectures (Qwen 2, Qwen 3, Qwen 3 MoE, Gemma 3, Llama and gpt-oss) have run end to end in Vulcaris on Windows, in most cases with one model. Others the engine supports, such as GLM 4, Phi 3 and Mistral, are marked experimental: they should run, but memory estimates may be less accurate. Embedding, audio and vision repositories are excluded. Use the built-in vision catalog for images.

**Where a file came from.** For each download, Vulcaris saves a source record beside the model file: the repository, the exact revision, each file's SHA-256 and size, and the license the publisher listed. **Models** shows it under each model, for example "From org/model at revision 1a2b3c4d5e6f · License: apache-2.0 · SHA-256 checked". A file you added yourself shows "Source not recorded".

Built-in catalog downloads are pinned to a fixed Hub commit, so a publisher re-uploading a file later can't make a download fail its checksum. If a download still doesn't match, Vulcaris deletes it and asks you to try again; that means it was damaged in transit.

Review the publisher and license before downloading. Gated models and adapters are excluded. Vulcaris pins the repository revision, checks each SHA-256 and reads the GGUF architecture before adding a file. These checks establish consistency with the publisher's metadata. Choose publishers you trust.

From the terminal:

```powershell
.\vulcaris-cli.exe discover qwen3                                  # search
.\vulcaris-cli.exe discover unsloth/Qwen3-1.7B-GGUF                # review files and the recommendation
.\vulcaris-cli.exe discover unsloth/Qwen3-1.7B-GGUF --download recommended
```

## Large models across GPU and system memory

A mixture-of-experts (MoE) model routes each token through a subset of its weights. Vulcaris reads the installed GGUF to measure expert blocks. When the full model exceeds GPU memory, it can keep attention on the GPU and assign some expert blocks to the CPU. The plan shows the estimated split. Free memory can change between preview and launch.

On a single dedicated CUDA GPU, the planner considers a smaller prompt processing batch when you set a GPU reserve, usable RAM is smaller than the model, or a memory retry is in progress. It uses the smaller batch only if another complete expert block fits on the GPU. The context and cache precision stay the same. Long prompts may take longer to process. The planner requires tensor and attention metadata for this choice.

A GPU reserve also skips the automatic speed comparison, including previously saved results. This keeps a faster launch from silently replacing the memory plan. The reserve is a planning target. Other applications and runtime overhead affect actual free memory.

On a qualifying hybrid CUDA startup failure due to GPU memory, Vulcaris tries a GPU budget 1 GiB below the failed estimate before moving all routed experts to RAM. This temporary limit does not change the saved GPU reserve. An explicit CPU-only launch remains on the CPU. See the [Windows measurements](../ROADMAP-EVIDENCE.md#adaptive-expert-placement-in-v0270).

### Quick inference check

Run `vulcaris-cli.exe bench qwen3-30b-a3b --json` from the installed version folder with that model and the local runtime available. Substitute your installed model ID as needed. The command waits for startup, then measures two short coding turns. It requests non-thinking mode, temperature zero and up to 1,024 generated tokens per turn. An error, incomplete reply or missing token count stops the benchmark. The reported rate includes prompt processing time. These timings do not grade the generated code.
