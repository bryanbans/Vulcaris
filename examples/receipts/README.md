# Sample receipts

Vulcaris ships twelve made-up receipts in `vulcaris/fixtures/receipts-v1/` for **Scan to table → Try 12 sample receipts**.
`answers.json` holds what each receipt prints. Receipt 07 prints a total that does not match its subtotal plus tax, so a
correct reading puts it up for review. Receipt 10 is faint and slightly tilted.

The images are drawn on Windows by `render.ps1` with System.Drawing and fonts that come with Windows:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File examples\receipts\render.ps1 -Answers vulcaris\fixtures\receipts-v1\answers.json -OutDir vulcaris\fixtures\receipts-v1
```

Every business, address and amount is invented.
