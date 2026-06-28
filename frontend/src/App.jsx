import { useEffect, useRef, useState } from 'react'
import axios from 'axios'
import FileUpload from './components/FileUpload'
import LanguageToggle from './components/LanguageToggle'
import ProgressBar from './components/ProgressBar'
import DownloadSection from './components/DownloadSection'

const API = 'http://localhost:8000'

export default function App() {
  const [file, setFile] = useState(null)
  const [langs, setLangs] = useState({ source: 'de', target: 'en' })
  const [phase, setPhase] = useState('idle') // idle | translating | done | error
  const [jobId, setJobId] = useState(null)
  const [jobStatus, setJobStatus] = useState(null)
  const pollRef = useRef(null)

  const clearPoll = () => {
    if (pollRef.current) clearInterval(pollRef.current)
  }

  const handleTranslate = async () => {
    if (!file) return
    setPhase('translating')
    setJobStatus({ progress: 0, message: 'Uploading file…' })

    const form = new FormData()
    form.append('file', file)
    form.append('source_lang', langs.source)
    form.append('target_lang', langs.target)

    try {
      const { data } = await axios.post(`${API}/translate`, form)
      const id = data.job_id
      setJobId(id)

      pollRef.current = setInterval(async () => {
        try {
          const { data: s } = await axios.get(`${API}/status/${id}`)
          setJobStatus(s)
          if (s.status === 'completed') {
            clearPoll()
            setPhase('done')
          } else if (s.status === 'error') {
            clearPoll()
            setPhase('error')
          }
        } catch {
          // keep polling on transient network errors
        }
      }, 2000)
    } catch (err) {
      setJobStatus({ message: err.response?.data?.detail || err.message })
      setPhase('error')
    }
  }

  const handleDownload = (fmt) => {
    window.open(`${API}/download/${jobId}/${fmt}`, '_blank')
  }

  const handleReset = () => {
    clearPoll()
    setFile(null)
    setJobId(null)
    setJobStatus(null)
    setPhase('idle')
  }

  useEffect(() => () => clearPoll(), [])

  return (
    <div className="app">
      <header className="app-header">
        <h1>Document Translator</h1>
        <p>Free · Offline · Private — powered by Helsinki-NLP</p>
      </header>

      <main>
        <LanguageToggle langs={langs} setLangs={setLangs} disabled={phase === 'translating'} />

        <FileUpload file={file} setFile={setFile} disabled={phase === 'translating'} />

        {phase !== 'translating' && phase !== 'done' && (
          <button
            className="translate-btn"
            onClick={handleTranslate}
            disabled={!file || phase === 'translating'}
          >
            Translate
          </button>
        )}

        {phase === 'translating' && jobStatus && (
          <ProgressBar progress={jobStatus.progress ?? 0} message={jobStatus.message ?? ''} />
        )}

        {phase === 'done' && (
          <>
            <DownloadSection onDownload={handleDownload} />
            <button className="reset-btn" onClick={handleReset}>
              ← Translate another document
            </button>
          </>
        )}

        {phase === 'error' && (
          <div className="error-box">
            <p>Error: {jobStatus?.message || 'Something went wrong'}</p>
            <button className="reset-btn" onClick={handleReset}>Try again</button>
          </div>
        )}

        <div className="note">
          First run downloads Helsinki-NLP translation models (~300 MB each) and EasyOCR models
          (~100 MB). Subsequent runs are instant. Everything stays on your machine — no data leaves.
        </div>
      </main>
    </div>
  )
}
