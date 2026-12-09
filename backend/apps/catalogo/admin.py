# Admin de SOLO LECTURA para herramientas e historial de costos. Crear o
# editar desde acá se saltaba las reglas de los casos de uso: el costo
# unitario cambiaba sin dejar fila en el historial de costos (HU7) y sin
# revisar que lo haga el Administrador, y el alta no pedía foto ni revisaba
# el formato del código. Se gestionan solo por la API (pantalla Catálogo).
from django.contrib import admin

from .infrastructure.models import Herramienta, HistorialCosto


class _SoloLectura(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Herramienta)
class HerramientaAdmin(_SoloLectura):
    list_display = ["codigo", "nombre", "unidades_por_caja", "costo_unitario", "proveedor"]
    search_fields = ["codigo", "nombre"]


@admin.register(HistorialCosto)
class HistorialCostoAdmin(_SoloLectura):
    list_display = ["fecha", "herramienta", "costo_anterior", "costo_nuevo", "usuario"]
    list_filter = ["herramienta"]
