import { useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import CameraSelector from '../components/roi/CameraSelector.tsx'
import RoiCanvas from '../components/roi/RoiCanvas.tsx'
import RoiCard from '../components/roi/RoiCard.tsx'
import UnsavedChangesDialog from '../components/roi/UnsavedChangesDialog.tsx'
import { useCameras } from '../hooks/useCameras.ts'
import { useRoiConfig } from '../hooks/useRoiConfig.ts'
import { useRoiEditor } from '../hooks/useRoiEditor.ts'
import { useSaveRoiConfig } from '../hooks/useSaveRoiConfig.ts'
import { useUnsavedChangesBlocker } from '../hooks/useUnsavedChangesBlocker.ts'
import { isUnsupportedApi, UNSUPPORTED_MESSAGE } from '../lib/apiErrorMessage.ts'
import { draftToSaveRequest, validateDraft } from '../lib/roiDraft.ts'
import {
  CAMERA_NOT_FOUND_MESSAGE,
  isCameraNotFound,
  isRoiConflict,
  roiSaveErrorMessage,
} from '../lib/roiSaveError.ts'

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

// 화면 구성: 위 카메라 선택, 왼쪽 편집 캔버스(폭에 맞게 늘어남), 오른쪽 설정 패널(폭 400)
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
  const editor = useRoiEditor(roiQuery.data, () => setNotice(null))
  const blocker = useUnsavedChangesBlocker(editor.dirty)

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
          <div className="min-w-0 flex-1">
            <RoiCanvas rois={editor.draft.rois} selectedKey={editor.selectedKey} onSelect={editor.select} />
            <p className="mt-4 text-xs text-faint">{CANVAS_GUIDE}</p>
          </div>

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
