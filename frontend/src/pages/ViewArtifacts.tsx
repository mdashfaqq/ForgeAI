import { useState, useEffect } from 'react'
import { FolderOpen, FileText, Clock, ChevronDown, ChevronRight } from 'lucide-react'
import axios from 'axios'

interface Artifact {
  name: string
  path: string
  modified: string
}

interface ArtifactFile {
  name: string
  path: string
  size: number
}

export default function ViewArtifacts() {
  const [artifacts, setArtifacts] = useState<Artifact[]>([])
  const [selectedArtifact, setSelectedArtifact] = useState<Artifact | null>(null)
  const [files, setFiles] = useState<ArtifactFile[]>([])
  const [selectedFile, setSelectedFile] = useState<ArtifactFile | null>(null)
  const [fileContent, setFileContent] = useState<any>(null)
  const [expandedRuns, setExpandedRuns] = useState<Set<string>>(new Set())

  useEffect(() => {
    loadArtifacts()
  }, [])

  const loadArtifacts = async () => {
    try {
      const response = await axios.get('/api/artifacts')
      setArtifacts(response.data.artifacts)
    } catch (error) {
      console.error('Failed to load artifacts:', error)
    }
  }

  const loadFiles = async (artifact: Artifact) => {
    try {
      const response = await axios.get(`/api/artifacts/${encodeURIComponent(artifact.name)}`)
      setFiles(response.data.files)
      setSelectedArtifact(artifact)
      setSelectedFile(null)
      setFileContent(null)
    } catch (error) {
      console.error('Failed to load files:', error)
    }
  }

  const loadFileContent = async (file: ArtifactFile) => {
    try {
      const response = await axios.get(
        `/api/artifacts/${encodeURIComponent(selectedArtifact!.name)}/${encodeURIComponent(file.name)}`
      )
      setFileContent(response.data)
      setSelectedFile(file)
    } catch (error) {
      console.error('Failed to load file content:', error)
    }
  }

  const toggleExpand = (artifactName: string) => {
    const newExpanded = new Set(expandedRuns)
    if (newExpanded.has(artifactName)) {
      newExpanded.delete(artifactName)
    } else {
      newExpanded.add(artifactName)
    }
    setExpandedRuns(newExpanded)
  }

  const formatFileSize = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  }

  const formatDate = (dateString: string) => {
    return new Date(dateString).toLocaleString()
  }

  return (
    <div className="space-y-6">
      <div className="mb-1">
        <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.22em] text-neutral-600">Build library</p>
        <h2 className="text-[28px] font-semibold tracking-[-0.035em] text-white">View Artifacts</h2>
        <p className="mt-1.5 text-sm text-neutral-500">Browse generated agent artifacts and reports.</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Artifact List */}
        <div className="card space-y-2">
          <h3 className="text-lg font-semibold text-white mb-4">Build Runs</h3>

          {artifacts.length === 0 && (
            <p className="text-gray-500 text-center py-8">No artifacts found</p>
          )}

          {artifacts.map((artifact) => (
            <div key={artifact.name} className="space-y-1">
              <button
                onClick={() => {
                  toggleExpand(artifact.name)
                  if (!expandedRuns.has(artifact.name)) {
                    loadFiles(artifact)
                  }
                }}
                className="w-full flex items-center justify-between p-3 rounded-lg hover:bg-gray-700 transition-colors text-left"
              >
                <div className="flex items-center gap-2">
                  {expandedRuns.has(artifact.name) ? (
                    <ChevronDown className="w-4 h-4 text-gray-400" />
                  ) : (
                    <ChevronRight className="w-4 h-4 text-gray-400" />
                  )}
                  <FolderOpen className="w-4 h-4 text-blue-500" />
                  <span className="flex flex-col items-start">
                    <span className="text-white text-sm">{artifact.name}</span>
                    <span className="text-xs text-gray-500">{formatDate(artifact.modified)}</span>
                  </span>
                </div>
                <Clock className="w-4 h-4 text-gray-500" />
              </button>

              {expandedRuns.has(artifact.name) && selectedArtifact?.name === artifact.name && (
                <div className="ml-6 space-y-1 border-l border-gray-700 pl-2">
                  {files.map((file) => (
                    <button
                      key={file.name}
                      onClick={() => loadFileContent(file)}
                      className={`w-full flex items-center gap-2 p-2 rounded hover:bg-gray-700 transition-colors text-left ${
                        selectedFile?.name === file.name ? 'bg-blue-600' : ''
                      }`}
                    >
                      <FileText className="w-4 h-4 text-gray-400" />
                      <span className="text-white text-sm">{file.name}</span>
                      <span className="text-gray-500 text-xs ml-auto">
                        {formatFileSize(file.size)}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>

        {/* File Content */}
        <div className="card lg:col-span-2">
          <h3 className="text-lg font-semibold text-white mb-4">File Content</h3>

          {!selectedFile && (
            <div className="text-center py-12 text-gray-500">
              <FileText className="w-16 h-16 mx-auto mb-4 opacity-50" />
              <p className="text-lg">Select a file to view</p>
              <p className="text-sm">Choose a file from the artifact list</p>
            </div>
          )}

          {selectedFile && !fileContent && (
            <div className="text-center py-12">
              <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-500 mx-auto" />
              <p className="text-gray-400 mt-4">Loading...</p>
            </div>
          )}

          {selectedFile && fileContent && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <FileText className="w-5 h-5 text-blue-500" />
                  <span className="text-white font-medium">{selectedFile.name}</span>
                </div>
                <span className="text-gray-500 text-sm">{formatFileSize(selectedFile.size)}</span>
              </div>

              {fileContent.type === 'json' && (
                <pre className="bg-gray-900 rounded-lg p-4 overflow-x-auto text-sm text-gray-300">
                  {JSON.stringify(fileContent.content, null, 2)}
                </pre>
              )}

              {fileContent.type === 'text' && (
                <pre className="bg-gray-900 rounded-lg p-4 overflow-x-auto text-sm text-gray-300 whitespace-pre-wrap">
                  {fileContent.content}
                </pre>
              )}

              {fileContent.type === 'binary' && (
                <div className="bg-gray-900 rounded-lg p-4 text-center text-gray-400">
                  <p>Binary file</p>
                  <p className="text-sm">{formatFileSize(fileContent.size)}</p>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
