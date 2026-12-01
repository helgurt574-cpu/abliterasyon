# Abliterasyon Lab: Windows kurulumu (Kur.bat bunu çağırır).
# Python 3.10+ bulur; yoksa Python 3.12'yi kullanıcı için kurar (winget ya da python.org), sonra kurulum\kur.py'yi
# çalıştırır. Her şey program klasörünün içine kurulur; yalnız masaüstü ve Başlat menüsüne kısayol eklenir.
param([Parameter(ValueFromRemainingArguments = $true)] [string[]] $Kalan)
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Kok = Split-Path -Parent $PSScriptRoot
Set-Location $Kok
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'

function Python-Uygun($yol) {
    if (-not $yol -or -not (Test-Path $yol) -or $yol -like '*\WindowsApps\*') { return $false }
    & $yol -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>$null | Out-Null
    return ($LASTEXITCODE -eq 0)
}

function Python-Bul {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in '3.12', '3.13', '3.11', '3.10') {
            $p = & py "-$v" -c "import sys; print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $p -and (Python-Uygun $p.Trim())) { return $p.Trim() }
        }
    }
    foreach ($v in '312', '313', '311', '310') {
        foreach ($k in @("$env:LOCALAPPDATA\Programs\Python\Python$v\python.exe", "$env:ProgramFiles\Python$v\python.exe")) {
            if (Python-Uygun $k) { return $k }
        }
    }
    $c = Get-Command python -ErrorAction SilentlyContinue
    if ($c -and (Python-Uygun $c.Source)) { return $c.Source }
    return $null
}

Write-Host "Abliterasyon Lab kurulumu: $Kok"
$py = Python-Bul
if (-not $py) {
    Write-Host "Python bulunamadı; Python 3.12 bu kullanıcı için kuruluyor (birkaç dakika)…"
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
        $py = Python-Bul
    }
    if (-not $py) {
        $url = 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe'
        $kur = Join-Path $env:TEMP 'python-3.12.10-amd64.exe'
        Write-Host "python.org'dan indiriliyor: $url"
        try { Invoke-WebRequest $url -OutFile $kur -UseBasicParsing } catch { Write-Host "!! İndirilemedi: $_"; exit 1 }
        Start-Process $kur -ArgumentList '/quiet', 'InstallAllUsers=0', 'Include_launcher=1', 'Include_tcltk=1',
            'PrependPath=0', 'Include_test=0', 'Shortcuts=0' -Wait
        $py = Python-Bul
    }
    if (-not $py) {
        Write-Host "!! Python kurulamadı. https://www.python.org/downloads/ adresinden Python 3.12 kurup Kur.bat'ı yeniden çalıştırın."
        exit 1
    }
}
Write-Host "Python: $py"
& $py -c "import tkinter" 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "⚠ Bu Python'da Tkinter yok; arayüz açılmaz. Python'u python.org kurulumuyla, 'tcl/tk and IDLE' seçili kurun."
}
& $py -u (Join-Path $Kok 'kurulum\kur.py') @Kalan
exit $LASTEXITCODE
