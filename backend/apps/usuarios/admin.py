# Registro en el admin de Django: útil para inspeccionar datos a mano y
# para la puesta en marcha (asignar el rol a la cuenta de createsuperuser y
# crear sucursales). No forma parte de ninguna capa de Clean Architecture
# (es una herramienta operativa de Django), por eso vive suelto en la raíz
# de la app en vez de en infrastructure/.
#
# Usuario usa el UserAdmin de Django: la contraseña se muestra como hash de
# solo lectura y se cambia con su formulario propio, que la guarda cifrada
# (un ModelAdmin común mostraba el hash como texto editable y guardaba en
# texto plano lo que se escribiera ahí).
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .infrastructure.models import Sucursal, Usuario


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = ["username", "first_name", "last_name", "rol", "sucursal", "is_active"]
    list_filter = ["rol", "sucursal", "is_active"]
    fieldsets = UserAdmin.fieldsets + (("Rol y sucursal", {"fields": ("rol", "sucursal")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("Rol y sucursal", {"fields": ("rol", "sucursal")}),)


admin.site.register(Sucursal)
