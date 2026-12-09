import { httpClient } from '../../../shared/api/httpClient'

// Espejan los serializers de indicadores
// (backend/apps/indicadores/interfaces/api/serializers.py). Cada indicador
// tiene su propia ruta en el backend (indicadores/interfaces/api/urls.py):
//   GET /api/indicadores/eoq/<herramienta_id>/
//   GET /api/indicadores/rop/<herramienta_id>/
//   GET /api/indicadores/abc/

export interface ResultadoEOQ {
  herramienta_id: number
  codigo: string
  nombre: string
  demanda_anual: number | null
  costo_pedido: number | null
  costo_almacenamiento_unitario: number | null
  unidades_por_caja: number
  // null si falta algún dato (ver datos_faltantes).
  eoq: number | null
  eoq_ajustado_cajas: number | null
  // HU21: ventas reales de los últimos 12 meses. Si hubo, son la D de la
  // fórmula (demanda_usada); si no, se usa la estimada del catálogo.
  demanda_observada: number
  demanda_usada: number | null
  fuente_demanda: 'OBSERVADA' | 'ESTIMADA'
  datos_faltantes: string[]
}

export interface ResultadoROP {
  herramienta_id: number
  codigo: string
  nombre: string
  demanda_anual: number | null
  demanda_observada: number
  demanda_usada: number | null
  fuente_demanda: 'OBSERVADA' | 'ESTIMADA'
  demanda_diaria_promedio: number | null
  lead_time_dias: number | null
  punto_reorden: number | null
  stock_total: number
  requiere_reorden: boolean
  datos_faltantes: string[]
}

export interface ClasificacionABC {
  herramienta_id: number
  codigo: string
  nombre: string
  unidades_vendidas: number
  porcentaje: number
  porcentaje_acumulado: number
  clase: 'A' | 'B' | 'C'
  // Unidades × costo unitario actual (el criterio de Reportes). null si
  // vendió sin costo cargado; DRF manda el decimal como texto.
  valor_vendido: string | null
  clase_por_valor: 'A' | 'B' | 'C' | null
}

export async function obtenerEOQ(herramientaId: number): Promise<ResultadoEOQ> {
  const { data } = await httpClient.get<ResultadoEOQ>(`/indicadores/eoq/${herramientaId}/`)
  return data
}

export async function obtenerROP(herramientaId: number): Promise<ResultadoROP> {
  const { data } = await httpClient.get<ResultadoROP>(`/indicadores/rop/${herramientaId}/`)
  return data
}

export async function obtenerClasificacionABC(): Promise<ClasificacionABC[]> {
  const { data } = await httpClient.get<ClasificacionABC[]>('/indicadores/abc/')
  return data
}

// --- Panel principal (HU24): GET /api/indicadores/panel/ ---

export interface AlertaReorden {
  herramienta_id: number
  codigo: string
  nombre: string
  stock_total: number
  punto_reorden: number
  // EOQ redondeado a cajas cerradas; null si faltan costos para calcularlo.
  pedido_sugerido: number | null
  unidades_por_caja: number
}

export interface HerramientaEstancada {
  herramienta_id: number
  codigo: string
  nombre: string
  sucursal_id: number
  sucursal_nombre: string
  stock: number
  dias_sin_venta: number
  nunca_vendida: boolean
}

export interface PanelAuditoria {
  total_alertas_stock: number
  total_herramientas_estancadas: number
  total_herramientas: number
  total_sucursales_activas: number
  herramientas_sin_datos_rop: number
  dias_para_estancamiento: number
  alertas: AlertaReorden[]
  estancadas: HerramientaEstancada[]
}

export async function obtenerPanel(): Promise<PanelAuditoria> {
  const { data } = await httpClient.get<PanelAuditoria>('/indicadores/panel/')
  return data
}

// --- Reposición por sucursal ---
//   GET /api/indicadores/eoq/<herramienta_id>/sucursales/
//   GET /api/indicadores/productos-para-pedir/?sucursal=<id>
// S, H y tiempo de entrega son los del catálogo; cambian la demanda (lo
// vendido en esa sucursal) y el stock.

export interface ReposicionSucursal {
  herramienta_id: number
  codigo: string
  nombre: string
  sucursal_id: number
  sucursal_nombre: string
  stock: number
  demanda_observada: number
  demanda_usada: number | null
  fuente_demanda: 'OBSERVADA' | 'ESTIMADA'
  punto_reorden: number | null
  eoq: number | null
  // Pedido sugerido: EOQ de la sucursal en cajas cerradas.
  eoq_ajustado_cajas: number | null
  unidades_por_caja: number
  requiere_reorden: boolean
  datos_faltantes: string[]
}

export interface EOQPorSucursal {
  general_eoq: ResultadoEOQ
  general_rop: ResultadoROP
  sucursales: ReposicionSucursal[]
}

export interface ProductosParaPedir {
  total_lineas: number
  total_herramientas: number
  herramientas_sin_datos: number
  lineas: ReposicionSucursal[]
}

export async function obtenerEOQPorSucursal(herramientaId: number): Promise<EOQPorSucursal> {
  const { data } = await httpClient.get<EOQPorSucursal>(`/indicadores/eoq/${herramientaId}/sucursales/`)
  return data
}

export async function obtenerProductosParaPedir(sucursal: number | null): Promise<ProductosParaPedir> {
  const { data } = await httpClient.get<ProductosParaPedir>('/indicadores/productos-para-pedir/', {
    params: sucursal === null ? {} : { sucursal },
  })
  return data
}
