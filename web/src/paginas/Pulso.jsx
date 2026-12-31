import { fechaHora, get, pesos } from '../api.js'
import { Aviso, Cargando, Chip, Kpi, usaDatos } from '../comunes.jsx'

const DIAS = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']

function Cambio({ hoy, antes }) {
  if (!antes) return <small>Sin datos para comparar</small>
  const pct = Math.round((hoy - antes) / antes * 100)
  return <small className={pct >= 0 ? 'sube' : 'baja'}>{pct >= 0 ? '▲' : '▼'} {Math.abs(pct)} % vs. el mismo día de la semana pasada</small>
}

function Calor({ calor }) {
  const max = Math.max(...calor.flat(), 1)
  const horas = [...Array(24).keys()].filter(h => calor.some(f => f[h] > 0))
  if (!horas.length) return <p className="nota">Todavía no hay ventas suficientes para ver tus horas fuertes.</p>
  const desde = Math.min(...horas), hasta = Math.max(...horas)
  const rango = [...Array(hasta - desde + 1).keys()].map(i => i + desde)
  let pico = [0, desde]
  calor.forEach((f, d) => rango.forEach(h => { if (f[h] > calor[pico[0]][pico[1]]) pico = [d, h] }))
  return (
    <>
      <div className="calor" style={{ gridTemplateColumns: `42px repeat(${rango.length}, minmax(14px, 1fr))` }} role="img"
           aria-label={`Tu hora más fuerte es el ${DIAS[pico[0]]} a las ${pico[1]}:00`}>
        <span />{rango.map(h => <span key={h} className="calor-h">{h % 2 === 0 ? h : ''}</span>)}
        {calor.map((f, d) => [<span key={'d' + d} className="calor-d">{DIAS[d]}</span>,
          ...rango.map(h => <span key={d + '-' + h} className="calor-c" title={`${DIAS[d]} ${h}:00 · ${pesos(f[h])}`}
                                  style={{ background: f[h] ? `rgba(232, 87, 42, ${0.12 + 0.88 * f[h] / max})` : '#f1f3f2' }} />)])}
      </div>
      <p className="nota">Tu momento más fuerte de las últimas 4 semanas: <b>{DIAS[pico[0]]} a las {pico[1]}:00</b>. Ten caja con cambio y producto a la mano.</p>
    </>
  )
}

export default function Pulso() {
  const [d, error] = usaDatos(() => get('/api/pulso'), [])
  if (error) return <Aviso tipo="error">{error}</Aviso>
  if (!d) return <Cargando />
  const a = d.alertas
  return (
    <>
      <div className="titulo-pagina"><div><h1>Pulso del negocio</h1>
        <p className="sub">{d.turno ? `Caja abierta por ${d.turno.nombre} desde ${fechaHora(d.turno.abierto)}.` : 'La caja está cerrada.'}</p></div></div>
      <div className="kpis">
        <div className="kpi"><span className="n">{pesos(d.hoy.ventas)}</span>vendido hoy<Cambio hoy={d.hoy.ventas} antes={d.semana_pasada.ventas} /></div>
        <div className="kpi"><span className="n">{pesos(d.hoy.utilidad)}</span>ganancia de hoy (venta menos costo)</div>
        <div className="kpi"><span className="n">{d.hoy.tickets}</span>tickets · promedio {pesos(d.hoy.ticket_promedio)}</div>
        <div className="kpi"><span className="n">{pesos(d.mes.neta)}</span>ganancia del mes después de gastos
          <small>{d.mes_anterior_mismo_dia.ventas ? `Vas en ${Math.round(d.mes.ventas / d.mes_anterior_mismo_dia.ventas * 100)} % de lo que llevabas el mes pasado a esta fecha` : ''}</small></div>
      </div>
      <div className="dos-col">
        <div>
          <div className="tarjeta hacer">
            <h2>Qué hacer hoy</h2>
            {d.hacer.length === 0 ? <p className="nota">Todo en orden. Nada urgente por ahora.</p> : (
              <ol>{d.hacer.map((h, i) => <li key={i}><a href={`#/${h.ir}`}>{h.texto}</a></li>)}</ol>
            )}
          </div>
          <div className="tarjeta"><h2>¿Cuándo vendes más?</h2><Calor calor={d.calor} /></div>
          <div className="tarjeta sin-relleno">
            <h2 style={{ padding: '1rem 1.2rem 0' }}>Lo que más dinero te deja (30 días)</h2>
            <p className="nota" style={{ padding: '0 1.2rem' }}>No es lo que más vendes: es lo que más ganancia deja después de su costo.</p>
            <table className="tabla compacta"><tbody>
              {d.top.map((t, i) => <tr key={i}><td>{i + 1}. {t.nombre}</td><td className="num">{pesos(t.venta)} vendido</td><td className="num"><b>{pesos(t.utilidad)}</b> ganancia</td></tr>)}
              {d.top.length === 0 && <tr><td className="vacio">Aún sin ventas.</td></tr>}
            </tbody></table>
          </div>
        </div>
        <div>
          <div className="tarjeta">
            <h2>Dinero que está afuera</h2>
            <dl className="cifras">
              <dt>Fiado por cobrar ({d.fiado.clientes} clientes)</dt><dd>{pesos(d.fiado.total)}</dd>
              <dt>Fiado vencido</dt><dd className={d.fiado.vencido ? 'rojo' : ''}>{pesos(d.fiado.vencido)}</dd>
              <dt>Mercancía en tu almacén (a costo)</dt><dd>{pesos(d.inventario.valor)}</dd>
              <dt>Mercancía que no se mueve hace 30 días</dt><dd className={d.inventario.detenido ? 'rojo' : ''}>{pesos(d.inventario.detenido)}</dd>
            </dl>
          </div>
          <div className="tarjeta">
            <h2>Vigilancia (7 días)</h2>
            <p className="nota">Lo que conviene revisar aunque no estés en el negocio.</p>
            {a.cancelaciones.length + a.diferencias.length + a.descuentos_autorizados.length === 0 && !a.mermas
              ? <p className="nota">Sin cancelaciones, diferencias de caja ni descuentos especiales.</p> : <>
                {a.cancelaciones.map((x, i) => <div key={'c' + i} className="alerta"><Chip clase="mal">Cancelación</Chip>
                  <span>Folio {x.folio} por {pesos(x.total)} · vendió {x.cajero}, canceló {x.quien} · «{x.motivo}»</span></div>)}
                {a.diferencias.map((x, i) => <div key={'d' + i} className="alerta"><Chip clase={x.diferencia < 0 ? 'mal' : 'aviso'}>{x.diferencia < 0 ? 'Faltante' : 'Sobrante'}</Chip>
                  <span>{pesos(Math.abs(x.diferencia))} en el corte de {x.nombre} · {fechaHora(x.cerrado)}</span></div>)}
                {a.descuentos_autorizados.map((x, i) => <div key={'a' + i} className="alerta"><Chip clase="info">Autorizado</Chip>
                  <span>Folio {x.folio}: descuento de {pesos(x.descuento)} a {x.cajero}, lo autorizó {x.autorizo}</span></div>)}
                {a.mermas > 0 && <div className="alerta"><Chip clase="aviso">Mermas</Chip><span>{pesos(a.mermas)} de mercancía perdida o faltante en conteos.</span></div>}
              </>}
          </div>
        </div>
      </div>
    </>
  )
}
