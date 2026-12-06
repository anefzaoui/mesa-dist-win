# LLVM for llvmpipe, as mesa-dist-win builds it (buildscript/modules/llvm.cmd), MSVC with its
# static runtime, the X86 target only, no tools but llvm-config (Mesa's meson finds LLVM with it).
#
#   ./mdm/build-llvm.ps1 -Arch x64 -Source <llvm-project-X.src folder> -Out <install folder>
#
# <llvm-project-X.src folder> holds llvm/, cmake/, third-party/ and libc/ (LLVM 23's CMakeLists
# needs libc's shared headers) from the monorepo tarball.

param(
    [Parameter(Mandatory)] [ValidateSet('x64', 'x86')] [string] $Arch,
    [Parameter(Mandatory)] [string] $Source,
    [Parameter(Mandatory)] [string] $Out,
    # Configure only (to try a new pin or option quickly), no build.
    [switch] $ConfigureOnly
)
$ErrorActionPreference = 'Stop'
$pins = Get-Content (Join-Path $PSScriptRoot 'pins.json') -Raw | ConvertFrom-Json
. (Join-Path $PSScriptRoot 'msvc.ps1')
Enter-MsvcShell -Arch $Arch -Toolset $pins.msvc_toolset

$build = Join-Path $Source "build-$Arch"
New-Item -ItemType Directory -Force $build | Out-Null
$config = @(
    '-G', 'Ninja',
    '-DCMAKE_BUILD_TYPE=Release',
    '-DCMAKE_CXX_FLAGS=/utf-8',
    '-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded',
    '-DLLVM_ENABLE_PROJECTS=',
    '-DLLVM_TARGETS_TO_BUILD=X86',
    '-DLLVM_OPTIMIZED_TABLEGEN=TRUE',
    '-DLLVM_INCLUDE_UTILS=OFF',
    '-DLLVM_INCLUDE_RUNTIMES=OFF',
    '-DLLVM_INCLUDE_TESTS=OFF',
    '-DLLVM_INCLUDE_EXAMPLES=OFF',
    '-DLLVM_INCLUDE_BENCHMARKS=OFF',
    '-DLLVM_INCLUDE_DOCS=OFF',
    '-DLLVM_BUILD_LLVM_C_DYLIB=OFF',
    '-DLLVM_ENABLE_DIA_SDK=OFF',
    '-DLLVM_BUILD_TOOLS=OFF',
    '-DLLVM_ENABLE_RTTI=ON',
    # Nothing found on the runner by chance: the DLLs must not depend on more than Windows.
    '-DLLVM_ENABLE_ZLIB=OFF',
    '-DLLVM_ENABLE_ZSTD=OFF',
    '-DLLVM_ENABLE_LIBXML2=OFF',
    '-DLLVM_ENABLE_LIBEDIT=OFF',
    "-DCMAKE_INSTALL_PREFIX=$Out"
)
Write-Host "cmake $($config -join ' ')"
cmake -S (Join-Path $Source 'llvm') -B $build @config
if ($LASTEXITCODE) { throw "cmake: $LASTEXITCODE" }
if ($ConfigureOnly) { return }
ninja -C $build install
if ($LASTEXITCODE) { throw "ninja install: $LASTEXITCODE" }
ninja -C $build llvm-config
if ($LASTEXITCODE) { throw "ninja llvm-config: $LASTEXITCODE" }
Copy-Item (Join-Path $build 'bin\llvm-config.exe') (Join-Path $Out 'bin\') -Force
# LLVM's licence travels with it, into the release's licenses/.
Copy-Item (Join-Path $Source 'llvm\LICENSE.TXT') $Out -Force
& (Join-Path $Out 'bin\llvm-config.exe') --version
