import { Rol } from '../../shared/types/roles'

// Espejo del use case del backend: completar o rechazar una transferencia
// es para Administrador y Supervisor. Solo decide qué botones se muestran;
// el backend igual responde 403.
export function puedeResolverTransferencias(rol: Rol): boolean {
  return rol === Rol.ADMINISTRADOR || rol === Rol.SUPERVISOR
}

// Empleado y Supervisor tienen sucursal fija: solo piden transferencias
// desde la suya. El Administrador elige el origen.
export function origenFijoDeTransferencia(rol: Rol, sucursalId: number | null): number | null {
  return rol === Rol.EMPLEADO || rol === Rol.SUPERVISOR ? sucursalId : null
}

// Un Supervisor no completa una transferencia que pidió él mismo (sí puede
// rechazarla, que es cancelar su pedido). El backend responde 403 igual.
export function puedeCompletarTransferencia(rol: Rol, usuarioId: number, solicitanteId: number): boolean {
  return puedeResolverTransferencias(rol) && !(rol === Rol.SUPERVISOR && usuarioId === solicitanteId)
}
