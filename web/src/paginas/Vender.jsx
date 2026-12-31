import { useEffect, useRef, useState } from 'react'
import { UNIDAD, cant, get, pesos, post, wa } from '../api.js'
import { Aviso, Campo, Modal } from '../comunes.jsx'

const BILLETES = [20, 50, 100, 200, 500, 1000]

export function AbrirCaja({ alAbrir }) {
  const [fondo, setFondo] = useState('')
  const [error, setError] = useState('')
  const abre = async e => {
    e.preventDefault()
    try { await post('/api/turnos', { fondo: +fondo || 0 }); alAbrir() } catch (err) { setError(err.message) }
  }
  return (
    <form className="tarjeta forma" onSubmit={abre} style={{ maxWidth: 440, margin: '3rem auto' }}>
      <h2>Abrir caja</h2>
      <p className="nota">Cuenta el dinero con el que empiezas (el fondo o cambio). Al cerrar se compara con lo que debe haber.</p>
      <Campo etiqueta="Fondo de caja"><input type="number" min="0" step="0.5" inputMode="decimal" value={fondo} onChange={e => setFondo(e.target.value)} autoFocus /></Campo>
      <Aviso tipo="error">{error}</Aviso>
      <button className="btn grande">Abrir caja</button>
    </form>
  )
}

function Autorizacion({ que, alListo, alCerrar }) {
  const [f, setF] = useState({ correo: '', contrasena: '' })
  return (
    <Modal titulo="Necesita autorización" alCerrar={alCerrar}>
      <p>{que}. El dueño o el encargado escribe aquí su correo y contraseña.</p>
      <form className="forma" onSubmit={e => { e.preventDefault(); alListo(f) }}>
        <Campo etiqueta="Correo"><input type="email" value={f.correo} onChange={e => setF({ ...f, correo: e.target.value })} required autoComplete="off" /></Campo>
        <Campo etiqueta="Contraseña"><input type="password" value={f.contrasena} onChange={e => setF({ ...f, contrasena: e.target.value })} required autoComplete="off" /></Campo>
        <div className="botones"><button className="btn">Autorizar</button><button type="button" className="btn sec" onClick={alCerrar}>Cancelar</button></div>
      </form>
    </Modal>
  )
}

function Ticket({ venta }) {
  if (!venta) return null
  return (
    <div className="ticket-imp" aria-hidden="true">
      <b>{venta.negocio.nombre}</b>
      {venta.negocio.direccion && <div>{venta.negocio.direccion}</div>}
      {venta.negocio.telefono && <div>Tel. {venta.negocio.telefono}</div>}
      <div>Folio {venta.folio} · {new Date(venta.momento).toLocaleString('es-MX')}</div>
      <hr />
      {venta.lineas.map((l, i) => <div key={i} className="tl"><span>{l.cantidad} × {l.nombre}</span><span>{pesos(l.importe)}</span></div>)}
      <hr />
      {venta.descuento > 0 && <div className="tl"><span>Descuento</span><span>-{pesos(venta.descuento)}</span></div>}
      <div className="tl"><b>Total</b><b>{pesos(venta.total)}</b></div>
      {venta.efectivo > 0 && <div className="tl"><span>Efectivo</span><span>{pesos(venta.efectivo)}</span></div>}
      {venta.tarjeta > 0 && <div className="tl"><span>Tarjeta</span><span>{pesos(venta.tarjeta)}</span></div>}
      {venta.transferencia > 0 && <div className="tl"><span>Transferencia</span><span>{pesos(venta.transferencia)}</span></div>}
      {venta.fiado > 0 && <div className="tl"><span>A cuenta de {venta.cliente}</span><span>{pesos(venta.fiado)}</span></div>}
      {venta.cambio > 0 && <div className="tl"><span>Cambio</span><span>{pesos(venta.cambio)}</span></div>}
      <hr /><div>{venta.negocio.mensaje_ticket}</div><div>Atendió: {venta.cajero}</div>
    </div>
  )
}

