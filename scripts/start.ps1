$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Write-Step($text) { Write-Host "`n[$text]" -ForegroundColor Cyan }
function Write-Ok($text)   { Write-Host "  ok  $text" -ForegroundColor Green }
function Write-Warn($text) { Write-Host "  !!  $text" -ForegroundColor Yellow }

# ---------- 1. Python 虚拟环境 ----------
Write-Step '1/4 检查 Python 环境'
$venvPython = Join-Path $root '.venv\Scripts\python.exe'

if (-not (Test-Path $venvPython)) {
    $uv = Get-Command uv -ErrorAction SilentlyContinue
    if ($uv) {
        Write-Host '  用 uv 创建虚拟环境...'
        & uv venv .venv | Out-Null
    } else {
        Write-Host '  用 venv 创建虚拟环境...'
        & python -m venv .venv
    }
    if (-not (Test-Path $venvPython)) { throw '虚拟环境创建失败，请确认已安装 Python 3.11+ ' }
}
Write-Ok "Python: $(& $venvPython --version)"

# ---------- 2. 后端依赖 ----------
Write-Step '2/4 检查后端依赖'
$flaskReady = & $venvPython -c "import flask, sys; print(flask.__version__)" 2>$null
if (-not $flaskReady) {
    Write-Host '  安装 requirements.txt ...'
    $uv = Get-Command uv -ErrorAction SilentlyContinue
    if ($uv) { & uv pip install --python $venvPython -r requirements.txt }
    else { & $venvPython -m pip install --upgrade pip --quiet; & $venvPython -m pip install -r requirements.txt }
    $flaskReady = & $venvPython -c "import flask; print(flask.__version__)"
}
Write-Ok "Flask $flaskReady"

# ---------- 3. 前端构建产物 ----------
Write-Step '3/4 检查前端'
$distIndex = Join-Path $root 'front\dist\index.html'
if (-not (Test-Path $distIndex)) {
    $node = Get-Command node -ErrorAction SilentlyContinue
    $npm = Get-Command npm -ErrorAction SilentlyContinue
    if (-not $node -or -not $npm) {
        Write-Warn '未找到 Node.js，跳过前端构建。仅后端接口可用。'
        Write-Warn '安装 Node 20+ 后重新运行，或手动执行：cd front; npm install; npm run build'
    } else {
        Push-Location (Join-Path $root 'front')
        try {
            if (-not (Test-Path 'node_modules')) {
                Write-Host '  npm install（首次约 1~3 分钟）...'
                & npm install --no-fund --no-audit
            }
            Write-Host '  npm run build ...'
            & npm run build
        } finally {
            Pop-Location
        }
        if (-not (Test-Path $distIndex)) { throw '前端构建失败，请看上方 npm 输出' }
        Write-Ok '前端构建完成'
    }
} else {
    Write-Ok '已有前端产物，跳过构建'
}

# ---------- 4. 启动 ----------
Write-Step '4/4 启动本地服务'
$port = if ($env:ZEQI_PORT) { $env:ZEQI_PORT } else { '7788' }
$url = "http://127.0.0.1:$port"

$busy = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
if ($busy) {
    Write-Warn "$url 已在监听，直接打开浏览器"
    Start-Process $url
    return
}

Write-Host "  服务地址 $url"
Write-Host '  关闭本窗口即停止服务' -ForegroundColor DarkGray

Start-Process powershell -WindowStyle Hidden -ArgumentList @(
    '-NoProfile', '-Command', "Start-Sleep -Seconds 2; Start-Process '$url'"
) | Out-Null

& $venvPython run.py