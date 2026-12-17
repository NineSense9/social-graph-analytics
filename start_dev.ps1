# 面向社交网络的图数据管理与分析系统 — 一键启动脚本 (Windows PowerShell)
$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Neo4jHome = "C:\Users\Administrator\.neo4j-server\neo4j-community-5.26.0"

Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host " 面向社交网络的图数据管理与分析系统 (一键启动)" -ForegroundColor Cyan
Write-Host "=====================================================" -ForegroundColor Cyan

# 1. 检查并启动 Neo4j (优先检查 7687 端口)
$boltAlive = (Test-NetConnection -ComputerName 127.0.0.1 -Port 7687 -WarningAction SilentlyContinue).TcpTestSucceeded
if ($boltAlive) {
    Write-Host "[1/3] Neo4j 图数据库已在线 (bolt://127.0.0.1:7687)" -ForegroundColor Green
} elseif (Test-Path "$Neo4jHome\bin\neo4j.bat") {
    Write-Host "[1/3] 正在启动本地 Neo4j 5.26 图数据库窗口..." -ForegroundColor Yellow
    Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$env:NEO4J_HOME='$Neo4jHome'; & '$Neo4jHome\bin\neo4j.bat' console"
    Start-Sleep -Seconds 8
} else {
    Write-Host "[1/3] 未检测到内置便携版 Neo4j，尝试通过 Docker Compose 启动..." -ForegroundColor Yellow
    Push-Location $RootDir
    docker compose up -d
    Pop-Location
    Start-Sleep -Seconds 8
}

# 2. 启动 FastAPI 后端服务
Write-Host "[2/3] 正在启动 FastAPI 后端服务 (http://127.0.0.1:8000)..." -ForegroundColor Yellow
$BackendDir = Join-Path $RootDir "backend"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$BackendDir'; uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"

# 3. 启动 Vue 3 前端开发服务器
Write-Host "[3/3] 正在启动 Vue 3 前端图谱工作台 (http://localhost:5173)..." -ForegroundColor Yellow
$FrontendDir = Join-Path $RootDir "frontend"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$FrontendDir'; npm run dev"

Write-Host ""
Write-Host "全部服务已拉起！" -ForegroundColor Green
Write-Host " - 前端交互工作台: http://localhost:5173"
Write-Host " - 后端接口文档:   http://127.0.0.1:8000/docs"
Write-Host " - Neo4j 控制台:   http://localhost:7474 (账号 neo4j / 密码 socialgraph123)"
