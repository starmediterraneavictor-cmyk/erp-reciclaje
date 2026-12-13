from decimal import Decimal
from django.db import models
from django.utils import timezone
from clientes.models import Cliente
from proveedores.models import Proveedor
from pedidos.models import Pedido
from datetime import date # 🆕 Importamos date arriba


class Factura(models.Model):
    TIPO_FACTURA = [
        ('INGRESO', 'Ingreso (venta)'),
        ('GASTO', 'Gasto (compra)'),
    ]
    
    CATEGORIAS = [
        ('COMERCIO_MATERIALES', 'Comercio de Materiales'),
        ('SERVICIOS_PROFESIONALES', 'Servicios Profesionales'),
        ('SUMINISTROS', 'Suministros'),
        ('RENTA_PARKING', 'Renta Parking'),
        ('TRANSPORTE', 'Transporte'),
        ('MANTENIMIENTO', 'Mantenimiento'),
        ('IMPUESTOS', 'Impuestos'),
        ('ATENCION_COMERCIAL', 'Atención Comercial / Comidas'),
        ('OTROS', 'Otros'),
    ]
    
    ESTADO_PAGO = [
        ('PENDIENTE', 'Pendiente'),
        ('PAGADO', 'Pagado'),
        ('PARCIAL', 'Pago parcial'),
        ('VENCIDO', 'Vencido'),
        ('ANULADO', 'Anulada'),
    ]
    
    numero_factura = models.CharField(max_length=50, unique=True)
    numero_albaran = models.CharField(max_length=50, blank=True, null=True, verbose_name="Nº Albarán")
    tipo = models.CharField(max_length=10, choices=TIPO_FACTURA)
    fecha = models.DateField(default=timezone.now)
    fecha_vencimiento = models.DateField(null=True, blank=True)
    
    cliente = models.ForeignKey(
        Cliente, on_delete=models.PROTECT,
        null=True, blank=True, related_name='facturas'
    )
    proveedor = models.ForeignKey(
        Proveedor, on_delete=models.PROTECT,
        null=True, blank=True, related_name='facturas'
    )
    
    pedidos = models.ManyToManyField(
        Pedido, 
        blank=True, 
        related_name='facturas',
        verbose_name="Pedidos asociados"
    )
    
    categoria = models.CharField(max_length=50, choices=CATEGORIAS, default='OTROS')
    
    base = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    iva_porcentaje = models.DecimalField(max_digits=5, decimal_places=2, default=21)
    iva = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    iva_manual = models.DecimalField(max_digits=12, decimal_places=2, default=0, verbose_name="IVA Manual (€)")
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    
    estado_pago = models.CharField(max_length=20, choices=ESTADO_PAGO, default='PENDIENTE')
    numero_proforma = models.CharField(max_length=50, blank=True, verbose_name="Nº Proforma")
    notas = models.TextField(blank=True)

    archivo_justificante = models.FileField(
        upload_to='justificantes_pago/%Y/%m/',
        blank=True, null=True,
        verbose_name="Justificante del pago (PDF/imagen)"
    )

    def __str__(self):
        entidad = self.cliente.nombre if self.cliente else (self.proveedor.nombre if self.proveedor else '—')
        return f"{self.numero_factura} - {entidad} ({self.total}€)"
    
    @property
    def entidad(self):
        return self.cliente if self.tipo == 'INGRESO' else self.proveedor

    @property
    def entidad_nombre(self):
        if self.tipo == 'INGRESO':
            return self.cliente.nombre if self.cliente else '—'
        else:
            return self.proveedor.nombre if self.proveedor else '—'
    
    def save(self, *args, **kwargs):
        if self.base:
            base = Decimal(str(self.base))
            
            # 🆕 Convertimos iva_manual a Decimal para evitar el error de comparación
            iva_manual_dec = Decimal(str(self.iva_manual or 0))
            
            # Si el usuario ha puesto un IVA manual mayor que 0, lo usamos
            if iva_manual_dec > 0:
                self.iva = iva_manual_dec
                self.total = base + self.iva
            else:
                # Si no, calculamos por porcentaje
                iva_pct = Decimal(str(self.iva_porcentaje))
                self.iva = base * (iva_pct / Decimal('100'))
                self.total = base + self.iva
            
        super().save(*args, **kwargs)
    
    class Meta:
        verbose_name = "Factura"
        verbose_name_plural = "Facturas"
        ordering = ['-fecha']


