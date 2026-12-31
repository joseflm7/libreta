# Libreta · Administración para tu negocio

Libreta reemplaza la libreta donde se anotan las ventas y lo fiado. Sirve para cualquier negocio que vende en mostrador (abarrotes, ferretería, papelería, farmacia, refaccionaria) y está pensada para cómo se trabaja en México. Además de guardar lo que pasó, le dice al dueño qué hacer hoy.

![Pulso del negocio](docs/pulso.png)

## Lo que la hace diferente

**Inventario que se pide solo**
- Mide qué tan rápido se vende cada producto en las últimas 4 semanas.
- Le suma los días que tarda cada proveedor en entregar y avisa *antes* de que se acabe.
- Arma el pedido por proveedor con cantidades sugeridas, listo para mandarlo por WhatsApp.
- Al recibir la mercancía recalcula el **costo promedio ponderado**.
- Avisa si un proveedor subió el precio o si ya estás vendiendo con pérdida.

**El fiado bajo control**
- Cada cliente tiene un límite de crédito, y la caja no deja pasarlo sin autorización.
- Las deudas más viejas se pagan primero, y las de más de *N* días se marcan como vencidas.
- Cada cliente tiene un **enlace a su estado de cuenta** que puede ver en el celular, con los datos para pagar por transferencia.

**Vigilancia aunque no estés**
- Las ventas **no se pueden borrar**: solo se cancelan, con motivo.
- Los descuentos arriba del límite, los cambios de precio y fiarle a quien no tiene crédito piden la contraseña del dueño o del encargado.
- El **corte de caja es a ciegas**: el cajero cuenta billetes y monedas sin saber cuánto debería haber.
- Todo queda en una **bitácora encadenada** que nadie puede editar. En el pulso aparecen las cancelaciones, los faltantes de caja y los descuentos autorizados.

**Números que importan**
- **Qué hacer hoy**: lo que se agotó y cuánto dejas de vender, a quién cobrar, el dinero detenido en mercancía que no se mueve y los productos con margen bajo.
- **Horas fuertes** del negocio, por día y hora.
- **Lo que más dinero deja**, que no es lo mismo que lo que más se vende.
- **Ganancia real del mes**: ventas menos costo de lo vendido, gastos y mermas.
- Un **Excel para el contador** con ventas por día y forma de pago, tickets, gastos, compras y un IVA estimado.

**Cobrar rápido**
- Lector de código de barras, o la **cámara del celular** en Chrome para Android.
- Productos a granel por kilo, ventas libres y pago mixto (efectivo, tarjeta, transferencia y fiado).
- Ticket impreso de 58 mm o por WhatsApp.

| | |
|---|---|
| ![Caja](docs/vender.png) | ![Pedidos](docs/pedidos.png) |
| ![Corte a ciegas del cajero](docs/caja-cajero.png) | ![Estado de cuenta del cliente](docs/estado-de-cuenta.png) |

## Cómo se usa

**En Windows**
- Descarga `Libreta.exe` de *Releases* y ábrelo en la computadora de la caja.
- Las tabletas y celulares del mismo Wi-Fi entran con la dirección que aparece en la ventana.
- Los datos quedan en `%LOCALAPPDATA%\Libreta`, con un respaldo diario.

**En la nube**
- Usa el `Dockerfile` con un disco en `/datos`.
- En la nube pueden convivir varios negocios, y el enlace de estado de cuenta funciona desde cualquier lugar.

**Para desarrollar**
```bash
pip install -r requirements-dev.txt
python -m pytest -q
LIBRETA_DB=demo.sqlite3 python scripts/demo.py     # dueño demo@libreta.mx / demostracion · cajero caja@libreta.mx / cajero-demo
cd web && npm ci && npm run build && cd ..
LIBRETA_DB=demo.sqlite3 uvicorn app.main:app --port 8018
```

Todos los datos de la demostración y de las capturas son ficticios.

Hecho por José Francisco López Macías · [joseflm7.github.io](https://joseflm7.github.io)
