import { useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import CameraSelector from '../components/roi/CameraSelector.tsx'
import RoiCanvas from '../components/roi/RoiCanvas.tsx'
import RoiCard from '../components/roi/RoiCard.tsx'
import RoiToolbar, { type CanvasMode } from '../components/roi/RoiToolbar.tsx'
import StillFrameGrabber from '../components/roi/StillFrameGrabber.tsx'
import UnsavedChangesDialog from '../components/roi/UnsavedChangesDialog.tsx'
import { useCameraStill, type CameraStill, type CameraStillStatus } from '../hooks/useCameraStill.ts'
import { useCameras } from '../hooks/useCameras.ts'
import { useRoiConfig } from '../hooks/useRoiConfig.ts'
import { useRoiEditor } from '../hooks/useRoiEditor.ts'
import { useSaveRoiConfig } from '../hooks/useSaveRoiConfig.ts'
import { useUnsavedChangesBlocker } from '../hooks/useUnsavedChangesBlocker.ts'
import { isUnsupportedApi, UNSUPPORTED_MESSAGE } from '../lib/apiErrorMessage.ts'
import { draftToSaveRequest, isRoiFull, validateDraft } from '../lib/roiDraft.ts'
import {
  CAMERA_NOT_FOUND_MESSAGE,
  isCameraNotFound,
  isRoiConflict,
  roiSaveErrorMessage,
} from '../lib/roiSaveError.ts'
import { formatKstTime } from '../lib/time.ts'

/** [저장] 아래 안내. 409는 화면설계서 문구(Figma는 노랑) */
interface Notice {
  tone: 'amber' | 'red' | 'green'
  text: string
}

const NOTICE_CLASS: Record<Notice['tone'], string> = {
  amber: 'text-amber',
  red: 'text-red',
  green: 'text-green',
}

/**
 * TODO(임시 문구, #185): 저장 성공·화면 검증 실패·조회 실패 문구는 화면설계서에 없다
 * 조회 실패는 화면설계서 6장 "서버 오류" 문구를 화면 가운데에 둔다(W-03과 같은 방식)
 */
const SAVED_MESSAGE = '저장했습니다.'
const INVALID_MESSAGE = '입력값을 확인하십시오.'
const LOAD_ERROR_MESSAGE = '일시적인 오류가 발생했습니다. 다시 시도하십시오.'

/** 화면설계서 7장 "ROI 안내" */
const CANVAS_GUIDE = '꼭짓점 3개 이상으로 구역을 그리십시오. 사람의 발 위치를 기준으로 판정합니다.'

/**
 * 도구 막대 오른쪽 안내. 그리기는 화면설계서 W-04 #2 문구
 * TODO(임시 문구, #185): 고르기·꼭짓점 편집 안내는 화면설계서에 없다
 */
const MODE_HINT: Record<CanvasMode, string> = {
  select: '구역을 누르면 선택합니다. Ctrl+Z로 되돌립니다.',
  draw: '클릭하여 꼭짓점 추가 · 첫 점을 누르면 완료',
  edit: '꼭짓점을 끌어 옮기기 · 변 가운데 점을 끌어 추가 · 고른 꼭짓점은 Delete로 삭제',
}

/** 정지 화면을 잡기 전·잡지 못했을 때 캔버스 비율 (16:9) */
const DEFAULT_FRAME_SIZE = { width: 16, height: 9 }

const outlineButton =
  'h-9 rounded-full border border-line2 px-4 text-sm font-bold text-ivory hover:bg-line disabled:cursor-not-allowed disabled:opacity-40'
const primaryButton =
  'h-9 rounded-full bg-ivory px-4 text-sm font-bold text-night hover:bg-ivory/85 disabled:cursor-not-allowed disabled:opacity-40'

// W-04 ROI 설정 (화면설계서 W-04, Figma 디자인 v0.3 "W-04_ROI설정")
// 카메라를 바꾸면 편집 상태를 새로 만든다(key)
function RoiSettingsPage() {
  const { cameraId = '' } = useParams()
  return <RoiSettingsEditor key={cameraId} cameraId={cameraId} />
}

// 화면 구성: 위 카메라 선택, 왼쪽 도구 막대·편집 캔버스(폭에 맞게 늘어남), 오른쪽 설정 패널(폭 400)
// - 오른쪽 패널은 ROI 카드와 [변경 취소]·[저장]만 둔다. 설정 버전·카메라 공통은 두지 않는다(2026-12-17 팀 결정)
// - [저장]: 화면 검증(배회 10~600초 등) → R-02. 실패하면 편집 내용은 그대로 두고 아래에 안내
//   409 CONFIG_CONFLICT면 최신 설정을 다시 불러와 편집 내용을 바꾼다(화면설계서 W-04 #10)
// - 저장 안 한 변경이 있으면 다른 화면·카메라로 옮기기 전에 확인한다
function RoiSettingsEditor({ cameraId }: { cameraId: string }) {
  const navigate = useNavigate()
  const cameras = useCameras()
  const roiQuery = useRoiConfig(cameraId)
  const save = useSaveRoiConfig(cameraId)
  const [notice, setNotice] = useState<Notice | null>(null)
  // 입력 오류는 [저장]을 누른 뒤부터 보인다(입력 중에 바로 빨갛게 되지 않게)
  const [showErrors, setShowErrors] = useState(false)
  const [toolWarning, setToolWarning] = useState<string | null>(null)
  // 값을 고치면 저장 결과 안내와 도구 막대 경고를 지운다
  const editor = useRoiEditor(roiQuery.data, () => {
    setNotice(null)
    setToolWarning(null)
  })
  const blocker = useUnsavedChangesBlocker(editor.dirty)
  const [mode, setMode] = useState<CanvasMode>('select')
  // 카메라 목록을 받기 전이면 undefined, 목록에 없는 카메라면 null
  const camera = cameras.data == null ? undefined : (cameras.data.items.find((c) => c.camera_id === cameraId) ?? null)
  const still = useCameraStill(camera)

  const errors = useMemo(() => (editor.draft == null ? {} : validateDraft(editor.draft)), [editor.draft])
  const shownErrors = showErrors ? errors : {}

  const onSave = () => {
    if (editor.draft == null || save.isPending) return
    const errorPaths = Object.keys(errors)
    if (errorPaths.length > 0) {
      setShowErrors(true)
      // 오류가 있는 첫 ROI를 펼친다 (경로 앞부분이 ROI 화면 키)
      editor.select(errorPaths[0].split('/')[0])
      setNotice({ tone: 'red', text: INVALID_MESSAGE })
      return
    }
    setNotice(null)
    setToolWarning(null)
    save.mutate(draftToSaveRequest(editor.draft), {
      onSuccess: () => {
        setShowErrors(false)
        editor.reloadFromServer()
        setNotice({ tone: 'green', text: SAVED_MESSAGE })
      },
      onError: (error) => {
        const conflict = isRoiConflict(error)
        if (conflict) {
          setShowErrors(false)
          editor.reloadFromServer()
        }
        setNotice({ tone: conflict ? 'amber' : 'red', text: roiSaveErrorMessage(error) })
      },
    })
  }

  const onDiscard = () => {
    setShowErrors(false)
    editor.discard()
  }

  const changeMode = (next: CanvasMode) => {
    setMode(next)
    setToolWarning(null)
  }

  const selectedRoi = editor.draft?.rois.find((roi) => roi.key === editor.selectedKey) ?? null
  const selectedKey = editor.selectedKey

  return (
    <div className="flex flex-col gap-3">
      <CameraSelector
        cameras={cameras.data?.items ?? []}
        currentId={cameraId}
        onSelect={(id) => navigate(`/roi/${encodeURIComponent(id)}`)}
      />

      {editor.draft == null ? (
        <RoiLoadState query={roiQuery} />
      ) : (
        <div className="flex items-start gap-4">
          {/* 저장하는 동안에는 캔버스 편집도 막는다 (저장 뒤 서버 값으로 바뀌므로) */}
          <fieldset disabled={save.isPending} className="flex min-w-0 flex-1 flex-col gap-3">
            <RoiToolbar
              mode={mode}
              canEditVertices={selectedRoi != null}
              canDelete={selectedRoi != null && !isRoiFull(selectedRoi)}
              canUndo={editor.canUndo && !save.isPending}
              hint={MODE_HINT[mode]}
              warning={toolWarning}
              onModeChange={changeMode}
              onDelete={() => selectedKey != null && editor.deleteRoi(selectedKey)}
              onUndo={editor.undo}
            />
            <RoiCanvas
              rois={editor.draft.rois}
              selectedKey={selectedKey}
              mode={mode}
              disabled={save.isPending}
              frameSize={still.still ?? DEFAULT_FRAME_SIZE}
              background={still.still?.url ?? null}
              onSelect={editor.select}
              onFinishDraw={(polygon) => {
                editor.addRoi(polygon)
                changeMode('select')
              }}
              onExitMode={() => changeMode('select')}
              onDragStart={editor.checkpoint}
              onMoveVertex={(index, point) => selectedKey != null && editor.moveVertex(selectedKey, index, point)}
              onInsertVertex={(index, point) => selectedKey != null && editor.insertVertex(selectedKey, index, point)}
              onRemoveVertex={(index) => selectedKey != null && editor.removeVertex(selectedKey, index)}
              onUndo={editor.undo}
              onWarn={setToolWarning}
            />
            <div className="flex items-start gap-4">
              <p className="min-w-0 flex-1 text-xs text-faint">{CANVAS_GUIDE}</p>
              <StillStatus status={still.status} still={still.still} onRefresh={still.refresh} />
            </div>
            {still.stream != null && still.webrtcUrl != null && (
              <StillFrameGrabber
                key={still.attempt}
                stream={still.stream}
                webrtcUrl={still.webrtcUrl}
                onCaptured={still.onCaptured}
                onError={still.onCaptureError}
              />
            )}
          </fieldset>

          <aside aria-label="ROI 설정" className="w-[400px] shrink-0">
            {/* 저장하는 동안에는 고치지 못하게 막는다 (저장 결과로 편집 내용을 바꾸므로) */}
            <fieldset disabled={save.isPending} className="flex flex-col gap-3.5">
              {editor.draft.rois.map((roi) => (
                <RoiCard
                  key={roi.key}
                  roi={roi}
                  expanded={roi.key === editor.selectedKey}
                  errors={shownErrors}
                  actions={editor}
                />
              ))}

              <div className="flex items-center gap-3">
                <p role="status" aria-live="polite" className={`min-w-0 flex-1 text-xs leading-4 break-keep ${notice ? NOTICE_CLASS[notice.tone] : ''}`}>
                  {notice?.text}
                </p>
                <button type="button" onClick={onDiscard} disabled={!editor.dirty} className={outlineButton}>
                  변경 취소
                </button>
                <button type="button" onClick={onSave} disabled={!editor.dirty} className={primaryButton}>
                  {save.isPending ? '저장 중…' : '저장'}
                </button>
              </div>
            </fieldset>
          </aside>
        </div>
      )}

      {blocker.state === 'blocked' && (
        <UnsavedChangesDialog onProceed={() => blocker.proceed()} onCancel={() => blocker.reset()} />
      )}
    </div>
  )
}

interface StillStatusProps {
  status: CameraStillStatus
  still: CameraStill | null
  onRefresh: () => void
}

/**
 * 캔버스 배경(정지 화면) 상태와 [새로 고침] (2026-12-17 결정: 실시간 영상 한 프레임, 실패하면 어두운 바탕)
 * TODO(임시 문구, #185): 정지 화면 상태 문구와 [새로 고침]은 화면설계서·Figma에 없다
 */
function StillStatus({ status, still, onRefresh }: StillStatusProps) {
  const text =
    status === 'unavailable'
      ? '실시간 영상이 없어 어두운 바탕에서 편집합니다.'
      : status === 'waiting' || status === 'capturing'
        ? '정지 화면을 불러오는 중입니다.'
        : status === 'failed'
          ? still != null
            ? '정지 화면을 새로 불러오지 못했습니다.'
            : '정지 화면을 불러오지 못해 어두운 바탕에서 편집합니다.'
          : `정지 화면 ${formatKstTime(still?.capturedAt)}`
  const canRefresh = status === 'ready' || status === 'failed'

  return (
    <div className="flex shrink-0 items-center gap-3">
      <p role="status" className={`text-xs ${status === 'failed' ? 'text-amber' : 'text-faint'}`}>
        {text}
      </p>
      {status !== 'unavailable' && (
        <button
          type="button"
          disabled={!canRefresh}
          onClick={onRefresh}
          className="h-7 rounded-full border border-line2 px-3 text-xs font-bold text-ivory hover:bg-line disabled:cursor-not-allowed disabled:opacity-40"
        >
          새로 고침
        </button>
      )}
    </div>
  )
}

/** R-01을 받기 전·받지 못했을 때 (화면설계서 6장) */
function RoiLoadState({ query }: { query: ReturnType<typeof useRoiConfig> }) {
  const message = !query.isError
    ? null
    : isCameraNotFound(query.error)
      ? CAMERA_NOT_FOUND_MESSAGE
      : isUnsupportedApi(query.error)
        ? UNSUPPORTED_MESSAGE
        : LOAD_ERROR_MESSAGE
  const retryable = query.isError && message === LOAD_ERROR_MESSAGE

  return (
    <div className="flex min-h-[360px] flex-col items-center justify-center gap-4 rounded-xl border border-line2 bg-panel px-6 text-center">
      {message == null ? (
        <p className="text-sm text-mute">불러오는 중입니다.</p>
      ) : (
        <>
          <p role="alert" className="text-sm text-ivory">
            {message}
          </p>
          {retryable && (
            <button type="button" onClick={() => void query.refetch()} className={outlineButton}>
              다시 시도
            </button>
          )}
        </>
      )}
    </div>
  )
}

export default RoiSettingsPage
