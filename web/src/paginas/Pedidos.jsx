import { useState } from 'react'
import { cant, fecha, get, patch, pesos, post, wa } from '../api.js'
import { Aviso, Campo, Cargando, Chip, Modal, usaDatos } from '../comunes.jsx'

function Compra({ productos, provs, inicial, alCerrar, alGuardar }) {
  const [prov, setProv] = useState(inicial?.proveedor?.id || '')
  const [lineas, setLineas] = useState(inicial ? inicial.productos.map(p => ({ producto_id: p.id, cantidad: p.pedir, costo: p.costo || '', precio: '' })) :
    [{ producto_id: '', cantidad: '', costo: '', precio: '' }])
  const [factura, setFactura] = useState('')
  const [pagada, setPagada] = useState(true)
  const [metodo, setMetodo] = useState('transferencia')
  const [res, setRes] = useState(null)
  const [error, setError] = useState('')
  const cambia = (i, k, v) => setLineas(ls => ls.map((l, j) => j === i ? { ...l, [k]: v } : l))
  const total = lineas.reduce((a, l) => a + (+l.cantidad || 0) * (+l.costo || 0), 0)
  const guarda = async e => {
    e.preventDefault()
    try {
      const r = await post('/api/compras', { proveedor_id: prov || null, factura, pagada, metodo,
        lineas: lineas.filter(l => l.producto_id && +l.cantidad > 0).map(l => ({ producto_id: l.producto_id, cantidad: +l.cantidad, costo: +l.costo || 0,
                                                                                    precio: l.precio === '' ? null : +l.precio })) })
      setRes(r)
      alGuardar(false)
    } catch (err) { setError(err.message) }
  }
  if (res) return (
    <Modal titulo="Mercancía recibida" alCerrar={() => alGuardar(true)}>
      <p>Se sumó al inventario y se recalculó el costo promedio. Total: <b>{pesos(res.total)}</b>.</p>
      {res.avisos.map((a, i) => <Aviso key={i} tipo={/perdiendo/.test(a) ? 'error' : 'aviso'}>{a}</Aviso>)}
      <button className="btn" onClick={() => alGuardar(true)}>Listo</button>
    </Modal>
  )
  return (
    <Modal titulo="Recibir mercancía" alCerrar={alCerrar} ancho={820}>
      <form className="forma" onSubmit={guarda}>
        <div className="rejilla3">
          <Campo etiqueta="Proveedor"><select value={prov} onChange={e => setProv(e.target.value)}><option value="">Sin proveedor</option>
            {provs.map(p => <option key={p.id} value={p.id}>{p.nombre}</option>)}</select></Campo>
          <Campo etiqueta="Factura o nota"><input value={factura} onChange={e => setFactura(e.target.value)} /></Campo>
          <Campo etiqueta="¿Cómo se pagó?"><select value={pagada ? metodo : 'credito'} onChange={e => { if (e.target.value === 'credito') setPagada(false); else { setPagada(true); setMetodo(e.target.value) } }}>
            <option value="transferencia">Transferencia</option><option value="efectivo">Efectivo de la caja</option><option value="tarjeta">Tarjeta</option><option value="credito">A crédito del proveedor</option></select></Campo>
        </div>
        <table className="tabla compacta">
          <thead><tr><th>Producto</th><th>Cantidad</th><th>Costo unitario</th><th>Nuevo precio de venta</th><th /></tr></thead>
          <tbody>{lineas.map((l, i) => {
            const pr = productos.find(p => p.id === l.producto_id)
            return (
              <tr key={i}>
                <td><select value={l.producto_id} onChange={e => cambia(i, 'producto_id', e.target.value)} required={i === 0}>
                  <option value="">Elige…</option>{productos.filter(p => p.unidad !== 'servicio').map(p => <option key={p.id} value={p.id}>{p.nombre}</option>)}</select>
                  {pr && <small>Hay {cant(pr.existencia, pr.unidad)} · costo actual {pesos(pr.costo)} · precio {pesos(pr.precio)}</small>}</td>
                <td><input type="number" min="0" step="0.001" value={l.cantidad} onChange={e => cambia(i, 'cantidad', e.target.value)} /></td>
                <td><input type="number" min="0" step="0.01" value={l.costo} onChange={e => cambia(i, 'costo', e.target.value)} /></td>
                <td><input type="number" min="0" step="0.01" value={l.precio} placeholder="igual" onChange={e => cambia(i, 'precio', e.target.value)} /></td>
                <td><button type="button" className="btn-icono" onClick={() => setLineas(ls => ls.filter((_, j) => j !== i))} aria-label="Quitar">×</button></td>
              </tr>
            )
          })}</tbody>
        </table>
        <div className="botones" style={{ justifyContent: 'space-between' }}>
          <button type="button" className="enlace" onClick={() => setLineas(ls => [...ls, { producto_id: '', cantidad: '', costo: '', precio: '' }])}>+ Agregar producto</button>
          <b>Total {pesos(total)}</b>
        </div>
        <Aviso tipo="error">{error}</Aviso>
        <button className="btn">Recibir mercancía</button>
      </form>
    </Modal>
  )
}

