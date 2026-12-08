<#
.SYNOPSIS
docs/interface/samples/ 아래 MQTT 샘플 JSON을 시나리오 순서대로 발행하는 테스트 스크립트.

.DESCRIPTION
README.md의 mock 발행 규칙에 따라 docker compose(mosquitto 컨테이너) 또는 로컬 mosquitto_pub을 사용해
상태/ROI 설정/검출/이벤트 샘플을 순차 발행한다.
#>
[CmdletBinding()]
param(
    [ValidateSet('all', 'basic', 'intrusion', 'loitering', 'fall', 'status', 'offline')]
    [string]$Scenario = 'all',

    [ValidateSet('docker', 'local')]
    [string]$Mode = 'docker',

    [string]$BrokerHost = 'localhost',

    [ValidateRange(1, 65535)]
    [int]$Port = 1883,

    [string]$ServiceName = 'mosquitto',

    # 백엔드/구독 로그에서 이벤트 순서(seq, updated_at)를 눈으로 구분하고 DB 처리 여유를 두기 위한 기본 대기(ms)
    [ValidateRange(0, 60000)]
    [int]$DelayMs = 500,

    [switch]$IncludeOffline,

    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# PowerShell 5.1 파이프라인이 stdin으로 한글 JSON(roi_cam1.json 등)을 넘길 때 CP949로 깨지지 않게 UTF-8(BOM 없음) 고정
$OutputEncoding = New-Object System.Text.UTF8Encoding($false)

# 시나리오별 발행 항목 목록(파일·토픽·QoS·retain)을 생성해 반환한다.
function Get-PublishPlan {
    param(
        [string]$SelectedScenario,
        [bool]$AppendOffline
    )

    $steps = @{
        status_online = @{ File = 'status_online.json'; Topic = 'cctv/cam1/status'; Qos = 1; Retain = $true; Desc = '카메라 온라인 상태' }
        status_offline = @{ File = 'status_offline.json'; Topic = 'cctv/cam1/status'; Qos = 1; Retain = $true; Desc = '카메라 오프라인(LWT)' }
        roi_cam1 = @{ File = 'roi_cam1.json'; Topic = 'cctv/cam1/config/roi'; Qos = 1; Retain = $true; Desc = 'ROI 설정(cam1)' }
        event_start = @{ File = 'event_start.json'; Topic = 'cctv/cam1/events'; Qos = 1; Retain = $false; Desc = '침입 이벤트 시작(seq 0)' }
        detections = @{ File = 'detections.json'; Topic = 'cctv/cam1/detections'; Qos = 0; Retain = $false; Desc = '프레임 검출 결과' }
        event_update = @{ File = 'event_update.json'; Topic = 'cctv/cam1/events'; Qos = 1; Retain = $false; Desc = '침입 이벤트 갱신(seq 1)' }
        event_end = @{ File = 'event_end.json'; Topic = 'cctv/cam1/events'; Qos = 1; Retain = $false; Desc = '침입 이벤트 종료(seq 3)' }
        loitering_start = @{ File = 'event_loitering_start.json'; Topic = 'cctv/cam1/events'; Qos = 1; Retain = $false; Desc = '배회 이벤트 시작(seq 0)' }
        fall_start = @{ File = 'event_fall_start.json'; Topic = 'cctv/cam1/events'; Qos = 1; Retain = $false; Desc = '쓰러짐 이벤트 시작(seq 0)' }
    }

    $orderMap = @{
        all       = @('status_online', 'roi_cam1', 'event_start', 'detections', 'event_update', 'event_end', 'loitering_start', 'fall_start')
        basic     = @('status_online', 'roi_cam1', 'event_start', 'detections', 'event_end')
        intrusion = @('event_start', 'detections', 'event_update', 'event_end')
        loitering = @('loitering_start')
        fall      = @('fall_start')
        status    = @('status_online', 'roi_cam1')
        offline   = @('status_offline')
    }

    $keys = @($orderMap[$SelectedScenario])
    if ($AppendOffline -and ($SelectedScenario -in @('all', 'basic'))) {
        $keys += 'status_offline'
    }

    $plan = New-Object 'System.Collections.Generic.List[hashtable]'
    foreach ($k in $keys) {
        $plan.Add($steps[$k])
    }
    return ,([hashtable[]]$plan.ToArray())
}

# 발행 대상 JSON 파일 존재 여부와 JSON 문법 유효성을 검사한다.
function Assert-SampleFiles {
    param(
        [hashtable[]]$Plan,
        [string]$SamplesDir
    )

    foreach ($item in $Plan) {
        $fullPath = Join-Path $SamplesDir $item.File
        if (-not (Test-Path -LiteralPath $fullPath)) {
            throw "샘플 파일을 찾을 수 없습니다: $fullPath"
        }
        $raw = [System.IO.File]::ReadAllText($fullPath, [System.Text.Encoding]::UTF8)
        try {
            $null = $raw | ConvertFrom-Json
        }
        catch {
            throw "JSON 파싱 실패 ($($item.File)): $($_.Exception.Message)"
        }
    }
}

# 실제 실행 전에 docker 또는 mosquitto_pub 명령 사용 가능 여부를 확인한다.
function Assert-TransportReady {
    param(
        [string]$SelectedMode,
        [string]$RepoRoot
    )

    if ($SelectedMode -eq 'docker') {
        if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
            throw "docker 명령을 찾을 수 없습니다. Docker Desktop 설치/실행 상태를 확인하거나 -Mode local 을 사용하세요."
        }
        $composeFile = Join-Path $RepoRoot 'compose.yaml'
        if (-not (Test-Path -LiteralPath $composeFile)) {
            throw "compose.yaml 을 찾을 수 없습니다: $composeFile"
        }
    }
    else {
        if (-not (Get-Command mosquitto_pub -ErrorAction SilentlyContinue)) {
            throw "mosquitto_pub 명령을 찾을 수 없습니다. Mosquitto CLI를 설치하거나 -Mode docker 를 사용하세요."
        }
    }
}

