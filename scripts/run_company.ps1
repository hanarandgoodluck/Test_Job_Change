# 反复调 /api/collect/company，直到没有待补公司或任务失败
$ErrorActionPreference = 'Stop'
$base = 'http://127.0.0.1:7788'
$log = 'F:\test\Test_Job_Change\data\logs\company-run.log'

function Write-Log($msg) {
  $line = "$(Get-Date -Format 'HH:mm:ss') $msg"
  $line | Tee-Object -FilePath $log -Append
}

while ($true) {
  $pending = (Invoke-RestMethod "$base/api/collect/company/pending").data
  Write-Log "pending=$($pending.pending) done=$($pending.done)/$($pending.total)"
  if ($pending.pending -le 0) { Write-Log 'all done'; break }

  $body = '{"platform":"boss","limit":30}'
  $r = Invoke-RestMethod -Uri "$base/api/collect/company" -Method Post -ContentType 'application/json' -Body $body
  $id = $r.data.task_id
  Write-Log "task $id started"

  while ($true) {
    Start-Sleep -Seconds 10
    $t = (Invoke-RestMethod "$base/api/collect/tasks/$id").data
    if ($t.status -in @('success', 'failed')) {
      Write-Log "task $id $($t.status): $($t.message)"
      break
    }
  }
  if ($t.status -eq 'failed') { Write-Log 'stopping on failure'; break }
}