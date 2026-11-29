import { useState, useRef, useEffect } from 'react'
import { Send, Bot, User, Trash2, RefreshCw, CheckCircle, AlertCircle } from 'lucide-react'
import axios from 'axios'

interface Message {
  role: 'user' | 'assistant'
  content: string
}

interface StoredChatState {
  selectedBuildId: string
  histories: Record<string, Message[]>
}

interface BuildOption {
  build_id: string
  created_at: string
  agent_name: string
  agent_path: string
  document_folder: string
}

const CHAT_STORAGE_KEY = 'forgeai.chatState'

function readChatState(): StoredChatState {
  try {
    const stored = localStorage.getItem(CHAT_STORAGE_KEY)
    if (!stored) return { selectedBuildId: '', histories: {} }

    const parsed = JSON.parse(stored) as Partial<StoredChatState>
    const histories = Object.fromEntries(
      Object.entries(parsed.histories ?? {}).map(([buildId, messages]) => [
        buildId,
        Array.isArray(messages)
          ? messages.filter(
              (message): message is Message =>
                Boolean(message) &&
                (message.role === 'user' || message.role === 'assistant') &&
                typeof message.content === 'string'
            )
          : [],
      ])
    )
    return {
      selectedBuildId:
        typeof parsed.selectedBuildId === 'string' ? parsed.selectedBuildId : '',
      histories,
    }
  } catch (error) {
    console.warn('Could not restore chat history:', error)
    localStorage.removeItem(CHAT_STORAGE_KEY)
    return { selectedBuildId: '', histories: {} }
  }
}

function readChatHistory(buildId: string): Message[] {
  return readChatState().histories[buildId] ?? []
}

