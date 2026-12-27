# Export the six local working copies in a separate Word instance, read-only.
param([Parameter(Mandatory=$true,Position=0)][string]$Directory)
$ErrorActionPreference = "Stop"
$folder = (Resolve-Path -LiteralPath $Directory).Path
$files = @("01","02","03","04","05","combined")
foreach ($file in $files) {
    if (!(Test-Path -LiteralPath (Join-Path $folder "$file.docx") -PathType Leaf)) {
        throw "Missing $file.docx"
    }
    if (Test-Path -LiteralPath (Join-Path $folder "$file.pdf")) {
        throw "$file.pdf already exists. Use a new export directory."
    }
}
$word = New-Object -ComObject Word.Application
try {
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $word.AutomationSecurity = 3
    foreach ($file in $files) {
        $path = Join-Path $folder "$file.docx"
        $doc = $word.Documents.Open($path, $false, $true, $false)
        try {
            $doc.Repaginate()
            $doc.ExportAsFixedFormat((Join-Path $folder "$file.pdf"), 17, $false, 0, 0, 1, 1, 0, $false)
            Write-Output "Exported $file.pdf"
        } finally {
            $doc.Close(0)
            [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($doc)
        }
    }
} finally {
    $word.Quit(0)
    [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($word)
}
