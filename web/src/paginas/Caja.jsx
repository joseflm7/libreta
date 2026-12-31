import { useState } from 'react'
import { fechaHora, get, hora, hoyISO, pesos, post } from '../api.js'
import { Aviso, Campo, Cargando, Chip, Modal, usaDatos } from '../comunes.jsx'
import { AbrirCaja } from './Vender.jsx'

const DEN = ['1000', '500', '200', '100', '50', '20', '10', '5', '2', '1', '0.5']

function Cierre({ alCerrar, alListo }) {
  const [d, setD] = useState({})
  const [sueltas, setSueltas] = useState('')
  const [nota, setNota] = useState('')
  const [error, setError] = useState('')
  const total = DEN.reduce((a, k) => a + (+d[k] || 0) * +k, 0) + (+sueltas || 0)
  const cierra = async e => {
    e.preventDefault()
    try { alListo(await post('/api/turnos/cerrar', { desglose: { ...d, monedas_sueltas: +sueltas || 0 }, nota })) } catch (err) { setError(err.message) }
  }
  return (
    <Modal titulo="Corte de caja" alCerrar={alCerrar} ancho={560}>
      <p className="nota">Cuenta los billetes y monedas que hay en la caja. Al terminar te decimos si cuadra.</p>
      <form className="forma" onSubmit={cierra}>
        <div className="denom">{DEN.map(k => <label key={k}><span>${k}</span><input type="number" min="0" step="1" inputMode="numeric" value={d[k] || ''}
                                                                                      onChange={e => setD({ ...d, [k]: e.target.value })} aria-label={`Piezas de $${k}`} /></label>)}
          <label><span>Otras</span><input type="number" min="0" step="0.1" value={sueltas} onChange={e => setSueltas(e.target.value)} aria-label="Otras monedas en pesos" /></label></div>
        <p className="total-grande">Contado: {pesos(total)}</p>
        <Campo etiqueta="Nota (opcional)"><input value={nota} onChange={e => setNota(e.target.value)} /></Campo>
        <Aviso tipo="error">{error}</Aviso>
        <button className="btn grande">Cerrar caja</button>
      </form>
    </Modal>
  )
}

export default function Caja({ yo, recargarYo }) {
  const [t, e1, r1] = usaDatos(() => get('/api/turnos/actual'), [])
  const [fechaV, setFechaV] = useState(hoyISO())
  const [ventas, , r2] = usaDatos(() => get(`/api/ventas?fecha=${fechaV}`), [fechaV])
  const [turnos, , r3] = usaDatos(() => yo.rol === 'cajero' ? Promise.resolve(null) : get('/api/turnos'), [])
  const [cerrar, setCerrar] = useState(false)
  const [corte, setCorte] = useState(null)
  const [cancelar, setCancelar] = useState(null)
  const [gasto, setGasto] = useState(false)
  if (e1) return <Aviso tipo="error">{e1}</Aviso>
  if (t === null && !corte) return <AbrirCaja alAbrir={() => { r1(); recargarYo() }} />
  if (!t && !corte) return <Cargando />
  const r = t?.resumen
  return (
    <>
      <div className="titulo-pagina">
        <div><h1>Caja</h1>{t && <p className="sub">Abierta por {t.abrio_nombre} a las {hora(t.abierto)} con {pesos(t.fondo)} de fondo.</p>}</div>
        {t && <div className="botones"><button className="btn sec" onClick={() => setGasto(true)}>Sacar dinero (gasto)</button><button className="btn" onClick={() => setCerrar(true)}>Hacer corte</button></div>}
      </div>
      {t && (
        <div className="kpis">
          <div className="kpi"><span className="n">{r.tickets}</span>tickets</div>
          <div className="kpi"><span className="n">{pesos(r.tarjeta)}</span>tarjeta</div>
          <div className="kpi"><span className="n">{pesos(r.transferencia)}</span>transferencia</div>
          <div className="kpi"><span className="n">{pesos(r.fiado)}</span>fiado</div>
          <div className="kpi"><span className="n">{r.esperado == null ? '—' : pesos(r.esperado)}</span>efectivo que debe haber
            {r.esperado == null && <small>Se revela al hacer el corte</small>}</div>
        </div>
      )}
      <div className="tarjeta sin-relleno">
        <div className="botones" style={{ padding: '.8rem 1rem', justifyContent: 'space-between' }}>
          <b>Ventas {yo.rol === 'cajero' ? 'que hiciste' : ''}</b>
          <input type="date" value={fechaV} onChange={e => setFechaV(e.target.value)} style={{ width: 'auto' }} aria-label="Día" />
        </div>
        <table className="tabla compacta"><tbody>
          {(ventas || []).map(v => (
            <tr key={v.id} className={v.estado === 'cancelada' ? 'tachado' : ''}>
              <td>{hora(v.momento)} · folio {v.folio}<br /><small>{v.cajero}{v.cliente ? ` · ${v.cliente}` : ''}</small></td>
              <td>{['efectivo', 'tarjeta', 'transferencia', 'fiado'].filter(k => v[k] > 0).map(k => <Chip key={k}>{k}</Chip>)}
                {v.autorizo && <Chip clase="info">Autorizó {v.autorizo}</Chip>}{v.estado === 'cancelada' && <><br /><small>Cancelada: {v.motivo}</small></>}</td>
              <td className="num"><b>{pesos(v.total)}</b></td>
              <td className="acciones">{v.estado === 'vigente' && <button className="btn sec chico" onClick={() => setCancelar(v)}>Cancelar</button>}</td>
            </tr>))}
          {ventas && ventas.length === 0 && <tr><td className="vacio">Sin ventas este día.</td></tr>}
        </tbody></table>
      </div>
      {turnos && (
        <div className="tarjeta sin-relleno">
          <h2 style={{ padding: '1rem 1.2rem 0' }}>Cortes anteriores</h2>
          <table className="tabla compacta"><tbody>
            {turnos.filter(x => x.cerrado).map(x => <tr key={x.id}><td>{fechaHora(x.abierto)} a {hora(x.cerrado)}<br /><small>Abrió {x.abrio_nombre} · cerró {x.cerro_nombre}</small></td>
              <td className="num">Debía {pesos(x.esperado)}<br /><small>contó {pesos(x.contado)}</small></td>
              <td>{Math.abs(x.diferencia) < 1 ? <Chip clase="ok">Cuadró</Chip> : <Chip clase={x.diferencia < 0 ? 'mal' : 'aviso'}>{x.diferencia < 0 ? 'Faltan' : 'Sobran'} {pesos(Math.abs(x.diferencia))}</Chip>}</td></tr>)}
          </tbody></table>
        </div>
      )}
      {cerrar && <Cierre alCerrar={() => setCerrar(false)} alListo={x => { setCerrar(false); setCorte(x); r1(); r3(); recargarYo() }} />}
      {corte && (
        <Modal titulo="Caja cerrada" alCerrar={() => setCorte(null)}>
          <dl className="cifras">
            <dt>Debía haber</dt><dd>{pesos(corte.esperado)}</dd><dt>Contaste</dt><dd>{pesos(corte.contado)}</dd>
            <dt className="total">{Math.abs(corte.diferencia) < 1 ? 'Cuadra' : corte.diferencia < 0 ? 'Faltante' : 'Sobrante'}</dt><dd className="total">{pesos(Math.abs(corte.diferencia))}</dd>
          </dl>
          <p className="nota">Ventas con tarjeta {pesos(corte.resumen.tarjeta)}, transferencia {pesos(corte.resumen.transferencia)} y fiado {pesos(corte.resumen.fiado)}.</p>
          <div className="botones"><button className="btn" onClick={() => window.print()}>Imprimir</button><button className="btn sec" onClick={() => setCorte(null)}>Listo</button></div>
        </Modal>
      )}
      {cancelar && <Cancelar v={cancelar} alCerrar={() => setCancelar(null)} alListo={() => { setCancelar(null); r2(); r1() }} />}
      {gasto && <GastoCaja alCerrar={() => setGasto(false)} alListo={() => { setGasto(false); r1() }} />}
    </>
  )
}