export default function ChatAgent() {
  const [agentPath, setAgentPath] = useState('')
  const [documentFolder, setDocumentFolder] = useState('')
  const [builds, setBuilds] = useState<BuildOption[]>([])
  const [selectedBuildId, setSelectedBuildId] = useState(
    () => readChatState().selectedBuildId
  )
  const [isLoadingBuilds, setIsLoadingBuilds] = useState(true)
  const [setupError, setSetupError] = useState('')
  const [message, setMessage] = useState('')
  const [messages, setMessages] = useState<Message[]>(
    () => readChatHistory(readChatState().selectedBuildId)
  )
  const [isLoading, setIsLoading] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    scrollToBottom()
  }, [messages])

  useEffect(() => {
    if (!selectedBuildId) return

    try {
      const stored = readChatState()
      localStorage.setItem(CHAT_STORAGE_KEY, JSON.stringify({
        selectedBuildId,
        histories: {
          ...stored.histories,
          [selectedBuildId]: messages,
        },
      } satisfies StoredChatState))
    } catch (error) {
      console.error('Could not save chat history:', error)
    }
  }, [selectedBuildId, messages])

  const loadBuilds = async () => {
    setIsLoadingBuilds(true)
    setSetupError('')
    try {
      const response = await axios.get('/api/builds')
      const completedBuilds = (response.data.builds as Array<{
        build_id: string
        status: string
        created_at?: string
        document_folder?: string | null
        result?: { agent_name?: string; agent_path?: string; document_folder?: string }
      }>)
        .filter((build) =>
          build.status === 'completed' &&
          Boolean(build.result?.document_folder || build.document_folder)
        )
      const buildsNeedingAgentPath = completedBuilds.filter((build) => !build.result?.agent_path)
      const artifactPathsByAgent = new Map<string, string>()

      if (buildsNeedingAgentPath.length > 0) {
        const artifactsResponse = await axios.get('/api/artifacts')
        const artifactRuns = (artifactsResponse.data.artifacts as Array<{ name: string }>)
          .filter((artifact) => artifact.name.startsWith('run_'))

        await Promise.all(artifactRuns.map(async (artifact) => {
          try {
            const filesResponse = await axios.get(`/api/artifacts/${encodeURIComponent(artifact.name)}`)
            const agentFile = (filesResponse.data.files as Array<{ name: string; path: string }>)
              .find((file) => file.name === 'agent_definition.json')
            if (!agentFile) return

            const contentResponse = await axios.get(
              `/api/artifacts/${encodeURIComponent(artifact.name)}/agent_definition.json`
            )
            const agentName = contentResponse.data.content?.name
            if (agentName && !artifactPathsByAgent.has(agentName)) {
              artifactPathsByAgent.set(agentName, agentFile.path)
            }
          } catch (error) {
            console.warn(`Could not inspect artifacts for ${artifact.name}:`, error)
          }
        }))
      }

      const availableBuilds = completedBuilds
        .map((build) => ({
          build_id: build.build_id,
          created_at: build.created_at ?? '',
          agent_name: build.result?.agent_name ?? 'Generated agent',
          agent_path: build.result?.agent_path ?? artifactPathsByAgent.get(build.result?.agent_name ?? '') ?? '',
          document_folder: build.result?.document_folder ?? build.document_folder ?? '',
        }))
        .filter((build) => Boolean(build.agent_path))

      setBuilds(availableBuilds)
      if (availableBuilds.length === 0) {
        setSelectedBuildId('')
        setAgentPath('')
        setDocumentFolder('')
        setSetupError('No completed build with an available source was found. Complete a build first, or enter the agent and source paths below.')
        return
      }

      const preferredBuild =
        availableBuilds.find((build) => build.build_id === selectedBuildId) ?? availableBuilds[0]
      setSelectedBuildId(preferredBuild.build_id)
      setAgentPath(preferredBuild.agent_path)
      setDocumentFolder(preferredBuild.document_folder)
      setMessages(readChatHistory(preferredBuild.build_id))
    } catch (error) {
      console.error('Failed to load completed builds:', error)
      setSetupError(
        axios.isAxiosError(error)
          ? String(error.response?.data?.detail ?? error.message)
          : 'Could not load completed builds.'
      )
    } finally {
      setIsLoadingBuilds(false)
    }
  }

  useEffect(() => {
    void loadBuilds()
  }, [])

  const selectBuild = (buildId: string) => {
    const build = builds.find((item) => item.build_id === buildId)
    setSelectedBuildId(buildId)
    if (build) {
      setAgentPath(build.agent_path)
      setDocumentFolder(build.document_folder)
      setSetupError('')
    }
    setMessages(readChatHistory(buildId))
  }

  const canChat = Boolean(agentPath.trim() && documentFolder.trim())

  const sendMessage = async () => {
    if (!message.trim() || !canChat || isLoading) return

    const userMessage: Message = { role: 'user', content: message }
    setMessages((prev) => [...prev, userMessage])
    setMessage('')
    setIsLoading(true)

    try {
      const response = await axios.post('/api/chat', {
        agent_path: agentPath,
        document_folder: documentFolder,
        message: userMessage.content,
      })

      const assistantMessage: Message = {
        role: 'assistant',
        content: response.data.response,
      }
      setMessages((prev) => [...prev, assistantMessage])
    } catch (error) {
      console.error('Chat failed:', error)
      const detail = axios.isAxiosError(error)
        ? String(error.response?.data?.detail ?? error.message)
        : 'An unexpected error occurred.'
      const errorMessage: Message = {
        role: 'assistant',
        content: `Could not get a response: ${detail}`,
      }
      setMessages((prev) => [...prev, errorMessage])
    } finally {
      setIsLoading(false)
    }
  }

  const clearChat = () => {
    setMessages([])
  }

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      sendMessage()
    }
  }

  return (
    <div className="space-y-6">
      <div className="mb-1">
        <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.22em] text-neutral-600">Agent workspace</p>
        <h2 className="text-[28px] font-semibold tracking-[-0.035em] text-white">Chat with Agent</h2>
        <p className="mt-1.5 text-sm text-neutral-500">Interact with your generated AI agent.</p>
      </div>

      {/* Configuration */}
      <div className="card space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="min-w-[220px] flex-1">
            <label htmlFor="completed-build" className="input-label">Use a completed build</label>
            <select
              id="completed-build"
              className="input-field"
              value={selectedBuildId}
              onChange={(event) => selectBuild(event.target.value)}
              disabled={isLoadingBuilds || builds.length === 0}
            >
              {builds.length === 0 && <option value="">No completed agents found</option>}
              {builds.map((build) => (
                <option key={build.build_id} value={build.build_id}>
                  {build.agent_name} · {new Date(build.created_at).toLocaleString()}
                </option>
              ))}
            </select>
          </div>
          <button
            type="button"
            className="btn-secondary flex items-center gap-2"
            onClick={() => void loadBuilds()}
            disabled={isLoadingBuilds}
          >
            <RefreshCw className={`h-4 w-4 ${isLoadingBuilds ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div>
          <label htmlFor="agent-path" className="input-label">Agent definition path</label>
          <input
            id="agent-path"
            type="text"
            className="input-field"
            placeholder="Select a completed build above"
            value={agentPath}
            onChange={(e) => setAgentPath(e.target.value)}
          />
        </div>
        <div>
          <label htmlFor="chat-document-folder" className="input-label">Document folder</label>
          <input
            id="chat-document-folder"
            type="text"
            className="input-field"
            placeholder="Selected build's saved source folder"
            value={documentFolder}
            onChange={(e) => setDocumentFolder(e.target.value)}
          />
        </div>
      </div>
        {canChat && (
          <p className="flex items-center gap-2 text-sm text-green-400" role="status">
            <CheckCircle className="h-4 w-4" />
            Agent ready. You can ask a question.
          </p>
        )}
        {setupError && (
          <p className="flex items-start gap-2 text-sm text-amber-300" role="status">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            {setupError}
          </p>
        )}
      </div>

      {/* Chat Interface */}
      <div className="card flex flex-col h-[600px]">
        {/* Messages */}
        <div className="flex-1 overflow-y-auto space-y-4 mb-4">
          {messages.length === 0 && (
            <div className="text-center py-12 text-gray-500">
              <Bot className="w-16 h-16 mx-auto mb-4 opacity-50" />
              <p className="text-lg">Start a conversation</p>
              <p className="text-sm">
                {canChat ? 'Ask a question about your source documents.' : 'Select a completed build above to connect its agent and source documents.'}
              </p>
            </div>
          )}

          {messages.map((msg, index) => (
            <div
              key={index}
              className={`flex gap-3 ${
                msg.role === 'user' ? 'justify-end' : 'justify-start'
              }`}
            >
              {msg.role === 'assistant' && (
                <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full border border-white/15 bg-black text-neutral-100 shadow-[0_0_18px_rgba(255,255,255,0.06)]">
                  <Bot className="h-5 w-5" strokeWidth={1.7} />
                </div>
              )}
              <div
                className={`max-w-[70%] rounded-lg p-4 ${
                  msg.role === 'user'
                    ? 'bg-blue-600 text-white'
                    : 'bg-gray-700 text-gray-100'
                }`}
              >
                <p className="whitespace-pre-wrap">{msg.content}</p>
              </div>
              {msg.role === 'user' && (
                <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full border border-white/10 bg-[#0b0b0b] text-neutral-300">
                  <User className="h-5 w-5" strokeWidth={1.7} />
                </div>
              )}
            </div>
          ))}

          {isLoading && (
            <div className="flex gap-3 justify-start">
              <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full border border-white/15 bg-black text-neutral-100 shadow-[0_0_18px_rgba(255,255,255,0.06)]">
                <Bot className="h-5 w-5 animate-pulse" strokeWidth={1.7} />
              </div>
              <div className="bg-gray-700 rounded-lg p-4">
                <div className="flex gap-1">
                  <div className="w-2 h-2 bg-gray-500 rounded-full animate-bounce" />
                  <div className="w-2 h-2 bg-gray-500 rounded-full animate-bounce delay-100" />
                  <div className="w-2 h-2 bg-gray-500 rounded-full animate-bounce delay-200" />
                </div>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Input */}
        <div className="flex gap-2">
          <input
            type="text"
            className="input-field flex-1"
            placeholder="Ask a question..."
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            onKeyPress={handleKeyPress}
            disabled={isLoading}
          />
          <button
            onClick={sendMessage}
            disabled={!message.trim() || !canChat || isLoading}
            className="btn-primary"
            title={!canChat ? 'Select a completed build before sending' : 'Send message'}
          >
            <Send className="w-4 h-4" />
          </button>
          <button
            onClick={clearChat}
            disabled={messages.length === 0}
            className="btn-secondary"
          >
            <Trash2 className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  )
}
