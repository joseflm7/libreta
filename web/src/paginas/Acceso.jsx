import { useState } from 'react'
import { post } from '../api.js'
import { Aviso, Campo } from '../comunes.jsx'

export default function Acceso({ estado, alEntrar }) {
  const [modo, setModo] = useState(estado.configurado ? 'entrar' : 'registro')
  const [f, setF] = useState({ negocio: '', giro: '', nombre: '', correo: '', contrasena: '' })
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const cambia = k => e => setF({ ...f, [k]: e.target.value })
  const envia = async e => {
    e.preventDefault()
    setError('')
    setOcupado(true)
    try {
      if (modo === 'registro') await post('/api/registro', f)
      else await post('/api/sesion', { correo: f.correo, contrasena: f.contrasena })
      await alEntrar()
    } catch (err) { setError(err.message) } finally { setOcupado(false) }
  }
  return (
    <div className="acceso">
      <section className="acceso-lado">
        <img src="/icono.svg" alt="" width="64" height="64" />
        <h1>Libreta</h1>
        <p>La libreta de tu negocio, pero que piensa por ti.</p>
        <ul>
          <li>Cobra rápido con lector de código de barras o la cámara del celular.</li>
          <li>Te avisa qué se va a acabar y te arma el pedido para mandarlo por WhatsApp al proveedor.</li>
          <li>El fiado con límite por cliente y un enlace para que vea cuánto debe.</li>
          <li>Corte de caja a ciegas y alertas de cancelaciones y descuentos, aunque no estés.</li>
        </ul>
      </section>
      <section className="acceso-forma">
        <form className="tarjeta forma" onSubmit={envia}>
          <h2>{modo === 'registro' ? 'Registra tu negocio' : 'Entrar'}</h2>
          {modo === 'registro' && <>
            <div className="rejilla2">
              <Campo etiqueta="Nombre del negocio"><input value={f.negocio} onChange={cambia('negocio')} required /></Campo>
              <Campo etiqueta="Giro"><input value={f.giro} onChange={cambia('giro')} placeholder="Abarrotes, ferretería, papelería…" /></Campo>
            </div>
            <Campo etiqueta="Tu nombre"><input value={f.nombre} onChange={cambia('nombre')} required autoComplete="name" /></Campo>
          </>}
          <Campo etiqueta="Correo"><input type="email" value={f.correo} onChange={cambia('correo')} required autoComplete="email" /></Campo>
          <Campo etiqueta="Contraseña" ayuda={modo === 'registro' ? 'Al menos 8 caracteres.' : null}>
            <input type="password" value={f.contrasena} onChange={cambia('contrasena')} required minLength={modo === 'registro' ? 8 : 1}
                   autoComplete={modo === 'registro' ? 'new-password' : 'current-password'} /></Campo>
          <Aviso tipo="error">{error}</Aviso>
          <button className="btn grande" disabled={ocupado}>{ocupado ? 'Un momento…' : modo === 'registro' ? 'Crear mi negocio' : 'Entrar'}</button>
          {estado.registro_abierto && estado.configurado && (
            <button type="button" className="enlace" onClick={() => setModo(modo === 'registro' ? 'entrar' : 'registro')}>
              {modo === 'registro' ? 'Ya tengo cuenta' : 'Registrar otro negocio'}</button>
          )}
        </form>
      </section>
    </div>
  )
}
