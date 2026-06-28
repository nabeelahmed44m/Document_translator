const FORMATS = [
  { fmt: 'pdf',  icon: '📄', label: 'PDF',  ext: '.pdf' },
  { fmt: 'docx', icon: '📝', label: 'Word', ext: '.docx' },
  { fmt: 'txt',  icon: '📃', label: 'Text', ext: '.txt' },
]

export default function DownloadSection({ onDownload }) {
  return (
    <div className="download-section">
      <h3>✅ Translation ready — download your file</h3>
      <div className="download-buttons">
        {FORMATS.map(({ fmt, icon, label, ext }) => (
          <button key={fmt} className="dl-btn" onClick={() => onDownload(fmt)}>
            <span className="dl-icon">{icon}</span>
            <span>{label}</span>
            <span className="dl-ext">{ext}</span>
          </button>
        ))}
      </div>
    </div>
  )
}