class CuentaPorPagar(models.Model):
    """Deudas y pagos pendientes de la empresa"""
    
    # 🆕 UNIFICAMOS CON LOS TIPOS DE PROVEEDOR
    CATEGORIA_CHOICES = [
        ('COMERCIO_MATERIALES', 'Comercio de Materiales'),
        ('SERVICIOS_PROFESIONALES', 'Servicios Profesionales'),
        ('SUMINISTROS', 'Suministros'),
        ('RENTA_PARKING', 'Renta Parking'),
        ('TRANSPORTE', 'Transporte'),
        ('MANTENIMIENTO', 'Mantenimiento'),
        ('IMPUESTOS', 'Impuestos'),
        ('ATENCION_COMERCIAL', 'Atención Comercial / Comidas'),
        ('OTROS', 'Otros'),
        # Opciones internas de gastos que no son proveedores
        ('SS', 'Seguridad Social'),
        ('HACIENDA', 'Hacienda / AEAT'),
        ('AUTONOMO', 'Cuota Autónomo'),
        ('NOMINA', 'Nómina empleado'),
        ('ALQUILER', 'Alquiler'),
        ('PRESTAMO', 'Préstamo'),
    ]
    
    ESTADO_CHOICES = [
        ('PENDIENTE', 'Pendiente'),
        ('PAGADO', 'Pagado'),
        ('PARCIAL', 'Pago parcial'),
        ('VENCIDO', 'Vencido'),
        ('ANULADO', 'Anulada'),
    ]
    
    PERIODICIDAD = [
        ('UNICO', 'Pago único'),
        ('MENSUAL', 'Mensual'),
        ('TRIMESTRAL', 'Trimestral'),
        ('ANUAL', 'Anual'),
    ]
    
    # Identificación
    concepto = models.CharField(max_length=200)
    # 🆕 max_length a 50 y default a OTROS para evitar errores
    categoria = models.CharField(max_length=50, choices=CATEGORIA_CHOICES, default='OTROS')
    proveedor = models.ForeignKey(
        Proveedor, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='cuentas_pagar'
    )
    
    # Importes
    importe_total = models.DecimalField(max_digits=12, decimal_places=2)
    importe_pagado = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    
    # Fechas
    fecha_emision = models.DateField(default=timezone.now)
    fecha_vencimiento = models.DateField()
    fecha_pago = models.DateField(null=True, blank=True)
    
    # Estado
    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='PENDIENTE')
    periodicidad = models.CharField(max_length=20, choices=PERIODICIDAD, default='UNICO')
    
    # Referencias
    numero_factura = models.CharField(max_length=50, blank=True)
    numero_proforma = models.CharField(max_length=50, blank=True, verbose_name="Nº Proforma")
    notas = models.TextField(blank=True)
    
    # Factura del proveedor
    archivo_factura = models.FileField(
        upload_to='facturas_proveedor/%Y/%m/',
        blank=True, null=True,
        verbose_name="Factura del proveedor (PDF)"
    )

    fecha_creacion = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.concepto} - {self.importe_total}€ ({self.get_estado_display()})"
    
    @property
    def saldo_pendiente(self):
        return self.importe_total - self.importe_pagado
    
    @property
    def dias_para_vencer(self):
        if not self.fecha_vencimiento:
            return 0
        return (self.fecha_vencimiento - date.today()).days
    
    @property
    def esta_vencida(self):
        return self.dias_para_vencer < 0 and self.estado not in ['PAGADO', 'ANULADO']
    
    @property
    def alerta(self):
        if self.estado in ['PAGADO', 'ANULADO']:
            return False
        return 0 <= self.dias_para_vencer <= 7 # 🆕 Solo alerta si faltan 7 días o menos, pero no si ya pasó

    @property
    def tiene_factura(self):
        return Factura.objects.filter(numero_factura=self.numero_factura).exists() if self.numero_factura else False

    @property
    def factura_asociada(self):
        return Factura.objects.filter(numero_factura=self.numero_factura).first() if self.numero_factura else None
    
    class Meta:
        verbose_name = "Cuenta por pagar"
        verbose_name_plural = "Cuentas por pagar"
        ordering = ['fecha_vencimiento']


