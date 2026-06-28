import { useRef, useState } from 'react'

const FILE_ICONS = {
  pdf: '📄', docx: '📝', txt: '📃',
  png: '🖼️', jpg: '🖼️', jpeg: '🖼️', bmp: '🖼️', tiff: '🖼️', webp: '🖼️',
}

function fmt(bytes) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

export default function FileUpload({ file, setFile, disabled }) {
  const inputRef = useRef(null)
  const [dragOver, setDragOver] = useState(false)

  const accept = (f) => {
    if (f) setFile(f)
  }

  const onDrop = (e) => {
    e.preventDefault()
    setDragOver(false)
    if (!disabled) accept(e.dataTransfer.files[0])
  }

  const ext = file ? file.name.split('.').pop().toLowerCase() : null

  if (file) {
    return (
      <div className="file-info">
        <span className="file-icon">{FILE_ICONS[ext] ?? '📁'}</span>
        <span className="file-name">{file.name}</span>
        <span className="file-size">{fmt(file.size)}</span>
        {!disabled && (
          <button className="file-remove" onClick={() => setFile(null)} title="Remove file">✕</button>
        )}
      </div>
    )
  }

  return (
    <div
      className={`upload-zone${dragOver ? ' drag-over' : ''}${disabled ? ' disabled' : ''}`}
      onDragOver={(e) => { e.preventDefault(); if (!disabled) setDragOver(true) }}
      onDragLeave={() => setDragOver(false)}
      onDrop={onDrop}
    >
      <input
        ref={inputRef}
        type="file"
        accept=".pdf,.docx,.txt,.png,.jpg,.jpeg,.bmp,.tiff,.webp"
        disabled={disabled}
        onChange={(e) => accept(e.target.files[0])}
      />
      <div className="upload-icon">📂</div>
      <h3>Drop your document here</h3>
      <p>or click to browse — PDF, DOCX, TXT, PNG, JPG</p>
    </div>
  )
}
