Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$null = New-Item -ItemType Directory -Path C:\n9la -Force
Start-Transcript -Path C:\n9la\bootstrap.log -Append | Out-Null
try {
    $winlogon = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon'
    Set-ItemProperty $winlogon AutoLogonCount 0 -Type DWord
    Set-ItemProperty $winlogon AutoAdminLogon '0' -Type String
    Remove-ItemProperty $winlogon DefaultPassword -ErrorAction SilentlyContinue

    $ip = '10.50.0.10'
    $hostIp = '10.50.0.1'
    $nic = Get-NetAdapter | Sort-Object ifIndex | Select-Object -First 1
    if (-not $nic) { throw 'No lab network adapter found.' }
    Set-NetIPInterface -InterfaceIndex $nic.ifIndex -AddressFamily IPv4 -Dhcp Disabled
    if (-not (Get-NetIPAddress -InterfaceIndex $nic.ifIndex -IPAddress $ip -ErrorAction SilentlyContinue)) {
        New-NetIPAddress -InterfaceIndex $nic.ifIndex -IPAddress $ip -PrefixLength 24 -DefaultGateway $hostIp | Out-Null
    }
    Set-DnsClientServerAddress -InterfaceIndex $nic.ifIndex -ServerAddresses '127.0.0.1'

    Enable-PSRemoting -Force -SkipNetworkProfileCheck
    Get-NetFirewallRule -Name 'WINRM-HTTP-In-TCP*' -ErrorAction SilentlyContinue | Disable-NetFirewallRule
    Set-Item WSMan:\localhost\Service\Auth\Basic $true -Force
    Set-Item WSMan:\localhost\Service\AllowUnencrypted $true -Force
    Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue | Disable-NetFirewallRule
    Get-NetFirewallRule -Name 'n9la-WinRM', 'n9la-SSH', 'n9la-Ping' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    $rule = @{ Direction = 'Inbound'; Action = 'Allow'; Profile = 'Any'; LocalAddress = $ip; RemoteAddress = $hostIp }
    New-NetFirewallRule @rule -Name n9la-WinRM -DisplayName 'n9la WinRM' -Protocol TCP -LocalPort 5985 | Out-Null
    New-NetFirewallRule @rule -Name n9la-SSH -DisplayName 'n9la SSH' -Protocol TCP -LocalPort 22 | Out-Null
    New-NetFirewallRule @rule -Name n9la-Ping -DisplayName 'n9la ICMP echo' -Protocol ICMPv4 -IcmpType 8 | Out-Null

    $seed = Get-Volume -FileSystemLabel 'N9LA_SEED' | Select-Object -First 1
    $fod = $seed.DriveLetter + ':\fod'
    $restartNeeded = $false
    foreach ($component in 'Client', 'Server') {
        $capability = "OpenSSH.$component~~~~0.0.1.0"
        if ((Get-WindowsCapability -Online -Name $capability).State -ne 'Installed') {
            $result = Add-WindowsCapability -Online -Name $capability -Source $fod -LimitAccess
            $restartNeeded = $restartNeeded -or $result.RestartNeeded
        }
    }
    # The installer can create its own broader firewall rule.
    Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue | Disable-NetFirewallRule
    if ($restartNeeded) {
        Copy-Item $PSCommandPath C:\n9la\bootstrap.ps1 -Force
        $action = New-ScheduledTaskAction -Execute 'powershell.exe' `
            -Argument '-NoProfile -ExecutionPolicy Bypass -File C:\n9la\bootstrap.ps1'
        Register-ScheduledTask -TaskName 'n9la-bootstrap' -Action $action -Trigger (New-ScheduledTaskTrigger -AtStartup) `
            -User 'SYSTEM' -RunLevel Highest -Force | Out-Null
        Restart-Computer -Force
        return
    }
    Set-Service sshd -StartupType Automatic
    Start-Service sshd
    Unregister-ScheduledTask -TaskName 'n9la-bootstrap' -Confirm:$false -ErrorAction SilentlyContinue
    Write-Output 'DC01 bootstrap complete.'
} finally {
    Stop-Transcript | Out-Null
}
