# Dot-sourced by the build scripts: loads Visual Studio's MSVC environment into this PowerShell.
# Its toolset is pinned (mdm/pins.json, msvc_toolset): 14.44 is VS 2022's last, whose C++ library
# still runs on Windows 7 (VS 2026's 14.5x no longer targets it); mesa-dist-win builds with it too.

function Enter-MsvcShell {
    param(
        [Parameter(Mandatory)] [ValidateSet('x64', 'x86')] [string] $Arch,
        [Parameter(Mandatory)] [string] $Toolset
    )
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
    # The Visual Studio that has this toolset (VS 2022 for 14.44), wherever newer ones are installed.
    $vs = & $vswhere -all -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath |
        Where-Object { Get-ChildItem (Join-Path $_ 'VC\Tools\MSVC') -Filter "$Toolset.*" -ErrorAction SilentlyContinue } |
        Select-Object -First 1
    if (-not $vs) { throw "no Visual Studio with MSVC toolset $Toolset" }
    Import-Module (Join-Path $vs 'Common7\Tools\Microsoft.VisualStudio.DevShell.dll')
    $target = @{ x64 = 'amd64'; x86 = 'x86' }[$Arch]
    # The 64-bit compiler for both processors (mesa-dist-win's -Thost=x64): a 32-bit one runs out
    # of address space on LLVM.
    Enter-VsDevShell -VsInstallPath $vs -SkipAutomaticLocation `
        -DevCmdArguments "-arch=$target -host_arch=amd64 -vcvars_ver=$Toolset -no_logo" | Out-Null
    $cl = (Get-Command cl.exe -ErrorAction Stop).Source
    if ($cl -notmatch "\\MSVC\\$([regex]::Escape($Toolset))\.") { throw "cl.exe isn't toolset ${Toolset}: $cl" }
    Write-Host "MSVC: $cl"
}
