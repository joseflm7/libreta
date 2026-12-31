import { fechaHora, get, pesos } from '../api.js'
import { Aviso, Cargando, usaDatos } from '../comunes.jsx'

export default function Cuenta({ token }) {
  const [d, error] = usaDatos(() => get(`/api/publico/cuenta/${token}`), [token])
  if (error) return <div className="cuenta-pub"><Aviso tipo="error">{error}</Aviso></div>
  if (!d) return <div className="cuenta-pub"><Cargando /></div>
  return (
    <div className="cuenta-pub">
      <header><b>{d.negocio.nombre}</b>{d.negocio.direccion && <small>{d.negocio.direccion}</small>}</header>
      <p>Hola, {d.cliente}. Este es tu estado de cuenta al {fechaHora(d.al)}.</p>
      <div className="saldo"><span>Saldo pendiente</span><b>{pesos(d.saldo)}</b></div>
      {d.negocio.datos_pago && d.saldo > 0 && <div className="pago"><span>Puedes pagar con</span><b>{d.negocio.datos_pago}</b></div>}
      <table className="tabla compacta">
        <thead><tr><th>Fecha</th><th>Movimiento</th><th className="num">Importe</th></tr></thead>
        <tbody>{[...d.movimientos].reverse().map((m, i) => <tr key={i}><td>{fechaHora(m.momento)}</td><td>{m.tipo === 'compra' ? `Compra (folio ${m.folio})` : 'Abono'}</td>
          <td className="num">{m.cargo ? pesos(m.cargo) : `−${pesos(m.abono)}`}</td></tr>)}
          {d.movimientos.length === 0 && <tr><td colSpan="3" className="vacio">Sin movimientos.</td></tr>}</tbody>
      </table>
      {d.negocio.telefono && <p className="nota">¿Dudas? Llama o escribe al {d.negocio.telefono}.</p>}
    </div>
  )
}