function Proveedor({ prov, alCerrar, alGuardar }) {
  const [f, setF] = useState(prov || { nombre: '', contacto: '', telefono: '', dias_entrega: 3, notas: '' })
  const [error, setError] = useState('')
  const guarda = async e => {
    e.preventDefault()
    try { if (prov) await patch(`/api/proveedores/${prov.id}`, { ...f, dias_entrega: +f.dias_entrega }); else await post('/api/proveedores', { ...f, dias_entrega: +f.dias_entrega }); alGuardar() }
    catch (err) { setError(err.message) }
  }
  return (
    <Modal titulo={prov ? prov.nombre : 'Nuevo proveedor'} alCerrar={alCerrar}>
      <form className="forma" onSubmit={guarda}>
        <Campo etiqueta="Nombre"><input value={f.nombre} onChange={e => setF({ ...f, nombre: e.target.value })} required /></Campo>
        <div className="rejilla2">
          <Campo etiqueta="Contacto"><input value={f.contacto} onChange={e => setF({ ...f, contacto: e.target.value })} /></Campo>
          <Campo etiqueta="WhatsApp"><input value={f.telefono} onChange={e => setF({ ...f, telefono: e.target.value })} inputMode="tel" /></Campo>
        </div>
        <Campo etiqueta="¿En cuántos días entrega?" ayuda="Libreta lo usa para avisarte a tiempo"><input type="number" min="0" max="90" value={f.dias_entrega} onChange={e => setF({ ...f, dias_entrega: e.target.value })} /></Campo>
        <Aviso tipo="error">{error}</Aviso>
        <button className="btn">Guardar</button>
      </form>
    </Modal>
  )
}

