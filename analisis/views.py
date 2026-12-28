from django.shortcuts import render
from django.db.models import Sum, Count
from django.utils import timezone
from datetime import date, timedelta
from decimal import Decimal
from collections import defaultdict
from django.contrib.auth.decorators import login_required

from pedidos.models import Pedido, DetallePedido, Comision
from finanzas.models import Factura, CuentaPorPagar, CuentaPorCobrar
from inventario.models import Material, Inventario
from clientes.models import Cliente


@login_required
def dashboard_analisis(request):
    hoy = timezone.now().date()
    mes_actual = hoy.month
    year_actual = hoy.year

    # ============================================
    # FILTRO DE FECHAS
    # ============================================
    rango = request.GET.get('rango', 'todo')
    hoy = timezone.now().date()

    if rango == 'mes':
        fecha_inicio = hoy.replace(day=1)
        fecha_fin = hoy
    elif rango == '3meses':
        fecha_inicio = (hoy.replace(day=1) - timedelta(days=60)).replace(day=1)
        fecha_fin = hoy
    elif rango == '6meses':
        fecha_inicio = (hoy.replace(day=1) - timedelta(days=150)).replace(day=1)
        fecha_fin = hoy
    elif rango == 'año':
        fecha_inicio = date(hoy.year, 1, 1)
        fecha_fin = hoy
    elif rango == 'todo':
        fecha_inicio = date(2020, 1, 1)
        fecha_fin = hoy
    else:
        fecha_inicio = hoy.replace(day=1)
        fecha_fin = hoy

    # ============================================
    # BLOQUE 1: ANÁLISIS FINANCIERO (UNIFICADO)
    # ============================================
    # --- Facturas del rango ---
    facturas_rango = Factura.objects.filter(
        fecha__gte=fecha_inicio,
        fecha__lte=fecha_fin
    ).exclude(estado_pago='ANULADO')

    ingresos_facturas = facturas_rango.filter(tipo='INGRESO').aggregate(
        total=Sum('total')
    )['total'] or Decimal('0')
    gastos_facturas = facturas_rango.filter(tipo='GASTO').aggregate(
        total=Sum('total')
    )['total'] or Decimal('0')

    # 🆕 Restar las comisiones de los comerciales
        
    comisiones_rango = Comision.objects.filter(
            pedido__fecha__date__gte=fecha_inicio,
            pedido__fecha__date__lte=fecha_fin
        ).select_related('pedido')
    
    total_comisiones = sum((c.importe_comision for c in comisiones_rango), Decimal('0'))

    # --- Cuentas por cobrar SIN factura (para no duplicar) ---
    cobros_rango = CuentaPorCobrar.objects.filter(
        fecha_emision__gte=fecha_inicio,
        fecha_emision__lte=fecha_fin,
        estado='COBRADO'
    ).exclude(estado='ANULADO')

    ingresos_cuentas = sum(
        (c.importe_cobrado for c in cobros_rango if not c.tiene_factura),
        Decimal('0')
    )

    # --- Cuentas por pagar SIN factura (para no duplicar) ---
    pagos_rango = CuentaPorPagar.objects.filter(
        fecha_emision__gte=fecha_inicio,
        fecha_emision__lte=fecha_fin,
        estado='PAGADO'
    )
    gastos_cuentas = sum(
        (c.importe_pagado for c in pagos_rango if not c.tiene_factura),
        Decimal('0')
    )

    # --- Totales ---
    total_ingresos = ingresos_facturas + ingresos_cuentas
    gastos_totales_sin_comisiones = gastos_facturas + gastos_cuentas
    total_gastos = gastos_totales_sin_comisiones + total_comisiones

    # 🆕 Beneficio = Ingresos - Gastos - Comisiones
    beneficio = total_ingresos - total_gastos - total_comisiones
    margen_beneficio = (beneficio / total_ingresos * 100) if total_ingresos > 0 else 0

    # --- Desglose de gastos por categoría ---
    categorias_gastos = defaultdict(Decimal)

    for f in facturas_rango.filter(tipo='GASTO').exclude(estado_pago='ANULADO'):
        categorias_gastos[f.get_categoria_display()] += f.total

    # 🆕 Añadimos las comisiones como una categoría más
    if total_comisiones > 0:
        categorias_gastos['Comisiones comerciales'] += total_comisiones

    desglose_categorias = [
        {'categoria': cat, 'importe': imp}
        for cat, imp in sorted(categorias_gastos.items(), key=lambda x: x[1], reverse=True)
    ]

