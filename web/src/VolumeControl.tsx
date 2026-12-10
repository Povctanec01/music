import { useState } from 'react'

export function VolumeControl({ value, onChange, label = 'Громкость' }: { value: number; onChange: (value: number) => void; label?: string }) {
  const [draft, setDraft] = useState<string | null>(null)
  const percent = Math.round(value * 1000) / 10
  function change(percentValue: number) {
    if (Number.isFinite(percentValue)) onChange(Math.max(0, Math.min(100, percentValue)) / 100)
  }
  return <div className="precise-volume" role="group" aria-label={label}>
    <span aria-hidden="true">🔊</span>
    <button type="button" title="Тише на 0,1%" aria-label={`${label}: тише на 0,1%`} onClick={() => change(percent - 0.1)}>−</button>
    <input type="range" min={0} max={1} step={0.001} value={value} onChange={event => onChange(Number(event.target.value))} aria-label={`${label}: ползунок`} />
    <button type="button" title="Громче на 0,1%" aria-label={`${label}: громче на 0,1%`} onClick={() => change(percent + 0.1)}>+</button>
    <label className="volume-number"><input type="number" min={0} max={100} step={0.1} value={draft ?? percent} aria-label={`${label}, %`} onChange={event => {
      setDraft(event.target.value)
      if (event.target.value.trim()) change(event.target.valueAsNumber)
    }} onBlur={() => setDraft(null)} onKeyDown={event => { if (event.key === 'Enter') event.currentTarget.blur() }} />%</label>
  </div>
}
