import { useEffect, useState } from 'react'
import {
  CheckCircle,
  Circle,
  Clock,
  FileText,
  FolderOpen,
  Globe,
  Loader2,
  Play,
  RotateCcw,
  Sparkles,
  UploadCloud,
  XCircle,
  ShieldCheck,
} from 'lucide-react'
import axios from 'axios'

interface BuildStatus {
  status: 'pending' | 'running' | 'completed' | 'failed' | 'cancelled'
  progress: number
  current_stage?: string
  fast_mode?: boolean
  source_type?: 'folder' | 'upload' | 'website' | 'text'
  source_url?: string | null
  document_folder?: string | null
  result?: {
    overall_score: number
    passed: number
    total: number
    confidence: string
    agent_name: string
    agent_description: string
    recommendations?: string[]
    remaining_failures?: string[]
  }
  error?: string
}

interface PersistedBuildState {
  brief: string
  documentFolder: string
  sourceType: 'folder' | 'upload' | 'website' | 'text'
  websiteUrl: string
  buildId: string | null
  buildStatus: BuildStatus | null
  isBuilding: boolean
  buildError: string | null
  fastMode: boolean
}

const BUILD_STATE_KEY = 'forgeai.buildState'

function readBuildState(): PersistedBuildState {
  const defaultState: PersistedBuildState = {
    brief: '',
    documentFolder: 'data/demo1/docs',
    sourceType: 'folder',
    websiteUrl: '',
    buildId: null,
    buildStatus: null,
    isBuilding: false,
    buildError: null,
    fastMode: true,  // Default to Fast Mode for demos
  }

  try {
    const stored = sessionStorage.getItem(BUILD_STATE_KEY)
    if (!stored) return defaultState

    const saved = JSON.parse(stored) as Partial<PersistedBuildState>
    const sourceType =
      saved.sourceType === 'upload' ||
      saved.sourceType === 'website' ||
      saved.sourceType === 'folder' ||
      saved.sourceType === 'text'
        ? saved.sourceType
        : defaultState.sourceType
    return {
      ...defaultState,
      ...saved,
      sourceType,
      isBuilding: Boolean(saved.buildId && saved.isBuilding),
    }
  } catch {
    sessionStorage.removeItem(BUILD_STATE_KEY)
    return defaultState
  }
}

const stages = [
  { label: 'Requirements', threshold: 18 },
  { label: 'Documents', threshold: 32 },
  { label: 'Coverage check', threshold: 45 },
  { label: 'Agent design', threshold: 58 },
  { label: 'Test preparation', threshold: 68 },
  { label: 'Evaluation', threshold: 93 },
  { label: 'Final report', threshold: 100 },
]

const examples = [
  {
    label: 'HR policy assistant',
    brief:
      'I need an assistant that answers HR policy questions for shore staff. The assistant should help employees understand their leave entitlements and general leave policies. It should be professional and helpful in tone and refuse questions about personal advice or legal opinions.',
    folder: 'data/demo1/docs',
  },
  {
    label: 'Parts procurement assistant',
    brief:
      'I need an assistant that helps procurement officers find ship spare parts, check availability, compare supplier prices, and calculate total costs including shipping.',
    folder: 'data/demo2/docs',
  },
]

function needsIntakeClarification(text: string): boolean {
  const genericWords = new Set([
    'a', 'an', 'agent', 'assistant', 'based', 'build', 'chat', 'chatbot',
    'company', 'create', 'document', 'documents', 'for', 'from', 'help', 'hr',
    'make', 'of', 'on', 'please', 'policy', 'policies', 'provided', 'source',
    'the', 'with',
  ])
  const specificWords = text
    .toLowerCase()
    .match(/[a-z0-9]+/g)
    ?.filter((word) => !genericWords.has(word)) ?? []
  return specificWords.length < 2
}