function Cancelar({ v, alCerrar, alListo }) {
  const [motivo, setMotivo] = useState('')
  const [aut, setAut] = useState({ correo: '', contrasena: '' })
  const [pide, setPide] = useState(false)
  const [error, setError] = useState('')
  const envia = async e => {
    e.preventDefault()
    try { await post(`/api/ventas/${v.id}/cancelar`, { motivo, autoriza: pide ? aut : undefined }); alListo() }
    catch (err) { if (err.estado === 409 && /autorizaci/.test(err.message)) setPide(true); else setError(err.message) }
  }
  return (
    <Modal titulo={`Cancelar folio ${v.folio} (${pesos(v.total)})`} alCerrar={alCerrar}>
      <form className="forma" onSubmit={envia}>
        <Campo etiqueta="Motivo" ayuda="Queda registrado y el dueño lo ve en el pulso."><input value={motivo} onChange={e => setMotivo(e.target.value)} required minLength={4} autoFocus /></Campo>
        {pide && <><p className="nota">Cancelar necesita autorización del dueño o encargado.</p>
          <Campo etiqueta="Correo de quien autoriza"><input type="email" value={aut.correo} onChange={e => setAut({ ...aut, correo: e.target.value })} required autoComplete="off" /></Campo>
          <Campo etiqueta="Contraseña"><input type="password" value={aut.contrasena} onChange={e => setAut({ ...aut, contrasena: e.target.value })} required autoComplete="off" /></Campo></>}
        <Aviso tipo="error">{error}</Aviso>
        <button className="btn peligro">Cancelar venta</button>
      </form>
    </Modal>
  )
}

function GastoCaja({ alCerrar, alListo }) {
  const [f, setF] = useState({ categoria: 'Otros', concepto: '', monto: '' })
  const [error, setError] = useState('')
  const envia = async e => {
    e.preventDefault()
    try { await post('/api/gastos', { ...f, monto: +f.monto, metodo: 'efectivo' }); alListo() } catch (err) { setError(err.message) }
  }
  return (
    <Modal titulo="Sacar dinero de la caja" alCerrar={alCerrar}>
      <form className="forma" onSubmit={envia}>
        <Campo etiqueta="¿Para qué?"><input value={f.concepto} onChange={e => setF({ ...f, concepto: e.target.value })} required placeholder="Garrafón, flete, pago al repartidor…" autoFocus /></Campo>
        <div className="rejilla2">
          <Campo etiqueta="Monto"><input type="number" min="0.5" step="0.5" value={f.monto} onChange={e => setF({ ...f, monto: e.target.value })} required /></Campo>
          <Campo etiqueta="Categoría"><select value={f.categoria} onChange={e => setF({ ...f, categoria: e.target.value })}>
            {['Otros', 'Transporte', 'Proveedores sin factura', 'Mantenimiento', 'Sueldos'].map(c => <option key={c}>{c}</option>)}</select></Campo>
        </div>
        <Aviso tipo="error">{error}</Aviso>
        <button className="btn">Registrar salida</button>
      </form>
    </Modal>
  )
}
