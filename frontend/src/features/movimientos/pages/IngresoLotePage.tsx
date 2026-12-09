import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { isAxiosError } from 'axios'
import { ArrowLeft, PackagePlus, Plus, Trash2 } from 'lucide-react'
import {
  Aviso,
  Button,
  Card,
  CardHeader,
  Field,
  IconButton,
  Input,
  PageHeader,
  Select,
  Skeleton,
  Table,
  THead,
  Td,
  Th,
  Tr,
  clasesBoton,
} from '../../../components/ui'
import { getSession } from '../../auth/session'
import { useHerramientasActivas } from '../../catalogo/hooks/useHerramientas'
import { useSucursales } from '../../usuarios/hooks/useSucursales'
import { mensajeDeError } from '../../../shared/api/errores'
import { CANTIDAD, LOTE, propsEntero, reglas } from '../../../shared/validacion'
import type { TipoUnidad } from '../api/movimientosApi'
import { useRegistrarLote } from '../hooks/useMovimientos'
import { sucursalFijaDeMovimiento } from '../permisos'

// Ingreso de mercadería por lote (HU10): todo lo que llegó en un pedido,
// en varias filas, se registra de una vez. El backend guarda todas las
// entradas en una sola transacción: si una fila tiene error, no se guarda
// ninguna y el error aparece en su fila. Mismos permisos que una entrada:
// el Empleado y el Supervisor, solo en su sucursal.

interface Fila {
  id: number
  herramienta: string
  unidad: TipoUnidad
  cantidad: string
}

type ErroresFila = Partial<Record<'herramienta' | 'cantidad' | 'tipo_unidad', string>>

let siguienteId = 1
const filaVacia = (): Fila => ({ id: siguienteId++, herramienta: '', unidad: 'UNIDAD', cantidad: '' })

function erroresLocales(filas: Fila[]): ErroresFila[] {
  const primera = new Map<string, number>()
  return filas.map((f, i) => {
    const e: ErroresFila = {}
    if (!f.herramienta) e.herramienta = 'Elige una herramienta.'
    else if (primera.has(f.herramienta)) e.herramienta = `Ya está en la fila ${primera.get(f.herramienta)! + 1}: suma las cantidades ahí.`
    else primera.set(f.herramienta, i)
    const cantidad = reglas.entero(f.cantidad, CANTIDAD)
    if (cantidad) e.cantidad = cantidad
    return e
  })
}

// 400 del backend: { lineas: [{campo: [msg]}, ...] } por fila, o
// { lineas: ["msg"] } / { sucursal: [...] } / { referencia: [...] } generales.
function erroresDelLote(error: unknown) {
  const porFila: ErroresFila[] = []
  const generales: Record<string, string> = {}
  if (!isAxiosError(error) || error.response?.status !== 400) return { porFila, generales }
  const datos = (error.response.data ?? {}) as Record<string, unknown>
  for (const [campo, valor] of Object.entries(datos)) {
    if (campo === 'lineas' && Array.isArray(valor) && valor.some((v) => typeof v === 'object' && v !== null)) {
      valor.forEach((v, i) => {
        porFila[i] = Object.fromEntries(
          Object.entries((v ?? {}) as Record<string, string[]>).map(([c, m]) => [c, Array.isArray(m) ? m.join(' ') : String(m)]),
        )
      })
    } else {
      generales[campo] = Array.isArray(valor) ? valor.join(' ') : String(valor)
    }
  }
  return { porFila, generales }
}

