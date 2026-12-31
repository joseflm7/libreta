export class ErrorApi extends Error {
  constructor(mensaje, estado) { super(mensaje); this.estado = estado }
}

export async function api(ruta, { metodo = 'GET', datos } = {}) {
  let r
  try {
    r = await fetch(ruta, {
      method: metodo,
      credentials: 'same-origin',
      headers: { 'X-Libreta': '1', ...(datos !== undefined ? { 'Content-Type': 'application/json' } : {}) },
      body: datos !== undefined ? JSON.stringify(datos) : undefined,
    })
  } catch {
    throw new ErrorApi('Sin conexión con el sistema.', 0)
  }
  const tipo = r.headers.get('content-type') || ''
  const cuerpo = tipo.includes('json') ? await r.json() : await r.text()
  if (!r.ok) {
    let m = cuerpo?.detail ?? cuerpo
    if (Array.isArray(m)) m = m.map(x => x.msg).join('. ')
    throw new ErrorApi(typeof m === 'string' && m ? m : 'Algo salió mal. Intenta de nuevo.', r.status)
  }
  return cuerpo
}

export const get = r => api(r)
export const post = (r, datos = {}) => api(r, { metodo: 'POST', datos })
export const patch = (r, datos) => api(r, { metodo: 'PATCH', datos })
export const del = r => api(r, { metodo: 'DELETE' })

export async function subir(ruta, campos) {
  const fd = new FormData()
  for (const [k, v] of Object.entries(campos)) {
    if (Array.isArray(v)) v.forEach(x => fd.append(k, x))
    else if (v !== undefined && v !== null) fd.append(k, v)
  }
  let r
  try {
    r = await fetch(ruta, { method: 'POST', credentials: 'same-origin', headers: { 'X-Libreta': '1' }, body: fd })
  } catch { throw new ErrorApi('Sin conexión con el sistema.', 0) }
  const cuerpo = (r.headers.get('content-type') || '').includes('json') ? await r.json() : await r.text()
  if (!r.ok) {
    let m = cuerpo?.detail ?? cuerpo
    if (Array.isArray(m)) m = m.map(x => x.msg).join('. ')
    throw new ErrorApi(typeof m === 'string' && m ? m : 'No se pudo subir el archivo.', r.status)
  }
  return cuerpo
}

export const put = (r, datos) => api(r, { metodo: 'PUT', datos })

export const pesos = n => (n < 0 ? '-$' : '$') + Math.abs(n || 0).toLocaleString('es-MX', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
export const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
export const textoPeriodo = p => { if (!p) return ''; const [a, m] = p.split('-'); return `${MESES[+m - 1]} ${a}` }
export const moverPeriodo = (p, n) => {
  const [a, m] = p.split('-').map(Number)
  const t = a * 12 + (m - 1) + n
  return `${Math.floor(t / 12)}-${String(t % 12 + 1).padStart(2, '0')}`
}
export const hoyISO = () => { const d = new Date(); return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10) }
export const periodoAnterior = () => moverPeriodo(hoyISO().slice(0, 7), -1)
export const fecha = iso => iso ? new Date(iso.length === 10 ? iso + 'T12:00' : iso).toLocaleDateString('es-MX', { day: 'numeric', month: 'short', year: 'numeric' }) : ''
export const fechaHora = iso => iso ? new Date(iso).toLocaleString('es-MX', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : ''
export const diaSemana = iso => new Date(iso + 'T12:00').toLocaleDateString('es-MX', { weekday: 'short', day: 'numeric', month: 'short' })
export const tamano = b => b > 1048576 ? (b / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(b / 1024)) + ' KB'

export const UNIDAD = { pieza: 'pza', kg: 'kg', litro: 'L', metro: 'm', servicio: 'serv.' }
export const cant = (n, u) => (u === 'pieza' || u === 'servicio' ? Math.round(n) : Math.round(n * 1000) / 1000).toLocaleString('es-MX') + ' ' + (UNIDAD[u] || '')
export const hora = iso => iso ? new Date(iso).toLocaleTimeString('es-MX', { hour: '2-digit', minute: '2-digit' }) : ''
export const wa = (tel, texto) => `https://wa.me/${(tel || '').length === 10 ? '52' + tel : tel}?text=${encodeURIComponent(texto)}`
