import { useState } from 'react'
import { fechaHora, get, patch, post } from '../api.js'
import { Aviso, Campo, Cargando, Chip, Descarga, usaDatos } from '../comunes.jsx'

const ROL = { dueno: 'Dueño', encargado: 'Encargado', cajero: 'Cajero' }

export default function Ajustes({ yo, recargarYo }) {
  const n = yo.negocio
  const [f, setF] = useState({ nombre: n.nombre, giro: n.giro, telefono: n.telefono, direccion: n.direccion, rfc: n.rfc, mensaje_ticket: n.mensaje_ticket,
                               datos_pago: n.datos_pago, descuento_libre: n.descuento_libre, dias_credito: n.dias_credito })
  const [msg, setMsg] = useState(null)
  const [us, , ru] = usaDatos(() => get('/api/usuarios'), [])
  const [bit] = usaDatos(() => yo.rol === 'dueno' ? get('/api/bitacora') : Promise.resolve(null), [])
  const [nu, setNu] = useState({ nombre: '', correo: '', rol: 'cajero', contrasena: '' })
  const [msgU, setMsgU] = useState(null)
  const dueno = yo.rol === 'dueno'
  const cambia = k => e => setF({ ...f, [k]: e.target.value })
  const guarda = async e => {
    e.preventDefault()
    try { await patch('/api/negocio', { ...f, descuento_libre: +f.descuento_libre, dias_credito: +f.dias_credito }); setMsg({ t: 'ok', m: 'Guardado.' }); recargarYo() }
    catch (err) { setMsg({ t: 'error', m: err.message }) }
  }
  const alta = async e => {
    e.preventDefault()
    try { await post('/api/usuarios', nu); setNu({ nombre: '', correo: '', rol: 'cajero', contrasena: '' }); setMsgU({ t: 'ok', m: 'Usuario creado.' }); ru() }
    catch (err) { setMsgU({ t: 'error', m: err.message }) }
  }
  return (
    <>
      <div className="titulo-pagina"><div><h1>Ajustes</h1></div>{dueno && yo.modo === 'local' && <Descarga href="/api/respaldo">Descargar respaldo</Descarga>}</div>
      <div className="dos-col">
        <div>
          <form className="tarjeta forma" onSubmit={guarda}>
            <h2>Tu negocio</h2>
            <div className="rejilla2">
              <Campo etiqueta="Nombre"><input value={f.nombre} onChange={cambia('nombre')} disabled={!dueno} /></Campo>
              <Campo etiqueta="Giro"><input value={f.giro} onChange={cambia('giro')} disabled={!dueno} /></Campo>
              <Campo etiqueta="Teléfono"><input value={f.telefono} onChange={cambia('telefono')} disabled={!dueno} /></Campo>
              <Campo etiqueta="RFC"><input value={f.rfc} onChange={cambia('rfc')} disabled={!dueno} /></Campo>
            </div>
            <Campo etiqueta="Dirección (sale en el ticket)"><input value={f.direccion} onChange={cambia('direccion')} disabled={!dueno} /></Campo>
            <Campo etiqueta="Mensaje del ticket"><input value={f.mensaje_ticket} onChange={cambia('mensaje_ticket')} disabled={!dueno} /></Campo>
            <Campo etiqueta="Datos para que te paguen" ayuda="CLABE o liga de pago; tus clientes la ven en su estado de cuenta"><input value={f.datos_pago} onChange={cambia('datos_pago')} disabled={!dueno} /></Campo>
            <div className="rejilla2">
              <Campo etiqueta="Descuento que un cajero da sin permiso (%)"><input type="number" min="0" max="100" value={f.descuento_libre} onChange={cambia('descuento_libre')} disabled={!dueno} /></Campo>
              <Campo etiqueta="Días de crédito antes de marcar vencido"><input type="number" min="1" max="120" value={f.dias_credito} onChange={cambia('dias_credito')} disabled={!dueno} /></Campo>
            </div>
            {msg && <Aviso tipo={msg.t}>{msg.m}</Aviso>}
            {dueno && <div className="botones"><button className="btn">Guardar</button></div>}
          </form>
        </div>
        <div>
          <div className="tarjeta">
            <h2>Equipo</h2>
            <table className="tabla compacta"><tbody>
              {(us || []).map(u => <tr key={u.id} className={u.activo ? '' : 'tenue'}><td><b>{u.nombre}</b><br /><small>{u.correo}</small></td><td>{ROL[u.rol]}</td>
                <td className="acciones">{dueno && u.activo && u.id !== yo.id ? <button className="enlace" onClick={async () => { await post(`/api/usuarios/${u.id}/desactivar`); ru() }}>Quitar acceso</button> : null}</td></tr>)}
            </tbody></table>
            {dueno && (
              <form className="forma" onSubmit={alta} style={{ marginTop: '.8rem' }}>
                <div className="rejilla2">
                  <Campo etiqueta="Nombre"><input value={nu.nombre} onChange={e => setNu({ ...nu, nombre: e.target.value })} required /></Campo>
                  <Campo etiqueta="Correo"><input type="email" value={nu.correo} onChange={e => setNu({ ...nu, correo: e.target.value })} required /></Campo>
                  <Campo etiqueta="Puesto" ayuda="El cajero no ve costos, ganancias ni el pulso, y su corte es a ciegas"><select value={nu.rol} onChange={e => setNu({ ...nu, rol: e.target.value })}>
                    <option value="cajero">Cajero</option><option value="encargado">Encargado</option></select></Campo>
                  <Campo etiqueta="Contraseña"><input type="password" minLength={8} value={nu.contrasena} onChange={e => setNu({ ...nu, contrasena: e.target.value })} required autoComplete="new-password" /></Campo>
                </div>
                {msgU && <Aviso tipo={msgU.t}>{msgU.m}</Aviso>}
                <div className="botones"><button className="btn sec">Agregar</button></div>
              </form>
            )}
          </div>
          {bit && (
            <div className="tarjeta">
              <h2>Bitácora</h2>
              <p className="nota">Cada acción importante queda encadenada y nadie la puede editar. {bit.verificacion.integra ? <Chip clase="ok">Íntegra · {bit.verificacion.total}</Chip> : <Chip clase="mal">Alterada</Chip>}</p>
              <table className="tabla compacta"><tbody>
                {bit.eventos.slice(0, 40).map(b => <tr key={b.seq}><td><small>{fechaHora(b.momento)}</small></td><td>{b.accion.replaceAll('_', ' ')}<br /><small>{b.usuario}</small></td></tr>)}
              </tbody></table>
            </div>
          )}
        </div>
      </div>
    </>
  )
}
