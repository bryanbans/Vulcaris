# Disposable GitHub-hosted Windows runner only.
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') {
    throw 'Run this check on a fresh GitHub-hosted runner.'
}
$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\BenchLM.Windows.x64_is1'
$root = Join-Path $env:RUNNER_TEMP 'vulcaris-install-check'
$menu = [Environment]::GetFolderPath('Programs')
if ((Test-Path $key) -or (Test-Path $root) -or (Get-ChildItem $menu -Filter 'Vulcaris*.lnk')) {
    throw 'An existing installation was found.'
}
$env:VULCARIS_HOME = Join-Path $root 'profile'
$install = Join-Path $root 'app'
$version = python -c "import tomllib; print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])"
if ($LASTEXITCODE -or $version -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid build version' }
$new = (Resolve-Path "dist/github/Vulcaris-$version-windows-x64-setup.exe").Path
$old = Join-Path $root 'baseline.exe'
New-Item -ItemType Directory -Path $root | Out-Null
Invoke-WebRequest 'https://github.com/bryanbans/Vulcaris/releases/download/v0.45.1/Vulcaris-0.45.1-windows-x64-setup.exe' -OutFile $old
if ((Get-FileHash $old).Hash -ne 'febfed634e8c6f5d59a210f84597a77c13215d8a8099efc6b78fdccf1251414d') {
    throw 'Unexpected baseline installer'
}
function Invoke-CheckedSetup($path, $expected) {
    $result = Start-Process -FilePath $path -WindowStyle Hidden -Wait -PassThru -ArgumentList @(
        '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/SP-', "/DIR=""$install"""
    )
    if ($result.ExitCode -ne 0) { throw "Installation failed for $expected ($($result.ExitCode))" }
    $entry = Get-ItemProperty $key
    if ($entry.DisplayVersion -ne $expected -or $entry.InstallLocation.TrimEnd('\') -ne $install) {
        throw "Incorrect registered installation for $expected"
    }
    $folder = Join-Path $install "versions\$expected"
    $cli = & "$folder\vulcaris-cli.exe" --version
    if ($LASTEXITCODE -or $cli -ne "vulcaris $expected") { throw 'CLI version mismatch' }
    $probe = Start-Process -FilePath "$folder\Vulcaris.exe" -WindowStyle Hidden -ArgumentList '--update-probe' -Wait -PassThru
    if ($probe.ExitCode -ne 0) { throw "Desktop startup failed for $expected" }
    Write-Output "Installed and started $expected"
}
function Remove-CheckInstallation {
    if ((Get-ItemProperty $key).InstallLocation.TrimEnd('\') -ne $install) { throw 'Unexpected uninstall path' }
    $uninstaller = Get-Item "$install\maintenance\unins000.exe"
    $result = Start-Process -FilePath $uninstaller.FullName -WindowStyle Hidden -Wait -PassThru -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART'
    if ($result.ExitCode -ne 0 -or (Test-Path $key)) { throw 'Uninstall failed' }
}
Invoke-CheckedSetup $new $version
Remove-CheckInstallation
Invoke-CheckedSetup $old '0.45.1'
$chats = Join-Path $env:VULCARIS_HOME 'chats'
New-Item -Type Directory -Force -Path $chats | Out-Null
'{"id":"pilot","title":"Fixture","messages":[]}' | Set-Content "$chats\pilot.json" -Encoding ascii
'{"workspace_mode":"advanced","airlock_locked":true}' | Set-Content "$env:VULCARIS_HOME\config.json" -Encoding ascii
$retained = Get-FileHash "$chats\pilot.json","$env:VULCARIS_HOME\config.json"
Invoke-CheckedSetup $new $version
$previous = (New-Object -ComObject WScript.Shell).CreateShortcut("$menu\Vulcaris (previous version).lnk").TargetPath
if ($previous -ne "$install\versions\0.45.1\Vulcaris.exe" -or !(Test-Path $previous)) { throw 'Previous version missing' }
Remove-CheckInstallation
foreach ($item in $retained) {
    if ((Get-FileHash $item.Path).Hash -ne $item.Hash) { throw 'Profile changed' }
}
Write-Output 'Clean install, upgrade, previous shortcut, profile retention and uninstall passed.'
