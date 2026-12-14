[CmdletBinding()]
param([Parameter(Mandatory)][securestring]$UserPassword)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if ($UserPassword.Length -lt 12) { throw 'Use a complex user password of at least 12 characters.' }

Import-Module ActiveDirectory, GroupPolicy
$deadline = (Get-Date).AddMinutes(5)
do {
    try {
        $domain = Get-ADDomain -Identity 'pme.lan' -Server 'localhost'
        $ready = (Get-SmbShare -Name SYSVOL -ErrorAction SilentlyContinue) -and
                 (Get-SmbShare -Name NETLOGON -ErrorAction SilentlyContinue)
    } catch [Microsoft.ActiveDirectory.Management.ADServerDownException] {
        $ready = $false
    }
    if (-not $ready) { Start-Sleep -Seconds 5 }
} until ($ready -or (Get-Date) -ge $deadline)
if (-not $ready -or $env:COMPUTERNAME -ne 'DC01') { throw 'DC01 and its AD/SYSVOL shares must be ready.' }

$root = $domain.DistinguishedName
$server = 'dc01.pme.lan'
$departments = [ordered]@{ Direction = 'Direction'; Comptabilite = 'Compta'; Commercial = 'Commercial'; Technique = 'Technique' }
$ous = @{}
foreach ($name in @($departments.Keys) + @('Ordinateurs', 'Groupes')) {
    $dn = "OU=$name,$root"
    if (-not (Get-ADOrganizationalUnit -Filter "DistinguishedName -eq '$dn'")) {
        New-ADOrganizationalUnit -Name $name -Path $root
    }
    $ous[$name] = $dn
}

