import { httpClient } from '../../../shared/api/httpClient'
import type { Pagina } from '../../../shared/api/paginacion'

// Espeja los serializers de movimientos
// (backend/apps/movimientos/interfaces/api/serializers.py).
// ENTRADA/SALIDA: operación normal del mostrador. AJUSTE_*: corrección de
// stock (solo Administrador/Supervisor, con motivo).
export type TipoOperacion = 'ENTRADA' | 'SALIDA'
// TRANSFERENCIA_*: los genera el backend al completar una transferencia.
export type TipoMovimiento =
  | TipoOperacion
  | 'AJUSTE_POSITIVO'
  | 'AJUSTE_NEGATIVO'
  | 'TRANSFERENCIA_SALIDA'
  | 'TRANSFERENCIA_ENTRADA'
export type TipoUnidad = 'UNIDAD' | 'CAJA'

export interface Movimiento {
  id: number
  herramienta: number
  sucursal: number
  usuario: number
  usuario_username: string
  tipo_movimiento: TipoMovimiento
  tipo_unidad: TipoUnidad
  cantidad: number
  // Equivalente en unidades sueltas fijado al registrar (lo que cuenta
  // para el stock).
  cantidad_unidades: number
  // Por qué se corrigió el stock en un ajuste, el número de transferencia o
  // "Ingreso por lote: <referencia>"; vacío en las demás entradas y salidas.
  motivo: string
  creado_en: string
}

export interface RegistrarMovimientoPayload {
  herramienta: number
  sucursal: number
  tipo_movimiento: TipoOperacion
  tipo_unidad: TipoUnidad
  cantidad: number
}

export interface RegistrarAjustePayload {
  herramienta: number
  sucursal: number
  sentido: 'POSITIVO' | 'NEGATIVO'
  tipo_unidad: TipoUnidad
  cantidad: number
  motivo: string
}

// Ingreso por lote (HU10): varias entradas de una sucursal juntas.
export interface LineaLotePayload {
  herramienta: number
  tipo_unidad: TipoUnidad
  cantidad: number
}

export interface RegistrarLotePayload {
  sucursal: number
  referencia: string
  lineas: LineaLotePayload[]
}

export interface StockEnSucursal {
  herramienta_id: number
  sucursal_id: number
  sucursal_nombre: string
  unidades: number
  cajas_completas: number
  unidades_sueltas: number
}

const URL = '/movimientos/'

// Paginado (N° 19): 50 por página por defecto, hasta 100.
export async function listarMovimientos(
  filtros: { herramienta?: number; sucursal?: number; pagina?: number; tamano?: number } = {},
): Promise<Pagina<Movimiento>> {
  const { data } = await httpClient.get<Pagina<Movimiento>>(URL, { params: filtros })
  return data
}

// Solo alta: los movimientos no se editan ni se borran (el backend
// responde 405). Un error se corrige con un movimiento nuevo.
export async function registrarMovimiento(payload: RegistrarMovimientoPayload): Promise<Movimiento> {
  const { data } = await httpClient.post<Movimiento>(URL, payload)
  return data
}

// Endpoint aparte del de entradas/salidas: el backend responde 403 si
// quien lo llama no es Administrador ni Supervisor.
export async function registrarAjuste(payload: RegistrarAjustePayload): Promise<Movimiento> {
  const { data } = await httpClient.post<Movimiento>(`${URL}ajustes/`, payload)
  return data
}

export async function consultarStock(herramienta: number): Promise<StockEnSucursal[]> {
  const { data } = await httpClient.get<StockEnSucursal[]>(`${URL}stock/`, { params: { herramienta } })
  return data
}

// Todas las entradas en una sola transacción: si una línea tiene error, el
// backend no guarda ninguna y devuelve 400 con { lineas: [{...}, {...}] },
// un objeto de errores por línea, en el mismo orden.
export async function registrarLote(payload: RegistrarLotePayload): Promise<Movimiento[]> {
  const { data } = await httpClient.post<Movimiento[]>(`${URL}lote/`, payload)
  return data
}
