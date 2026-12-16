# Windows PowerShell 5.1. All guest-side filesystem and directory operations are reads.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$clock = [Diagnostics.Stopwatch]::StartNew()
$collectedAt = [DateTime]::UtcNow
$sourceDomain = 'pme.lan'
$sourceDc = 'dc01.pme.lan'
$collectionErrors = [Collections.Generic.List[object]]::new()

function Record-CollectionError([string]$Section, [string]$Message) {
    $collectionErrors.Add([ordered]@{ section = $Section; message = $Message })
}

function Read-Property($Object, [string]$Name) {
    if ($null -ne $Object) {
        $property = $Object.PSObject.Properties[$Name]
        if ($null -ne $property -and $null -ne $property.Value) { $property.Value }
    }
}

function Format-Utc($Date) {
    if ($null -ne $Date) { ([datetime]$Date).ToUniversalTime().ToString('o') }
}

function Format-FileTime($FileTime) {
    if ([long]$FileTime -gt 0) { [datetime]::FromFileTimeUtc([long]$FileTime).ToString('o') }
}

function Get-ParentDn([string]$Dn) {
    # Skip escaped characters before looking for the first RDN separator.
    ($Dn -replace '^(?:\\.|[^\\,])+,', '')
}

function Read-PasswordPolicy($Policy) {
    [ordered]@{
        complexityEnabled = $Policy.ComplexityEnabled
        reversibleEncryptionEnabled = $Policy.ReversibleEncryptionEnabled
        minPasswordLength = $Policy.MinPasswordLength
        passwordHistoryCount = $Policy.PasswordHistoryCount
        minPasswordAge = [string]$Policy.MinPasswordAge
        maxPasswordAge = [string]$Policy.MaxPasswordAge
        lockoutThreshold = $Policy.LockoutThreshold
        lockoutDuration = [string]$Policy.LockoutDuration
        lockoutObservationWindow = [string]$Policy.LockoutObservationWindow
    }
}

function Read-GpoInheritance([string]$Dn) {
    $inheritance = Get-GPInheritance -Target $Dn -Domain $sourceDomain -Server $sourceDc
    [ordered]@{
        blockedInheritance = [string]$inheritance.GpoInheritanceBlocked -in @('Yes', 'True')
        gpLinks = @(foreach ($link in @($inheritance.GpoLinks | Where-Object { $null -ne $_ } | Sort-Object Order)) {
            @{
                gpoId = $link.GpoId.ToString('D')
                order = [int]$link.Order
                enabled = [string]$link.Enabled -in @('Yes', 'True')
                enforced = [string]$link.Enforced -in @('Yes', 'True')
            }
        })
    }
}

function Read-SiteLinks($Site) {
    # Get-GPInheritance accepts domains and OUs. For sites, decode link flags from AD.
    $rawLinks = [string](Read-Property $Site 'gPLink')
    $links = [regex]::Matches($rawLinks, '(?i)\[LDAP://CN=\{([0-9a-f-]{36})\},[^;\]]+;(\d+)\]')
    if ($rawLinks -and $links.Count -eq 0) { throw "Unrecognised site gPLink on $($Site.DistinguishedName)." }
    for ($i = $links.Count - 1; $i -ge 0; $i--) {
        $flags = [int]$links[$i].Groups[2].Value
        @{
            gpoId = ([guid]$links[$i].Groups[1].Value).ToString('D')
            order = $links.Count - $i
            enabled = ($flags -band 1) -eq 0
            enforced = ($flags -band 2) -ne 0
        }
    }
}

