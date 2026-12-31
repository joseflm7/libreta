import { useState } from 'react'
import { fecha, fechaHora, get, patch, pesos, post, wa } from '../api.js'
import { Aviso, Campo, Cargando, Chip, Modal, usaDatos } from '../comunes.jsx'

function Detalle({ id, yo, alCerrar }) {
  const [d, error, recargar] = usaDatos(() => get(`/api/clientes/${id}/cuenta`), [id])
  const [monto, setMonto] = useState('')
  const [metodo, setMetodo] = useState('efectivo')
  const [msg, setMsg] = useState(null)
  const [limite, setLimite] = useState(null)
  if (error) return <Modal titulo="Cliente" alCerrar={alCerrar}><Aviso tipo="error">{error}</Aviso></Modal>
  if (!d) return null
  const c = d.cliente
  const enlace = `${window.location.origin}/#/cuenta/${c.token}`
  const recordatorio = `Hola ${c.nombre}, te saludamos de ${yo.negocio.nombre}. Tu saldo pendiente es de ${pesos(c.saldo)}. Aquí puedes ver el detalle: ${enlace}`
  const abona = async e => {
    e.preventDefault()
    try { const r = await post(`/api/clientes/${id}/abonos`, { monto: +monto, metodo }); setMsg({ t: 'ok', m: `Abono registrado. Saldo: ${pesos(r.saldo)}` }); setMonto(''); recargar() }
    catch (err) { setMsg({ t: 'error', m: err.message }) }
  }
  const guardaLimite = async () => { await patch(`/api/clientes/${id}`, { limite_credito: +limite || 0 }); setLimite(null); recargar() }
  return (
    <Modal titulo={c.nombre} alCerrar={alCerrar} ancho={680}>
      <div className="kpis">
        <div className={`kpi ${c.vencido ? 'kpi-mal' : ''}`}><span className="n">{pesos(c.saldo)}</span>debe{c.debe_desde ? ` desde ${fecha(c.debe_desde)}` : ''}</div>
        <div className="kpi"><span className="n">{c.limite_credito ? pesos(c.limite_credito) : 'Sin crédito'}</span>límite
          {yo.rol !== 'cajero' && (limite === null ? <button className="enlace" onClick={() => setLimite(c.limite_credito)}>Cambiar</button> :
            <span className="botones"><input type="number" min="0" value={limite} onChange={e => setLimite(e.target.value)} style={{ width: 110 }} />
              <button className="btn chico" onClick={guardaLimite}>Guardar</button></span>)}</div>
      </div>
      <form className="botones" onSubmit={abona}>
        <input type="number" min="0.5" step="0.5" placeholder="Monto del abono" value={monto} onChange={e => setMonto(e.target.value)} required style={{ maxWidth: 170 }} />
        <select value={metodo} onChange={e => setMetodo(e.target.value)} style={{ width: 'auto' }}><option value="efectivo">Efectivo</option><option value="transferencia">Transferencia</option><option value="tarjeta">Tarjeta</option></select>
        <button className="btn">Registrar abono</button>
      </form>
      {msg && <Aviso tipo={msg.t}>{msg.m}</Aviso>}
      <div className="botones" style={{ margin: '.8rem 0' }}>
        {c.telefono && c.saldo > 0 && <a className="btn sec" href={wa(c.telefono, recordatorio)} target="_blank" rel="noreferrer">Mandar estado de cuenta por WhatsApp</a>}
        <button className="btn sec" onClick={() => navigator.clipboard?.writeText(enlace)}>Copiar enlace de su cuenta</button>
      </div>
      <p className="nota">El enlace muestra a tu cliente su saldo y movimientos, sin que pueda ver nada más del negocio.</p>
      <table className="tabla compacta">
        <thead><tr><th>Fecha</th><th>Movimiento</th><th className="num">Cargo</th><th className="num">Abono</th></tr></thead>
        <tbody>{[...d.movimientos].reverse().map((m, i) => <tr key={i}><td>{fechaHora(m.momento)}</td><td>{m.tipo === 'compra' ? `Compra folio ${m.folio}` : `Abono (${m.metodo})`}</td>
          <td className="num">{m.cargo ? pesos(m.cargo) : ''}</td><td className="num">{m.abono ? pesos(m.abono) : ''}</td></tr>)}
          {d.movimientos.length === 0 && <tr><td colSpan="4" className="vacio">Sin movimientos de fiado.</td></tr>}</tbody>
      </table>
    </Modal>
  )
}

