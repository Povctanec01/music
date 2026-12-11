import { useState } from 'react'
import { createPortal } from 'react-dom'
import { editUpcoming, type PlaybackQueue } from './playbackQueue'
import { TrackArt } from './TrackArt'

export function QueuePanel({ queue, shuffle, onChange }: { queue: PlaybackQueue; shuffle: boolean; onChange: (queue: PlaybackQueue) => void }) {
  const [open, setOpen] = useState(false)
  const [dragged, setDragged] = useState<number | null>(null)
  const upcoming = queue.entries.slice(queue.index + 1)
  return <><button type="button" className="player-btn player-btn-icon" aria-label="Очередь воспроизведения" title="Очередь" onClick={() => setOpen(true)}>☷</button>{open && createPortal(<div className="account-overlay"><section className="share-dialog queue-dialog" role="dialog" aria-modal="true" aria-label="Очередь воспроизведения" onKeyDown={e => { if (e.key === 'Escape') setOpen(false) }}>
    <div className="section-heading"><h2>Очередь воспроизведения</h2><button className="btn" onClick={() => setOpen(false)}>Закрыть</button></div>
    <p>Сейчас: <strong>{queue.entries[queue.index]?.title}</strong></p><p className="subtitle">{shuffle ? 'В случайном режиме сначала играют треки, добавленные следующими или упорядоченные вручную. Остальные — предложения.' : 'Треки играют в указанном порядке.'} Перетаскивайте строки или используйте стрелки.</p>
    {!upcoming.length && <p>Очередь пуста{shuffle ? '. Далее — случайный трек из текущей подборки.' : '.'}</p>}
    <ol className="queue-list">{upcoming.map((track, offset) => { const index = queue.index + 1 + offset; return <li key={`${index}:${track.id}`} draggable onDragStart={() => setDragged(index)} onDragEnd={() => setDragged(null)} onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); if (dragged !== null) onChange(editUpcoming(queue, dragged, index)); setDragged(null) }}><div className="queue-art"><TrackArt track={track} /></div><div className="queue-title"><strong>{track.title}</strong><small>{track.artist}{track.playNext ? ' • По очереди' : ''}</small></div><div className="actions"><button className="btn" disabled={!offset} aria-label={`Выше: ${track.title}`} onClick={() => onChange(editUpcoming(queue,index,index-1))}>↑</button><button className="btn" disabled={offset === upcoming.length-1} aria-label={`Ниже: ${track.title}`} onClick={() => onChange(editUpcoming(queue,index,index+1))}>↓</button><button className="btn" aria-label={`Убрать из очереди: ${track.title}`} onClick={() => onChange(editUpcoming(queue,index))}>×</button></div></li> })}</ol>
  </section></div>, document.body)}</>
}
