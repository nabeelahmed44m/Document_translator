export default function ProgressBar({ progress, message }) {
  return (
    <div className="progress-section">
      <div className="progress-header">
        <span className="progress-label">Translating…</span>
        <span className="progress-pct">{progress}%</span>
      </div>
      <div className="progress-bar-bg">
        <div className="progress-bar-fill" style={{ width: `${progress}%` }} />
      </div>
      <p className="progress-message">
        <span className="progress-spinner" />
        {message}
      </p>
    </div>
  )
}
