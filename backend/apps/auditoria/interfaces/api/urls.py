from django.urls import path

from .views import HistorialExcelView, HistorialView, OpcionesHistorialView

urlpatterns = [
    path("historial/", HistorialView.as_view(), name="historial"),
    path("historial/excel/", HistorialExcelView.as_view(), name="historial-excel"),
    path("historial/opciones/", OpcionesHistorialView.as_view(), name="historial-opciones"),
]