function Read-Domain {
    $domain = Get-ADDomain -Identity $sourceDomain -Server $sourceDc
    $forest = Get-ADForest -Identity $domain.Forest -Server $sourceDc
    $result = [ordered]@{
        dnsName = $domain.DNSRoot
        netbios = $domain.NetBIOSName
        sid = $domain.DomainSID.Value
        dn = $domain.DistinguishedName
        domainFunctionalLevel = [string]$domain.DomainMode
        forestFunctionalLevel = [string]$forest.ForestMode
        fsmo = @{
            pdcEmulator = $domain.PDCEmulator
            ridMaster = $domain.RIDMaster
            infrastructureMaster = $domain.InfrastructureMaster
            schemaMaster = $forest.SchemaMaster
            domainNamingMaster = $forest.DomainNamingMaster
        }
        gpLinks = @()
        domainControllers = @()
        sites = @()
        trusts = @()
        defaultPasswordPolicy = $null
        fineGrainedPasswordPolicies = @()
    }
    try {
        $result.gpLinks = (Read-GpoInheritance $result.dn).gpLinks
    } catch { Record-CollectionError 'domain' "Domain GPO links: $($_.Exception.Message)" }
    try {
        $result.domainControllers = @(Get-ADDomainController -Filter * -Server $sourceDc | Sort-Object HostName | ForEach-Object {
            @{
                name = $_.HostName
                ip = (Read-Property $_ 'IPv4Address')
                ipv6 = (Read-Property $_ 'IPv6Address')
                os = (Read-Property $_ 'OperatingSystem')
                isGlobalCatalog = $_.IsGlobalCatalog
                site = $_.Site
            }
        })
    } catch { Record-CollectionError 'domain' "Domain controllers: $($_.Exception.Message)" }
    try {
        $rootDse = Get-ADRootDSE -Server $sourceDc
        $search = @{
            SearchBase = "CN=Sites,$($rootDse.ConfigurationNamingContext)"
            SearchScope = 'OneLevel'; LDAPFilter = '(objectClass=site)'; Properties = 'gPLink'; Server = $sourceDc
        }
        $result.sites = @(foreach ($site in @(Get-ADObject @search | Sort-Object DistinguishedName)) {
            $links = @()
            try { $links = @(Read-SiteLinks $site) }
            catch { Record-CollectionError 'domain' "Site GPO links: $($_.Exception.Message)" }
            @{ name = $site.Name; dn = $site.DistinguishedName; gpLinks = $links }
        })
    } catch { Record-CollectionError 'domain' "Sites: $($_.Exception.Message)" }
    try {
        $result.trusts = @(Get-ADTrust -Filter * -Server $sourceDc | Sort-Object Name | ForEach-Object {
            @{
                name = $_.Name
                source = $_.Source
                target = $_.Target
                direction = [string]$_.Direction
                type = [string]$_.TrustType
                forestTransitive = $_.ForestTransitive
                intraForest = $_.IntraForest
                selectiveAuthentication = $_.SelectiveAuthentication
            }
        })
    } catch { Record-CollectionError 'domain' "Trusts: $($_.Exception.Message)" }
    try {
        $result.defaultPasswordPolicy = Read-PasswordPolicy (Get-ADDefaultDomainPasswordPolicy -Identity $sourceDomain -Server $sourceDc)
    } catch { Record-CollectionError 'domain' "Default password policy: $($_.Exception.Message)" }
    try {
        $result.fineGrainedPasswordPolicies = @(Get-ADFineGrainedPasswordPolicy -Filter * -Server $sourceDc | Sort-Object Precedence, Name | ForEach-Object {
            $policy = Read-PasswordPolicy $_
            $policy.name = $_.Name
            $policy.dn = $_.DistinguishedName
            $policy.precedence = $_.Precedence
            $policy.appliesTo = @(Read-Property $_ 'AppliesTo' | Sort-Object)
            $policy
        })
    } catch { Record-CollectionError 'domain' "Fine-grained password policies: $($_.Exception.Message)" }
    $result
}

function Read-Ous {
    foreach ($ou in @(Get-ADOrganizationalUnit -Filter * -Server $sourceDc | Sort-Object DistinguishedName)) {
        $result = [ordered]@{
            dn = $ou.DistinguishedName
            name = $ou.Name
            parent = Get-ParentDn $ou.DistinguishedName
            gpLinks = @()
            blockedInheritance = $null
        }
        try {
            $inheritance = Read-GpoInheritance $ou.DistinguishedName
            $result.gpLinks = $inheritance.gpLinks
            $result.blockedInheritance = $inheritance.blockedInheritance
        } catch { Record-CollectionError 'ous' "$($ou.DistinguishedName): $($_.Exception.Message)" }
        $result
    }
}

