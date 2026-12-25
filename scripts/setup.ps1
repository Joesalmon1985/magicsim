# Commander AI Laboratory - one-time setup on Windows.
# Installs JDK 21 and Maven if missing, fetches the pinned mage-bench XMage fork,
# builds the engine (about 10 minutes the first time), and creates the Python venv.
#
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
#
# Re-running is safe: finished steps are skipped.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Upstream = Join-Path $Root "upstream"
$Engine = Join-Path $Upstream "mage-bench"
$MageBenchRepo = "https://github.com/GregorStocks/mage-bench.git"
$MageBenchCommit = "cbc30e403a6795b3da2ebca4b250f80774afad1a"
$MavenVersion = "3.9.11"
$ToolsDir = Join-Path $env:USERPROFILE "tools"

function Step($msg) { Write-Host "==> $msg" -ForegroundColor Cyan }

# ---- JDK 21 -------------------------------------------------------------
Step "Checking for JDK 21"
$jdk = Get-ChildItem "C:\Program Files\Eclipse Adoptium" -Directory -Filter "jdk-21*" -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $jdk) {
    Step "Installing Eclipse Temurin JDK 21 with winget"
    winget install --id EclipseAdoptium.Temurin.21.JDK -e --silent --accept-package-agreements --accept-source-agreements
    $jdk = Get-ChildItem "C:\Program Files\Eclipse Adoptium" -Directory -Filter "jdk-21*" | Select-Object -First 1
}
if (-not $jdk) { throw "JDK 21 not found after install." }
$env:JAVA_HOME = $jdk.FullName
$env:Path = "$($jdk.FullName)\bin;$env:Path"
Write-Host "    JAVA_HOME = $env:JAVA_HOME"

# ---- Maven ---------------------------------------------------------------
Step "Checking for Maven"
$mvn = (Get-Command mvn -ErrorAction SilentlyContinue).Source
if (-not $mvn) {
    $mvnHome = Join-Path $ToolsDir "apache-maven-$MavenVersion"
    if (-not (Test-Path "$mvnHome\bin\mvn.cmd")) {
        Step "Downloading Apache Maven $MavenVersion"
        New-Item -ItemType Directory -Force $ToolsDir | Out-Null
        $zip = Join-Path $ToolsDir "maven.zip"
        $url = "https://archive.apache.org/dist/maven/maven-3/$MavenVersion/binaries/apache-maven-$MavenVersion-bin.zip"
        Invoke-WebRequest $url -OutFile $zip
        $expected = ((Invoke-WebRequest "$url.sha512").Content -split '\s+')[0].Trim().ToLower()
        $actual = (Get-FileHash $zip -Algorithm SHA512).Hash.ToLower()
        if ($expected -ne $actual) { Remove-Item $zip; throw "Maven download checksum mismatch." }
        Expand-Archive $zip -DestinationPath $ToolsDir -Force
        Remove-Item $zip
    }
    $mvn = "$mvnHome\bin\mvn.cmd"
}
Write-Host "    mvn = $mvn"

# ---- Python venv -----------------------------------------------------------
Step "Creating the Python environment"
$venvPy = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) {
    py -3 -m venv (Join-Path $Root ".venv")
}
& $venvPy -m pip install -q --upgrade pip
& $venvPy -m pip install -q -e "$Root[dev]"

# ---- Engine source -----------------------------------------------------------
Step "Fetching mage-bench (XMage fork) at $MageBenchCommit"
New-Item -ItemType Directory -Force $Upstream | Out-Null
if (-not (Test-Path (Join-Path $Engine ".git"))) {
    git init -q $Engine
    git -C $Engine remote add origin $MageBenchRepo
}
$head = (git -C $Engine rev-parse HEAD 2>$null)
if ($head -ne $MageBenchCommit) {
    git -C $Engine fetch -q --depth 1 origin $MageBenchCommit
    git -C $Engine checkout -q --detach FETCH_HEAD
}

