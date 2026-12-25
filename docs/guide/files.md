[Vulcaris](../../README.md) / [User guide](../README.md) / **Files**

# Chat with files and check sources

[Start](start.md) · **Files** · [Models](models.md) · [Projects](code.md) · [Tools](tools.md) · [Privacy](privacy.md) · [Help](help.md)

For a single question, use **+** beside the message box. For files you expect to revisit, create a **Private Space**. A Space keeps sources locally across conversations. [Private Session](privacy.md) is a separate history setting.

## Turn receipts into a table

Choose **Scan to table** in the sidebar. Pick **Receipts** or **Invoices**, then drop images or a folder, or choose **Try 12 sample receipts**. It needs a model that reads images, such as Qwen 2.5 VL or Gemma 3 Vision. Without one, **Set up a model for images** opens the setup wizard on Images. A model that is running for chat is replaced while the table is read.

Each image is read twice: once as a whole and once in overlapping strips. Every value must also appear in a strip, so a value the model made up is not found again. Select a row to see its image. Pointing at a value highlights the strip it was found in. Vulcaris adds up line items, subtotal and tax itself.

A row goes under **Needs review** when the totals do not add up, a value was not found again, the vendor or total is missing, there is nothing to add up, or the date is unclear. The reason is shown, for example *Subtotal plus tax is $60.41, but the total says $60.12*. Correct the value and the checks run again, or choose **Mark as reviewed** to keep it as printed. A date such as 03/11/26 can mean two days. Vulcaris uses the document's currency or another date on it to decide. If neither settles it, choose **Month first** or **Day first**, for that document or for all like it. **Checked** means the readings agree and the sums work. It is not a guarantee, so look over anything important.

**Export CSV** writes one row per document with your edits noted. In Power, **Line items CSV** writes one row per purchased line. Tables are saved, so you can choose **Stop** and continue later from **Your tables**. Sample receipt 07 prints a wrong total on purpose.

Clear photos taken straight on work best. A tilted photo is turned level for you. Invoices with more than about 20 lines on one page often need corrections. In our tests Qwen 2.5 VL 7B read long invoices better than Gemma 3 12B Vision. PDF and HEIC files are not read here. Use a screenshot of the PDF page, or save the photo as JPEG.

## Check a citation

Select the filename and page after an answer. Studio opens the cited passage so you can check the wording and figures. For a PDF, choose **View original PDF page** to see the layout.

Studio gives each supplied document page a short identifier for that request. It expands a recognized identifier into the original filename and page before saving the answer. This helps models cite files with spaces and multiple dots. A link identifies a page. It does not establish that the page supports the claim.

If you see **unverified reference**, check the filename and page yourself. Give different files distinct names. Studio does not guess at spelling corrections or silently repair old conversations. Use Strict mode when you need exact passages.

## Living knowledge base

### Basic walkthrough

1. Make a local test folder called *Field operations*. Save a file called `PTO.txt` containing “Employees are entitled to twenty days of paid annual leave.” Add another document in a subfolder.
2. In Studio, choose **+ New** beside **Private Spaces**, name your Space and select **Create Space**. Choose **Link folder**. Use **Browse…** in the desktop app or paste the full local path in a browser. Review what will be stored and choose **Link folder and sync**.
3. Open **Knowledge** in the Space header. Search for **annual leave**. Select a result to read its passage. Search works without loading a chat model.
4. For meaning-based matches, install the local engine in Studio. Choose **Download · 84 MB** and confirm the model download. Once available, choose **Enable**. Wait for the embedded count to catch up, then search for **How much vacation can I take?** Look for a **Semantic** match even though “vacation” never appears in the file.
5. Close the panel, start an installed chat model and ask the same question. Open a citation such as `[Source: Folder/PTO.txt, p. 1]`. **Folder passages supplied** shows what Vulcaris sent even when the model omitted a citation. A matching reference identifies a passage. Check whether it supports the answer.

![Knowledge panel showing local sync, semantic search and a policy match](../images/knowledge.png)

### Power walkthrough

Change “twenty” to “twenty-five” and save. The app checks about every 30 seconds while running. **Sync now** requests an earlier check. Open **Recent changes** to see examples from the most recent nonempty update in this session. Start a fresh chat to avoid old answers in conversation history. Rename the file, then remove it from the folder. After sync, search should reflect both changes. A citation to the previous version will no longer open.

