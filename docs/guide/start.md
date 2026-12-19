[Vulcaris](../../README.md) / [User guide](../README.md) / **Start**

# Install and get your first answer

**Start** · [Files](files.md) · [Models](models.md) · [Projects](code.md) · [Tools](tools.md) · [Privacy](privacy.md) · [Help](help.md)

Start in **Basic** on Windows x64. You need a connection for the initial engine and model downloads. You can work offline once both are installed. For macOS or Ubuntu, check the [preview status and limitations](../PLATFORM-VALIDATION.md) first.

**Update recommended.** [Version 0.42.1](../../CHANGELOG.md) strengthens access checks for local Studio data. If you have an earlier version, update before using Studio with personal information.

## Verify the Windows download

The Windows x64 installer and ZIP for [v0.45.0](https://github.com/bryanbans/Vulcaris/releases/tag/v0.45.0) are unsigned. Windows may display an unknown-publisher warning. Follow your device’s security policy. A matching hash verifies the file against the published copy. It does not certify the publisher.

Download [windows-SHA256SUMS.txt](https://github.com/bryanbans/Vulcaris/releases/download/v0.45.0/windows-SHA256SUMS.txt) from the same release. In PowerShell, open the download folder and run the command for your file

```powershell
Get-FileHash .\Vulcaris-0.45.0-windows-x64-setup.exe -Algorithm SHA256
Get-FileHash .\Vulcaris-0.45.0-windows-x64.zip -Algorithm SHA256
```

Compare the entire hash with the line for that filename before opening it. If they differ, stop and download the matching files again.

## Upgrade or uninstall

**Moving from BenchLM?** Close BenchLM and run the Vulcaris installer manually once. The old updater looks for the former installer name. Keep the same Windows account and data folder to retain your models, chats and settings. Automatic updates are optional and available only in the installed Windows desktop app. The portable ZIP and Python packages stay manual.

**For future releases**, open the privacy button in Studio’s top bar (for example, **Local**). In **Privacy & network**, select **Check and install on exit** once or enable **Automatic updates** to check at startup. This contacts GitHub for the latest stable release, its signed Windows checksums and the installer. No prompts, models or files are uploaded. Offline Lock pauses updates.

Wait for the verified message. You can cancel a staged update here. Close the CLI and exit Studio when ready. Setup runs without administrator privileges. Once it finishes, open Vulcaris from Start. If a download was interrupted, check again.

**Recovery.** Setup opens the new desktop invisibly with an empty temporary profile before switching versions. A failed startup check leaves the current installation active. If an attempted automatic installation did not complete, check manually to retry that release. After an automatic update, the new version must open its window once with your own data. If it closes or fails before that, the next start asks whether to open the previous version instead. Choose **No** to try the new version again. For a problem you notice later, open **Vulcaris (previous version)** from Start. This runs the earlier app against your existing data. It does not revert conversations or change the primary shortcut. Close one version before opening another. Back up important work before upgrading.

**Check speed after an update.** When Vulcaris or its engine has changed since you last ran **Benchmark My PC**, Studio offers once to run the same test again. The result then shows the earlier and current numbers side by side and says whether this version is slower, the same or faster. It counts as slower when generation is at least 10% slower, the first token or loading takes clearly longer, or fewer checks pass. Vulcaris compares only runs on the same PC with the same model file, context, cache, preset and test length. Settings Vulcaris chooses for you, such as GPU layers and placement, may change with an update, so they are listed rather than required to match. One run can vary, so repeat a slower result before acting on it. `vulcaris-cli update-check` prints the same comparison for every model you have benchmarked and exits with code 2 when one is slower.

**Update the engine.** llama.cpp publishes new engine builds several times a day. In **Privacy & network**, select **Check for a new build**, then **Update to *build* with speed check**. Vulcaris downloads the build beside your current engine (about 750 MiB for NVIDIA), checks every file against its published SHA-256 and starts it once. It then runs Benchmark My PC's standard test on your current engine and the new build, with the same installed catalog chat model and settings. The new build replaces the current one only if it is not slower by the same rules as above and passes as many chat checks. If the first round looks slower, both builds run again and each keeps its best result, because a new build's first load can be slow while its GPU code is prepared. The running model stops during the test and starts again afterwards. The previous build is kept: **Roll back** switches to it, and selecting it again switches back. From a terminal, use `vulcaris-cli engine status`, `check`, `update` or `rollback`; `update --unchecked` skips the speed check and is not recommended. Offline Lock pauses engine downloads, but rollback still works. The experimental HIP engine stays pinned to its qualified build.

**Verification.** The installed updater checks the detached RSA signature on `windows-SHA256SUMS.txt` with a built-in public key and verifies the exact versioned installer’s SHA-256 again before running it. The signature file ends in `.sig`. This protects updates after the first installation. The installer itself has no Authenticode signature.

### Manual installation

Close Vulcaris and its CLI before running the new installer. Choose **Install and open**. Setup installs under `%LOCALAPPDATA%\Programs\Vulcaris` for the current account. Each release gets its own folder under `versions`. The Start menu shortcut points to the new version. Earlier installed versions use disk space until uninstall. Setup blocks downgrades and refuses an unrelated nonempty destination.

Coming from a ZIP? Use the same Windows account and data location. New installations use `%USERPROFILE%\.vulcaris`. If that folder is absent, Vulcaris reuses an existing `%USERPROFILE%\.benchlm` in place. `VULCARIS_HOME` takes precedence over the legacy `BENCHLM_HOME` setting. A temporary `VULCARIS_HOME` set in a terminal does not carry over to the Start menu. Keep using the same environment or set the variable for your account first. Back up important data and keep your ZIP folder until you check the new launch. Setup does not move existing files or rewrite custom paths.

In **Windows Settings → Apps → Installed apps**, select **Vulcaris → Uninstall** to remove the installed application and shortcut. Your models, chats, preferences and previous ZIP folders remain. Uninstall also removes temporary folders Vulcaris left in `%TEMP%` after a forced close.

Vulcaris unpacks itself into `%TEMP%\_MEI…` while it runs and removes the folder when it closes. If Windows shuts down with Vulcaris open, or it is ended from Task Manager, the folder stays behind (about 35 MB). The next start removes such folders once they are 10 minutes old and no running copy of Vulcaris is using them.

## Setup wizard

Studio opens the wizard on first use. Choose **Setup wizard** in the sidebar at any time in Basic or Power. On a narrow screen, open the sidebar first. Repeating setup keeps your chats and installed models. **Exit setup** leaves the default unchanged. Downloads already started can continue in the background.

1. **Your PC** shows processor, graphics, available memory and disk space. Pick Everyday chat, Coding or Images. Integrated graphics may share system RAM.
2. **Engine** reuses an existing installation. On a new PC, check the download size, then install the engine. Automatic uses detected hardware. CPU only is available when installing without GPU acceleration. The size covers compressed archives, including the CUDA runtime when needed. Allow extra space for unpacking.
3. **Model** shows a suggestion, one reason for it and **What matters most** on this PC, for example how much graphics memory it leaves for other apps, missing storage or running on the processor only. For everyday chat it prefers a model that answers directly over one that reasons at length first, once both fit. These are estimates from file size and detected memory, not test results. Readings Vulcaris could not take are marked **Unknown**. A lighter or larger option shows its memory, context and download trade-off. Choose **Inspect** to review it and **Back to** to return to the suggestion. In Power, **Recommendation details** lists the model ID, file, quantization, placement, GPU layers, context, cache precision, reserve, engine and evidence. Choose a different model from the list or open your own GGUF file. Download, pause or resume as needed. Keep Offline Lock on if you already have everything locally. Otherwise, exit setup and turn it off before downloading.
4. **Test** starts your selection. Starting another model replaces the running one. Send the optional test prompt to confirm a local text reply, or skip it after the model loads. This basic check does not score the answer, run code, test image recognition or measure generation speed. If the model restarts with different settings, send the prompt again.
5. **Finish** shows what was confirmed: **Estimated fit**, **Answered locally** with the reply time once the model was loaded, and **Passed these checks**, which stays *Not checked* until a scored test runs. It saves the running model as your default. **Save and check a task** opens the built-in [print-shop check](models.md#compare-models-on-a-task) with this model selected. Choose **Save and open chat** to start work. For chat and coding, an optional checkbox adds an example if your draft is empty. Edit or discard it before sending. For an eligible catalog text model, choose **Save and benchmark** to [measure your baseline](models.md#benchmark-and-tune-your-pc). **Save and optimize** opens a settings comparison for chat or coding. Neither option starts timing until you press the run button.

**Testing a preview or reporting a setup problem?** Include the OS version, app version and installation method. Check the engine against the one you installed. In v0.42.0 the report assumes Windows and can show the detected GPU backend even when you chose CPU only. Correct those lines before posting. Remove any identifying details from errors.

**Send feedback.** Choose **Send feedback** in the sidebar, or in the setup wizard's header, to tell us how your first run went or to report a problem. Vulcaris shows a short report you can review and copy: operating system, processor, memory, graphics, engine build, catalog model names, what is running and any last error with file paths and your user and computer names removed. **Open GitHub form** opens a public issue form in your browser. Vulcaris sends nothing itself.

## Set up Studio

1. Choose the [Windows installer or ZIP](https://github.com/bryanbans/Vulcaris/releases/latest) and verify it.
2. Run the installer and select **Install and open**, or extract the entire ZIP into a writable folder and open **Vulcaris.exe**. Python is included.
3. Follow the setup guide. Install the engine, then pick one recommended model that fits. Start with a small text model for writing or code. For photos and scans choose a vision model and its matching projector.
4. Open **Chat**. Check the model name at the top. If you see **Demo**, open **Models** and start an installed model before testing.

## Create my AI assistant

On the home screen, describe what you want help with under **Create my AI assistant**, for example *Quiz me on my biology notes before the exam*, and select **Create**. Vulcaris suggests a setup from your words, on this PC, without starting a model:

- **Name** comes from how you describe your files, such as *Biology notes · Study coach*.
- **What it does** is one of: check work against your procedures, prepare questions and figures, teach and quiz you, write and fix code, read images and scans, summarize, or everyday help. The words that led to it are shown underneath.
- **How it answers** is *only from your files, with quotes* when you ask for that, *from your files, naming each file* when files are involved, and *everyday answers* otherwise.
- **Your files** can be chosen now or added later from the Space bar.
- A schedule in your description, such as *every Monday at 9am*, offers a report on the assistant's files. It needs files, reads only that assistant's files and waits for your review in **Workflows**.
- **Instructions it follows** holds the text the model receives, starting with your request in your own words. Edit it as you like.

If the assistant needs a model you don't have yet, such as an image model for scans, select **Set up** under the plan. The setup wizard opens on the right task and suggests a model that fits this PC. Finish it, or leave it early, and you return to your assistant with your edits kept. On a new installation you can also describe your assistant on the wizard's first page. It picks the task, and **Save and create my assistant** at the end opens the plan for review.

**Create assistant** makes a Private Space with these settings and opens it. Three suggested questions appear above the message box until you send the first one. For an image assistant, choosing one asks you to attach the image first. Opening the assistant later selects its model and answer mode, and leaving it restores yours. If you had no files when you created a scheduled assistant, add them and select **Turn on report** in the Space bar, or **Not now**. Change the name, what it does, how it answers and its instructions in **Space settings**. Deleting the Space also removes its scheduled report. Private conversations cannot create assistants.

## Try a question you can check

Keep the model you just started. The wizard selects **Manual** so your first chat uses that model. Paste this prompt and press **Enter**.

> I have ten minutes to photograph a meteor shower. Each exposure takes 60 seconds, followed by 2 seconds to save the photo. How many complete photos can I save? Show the calculation.

**Check the answer.** Nine photos take 558 seconds. Ten take 620 seconds, which exceeds the 600-second limit. If the model gives ten, ask it to include the save time after every shot.

Now ask *“What if I shorten each exposure to 10 seconds?”* in the same chat. Expect **50 photos**. Use **Shift + Enter** for a new line. Choose **New chat** when you want to leave the old conversation behind.

## Find your way around

| If you want to… | Open |
| --- | --- |
| Ask about one document | **Chat → +** |
| Reuse a set of files | **Private Spaces → + New** |
| Organize tasks in threads | **Projects** |
| Download or start a model | **Models** |
| Measure performance over time | **Benchmark My PC** and **Benchmark history** |
| Compare settings and retest | **Optimize My PC** and **Compare with baseline** |
| Repeat initial setup | **Setup wizard** in the sidebar, or **Settings → Setup guide** |

Switch **Basic** to **Power** in the header for manual controls, Git, external agents and diagnostics. Automatic routing, benchmarking and guided tuning work in either mode.

[Setup stuck?](help.md#setup-and-launch) · [Build a live preview of the photo calculator](code.md#preview-a-small-app)

---

[All topics](../README.md) · [Next → Chat with files and check sources](files.md)