# 단일 샘플 항목을 선택한 모드(docker/local)로 발행하거나 DryRun 시 명령을 출력한다.
function Publish-SampleItem {
    param(
        [hashtable]$Item,
        [string]$SamplesDir,
        [string]$RepoRoot,
        [string]$SelectedMode,
        [string]$TargetHost,
        [int]$TargetPort,
        [string]$ComposeService,
        [bool]$IsDryRun
    )

    $fullPath = Join-Path $SamplesDir $Item.File
    $retainFlag = if ($Item.Retain) { ' -r' } else { '' }

    if ($SelectedMode -eq 'docker') {
        $relPath = "docs/interface/samples/$($Item.File)"
        $cmdPreview = "docker compose exec -T $ComposeService mosquitto_pub -h $TargetHost -p $TargetPort -t $($Item.Topic) -q $($Item.Qos)$retainFlag -s < $relPath"
        Write-Host "[PUBLISH] $($Item.Desc) | topic=$($Item.Topic) qos=$($Item.Qos) retain=$($Item.Retain)" -ForegroundColor Cyan
        Write-Host "  $cmdPreview" -ForegroundColor DarkGray

        if ($IsDryRun) {
            return
        }

        $payload = [System.IO.File]::ReadAllText($fullPath, [System.Text.Encoding]::UTF8)
        $args = @('compose', '-f', (Join-Path $RepoRoot 'compose.yaml'), 'exec', '-T', $ComposeService,
            'mosquitto_pub', '-h', $TargetHost, '-p', "$TargetPort", '-t', $Item.Topic, '-q', "$($Item.Qos)")
        if ($Item.Retain) {
            $args += '-r'
        }
        $args += '-s'

        $payload | & docker @args
        if ($LASTEXITCODE -ne 0) {
            throw "docker compose exec 발행 실패 (exit=$LASTEXITCODE): $($Item.File). mosquitto 서비스 실행 여부를 확인하세요."
        }
    }
    else {
        $cmdPreview = "mosquitto_pub -h $TargetHost -p $TargetPort -t $($Item.Topic) -q $($Item.Qos)$retainFlag -f `"$fullPath`""
        Write-Host "[PUBLISH] $($Item.Desc) | topic=$($Item.Topic) qos=$($Item.Qos) retain=$($Item.Retain)" -ForegroundColor Cyan
        Write-Host "  $cmdPreview" -ForegroundColor DarkGray

        if ($IsDryRun) {
            return
        }

        $args = @('-h', $TargetHost, '-p', "$TargetPort", '-t', $Item.Topic, '-q', "$($Item.Qos)")
        if ($Item.Retain) {
            $args += '-r'
        }
        $args += @('-f', $fullPath)

        & mosquitto_pub @args
        if ($LASTEXITCODE -ne 0) {
            throw "mosquitto_pub 발행 실패 (exit=$LASTEXITCODE): $($Item.File)"
        }
    }
}

$samplesDir = $PSScriptRoot
$repoRoot = (Resolve-Path (Join-Path $samplesDir '..\..\..')).Path
[hashtable[]]$plan = Get-PublishPlan -SelectedScenario $Scenario -AppendOffline ([bool]$IncludeOffline)

Assert-SampleFiles -Plan $plan -SamplesDir $samplesDir
if (-not $DryRun) {
    Assert-TransportReady -SelectedMode $Mode -RepoRoot $repoRoot
}

$modeLabel = if ($DryRun) { "$Mode (DryRun)" } else { $Mode }
Write-Host "=== MQTT 샘플 발행 시작 | scenario=$Scenario | mode=$modeLabel | count=$($plan.Count) ===" -ForegroundColor Green

for ($i = 0; $i -lt $plan.Count; $i++) {
    Publish-SampleItem `
        -Item $plan[$i] `
        -SamplesDir $samplesDir `
        -RepoRoot $repoRoot `
        -SelectedMode $Mode `
        -TargetHost $BrokerHost `
        -TargetPort $Port `
        -ComposeService $ServiceName `
        -IsDryRun ([bool]$DryRun)

    if (($DelayMs -gt 0) -and ($i -lt ($plan.Count - 1)) -and (-not $DryRun)) {
        Start-Sleep -Milliseconds $DelayMs
    }
}

Write-Host "=== MQTT 샘플 발행 완료 ===" -ForegroundColor Green
