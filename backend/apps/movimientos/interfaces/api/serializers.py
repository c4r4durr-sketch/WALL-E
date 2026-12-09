from rest_framework import serializers

from apps.comun.campos import EnteroEstricto
from apps.comun.paginacion import TAMANO_MAXIMO, TAMANO_PAGINA
from apps.comun.reglas import CANTIDAD_MAXIMA, LINEAS_POR_LOTE_MAXIMO, REFERENCIA_LOTE_LARGO_MAXIMO

from ...domain.value_objects import TipoMovimiento, TipoUnidad

# Serializers "planos": validan la forma del request y serializan las
# entidades/DTOs de dominio. Las reglas (stock, conversión, sucursal del
# empleado) las aplican los use_cases.


class RegistrarMovimientoSerializer(serializers.Serializer):
    """Operación normal del mostrador: solo ENTRADA o SALIDA. Los ajustes
    van por su propio endpoint (RegistrarAjusteSerializer)."""

    herramienta = serializers.IntegerField(min_value=1)
    sucursal = serializers.IntegerField(min_value=1)
    tipo_movimiento = serializers.ChoiceField(
        choices=[TipoMovimiento.ENTRADA.value, TipoMovimiento.SALIDA.value]
    )
    tipo_unidad = serializers.ChoiceField(choices=[t.value for t in TipoUnidad])
    # Entero mayor que 0: sin decimales ("2.5", "2.0") ni notación "1e3".
    cantidad = EnteroEstricto(min_value=1, max_value=CANTIDAD_MAXIMA)


class RegistrarAjusteSerializer(serializers.Serializer):
    """Corrección de stock (solo Administrador/Supervisor). `sentido`
    POSITIVO suma unidades, NEGATIVO las resta."""

    herramienta = serializers.IntegerField(min_value=1)
    sucursal = serializers.IntegerField(min_value=1)
    sentido = serializers.ChoiceField(choices=["POSITIVO", "NEGATIVO"])
    tipo_unidad = serializers.ChoiceField(choices=[t.value for t in TipoUnidad])
    cantidad = EnteroEstricto(min_value=1, max_value=CANTIDAD_MAXIMA)
    # allow_blank: el "obligatorio" lo decide el use_case (también rechaza
    # un motivo de puros espacios), con un único mensaje de negocio.
    motivo = serializers.CharField(max_length=255, allow_blank=True, required=False, default="")


class LineaLoteSerializer(serializers.Serializer):
    herramienta = serializers.IntegerField(min_value=1)
    tipo_unidad = serializers.ChoiceField(choices=[t.value for t in TipoUnidad])
    cantidad = EnteroEstricto(min_value=1, max_value=CANTIDAD_MAXIMA)


class RegistrarLoteSerializer(serializers.Serializer):
    """Ingreso por lote (HU10): una sucursal, una referencia opcional (la
    factura o guía del proveedor) y de 1 a 50 líneas. Los errores de una
    línea vuelven en la misma posición de `lineas`."""

    sucursal = serializers.IntegerField(min_value=1)
    referencia = serializers.CharField(
        max_length=REFERENCIA_LOTE_LARGO_MAXIMO, allow_blank=True, required=False, default=""
    )
    lineas = LineaLoteSerializer(many=True, allow_empty=True)

    def validate_lineas(self, lineas):
        if not lineas:
            raise serializers.ValidationError("Agrega al menos una línea.")
        if len(lineas) > LINEAS_POR_LOTE_MAXIMO:
            raise serializers.ValidationError(
                f"Un lote puede tener como máximo {LINEAS_POR_LOTE_MAXIMO} líneas."
            )
        return lineas


class MovimientoSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    herramienta = serializers.IntegerField(source="herramienta_id")
    sucursal = serializers.IntegerField(source="sucursal_id")
    usuario = serializers.IntegerField(source="usuario_id")
    usuario_username = serializers.CharField()
    tipo_movimiento = serializers.CharField(source="tipo_movimiento.value")
    tipo_unidad = serializers.CharField(source="tipo_unidad.value")
    cantidad = serializers.IntegerField()
    cantidad_unidades = serializers.IntegerField()
    motivo = serializers.CharField()
    creado_en = serializers.DateTimeField()


class FiltroMovimientosSerializer(serializers.Serializer):
    herramienta = serializers.IntegerField(min_value=1, required=False)
    sucursal = serializers.IntegerField(min_value=1, required=False)
    pagina = serializers.IntegerField(min_value=1, required=False, default=1)
    tamano = serializers.IntegerField(min_value=1, max_value=TAMANO_MAXIMO, required=False, default=TAMANO_PAGINA)


class FiltroStockSerializer(serializers.Serializer):
    herramienta = serializers.IntegerField(min_value=1)
    sucursal = serializers.IntegerField(min_value=1, required=False)


class StockEnSucursalSerializer(serializers.Serializer):
    herramienta_id = serializers.IntegerField()
    sucursal_id = serializers.IntegerField()
    sucursal_nombre = serializers.CharField()
    unidades = serializers.IntegerField()
    cajas_completas = serializers.IntegerField()
    unidades_sueltas = serializers.IntegerField()


def mensaje_cantidad_excesiva(maximo: int) -> str:
    return f"Es demasiado: una operación puede mover como máximo {maximo:,} unidades.".replace(",", ".")


class PaginaMovimientosSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    pagina = serializers.IntegerField()
    paginas = serializers.IntegerField()
    tamano = serializers.IntegerField()
    resultados = MovimientoSerializer(many=True)
