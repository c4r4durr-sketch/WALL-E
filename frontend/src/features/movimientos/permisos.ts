import { Rol } from '../../shared/types/roles'

// Espejo del use case registrar_ajuste del backend: los ajustes de stock
// son correcciones, solo para Administrador y Supervisor. Acá solo decide
// si se muestra la sección; el backend igual responde 403 a un Empleado.
export function puedeAjustarStock(rol: Rol): boolean {
  return rol === Rol.ADMINISTRADOR || rol === Rol.SUPERVISOR
}

// Espejo de ROLES_CON_SUCURSAL_FIJA del backend: el Empleado y el
// Supervisor registran entradas, salidas, ajustes e ingresos por lote solo
// en su sucursal; el Administrador, en cualquiera (null = elige la
// sucursal). El backend igual responde 403.
export function sucursalFijaDeMovimiento(rol: Rol, sucursalId: number | null): number | null {
  return rol === Rol.EMPLEADO || rol === Rol.SUPERVISOR ? sucursalId : null
}

// Los ajustes solo los hacen Administrador y Supervisor, con la misma regla
// de sucursal.
export function sucursalFijaDeAjuste(rol: Rol, sucursalId: number | null): number | null {
  return sucursalFijaDeMovimiento(rol, sucursalId)
}

// Espejo del use case historial del backend: el Empleado solo ve los
// movimientos de su sucursal (el backend filtra igual); null = todas.
export function sucursalDelHistorial(rol: Rol, sucursalId: number | null): number | null {
  return rol === Rol.EMPLEADO ? sucursalId : null
}