export default function BuildAgent() {
  const [initialState] = useState(readBuildState)
  const [brief, setBrief] = useState(initialState.brief)
  const [documentFolder, setDocumentFolder] = useState(initialState.documentFolder)
  const [sourceType, setSourceType] = useState<PersistedBuildState['sourceType']>(initialState.sourceType)
  const [websiteUrl, setWebsiteUrl] = useState(initialState.websiteUrl)
  const [sourceText, setSourceText] = useState('')
  const [uploadedFiles, setUploadedFiles] = useState<File[]>([])
  const [buildId, setBuildId] = useState<string | null>(initialState.buildId)
  const [buildStatus, setBuildStatus] = useState<BuildStatus | null>(initialState.buildStatus)
  const [isBuilding, setIsBuilding] = useState(initialState.isBuilding)
  const [buildError, setBuildError] = useState<string | null>(initialState.buildError)
  const [fastMode, setFastMode] = useState(initialState.fastMode)

  useEffect(() => {
    try {
      sessionStorage.setItem(BUILD_STATE_KEY, JSON.stringify({
        brief,
        documentFolder,
        sourceType,
        websiteUrl,
        buildId,
        buildStatus,
        isBuilding,
        buildError,
        fastMode,
      } satisfies PersistedBuildState))
    } catch (error) {
      console.error('Could not save build state:', error)
    }
  }, [brief, documentFolder, sourceType, websiteUrl, buildId, buildStatus, isBuilding, buildError, fastMode])

  useEffect(() => {
    if (!buildId || !isBuilding) return

    let cancelled = false
    let timeout: ReturnType<typeof setTimeout>

    const poll = async () => {
      try {
        const response = await axios.get<BuildStatus>(`/api/build/${buildId}`)
        if (cancelled) return

        setBuildStatus(response.data)
        if (
          response.data.status === 'completed' ||
          response.data.status === 'failed' ||
          response.data.status === 'cancelled'
        ) {
          setIsBuilding(false)
          return
        }

        timeout = setTimeout(poll, 900)
      } catch (error) {
        if (cancelled) return
        console.error('Poll failed:', error)
        if (axios.isAxiosError(error) && error.response?.status === 404) {
          setBuildStatus((current) => current ? {
            ...current,
            status: 'cancelled',
            current_stage: 'Build status unavailable',
            error: 'The backend no longer has this build. It may have restarted while the build was running.',
          } : current)
          setIsBuilding(false)
          return
        }

        setBuildError(
          axios.isAxiosError(error)
            ? String(error.response?.data?.detail ?? error.message)
            : 'Could not refresh build status.'
        )
        timeout = setTimeout(poll, 3000)
      }
    }

    void poll()
    return () => {
      cancelled = true
      clearTimeout(timeout)
    }
  }, [buildId, isBuilding])

  const startBuild = async () => {
    const hasSource =
      sourceType === 'folder'
        ? Boolean(documentFolder.trim())
        : sourceType === 'website'
          ? Boolean(websiteUrl.trim())
          : sourceType === 'text'
            ? Boolean(sourceText.trim())
            : uploadedFiles.length > 0
    if (!brief.trim() || !hasSource || isBuilding) return

    let buildBrief = brief.trim()
    const clarifyingQuestions: { question: string; answer: string }[] = []
    if (needsIntakeClarification(buildBrief)) {
      const question = 'Which specific topics or tasks should this agent handle?'
      const answer = window.prompt(
        question,
      )
      if (answer === null) return
      if (!answer.trim()) {
        setBuildError('Please answer the intake question or add specific topics to the brief.')
        return
      }
      clarifyingQuestions.push({ question, answer: answer.trim() })
      buildBrief += `\n\nRequester clarification: ${answer.trim()}`
    }

    setBuildId(null)
    setIsBuilding(true)
    setBuildError(null)
    setBuildStatus({
      status: 'pending',
      progress: 0,
      current_stage: 'Sending build request',
      fast_mode: fastMode,
    })

    try {
      const response = sourceType === 'upload'
        ? await (() => {
            const formData = new FormData()
            formData.append('brief', buildBrief)
            formData.append('interactive', 'false')
            formData.append('fast_mode', String(fastMode))
            formData.append('clarifying_questions', JSON.stringify(clarifyingQuestions))
            uploadedFiles.forEach((file) => formData.append('files', file))
            return axios.post('/api/build/upload', formData)
          })()
        : await axios.post('/api/build', {
            brief: buildBrief,
            source_type: sourceType,
            ...(sourceType === 'folder'
              ? { document_folder: documentFolder.trim() }
              : sourceType === 'website'
                ? { website_url: websiteUrl.trim() }
                : {
                    source_text: sourceText.trim(),
                    ...(websiteUrl.trim() ? { website_url: websiteUrl.trim() } : {}),
                  }),
            interactive: false,
            fast_mode: fastMode,
            clarifying_questions: clarifyingQuestions,
          })

      setBuildId(response.data.build_id)
    } catch (error) {
      console.error('Build failed:', error)
      setBuildError(
        axios.isAxiosError(error) && !error.response
          ? 'Cannot reach the API. Start the backend with: python -m uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000'
          : axios.isAxiosError(error)
            ? String(error.response?.data?.detail ?? error.message)
            : 'An unexpected error occurred while starting the build.'
      )
      setIsBuilding(false)
      setBuildStatus(null)
    }
  }

  const resetBuild = () => {
    if (isBuilding) return
    setBuildId(null)
    setBuildStatus(null)
    setBuildError(null)
  }

  const progress = buildStatus?.progress ?? 0
  const terminal =
    buildStatus?.status === 'completed' ||
    buildStatus?.status === 'failed' ||
    buildStatus?.status === 'cancelled'

  return (
    <div className="space-y-6">
      <div className="mb-1 flex items-end justify-between">
        <div>
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.22em] text-neutral-600">Agent studio</p>
          <h2 className="text-[28px] font-semibold tracking-[-0.035em] text-white">Build New Agent</h2>
          <p className="mt-1.5 text-sm text-neutral-500">Create an AI agent from your brief and documents.</p>
        </div>
        <div className="hidden items-center gap-2 rounded-full border border-white/[0.07] bg-white/[0.025] px-3 py-1.5 text-xs text-neutral-500 sm:flex">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 shadow-[0_0_10px_rgba(52,211,153,0.5)]" />
          System ready
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="card space-y-5">
          <div>
            <label htmlFor="agent-brief" className="input-label">Brief</label>
            <textarea
              id="agent-brief"
              className="input-field min-h-[150px] resize-y"
              placeholder="I need an assistant that..."
              value={brief}
              onChange={(event) => setBrief(event.target.value)}
              disabled={isBuilding}
            />
            <div className="mt-2 flex items-center justify-between text-xs text-gray-500">
              <span>Describe the agent's purpose, users, and main tasks.</span>
              <span>{brief.length} characters</span>
            </div>
          </div>

          <div>
            <p className="input-label">Knowledge source</p>
            <div className="grid grid-cols-3 gap-2 rounded-xl border border-white/[0.07] bg-black/40 p-1.5">
              {[
                { id: 'folder' as const, label: 'Folder', icon: FolderOpen },
                { id: 'upload' as const, label: 'Upload', icon: UploadCloud },
                { id: 'website' as const, label: 'Website', icon: Globe },
                { id: 'text' as const, label: 'Paste text', icon: FileText },
              ].map((source) => {
                const Icon = source.icon
                const selected = sourceType === source.id
                return (
                  <button
                    key={source.id}
                    type="button"
                    onClick={() => setSourceType(source.id)}
                    disabled={isBuilding}
                    aria-pressed={selected}
                    className={`flex items-center justify-center gap-1.5 rounded-lg px-1.5 py-2.5 text-[11px] font-medium transition-colors sm:gap-2 sm:px-2 sm:text-sm ${
                      selected
                        ? 'bg-white text-black shadow-sm'
                        : 'text-neutral-500 hover:bg-white/[0.05] hover:text-white'
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                    {source.label}
                  </button>
                )
              })}
            </div>

            {sourceType === 'folder' && (
              <div className="mt-4">
                <label htmlFor="document-folder" className="mb-2 block text-sm font-medium text-neutral-300">
                  Existing document folder
                </label>
                <input
                  id="document-folder"
                  type="text"
                  className="input-field"
                  placeholder="data/demo1/docs"
                  value={documentFolder}
                  onChange={(event) => setDocumentFolder(event.target.value)}
                  disabled={isBuilding}
                />
                <p className="mt-2 text-xs text-gray-500">Use an existing folder on the backend (PDF, CSV, TXT, or MD).</p>
              </div>
            )}

            {sourceType === 'upload' && (
              <div className="mt-4">
                <label
                  htmlFor="source-files"
                  className={`flex cursor-pointer flex-col items-center rounded-xl border border-dashed px-4 py-6 text-center transition-colors ${
                    isBuilding ? 'cursor-not-allowed opacity-50' : 'border-white/15 bg-white/[0.02] hover:border-white/30 hover:bg-white/[0.04]'
                  }`}
                >
                  <UploadCloud className="mb-2 h-6 w-6 text-neutral-300" />
                  <span className="text-sm font-medium text-white">Choose source documents</span>
                  <span className="mt-1 text-xs text-neutral-500">PDF, CSV, TXT, or MD · up to 20 MB total</span>
                </label>
                <input
                  id="source-files"
                  type="file"
                  accept=".pdf,.csv,.txt,.md"
                  multiple
                  className="sr-only"
                  disabled={isBuilding}
                  onChange={(event) => setUploadedFiles(Array.from(event.target.files ?? []))}
                />
                {uploadedFiles.length > 0 && (
                  <ul className="mt-3 space-y-2">
                    {uploadedFiles.map((file) => (
                      <li key={`${file.name}-${file.size}`} className="flex items-center gap-2 rounded-lg border border-white/[0.06] bg-white/[0.025] px-3 py-2 text-xs text-neutral-300">
                        <FileText className="h-4 w-4 shrink-0 text-neutral-500" />
                        <span className="min-w-0 flex-1 truncate">{file.name}</span>
                        <span className="shrink-0 text-neutral-600">{(file.size / 1024).toFixed(0)} KB</span>
                        <button
                          type="button"
                          className="rounded p-1 text-neutral-500 hover:bg-white/10 hover:text-white"
                          aria-label={`Remove ${file.name}`}
                          disabled={isBuilding}
                          onClick={() => setUploadedFiles((current) => current.filter((item) => item !== file))}
                        >
                          <XCircle className="h-4 w-4" />
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}

            {sourceType === 'website' && (
              <div className="mt-4">
                <label htmlFor="website-url" className="mb-2 block text-sm font-medium text-neutral-300">
                  Public website URL
                </label>
                <input
                  id="website-url"
                  type="url"
                  className="input-field"
                  placeholder="https://example.com/policies"
                  value={websiteUrl}
                  onChange={(event) => setWebsiteUrl(event.target.value)}
                  disabled={isBuilding}
                />
                <p className="mt-2 text-xs text-gray-500">ForgeAI extracts readable page text and saves a copy with this build. Public HTML and text pages only.</p>
              </div>
            )}

            {sourceType === 'text' && (
              <div className="mt-4 space-y-3">
                <div>
                  <label htmlFor="website-url-context" className="mb-2 block text-sm font-medium text-neutral-300">
                    Source website URL <span className="font-normal text-neutral-600">(optional)</span>
                  </label>
                  <input
                    id="website-url-context"
                    type="url"
                    className="input-field"
                    placeholder="https://example.com/policies"
                    value={websiteUrl}
                    onChange={(event) => setWebsiteUrl(event.target.value)}
                    disabled={isBuilding}
                  />
                </div>
                <div>
                  <label htmlFor="source-text" className="mb-2 block text-sm font-medium text-neutral-300">
                    Page or document text
                  </label>
                  <textarea
                    id="source-text"
                    className="input-field min-h-[180px] resize-y"
                    placeholder="Paste text you can access from the website or document..."
                    value={sourceText}
                    onChange={(event) => setSourceText(event.target.value)}
                    disabled={isBuilding}
                    maxLength={1024 * 1024}
                  />
                  <p className="mt-2 text-xs text-neutral-600">
                    Up to 1 MB. Paste content you are authorized to use; ForgeAI saves it with this build.
                  </p>
                </div>
              </div>
            )}
          </div>

          <div className="flex items-center gap-3 rounded-lg border border-white/[0.07] bg-white/[0.025] p-4">
            <label htmlFor="fast-mode" className="flex items-center gap-3 cursor-pointer">
              <input
                id="fast-mode"
                type="checkbox"
                checked={fastMode}
                onChange={(e) => setFastMode(e.target.checked)}
                disabled={isBuilding}
                className="h-4 w-4 rounded border-gray-600 bg-gray-700 text-blue-500 focus:ring-blue-500 focus:ring-offset-gray-900"
              />
              <div className="flex-1">
                <span className="flex items-center gap-2 font-medium text-white">
                  <Clock className="h-4 w-4 text-blue-400" />
                  Fast Mode
                  <span className="rounded-full bg-blue-950 px-2 py-0.5 text-xs text-blue-200">Demo</span>
                </span>
                <span className="mt-1 block text-sm text-gray-400">
                  Quick preliminary build with 20 evaluation cases and no optimization reruns. Runtime depends on the configured model and machine.
                </span>
              </div>
            </label>
          </div>

          <div>
            <p className="input-label">Start with an example</p>
            <div className="flex flex-wrap gap-2">
              {examples.map((example) => (
                <button
                  key={example.label}
                  type="button"
                  className="btn-secondary text-sm disabled:cursor-not-allowed disabled:opacity-50"
                  onClick={() => {
                    setBrief(example.brief)
                    setDocumentFolder(example.folder)
                    setSourceType('folder')
                  }}
                  disabled={isBuilding}
                >
                  <FileText className="mr-2 inline h-4 w-4" />
                  {example.label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex items-start gap-3 rounded-lg border border-gray-700 bg-gray-900/50 p-4">
            <span className="flex-1">
              <span className="flex items-center gap-2 font-medium text-white">
                {fastMode ? (
                  <>
                    <Clock className="h-4 w-4 text-blue-400" />
                    Fast Mode Build
                    <span className="rounded-full bg-blue-950 px-2 py-0.5 text-xs text-blue-200">Quick demo</span>
                  </>
                ) : (
                  <>
                    <ShieldCheck className="h-4 w-4 text-emerald-400" />
                    Full QA Build
                    <span className="rounded-full bg-emerald-950 px-2 py-0.5 text-xs text-emerald-200">Review mode</span>
                  </>
                )}
              </span>
              <span className="mt-1 block text-sm text-gray-400">
                {fastMode
                  ? 'Runs one preliminary evaluation pass on 20 representative cases, without optimization reruns. Suitable for demos and rapid iteration.'
                  : 'Runs 20+ source-grounded tests against the generated agent, judges its real answers, and applies up to 3 targeted optimization rounds. Full builds can take several minutes.'
                }
              </span>
            </span>
          </div>

          <div className="flex gap-3">
            <button
              onClick={startBuild}
              disabled={
                !brief.trim() ||
                (sourceType === 'folder' && !documentFolder.trim()) ||
                (sourceType === 'website' && !websiteUrl.trim()) ||
                (sourceType === 'text' && !sourceText.trim()) ||
                (sourceType === 'upload' && uploadedFiles.length === 0) ||
                isBuilding
              }
              className="btn-primary flex flex-1 items-center justify-center gap-2 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {isBuilding ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
              {isBuilding ? 'Building...' : fastMode ? 'Quick Build' : 'Full Build'}
            </button>
            {terminal && (
              <button onClick={resetBuild} className="btn-secondary flex items-center gap-2" title="Clear build result">
                <RotateCcw className="h-4 w-4" />
                Clear
              </button>
            )}
          </div>

          {buildError && <p role="alert" className="text-sm text-red-400">{buildError}</p>}
        </div>

        <div className="card space-y-5">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-semibold text-white">Build Progress</h3>
            {buildStatus && (
              <span className={`rounded-full px-3 py-1 text-xs font-medium ${
                buildStatus.status === 'completed'
                  ? 'bg-green-900 text-green-300'
                  : buildStatus.status === 'failed' || buildStatus.status === 'cancelled'
                    ? 'bg-red-900 text-red-300'
                    : 'bg-blue-900 text-blue-300'
              }`}>
                {buildStatus.status}
              </span>
            )}
          </div>

          {!buildStatus && !isBuilding && (
            <div className="rounded-xl border border-dashed border-gray-700 py-10 text-center text-gray-500">
              <Sparkles className="mx-auto mb-3 h-10 w-10 text-blue-400/70" />
              <p className="font-medium text-gray-300">Ready when you are</p>
              <p className="mt-1 text-sm">Add a brief or choose an example to get started.</p>
            </div>
          )}

          {buildStatus && (
            <>
              <div className="rounded-xl bg-gray-900/70 p-4">
                <div className="mb-3 flex items-center justify-between">
                  <span className="flex items-center gap-2 text-sm font-medium text-white">
                    {buildStatus.status === 'completed' ? (
                      <CheckCircle className="h-4 w-4 text-green-400" />
                    ) : buildStatus.status === 'failed' || buildStatus.status === 'cancelled' ? (
                      <XCircle className="h-4 w-4 text-red-400" />
                    ) : (
                      <Clock className="h-4 w-4 animate-pulse text-blue-400" />
                    )}
                    {buildStatus.current_stage ?? 'Waiting for build status'}
                  </span>
                  <span className="text-sm tabular-nums text-gray-400">{progress}%</span>
                </div>
                <div
                  className="h-2 overflow-hidden rounded-full bg-gray-700"
                  role="progressbar"
                  aria-valuenow={progress}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-label="Build progress"
                >
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-blue-600 to-cyan-400 transition-all duration-700"
                    style={{ width: `${progress}%` }}
                  />
                </div>
                {isBuilding && (
                  <p className="mt-3 text-xs text-gray-500">
                    The build continues in the background. You can follow each stage below.
                  </p>
                )}
              </div>

              <ol className="space-y-3">
                {stages.map((stage, index) => {
                  const done = buildStatus.status === 'completed' || progress >= stage.threshold
                  const active = !done && progress < stage.threshold &&
                    (index === 0 || progress >= stages[index - 1].threshold)
                  return (
                    <li key={stage.label} className={`flex items-center gap-3 text-sm ${
                      done ? 'text-green-300' : active ? 'text-white' : 'text-gray-500'
                    }`}>
                      {done ? (
                        <CheckCircle className="h-4 w-4 shrink-0" />
                      ) : active && isBuilding ? (
                        <Loader2 className="h-4 w-4 shrink-0 animate-spin text-blue-400" />
                      ) : (
                        <Circle className="h-4 w-4 shrink-0" />
                      )}
                      {stage.label}
                    </li>
                  )
                })}
              </ol>

              {buildStatus.document_folder && buildStatus.source_type !== 'folder' && (
                <div className="rounded-lg border border-white/[0.07] bg-white/[0.025] p-3">
                  <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-neutral-500">
                    Saved knowledge source
                  </p>
                  <p className="mt-1 break-all font-mono text-xs text-neutral-300">
                    {buildStatus.document_folder}
                  </p>
                  <p className="mt-1 text-xs text-neutral-600">
                    Use this folder path when chatting with the generated agent.
                  </p>
                </div>
              )}

              {buildStatus.error && (
                <div className="rounded-lg border border-red-700 bg-red-900/50 p-4">
                  <p className="text-sm text-red-300">{buildStatus.error}</p>
                </div>
              )}

              {buildStatus.result && (
                <div className="space-y-4 border-t border-gray-700 pt-4">
                  {buildStatus.fast_mode && (
                    <p className="text-xs text-yellow-300">
                      Fast Mode result: preliminary score from a reduced {buildStatus.result.total}-case evaluation.
                    </p>
                  )}
                  <div className="grid grid-cols-3 gap-3">
                    <div className="rounded-lg bg-gray-700 p-3 text-center">
                      <p className="text-2xl font-bold text-blue-400">
                        {(buildStatus.result.overall_score * 100).toFixed(0)}%
                      </p>
                      <p className="text-xs text-gray-400">Score</p>
                    </div>
                    <div className="rounded-lg bg-gray-700 p-3 text-center">
                      <p className="text-2xl font-bold text-green-400">
                        {buildStatus.result.passed}/{buildStatus.result.total}
                      </p>
                      <p className="text-xs text-gray-400">Passed</p>
                    </div>
                    <div className="rounded-lg bg-gray-700 p-3 text-center">
                      <p className="text-lg font-bold uppercase text-purple-400">
                        {buildStatus.result.confidence}
                      </p>
                      <p className="text-xs text-gray-400">Confidence</p>
                    </div>
                  </div>

                  <div className="rounded-lg bg-gray-700 p-4">
                    <h4 className="mb-2 font-semibold text-white">{buildStatus.result.agent_name}</h4>
                    <p className="text-sm text-gray-400">{buildStatus.result.agent_description}</p>
                  </div>

                  {(buildStatus.result.recommendations ?? []).length > 0 && (
                    <div className="rounded-lg bg-gray-700 p-4">
                      <h4 className="mb-2 font-semibold text-white">Recommendations</h4>
                      <ul className="space-y-1 text-sm text-gray-400">
                        {(buildStatus.result.recommendations ?? []).map((recommendation, index) => (
                          <li key={`${index}-${recommendation}`} className="flex gap-2">
                            <span>{index + 1}.</span>
                            <span>{recommendation}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {(buildStatus.result.remaining_failures ?? []).length > 0 && (
                    <div className="rounded-lg border border-yellow-700 bg-yellow-900/50 p-4">
                      <h4 className="mb-2 font-semibold text-yellow-300">Remaining Failures</h4>
                      <p className="text-sm text-yellow-200">
                        {(buildStatus.result.remaining_failures ?? []).join(', ')}
                      </p>
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}
