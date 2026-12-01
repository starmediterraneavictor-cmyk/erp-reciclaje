from django.urls import path
from . import views

urlpatterns = [
    # Pedidos normales
    path('', views.lista_pedidos, name='lista_pedidos'),
    path('nuevo/', views.nuevo_pedido, name='nuevo_pedido'),
    path('<int:pedido_id>/', views.detalle_pedido, name='detalle_pedido'),
    path('<int:pedido_id>/editar/', views.editar_pedido, name='editar_pedido'),
    path('<int:pedido_id>/eliminar/', views.confirmar_eliminar_pedido, name='confirmar_eliminar_pedido'),
    path('<int:pedido_id>/eliminar/confirmar/', views.eliminar_pedido, name='eliminar_pedido'),

    # Generar factura desde pedido
    path('<int:pedido_id>/generar-factura/', views.generar_factura_desde_pedido, name='generar_factura_desde_pedido'),

    # Generar cuenta por pagar desde pedido (compras)
    path('<int:pedido_id>/generar-cuenta-pagar/', views.generar_cuenta_pagar_desde_pedido, name='generar_cuenta_pagar_desde_pedido'),

    
    # Pedidos internacionales y nacionales
    path('internacional/', views.seguimiento_internacional, name='seguimiento_internacional'),
    path('internacional/<int:int_id>/', views.detalle_pedido_internacional, name='detalle_pedido_internacional'),
    path('internacional/<int:int_id>/editar/', views.editar_pedido_internacional, name='editar_pedido_internacional'),
    path('internacional/pago/<int:pago_id>/eliminar/', views.eliminar_pago_internacional, name='eliminar_pago_internacional'),

    # Ajuste de peso
    path('<int:pedido_id>/ajustar-peso/', views.generar_ajuste_peso, name='generar_ajuste_peso'),

    # Comisiones
    path('<int:pedido_id>/comision/nueva/', views.nueva_comision, name='nueva_comision'),
    path('comision/<int:comision_id>/eliminar/', views.eliminar_comision, name='eliminar_comision'),

    # Rutas para las pesadas de camión
    path('<int:pedido_id>/pesada/nueva/', views.nueva_pesada, name='nueva_pesada'),
    path('pesada/<int:pesada_id>/ajuste/', views.generar_ajuste_pesada, name='generar_ajuste_pesada'),
    path('<int:pedido_id>/ajuste-global/', views.generar_ajuste_global_pesadas, name='generar_ajuste_global_pesadas'),
    # Archivo cronologico
    path('archivo-cronologico/', views.archivo_cronologico, name='archivo_cronologico'),

]