export default function Clientes({ yo }) {
  const [lista, error, recargar] = usaDatos(() => get('/api/clientes'), [])
  const [nuevo, setNuevo] = useState(false)
  const [ver, setVer] = useState(null)
  const [f, setF] = useState({ nombre: '', telefono: '', limite_credito: '' })
  const [q, setQ] = useState('')
  const [err, setErr] = useState('')
  if (error) return <Aviso tipo="error">{error}</Aviso>
  if (!lista) return <Cargando />
  const crea = async e => {
    e.preventDefault()
    try { await post('/api/clientes', { ...f, limite_credito: +f.limite_credito || 0 }); setNuevo(false); setF({ nombre: '', telefono: '', limite_credito: '' }); recargar() }
    catch (er) { setErr(er.message) }
  }
  const deudores = lista.filter(c => c.saldo > 0)
  const filtrada = lista.filter(c => !q || c.nombre.toLowerCase().includes(q.toLowerCase()))
  return (
    <>
      <div className="titulo-pagina">
        <div><h1>Clientes y fiado</h1><p className="sub">{deudores.length} clientes deben {pesos(deudores.reduce((a, c) => a + c.saldo, 0))} · vencido
          {' '}{pesos(lista.filter(c => c.vencido).reduce((a, c) => a + c.saldo, 0))} (más de {yo.negocio.dias_credito} días)</p></div>
        <button className="btn" onClick={() => setNuevo(true)}>Nuevo cliente</button>
      </div>
      <div className="filtros"><input type="search" placeholder="Buscar cliente" value={q} onChange={e => setQ(e.target.value)} aria-label="Buscar cliente" /></div>
      <div className="tarjeta sin-relleno">
        <table className="tabla">
          <thead><tr><th>Cliente</th><th className="num">Debe</th><th>Desde</th><th className="num">Límite</th><th>Último abono</th></tr></thead>
          <tbody>{filtrada.map(c => (
            <tr key={c.id} className="clic" onClick={() => setVer(c.id)}>
              <td><b>{c.nombre}</b><br /><small>{c.telefono}</small></td>
              <td className="num"><b>{pesos(c.saldo)}</b></td>
              <td>{c.debe_desde ? <>{fecha(c.debe_desde)} {c.vencido && <Chip clase="mal">{c.dias} días</Chip>}</> : ''}</td>
              <td className="num">{c.limite_credito ? pesos(c.limite_credito) : <small>Sin crédito</small>}</td>
              <td>{c.ultimo_abono ? fecha(c.ultimo_abono) : ''}</td>
            </tr>))}
            {filtrada.length === 0 && <tr><td colSpan="5" className="vacio">Sin clientes.</td></tr>}</tbody>
        </table>
      </div>
      {nuevo && (
        <Modal titulo="Nuevo cliente" alCerrar={() => setNuevo(false)}>
          <form className="forma" onSubmit={crea}>
            <Campo etiqueta="Nombre"><input value={f.nombre} onChange={e => setF({ ...f, nombre: e.target.value })} required autoFocus /></Campo>
            <Campo etiqueta="WhatsApp"><input value={f.telefono} onChange={e => setF({ ...f, telefono: e.target.value })} inputMode="tel" /></Campo>
            {yo.rol !== 'cajero' && <Campo etiqueta="Límite de crédito (fiado)" ayuda="0 = no se le fía sin autorización"><input type="number" min="0" value={f.limite_credito} onChange={e => setF({ ...f, limite_credito: e.target.value })} /></Campo>}
            <Aviso tipo="error">{err}</Aviso>
            <button className="btn">Guardar</button>
          </form>
        </Modal>
      )}
      {ver && <Detalle id={ver} yo={yo} alCerrar={() => { setVer(null); recargar() }} />}
    </>
  )
}
