# Mesa's llvmpipe for Windows (opengl32.dll and libgallium_wgl.dll), MSVC, as mesa-dist-win
# configures it (buildscript/modules/mesa3d.cmd) but with only what Mister Download Manager uses:
# desktop OpenGL drawn by llvmpipe. Static MSVC runtime, LLVM linked in, Windows 7 as the oldest
# Windows (-Dmin-windows-version=7: no futex, no Windows 8 functions).
#
#   ./mdm/build-mesa.ps1 -Arch x64 -Source <patched mesa-X folder> -Llvm <LLVM install>
#                        -FlexBison <win_flex_bison folder> -Out <install folder>

param(
    [Parameter(Mandatory)] [ValidateSet('x64', 'x86')] [string] $Arch,
    [Parameter(Mandatory)] [string] $Source,
    [Parameter(Mandatory)] [string] $Llvm,
    [Parameter(Mandatory)] [string] $FlexBison,
    [Parameter(Mandatory)] [string] $Out
)
$ErrorActionPreference = 'Stop'
$pins = Get-Content (Join-Path $PSScriptRoot 'pins.json') -Raw | ConvertFrom-Json
. (Join-Path $PSScriptRoot 'msvc.ps1')
Enter-MsvcShell -Arch $Arch -Toolset $pins.msvc_toolset
$env:Path = "$(Join-Path $Llvm 'bin');$FlexBison;$env:Path"
& llvm-config --version

$build = Join-Path $Source "build\msvc-$Arch"
$options = @(
    '--buildtype=release', '-Db_ndebug=true', '-Db_vscrt=mt',
    '-Dzlib:default_library=static',
    '--libdir=lib', '--bindir=bin', "--prefix=$Out",
    '-Dplatforms=windows',
    '-Dgallium-drivers=llvmpipe',
    '-Dvulkan-drivers=', '-Dvulkan-layers=',
    '-Dopengl=true', '-Dgles1=disabled', '-Dgles2=disabled', '-Degl=disabled',
    '-Dllvm=enabled', '-Dshared-llvm=disabled', '-Ddraw-use-llvm=true',
    '-Dcpp_rtti=true',
    '-Dgallium-va=disabled', '-Dgallium-mediafoundation=disabled',
    '-Dgallium-d3d12-video=disabled', '-Dgallium-d3d12-graphics=disabled', '-Dvideo-codecs=',
    '-Dmicrosoft-clc=disabled', '-Dspirv-to-dxil=false', '-Dspirv-tools=disabled',
    '-Dzstd=disabled', '-Dgallium-extra-hud=false',
    '-Dbuild-tests=false', '-Dtools=',
    '-Dmin-windows-version=7'
)
Write-Host "meson setup $build $($options -join ' ')"
Push-Location $Source
try {
    meson setup $build @options
    if ($LASTEXITCODE) { throw "meson setup: $LASTEXITCODE" }
    meson configure $build | Select-String -Pattern 'min-windows-version|gallium-drivers|b_vscrt|llvm'
    ninja -C $build install
    if ($LASTEXITCODE) { throw "ninja install: $LASTEXITCODE" }
} finally {
    Pop-Location
}
Get-ChildItem (Join-Path $Out 'bin') | Format-Table Name, Length