function textoTicket(v) {
  return [`*${v.negocio.nombre}*`, `Folio ${v.folio}`, ...v.lineas.map(l => `${l.cantidad} × ${l.nombre}: ${pesos(l.importe)}`),
    v.descuento > 0 ? `Descuento: -${pesos(v.descuento)}` : '', `*Total: ${pesos(v.total)}*`, v.negocio.mensaje_ticket].filter(Boolean).join('\n')
}

function Cobrar({ total, clientes, cliente, setCliente, alCobrar, alCerrar }) {
  const [pg, setPg] = useState({ efectivo: '', tarjeta: '', transferencia: '', fiado: '' })
  const num = k => +pg[k] || 0
  const otros = num('tarjeta') + num('transferencia') + num('fiado')
  const pagado = num('efectivo') + otros
  const falta = Math.max(Math.round((total - pagado) * 100) / 100, 0)
  const cambio = Math.max(Math.round((pagado - total) * 100) / 100, 0)
  const cl = clientes.find(c => c.id === cliente)
  const todo = k => setPg({ efectivo: '', tarjeta: '', transferencia: '', fiado: '', [k]: String(total) })
  return (
    <Modal titulo={`Cobrar ${pesos(total)}`} alCerrar={alCerrar} ancho={560}>
      <div className="pagos-rapidos">
        <span className="etiqueta">Efectivo</span>
        <div className="botones">{[total, ...BILLETES.filter(b => b > total).slice(0, 3)].map(b =>
          <button key={b} type="button" className="btn sec" onClick={() => setPg({ ...pg, efectivo: String(b) })}>{b === total ? 'Exacto' : pesos(b)}</button>)}</div>
      </div>
      <div className="rejilla2" style={{ marginTop: '.6rem' }}>
        {['efectivo', 'tarjeta', 'transferencia', 'fiado'].map(k => (
          <Campo key={k} etiqueta={k === 'fiado' ? 'A cuenta (fiado)' : k[0].toUpperCase() + k.slice(1)}>
            <div className="con-boton"><input type="number" min="0" step="0.5" inputMode="decimal" value={pg[k]} autoFocus={k === 'efectivo'}
                                             onChange={e => setPg({ ...pg, [k]: e.target.value })} />
              <button type="button" className="btn sec chico" onClick={() => todo(k)}>Todo</button></div>
          </Campo>
        ))}
      </div>
      {num('fiado') > 0 && (
        <Campo etiqueta="Cliente">
          <select value={cliente || ''} onChange={e => setCliente(e.target.value || null)}>
            <option value="">Elige al cliente…</option>
            {clientes.map(c => <option key={c.id} value={c.id}>{c.nombre} · debe {pesos(c.saldo)}{c.limite_credito ? ` · límite ${pesos(c.limite_credito)}` : ' · sin crédito'}</option>)}
          </select>
        </Campo>
      )}
      {cl && num('fiado') > 0 && cl.limite_credito > 0 && cl.saldo + num('fiado') > cl.limite_credito &&
        <Aviso tipo="aviso">Con esta compra {cl.nombre} pasaría su límite de {pesos(cl.limite_credito)}.</Aviso>}
      <div className="resumen-cobro">
        {falta > 0 ? <span className="falta">Falta {pesos(falta)}</span> : <span className="cambio">Cambio {pesos(cambio)}</span>}
      </div>
      <button className="btn grande" disabled={falta > 0 || (num('fiado') > 0 && !cliente) || otros > total + 0.001}
              onClick={() => alCobrar({ efectivo: num('efectivo'), tarjeta: num('tarjeta'), transferencia: num('transferencia'), fiado: num('fiado') })}>
        Cobrar</button>
      {otros > total + 0.001 && <Aviso tipo="error">Tarjeta, transferencia y fiado no pueden pasar del total.</Aviso>}
    </Modal>
  )
}

