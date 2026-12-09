import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeftRight, PackagePlus } from 'lucide-react'
import { Aviso, Button, Card, Cargando, EmptyState, Field, PageHeader, ProductImage, Select, Skeleton, StatCard, clasesBoton } from '../../../components/ui'
import { getSession } from '../../auth/session'
import { useHerramientas } from '../../catalogo/hooks/useHerramientas'
import { useSucursales } from '../../usuarios/hooks/useSucursales'
import { MovimientoForm } from '../components/MovimientoForm'
import { HistorialMovimientos } from '../components/HistorialMovimientos'
import { AjusteForm } from '../components/AjusteForm'
import { useStock } from '../hooks/useMovimientos'
import { desgloseCajas } from '../formato'
import { puedeAjustarStock, sucursalDelHistorial, sucursalFijaDeAjuste, sucursalFijaDeMovimiento } from '../permisos'
import type { Herramienta } from '../../catalogo/api/catalogoApi'

// Entradas y salidas de inventario (HU9) + historial y stock por
// herramienta (HU11). Todos los roles registran entradas/salidas; nadie
// edita ni borra un movimiento: un error se corrige con un ajuste, en una
// sección aparte visible solo para Administrador/Supervisor. Lo que llega en
// un pedido se carga junto en "Ingreso por lote" (HU10, /movimientos/lote).
// Una herramienta inactiva se puede elegir (aparte) solo para ver su stock
// e historial: no se registran movimientos con ella.

function StockPorSucursal({ herramienta }: { herramienta: Herramienta }) {
  const { data: stock, isLoading } = useStock(herramienta.id)
  if (isLoading) {
    return (
      <Cargando etiqueta="Cargando stock">
        <div className="grid grid-cols-2 gap-5">
          {[0, 1].map((i) => <Skeleton key={i} className="h-[124px] rounded-[26px]" />)}
        </div>
      </Cargando>
    )
  }
  return (
    <div className="grid grid-cols-2 gap-5">
      {stock?.map((s) => (
        <StatCard
          key={s.sucursal_id}
          etiqueta={`Stock en ${s.sucursal_nombre}`}
          valor={s.unidades}
          unidad="unidades"
          nota={herramienta.unidades_por_caja > 1 ? desgloseCajas(s.cajas_completas, s.unidades_sueltas) : undefined}
        />
      ))}
    </div>
  )
}

export function MovimientosPage() {
  const session = getSession()
  const catalogo = useHerramientas()
  const { data: herramientas, isLoading } = catalogo
  const listaSucursales = useSucursales()
  const { data: sucursales } = listaSucursales
  const [herramientaId, setHerramientaId] = useState<number | null>(null)

  const herramienta = herramientas?.find((h) => h.id === herramientaId) ?? null
  const activas = herramientas?.filter((h) => h.activa) ?? []
  const inactivas = herramientas?.filter((h) => !h.activa) ?? []
  const sucursalFija = session ? sucursalFijaDeMovimiento(session.rol, session.sucursal_id) : null
  const puedeAjustar = session ? puedeAjustarStock(session.rol) : false
  const sucursalAjuste = session ? sucursalFijaDeAjuste(session.rol, session.sucursal_id) : null
  const sucursalHistorial = session ? sucursalDelHistorial(session.rol, session.sucursal_id) : null

  return (
    <>
      <PageHeader
        migas={['Inventario', 'Movimientos']}
        titulo="Movimientos"
        subtitulo="Entradas y salidas por herramienta, con su stock en cada sucursal."
        acciones={
          <Link to="/movimientos/lote" className={clasesBoton()}>
            <PackagePlus size={16} aria-hidden />
            Ingreso por lote
          </Link>
        }
      />

      {/* N° 22: sin esto, un fallo dejaba el select vacío (o la página sin
          formulario, si fallaban las sucursales) sin explicación. */}
      {catalogo.isError && (
        <Aviso tono="error" accion={<Button tamano="sm" onClick={() => catalogo.refetch()}>Reintentar</Button>}>
          No se pudo cargar el catálogo de herramientas.
        </Aviso>
      )}
      {listaSucursales.isError && (
        <Aviso tono="error" accion={<Button tamano="sm" onClick={() => listaSucursales.refetch()}>Reintentar</Button>}>
          No se pudieron cargar las sucursales.
        </Aviso>
      )}

      <Card className="flex items-center gap-5">
        {herramienta ? (
          <ProductImage src={herramienta.imagen} alt={herramienta.nombre} tamano="mediana" />
        ) : (
          <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-chip bg-soft text-softink">
            <ArrowLeftRight size={26} aria-hidden />
          </div>
        )}
        <Field etiqueta="Herramienta" className="max-w-xl flex-1">
          {isLoading ? (
            <Skeleton className="h-10 w-full rounded-campo" />
          ) : (
            <Select
              value={herramientaId ?? ''}
              onChange={(event) => setHerramientaId(event.target.value ? Number(event.target.value) : null)}
            >
              <option value="">Selecciona una herramienta</option>
              {activas.map((h) => (
                <option key={h.id} value={h.id}>{h.codigo} · {h.nombre}</option>
              ))}
              {inactivas.length > 0 && (
                <optgroup label="Inactivas (solo historial)">
                  {inactivas.map((h) => (
                    <option key={h.id} value={h.id}>{h.codigo} · {h.nombre}</option>
                  ))}
                </optgroup>
              )}
            </Select>
          )}
        </Field>
      </Card>

      {herramientas?.length === 0 && (
        <Card sinPadding>
          <EmptyState
            icono={ArrowLeftRight}
            titulo="No hay herramientas en el catálogo"
            ayuda="Para registrar movimientos, primero carga una herramienta."
            accion={<Link to="/catalogo" className={clasesBoton()}>Ir al catálogo</Link>}
          />
        </Card>
      )}

      {herramientas && herramientas.length > 0 && !herramienta && (
        <Card sinPadding>
          <EmptyState icono={ArrowLeftRight} titulo="Elige una herramienta" ayuda="Verás su stock por sucursal, su historial y el formulario para registrar." />
        </Card>
      )}

      {herramienta && sucursales && (
        <div className="grid grid-cols-[400px_minmax(0,1fr)] items-start gap-5">
          <div className="space-y-5">
            {herramienta.activa ? (
              <>
                {/* key: al cambiar de herramienta el formulario arranca limpio */}
                <MovimientoForm key={herramienta.id} herramienta={herramienta} sucursales={sucursales} sucursalFija={sucursalFija} />
                {puedeAjustar && <AjusteForm key={`ajuste-${herramienta.id}`} herramienta={herramienta} sucursales={sucursales} sucursalFija={sucursalAjuste} />}
              </>
            ) : (
              <Aviso tono="info">
                Esta herramienta está inactiva: se consulta su stock e historial, pero no se registran movimientos. Un
                Administrador puede reactivarla desde el catálogo.
              </Aviso>
            )}
          </div>
          <div className="space-y-5">
            <StockPorSucursal herramienta={herramienta} />
            <HistorialMovimientos key={herramienta.id} herramienta={herramienta} sucursales={sucursales} soloSucursal={sucursalHistorial} />
          </div>
        </div>
      )}
    </>
  )
}
