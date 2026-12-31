import { useState } from 'react'
import { UNIDAD, cant, fechaHora, get, patch, pesos, post, subir } from '../api.js'
import { Archivos, Aviso, Campo, Cargando, Chip, Modal, usaDatos } from '../comunes.jsx'

const ESTADO = { agotado: ['Agotado', 'mal'], pedir_ya: ['Pedir ya', 'mal'], pronto: ['Pedir pronto', 'aviso'], bien: ['Bien', 'ok'], sin_control: ['Sin inventario', 'gris'] }

function FormaProducto({ prod, provs, alCerrar, alGuardar }) {
  const nuevo = !prod
  const [f, setF] = useState(prod ? { ...prod, proveedor_id: prod.proveedor_id || '' } :
    { nombre: '', codigo: '', categoria: 'General', unidad: 'pieza', precio: '', costo: '', existencia: '', minimo: '', proveedor_id: '', favorito: false, controla_inventario: true })
  const [error, setError] = useState('')
  const cambia = k => e => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const margen = +f.precio && +f.costo ? Math.round((f.precio - f.costo) / f.precio * 100) : null
  const guarda = async e => {
    e.preventDefault()
    try {
      if (nuevo) await post('/api/productos', { ...f, precio: +f.precio, costo: +f.costo || 0, existencia: +f.existencia || 0, minimo: +f.minimo || 0, proveedor_id: f.proveedor_id || null })
      else await patch(`/api/productos/${prod.id}`, { nombre: f.nombre, codigo: f.codigo, categoria: f.categoria, unidad: f.unidad, precio: +f.precio,
                                                      minimo: +f.minimo || 0, proveedor_id: f.proveedor_id || null, favorito: !!f.favorito, controla_inventario: !!f.controla_inventario })
      alGuardar()
    } catch (err) { setError(err.message) }
  }
  return (
    <Modal titulo={nuevo ? 'Nuevo producto' : f.nombre} alCerrar={alCerrar} ancho={620}>
      <form className="forma" onSubmit={guarda}>
        <div className="rejilla2">
          <Campo etiqueta="Nombre"><input value={f.nombre} onChange={cambia('nombre')} required autoFocus={nuevo} /></Campo>
          <Campo etiqueta="Código de barras" ayuda="Escanéalo aquí con el lector"><input value={f.codigo} onChange={cambia('codigo')} /></Campo>
          <Campo etiqueta="Categoría"><input value={f.categoria} onChange={cambia('categoria')} /></Campo>
          <Campo etiqueta="Se vende por"><select value={f.unidad} onChange={cambia('unidad')}>
            <option value="pieza">Pieza</option><option value="kg">Kilo (a granel)</option><option value="litro">Litro</option><option value="metro">Metro</option><option value="servicio">Servicio</option></select></Campo>
          <Campo etiqueta="Precio de venta"><input type="number" min="0" step="0.01" value={f.precio} onChange={cambia('precio')} required /></Campo>
          {nuevo && <Campo etiqueta="Costo (lo que te cuesta)" ayuda={margen !== null ? `Margen: ${margen} %` : ''}><input type="number" min="0" step="0.01" value={f.costo} onChange={cambia('costo')} /></Campo>}
          {nuevo && f.unidad !== 'servicio' && <Campo etiqueta="Existencia actual"><input type="number" step="0.001" value={f.existencia} onChange={cambia('existencia')} /></Campo>}
          {f.unidad !== 'servicio' && <Campo etiqueta="Mínimo" ayuda="Opcional: Libreta calcula cuándo pedir por la velocidad de venta"><input type="number" min="0" step="0.001" value={f.minimo} onChange={cambia('minimo')} /></Campo>}
          <Campo etiqueta="Proveedor"><select value={f.proveedor_id} onChange={cambia('proveedor_id')}>
            <option value="">Sin proveedor</option>{provs.map(p => <option key={p.id} value={p.id}>{p.nombre}</option>)}</select></Campo>
        </div>
        <label className="check"><input type="checkbox" checked={!!f.favorito} onChange={cambia('favorito')} />Mostrar primero en la caja</label>
        {!nuevo && <p className="nota">El costo y la existencia cambian con compras y ajustes de inventario, para que quede registro.</p>}
        <Aviso tipo="error">{error}</Aviso>
        <div className="botones"><button className="btn">Guardar</button>
          {!nuevo && <button type="button" className="btn sec" onClick={async () => { await patch(`/api/productos/${prod.id}`, { activo: false }); alGuardar() }}>Dar de baja</button>}</div>
      </form>
    </Modal>
  )
}

