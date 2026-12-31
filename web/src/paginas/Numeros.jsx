import { Fragment, useState } from 'react'
import { fecha, get, hoyISO, pesos, post, textoPeriodo } from '../api.js'
import { Aviso, Campo, Cargando, Descarga, Modal, Periodo, usaDatos } from '../comunes.jsx'

export default function Numeros() {
  const [per, setPer] = useState(hoyISO().slice(0, 7))
  const [r, error] = usaDatos(() => get(`/api/reportes/${per}`), [per])
  const [g, , rg] = usaDatos(() => get(`/api/gastos?periodo=${per}`), [per])
  const [nuevo, setNuevo] = useState(false)
  if (error) return <Aviso tipo="error">{error}</Aviso>
  if (!r || !g) return <Cargando />
  const max = Math.max(...r.diario.map(d => d.ventas), 1)
  return (
    <>
      <div className="titulo-pagina">
        <div><h1>Números del mes</h1><p className="sub">Cuánto ganaste de verdad en {textoPeriodo(per)}: ventas menos lo que te costó la mercancía y tus gastos.</p></div>
        <div className="botones"><Periodo valor={per} cambia={setPer} /><Descarga href={`/api/reportes/${per}/excel`}>Excel para tu contador</Descarga></div>
      </div>
      <div className="dos-col">
        <div className="tarjeta">
          <h2>Resultado</h2>
          <dl className="cifras">
            <dt>Ventas ({r.tickets} tickets)</dt><dd>{pesos(r.ventas)}</dd>
            <dt className="resta">(−) Costo de la mercancía vendida</dt><dd>{pesos(r.costo)}</dd>
            <dt>Ganancia bruta · margen {r.margen} %</dt><dd>{pesos(r.utilidad_bruta)}</dd>
            {Object.entries(r.gastos).map(([k, v]) => <Fragment key={k}><dt className="resta">(−) {k}</dt><dd>{pesos(v)}</dd></Fragment>)}
            {r.mermas > 0 && <><dt className="resta">(−) Mermas y faltantes</dt><dd>{pesos(r.mermas)}</dd></>}
            <dt className="total">Ganancia del mes</dt><dd className={`total ${r.utilidad_neta < 0 ? 'rojo' : ''}`}>{pesos(r.utilidad_neta)}</dd>
          </dl>
          <p className="nota">IVA aproximado dentro de tus ventas: {pesos(r.iva_estimado)} (si todo lleva 16 %). Descuentos dados: {pesos(r.descuentos)}.
            {r.cancelaciones.n > 0 && ` ${r.cancelaciones.n} ventas canceladas por ${pesos(r.cancelaciones.total)}.`}</p>
        </div>
        <div className="tarjeta">
          <h2>Cómo te pagaron</h2>
          <dl className="cifras">{Object.entries(r.metodos).map(([k, v]) => <Fragment key={k}><dt style={{ textTransform: 'capitalize' }}>{k}</dt><dd>{pesos(v)}</dd></Fragment>)}
            <dt>Abonos de fiado recibidos</dt><dd>{pesos(r.abonos)}</dd><dt>Compras a proveedores</dt><dd>{pesos(r.compras)}</dd></dl>
          <h3 style={{ marginTop: '1rem' }}>Por categoría</h3>
          <table className="tabla compacta"><tbody>{r.categorias.map(c => <tr key={c.categoria}><td>{c.categoria}</td><td className="num">{pesos(c.venta)}</td>
            <td className="num"><small>ganancia {pesos(c.utilidad)}</small></td></tr>)}</tbody></table>
        </div>
      </div>
      <div className="tarjeta">
        <h2>Ventas por día</h2>
        <div className="barras" role="img" aria-label="Ventas de cada día del mes">
          {r.diario.map(d => <div key={d.dia} className="barra-dia" title={`${fecha(d.dia)}: ${pesos(d.ventas)}`}>
            <i style={{ height: `${Math.max(d.ventas / max * 100, 2)}%` }} /><span>{+d.dia.slice(8)}</span></div>)}
          {r.diario.length === 0 && <p className="nota">Sin ventas este mes.</p>}
        </div>
      </div>
      <div className="tarjeta sin-relleno">
        <div className="botones" style={{ padding: '.8rem 1rem', justifyContent: 'space-between' }}><b>Gastos de {textoPeriodo(per)}</b>
          <button className="btn sec chico" onClick={() => setNuevo(true)}>Registrar gasto</button></div>
        <table className="tabla compacta"><tbody>
          {g.gastos.map(x => <tr key={x.id}><td>{fecha(x.momento)}</td><td>{x.concepto}<br /><small>{x.categoria} · {x.metodo} · {x.usuario}</small></td><td className="num">{pesos(x.monto)}</td></tr>)}
          {g.gastos.length === 0 && <tr><td className="vacio">Sin gastos registrados. Anota renta, luz y sueldos para ver tu ganancia real.</td></tr>}
        </tbody></table>
      </div>
      {nuevo && <NuevoGasto cats={g.categorias} alCerrar={() => setNuevo(false)} alListo={() => { setNuevo(false); rg() }} />}
    </>
  )
}

function NuevoGasto({ cats, alCerrar, alListo }) {
  const [f, setF] = useState({ categoria: cats[0], concepto: '', monto: '', metodo: 'transferencia', fecha: hoyISO() })
  const [error, setError] = useState('')
  const envia = async e => {
    e.preventDefault()
    try { await post('/api/gastos', { ...f, monto: +f.monto }); alListo() } catch (err) { setError(err.message) }
  }
  return (
    <Modal titulo="Registrar gasto" alCerrar={alCerrar}>
      <form className="forma" onSubmit={envia}>
        <div className="rejilla2">
          <Campo etiqueta="Categoría"><select value={f.categoria} onChange={e => setF({ ...f, categoria: e.target.value })}>{cats.map(c => <option key={c}>{c}</option>)}</select></Campo>
          <Campo etiqueta="Fecha"><input type="date" value={f.fecha} onChange={e => setF({ ...f, fecha: e.target.value })} /></Campo>
        </div>
        <Campo etiqueta="Concepto"><input value={f.concepto} onChange={e => setF({ ...f, concepto: e.target.value })} required /></Campo>
        <div className="rejilla2">
          <Campo etiqueta="Monto"><input type="number" min="0.5" step="0.01" value={f.monto} onChange={e => setF({ ...f, monto: e.target.value })} required /></Campo>
          <Campo etiqueta="Forma de pago"><select value={f.metodo} onChange={e => setF({ ...f, metodo: e.target.value })}>
            <option value="transferencia">Transferencia</option><option value="tarjeta">Tarjeta</option><option value="efectivo">Efectivo (fuera de caja)</option></select></Campo>
        </div>
        <Aviso tipo="error">{error}</Aviso>
        <button className="btn">Guardar</button>
      </form>
    </Modal>
  )
}