# --- Evolución mensual (últimos 6 meses) ---
    evolucion = []
    for i in range(6):
        mes = mes_actual - i
        year = year_actual
        if mes <= 0:
            mes += 12
            year -= 1

        ing_fact = Factura.objects.filter(
            tipo='INGRESO', fecha__month=mes, fecha__year=year
        ).exclude(estado_pago='ANULADO').aggregate(total=Sum('total'))['total'] or Decimal('0')

        ing_cuentas = sum(
            (c.importe_cobrado for c in CuentaPorCobrar.objects.filter(
                fecha_emision__month=mes, fecha_emision__year=year, estado='COBRADO'
            ) if not c.tiene_factura), Decimal('0')
        )

        gas_fact = Factura.objects.filter(
            tipo='GASTO', fecha__month=mes, fecha__year=year
        ).exclude(estado_pago='ANULADO').aggregate(total=Sum('total'))['total'] or Decimal('0')

        gas_cuentas = sum(
            (c.importe_pagado for c in CuentaPorPagar.objects.filter(
                fecha_emision__month=mes, fecha_emision__year=year, estado='PAGADO'
            ) if not c.tiene_factura), Decimal('0')
        )

        # 🆕 COMISIONES DEL MES
        comisiones_mes = sum(
            (c.importe_comision for c in Comision.objects.filter(
                pedido__fecha__date__month=mes,
                pedido__fecha__date__year=year,
            )), Decimal('0')
        )

        ing_mes = ing_fact + ing_cuentas
        gas_mes = gas_fact + gas_cuentas
        beneficio_mes = ing_mes - gas_mes - comisiones_mes  # 🆕 resta comisiones

        evolucion.append({
            'etiqueta': f"{mes}/{year}",
            'ingresos': float(ing_mes),
            'gastos': float(gas_mes),
            'comisiones': float(comisiones_mes),  # 🆕
            'beneficio': float(beneficio_mes),
        })
    evolucion.reverse()

    # ============================================
    # BLOQUE 2: ANÁLISIS POR CLIENTE
    # ============================================
    clientes_analisis = []
    for cliente in Cliente.objects.all():
        pedidos_cliente = Pedido.objects.filter(
            cliente=cliente,
            fecha__date__gte=fecha_inicio,
            fecha__date__lte=fecha_fin
        )

        if pedidos_cliente.count() > 0:
            total_cliente = sum(float(p.total_importe) for p in pedidos_cliente)
            ticket_medio = total_cliente / pedidos_cliente.count()

            clientes_analisis.append({
                'nombre': cliente.nombre,
                'pais': cliente.pais,
                'pedidos': pedidos_cliente.count(),
                'total': total_cliente,
                'ticket_medio': ticket_medio,
            })

    clientes_analisis.sort(key=lambda x: x['total'], reverse=True)
    top_clientes = clientes_analisis[:5]

    # ============================================
    # BLOQUE 3: ANÁLISIS DE INVENTARIO
    # ============================================
    from inventario.models import Material, Inventario
    from pedidos.models import recalcular_stock_material

    inventario_analisis = []
    valor_total_inventario = 0
    alertas_stock = []

    # 🆕 Usamos la misma lógica que el Dashboard Principal
    for material in Material.objects.all():
        # Llamamos a la función que calcula el stock real (excluyendo previsiones)
        cantidad = float(recalcular_stock_material(material))

        valor = cantidad * float(material.precio_compra)
        valor_total_inventario += valor

        umbral_critico = float(material.stock_minimo_critico) if material.stock_minimo_critico else 100
        umbral_bajo = float(material.stock_minimo_bajo) if material.stock_minimo_bajo else 500

        if cantidad == 0:
            estado = 'Sin stock'
            color_estado = 'danger'
        elif cantidad < umbral_critico:
            estado = 'Crítico'
            color_estado = 'danger'
            alertas_stock.append({
                'material': material.nombre,
                'cantidad': cantidad,
                'faltan': umbral_critico - cantidad,
            })
        elif cantidad < umbral_bajo:
            estado = 'Bajo'
            color_estado = 'warning'
        else:
            estado = 'OK'
            color_estado = 'success'

        inventario_analisis.append({
            'nombre': material.nombre,
            'codigo': material.codigo,
            'cantidad': cantidad,
            'valor': valor,
            'estado': estado,
            'color': color_estado,
        })

    # Ordenamos por cantidad de mayor a menor
    inventario_analisis.sort(key=lambda x: x['cantidad'], reverse=True)

    # ============================================
    # BLOQUE 4: ANÁLISIS NACIONAL E INTERNACIONAL
    # ============================================
    demanda_internacional = []

    # Todos los clientes, sin filtrar por tipo, agrupados por país
    paises = (
        Cliente.objects
        .exclude(pais__isnull=True)
        .exclude(pais='')
        .values('pais')
        .annotate(total_clientes=Count('id'))
        .order_by('-total_clientes')
    )

    for p in paises[:6]:
        pais = p['pais']

        pedidos_pais = Pedido.objects.filter(
            cliente__pais=pais,
            tipo='VENTA_MAT',
            fecha__date__gte=fecha_inicio,
            fecha__date__lte=fecha_fin,
        )

        total_kg = sum((ped.total_kg for ped in pedidos_pais), Decimal('0'))

        if pedidos_pais.count() > 3:
            interes = '🔥 Alto'
            color_interes = 'danger'
        elif pedidos_pais.count() > 0:
            interes = '⚡ Medio'
            color_interes = 'warning'
        else:
            interes = '💤 Bajo'
            color_interes = 'secondary'

        demanda_internacional.append({
            'pais': pais,
            'clientes': p['total_clientes'],
            'pedidos': pedidos_pais.count(),
            'kg': float(total_kg),
            'interes': interes,
            'color': color_interes,
        })

    # ============================================
    # BLOQUE 5: PEDIDOS
    # ============================================
    pedidos_mes = Pedido.objects.filter(
        fecha__date__gte=fecha_inicio,
        fecha__date__lte=fecha_fin
    )

    total_pedidos = pedidos_mes.count()
    pedidos_completados = pedidos_mes.filter(estado='COMPLETADO').count()
    pedidos_pendientes = pedidos_mes.filter(estado='PENDIENTE').count()

    # ============================================
    # BLOQUE 6: ANÁLISIS €/TN POR MATERIAL
    # ============================================
    materiales_ids = DetallePedido.objects.filter(
        pedido__fecha__date__gte=fecha_inicio,
        pedido__fecha__date__lte=fecha_fin,
    ).values_list('material_id', flat=True).distinct()

    analisis_por_material = []

    for mat_id in materiales_ids:
        try:
            material = Material.objects.get(id=mat_id)
        except Material.DoesNotExist:
            continue

        # --------------------------------------------
        # 1. VENTAS del material en el rango
        # --------------------------------------------
        detalles_venta = DetallePedido.objects.filter(
            material=material,
            pedido__tipo__in=['VENTA_MAT', 'MAQUILA'],
            pedido__fecha__date__gte=fecha_inicio,
            pedido__fecha__date__lte=fecha_fin,
        ).select_related('pedido')

        tn_vendidas = Decimal('0')
        importe_venta = Decimal('0')
        transporte_venta = Decimal('0')
        beneficio_total = Decimal('0')
        tn_con_beneficio = Decimal('0')

        pedidos_venta_ids = set(d.pedido_id for d in detalles_venta)
        for pid in pedidos_venta_ids:
            try:
                pedido_v = Pedido.objects.get(id=pid)
            except Pedido.DoesNotExist:
                continue

            if pedido_v.origenes_venta.exists() and pedido_v.beneficio_real_tn is not None:
                beneficio_total += pedido_v.beneficio_real_total or Decimal('0')
                tn_con_beneficio += pedido_v.total_kg

        for d in detalles_venta:
            tn = Decimal(str(d.cantidad))
            precio_venta = Decimal(str(d.precio_unitario))
            tn_vendidas += tn
            importe_venta += tn * precio_venta
            transporte_venta += Decimal(str(d.transporte))

        precio_venta_tn = (importe_venta / tn_vendidas) if tn_vendidas > 0 else None

        # --------------------------------------------
        # 2. COMPRAS: pedidos de compra/maquila del material
        # --------------------------------------------
        detalles_compra = DetallePedido.objects.filter(
            material=material,
            pedido__tipo__in=['COMPRA_MAT', 'MAQUILA'],
            pedido__fecha__date__gte=fecha_inicio,
            pedido__fecha__date__lte=fecha_fin,
        ).exclude(pedido__estado__in=['PREVISION', 'CANCELADO']).select_related('pedido')

        pedidos_compra_ids = set(d.pedido_id for d in detalles_compra)

        # 2.1 Stock disponible real de esos pedidos (mismos filtros que detalles_compra)
        tn_disponibles_total = Decimal('0')
        for pid in pedidos_compra_ids:
            pedido_c = Pedido.objects.get(id=pid)
            # Solo sumamos si el pedido está en el rango y no está en PREVISION/CANCELADO
            if pedido_c.estado not in ['PREVISION', 'CANCELADO']:
                if fecha_inicio <= pedido_c.fecha.date() <= fecha_fin:
                    tn_disponibles_total += pedido_c.tn_disponibles

        # 2.2 TN compradas = tn vendidas + tn disponibles (cuadre garantizado)
        tn_compradas = tn_vendidas + tn_disponibles_total

        # 2.3 Importe y transporte de compra (prorrateado por línea)
        importe_compra = Decimal('0')
        transporte_compra = Decimal('0')
        for d in detalles_compra:
            pedido = d.pedido
            if pedido.peso_real_tn is not None:
                tn_pedido = pedido.peso_real_tn
            elif pedido.pesadas.exists():
                tn_pedido = sum(p.peso_real_tn for p in pedido.pesadas.all())
            else:
                tn_pedido = pedido.total_kg

            proporcion = (Decimal(str(d.cantidad)) / pedido.total_kg) if pedido.total_kg > 0 else Decimal('0')
            tn_linea = tn_pedido * proporcion

            importe_compra += tn_linea * Decimal(str(d.precio_unitario))
            transporte_compra += Decimal(str(d.transporte)) * proporcion

        precio_compra_tn = (importe_compra / tn_compradas) if tn_compradas > 0 else None

        # --------------------------------------------
        # 3. Cálculos finales
        # --------------------------------------------
        tn_total = tn_vendidas
        transporte_total = transporte_compra + transporte_venta
        transporte_tn = (transporte_total / tn_total) if tn_total > 0 else None

        beneficio_tn = None
        margen_pct = None
        if tn_con_beneficio > 0:
            beneficio_tn = beneficio_total / tn_con_beneficio
            if precio_venta_tn and precio_venta_tn > 0:
                margen_pct = (beneficio_tn / precio_venta_tn) * 100

        if tn_compradas > 0 or tn_vendidas > 0:
            analisis_por_material.append({
                'nombre': material.nombre,
                'codigo': material.codigo,
                'tn_compradas': tn_compradas,
                'precio_compra_tn': precio_compra_tn,
                'tn_vendidas': tn_vendidas,
                'precio_venta_tn': precio_venta_tn,
                'transporte_tn': transporte_tn,
                'beneficio_tn': beneficio_tn,
                'margen_pct': margen_pct,
            })

    analisis_por_material.sort(
        key=lambda x: x['tn_compradas'] + x['tn_vendidas'],
        reverse=True
    )

    # 🆕 DIAGNÓSTICO TEMPORAL: descuadre de tn_disponibles
    diagnostico = []
    for item in analisis_por_material:
        if item['nombre'] == 'PP BIGBAG RAFIA':
            mat = Material.objects.filter(nombre='PP BIGBAG RAFIA').first()
            if mat:
                pedidos_todos = Pedido.objects.filter(
                    tipo__in=['COMPRA_MAT', 'MAQUILA'],
                    detalles__material=mat,
                ).distinct()
                pedidos_analisis = pedidos_todos.exclude(
                    estado__in=['PREVISION', 'CANCELADO']
                ).filter(fecha__date__gte=fecha_inicio, fecha__date__lte=fecha_fin)

                tn_todos = sum(p.tn_disponibles for p in pedidos_todos)
                tn_analisis = sum(p.tn_disponibles for p in pedidos_analisis)

                excluidos = pedidos_todos.exclude(id__in=pedidos_analisis.values('id'))
                diagnostico.append({
                    'material': item['nombre'],
                    'tn_compradas_analisis': item['tn_compradas'],
                    'tn_vendidas_analisis': item['tn_vendidas'],
                    'tn_disponibles_todos': tn_todos,
                    'tn_disponibles_filtro': tn_analisis,
                    'descuadre': tn_todos - tn_analisis,
                    'pedidos_excluidos': [
                        {
                            'numero': p.numero_pedido,
                            'estado': p.estado,
                            'fecha': p.fecha.date().strftime('%d/%m/%Y'),
                            'tn_disp': p.tn_disponibles,
                        }
                        for p in excluidos
                    ],
                })


    # ============================================
    # CONTEXTO FINAL
    # ============================================
    context = {
        'total_ingresos': float(total_ingresos),
        'total_gastos': float(total_gastos),
        'beneficio': float(beneficio),
        'margen_beneficio': round(margen_beneficio, 1),
        'evolucion': evolucion,
        'desglose_categorias': desglose_categorias,

        'top_clientes': top_clientes,
        'inventario': inventario_analisis,
        'valor_total_inventario': valor_total_inventario,
        'alertas_stock': alertas_stock,
        'demanda_internacional': demanda_internacional,
        'total_pedidos': total_pedidos,
        'pedidos_completados': pedidos_completados,
        'pedidos_pendientes': pedidos_pendientes,

        'mes_actual': mes_actual,
        'year_actual': year_actual,
        'fecha': timezone.now(),

        'analisis_por_material': analisis_por_material,
        'rango_filtro': rango,
        'fecha_inicio': fecha_inicio,
        'fecha_fin': fecha_fin,
        'total_comisiones': float(total_comisiones),
        'diagnostico': diagnostico,
    }

    return render(request, 'analisis/dashboard_analisis.html', context)