class PagoCuentaPorPagar(models.Model):
    """Pagos individuales de una cuenta por pagar"""
    
    cuenta = models.ForeignKey(CuentaPorPagar, on_delete=models.CASCADE, related_name='pagos')
    importe = models.DecimalField(max_digits=12, decimal_places=2)
    fecha = models.DateField(default=timezone.now)
    metodo = models.CharField(max_length=50, blank=True)
    referencia = models.CharField(max_length=100, blank=True)
    notas = models.TextField(blank=True)

    archivo_justificante = models.FileField(
            upload_to='justificantes_pago/%Y/%m/',
            blank=True, null=True,
            verbose_name="Justificante del pago (PDF/imagen)"
        )
    
    def __str__(self):
        return f"{self.cuenta.concepto} - {self.importe}€ ({self.fecha})"
    
    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        total_pagado = sum((p.importe for p in self.cuenta.pagos.all()), Decimal('0'))
        self.cuenta.importe_pagado = total_pagado
        
        if total_pagado >= self.cuenta.importe_total:
            self.cuenta.estado = 'PAGADO'
            self.cuenta.fecha_pago = self.fecha
        elif total_pagado > 0:
            self.cuenta.estado = 'PARCIAL'
        
        self.cuenta.save()
        
       # 🆕 BUSCAR LA FACTURA ASOCIADA (por número o por concepto)
        factura = None
        if self.cuenta.numero_factura:
            factura = Factura.objects.filter(numero_factura=self.cuenta.numero_factura).first()
        
        # Si no se encuentra por número, intentamos por el concepto
        if not factura and self.cuenta.concepto.startswith('Factura '):
            num_factura = self.cuenta.concepto.replace('Factura ', '').strip()
            factura = Factura.objects.filter(numero_factura=num_factura).first()

        # Si aún no se encuentra, probamos con el pedido (por si acaso)
        if not factura and self.cuenta.concepto.startswith('Pedido '):
            from pedidos.models import Pedido
            num_pedido = self.cuenta.concepto.replace('Pedido ', '').strip()
            pedido = Pedido.objects.filter(numero_pedido=num_pedido).first()
            if pedido:
                # 🆕 CAMBIO AQUÍ: De pedido a pedidos
                factura = Factura.objects.filter(pedidos=pedido).first()
        
        if factura:
            if self.cuenta.estado == 'PAGADO' or self.cuenta.estado == 'COBRADO':
                factura.estado_pago = 'PAGADO'
            elif self.cuenta.estado == 'PARCIAL':
                factura.estado_pago = 'PARCIAL'
            factura.save()
    
    class Meta:
        verbose_name = "Pago de cuenta por pagar"
        verbose_name_plural = "Pagos de cuentas por pagar"
        ordering = ['-fecha']


class CuentaPorCobrar(models.Model):
    """Dinero que nos deben los clientes"""
    
    ESTADO_CHOICES = [
        ('PENDIENTE', 'Pendiente'),
        ('COBRADO', 'Cobrado'),
        ('PARCIAL', 'Cobro parcial'),
        ('VENCIDO', 'Vencido'),
        ('ANULADO', 'Anulada'),
    ]
    
    concepto = models.CharField(max_length=200)

    # 🆕 Añadimos el campo categoría para poder filtrar
    categoria = models.CharField(max_length=50, choices=Factura.CATEGORIAS, default='OTROS')

    cliente = models.ForeignKey(
        Cliente, on_delete=models.PROTECT, 
        null=True, blank=True, 
        related_name='cuentas_cobrar'
    )

    proveedor = models.ForeignKey(
        Proveedor, on_delete=models.PROTECT, 
        null=True, blank=True, 
        related_name='cuentas_cobrar'
    )
    
    importe_total = models.DecimalField(max_digits=12, decimal_places=2)
    importe_cobrado = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    
    fecha_emision = models.DateField(default=timezone.now)
    fecha_vencimiento = models.DateField()
    fecha_cobro = models.DateField(null=True, blank=True)
    
    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='PENDIENTE')
    numero_factura = models.CharField(max_length=50, blank=True)
    notas = models.TextField(blank=True)
    
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        entidad = self.cliente.nombre if self.cliente else (self.proveedor.nombre if self.proveedor else '—')
        return f"{self.concepto} - {entidad} - {self.importe_total}€"
    
    @property
    def saldo_pendiente(self):
        return self.importe_total - self.importe_cobrado
    
    @property
    def dias_para_vencer(self):
        if not self.fecha_vencimiento:
            return 0
        return (self.fecha_vencimiento - date.today()).days
    
    @property
    def esta_vencida(self): # 🆕 Añadido igual que en Pagar
        return self.dias_para_vencer < 0 and self.estado not in ['COBRADO', 'ANULADO']

    @property
    def alerta(self):
        if self.estado in ['COBRADO', 'ANULADO']:
            return False
        return 0 <= self.dias_para_vencer <= 7 # 🆕 Solo alerta si faltan 7 días o menos

    @property
    def tiene_factura(self):
        return Factura.objects.filter(numero_factura=self.numero_factura).exists() if self.numero_factura else False

    @property
    def factura_asociada(self): # 🆕 Añadido igual que en Pagar
        return Factura.objects.filter(numero_factura=self.numero_factura).first() if self.numero_factura else None
    
    @property
    def alerta_vencimiento(self):
        return self.esta_vencida

    class Meta:
        verbose_name = "Cuenta por cobrar"
        verbose_name_plural = "Cuentas por cobrar"
        ordering = ['fecha_vencimiento']