function AjusteInventario({ prod, alCerrar, alGuardar }) {
  const [tipo, setTipo] = useState('conteo')
  const [cantidad, setCantidad] = useState('')
  const [motivo, setMotivo] = useState('')
  const [res, setRes] = useState(null)
  const [error, setError] = useState('')
  const [movs] = usaDatos(() => get(`/api/productos/${prod.id}/movimientos`), [prod.id])
  const guarda = async e => {
    e.preventDefault()
    try { setRes(await post(`/api/productos/${prod.id}/ajuste`, { tipo, cantidad: +cantidad, motivo })); alGuardar(false) } catch (err) { setError(err.message) }
  }
  return (
    <Modal titulo={`Inventario de ${prod.nombre}`} alCerrar={alCerrar} ancho={640}>
      <p>En sistema: <b>{cant(prod.existencia, prod.unidad)}</b> · costo promedio {pesos(prod.costo)}</p>
      <form className="forma" onSubmit={guarda}>
        <div className="pestanas">{[['conteo', 'Conté y hay…'], ['merma', 'Se perdió / caducó'], ['entrada', 'Entró sin compra']].map(([k, t]) =>
          <button type="button" key={k} className={tipo === k ? 'activa' : ''} onClick={() => setTipo(k)}>{t}</button>)}</div>
        <div className="rejilla2">
          <Campo etiqueta={tipo === 'conteo' ? 'Cantidad que hay físicamente' : 'Cantidad'}><input type="number" min="0" step="0.001" value={cantidad} onChange={e => setCantidad(e.target.value)} required autoFocus /></Campo>
          <Campo etiqueta="Motivo"><input value={motivo} onChange={e => setMotivo(e.target.value)} required={tipo === 'merma'} placeholder={tipo === 'merma' ? 'Caducó, se rompió…' : ''} /></Campo>
        </div>
        <Aviso tipo="error">{error}</Aviso>
        {res && <Aviso tipo={res.diferencia < 0 ? 'aviso' : 'ok'}>Listo. Diferencia: {res.diferencia} ({pesos(res.valor || 0)}). Ahora hay {res.existencia}.</Aviso>}
        <div className="botones"><button className="btn">Guardar</button></div>
      </form>
      <h3 style={{ marginTop: '1rem' }}>Movimientos</h3>
      <table className="tabla compacta"><tbody>
        {(movs || []).map(m => <tr key={m.id}><td><small>{fechaHora(m.momento)}</small></td><td>{m.tipo}{m.motivo ? ` · ${m.motivo}` : ''}<br /><small>{m.referencia} · {m.usuario}</small></td>
          <td className="num">{m.cantidad > 0 ? '+' : ''}{m.cantidad}</td><td className="num">{m.existencia}</td></tr>)}
      </tbody></table>
    </Modal>
  )
}

