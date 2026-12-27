[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$SetupPath
)

$ErrorActionPreference = 'Stop'

$resolvedSetupPath = (Resolve-Path -LiteralPath $SetupPath).Path
if (-not (Test-Path -LiteralPath $resolvedSetupPath -PathType Leaf)) {
    throw "Installer not found: $resolvedSetupPath"
}
if ([string]::IsNullOrWhiteSpace($env:RUNNER_TEMP)) {
    throw 'RUNNER_TEMP is not set; refusing to install outside the runner temp directory.'
}

# A unique root confines all installer files and logs to this CI run. The
# install directory is explicitly per-user and no shortcuts are created.
$workRoot = Join-Path $env:RUNNER_TEMP ("RezaVPN-Smoke-" + [guid]::NewGuid().ToString('N'))
$installDir = Join-Path $workRoot 'install'
$setupLog = Join-Path $workRoot 'setup.log'
$uninstallLog = Join-Path $workRoot 'uninstall.log'
$appPath = Join-Path $installDir 'RezaVPN.exe'
$uninstallerPath = Join-Path $installDir 'unins000.exe'
$appProcess = $null
$workRootOwned = $false
$testFailure = $null
$cleanupFailures = [System.Collections.Generic.List[string]]::new()

function Start-ExactProcess {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [string[]]$Arguments = @()
    )

    # ArgumentList keeps paths with spaces as single Windows arguments without
    # hand-built shell quoting or invoking a shell.
    $startInfo = [System.Diagnostics.ProcessStartInfo]::new()
    $startInfo.FileName = $FilePath
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    foreach ($argument in $Arguments) {
        [void]$startInfo.ArgumentList.Add($argument)
    }

    $process = [System.Diagnostics.Process]::new()
    $process.StartInfo = $startInfo
    if (-not $process.Start()) {
        $process.Dispose()
        throw "Could not start process: $FilePath"
    }
    return $process
}

function Invoke-BoundedProcess {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [Parameter(Mandatory = $true)][string[]]$Arguments,
        [Parameter(Mandatory = $true)][string]$Label,
        [int]$TimeoutMilliseconds = 120000
    )

    $process = Start-ExactProcess -FilePath $FilePath -Arguments $Arguments
    try {
        if (-not $process.WaitForExit($TimeoutMilliseconds)) {
            try { $process.Kill() } catch { }
            [void]$process.WaitForExit(10000)
            throw "$Label timed out after $TimeoutMilliseconds ms."
        }
        return $process.ExitCode
    }
    finally {
        $process.Dispose()
    }
}

try {
    if (Test-Path -LiteralPath $workRoot) {
        throw "Fresh smoke-test directory already exists; refusing to touch it: $workRoot"
    }
    New-Item -ItemType Directory -Path $workRoot -ErrorAction Stop | Out-Null
    $workRootOwned = $true
    if ((Get-ChildItem -LiteralPath $workRoot -Force | Measure-Object).Count -ne 0) {
        throw "Fresh smoke-test directory was unexpectedly non-empty: $workRoot"
    }

    Write-Host 'Installing silently into an isolated per-user temporary directory.'
    $installExitCode = Invoke-BoundedProcess -FilePath $resolvedSetupPath -Arguments @(
        '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/SP-', '/NOICONS',
        '/CURRENTUSER', "/DIR=$installDir", "/LOG=$setupLog"
    ) -Label 'Setup installer'
    if ($installExitCode -ne 0) {
        throw "Setup installer returned exit code $installExitCode. Log: $setupLog"
    }
    if (-not (Test-Path -LiteralPath $appPath -PathType Leaf)) {
        throw "Installer returned success but the expected executable is missing: $appPath"
    }

    Write-Host 'Starting the installed executable briefly to detect immediate failure.'
    $appProcess = Start-ExactProcess -FilePath $appPath
    if ($appProcess.WaitForExit(5000)) {
        $appExitCode = $appProcess.ExitCode
        throw "Installed executable exited during the 5-second smoke window (exit code $appExitCode)."
    }
}
catch {
    $testFailure = $_.Exception.Message
}
finally {
    if ($workRootOwned) {
        # Kill only the exact process handle started above; never search by image
        # name, which could match an unrelated process on the runner.
        if ($null -ne $appProcess) {
            try {
                if (-not $appProcess.HasExited) {
                    # PyInstaller one-file apps spawn a child process. Stop the
                    # exact test process tree, not unrelated app instances.
                    $appProcess.Kill($true)
                    [void]$appProcess.WaitForExit(10000)
                }
            }
            catch {
                $cleanupFailures.Add("Could not stop the smoke-test process: $($_.Exception.Message)")
            }
            finally {
                $appProcess.Dispose()
                $appProcess = $null
            }
        }

        if (Test-Path -LiteralPath $uninstallerPath -PathType Leaf) {
            try {
                Write-Host 'Uninstalling the test installation.'
                $uninstallExitCode = Invoke-BoundedProcess -FilePath $uninstallerPath -Arguments @(
                    '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', "/LOG=$uninstallLog"
                ) -Label 'Uninstaller'
                if ($uninstallExitCode -ne 0) {
                    $cleanupFailures.Add("Uninstaller returned exit code $uninstallExitCode. Log: $uninstallLog")
                }
            }
            catch {
                $cleanupFailures.Add("Uninstall failed: $($_.Exception.Message)")
            }
        }

        if (Test-Path -LiteralPath $appPath) {
            $cleanupFailures.Add("Installed executable remains after uninstall: $appPath")
        }
        # Inno Setup can return before its uninstaller executable and the now
        # empty install directory have been removed. Poll for bounded delayed
        # cleanup instead of treating this normal brief delay as a failure.
        for ($i = 0; $i -lt 15 -and (Test-Path -LiteralPath $installDir); $i++) {
            Start-Sleep -Seconds 1
        }
        if (Test-Path -LiteralPath $installDir) {
            Write-Host 'Remaining install directory entries after the cleanup timeout:'
            Get-ChildItem -LiteralPath $installDir -Force -Recurse -ErrorAction Continue | ForEach-Object {
                Write-Host ("  {0} [{1}]" -f $_.FullName, $(if ($_.PSIsContainer) { 'directory' } else { 'file' }))
            }
            if (Test-Path -LiteralPath $uninstallLog -PathType Leaf) {
                Write-Host 'Uninstall log:'
                Get-Content -LiteralPath $uninstallLog | ForEach-Object { Write-Host $_ }
            }
            $cleanupFailures.Add("Install directory remains after uninstall: $installDir")
        }

        # Remove only the GUID-named temporary root created by this script, and
        # only once the installer has removed its own install directory.
        if ((Test-Path -LiteralPath $workRoot) -and -not (Test-Path -LiteralPath $installDir)) {
            try {
                Remove-Item -LiteralPath $workRoot -Recurse -Force
            }
            catch {
                $cleanupFailures.Add("Could not remove smoke-test temp files: $($_.Exception.Message)")
            }
        }
    }
}

if ($null -ne $testFailure -or $cleanupFailures.Count -gt 0) {
    $failureMessages = [System.Collections.Generic.List[string]]::new()
    if ($null -ne $testFailure) {
        $failureMessages.Add("Installer smoke test failed: $testFailure")
    }
    foreach ($cleanupFailure in $cleanupFailures) {
        $failureMessages.Add("Installer smoke-test cleanup failed: $cleanupFailure")
    }
    throw ($failureMessages -join [Environment]::NewLine)
}

Write-Host 'Windows installer smoke test passed: install, executable presence/start, uninstall, and removal verified.'
