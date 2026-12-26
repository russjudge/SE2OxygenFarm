<# Rebuilds everything in ..\Content\OxygenFarm: textures, models, the kelp's animation, the icon and the definitions (about a minute).
   Previews and other leftovers go to %TEMP%\oxygen-farm. Needs Blender 5 and the .NET 9 SDK.
   .\build.ps1 -Blender "C:\...\blender.exe"   if Blender is somewhere else #>
param([string]$Blender = "$env:ProgramFiles\Blender Foundation\Blender 5.2\blender.exe")
$ErrorActionPreference = 'Stop'; Set-Location $PSScriptRoot
$game = ([xml](Get-Content ..\Game2Dir.local.props)).Project.PropertyGroup.Game2Dir
$work = Join-Path $env:TEMP 'oxygen-farm'; $content = [IO.Path]::GetFullPath("$PSScriptRoot\..\Content\OxygenFarm")
New-Item -ItemType Directory -Force $work, "$content\Models", "$content\Icons" | Out-Null
$python = (Get-ChildItem (Split-Path $Blender) -Filter python.exe -Recurse | Select-Object -First 1).FullName
& $Blender -b --factory-startup --python-exit-code 1 --python build_farm.py -- $work $content | Select-String '^(BLOCK|LIFE|REACH)|Error'; if ($LASTEXITCODE) { throw 'build_farm.py failed' }
dotnet build ModelBuilder -v q -nologo; if ($LASTEXITCODE) { throw 'ModelBuilder does not compile' }
$tool = "$env:TEMP\se2-oxygenfarm-modelbuilder\bin\net9.0\ModelBuilder.dll"
dotnet $tool $game block "$work\fbx" "$content\Models"; if ($LASTEXITCODE) { throw 'the block model failed' }
foreach ($s in @('On', '21'), @('Off', '22'), @('Night', '23')) {
    dotnet $tool $game life "$work\OxygenFarmLife.mesh" "$content\Models\OxygenFarmLife_$($s[0]).vrm" "e7a35c18-4d92-4f60-8b1e-52c96d0f00$($s[1])"; if ($LASTEXITCODE) { throw 'the kelp model failed' } }
& $python make_icon.py "$work\icon.raw" "$content\Icons\OxygenFarm750_Icon.png"; if ($LASTEXITCODE) { throw 'the icon failed' }
& $python make_definitions.py $content; if ($LASTEXITCODE) { throw 'the definitions failed' }
