# Contoso environment
 
Facts about the environment. Use them as context when triaging.
 
## Network
* Corporate VPN egress range: 185.199.110.0/24, located in the Netherlands. Users on VPN appear to sign in from NL.
* Internal server range: 10.20.0.0/16.
* Contoso has offices in Italy only. No employees work from Romania.
 
## Endpoint management
* Workstations are managed by Microsoft Configuration Manager (SCCM). Its client process is CcmExec.exe.
* SCCM runs compliance and inventory scripts as NT AUTHORITY\SYSTEM using encoded PowerShell. This is expected on every workstation.
 
## Service accounts
* svc-backup@contoso.com runs the daily SharePoint backup of the Finance site from server 10.20.4.15, between 09:00 and 10:00 UTC. It downloads the whole site each run.
 
## Identity
* All admin roles are assigned through PIM with time limited activation. Permanent admin assignments are not used at Contoso.
* Finance team: luca.bianchi@contoso.com, giulia.ferri@contoso.com.