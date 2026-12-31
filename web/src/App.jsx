import { useCallback, useEffect, useState } from 'react'
import { del, get } from './api.js'
import { Cargando } from './comunes.jsx'
import Acceso from './paginas/Acceso.jsx'
import Vender from './paginas/Vender.jsx'
import Pulso from './paginas/Pulso.jsx'
import Productos from './paginas/Productos.jsx'
import Pedidos from './paginas/Pedidos.jsx'
import Clientes from './paginas/Clientes.jsx'
import Caja from './paginas/Caja.jsx'
import Numeros from './paginas/Numeros.jsx'
import Ajustes from './paginas/Ajustes.jsx'
import Cuenta from './paginas/Cuenta.jsx'

const PAGINAS = [
  { ruta: 'vender', texto: 'Vender', C: Vender, roles: ['dueno', 'encargado', 'cajero'], icono: 'M3 4h2l2.4 11.2a2 2 0 0 0 2 1.6h7.7a2 2 0 0 0 2-1.5L21 8H6M10 21a1 1 0 1 0 0-2a1 1 0 0 0 0 2M18 21a1 1 0 1 0 0-2a1 1 0 0 0 0 2' },
  { ruta: 'pulso', texto: 'Pulso', C: Pulso, roles: ['dueno', 'encargado'], icono: 'M3 12h4l3-8l4 16l3-8h4' },
  { ruta: 'productos', texto: 'Productos', C: Productos, roles: ['dueno', 'encargado', 'cajero'], icono: 'M21 8l-9-5l-9 5v8l9 5l9-5zM3 8l9 5l9-5M12 13v8' },
  { ruta: 'pedidos', texto: 'Pedidos y compras', C: Pedidos, roles: ['dueno', 'encargado'], icono: 'M3 7h13v10H3zM16 10h4l1 3v4h-5M7 20a2 2 0 1 0 0-4a2 2 0 0 0 0 4M17 20a2 2 0 1 0 0-4a2 2 0 0 0 0 4' },
  { ruta: 'clientes', texto: 'Clientes y fiado', C: Clientes, roles: ['dueno', 'encargado', 'cajero'], icono: 'M16 19v-1a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v1M9.5 10a3 3 0 1 0 0-6a3 3 0 0 0 0 6M21 19v-1a4 4 0 0 0-3-3.9' },
  { ruta: 'caja', texto: 'Caja y cortes', C: Caja, roles: ['dueno', 'encargado', 'cajero'], icono: 'M3 7h18v12H3zM3 11h18M7 15h3' },
  { ruta: 'numeros', texto: 'Números del mes', C: Numeros, roles: ['dueno', 'encargado'], icono: 'M4 20V10M10 20V4M16 20v-7M22 20H2' },
  { ruta: 'ajustes', texto: 'Ajustes', C: Ajustes, roles: ['dueno', 'encargado'], icono: 'M12 15a3 3 0 1 0 0-6a3 3 0 0 0 0 6M4 12h2M18 12h2M12 4v2M12 18v2M6.3 6.3l1.4 1.4M16.3 16.3l1.4 1.4M6.3 17.7l1.4-1.4M16.3 7.7l1.4-1.4' },
]
const ROL = { dueno: 'Dueño', encargado: 'Encargado', cajero: 'Cajero' }

function ruta() {
  const [r, q = ''] = window.location.hash.replace(/^#\/?/, '').split('?')
  const partes = r.split('/')
  return { partes, pagina: partes[0] || '', params: Object.fromEntries(new URLSearchParams(q)) }
}

export function ir(pagina, params) {
  window.location.hash = '/' + pagina + (params ? '?' + new URLSearchParams(params) : '')
}

export function Icono({ d, tam = 20 }) {
  return <svg width={tam} height={tam} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
              strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>
}

function Panel({ yo, recargar }) {
  const [loc, setLoc] = useState(ruta)
  const [menu, setMenu] = useState(false)
  useEffect(() => {
    const f = () => { setLoc(ruta()); setMenu(false) }
    window.addEventListener('hashchange', f)
    return () => window.removeEventListener('hashchange', f)
  }, [])
  const mias = PAGINAS.filter(p => p.roles.includes(yo.rol))
  const inicio = yo.rol === 'cajero' ? 'vender' : 'pulso'
  const pag = mias.find(p => p.ruta === loc.pagina) || mias.find(p => p.ruta === inicio)
  const C = pag.C
  const salir = async () => { await del('/api/sesion'); recargar() }
  return (
    <div className={`marco ${pag.ruta === 'vender' ? 'marco-caja' : ''}`}>
      <header className="barra-movil">
        <button className="btn sec chico" onClick={() => setMenu(!menu)} aria-expanded={menu}>Menú</button>
        <span className="marca-chica"><img src="/icono.svg" alt="" width="24" height="24" />{yo.negocio.nombre}</span>
      </header>
      <nav className={`lateral ${menu ? 'abierto' : ''}`} aria-label="Secciones">
        <div className="marca"><img src="/icono.svg" alt="" width="36" height="36" />
          <div><strong>Libreta</strong><small>{yo.negocio.nombre}</small></div></div>
        {mias.map(p => (
          <a key={p.ruta} href={`#/${p.ruta}`} className={p.ruta === pag.ruta ? 'activo' : ''} aria-current={p.ruta === pag.ruta ? 'page' : undefined}>
            <Icono d={p.icono} />{p.texto}
          </a>
        ))}
        <div className="pie-lateral">
          <span>{yo.nombre} · {ROL[yo.rol]}</span>
          <button className="enlace claro" onClick={salir}>Cerrar sesión</button>
          <small>Versión {yo.version}</small>
        </div>
      </nav>
      <main className="contenido">
        <C key={pag.ruta + JSON.stringify(loc.params)} yo={yo} params={loc.params} recargarYo={recargar} />
      </main>
    </div>
  )
}

export default function App() {
  const [loc, setLoc] = useState(ruta)
  const [estado, setEstado] = useState(null)
  const [yo, setYo] = useState(undefined)
  const recargar = useCallback(async () => {
    setEstado(await get('/api/estado'))
    try { setYo(await get('/api/yo')) } catch { setYo(null) }
  }, [])
  useEffect(() => {
    const f = () => setLoc(ruta())
    window.addEventListener('hashchange', f)
    return () => window.removeEventListener('hashchange', f)
  }, [])
  const publica = loc.pagina === 'cuenta'
  useEffect(() => { if (!publica) recargar().catch(() => setEstado({ error: true })) }, [publica, recargar])
  if (publica) return <Cuenta token={loc.partes[1]} />
  if (estado?.error) return <div className="centrado"><p>No se pudo conectar con el sistema. Revisa que el programa esté abierto.</p></div>
  if (!estado || yo === undefined) return <div className="centrado"><Cargando /></div>
  if (!yo) return <Acceso estado={estado} alEntrar={recargar} />
  return <Panel yo={yo} recargar={recargar} />
}
