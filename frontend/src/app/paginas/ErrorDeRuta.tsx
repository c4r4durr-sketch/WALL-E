import { isRouteErrorResponse, useRouteError } from 'react-router-dom'
import { LayoutDashboard, RotateCw, TriangleAlert } from 'lucide-react'
import { Card, EmptyState, clasesBoton } from '../../components/ui'

// Pantalla de error de las rutas (errorElement): reemplaza la de React
// Router, que está en inglés. Aparece si una pantalla falla al dibujarse o
// si no se pudo descargar su archivo (por ejemplo, tras publicar una
// versión nueva con la pestaña abierta): recargar suele resolverlo.
export function ErrorDeRuta() {
  const error = useRouteError()
  const detalle = isRouteErrorResponse(error) ? `${error.status} ${error.statusText}` : null
  return (
    <main className="flex min-h-screen items-center justify-center p-6">
      <Card sinPadding className="w-full max-w-lg">
        <EmptyState
          icono={TriangleAlert}
          titulo="Algo salió mal al abrir esta pantalla"
          ayuda={
            <>
              Recarga la página para intentarlo de nuevo. Si el problema sigue, vuelve al Panel.
              {detalle && <span className="mt-2 block font-mono text-xs">{detalle}</span>}
            </>
          }
          accion={
            <div className="flex gap-2">
              <button type="button" className={clasesBoton({ variante: 'primary' })} onClick={() => window.location.reload()}>
                <RotateCw size={16} aria-hidden />
                Recargar
              </button>
              {/* <a> y no <Link>: el router puede estar en un estado roto. */}
              <a href="/" className={clasesBoton()}>
                <LayoutDashboard size={16} aria-hidden />
                Volver al Panel
              </a>
            </div>
          }
        />
      </Card>
    </main>
  )
}