- **Scope.** Link one folder per Space, including nested directories. Create separate Spaces for unrelated clients. Attached files use their existing index. Folder search does not consume the 48 attachment slots. Up to eight folder passages can be supplied per question, subject to the context budget.
- **Controls.** Pause blocks folder search and updates until **Resume**. **Turn off** removes the Space’s vectors and keeps keyword search. **Disconnect** removes the folder index. Original files, previously saved chats, and the shared model stay on disk. Private Session suspends folder indexing and search. Offline Lock allows local search with an already installed model.
- **Formats.** Use text PDFs, DOCX, XLSX, EML, UTF-8 TXT, Markdown (.md), CSV, TSV and logs. Limits include 20 MiB per file, 400,000 extracted characters and 300 pages per PDF. Text and Office files use logical sections. For image-only pages [attach a scan separately](#read-a-scanned-pdf).
- **Missing results.** Check sync progress, file warnings and folder access. Hidden entries, links, some cloud placeholders, names with square brackets and unsupported files are skipped. Keep files available locally. If semantic search is unavailable, check the engine and try an exact term. Similarity can return unrelated passages. Verify names, dates and numbers.

## Find a budget overrun

You can try this with fictional files before opening your own records.

1. In **Chat → Sample files**, choose **Find where a construction business is losing time**. You can also [inspect the sample files on GitHub](../../examples/construction-ops/).
2. Wait for the workbook to appear, then ask the question below.
3. Open the citation in the response. Find **Standby and Rush Breakdown** and compare the crew standby row with the answer.

> How much did crew standby exceed the Q3 budget? Show the subtraction and cite the cost summary on page 2 of the workbook.

![The workbook opens beside the answer so you can check the amounts and pin the finding.](../images/standby-demo.gif)

**Check your result.** $34,720 actual minus $3,000 budget gives **$31,720**. If you see $42,060, that includes rush costs too. If the answer is right but the citation opens the wrong sheet, ask for the sheet name and exact row before saving the result.

## Reuse sources across chats

1. Choose **+ New** beside **Private Spaces**. Give the Space a specific name such as *Quarterly cost reviews*.
2. Select **Spot gaps & build checklist** for an operations review. In **Assistant instructions**, try *“Include the filename and reporting period for each figure. Flag missing figures.”*
3. Choose **Create Space → + Add files**. Give different revisions distinct filenames so their citations are easy to tell apart.
4. Ask a question with a date or project name. Highlight a verified finding in the reply and choose **Pin to Brief**. Open **Brief** in the header to review what you saved.

### Record a decision

When two files disagree, settle the rule once and let the Space remember it.

1. Open **Brief** and choose **Record a decision**. Write the rule in your own words, such as *A rush order still requires a cleared deposit before setup*.
2. For each passage, pick the file and page, choose **Show page**, select the exact words and choose **Use selected text**. Mark the passage you followed **Relied on** and the one you set aside **Overridden by this rule**.
3. Choose **Save and approve**. Later chats in this Space receive the approved rule, and the chat notice says which decisions were used.

If you change or remove a linked file, the decision shows **Needs review** and is not used until you look at it again. **Revise**, **Retire** and re-approval keep the earlier wording in **History**. **Suggest as decision** below an answer in a Space with files saves the model's text as a suggestion. Rewrite it and link passages before it counts. Decisions belong to one Space and are deleted with it. To try this, open the **Print shop — Daily SOP** sample.

### Hand a checklist to staff

1. In the Brief, choose **Draft a staff checklist**, check the request and send it. Under the answer, choose **Prepare staff copy**.
2. Under **Keep out of the staff copy**, tick files staff must not see, such as a ledger. Their values and amounts are withheld, and so is any currency amount.
3. In **Owner view**, untick lines staff should not get, edit wording and link each instruction to the decision behind it. A line that repeats a passage one of your decisions overrides is flagged and must be changed or left out.
4. Read the **Staff preview**. It is exactly what staff receive. Tick **I read every line** and choose **Approve for staff**. Copy, Save .md and Print unlock.

Editing a line, changing a linked decision or changing a linked file sends the copy back for review. The staff copy never includes your rationale, history or the passages behind a decision.

For study notes, choose **Personal tutor** and ask for one question at a time. After each answer, ask the tutor to cite the passage it used.

## Read a scanned PDF

Attach the PDF in **Chat** with **Automatic** selected. A page made of pixels needs optical character recognition (OCR). Vulcaris can use an installed vision model with its matching projector to read it. A PDF with selectable text usually skips that step.

Check the attachment’s OCR page count before asking about the contents. Studio handles up to **eight scanned pages per import**. Split longer scans into clearly named files. Check digits and names against the original page, especially on faint scans.

[Missing projector or unreadable scan](help.md#files-and-citations) · [Technical OCR instructions](../GUIDE.md#read-a-scanned-pdf-locally)

---

[← Start](start.md) · [All topics](../README.md) · [Next → Choose a model and measure performance](models.md)