function Read-Users {
    $properties = @('DisplayName', 'MemberOf', 'EmailAddress', 'Title', 'Department', 'lastLogonTimestamp',
        'pwdLastSet', 'PasswordNeverExpires', 'CannotChangePassword', 'adminCount', 'ServicePrincipalNames',
        'HomeDirectory', 'HomeDrive', 'ProfilePath', 'ScriptPath', 'primaryGroupID')
    Get-ADUser -Filter * -Server $sourceDc -Properties $properties | Sort-Object SamAccountName | ForEach-Object {
        @{
            sam = $_.SamAccountName
            upn = (Read-Property $_ 'UserPrincipalName')
            displayName = (Read-Property $_ 'DisplayName')
            givenName = (Read-Property $_ 'GivenName')
            surname = (Read-Property $_ 'Surname')
            enabled = $_.Enabled
            ouDn = Get-ParentDn $_.DistinguishedName
            directGroups = @(Read-Property $_ 'MemberOf' | Sort-Object)
            primaryGroupId = (Read-Property $_ 'primaryGroupID')
            email = (Read-Property $_ 'EmailAddress')
            title = (Read-Property $_ 'Title')
            department = (Read-Property $_ 'Department')
            lastLogonTimestamp = Format-FileTime (Read-Property $_ 'lastLogonTimestamp')
            pwdLastSet = (Read-Property $_ 'pwdLastSet')
            passwordNeverExpires = (Read-Property $_ 'PasswordNeverExpires')
            cannotChangePassword = (Read-Property $_ 'CannotChangePassword')
            adminCount = (Read-Property $_ 'adminCount')
            servicePrincipalNames = @(Read-Property $_ 'ServicePrincipalNames' | Sort-Object)
            homeDirectory = (Read-Property $_ 'HomeDirectory')
            homeDrive = (Read-Property $_ 'HomeDrive')
            profilePath = (Read-Property $_ 'ProfilePath')
            scriptPath = (Read-Property $_ 'ScriptPath')
        }
    }
}

function Read-Groups {
    foreach ($group in @(Get-ADGroup -Filter * -Server $sourceDc -Properties Description, MemberOf | Sort-Object SamAccountName)) {
        $members = @()
        try {
            $members = @(Get-ADGroupMember -Identity $group.DistinguishedName -Server $sourceDc | Sort-Object DistinguishedName | ForEach-Object {
                @{ dn = $_.DistinguishedName; objectClass = $_.ObjectClass }
            })
        } catch { Record-CollectionError 'groups' "$($group.SamAccountName): $($_.Exception.Message)" }
        @{
            sam = $group.SamAccountName
            dn = $group.DistinguishedName
            scope = [string]$group.GroupScope
            category = [string]$group.GroupCategory
            description = (Read-Property $group 'Description')
            members = $members
            memberOf = @(Read-Property $group 'MemberOf' | Sort-Object)
        }
    }
}

function Read-Computers {
    Get-ADComputer -Filter * -Server $sourceDc -Properties OperatingSystem, lastLogonTimestamp |
        Sort-Object DistinguishedName | ForEach-Object {
            @{
                name = $_.Name
                dn = $_.DistinguishedName
                os = (Read-Property $_ 'OperatingSystem')
                enabled = $_.Enabled
                lastLogonTimestamp = Format-FileTime (Read-Property $_ 'lastLogonTimestamp')
            }
        }
}

function Read-XmlText([Xml.XmlNode]$Node, [string]$Path) {
    $child = $Node.SelectSingleNode($Path)
    if ($null -ne $child) { $child.InnerText }
}