export function IngresoLotePage() {
  const session = getSession()
  const catalogo = useHerramientasActivas()
  const { data: herramientas, isLoading } = catalogo
  const listaSucursales = useSucursales()
  const { data: sucursales } = listaSucursales
  const sucursalFija = session ? sucursalFijaDeMovimiento(session.rol, session.sucursal_id) : null

  const [sucursal, setSucursal] = useState(sucursalFija ? String(sucursalFija) : '')
  const [referencia, setReferencia] = useState('')
  const [filas, setFilas] = useState<Fila[]>(() => [filaVacia()])
  const [enviado, setEnviado] = useState(false)
  const [registradas, setRegistradas] = useState<number | null>(null)
  const { mutate, isPending, error, reset } = useRegistrarLote()

  const locales = erroresLocales(filas)
  const delServidor = erroresDelLote(error)
  const hayErroresLocales = !sucursal || locales.some((e) => Object.keys(e).length > 0)
  const porId = new Map(herramientas?.map((h) => [String(h.id), h]))
  const unidadesDe = (f: Fila) => {
    const n = Number(f.cantidad)
    if (!f.cantidad || !Number.isInteger(n)) return 0
    return f.unidad === 'CAJA' ? n * (porId.get(f.herramienta)?.unidades_por_caja ?? 1) : n
  }
  const totalUnidades = filas.reduce((suma, f) => suma + unidadesDe(f), 0)

  function tocar() {
    if (error) reset()
    setRegistradas(null)
  }
  function cambiarFila(id: number, cambios: Partial<Fila>) {
    setFilas((actual) => actual.map((f) => (f.id === id ? { ...f, ...cambios } : f)))
    tocar()
  }
  function quitarFila(id: number) {
    setFilas((actual) => (actual.length === 1 ? [filaVacia()] : actual.filter((f) => f.id !== id)))
    tocar()
  }
  function agregarFila() {
    setFilas((actual) => [...actual, filaVacia()])
    tocar()
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setEnviado(true)
    if (hayErroresLocales) return
    mutate(
      {
        sucursal: Number(sucursal),
        referencia: referencia.trim(),
        lineas: filas.map((f) => ({ herramienta: Number(f.herramienta), tipo_unidad: f.unidad, cantidad: Number(f.cantidad) })),
      },
      {
        onSuccess: (movimientos) => {
          setRegistradas(movimientos.length)
          setFilas([filaVacia()])
          setReferencia('')
          setEnviado(false)
        },
      },
    )
  }

  const errorDe = (i: number, campo: keyof ErroresFila) =>
    delServidor.porFila[i]?.[campo] ?? (enviado ? locales[i][campo] : undefined)
  // 403 (otra sucursal), red u otro error que no es de un campo.
  const es400 = isAxiosError(error) && error.response?.status === 400
  const errorGeneral =
    delServidor.generales.lineas ??
    (error && !es400 ? mensajeDeError(error, 'No se pudo registrar el lote. Intenta de nuevo.') : null)

  return (
    <>
      <PageHeader
        migas={['Inventario', 'Movimientos', 'Ingreso por lote']}
        titulo="Ingreso por lote"
        subtitulo="Todo lo que llegó en un pedido, en varias filas. Se guardan todas las entradas juntas o ninguna."
        acciones={
          <Link to="/movimientos" className={clasesBoton()}>
            <ArrowLeft size={16} aria-hidden />
            Movimientos
          </Link>
        }
      />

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

      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        <Card>
          <div className="grid grid-cols-2 gap-4">
            <Field etiqueta="Sucursal" obligatorio error={delServidor.generales.sucursal ?? (enviado && !sucursal ? 'Selecciona una sucursal.' : undefined)}>
              <Select
                value={sucursal}
                disabled={sucursalFija !== null}
                onChange={(event) => { setSucursal(event.target.value); tocar() }}
              >
                <option value="" disabled>Selecciona una sucursal</option>
                {sucursales?.map((s) => <option key={s.id} value={s.id}>{s.nombre}</option>)}
              </Select>
            </Field>
            <Field etiqueta="Referencia" opcional ayuda="Por ejemplo, el número de factura o guía del proveedor." error={delServidor.generales.referencia}>
              <Input
                value={referencia}
                maxLength={LOTE.referenciaMax}
                placeholder="Factura 0042"
                onChange={(event) => { setReferencia(event.target.value); tocar() }}
              />
            </Field>
          </div>
        </Card>

        <Card sinPadding>
          <CardHeader
            className="p-6 pb-2"
            titulo="Herramientas que llegaron"
            descripcion={`Hasta ${LOTE.lineasMax} filas. Una herramienta va en una sola fila.`}
            acciones={
              <Button type="button" onClick={agregarFila} disabled={filas.length >= LOTE.lineasMax}>
                <Plus size={16} aria-hidden />
                Agregar fila
              </Button>
            }
          />
          {isLoading ? (
            <div className="space-y-2 p-6"><Skeleton className="h-10 w-full" /><Skeleton className="h-10 w-full" /></div>
          ) : (
            <Table>
              <THead>
                <tr>
                  <Th className="w-10">#</Th>
                  <Th>Herramienta</Th>
                  <Th className="w-40">Unidad</Th>
                  <Th className="w-36">Cantidad</Th>
                  <Th numerico className="w-28">Unidades</Th>
                  <Th className="w-12"><span className="sr-only">Quitar</span></Th>
                </tr>
              </THead>
              <tbody>
                {filas.map((f, i) => {
                  const herramienta = porId.get(f.herramienta)
                  const errH = errorDe(i, 'herramienta')
                  const errC = errorDe(i, 'cantidad') ?? errorDe(i, 'tipo_unidad')
                  return (
                    <Tr key={f.id} className="align-top">
                      <Td className="pt-4 text-muted tabular-nums">{i + 1}</Td>
                      <Td>
                        <Select
                          aria-label={`Herramienta de la fila ${i + 1}`}
                          value={f.herramienta}
                          invalido={Boolean(errH)}
                          onChange={(event) => cambiarFila(f.id, { herramienta: event.target.value })}
                        >
                          <option value="">Selecciona una herramienta</option>
                          {herramientas?.map((h) => <option key={h.id} value={h.id}>{h.codigo} · {h.nombre}</option>)}
                        </Select>
                        {errH && <p className="mt-1 text-xs font-medium text-danger">{errH}</p>}
                      </Td>
                      <Td>
                        <Select
                          aria-label={`Unidad de la fila ${i + 1}`}
                          value={f.unidad}
                          onChange={(event) => cambiarFila(f.id, { unidad: event.target.value as TipoUnidad })}
                        >
                          <option value="UNIDAD">Unidades</option>
                          <option value="CAJA">Cajas{herramienta ? ` ×${herramienta.unidades_por_caja}` : ''}</option>
                        </Select>
                      </Td>
                      <Td>
                        <Input
                          {...propsEntero(CANTIDAD.min, CANTIDAD.max)}
                          aria-label={`Cantidad de la fila ${i + 1}`}
                          value={f.cantidad}
                          invalido={Boolean(errC)}
                          onChange={(event) => cambiarFila(f.id, { cantidad: event.target.value })}
                        />
                        {errC && <p className="mt-1 text-xs font-medium text-danger">{errC}</p>}
                      </Td>
                      <Td numerico className="pt-4">{unidadesDe(f) || '—'}</Td>
                      <Td className="pt-3">
                        <IconButton etiqueta={`Quitar la fila ${i + 1}`} peligro onClick={() => quitarFila(f.id)}>
                          <Trash2 size={16} aria-hidden />
                        </IconButton>
                      </Td>
                    </Tr>
                  )
                })}
              </tbody>
            </Table>
          )}
          <div className="flex items-center justify-between gap-4 border-t border-line px-6 py-4">
            <p className="text-sm text-muted">
              {filas.length} {filas.length === 1 ? 'fila' : 'filas'} ·{' '}
              <span className="font-semibold text-ink tabular-nums">{totalUnidades}</span> unidades en total
            </p>
            <Button type="submit" variante="primary" cargando={isPending} disabled={enviado && hayErroresLocales}>
              <PackagePlus size={16} aria-hidden />
              Registrar ingreso
            </Button>
          </div>
        </Card>

        {errorGeneral && <Aviso tono="error">{errorGeneral}</Aviso>}
        {delServidor.porFila.length > 0 && (
          <Aviso tono="error">Hay errores en algunas filas: no se registró ninguna entrada. Corrígelas y vuelve a intentar.</Aviso>
        )}
        {registradas !== null && (
          <Aviso tono="exito">
            Ingreso registrado: {registradas} {registradas === 1 ? 'entrada' : 'entradas'}. Ya se ven en el historial y en el stock.
          </Aviso>
        )}
      </form>
    </>
  )
}
