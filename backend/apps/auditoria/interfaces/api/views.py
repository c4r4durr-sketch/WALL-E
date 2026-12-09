from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.comun.excel import TIPO_XLSX, respuesta_excel
from apps.usuarios.domain.entities import Actor

from ...domain.entities import FiltroHistorial
from ...domain.exceptions import ConsultaNoPermitidaError, FiltroInvalidoError
from ...domain.value_objects import AccionAuditoria, OrigenHistorial
from ...infrastructure.repositories import HistorialRepositoryDjango
from ...use_cases import consultar_historial as casos
from ..excel import excel_historial
from .serializers import FiltroHistorialSerializer, OpcionesHistorialSerializer, PaginaHistorialSerializer

REPORTE_VACIO = "El reporte está vacío: no hay nada que exportar."
MENSAJE_SIN_ACCESO = "Solo el Administrador y el Supervisor pueden consultar el historial de modificaciones."


def _actor(request) -> Actor:
    usuario = request.user
    return Actor(usuario_id=usuario.id, rol=usuario.rol, sucursal_id=usuario.sucursal_id)


class HistorialView(APIView):
    """GET /api/auditoria/historial/?desde=&hasta=&usuario=&tabla=&accion=&pagina=&tamano=
    Historial de modificaciones (HU13), del más reciente al más antiguo,
    paginado. Solo lectura. Administrador (todo) y Supervisor (su sucursal
    y el catálogo común, sin cuentas de usuario); Empleado 403."""

    permission_classes = [IsAuthenticated]

    @extend_schema(parameters=[FiltroHistorialSerializer], responses=PaginaHistorialSerializer)
    def get(self, request):
        datos, filtro = _filtro(request)
        pagina = _ejecutar(lambda: casos.consultar_historial(
            HistorialRepositoryDjango(), _actor(request), filtro, datos["pagina"], datos["tamano"]
        ))
        return Response(PaginaHistorialSerializer(pagina).data)


def _filtro(request) -> tuple[dict, FiltroHistorial]:
    entrada = FiltroHistorialSerializer(data=request.query_params)
    entrada.is_valid(raise_exception=True)
    datos = entrada.validated_data
    return datos, FiltroHistorial(
        desde=datos.get("desde"),
        hasta=datos.get("hasta"),
        usuario_id=datos.get("usuario"),
        tabla=datos.get("tabla"),
        accion=AccionAuditoria(datos["accion"]) if datos.get("accion") else None,
        origen=OrigenHistorial(datos["origen"]) if datos.get("origen") else None,
    )


def _ejecutar(caso):
    try:
        return caso()
    except ConsultaNoPermitidaError:
        raise PermissionDenied(MENSAJE_SIN_ACCESO)
    except FiltroInvalidoError as error:
        raise ValidationError({campo: [mensaje] for campo, mensaje in error.errores.items()})


class HistorialExcelView(APIView):
    """GET /api/auditoria/historial/excel/?desde=&hasta=&usuario=&tabla=&accion=&origen=
    HU25: el historial con los filtros de la pantalla, en Excel, del más
    reciente al más antiguo (hasta 5.000 filas; el detalle avisa si se
    cortó). Mismos permisos: Administrador y Supervisor. Sin cambios en el
    filtro: 409, sin archivo."""

    permission_classes = [IsAuthenticated]

    @extend_schema(parameters=[FiltroHistorialSerializer], responses={(200, TIPO_XLSX): OpenApiTypes.BINARY})
    def get(self, request):
        _, filtro = _filtro(request)
        pagina = _ejecutar(lambda: casos.exportar_historial(HistorialRepositoryDjango(), _actor(request), filtro))
        if not pagina.resultados:
            return Response({"detail": REPORTE_VACIO}, status=status.HTTP_409_CONFLICT)
        primero = pagina.resultados[0]
        return respuesta_excel(*excel_historial(
            pagina, filtro, timezone.localdate(),
            tabla_nombre=primero.tabla_nombre if filtro.tabla else None,
            usuario=primero.usuario_username if filtro.usuario_id else None,
        ))


class OpcionesHistorialView(APIView):
    """GET /api/auditoria/historial/opciones/
    Tablas, autores y acciones que aparecen en el historial (para los
    filtros de la pantalla)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=OpcionesHistorialSerializer)
    def get(self, request):
        try:
            opciones = casos.opciones_de_filtro(HistorialRepositoryDjango(), _actor(request))
        except ConsultaNoPermitidaError:
            raise PermissionDenied(MENSAJE_SIN_ACCESO)
        return Response(OpcionesHistorialSerializer(opciones).data)
