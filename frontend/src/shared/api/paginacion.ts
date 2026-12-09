// Respuesta paginada del backend (movimientos, transferencias y auditoría):
// {total, pagina, paginas, tamano, resultados}.
export interface Pagina<T> {
  total: number
  pagina: number
  paginas: number
  tamano: number
  resultados: T[]
}