export default function Vender({ yo, recargarYo }) {
  const [turno, setTurno] = useState(yo.turno)
  const [q, setQ] = useState('')
  const [res, setRes] = useState([])
  const [ticket, setTicket] = useState([])
  const [desc, setDesc] = useState('')
  const [clientes, setClientes] = useState([])
  const [cliente, setCliente] = useState(null)
  const [cobrar, setCobrar] = useState(false)
  const [aut, setAut] = useState(null)
  const [hecha, setHecha] = useState(null)
  const [error, setError] = useState('')
  const [libre, setLibre] = useState(false)
  const [camara, setCamara] = useState(false)
  const busca = useRef(null)
  const video = useRef(null)

  useEffect(() => { get(`/api/productos/buscar?q=${encodeURIComponent(q)}`).then(setRes).catch(() => {}) }, [q])
  useEffect(() => { get('/api/clientes').then(setClientes).catch(() => {}) }, [hecha])
  useEffect(() => { busca.current?.focus() }, [hecha, turno])

  const agrega = (p, n = 1) => {
    setError('')
    setTicket(t => {
      const i = t.findIndex(l => l.producto_id === p.id && p.id)
      if (i >= 0) return t.map((l, j) => j === i ? { ...l, cantidad: Math.round((l.cantidad + n) * 1000) / 1000 } : l)
      return [...t, { producto_id: p.id, nombre: p.nombre, precio: p.precio, unidad: p.unidad, cantidad: n, existencia: p.existencia, controla: p.controla_inventario }]
    })
    setQ('')
    busca.current?.focus()
  }
  const enter = async e => {
    if (e.key !== 'Enter') return
    e.preventDefault()
    const m = q.match(/^(\d+(?:\.\d+)?)\*(.+)$/)            // 3*7501234 = tres piezas
    const term = m ? m[2] : q
    const lista = m || term !== q ? await get(`/api/productos/buscar?q=${encodeURIComponent(term)}`) : res
    if (lista[0]) agrega(lista[0], m ? +m[1] : (lista[0].unidad === 'pieza' || lista[0].unidad === 'servicio' ? 1 : 1))
    else setError(`No encontré «${term}».`)
  }
  const cambiaCant = (i, v) => setTicket(t => t.map((l, j) => j === i ? { ...l, cantidad: v } : l))
  const quita = i => setTicket(t => t.filter((_, j) => j !== i))
  const subtotal = ticket.reduce((a, l) => a + l.precio * (+l.cantidad || 0), 0)
  const total = Math.max(Math.round((subtotal - (+desc || 0)) * 100) / 100, 0)

  const vende = async (pagos, autoriza) => {
    setError('')
    try {
      const r = await post('/api/ventas', {
        lineas: ticket.map(l => ({ producto_id: l.producto_id, nombre: l.producto_id ? undefined : l.nombre, cantidad: +l.cantidad,
                                   precio: l.producto_id ? undefined : l.precio })),
        descuento: +desc || 0, cliente_id: cliente, pagos, autoriza,
      })
      const v = await get(`/api/ventas/${r.id}`)
      setHecha({ ...v, sin_existencia: r.sin_existencia })
      setTicket([]); setDesc(''); setCliente(null); setCobrar(false); setAut(null)
    } catch (e) {
      if (e.estado === 409 && /autorizaci/.test(e.message)) setAut({ que: e.message.replace(' necesita autorización del dueño o encargado.', ''), pagos })
      else if (e.estado === 409 && /caja/.test(e.message)) { setTurno(null); setCobrar(false) }
      else { setError(e.message); setCobrar(false); setAut(null) }
    }
  }

  const escanea = async () => {
    if (!('BarcodeDetector' in window)) { setError('Este navegador no puede leer códigos con la cámara. Usa Chrome en Android o un lector USB.'); return }
    setCamara(true)
    const det = new window.BarcodeDetector({ formats: ['ean_13', 'ean_8', 'upc_a', 'upc_e', 'code_128', 'code_39', 'qr_code'] })
    const flujo = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } }).catch(() => null)
    if (!flujo) { setCamara(false); setError('No se pudo abrir la cámara.'); return }
    setTimeout(async () => {
      const v = video.current
      if (!v) return
      v.srcObject = flujo
      await v.play()
      let vivo = true
      const cierra = () => { vivo = false; flujo.getTracks().forEach(t => t.stop()); setCamara(false) }
      v.dataset.cerrar = '1'
      v.onpause = cierra
      while (vivo) {
        const cods = await det.detect(v).catch(() => [])
        if (cods[0]) {
          const lista = await get(`/api/productos/buscar?q=${encodeURIComponent(cods[0].rawValue)}`)
          if (lista[0]) agrega(lista[0]); else setError(`El código ${cods[0].rawValue} no está registrado.`)
          cierra(); break
        }
        await new Promise(r => setTimeout(r, 250))
      }
    }, 50)
  }

  if (!turno) return <AbrirCaja alAbrir={async () => { const t = await get('/api/turnos/actual'); setTurno(t); recargarYo() }} />

  return (
    <div className="caja">
      <section className="caja-izq">
        <div className="buscador">
          <input ref={busca} type="search" value={q} onChange={e => setQ(e.target.value)} onKeyDown={enter}
                 placeholder="Escanea o escribe el producto (3*código para varias piezas)" aria-label="Buscar producto" autoFocus />
          <button className="btn sec" onClick={escanea} title="Escanear con la cámara">Cámara</button>
          <button className="btn sec" onClick={() => setLibre(true)}>Venta libre</button>
        </div>
        {error && <Aviso tipo="error">{error}</Aviso>}
        <div className="rejilla-prod">
          {res.map(p => (
            <button key={p.id} className={`prod ${p.controla_inventario && p.existencia <= 0 ? 'agotado' : ''}`} onClick={() => agrega(p)}>
              <b>{p.nombre}</b><span>{pesos(p.precio)}{p.unidad !== 'pieza' ? ` / ${UNIDAD[p.unidad]}` : ''}</span>
              {p.controla_inventario && <small>{p.existencia <= 0 ? 'Agotado' : `Quedan ${cant(p.existencia, p.unidad)}`}</small>}
            </button>
          ))}
          {res.length === 0 && <p className="nota">{q ? 'Sin resultados.' : 'Aún no hay productos. Agrégalos en «Productos».'}</p>}
        </div>
      </section>
      <section className="caja-der">
        <div className="ticket">
          {ticket.length === 0 ? <p className="nota" style={{ padding: '1rem' }}>El ticket está vacío.</p> : ticket.map((l, i) => (
            <div key={i} className="renglon">
              <div className="r-nombre"><b>{l.nombre}</b><small>{pesos(l.precio)}{l.unidad !== 'pieza' ? ` / ${UNIDAD[l.unidad]}` : ''}</small>
                {l.controla && +l.cantidad > l.existencia && <small className="rojo">Solo hay {cant(l.existencia, l.unidad)}</small>}</div>
              <div className="r-cant">
                {l.unidad === 'pieza' && <button className="btn sec chico" onClick={() => cambiaCant(i, Math.max(1, l.cantidad - 1))} aria-label="Menos">−</button>}
                <input type="number" inputMode="decimal" min="0" step={l.unidad === 'pieza' ? 1 : 0.005} value={l.cantidad}
                       onChange={e => cambiaCant(i, e.target.value)} aria-label={`Cantidad de ${l.nombre}`} />
                {l.unidad === 'pieza' && <button className="btn sec chico" onClick={() => cambiaCant(i, +l.cantidad + 1)} aria-label="Más">+</button>}
              </div>
              <b className="r-imp">{pesos(l.precio * (+l.cantidad || 0))}</b>
              <button className="btn-icono" onClick={() => quita(i)} aria-label={`Quitar ${l.nombre}`}>×</button>
            </div>
          ))}
        </div>
        <div className="totales">
          <div className="fila"><span>Subtotal</span><span>{pesos(subtotal)}</span></div>
          <div className="fila"><label htmlFor="desc">Descuento</label>
            <input id="desc" type="number" min="0" step="0.5" value={desc} onChange={e => setDesc(e.target.value)} style={{ width: 110, textAlign: 'right' }} /></div>
          <div className="fila total"><span>Total</span><span>{pesos(total)}</span></div>
          <select value={cliente || ''} onChange={e => setCliente(e.target.value || null)} aria-label="Cliente">
            <option value="">Público en general</option>
            {clientes.map(c => <option key={c.id} value={c.id}>{c.nombre}</option>)}
          </select>
          <button className="btn grande" disabled={!ticket.length || ticket.some(l => !(+l.cantidad > 0))} onClick={() => setCobrar(true)}>Cobrar {pesos(total)}</button>
          {ticket.length > 0 && <button className="enlace" onClick={() => { setTicket([]); setDesc('') }}>Vaciar ticket</button>}
        </div>
      </section>
      {cobrar && <Cobrar total={total} clientes={clientes} cliente={cliente} setCliente={setCliente} alCobrar={p => vende(p)} alCerrar={() => setCobrar(false)} />}
      {aut && <Autorizacion que={aut.que} alCerrar={() => setAut(null)} alListo={a => vende(aut.pagos, a)} />}
      {libre && <VentaLibre alCerrar={() => setLibre(false)} alAgregar={l => { setTicket(t => [...t, l]); setLibre(false) }} />}
      {camara && <div className="fondo-modal" onClick={() => { video.current?.pause() }}><video ref={video} className="video-escaner" playsInline muted /></div>}
      {hecha && (
        <Modal titulo={`Venta ${hecha.folio} lista`} alCerrar={() => setHecha(null)}>
          <p className="total-grande">{hecha.cambio > 0 ? `Cambio: ${pesos(hecha.cambio)}` : `Total: ${pesos(hecha.total)}`}</p>
          {hecha.sin_existencia?.length > 0 && <Aviso tipo="aviso">Según el sistema ya no había {hecha.sin_existencia.join(', ')}. Revisa el inventario.</Aviso>}
          <div className="botones">
            <button className="btn" onClick={() => window.print()}>Imprimir ticket</button>
            <a className="btn sec" href={wa(hecha.cliente_telefono || '', textoTicket(hecha))} target="_blank" rel="noreferrer">Ticket por WhatsApp</a>
            <button className="btn sec" onClick={() => setHecha(null)}>Nueva venta</button>
          </div>
          <Ticket venta={hecha} />
        </Modal>
      )}
    </div>
  )
}

function VentaLibre({ alCerrar, alAgregar }) {
  const [f, setF] = useState({ nombre: '', precio: '' })
  return (
    <Modal titulo="Venta libre" alCerrar={alCerrar}>
      <p className="nota">Para algo que no está en el catálogo. No descuenta inventario.</p>
      <form className="forma" onSubmit={e => { e.preventDefault(); alAgregar({ producto_id: null, nombre: f.nombre, precio: +f.precio, unidad: 'pieza', cantidad: 1 }) }}>
        <Campo etiqueta="Descripción"><input value={f.nombre} onChange={e => setF({ ...f, nombre: e.target.value })} required autoFocus /></Campo>
        <Campo etiqueta="Precio"><input type="number" min="0" step="0.5" value={f.precio} onChange={e => setF({ ...f, precio: e.target.value })} required /></Campo>
        <button className="btn">Agregar al ticket</button>
      </form>
    </Modal>
  )
}