export default function Productos({ yo }) {
  const [lista, error, recargar] = usaDatos(() => get('/api/productos'), [])
  const [provs] = usaDatos(() => yo.rol === 'cajero' ? Promise.resolve([]) : get('/api/proveedores'), [])
  const [q, setQ] = useState('')
  const [filtro, setFiltro] = useState('todos')
  const [editar, setEditar] = useState(null)
  const [ajuste, setAjuste] = useState(null)
  const [imp, setImp] = useState(null)
  const veCostos = yo.rol !== 'cajero'
  if (error) return <Aviso tipo="error">{error}</Aviso>
  if (!lista) return <Cargando />
  const filtrada = lista.filter(p => (!q || (p.nombre + p.codigo + p.categoria).toLowerCase().includes(q.toLowerCase())) &&
    (filtro === 'todos' || (filtro === 'pedir' && ['agotado', 'pedir_ya', 'pronto'].includes(p.estado)) || (filtro === 'detenidos' && p.detenido) ||
     (filtro === 'margen' && p.costo && p.margen < 15)))
  const importa = async ([archivo]) => { try { setImp(await subir('/api/productos/importar', { archivo })); recargar() } catch (e) { setImp({ error: e.message }) } }
  return (
    <>
      <div className="titulo-pagina">
        <div><h1>Productos</h1><p className="sub">{lista.length} productos{veCostos ? ` · ${pesos(lista.reduce((a, p) => a + (p.existencia > 0 ? p.dinero || 0 : 0), 0))} en mercancía a costo` : ''}</p></div>
        {veCostos && <div className="botones"><button className="btn" onClick={() => setEditar('nuevo')}>Nuevo producto</button></div>}
      </div>
      <div className="filtros">
        <input type="search" placeholder="Buscar por nombre, código o categoría" value={q} onChange={e => setQ(e.target.value)} aria-label="Buscar" />
        {veCostos && <div className="pestanas" style={{ margin: 0 }}>
          {[['todos', 'Todos'], ['pedir', `Por pedir (${lista.filter(p => ['agotado', 'pedir_ya', 'pronto'].includes(p.estado)).length})`],
            ['detenidos', `Sin moverse (${lista.filter(p => p.detenido).length})`], ['margen', 'Margen bajo']].map(([k, t]) =>
            <button key={k} className={filtro === k ? 'activa' : ''} onClick={() => setFiltro(k)}>{t}</button>)}</div>}
      </div>
      <div className="tarjeta sin-relleno">
        <table className="tabla compacta">
          <thead><tr><th>Producto</th><th className="num">Precio</th>{veCostos && <th className="num">Costo · margen</th>}<th className="num">Existencia</th>
            {veCostos && <th>Se acaba en</th>}<th>Estado</th>{veCostos && <th />}</tr></thead>
          <tbody>
            {filtrada.map(p => (
              <tr key={p.id}>
                <td><b>{p.nombre}</b><br /><small>{p.categoria}{p.codigo ? ` · ${p.codigo}` : ''}{p.proveedor ? ` · ${p.proveedor}` : ''}</small></td>
                <td className="num">{pesos(p.precio)}{p.unidad !== 'pieza' ? <small> /{UNIDAD[p.unidad]}</small> : ''}</td>
                {veCostos && <td className="num">{pesos(p.costo)}<br /><small className={p.margen < 15 ? 'rojo' : ''}>{p.costo ? `${p.margen} %` : 'sin costo'}</small></td>}
                <td className="num">{p.controla_inventario ? cant(p.existencia, p.unidad) : '—'}<br />{veCostos && p.por_dia > 0 && <small>{cant(p.por_dia, p.unidad)}/día</small>}</td>
                {veCostos && <td>{p.dias != null ? `${p.dias} días` : p.controla_inventario ? <small>sin ventas</small> : ''}{p.pedir > 0 && <><br /><small>pedir {cant(p.pedir, p.unidad)}</small></>}</td>}
                <td><Chip clase={ESTADO[p.estado][1]}>{ESTADO[p.estado][0]}</Chip>{p.detenido && <Chip clase="aviso">No se mueve</Chip>}</td>
                {veCostos && <td className="acciones"><button className="btn sec chico" onClick={() => setAjuste(p)}>Inventario</button>
                  <button className="btn sec chico" onClick={() => setEditar(p)}>Editar</button></td>}
              </tr>
            ))}
            {filtrada.length === 0 && <tr><td colSpan="7" className="vacio">Ningún producto coincide.</td></tr>}
          </tbody>
        </table>
      </div>
      {veCostos && (
        <div className="tarjeta">
          <h2>Cargar tu lista de productos de un jalón</h2>
          <p className="nota">Un CSV (de Excel: Guardar como CSV) con columnas <b>nombre</b> y <b>precio</b>, y si las tienes: código, costo, existencia, mínimo, categoría, unidad. Si el producto ya existe se actualiza su precio.</p>
          <Archivos alElegir={importa} multiple={false} acepta=".csv" texto="Arrastra tu lista en CSV" />
          {imp?.error && <Aviso tipo="error">{imp.error}</Aviso>}
          {imp && !imp.error && <Aviso tipo={imp.errores.length ? 'aviso' : 'ok'}>{imp.nuevos} nuevos y {imp.actualizados} actualizados.{imp.errores.length ? ' ' + imp.errores.slice(0, 3).join(' ') : ''}</Aviso>}
        </div>
      )}
      {editar && <FormaProducto prod={editar === 'nuevo' ? null : editar} provs={provs || []} alCerrar={() => setEditar(null)} alGuardar={() => { setEditar(null); recargar() }} />}
      {ajuste && <AjusteInventario prod={ajuste} alCerrar={() => { setAjuste(null); recargar() }} alGuardar={() => {}} />}
    </>
  )
}