export default function Pedidos() {
  const [grupos, e1, r1] = usaDatos(() => get('/api/pedidos-sugeridos'), [])
  const [provs, , r2] = usaDatos(() => get('/api/proveedores'), [])
  const [productos, , r3] = usaDatos(() => get('/api/productos'), [])
  const [compras, , r4] = usaDatos(() => get('/api/compras'), [])
  const [compra, setCompra] = useState(null)
  const [prov, setProv] = useState(null)
  const recarga = () => { r1(); r2(); r3(); r4() }
  if (e1) return <Aviso tipo="error">{e1}</Aviso>
  if (!grupos || !provs || !productos) return <Cargando />
  return (
    <>
      <div className="titulo-pagina">
        <div><h1>Pedidos y compras</h1><p className="sub">Libreta mide qué tan rápido vendes cada producto y te dice qué pedir antes de que se acabe.</p></div>
        <div className="botones"><button className="btn" onClick={() => setCompra('nueva')}>Recibir mercancía</button>
          <button className="btn sec" onClick={() => setProv('nuevo')}>Nuevo proveedor</button></div>
      </div>
      {grupos.length === 0 ? <div className="tarjeta vacio-grande"><h2>No hace falta pedir nada</h2><p>Con lo que tienes alcanza para el tiempo de entrega de tus proveedores más dos semanas.</p></div> :
        <div className="lista-tarjetas">
          {grupos.map((g, i) => (
            <div key={i} className="tarjeta">
              <div className="titulo-pagina" style={{ marginBottom: '.4rem' }}>
                <div><h2>{g.proveedor ? g.proveedor.nombre : 'Productos sin proveedor'}</h2>
                  <p className="nota">{g.productos.length} producto(s) · costo aproximado {pesos(g.costo_estimado)}{g.proveedor ? ` · entrega en ${g.proveedor.dias_entrega} día${g.proveedor.dias_entrega === 1 ? '' : 's'}` : ''}</p></div>
                <div className="botones">
                  {g.proveedor?.telefono && <a className="btn" href={wa(g.proveedor.telefono, g.texto)} target="_blank" rel="noreferrer">Mandar pedido por WhatsApp</a>}
                  <button className="btn sec" onClick={() => setCompra(g)}>Ya llegó</button>
                </div>
              </div>
              <table className="tabla compacta"><tbody>
                {g.productos.map(p => <tr key={p.id}><td>{p.nombre}</td><td>{p.estado === 'agotado' ? <Chip clase="mal">Agotado</Chip> :
                  <small>Quedan {cant(p.existencia, p.unidad)} · se acaba en {p.dias} días</small>}</td>
                  <td className="num"><small>vende {cant(p.por_dia, p.unidad)}/día</small></td><td className="num"><b>Pedir {cant(p.pedir, p.unidad)}</b></td></tr>)}
              </tbody></table>
            </div>
          ))}
        </div>}
      <div className="dos-col">
        <div className="tarjeta sin-relleno">
          <h2 style={{ padding: '1rem 1.2rem 0' }}>Proveedores</h2>
          <table className="tabla compacta"><tbody>
            {provs.map(p => <tr key={p.id}><td><b>{p.nombre}</b><br /><small>{p.contacto} {p.telefono}</small></td><td>{p.dias_entrega} día{p.dias_entrega === 1 ? '' : 's'}</td>
              <td className="acciones"><button className="btn sec chico" onClick={() => setProv(p)}>Editar</button></td></tr>)}
            {provs.length === 0 && <tr><td className="vacio">Agrega a tus proveedores para que Libreta te arme los pedidos.</td></tr>}
          </tbody></table>
        </div>
        <div className="tarjeta sin-relleno">
          <h2 style={{ padding: '1rem 1.2rem 0' }}>Últimas compras</h2>
          <table className="tabla compacta"><tbody>
            {(compras || []).map(x => <tr key={x.id}><td>{fecha(x.momento)}<br /><small>{x.proveedor || 'Sin proveedor'} {x.factura}</small></td>
              <td><small>{x.lineas.length} productos</small>{!x.pagada && <Chip clase="aviso">A crédito</Chip>}</td><td className="num">{pesos(x.total)}</td></tr>)}
            {compras && compras.length === 0 && <tr><td className="vacio">Sin compras registradas.</td></tr>}
          </tbody></table>
        </div>
      </div>
      {compra && <Compra productos={productos} provs={provs} inicial={compra === 'nueva' ? null : compra} alCerrar={() => setCompra(null)}
                         alGuardar={cerrar => { recarga(); if (cerrar) setCompra(null) }} />}
      {prov && <Proveedor prov={prov === 'nuevo' ? null : prov} alCerrar={() => setProv(null)} alGuardar={() => { setProv(null); recarga() }} />}
    </>
  )
}