class CobroCuentaPorCobrar(models.Model):
    """Cobros individuales de una cuenta por cobrar"""
    
    cuenta = models.ForeignKey(CuentaPorCobrar, on_delete=models.CASCADE, related_name='cobros')
    importe = models.DecimalField(max_digits=12, decimal_places=2)
    fecha = models.DateField(default=timezone.now)
    metodo = models.CharField(max_length=50, blank=True)
    referencia = models.CharField(max_length=100, blank=True)
    notas = models.TextField(blank=True)

    archivo_justificante = models.FileField(
        upload_to='justificantes_cobro/%Y/%m/',
        blank=True, null=True,
        verbose_name="Justificante del cobro (PDF/imagen)"
    )
    
    def __str__(self):
        return f"{self.cuenta.concepto} - {self.importe}€"
    
    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        total_cobrado = sum((c.importe for c in self.cuenta.cobros.all()),Decimal('0'))
        self.cuenta.importe_cobrado = total_cobrado
        
        if total_cobrado >= self.cuenta.importe_total:
            self.cuenta.estado = 'COBRADO'
            self.cuenta.fecha_cobro = self.fecha
        elif total_cobrado > 0:
            self.cuenta.estado = 'PARCIAL'
        
        self.cuenta.save()

        # 🆕 BUSCAR LA FACTURA ASOCIADA (por número o por concepto)
        factura = None
        if self.cuenta.numero_factura:
            factura = Factura.objects.filter(numero_factura=self.cuenta.numero_factura).first()
        
        # Si no se encuentra por número, intentamos por el concepto
        if not factura and self.cuenta.concepto.startswith('Factura '):
            num_factura = self.cuenta.concepto.replace('Factura ', '').strip()
            factura = Factura.objects.filter(numero_factura=num_factura).first()

        # Si aún no se encuentra, probamos con el pedido (por si acaso)
        if not factura and self.cuenta.concepto.startswith('Pedido '):
            from pedidos.models import Pedido
            num_pedido = self.cuenta.concepto.replace('Pedido ', '').strip()
            pedido = Pedido.objects.filter(numero_pedido=num_pedido).first()
            if pedido:
                # 🆕 CAMBIO AQUÍ: De pedido a pedidos
                factura = Factura.objects.filter(pedidos=pedido).first()
        
        if factura:
            if self.cuenta.estado == 'PAGADO' or self.cuenta.estado == 'COBRADO':
                factura.estado_pago = 'PAGADO'
            elif self.cuenta.estado == 'PARCIAL':
                factura.estado_pago = 'PARCIAL'
            factura.save()
    
    class Meta:
        verbose_name = "Cobro de cuenta por cobrar"
        verbose_name_plural = "Cobros de cuentas por cobrar"
        ordering = ['-fecha']

# ============================================
# SEÑALES PARA RECALCULAR PAGOS Y COBROS AL BORRAR
# ============================================
from django.db.models.signals import post_delete
from django.dispatch import receiver

@receiver(post_delete, sender=PagoCuentaPorPagar)
def recalcular_pago_al_borrar(sender, instance, **kwargs):
    cuenta = instance.cuenta
    total_pagado = sum((p.importe for p in cuenta.pagos.all()), Decimal('0'))
    cuenta.importe_pagado = total_pagado
    
    if total_pagado >= cuenta.importe_total:
        cuenta.estado = 'PAGADO'
    elif total_pagado > 0:
        cuenta.estado = 'PARCIAL'
    else:
        cuenta.estado = 'PENDIENTE'
        cuenta.fecha_pago = None
        
    cuenta.save()

@receiver(post_delete, sender=CobroCuentaPorCobrar)
def recalcular_cobro_al_borrar(sender, instance, **kwargs):
    cuenta = instance.cuenta
    total_cobrado = sum((c.importe for c in cuenta.cobros.all()), Decimal('0'))
    cuenta.importe_cobrado = total_cobrado
    
    if total_cobrado >= cuenta.importe_total:
        cuenta.estado = 'COBRADO'
    elif total_cobrado > 0:
        cuenta.estado = 'PARCIAL'
    else:
        cuenta.estado = 'PENDIENTE'
        cuenta.fecha_cobro = None
        
    cuenta.save()