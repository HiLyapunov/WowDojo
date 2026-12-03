$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$tempRoot = 'E:\ChatGPT\Temp'
if ($root -notlike 'E:\*' -or !(Test-Path -LiteralPath $tempRoot)) { throw 'E: project and temp required' }
$env:TEMP = $tempRoot
$env:TMP = $tempRoot
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$vs = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (!$vs) { throw 'MSVC x64 compiler not found' }
$vc = Get-ChildItem "$vs\VC\Tools\MSVC" -Directory | Sort-Object Name -Descending | Select-Object -First 1
$kits = "${env:ProgramFiles(x86)}\Windows Kits\10"
$sdk = Get-ChildItem "$kits\Include" -Directory | Where-Object { Test-Path (Join-Path $_.FullName 'um\audioclientactivationparams.h') } | Sort-Object Name -Descending | Select-Object -First 1
if (!$sdk) { throw 'Windows SDK with process loopback support not found' }
$include = @("/I$($vc.FullName)\include") + @('ucrt','um','shared','winrt' | ForEach-Object { "/I$($sdk.FullName)\$_" })
$lib = @("/libpath:$($vc.FullName)\lib\x64") + @('ucrt','um' | ForEach-Object { "/libpath:$kits\Lib\$($sdk.Name)\$_\x64" })
$obj = Join-Path $root 'capture.obj'
& "$($vc.FullName)\bin\Hostx64\x64\cl.exe" /nologo /O2 /EHsc /MT /std:c++17 /W4 @include "/Fo$obj" "/Fe$root\capture.exe" "$root\capture.cpp" /link @lib /incremental:no ole32.lib mmdevapi.lib kernel32.lib
if ($LASTEXITCODE) { throw "Capture build failed ($LASTEXITCODE)" }
Remove-Item -LiteralPath $obj