function Read-GpoSettings([xml]$Report) {
    foreach ($scope in 'Computer', 'User') {
        $extensionIndex = 0
        foreach ($extensionData in $Report.DocumentElement.SelectNodes("*[local-name()='$scope']/*[local-name()='ExtensionData']")) {
            $extensionIndex++
            $extensionNode = $extensionData.SelectSingleNode("*[local-name()='Extension']")
            if ($null -eq $extensionNode) {
                $extensionName = Read-XmlText $extensionData "*[local-name()='Name']"
                if (-not $extensionName) { $extensionName = 'Unidentified' }
                @{ scope = $scope; extension = $extensionName; name = $extensionName; value = $null
                   raw_path = "/GPO/$scope/ExtensionData[$extensionIndex]" }
                continue
            }
            $type = $extensionNode.GetAttribute('type', 'http://www.w3.org/2001/XMLSchema-instance') -replace '^.*:', ''
            $extensionName = switch ($type) {
                'SecuritySettings' { 'Security' }
                'RegistrySettings' { 'Registry' }
                'DriveMapSettings' { 'Drive Maps' }
                { $_ -in 'Scripts', 'ScriptsSettings' } { 'Scripts' }
                default {
                    $label = Read-XmlText $extensionData "*[local-name()='Name']"
                    if ($label) { $label } elseif ($type) { $type } else { 'Unidentified' }
                }
            }

            # Most extensions put entries directly inside Extension. GPP can add a collection node.
            $nodes = $extensionNode.SelectNodes('*')
            $collection = $extensionNode.SelectSingleNode("*[local-name()='DriveMapSettings' or local-name()='Drives' or local-name()='RegistrySettings' or local-name()='Scripts']")
            $path = "/GPO/$scope/ExtensionData[$extensionIndex]/Extension"
            if ($null -ne $collection -and $nodes.Count -eq 1 -and $collection.SelectNodes('*').Count -gt 0) {
                $nodes = $collection.SelectNodes('*')
                $path += '/' + $collection.LocalName
            }
            if ($nodes.Count -eq 0) {
                @{ scope = $scope; extension = $extensionName; name = $extensionName; value = $extensionNode.OuterXml; raw_path = $path }
                continue
            }

            $position = 0
            foreach ($node in $nodes) {
                $position++
                $rawPath = "$path/*[$position][local-name()='$($node.LocalName)']"
                $name = Read-XmlText $node "*[local-name()='Name' or local-name()='ValueName' or local-name()='Command']"
                if (-not $name) { $name = $node.GetAttribute('name') }
                if (-not $name) { $name = $node.LocalName }
                $value = $node.OuterXml
                if ($extensionName -eq 'Security' -and $node.LocalName -eq 'Account') {
                    $settingValue = Read-XmlText $node "*[local-name()='SettingNumber' or local-name()='SettingBoolean' or local-name()='SettingString']"
                    if ($null -ne $settingValue) { $value = $settingValue }
                }
                $key = Read-XmlText $node "*[local-name()='KeyPath' or local-name()='Key']"
                if ($extensionName -eq 'Registry' -and $key) {
                    $hive = if ($scope -eq 'Computer') { 'HKLM' } else { 'HKCU' }
                    $rawPath = if ($key -match '^(?:HKLM|HKCU|HKEY_[^\\]+)\\') { $key } else { "$hive\$key" }
                    $registryValues = $node.SelectNodes("*[local-name()='Value']")
                    foreach ($registryValue in $registryValues) {
                        $valueName = Read-XmlText $registryValue "*[local-name()='Name']"
                        if (-not $valueName) { $valueName = $name }
                        $data = $registryValue.SelectNodes("*[local-name()!='Name']")
                        $valueData = $registryValue.OuterXml
                        if ($data.Count -eq 1 -and $data[0].SelectNodes('*').Count -eq 0) {
                            $valueData = $data[0].InnerText
                        } elseif ($data.Count -eq 0 -and $registryValue.SelectNodes('*').Count -eq 0) {
                            $valueData = $registryValue.InnerText
                        }
                        @{ scope = $scope; extension = $extensionName; name = $valueName; value = $valueData; raw_path = $rawPath }
                    }
                    if ($registryValues.Count -gt 0) { continue }
                }
                if ($extensionName -eq 'Drive Maps' -and $node.LocalName -eq 'Drive') {
                    $properties = $node.SelectSingleNode("*[local-name()='Properties']")
                    if ($null -ne $properties) {
                        $targeting = $node.SelectSingleNode("*[local-name()='Filters']")
                        $value = @{
                            path = $properties.GetAttribute('path')
                            letter = $properties.GetAttribute('letter')
                            action = $properties.GetAttribute('action')
                            label = $properties.GetAttribute('label')
                            targetingXml = $(if ($null -ne $targeting) { $targeting.OuterXml })
                        }
                    }
                }
                @{ scope = $scope; extension = $extensionName; name = $name; value = $value; raw_path = $rawPath }
            }
        }
    }
}

