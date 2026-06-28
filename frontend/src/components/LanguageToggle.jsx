const LABELS = { de: 'Deutsch 🇩🇪', en: 'English 🇬🇧' }

export default function LanguageToggle({ langs, setLangs, disabled }) {
  const swap = () =>
    setLangs((prev) => ({ source: prev.target, target: prev.source }))

  return (
    <div className="lang-toggle">
      <span className={`lang-pill active`}>{LABELS[langs.source]}</span>
      <button className="swap-btn" onClick={swap} disabled={disabled} title="Swap languages">
        ⇄
      </button>
      <span className={`lang-pill active`}>{LABELS[langs.target]}</span>
    </div>
  )
}
