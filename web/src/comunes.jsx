import { useEffect, useState } from 'react'

export function Aviso({ tipo = 'info', children }) {
  if (!children) return null
  return <div className={`aviso aviso-${tipo}`} role={tipo === 'error' ? 'alert' : 'status'}>{children}</div>
}

export function Cargando({ texto = 'Cargando…' }) {
  return <p className="cargando" role="status"><span className="giro" aria-hidden="true" />{texto}</p>
}

export function Chip({ clase = 'gris', children }) {
  return <span className={`chip chip-${clase}`}>{children}</span>
}

export function Modal({ titulo, alCerrar, children, ancho }) {
  useEffect(() => {
    const k = e => { if (e.key === 'Escape') alCerrar() }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [alCerrar])
  return (
    <div className="fondo-modal" onMouseDown={e => { if (e.target === e.currentTarget) alCerrar() }}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={titulo} style={ancho ? { maxWidth: ancho } : null}>
        <div className="modal-cabeza"><h2>{titulo}</h2><button className="btn-icono" onClick={alCerrar} aria-label="Cerrar">×</button></div>
        {children}
      </div>
    </div>
  )
}

export function usaDatos(cargar, deps) {
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')
  const [n, setN] = useState(0)
  useEffect(() => {
    let vivo = true
    setError('')
    cargar().then(d => { if (vivo) setDatos(d) }).catch(e => { if (vivo) setError(e.message) })
    return () => { vivo = false }
  }, [...deps, n]) // eslint-disable-line
  return [datos, error, () => setN(x => x + 1), setDatos]
}

export function Campo({ etiqueta, ayuda, children, ancho }) {
  return (
    <label className="campo" style={ancho ? { gridColumn: `span ${ancho}` } : null}>
      <span className="etiqueta">{etiqueta}</span>
      {children}
      {ayuda && <small>{ayuda}</small>}
    </label>
  )
}

export function Descarga({ href, children, clase = 'btn sec' }) {
  return <a className={clase} href={href} download>{children}</a>
}

export function Periodo({ valor, cambia }) {
  const mover = n => {
    const [a, m] = valor.split('-').map(Number)
    const t = a * 12 + (m - 1) + n
    cambia(`${Math.floor(t / 12)}-${String(t % 12 + 1).padStart(2, '0')}`)
  }
  const MES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
  const [a, m] = valor.split('-')
  return (
    <div className="periodo-sel" role="group" aria-label="Periodo">
      <button className="btn sec chico" onClick={() => mover(-1)} aria-label="Mes anterior">‹</button>
      <b>{MES[+m - 1]} {a}</b>
      <button className="btn sec chico" onClick={() => mover(1)} aria-label="Mes siguiente">›</button>
    </div>
  )
}

export function Archivos({ alElegir, texto = 'Arrastra aquí los archivos o haz clic para elegirlos', acepta, multiple = true, ocupado }) {
  const [encima, setEncima] = useState(false)
  return (
    <label className={`soltar ${encima ? 'encima' : ''}`} onDragOver={e => { e.preventDefault(); setEncima(true) }}
           onDragLeave={() => setEncima(false)}
           onDrop={e => { e.preventDefault(); setEncima(false); if (e.dataTransfer.files.length) alElegir([...e.dataTransfer.files]) }}>
      <input type="file" multiple={multiple} accept={acepta} disabled={ocupado}
             onChange={e => { if (e.target.files.length) alElegir([...e.target.files]); e.target.value = '' }} />
      <span>{ocupado ? 'Subiendo…' : texto}</span>
    </label>
  )
}

export function Kpi({ n, texto, clase = '', href }) {
  const C = href ? 'a' : 'div'
  return <C className={`kpi ${clase}`} href={href}><span className="n">{n}</span>{texto}</C>
}