function Read-Gpos($Domain, $Ous) {
    $linkTargets = @()
    if ($Domain.Contains('dn')) { $linkTargets += @{ targetType = 'domain'; dn = $Domain.dn; gpLinks = $Domain.gpLinks } }
    if ($Domain.Contains('sites')) {
        $linkTargets += @(foreach ($site in $Domain.sites) { @{ targetType = 'site'; dn = $site.dn; gpLinks = $site.gpLinks } })
    }
    $linkTargets += @(foreach ($ou in $Ous) { @{ targetType = 'ou'; dn = $ou.dn; gpLinks = $ou.gpLinks } })
    $linksById = @{}
    foreach ($target in $linkTargets) {
        foreach ($link in $target.gpLinks) {
            if (-not $linksById.ContainsKey($link.gpoId)) { $linksById[$link.gpoId] = [Collections.Generic.List[object]]::new() }
            $linksById[$link.gpoId].Add(@{
                target = $target.dn; targetType = $target.targetType
                enabled = $link.enabled; enforced = $link.enforced; order = $link.order
            })
        }
    }

    foreach ($gpo in @(Get-GPO -All -Domain $sourceDomain -Server $sourceDc | Sort-Object Id)) {
        $id = $gpo.Id.ToString('D')
        $status = [string]$gpo.GpoStatus
        $result = [ordered]@{
            id = $id
            displayName = $gpo.DisplayName
            status = $status
            userEnabled = $status -in @('AllSettingsEnabled', 'ComputerSettingsDisabled')
            computerEnabled = $status -in @('AllSettingsEnabled', 'UserSettingsDisabled')
            created = Format-Utc $gpo.CreationTime
            modified = Format-Utc $gpo.ModificationTime
            userVersion = @{ ad = (Read-Property $gpo.User 'DSVersion'); sysvol = (Read-Property $gpo.User 'SysvolVersion') }
            computerVersion = @{ ad = (Read-Property $gpo.Computer 'DSVersion'); sysvol = (Read-Property $gpo.Computer 'SysvolVersion') }
            wmiFilter = $null
            links = @()
            securityFiltering = @()
            settings = @()
            rawXmlBase64 = $null
        }
        if ($linksById.ContainsKey($id)) { $result.links = $linksById[$id].ToArray() }
        try {
            $filter = Read-Property $gpo 'WmiFilter'
            if ($null -ne $filter) {
                $result.wmiFilter = @{
                    name = (Read-Property $filter 'Name')
                    path = (Read-Property $filter 'Path')
                    description = (Read-Property $filter 'Description')
                }
            }
        } catch { Record-CollectionError 'gpos' "$id WMI filter: $($_.Exception.Message)" }
        try {
            $result.securityFiltering = @(Get-GPPermission -Guid $gpo.Id -All -Domain $sourceDomain -Server $sourceDc |
                Where-Object { [string]$_.Permission -eq 'GpoApply' } | Sort-Object { $_.Trustee.Name } | ForEach-Object {
                    @{
                        name = $_.Trustee.Name
                        domain = (Read-Property $_.Trustee 'Domain')
                        sid = [string](Read-Property $_.Trustee 'Sid')
                        type = [string](Read-Property $_.Trustee 'SidType')
                        permission = [string]$_.Permission
                        inherited = (Read-Property $_ 'Inherited')
                    }
                })
        } catch { Record-CollectionError 'gpos' "$id apply permissions: $($_.Exception.Message)" }
        try {
            $xmlText = Get-GPOReport -Guid $gpo.Id -ReportType Xml -Domain $sourceDomain -Server $sourceDc
            [xml]$report = $xmlText
            if ($null -eq $report.DocumentElement -or $report.DocumentElement.LocalName -ne 'GPO') {
                throw 'Expected a single GPO XML report.'
            }
            $credentialNodes = $report.SelectNodes('//@*[translate(local-name(), "CPASSWORD", "cpassword")="cpassword"]')
            foreach ($attribute in $credentialNodes) { $attribute.Value = '[redacted]' }
            if ($credentialNodes.Count -gt 0) {
                Record-CollectionError 'gpos' "$id contains legacy GPP cpassword attributes. Raw XML omitted and setting attributes redacted."
            } else {
                $utf8Xml = $xmlText -replace '(?i)\A(\uFEFF?<\?xml[^?]*\bencoding=")[^"]+(")', '$1utf-8$2'
                $bytes = [Text.Encoding]::UTF8.GetBytes($utf8Xml)
                if ($bytes.Length -lt 64KB) { $result.rawXmlBase64 = [Convert]::ToBase64String($bytes) }
            }
            foreach ($scope in 'User', 'Computer') {
                $side = $report.DocumentElement.SelectSingleNode("*[local-name()='$scope']")
                if ($null -eq $side) { continue }
                $version = $result[$scope.ToLowerInvariant() + 'Version']
                $ad = Read-XmlText $side "*[local-name()='VersionDirectory']"
                $sysvol = Read-XmlText $side "*[local-name()='VersionSysvol']"
                if ($null -ne $ad) { $version.ad = [int]$ad }
                if ($null -ne $sysvol) { $version.sysvol = [int]$sysvol }
            }
            $result.settings = @(Read-GpoSettings $report)
        } catch { Record-CollectionError 'gpos' "$id XML report: $($_.Exception.Message)" }
        $result
    }
}

