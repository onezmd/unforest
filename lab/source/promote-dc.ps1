[CmdletBinding()]
param([Parameter(Mandatory)][securestring]$DsrmPassword)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$computer = Get-CimInstance Win32_ComputerSystem
if ($computer.Name -ne 'DC01') { throw 'Expected DC01.' }
if ($computer.DomainRole -ge 4 -and $computer.Domain -eq 'pme.lan') {
    Write-Output 'DC01 is already a domain controller for pme.lan.'
    return
}
if ($computer.PartOfDomain) { throw "DC01 already belongs to $($computer.Domain)." }
if ($DsrmPassword.Length -lt 12) { throw 'Use a complex DSRM password of at least 12 characters.' }

$feature = Install-WindowsFeature AD-Domain-Services, GPMC -IncludeManagementTools
if (-not $feature.Success) { throw 'Failed to install AD Domain Services or Group Policy tools.' }
Import-Module ADDSDeployment
Install-ADDSForest -DomainName 'pme.lan' -DomainNetbiosName 'PME' -InstallDns `
    -ForestMode Win2012R2 -DomainMode Win2012R2 -SafeModeAdministratorPassword $DsrmPassword `
    -NoRebootOnCompletion -Force

# Leave time for WinRM to return the deployment result before the reboot.
shutdown.exe /r /t 15 /c 'Finish unforest domain controller promotion'
if ($LASTEXITCODE -ne 0) { throw 'Promotion completed but scheduling the reboot failed.' }
