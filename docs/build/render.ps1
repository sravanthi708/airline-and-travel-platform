# Rebuild the blueprint: diagrams -> .docx -> Word updates the contents and exports a PDF.
#   powershell -File docs\build\render.ps1 -Python <python with python-docx, matplotlib> [-PdfOut <path>]
param(
    [Parameter(Mandatory = $true)][string]$Python,
    [string]$PdfOut = ""
)
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$docx = Join-Path (Split-Path -Parent $here) "SkyLink-Kong-POC-Blueprint.docx"
if (Test-Path $docx) {
    try { [IO.File]::Open($docx, 'Open', 'ReadWrite', 'None').Close() }
    catch { throw "The blueprint is open in Word. Close it and run this again." }
}
& $Python (Join-Path $here "diagrams.py")
if ($LASTEXITCODE -ne 0) { throw "diagrams.py failed" }
& $Python (Join-Path $here "blueprint.py")
if ($LASTEXITCODE -ne 0) { throw "blueprint.py failed" }
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $d = $word.Documents.Open($docx)
    foreach ($t in $d.TablesOfContents) { $t.Update() }
    $d.Save()
    if ($PdfOut) { $d.ExportAsFixedFormat($PdfOut, 17) }
    "pages: " + $d.ComputeStatistics(2)
    $d.Close()
} finally {
    $word.Quit()
}
