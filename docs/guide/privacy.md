[Vulcaris](../../README.md) / [User guide](../README.md) / **Privacy**

# Control privacy and saved data

[Start](start.md) · [Files](files.md) · [Models](models.md) · [Projects](code.md) · [Tools](tools.md) · **Privacy** · [Help](help.md)

Open the privacy indicator in the Studio header. Its label changes with the current state. In **Privacy & network**, choose the control that matches what you need.

| Goal | What to use | What to remember |
| --- | --- | --- |
| Keep inference on this computer | An installed local model | A separate client or agent can still use its own network connection. |
| Block remote connections from Vulcaris | **Offline Lock** | It blocks new external Projects runs. Other processes can still connect. |
| Keep new chat messages out of disk history | **Private Session** | Existing files and earlier saved history remain. Projects is unavailable. |
| Keep a collection for future questions | **Private Spaces** | Sources persist locally. A Space is different from a temporary session. |

## Private memory

### Basic walkthrough

1. Open an ordinary chat outside a Private Space. Select **Memory** above the message box. Check that the heading says **Personal**.
2. Choose **+ New note** and type “Use UTC for observation times. Show elevations in degrees.” Choose **7 days** and **Save for review**. This writes a local draft. **Reject** removes it.
3. Choose **Approve**. The note is now available for future chats. Select **Use once** and **Done**. Check the selected count before sending. Reopen **Memory** and choose **Deselect all** to change your mind.
4. Ask an installed model “What should I record during a meteor watch?” Expand **Memory** on your message to inspect the exact notes selected for that request. The model may ignore them. The selection clears after sending. Earlier answers can still influence the conversation.

![Review and select memories in Studio](../images/memory-review.png)

### Power walkthrough

| Where you open Memory | Available notes | Try this |
| --- | --- | --- |
| Chat outside a Space | Personal | Set a preferred answer format. |
| Chat inside a Private Space | Workspace for that Space only | Specify that the observation log uses UTC. Start another chat in the same Space to reuse it. |
| Projects with a folder open | That project only | Record “Store raw frames separately from calibrated images.” Choose one local agent and select the note for your next task. |

Open another Space or project to check that the list changes. Scratch threads have no project memory. Worktrees have separate lists. Projects checks the selected notes again when a queued task starts. If they changed, select them again and resubmit. External and multi-agent tasks cannot attach memories. A reply can quote a note, so review thread history before sharing it with an external agent. Terminal, API inference and second opinions do not automatically retrieve notes.

### Retention and troubleshooting

- **Edit** replaces the note, starts the chosen lifetime again and requires fresh approval. Choose 1, 7, 30 or 90 days, or **Until deleted**. The default is 30 days. Each scope holds 100 notes of up to 400 characters. Select up to four per request.
- **Delete** removes an approved note. Removing a Space or forgetting a project also removes its notes. Expired notes are excluded on access and cleaned up during successful memory operations. No background service runs. The database is plain SQLite in `~/.vulcaris/memory.sqlite3` or your configured Vulcaris home. Protect your account and backups. Avoid storing secrets.
- History records selection IDs. The receipt looks up the original notes when expanded. An edited, deleted or expired selection becomes unavailable. Existing answers, exports and backups can still contain details. Delete affected chats or threads separately.
- **Private Session** starts a fresh chat when switched on or off. Finish active work first. Memory is unavailable and new chat history is temporary. Explicit file saves, exports and Space changes are separate actions. Earlier saved chats remain on disk.
- **Nothing selected?** Approval alone never attaches a note. Check your scope, choose **Use once** and use an installed local model. If memory is unavailable, open Studio on the computer running Vulcaris and check the privacy indicator.

## Scheduled reports

[Workflows](workflows.md) reads only the selected Space’s attached text and optionally its linked folder index. Private Session suspends scheduled work and cancels active workflow generation. Reports, source references, comparison metadata and schedules are unencrypted in `workflows.sqlite3`. Clear workflow history separately when removing project records. Automated runs produce local drafts only.

## Saved checks

[Profile checks](models.md#check-a-profile-before-switching) save each run's answer and timings under `setup-checks`, and the setup to restore in `previous-setup.json`, inside Vulcaris home. They stay out of benchmark history and shared results. Private Session cannot run them.

[Checks from corrections](models.md#turn-a-correction-into-a-check) keep the question, the correct and wrong answers, a copy of the selected files and each run's full answer in unencrypted JSON under `corrections` inside Vulcaris home. They are saved only when you approve one. Private Session cannot save or run them. Deleting a check or its Space removes it and its results.

[Scan to table](files.md#turn-receipts-into-a-table) keeps each table and a copy of its images under `tables` inside Vulcaris home, unencrypted. Deleting a table removes them. Exported CSV files are yours to manage. Private Session saves no table.

[Model arena](models.md#compare-two-models-blind) votes keep the first 300 characters of each prompt, the two models, your choice and the measured times in `arena/arena.json` inside Vulcaris home, unencrypted. Delete votes under **Recent votes** in Power. Private Session saves no votes.

## Linked folders

**Link folder and sync** authorizes recursive reading of supported files. Choose a folder you trust. Vulcaris stores the path, extracted text, search terms and optional embeddings in unencrypted SQLite under `spaces/knowledge` inside Vulcaris home. The embedding model is a separate, shared download from Hugging Face. Documents and queries are processed locally. The search worker uses a separate loopback engine and releases it after idle time.

[Pause or disconnect a folder](files.md#living-knowledge-base) to control access. Deleting a Space removes its index. Existing answers, relative paths in saved citations, exports and backups may still contain details. Review them separately.

## Try an offline session

1. While connected, install the engine and a model. For scans, also install the matching vision projector. Verify a local reply.
2. Finish outstanding external work. Turn on **Offline Lock**. Confirm the header shows **Locked**.
3. Disconnect from the network if you want to verify operation without connectivity. Start a new chat and ask about a local sample file.

![Studio answers with local files while the computer is disconnected.](../images/airplane-mode-demo.gif)

## Work without saving a new chat

Finish or cancel queued Projects work first. Enable **Private Session** before entering the prompt and look for the private indicator. Use a new chat. Turn the setting off when you want to save chat history again.

## Review before sharing

Use **Export redacted .md** for a draft with common sensitive patterns masked. Open it yourself and check names, identifying details, file paths and quoted text. Any file you export is a separate copy.

The diagnostics bundle (`vulcaris diagnostics`) shows `<vulcaris-home>` for the Vulcaris folder and `~` for your home folder, keeps only the file name of any other path and masks your account and computer names. It still lists model file names, hardware and settings, so read it before you share it.

Projects keeps prompts, replies and folder paths in a local, unencrypted database. An older backup may retain deleted threads. [Check storage and backups](../PROJECTS.md#storage-and-upgrades) before sharing a device or moving your data.

---

[← Tools](tools.md) · [All topics](../README.md) · [Next → Troubleshooting and common questions](help.md)