$groups = @{}
foreach ($name in @($departments.Keys) + 'Tous') {
    $group = Get-ADGroup -Filter "SamAccountName -eq '$name'"
    if (-not $group) {
        $group = New-ADGroup -Name $name -SamAccountName $name -GroupScope Global -GroupCategory Security `
            -Path $ous.Groupes -PassThru
    }
    $groups[$name] = $group
}

$roster = @'
Login,GivenName,Surname,Department
marie.dupont,Marie,Dupont,Direction
thomas.leclerc,Thomas,Leclerc,Direction
claire.martin,Claire,Martin,Direction
sophie.bernard,Sophie,Bernard,Comptabilite
lucie.rousseau,Lucie,Rousseau,Comptabilite
antoine.dubois,Antoine,Dubois,Comptabilite
nicolas.fontaine,Nicolas,Fontaine,Comptabilite
julien.morel,Julien,Morel,Commercial
lea.garnier,Léa,Garnier,Commercial
camille.petit,Camille,Petit,Commercial
mehdi.benali,Mehdi,Benali,Commercial
hugo.leroy,Hugo,Leroy,Technique
ines.mercier,Inès,Mercier,Technique
mathieu.lambert,Mathieu,Lambert,Technique
sarah.fournier,Sarah,Fournier,Technique
'@ | ConvertFrom-Csv

$userSummary = foreach ($person in $roster) {
    $login = $person.Login
    $ou = $ous[$person.Department]
    $upn = "$login@pme.lan"
    $user = Get-ADUser -Filter "SamAccountName -eq '$login'" -Properties MemberOf
    if (-not $user) {
        $name = "$($person.GivenName) $($person.Surname)"
        $user = New-ADUser -Name $name -DisplayName $name -GivenName $person.GivenName -Surname $person.Surname `
            -Department $person.Department -Company 'PME Dupont' -SamAccountName $login -UserPrincipalName $upn `
            -Path $ou -PassThru
        $user = Get-ADUser -Identity $user -Properties MemberOf
    }
    # Creating the disabled object first lets a rerun recover from a rejected initial password.
    if (-not $user.Enabled) {
        Set-ADAccountPassword -Identity $user -Reset -NewPassword $UserPassword
        Enable-ADAccount -Identity $user
    }
    foreach ($group in $groups[$person.Department], $groups.Tous) {
        if ($user.MemberOf -notcontains $group.DistinguishedName) { Add-ADGroupMember -Identity $group -Members $user }
    }
    Get-ADUser -Identity $user -Properties DisplayName, Department, Company, MemberOf |
        Select-Object SamAccountName, UserPrincipalName, DistinguishedName, DisplayName, Department, Company, Enabled, `
            @{Name='Groups'; Expression={ @($_.MemberOf | Sort-Object) }}
}

$shareGroups = [ordered]@{ Commun = 'Tous' }
foreach ($dept in $departments.Keys) { $shareGroups[$departments[$dept]] = $dept }
$shareSummary = foreach ($name in $shareGroups.Keys) {
    $path = "C:\Partages\$name"
    $sid = $groups[$shareGroups[$name]].SID.Value
    $existing = Get-SmbShare -Name $name -ErrorAction SilentlyContinue
    if ($existing -and $existing.Path -ne $path) { throw "Share $name already points to $($existing.Path)." }
    $null = New-Item -ItemType Directory -Path $path -Force
    $acl = [System.Security.AccessControl.DirectorySecurity]::new()
    $admins = [System.Security.Principal.SecurityIdentifier]::new('S-1-5-32-544')
    $acl.SetOwner($admins)
    $acl.SetAccessRuleProtection($true, $false)
    foreach ($entry in @(@{ Sid = 'S-1-5-18'; Rights = 'FullControl' },
                         @{ Sid = $admins.Value; Rights = 'FullControl' }, @{ Sid = $sid; Rights = 'Modify' })) {
        $identity = [System.Security.Principal.SecurityIdentifier]::new($entry.Sid)
        $ace = [System.Security.AccessControl.FileSystemAccessRule]::new(
            $identity, $entry.Rights, 'ContainerInherit, ObjectInherit', 'None', 'Allow')
        $acl.AddAccessRule($ace)
    }
    Set-Acl -LiteralPath $path -AclObject $acl
    $shareAcl = "O:BAG:BAD:(A;;FA;;;SY)(A;;FA;;;BA)(A;;0x1301bf;;;$sid)"
    if ($existing) {
        Set-SmbShare -Name $name -SecurityDescriptor $shareAcl -FolderEnumerationMode AccessBased -Force | Out-Null
    } else {
        New-SmbShare -Name $name -Path $path -SecurityDescriptor $shareAcl -FolderEnumerationMode AccessBased | Out-Null
    }
    $readme = Join-Path $path 'README.txt'
    if (-not (Test-Path -LiteralPath $readme)) { Set-Content -LiteralPath $readme -Value "PME Dupont - $name" -Encoding UTF8 }
    [ordered]@{
        Name = $name; Path = $path; Unc = "\\$server\$name"; Group = $shareGroups[$name]
        NtfsSddl = (Get-Acl -LiteralPath $path).Sddl
        SmbAccess = @(Get-SmbShareAccess -Name $name | Select-Object AccountName, AccessControlType, AccessRight)
    }
}

function Get-LabGpo([string]$Name) {
    $gpo = Get-GPO -All -Server $server | Where-Object DisplayName -eq $Name
    if ($gpo) { return $gpo }
    New-GPO -Name $Name -Server $server
}

function Set-LabGpoLink($Gpo, [string]$Target, [switch]$First) {
    $link = (Get-GPInheritance -Target $Target -Server $server).GpoLinks | Where-Object GpoId -eq $Gpo.Id
    $options = @{ Guid = $Gpo.Id; Target = $Target; Server = $server; LinkEnabled = 'Yes' }
    if ($First) { $options.Order = 1 }
    if ($link) { Set-GPLink @options | Out-Null } else { New-GPLink @options | Out-Null }
}

function Set-LabGpoFile($Gpo, [string]$RelativePath, [string]$Content, [string]$Encoding, [string]$Extension) {
    $id = $Gpo.Id.ToString('B').ToUpperInvariant()
    $gpt = "$env:SystemRoot\SYSVOL\sysvol\pme.lan\Policies\$id"
    $file = Join-Path $gpt $RelativePath
    $ini = Join-Path $gpt 'GPT.INI'
    $userSide = $RelativePath.StartsWith('User\')
    $attribute = if ($userSide) { 'gPCUserExtensionNames' } else { 'gPCMachineExtensionNames' }
    $gpc = Get-ADObject -Identity "CN=$id,CN=Policies,CN=System,$root" -Properties $attribute, versionNumber
    $conf = Get-Content -LiteralPath $ini -Raw
    if ($conf -notmatch '(?m)^Version=(\d+)') { throw "Missing GPO version in $ini" }
    $gptVersion = [long]$Matches[1]
    $adVersion = [long]$gpc.versionNumber -band 0xffffffffL
    if ((Test-Path -LiteralPath $file) -and (Get-Content -LiteralPath $file -Raw) -eq ($Content + "`r`n") -and
        $gpc.$attribute -eq $Extension -and $gptVersion -eq $adVersion) { return }

    $null = New-Item -Path (Split-Path -Parent $file) -ItemType Directory -Force
    Set-Content -LiteralPath $file -Value $Content -Encoding $Encoding
    # The upper and lower words are the user and computer revisions respectively.
    $userVersion = [Math]::Max(($gptVersion -shr 16), ($adVersion -shr 16))
    $machineVersion = [Math]::Max(($gptVersion -band 65535), ($adVersion -band 65535))
    if ($userSide) { $userVersion++ } else { $machineVersion++ }
    $version = (($userVersion -band 65535) -shl 16) -bor ($machineVersion -band 65535)
    Set-Content -LiteralPath $ini -Value ($conf.TrimEnd() -replace '(?m)^Version=\d+', "Version=$version") -Encoding ASCII
    $adVersion = if ($version -ge 2147483648) { $version - 4294967296 } else { $version }
    Set-ADObject -Identity $gpc -Replace @{ versionNumber = [int]$adVersion; $attribute = $Extension }
}

$passwordGpo = Get-LabGpo 'PME - Password and lockout'
# Domain account policy belongs at the domain root, ahead of Default Domain Policy.
$security = @'
[Unicode]
Unicode=yes
[Version]
signature="$CHICAGO$"
Revision=1
[System Access]
MinimumPasswordLength = 12
LockoutBadCount = 5
ResetLockoutCount = 15
LockoutDuration = 15
'@
Set-LabGpoFile $passwordGpo 'Machine\Microsoft\Windows NT\SecEdit\GptTmpl.inf' $security Unicode `
    '[{827D319E-6EAC-11D2-A4EA-00C04F79F83A}{803E14A0-B4FB-11D0-A0D0-00A0C90F574B}]'
Set-LabGpoLink $passwordGpo $root -First
Set-ADDefaultDomainPasswordPolicy -Identity $root -MinPasswordLength 12 -LockoutThreshold 5 `
    -LockoutDuration '00:15:00' -LockoutObservationWindow '00:15:00'

$driveGpo = Get-LabGpo 'PME - Department drive P'
$driveItems = foreach ($dept in $departments.Keys) {
    $share = $departments[$dept]
    $group = $groups[$dept]
    $uid = $group.ObjectGUID.ToString('B').ToUpperInvariant()
    @"
  <Drive clsid="{935D1B74-9CB8-4E3C-9914-7DD559B7A417}" name="P:" status="P:" image="1" uid="$uid" userContext="1">
    <Properties action="R" thisDrive="NOCHANGE" allDrives="NOCHANGE" path="\\$server\$share" label="$share" persistent="0" useLetter="1" letter="P" />
    <Filters><FilterGroup bool="AND" not="0" name="PME\$dept" sid="$($group.SID.Value)" userContext="1" primaryGroup="0" localGroup="0" /></Filters>
  </Drive>
"@
}
$drives = @"
<?xml version="1.0" encoding="utf-8"?>
<Drives clsid="{8FDDCC1A-0C3C-43CD-A6B4-71A6DF20DA8C}">
$($driveItems -join "`r`n")
</Drives>
"@
Set-LabGpoFile $driveGpo 'User\Preferences\Drives\Drives.xml' $drives UTF8 `
    '[{5794DAFD-BE60-433F-88A2-1A31939AC01F}{2EA1A81B-48E5-45E9-8BB7-A6E3AC170006}]'
$driveTargets = @($departments.Keys | ForEach-Object { $ous[$_] })
foreach ($target in $driveTargets) { Set-LabGpoLink $driveGpo $target }

$bannerGpo = Get-LabGpo 'PME - Logon notice'
$system = 'HKLM\Software\Microsoft\Windows\CurrentVersion\Policies\System'
$caption = 'PME Dupont - Acces reserve'
$notice = 'Ce systeme est reserve aux personnes autorisees. Les connexions peuvent etre journalisees.'
Set-GPRegistryValue -Guid $bannerGpo.Id -Server $server -Key $system -ValueName LegalNoticeCaption -Type String -Value $caption | Out-Null
Set-GPRegistryValue -Guid $bannerGpo.Id -Server $server -Key $system -ValueName LegalNoticeText -Type String -Value $notice | Out-Null
$bannerTargets = @($ous.Ordinateurs, $domain.DomainControllersContainer)
foreach ($target in $bannerTargets) { Set-LabGpoLink $bannerGpo $target }

$removableGpo = Get-LabGpo 'PME - Deny removable storage in accounting'
$removable = 'HKCU\Software\Policies\Microsoft\Windows\RemovableStorageDevices'
Set-GPRegistryValue -Guid $removableGpo.Id -Server $server -Key $removable -ValueName Deny_All -Type DWord -Value 1 | Out-Null
Set-LabGpoLink $removableGpo $ous.Comptabilite

$summaryPath = 'C:\n9la\source-summary.json'
$null = New-Item -ItemType Directory -Path (Split-Path -Parent $summaryPath) -Force
$policy = Get-ADDefaultDomainPasswordPolicy -Identity $root
$forest = Get-ADForest -Identity 'pme.lan'
$summary = [ordered]@{
    Company = 'PME Dupont'; Server = $server; Domain = $domain.DNSRoot; NetBIOS = $domain.NetBIOSName
    DomainMode = [string]$domain.DomainMode; ForestMode = [string]$forest.ForestMode
    OrganizationalUnits = $ous; Users = @($userSummary); Shares = @($shareSummary)
    Groups = @(foreach ($name in @($groups.Keys | Sort-Object)) {
        $group = $groups[$name]
        [ordered]@{ Name = $name; DN = $group.DistinguishedName; SID = $group.SID.Value
                    Members = @(Get-ADGroupMember -Identity $group | Select-Object -ExpandProperty SamAccountName | Sort-Object) }
    })
    Gpos = @(
        @{ Name = $passwordGpo.DisplayName; Id = $passwordGpo.Id; Targets = @($root)
           MinimumPasswordLength = $policy.MinPasswordLength; LockoutThreshold = $policy.LockoutThreshold; LockoutMinutes = $policy.LockoutDuration.TotalMinutes }
        @{ Name = $driveGpo.DisplayName; Id = $driveGpo.Id; Targets = $driveTargets; Drive = 'P:'; DepartmentShares = $departments }
        @{ Name = $bannerGpo.DisplayName; Id = $bannerGpo.Id; Targets = $bannerTargets; Caption = $caption; Text = $notice }
        @{ Name = $removableGpo.DisplayName; Id = $removableGpo.Id; Targets = @($ous.Comptabilite); DenyAll = $true }
    )
}
$summary | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath "$summaryPath.tmp" -Encoding UTF8
Move-Item -LiteralPath "$summaryPath.tmp" -Destination $summaryPath -Force
Write-Output "Wrote $summaryPath"
