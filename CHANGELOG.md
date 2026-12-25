# Vulcaris changes

[Windows releases](https://github.com/bryanbans/Vulcaris/releases) · [Setup and verification](docs/guide/start.md) · [Test evidence](docs/ROADMAP-EVIDENCE.md)

## Unreleased

**Scan to table**

- Wrong values no longer pass as **Checked** in the cases we found. An invoice number must match the second reading exactly, dashes and slashes included. A receipt with no vendor, or with nothing to add up, goes to **Needs review**.
- The currency comes from the whole document, so *Total AUD* or *A$* settles it. A bare *$* stays *$* instead of being saved as US dollars.
- A date such as 05/12/2026 is checked only when something on the document settles which way round it goes: its currency, or another date. Otherwise the row names both dates and asks you to choose, with one tick to apply your choice to the other dates like it.
- Fewer good scans need review. Tilted photos are turned level before the second reading, lines with quantity and unit price columns are understood, and a printed tip, delivery charge or discount explains a total.
- Long invoices are no longer cut off and shown as a blank row. If the model does stop early, the row says lines may be missing.
- Tables saved by 0.46.0 are checked again with these rules when you open them, so some rows can move to **Needs review**.
- The reason a row needs review is now above the image, and the total and status stay in view while a document is open. Reading shows the time left. Files that are not images say what to do with a PDF or an iPhone HEIC photo.

**First use**

- While a table is being read or two models are being compared, sending a message says so and keeps your draft. You can open other chats meanwhile.
- Replies show headings, lists and italics instead of raw `#` and `*`.
- Vulcaris reopens with the default model you saved, not the last one you tried, and `vulcaris run` starts it too. New assistants use it too when it suits the task.
- The check that runs before an in-app update no longer fails when Windows is slow to release its temporary files.
- **Try sample chat** is gone from Models. Without a running model, the local API says so in plain words.
- Download sizes agree between Models and setup, and setup offers **Resume download** after a restart.
- A download blocked by Offline Lock explains itself on the page you are on. The Offline Lock switch shows at full size and unavailable buttons look unavailable. **Stop** in Model arena also works while a model loads.
- Home has a **Scan receipts to a table** card. **No model installed** opens the setup wizard. An answer that needs files offers **Add files**.

## [0.46.0](https://github.com/bryanbans/Vulcaris/releases/tag/v0.46.0)

- **Scan to table** in the sidebar turns a folder of receipts or invoices into a table, on this PC. Drop images or a folder, or choose **Try 12 sample receipts**. The image model reads each document once as a whole and again in overlapping strips. A value counts as found only when a strip reading contains it too, and pointing at a value highlights where it is in the image. Code, not the model, adds up line items, subtotal and tax. A total that does not match, a value not found again or a date that cannot be read puts the row under **Needs review** with the reason in plain words. Correct a value and the checks run again, or mark the row as reviewed.
- Tables are saved with copies of their images under `tables` in your Vulcaris folder, so you can stop and continue reading later. **Export CSV** writes one row per document, noting what you edited. Power also offers a line-items CSV. Cells that a spreadsheet would run as a formula are written as plain text. In a Private Session nothing is saved and the table stays on screen until you close it.
- Without a model that reads images, Scan to table opens the setup wizard on Images.
- **Model arena** in the sidebar runs two installed models on the same prompt, one after the other, and shows their replies as Answer 1 and Answer 2 in random order. Model names stay hidden until you vote for one, a tie or both bad. Then each answer shows its model, how long it took and its writing speed, all measured on this PC.
- Your votes build a leaderboard of your own preferences, overall and by kind of prompt, kept on this PC. If you turn on **Let my clear favourites guide Automatic**, Automatic picks your favourite for everyday and reasoning prompts once it has at least 3 votes and 60% preferring it. Fit on this PC still comes first, coding keeps using measured test results, and the routing reason says when your votes decided. Power lists recent votes so you can delete one or all. Private Session saves no votes.
- Sending an image in Manual mode with a model that does not read images now offers **Use** with your installed image model, or **Set up a model for images** when there is none. Your draft and image stay attached.
- The remaining BenchLM names are gone from what Vulcaris shows and writes. Setup no longer says "formerly BenchLM", reports record `vulcaris_version`, and new engine and model records are named `vulcaris-engine.json` and `.vulcaris-source.json`. Files and profiles saved under the old names still load. The installer keeps its original Windows app ID so existing installations upgrade in place.
- The Projects window shows its icon instead of having it blocked.
- **Benchmark My PC** runs a baseline for catalog image models such as Gemma 3 12B Vision, the suggested everyday model on 12 and 16 GB cards. The model runs with its image projector loaded, as in chat, and the report and result card say so. Comparisons and Optimize My PC still use text models.
- With a model already running, setup no longer counts that model's memory as taken. Opening setup on Images while Gemma 3 12B Vision was loaded suggested downloading a 3B model instead of the installed Gemma.
- Setup opened from Scan to table ends with **Save and return to Scan to table** instead of a button about an assistant.
- A Quick baseline in **Benchmark My PC** now offers a **Result card** under **Save or share results**: a picture with the model, measured writing speed, first token, load time, chat checks, your GPU and CPU models, memory and settings, the Vulcaris and engine versions and the month. **Save image**, **Copy image** and **Copy as text** keep it on this PC until you choose where it goes. Turn off **Show GPU and CPU model names** to leave them out. The card is drawn from the same allowlisted report as the JSON, with no file names, paths, account or computer names, and the image carries no metadata.

## [0.45.1](https://github.com/bryanbans/Vulcaris/releases/tag/v0.45.1)

- Before any model is installed, the sidebar and header no longer name a model you don't have. They say **No model installed** and point to the setup wizard. Setup's test step no longer says it will replace a loaded model when nothing is loaded, and a model you add from a GGUF file shows up at once.
- Saved chats, case results and Optimize My PC name a model you added from a GGUF file by its file name, not its full folder path.
- `vulcaris diagnostics` and the diagnostics bundle replace your Vulcaris folder with `<vulcaris-home>` and your home folder with `~`, keep only the file name of any other path, and mask your account and computer names. Earlier bundles included full paths from settings, the engine command and recent logs.
- **Suggest as decision** and **Prepare staff copy** appear under a Space answer only when that Space has files. Basic mode no longer shows the prompt token count under each reply. Power still does.
- For everyday chat, setup now suggests a model that answers directly. On 12 and 16 GB graphics cards that is Gemma 3 12B Vision instead of DeepSeek-R1 Distill Qwen 14B, which writes long reasoning before every reply. DeepSeek-R1 is still suggested for coding and stays in the model list. Fit on your PC still decides first.
- With a manually chosen model that reads images, the note above the message box no longer asks you to select a vision model before importing scans.
- Escape closes the privacy, model and settings menus in the header and returns focus to their button.

## [0.45.0](https://github.com/bryanbans/Vulcaris/releases/tag/v0.45.0)

- **Create my AI assistant** on the home screen sets up an assistant from one sentence in your own words, such as *Check our job tickets against our shop procedures*. Vulcaris reads it on this PC, with fixed rules that work before a model is installed, and suggests a name, what the assistant does, how it answers and whether it needs your files. Each choice shows the words that led to it, and you can change any of them and its instructions before anything is created.
- The assistant is a Private Space with your files, instructions, answer mode and three suggested first questions. Asking for answers *only from our files* or for quotes chooses exact excerpts. Mentioning a schedule, such as *every Friday at 3pm*, offers a report on those files that waits for your review. Private conversations cannot create assistants.
- When the assistant needs a model you don't have, such as an image model for scans, or the local engine, **Set up** opens the setup wizard on the right task with a suggested download. When setup finishes, or if you leave it early, you return to your assistant with your edits and files kept. You can also describe your assistant on the wizard's first page. It picks the task for you and offers **Save and create my assistant** at the end.
- Each assistant keeps its own answer mode and model. Opening it selects them, new chats inside it keep them, and leaving it restores what you used before. Text assistants prefer a text model, and image assistants an image model. Setting up a model for one assistant keeps your everyday default.
- If you had no files when you created a scheduled assistant, its Space bar offers the report once you add some, with **Not now** to decline. An assistant missing its model says so in its Space bar, with **Set up**.
- An image assistant's suggested questions ask you to attach the image first.
- **Space settings** now include **How it answers** and the image and summary presets. Saving settings no longer turns an image or summary assistant into an everyday assistant.
- In **Create my AI assistant**, you can drop files on the plan, **Remove all** clears them, code files are accepted, and Enter submits the description.
- Deleting an assistant's Space also removes its scheduled report.

## [0.44.0](https://github.com/bryanbans/Vulcaris/releases/tag/v0.44.0)

- **Correct this answer** under a chat reply turns a wrong fact into a local check. Write what to check, the correct answer, how to compare it and the passage that proves it, then approve it. Saving a check does not retrain or change a model. The correct answer is never sent to the model.
- Run a saved check on the model that made the mistake and on another installed model. Each result explains a mismatch, for example a different value, a missing field or text that differs only in capitals under an exact comparison. Comparisons can ignore capitals and end punctuation, match exactly, compare numbers regardless of currency signs and thousands separators, or look for words in the answer.
- A check refuses to save if its comparison would accept the wrong answer you recorded. Editing a check adds a version, and results from an earlier version are marked outdated.
- A check made in a Space belongs to that Space, needs review when one of its files changes or is removed, and is deleted with the Space. Check results stay with the check, apart from benchmark history and result sharing. Private conversations cannot save checks.
- **Check first** in the performance profile menu runs the same tasks on your current profile and the one you picked, with the loaded model, then loads your current setup again. The print-shop sample always runs, plus up to four of your saved checks. The result shows the cache, load time, first word, generation rate, peak GPU memory and each task on both setups. A task that stops passing, or generation, first word or loading slower than the engine update limits, recommends keeping the current setup. A reply that runs to the token limit counts as a failure. A run that could not happen, or a profile that falls back to the FP16 cache, is reported as not enough evidence. Nothing changes until you switch.
- Switching from a check first keeps your current setup, and refuses if it cannot. **Restore** in the same menu brings it back, even after a restart, and runs the same tasks again to confirm they pass as before. It also confirms your saved chats, Spaces and Space files are still there. Restoring changes one setting. It does not roll back the engine or the app.
- Answers reopened from a saved chat show **Copy**, **Pin to Brief**, **Correct this answer** and, in a Space, **Suggest as decision** and **Prepare staff copy**, as new answers do.
- Studio reads the body of a request it refuses before replying. On Windows, an app or script calling Studio could otherwise lose the refusal to a reset connection.

## [0.43.0](https://github.com/bryanbans/Vulcaris/releases/tag/v0.43.0)

- Setup explains its suggested model in one sentence, names the limit that matters most on this PC, such as graphics memory, storage or CPU-only, and offers a lighter or larger alternative with its memory and download trade-off. Readings Vulcaris could not take are marked unknown. Power shows the placement, context, cache precision, reserve, engine and evidence behind the suggestion.
- The final setup review separates **Estimated fit**, **Answered locally** and **Passed these checks**. A code reply is not presented as a run test and a text reply is not presented as an image test. A reply counts only for the model and settings that produced it.
- With Offline Lock on and no model installed for the chosen task, setup says what is missing and how to continue.
- **Run a benchmark** shows a report card for each run: checks passed out of attempted, missed checks, answer time with model loading listed separately, peak GPU memory or *not measured*, settings, a next step and an **Expected and received** table with the full answer. Unfinished runs are not counted as wrong answers, results from an earlier case version are marked outdated, and the latest result reappears after a restart.
- With two models run on the same case, **Run a benchmark** explains which to keep. A model that misses a check never wins on speed, ties and unmeasured memory stay visible, and unfinished, outdated or imported runs are not compared. **Compare with** now defaults to one model.
- Case runs allow 4,096 reply tokens instead of 384 and record when a reply is cut off. Reasoning models such as Qwen 3 previously ran out of room while thinking and were scored as wrong answers.
- **Decisions** in a Space's Working Brief records the rule you settled on in your own words, links the exact passages it relies on or overrides, and keeps a history of each change. Approved decisions are given to the model in that Space only. If a linked file is changed or removed, the decision needs review and is not used until you approve it again. **Suggest as decision** saves a model answer as a suggestion, kept apart from your decisions.
- **Prepare staff copy** turns an answer in a Space into a checklist you review before staff see it. The owner view links each line to the decision behind it. The staff preview leaves out rationales, source passages, files you keep private and their amounts. A line that repeats a passage one of your decisions overrides must be fixed first. Copy, Save and Print unlock only after you approve, and a later edit or decision change requires another review.
- Approved decisions are now given to the model as your instructions rather than as a document page.
- A **Print shop — Daily SOP** sample Space loads the five print-shop files and keeps the ledger out of staff copies.
- A built-in **Print shop / Release decisions** case checks four answers from the five print-shop files with any installed text model. Setup's final step offers **Save and check a task**.

## [0.42.1](https://github.com/bryanbans/Vulcaris/releases/tag/v0.42.1)

- Studio checks the local address and browser origin before serving private data or accepting workspace changes.
- Setup shows engine and model transfer progress, lists download sizes and requires a published SHA-256 for every engine archive.
- Chat displays simple Markdown tables. Copy and export retain the original text.
- Feedback identifies the operating system and installed engine more accurately. Review reports before posting them publicly.
- The Windows updater uses a stable repository ID and explains connection, missing installer and signature failures.
- Studio carries forward saved browser preferences. Existing models and profiles stay in place.

## [0.42.0](https://github.com/bryanbans/Vulcaris/releases/tag/v0.42.0)

The first Vulcaris release introduced the new desktop identity and reviewable first-run reports. [Moving from BenchLM requires one manual installation](docs/guide/start.md#upgrade-or-uninstall).

## Earlier releases

| Version | What changed |
| --- | --- |
| [0.41.0](https://github.com/bryanbans/Vulcaris/releases/tag/v0.41.0) | A failed first launch after an automatic update can offer the previous desktop version. |
| [0.40.0](https://github.com/bryanbans/Vulcaris/releases/tag/v0.40.0) | Check engine performance before switching builds and roll back the engine separately. |
| [0.39.0](https://github.com/bryanbans/Vulcaris/releases/tag/v0.39.0) | Recover supported tool calls returned as text, including streamed replies. |
| [0.38.0](https://github.com/bryanbans/Vulcaris/releases/tag/v0.38.0) | Repeat twelve tool-calling tasks from the CLI or Compare profiles. |

The installed Windows updater accepts stable releases only. A local candidate or GitHub prerelease requires manual testing. A version in source does not imply that an installer has been published.
