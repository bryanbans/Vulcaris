param([string]$Answers, [string]$OutDir)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$data = Get-Content -Raw -Encoding UTF8 $Answers | ConvertFrom-Json
$formats = @('MM/dd/yyyy', 'dd MMM yyyy', 'yyyy-MM-dd', 'dd.MM.yyyy', 'MMM d, yyyy', 'MM/dd/yy')
$fonts = @('Consolas', 'Courier New', 'Lucida Console', 'Segoe UI', 'Arial')
$i = 0
foreach ($r in $data) {
  $font = $fonts[$i % $fonts.Count]
  $fmt = if ($r.currency -eq [string][char]0x20AC) { 'dd.MM.yyyy' } elseif ($r.currency -eq [string][char]0x00A3) { 'dd MMM yyyy' } else { $formats[$i % $formats.Count] }
  $date = [datetime]::ParseExact($r.date, 'yyyy-MM-dd', $null).ToString($fmt, [Globalization.CultureInfo]::InvariantCulture)
  $lines = @()
  $lines += ,@('C', $r.vendor.ToUpper(), 15, $true)
  $lines += ,@('C', ('{0} Main St  -  Tel 555-01{1:00}' -f (100 + 7 * $i), $i), 10, $false)
  $lines += ,@('L', '', 6, $false)
  $lines += ,@('LR', ('Date: ' + $date), ('Receipt #' + (40210 + 37 * $i)), 11)
  $lines += ,@('L', ('-' * 40), 10, $false)
  foreach ($it in $r.items) { $lines += ,@('LR', $it.description, ($r.currency + ('{0:N2}' -f [double]$it.amount)), 11) }
  $lines += ,@('L', ('-' * 40), 10, $false)
  $lines += ,@('LR', 'Subtotal', ($r.currency + ('{0:N2}' -f [double]$r.subtotal)), 11)
  if ([double]$r.tax -gt 0) { $lines += ,@('LR', 'Tax', ($r.currency + ('{0:N2}' -f [double]$r.tax)), 11) }
  $lines += ,@('LRB', 'TOTAL', ($r.currency + ('{0:N2}' -f [double]$r.total)), 13)
  $lines += ,@('L', '', 6, $false)
  $lines += ,@('C', 'Thank you for your visit!', 10, $false)
  $w = 460; $h = 70 + 30 * $lines.Count
  $bmp = New-Object System.Drawing.Bitmap $w, $h
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.TextRenderingHint = 'AntiAliasGridFit'
  $g.Clear([System.Drawing.Color]::FromArgb(252, 250, 244))
  $ink = if ($r.faint) { [System.Drawing.Color]::FromArgb(150, 150, 150) } else { [System.Drawing.Color]::FromArgb(25, 25, 25) }
  $brush = New-Object System.Drawing.SolidBrush $ink
  if ($r.faint) { $g.TranslateTransform(12, -6); $g.RotateTransform(1.6) }
  $y = 30
  foreach ($ln in $lines) {
    $kind = $ln[0]
    if ($kind -eq 'C') {
      $style = if ($ln[3]) { 'Bold' } else { 'Regular' }
      $f = New-Object System.Drawing.Font $font, $ln[2], ([System.Drawing.FontStyle]$style)
      $sz = $g.MeasureString($ln[1], $f); $g.DrawString($ln[1], $f, $brush, ($w - $sz.Width) / 2, $y)
    } elseif ($kind -eq 'L') {
      $f = New-Object System.Drawing.Font $font, $ln[2]
      $g.DrawString($ln[1], $f, $brush, 30, $y)
    } else {
      $style = if ($kind -eq 'LRB') { 'Bold' } else { 'Regular' }
      $f = New-Object System.Drawing.Font $font, $ln[3], ([System.Drawing.FontStyle]$style)
      $g.DrawString($ln[1], $f, $brush, 30, $y)
      $sz = $g.MeasureString($ln[2], $f); $g.DrawString($ln[2], $f, $brush, $w - 30 - $sz.Width, $y)
    }
    $y += 30
  }
  $g.Dispose()
  $bmp.Save((Join-Path $OutDir $r.file), [System.Drawing.Imaging.ImageFormat]::Png)
  $bmp.Dispose()
  $i++
}
"rendered $i"
