# Make DC01 pull from DC02 now, then report whether the probe account arrived and the inbound status.
$Probe = '__PROBE__'
$ErrorActionPreference = 'Stop'
repadmin /kcc dc01 | Out-Null
repadmin /replicate dc01 dc02 'DC=pme,DC=lan' | Out-Null
Start-Sleep -Seconds 5
$found = [bool](Get-ADUser -Filter "SamAccountName -eq '$Probe'" -Server dc01.pme.lan)
Write-Output "PROBE=$found"
$failures = @(repadmin /showrepl dc01 /csv | ConvertFrom-Csv |
    Where-Object { $_.'Source DSA' -eq 'DC02' -and [int]$_.'Number of Failures' -gt 0 }).Count
Write-Output "DC01_FAILURES_FROM_DC02=$failures"
