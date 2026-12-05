# تشغيل أداة المطابقة البنكية (PowerShell)
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

function Find-Python {
    $venv = ".\.venv\Scripts\python.exe"
    if (Test-Path $venv) { return $venv }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    foreach ($v in @("312", "311", "313", "310")) {
        $candidate = Join-Path $env:LOCALAPPDATA "Programs\Python\Python$v\python.exe"
        if (Test-Path $candidate) { return $candidate }
    }
    return $null
}

$python = Find-Python
if (-not $python) {
    Write-Host "[!] لم يتم العثور على Python. نزّله من https://www.python.org/downloads/" -ForegroundColor Red
    exit 1
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "[1/3] إنشاء بيئة افتراضية..." -ForegroundColor Cyan
    & $python -m venv .venv
    $python = ".\.venv\Scripts\python.exe"
}

Write-Host "[2/3] التحقق من المكتبات..." -ForegroundColor Cyan
& $python -m pip install --disable-pip-version-check -r requirements.txt

if (-not (Test-Path "statement.xlsx")) {
    Write-Host "[3/3] توليد بيانات الاختبار..." -ForegroundColor Cyan
    & $python make_test_data.py
}

Write-Host "تشغيل الواجهة على http://localhost:8501  (Ctrl+C للإيقاف)" -ForegroundColor Green
& $python -m streamlit run app.py
