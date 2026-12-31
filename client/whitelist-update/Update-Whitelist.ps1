# 更新 RustDesk id-whitelist（只改这一行，保留本机 id 与密码）
# 由 更新白名单-Windows.bat 以管理员身份调用

$Ids  = '500841411,217154298,242858664,365879337,34219835,342370931,117678878,341157559,313484663,489824325,247555552,76141631,61741074,13570484,134222114,448199152,37465756,315784129'
$Line = "id-whitelist = '$Ids'"

$Paths = @(
  "$env:APPDATA\RustDesk\config\RustDesk2.toml",
  'C:\Windows\ServiceProfiles\LocalService\AppData\Roaming\RustDesk\config\RustDesk2.toml'
)

$updated = $false
foreach ($p in $Paths) {
  if (-not (Test-Path $p)) { continue }
  $txt = [System.IO.File]::ReadAllText($p)
  if ($txt -match '(?m)^\s*id-whitelist\s*=') {
    $txt = [regex]::Replace($txt, '(?m)^\s*id-whitelist\s*=.*$', [System.Text.RegularExpressions.MatchEvaluator]{ param($m) $Line })
  } elseif ($txt -match '(?m)^\[options\]\s*$') {
    $txt = [regex]::Replace($txt, '(?m)^(\[options\]\s*)$', "`$1`r`n$Line")
  } else {
    $txt = $txt.TrimEnd() + "`r`n`r`n[options]`r`n$Line`r`n"
  }
  [System.IO.File]::WriteAllText($p, $txt)
  Write-Host "已更新: $p"
  $updated = $true
}

if (-not $updated) {
  Write-Host '未找到 RustDesk 配置文件，请先安装并打开一次 RustDesk。'
  exit 1
}

Write-Host '正在重启 RustDesk 服务…'
sc.exe stop RustDesk | Out-Null
Start-Sleep -Seconds 2
sc.exe start RustDesk | Out-Null
Write-Host '完成：白名单已更新（本机 ID 不变）。'