function Read-Sysvol {
    # Read the local replica to avoid a domain DFS referral to DC02.
    $localPath = Join-Path $env:SystemRoot 'SYSVOL\domain\Policies'
    $path = if (Test-Path -LiteralPath $localPath -PathType Container) { $localPath }
            else { "\\$sourceDc\SYSVOL\$sourceDomain\Policies" }
    foreach ($folder in @(Get-ChildItem -LiteralPath $path -Directory -Force | Sort-Object Name)) {
        $gpoId = [guid]::Empty
        if (-not [guid]::TryParse($folder.Name, [ref]$gpoId)) { continue }
        $listingErrors = @()
        $files = @(Get-ChildItem -LiteralPath $folder.FullName -Recurse -File -Force -ErrorAction SilentlyContinue -ErrorVariable listingErrors |
            Sort-Object FullName | ForEach-Object {
                $hash = $null
                try { $hash = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant() }
                catch { Record-CollectionError 'sysvol' $_.Exception.Message }
                @{
                    path = $_.FullName.Substring($folder.FullName.Length + 1).Replace('\', '/')
                    size = $_.Length
                    sha256 = $hash
                }
            })
        foreach ($item in $listingErrors) { Record-CollectionError 'sysvol' $item.Exception.Message }
        @{ gpoId = $gpoId.ToString('D'); files = $files }
    }
}

function Format-NtfsAce($Ace) {
    @{
        identity = $Ace.IdentityReference.Value
        rights = [string]$Ace.FileSystemRights
        type = [string]$Ace.AccessControlType
        inherited = $Ace.IsInherited
        inheritanceFlags = [string]$Ace.InheritanceFlags
        propagationFlags = [string]$Ace.PropagationFlags
    }
}

function Read-ShareTree($Share, $Result) {
    $root = [IO.DirectoryInfo]::new($Share.Path)
    $pending = [Collections.Generic.Queue[object]]::new()
    $pending.Enqueue(@{ directory = $root; depth = 1 })
    $extensions = @{}
    $truncation = [Collections.Generic.HashSet[string]]::new()
    $explicitAces = [Collections.Generic.List[object]]::new()
    $scanErrors = 0

    while ($pending.Count -gt 0) {
        $entry = $pending.Dequeue()
        try {
            # Keep counting file metadata after reaching either limit on ACL reads.
            foreach ($item in $entry.directory.EnumerateFileSystemInfos()) {
                if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
                    $null = $truncation.Add('reparse_point')
                    $Result.fileStatsComplete = $false
                    continue
                }
                if ($item -is [IO.DirectoryInfo]) {
                    $pending.Enqueue(@{ directory = $item; depth = $entry.depth + 1 })
                } else {
                    $Result.fileCount++
                    $Result.totalBytes += $item.Length
                    $extension = $item.Extension.ToLowerInvariant()
                    if (-not $extension) { $extension = '(none)' }
                    $extensions[$extension] = [int]$extensions[$extension] + 1
                }
                if ($entry.depth -gt 6) {
                    $null = $truncation.Add('max_depth')
                    continue
                }
                if ($Result.scannedItems -ge 2000) {
                    $null = $truncation.Add('max_items')
                    continue
                }
                $Result.scannedItems++
                try {
                    $acl = Get-Acl -LiteralPath $item.FullName
                    foreach ($ace in $acl.Access) {
                        if (-not $ace.IsInherited) {
                            $data = Format-NtfsAce $ace
                            $data.path = $item.FullName.Substring($root.FullName.TrimEnd('\').Length + 1).Replace('\', '/')
                            $explicitAces.Add($data)
                        }
                    }
                } catch {
                    $scanErrors++
                    $null = $truncation.Add('acl_read_error')
                    if ($scanErrors -eq 1) { Record-CollectionError 'shares' "$($Share.Name) child ACL: $($_.Exception.Message)" }
                }
            }
        } catch {
            $scanErrors++
            $null = $truncation.Add('read_error')
            $Result.fileStatsComplete = $false
            Record-CollectionError 'shares' "$($Share.Name) scan of $($entry.directory.FullName): $($_.Exception.Message)"
        }
    }

    $Result.scanErrorCount = $scanErrors
    $Result.truncationReasons = @($truncation | Sort-Object)
    $Result.truncated = $truncation.Count -gt 0
    $Result.explicitAces = @($explicitAces.ToArray() | Sort-Object path, identity, type, rights)
    $Result.topExtensions = @($extensions.GetEnumerator() |
        Sort-Object @{ Expression = 'Value'; Descending = $true }, Name |
        Select-Object -First 10 | ForEach-Object { @{ extension = $_.Key; count = $_.Value } })
}

function Read-Shares {
    foreach ($share in @(Get-SmbShare | Sort-Object Name, ScopeName)) {
        $system = $share.Name -in @('NETLOGON', 'SYSVOL')
        if (-not $system -and ($share.Name.EndsWith('$') -or (Read-Property $share 'Special'))) { continue }
        $result = [ordered]@{
            name = $share.Name
            path = $share.Path
            description = $share.Description
            system = $system
            folderEnumerationMode = [string]$share.FolderEnumerationMode
            shareAcl = @()
            rootAcl = $null
            explicitAces = @()
            scannedItems = 0
            scanErrorCount = 0
            truncated = $false
            truncationReasons = @()
            fileCount = 0
            totalBytes = [long]0
            fileStatsComplete = $true
            topExtensions = @()
        }
        try {
            $result.shareAcl = @(Get-SmbShareAccess -InputObject $share | ForEach-Object {
                @{ account = $_.AccountName; right = [string]$_.AccessRight; type = [string]$_.AccessControlType }
            })
        } catch { Record-CollectionError 'shares' "$($share.Name) share ACL: $($_.Exception.Message)" }
        try {
            $acl = Get-Acl -LiteralPath $share.Path
            $result.rootAcl = @{
                owner = $acl.Owner
                inheritanceProtected = $acl.AreAccessRulesProtected
                aces = @(foreach ($ace in $acl.Access) { Format-NtfsAce $ace })
            }
        } catch { Record-CollectionError 'shares' "$($share.Name) root ACL: $($_.Exception.Message)" }
        try { Read-ShareTree $share $result }
        catch {
            $result.truncated = $true
            $result.fileStatsComplete = $false
            $result.truncationReasons += 'read_error'
            Record-CollectionError 'shares' "$($share.Name) tree scan: $($_.Exception.Message)"
        }
        $result
    }
}

function Read-Dns {
    foreach ($zone in @(Get-DnsServerZone | Where-Object IsDsIntegrated | Sort-Object ZoneName)) {
        $result = [ordered]@{ name = $zone.ZoneName; records = @(); truncated = $false }
        try {
            $records = @(Get-DnsServerResourceRecord -ZoneName $zone.ZoneName | Select-Object -First 501)
            $result.truncated = $records.Count -gt 500
            $result.records = @($records | Select-Object -First 500 | Sort-Object HostName, RecordType | ForEach-Object {
                $data = [ordered]@{}
                foreach ($property in $_.RecordData.CimInstanceProperties) {
                    $value = $property.Value
                    if ($value -is [Net.IPAddress] -or $value -is [TimeSpan]) { $value = $value.ToString() }
                    $data[$property.Name] = $value
                }
                @{ name = $_.HostName; type = [string]$_.RecordType; data = $data }
            })
        } catch { Record-CollectionError 'dns' "$($zone.ZoneName): $($_.Exception.Message)" }
        $result
    }
}

function Read-Server {
    $result = [ordered]@{ name = $env:COMPUTERNAME; os = $null; timeZone = $null; installedFeatures = @() }
    try {
        $os = Get-CimInstance -ClassName Win32_OperatingSystem
        $result.os = @{ caption = $os.Caption; version = $os.Version; build = $os.BuildNumber }
    } catch { Record-CollectionError 'server' "OS: $($_.Exception.Message)" }
    try {
        $zone = Get-TimeZone
        $result.timeZone = @{ id = $zone.Id; displayName = $zone.DisplayName }
    } catch { Record-CollectionError 'server' "Time zone: $($_.Exception.Message)" }
    try {
        $result.installedFeatures = @(Get-WindowsFeature | Where-Object Installed | Sort-Object Name | ForEach-Object {
            @{ name = $_.Name; displayName = $_.DisplayName }
        })
    } catch { Record-CollectionError 'server' "Features: $($_.Exception.Message)" }
    $result
}

$inventory = [ordered]@{
    domain = [ordered]@{}
    ous = @()
    users = @()
    groups = @()
    computers = @()
    gpos = @()
    sysvol = @()
    shares = @()
    dns = @()
    server = [ordered]@{}
    errors = @()
    meta = [ordered]@{
        collected_at = Format-Utc $collectedAt
        collector = 'unforest-inventaire'
        schema = '1'
        duration_ms = 0
    }
}

# Import separately so unaffected sections can still run if a module is unavailable.
$moduleSections = [ordered]@{ ActiveDirectory = 'domain'; GroupPolicy = 'gpos'; SmbShare = 'shares'; DnsServer = 'dns'; ServerManager = 'server' }
foreach ($module in $moduleSections.Keys) {
    try { Import-Module $module }
    catch { Record-CollectionError $moduleSections[$module] "Module $($module): $($_.Exception.Message)" }
}

try { $inventory.domain = Read-Domain } catch { Record-CollectionError 'domain' $_.Exception.Message }
try { $inventory.ous = @(Read-Ous) } catch { Record-CollectionError 'ous' $_.Exception.Message }
try { $inventory.users = @(Read-Users) } catch { Record-CollectionError 'users' $_.Exception.Message }
try { $inventory.groups = @(Read-Groups) } catch { Record-CollectionError 'groups' $_.Exception.Message }
try { $inventory.computers = @(Read-Computers) } catch { Record-CollectionError 'computers' $_.Exception.Message }
try { $inventory.gpos = @(Read-Gpos $inventory.domain $inventory.ous) } catch { Record-CollectionError 'gpos' $_.Exception.Message }
try { $inventory.sysvol = @(Read-Sysvol) } catch { Record-CollectionError 'sysvol' $_.Exception.Message }
try { $inventory.shares = @(Read-Shares) } catch { Record-CollectionError 'shares' $_.Exception.Message }
try { $inventory.dns = @(Read-Dns) } catch { Record-CollectionError 'dns' $_.Exception.Message }
try { $inventory.server = Read-Server } catch { Record-CollectionError 'server' $_.Exception.Message }

$inventory.errors = $collectionErrors.ToArray()
$inventory.meta.duration_ms = $clock.ElapsedMilliseconds
$json = ConvertTo-Json -InputObject $inventory -Depth 12 -Compress
[Console]::WriteLine('N9LA-INVENTORY-BEGIN')
[Console]::WriteLine($json)
[Console]::WriteLine('N9LA-INVENTORY-END')