# ---- Local patches (patches/mage-bench/*.patch, see the README there) ---------
$patched = $false
$patchedSets = $false
foreach ($patch in (Get-ChildItem (Join-Path $Root "patches\mage-bench") -Filter "*.patch" -ErrorAction SilentlyContinue | Sort-Object Name)) {
    # a failing check writes to stderr; under "Stop" Windows PowerShell 5.1 turns redirected native stderr into a
    # terminating error, so the check runs with "Continue" (first seen deploying 0013, 19 Dec)
    $eap = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    git -C $Engine apply --reverse --check $patch.FullName 2>$null
    $applied = ($LASTEXITCODE -eq 0); $ErrorActionPreference = $eap
    if ($applied) { continue }   # already applied
    # a later patch that edits the same lines (0011 over 0004) makes an applied patch fail its reverse check; such a
    # patch fails the forward check as well, so only a patch that applies forwards is applied
    $ErrorActionPreference = "Continue"
    git -C $Engine apply --check $patch.FullName 2>$null
    $fresh = ($LASTEXITCODE -eq 0); $ErrorActionPreference = $eap
    if (-not $fresh) { Write-Host "  $($patch.Name): neither reverts nor applies cleanly; taken as applied and overlapped by a later patch"; continue }
    Step "Applying engine patch $($patch.Name)"
    git -C $Engine apply $patch.FullName
    if ($LASTEXITCODE -ne 0) { throw "Engine patch $($patch.Name) does not apply to $MageBenchCommit." }
    $patched = $true
    if (Select-String -Path $patch.FullName -Pattern "^\+\+\+ b/Mage\.Sets/" -Quiet) { $patchedSets = $true }
}

# ---- Build -------------------------------------------------------------------
$modules = "Mage.Server,Mage.Client,Mage.Client.Bridge,Mage.Client.Observer"
if (-not (Test-Path (Join-Path $Engine "Mage.Client.Bridge\target\mage-client-bridge.jar"))) {
    Step "Building XMage (about 10 minutes the first time)"
    $env:MAVEN_OPTS = "-Xmx3g"
    Push-Location $Engine
    & $mvn -B -q -DskipTests -pl $modules -am install
    if ($LASTEXITCODE -ne 0) { Pop-Location; throw "XMage build failed." }
    Pop-Location
}
if ($patched -and (Test-Path (Join-Path $Engine "Mage.Client.Bridge\target\mage-client-bridge.jar"))) {
    # Patches touch the engine and server (0004, 0005, 0006, 0008, 0010, 0013, 0014, 0015, 0016, 0017, 0018, 0019, 0024), the human player plugin (0015, 0016, 0022), Mage.Common (0003), Mage.Client (0002, 0004),
    # the observer (0004, 0018) and the bridge (0001, 0010, 0015, 0016, 0017, 0018, 0021, 0022, 0023, 0024); rebuild those modules (the card sets below, when a patch changes them).
    Step "Rebuilding the patched modules (a few minutes)"
    $env:MAVEN_OPTS = "-Xmx3g"
    Push-Location $Engine
    & $mvn -B -q -o -DskipTests -pl Mage,Mage.Common,Mage.Server.Plugins/Mage.Player.Human,Mage.Server,Mage.Client,Mage.Client.Bridge,Mage.Client.Observer install
    if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Patched module rebuild failed." }
    if ($patchedSets) {
        # 0007 and 0020 add cards (cEDH benchmark decks) and 0013 changes three: the card sets must be rebuilt too (10-25 minutes). The servers
        # add the new cards to their card database on their next start.
        Step "Rebuilding the card sets (Mage.Sets, 10-25 minutes)"
        & $mvn -B -q -o -DskipTests -pl Mage.Sets install
        if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Card set rebuild failed." }
    }
    Pop-Location
}
Step "Writing runtime classpaths"
Push-Location $Engine
& $mvn -B -q org.apache.maven.plugins:maven-dependency-plugin:3.8.1:build-classpath "-Dmdep.outputFile=target/classpath.txt" -pl $modules
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "classpath generation failed." }
Pop-Location

Step "Building the deck checker (engine-tools)"
Push-Location (Join-Path $Root "engine-tools")
& $mvn -B -q package
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "engine-tools build failed." }
Pop-Location

Step "Building the precon launcher (Play Commander.exe)"
& (Join-Path $Root "launcher\build.cmd")

Step "Checking everything"
& $venvPy -m commander_lab doctor
Write-Host ""
Write-Host "Setup complete." -ForegroundColor Green
Write-Host "Next: log Claude Code in once (claude, then /login), then run:  .\lab.cmd play"
