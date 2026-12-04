import { Rol } from '../../shared/types/roles'

// Espejo del use case registrar_ajuste del backend: los ajustes de stock
// son correcciones, solo para Administrador y Supervisor. Acá solo decide
// si se muestra la sección; el backend igual responde 403 a un Empleado.
export function puedeAjustarStock(rol: Rol): boolean {
  return rol === Rol.ADMINISTRADOR || rol === Rol.SUPERVISOR
}

// El Supervisor ajusta solo el stock de su sucursal; el Administrador, el
// de cualquiera (null = elige la sucursal).
export function sucursalFijaDeAjuste(rol: Rol, sucursalId: number | null): number | null {
  return rol === Rol.SUPERVISOR ? sucursalId : null
}
