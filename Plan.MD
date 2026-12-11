PLAN MAESTRO DE DESARROLLO

POS COMERCIAL – SISTEMA INTEGRAL DE GESTIÓN EMPRESARIAL

Versión: 1.0
Fecha: Diciembre de 2026
Plataforma: Windows 10/11
Modalidad: Aplicación de escritorio
Tipo: Sistema POS + ERP comercial
Base de datos: SQLite
País de operación: Colombia
Integración tributaria: Facturación Electrónica DIAN – Servicio Gratuito

---

1. OBJETIVO GENERAL

Desarrollar una aplicación de escritorio integral que permita administrar las operaciones comerciales, financieras y administrativas de diferentes tipos de negocios.

El aplicativo debe centralizar la información de cotizaciones, ventas, compras, inventarios, clientes, proveedores, caja y documentos electrónicos.

El sistema debe ser genérico y configurable, permitiendo su adaptación a:

- Tiendas y minimercados.
- Ferreterías.
- Comercios minoristas.
- Distribuidoras.
- Negocios de ropa y accesorios.
- Papelerías.
- Negocios de alimentos.
- Otros establecimientos comerciales.

El aplicativo debe funcionar localmente en computadores Windows, sin requerir conexión permanente a internet para sus operaciones internas.

2. ALCANCE DEL PROYECTO

El sistema estará compuesto por los siguientes módulos:

Código| Módulo| Prioridad
MOD-001| Configuración del negocio| Alta
MOD-002| Panel de control| Alta
MOD-003| Productos y servicios| Alta
MOD-004| Inventarios y Kardex| Alta
MOD-005| Clientes| Alta
MOD-006| Proveedores| Alta
MOD-007| Cotizaciones| Crítica
MOD-008| Ventas POS| Crítica
MOD-009| Compras| Alta
MOD-010| Caja y tesorería| Alta
MOD-011| Facturación electrónica DIAN| Crítica
MOD-012| Cuentas por cobrar| Media
MOD-013| Cuentas por pagar| Media
MOD-014| Reportes e indicadores| Alta
MOD-015| Seguridad y auditoría| Alta
MOD-016| Copias de seguridad| Alta

3. ARQUITECTURA TECNOLÓGICA

3.1. Tecnologías principales

Componente| Tecnología propuesta
Lenguaje de programación| Python
Entorno de desarrollo| Visual Studio
Base de datos| SQLite
ORM| Entity Framework Core
Arquitectura| Modular por capas
Generación PDF| QuestPDF o alternativa compatible
Exportación Excel| ClosedXML
Reportes| Motor de informes PDF y Excel
Instalador| Windows Installer / MSIX
Control de versiones| Git

La versión definitiva de cada dependencia debe verificarse por compatibilidad con el entorno de compilación.

3.2. Arquitectura por capas

La solución debe separar responsabilidades.

Capa 1. Presentación

Interfaz gráfica de Windows.

Responsabilidades:

- Formularios.
- Menús.
- Panel de indicadores.
- Tablas.
- Ventanas de edición.
- Validaciones visuales.

Capa 2. Lógica de negocio

Responsabilidades:

- Cálculo de impuestos.
- Cálculo de descuentos.
- Validación de existencias.
- Conversión de cotizaciones.
- Control de ventas.
- Validación de pagos.
- Estados de documentos.

Capa 3. Acceso a datos

Responsabilidades:

- Consultas SQL.
- Guardado de información.
- Actualización de registros.
- Transacciones.
- Integridad referencial.

Capa 4. Integraciones

Responsabilidades:

- Facturación electrónica.
- Exportaciones.
- Importaciones.
- Impresión.
- Generación de documentos.

Capa 5. Seguridad

Responsabilidades:

- Usuarios.
- Roles.
- Permisos.
- Auditoría.
- Copias de seguridad.

4. DISEÑO DE LA INTERFAZ

La aplicación tendrá una interfaz moderna, profesional y organizada.

4.1. Menú principal

1. Inicio.
2. Cotizaciones.
3. Ventas POS.
4. Productos.
5. Inventarios.
6. Compras.
7. Clientes.
8. Proveedores.
9. Caja.
10. Facturación electrónica.
11. Cuentas por cobrar.
12. Cuentas por pagar.
13. Informes.
14. Configuración.

4.2. Panel principal

Debe mostrar:

- Ventas del día.
- Ventas del mes.
- Número de transacciones.
- Cotizaciones pendientes.
- Cotizaciones aceptadas.
- Valor total cotizado.
- Inventario valorizado.
- Productos con stock bajo.
- Cuentas por cobrar.
- Cuentas por pagar.
- Ganancia bruta estimada.
- Estado de caja.

Los indicadores deben actualizarse a partir de la información almacenada en la base de datos.

5. MÓDULO DE CONFIGURACIÓN DEL NEGOCIO

Debe permitir configurar:

- Razón social.
- Nombre comercial.
- NIT.
- Dígito de verificación.
- Dirección.
- Ciudad.
- Departamento.
- Teléfono.
- Correo electrónico.
- Logotipo.
- Moneda.
- Zona horaria.
- Régimen y responsabilidades tributarias aplicables.
- Tarifas de impuestos.
- Datos de contacto.

Debe permitir configurar prefijos internos independientes para:

- Cotizaciones.
- Ventas.
- Compras.
- Órdenes.
- Devoluciones.
- Recibos de caja.

La numeración tributaria debe manejarse separadamente de la numeración interna.

6. MÓDULO DE PRODUCTOS Y SERVICIOS

6.1. Registro de productos

Campos requeridos:

- ID.
- Código interno.
- Código de barras.
- Nombre.
- Descripción.
- Categoría.
- Marca.
- Unidad de medida.
- Costo de adquisición.
- Precio de venta.
- Impuesto asociado.
- Margen de utilidad.
- Stock actual.
- Stock mínimo.
- Stock máximo.
- Estado.

6.2. Funcionalidades

- Crear productos.
- Editar productos.
- Desactivar productos.
- Buscar por nombre.
- Buscar por código.
- Leer código de barras.
- Importar productos desde Excel o CSV.
- Exportar catálogo.
- Consultar historial.
- Manejar diferentes listas de precios.

6.3. Reglas

No permitir códigos internos duplicados.

No permitir existencias negativas salvo autorización y configuración expresa.

Los cambios de costo y precio deben quedar registrados en auditoría.

7. MÓDULO DE INVENTARIOS

El inventario debe actualizarse automáticamente a partir de las operaciones comerciales.

7.1. Movimientos

- Entrada por compra.
- Salida por venta.
- Salida por consumo.
- Devolución de cliente.
- Devolución a proveedor.
- Ajuste positivo.
- Ajuste negativo.
- Traslado entre ubicaciones.

7.2. Kardex

Debe mostrar:

- Fecha.
- Documento.
- Tipo de movimiento.
- Cantidad de entrada.
- Cantidad de salida.
- Saldo.
- Costo unitario.
- Usuario responsable.

7.3. Alertas

- Stock mínimo.
- Productos agotados.
- Productos sin movimiento.
- Diferencias de inventario.
- Productos con margen negativo.

8. MÓDULO DE CLIENTES

Información:

- Tipo de identificación.
- Número de identificación.
- Nombre o razón social.
- Dirección.
- Ciudad.
- Teléfono.
- Correo.
- Responsabilidades tributarias cuando correspondan.
- Observaciones.

Funciones:

- Historial de compras.
- Historial de cotizaciones.
- Saldos pendientes.
- Estado del cliente.
- Exportación.

9. MÓDULO DE PROVEEDORES

Debe permitir:

- Registrar proveedores.
- Consultar información comercial.
- Registrar datos tributarios.
- Registrar contactos.
- Consultar historial de compras.
- Registrar condiciones de pago.
- Consultar productos suministrados.
- Consultar precios históricos.

10. MÓDULO DE COTIZACIONES

Este será uno de los módulos principales.

10.1. Creación

Debe permitir seleccionar:

- Cliente.
- Fecha.
- Fecha de vencimiento.
- Producto o servicio.
- Cantidad.
- Precio unitario.
- Descuento.
- Impuestos.
- Observaciones.
- Condiciones comerciales.

10.2. Cálculos automáticos

Subtotal = suma de los valores de los productos antes de impuestos.

Descuento = descuentos aplicables por línea y generales, sin duplicar su aplicación.

Impuestos = cálculo según la clasificación tributaria de cada producto.

Total = subtotal después de descuentos + impuestos + otros conceptos aplicables.

Los cálculos deben utilizar precisión decimal y reglas de redondeo consistentes.

10.3. Estados

- Borrador.
- Pendiente.
- Enviada.
- Aceptada.
- Rechazada.
- Vencida.
- Convertida en venta.
- Anulada.

10.4. Documentos

Generar cotizaciones PDF con:

- Logotipo.
- Información del establecimiento.
- Datos del cliente.
- Número de cotización.
- Fecha.
- Vigencia.
- Detalle de productos.
- Cantidades.
- Valores unitarios.
- Descuentos.
- Impuestos.
- Total.
- Condiciones comerciales.

10.5. Conversión a venta

Cuando una cotización sea aceptada:

1. Validar estado.
2. Consultar existencias.
3. Confirmar precios y condiciones.
4. Crear venta vinculada.
5. Conservar el historial de cotización.
6. Evitar duplicaciones.
7. Descontar inventario únicamente al confirmar la venta.

11. MÓDULO DE VENTAS POS

Debe disponer de una pantalla de venta rápida.

Funciones:

- Buscar productos.
- Escanear códigos.
- Agregar cantidades.
- Aplicar descuentos autorizados.
- Seleccionar cliente.
- Calcular impuestos.
- Registrar medios de pago.
- Realizar pagos mixtos.
- Imprimir comprobantes.
- Consultar ventas anteriores.
- Gestionar devoluciones.

Medios de pago configurables:

- Efectivo.
- Transferencia.
- Nequi.
- Daviplata.
- Tarjeta.
- Otros.

El sistema debe distinguir entre venta registrada, venta pagada y venta facturada electrónicamente.

12. MÓDULO DE COMPRAS

Debe permitir:

1. Crear solicitud u orden de compra.
2. Seleccionar proveedor.
3. Agregar productos.
4. Registrar cantidades.
5. Registrar costos.
6. Calcular impuestos.
7. Confirmar compra.
8. Registrar recepción.
9. Actualizar inventario.
10. Generar cuentas por pagar.

Debe existir trazabilidad entre compra, recepción, inventario y pago.

13. MÓDULO DE CAJA Y TESORERÍA

Funciones:

- Apertura de caja.
- Base inicial.
- Ingresos.
- Egresos.
- Retiros.
- Pagos.
- Cierre.
- Arqueo.
- Diferencias.
- Historial de movimientos.

El cierre debe comparar:

Efectivo esperado = base inicial + ingresos en efectivo - egresos en efectivo - retiros.

Los demás medios de pago deben conciliarse por separado.

14. FACTURACIÓN ELECTRÓNICA DIAN

14.1. Objetivo

Permitir que el POS gestione las ventas y mantenga trazabilidad de los documentos electrónicos emitidos mediante el servicio gratuito de la DIAN.

14.2. Aclaración técnica fundamental

El servicio gratuito de la DIAN es una solución independiente.

No debe suponerse que existe una API pública que permita conectar cualquier aplicación externa y transmitir facturas directamente desde el POS.

Se deben diferenciar tres modalidades:

1. Software gratuito de la DIAN.
2. Software propio habilitado.
3. Proveedor tecnológico autorizado.

Para el alcance inicial se utilizará el servicio gratuito de la DIAN mediante operación asistida.

14.3. Flujo inicial

1. Registrar la venta en el POS.
2. Verificar los datos del cliente.
3. Consultar el documento tributario que corresponde.
4. Ingresar al servicio gratuito de la DIAN.
5. Generar el documento electrónico.
6. Transmitirlo desde el servicio oficial.
7. Verificar su validación.
8. Registrar en el POS los datos del documento.
9. Asociar el PDF y XML cuando estén disponibles.
10. Conciliar venta y documento.

14.4. Información a registrar

- ID de venta.
- Tipo de documento.
- Número de documento.
- Prefijo.
- Fecha de expedición.
- CUFE o identificador correspondiente.
- Estado de validación.
- Fecha de validación.
- Ruta del PDF.
- Ruta del XML.
- Observaciones.

Estados:

- Pendiente de emisión.
- Emitido.
- En validación.
- Validado.
- Rechazado.
- Anulado o gestionado mediante el procedimiento tributario aplicable.

No se debe marcar como validado un documento sin evidencia de la respuesta oficial.

14.5. Automatización futura

Si posteriormente se desea transmitir directamente desde el POS:

- Implementar la modalidad de software propio.
- Consultar las especificaciones técnicas DIAN vigentes.
- Generar XML conforme al estándar aplicable.
- Implementar firma digital.
- Implementar transmisión.
- Procesar respuestas de validación.
- Implementar notas crédito y débito.
- Realizar pruebas de habilitación.
- Obtener autorización para operar.

Esta etapa debe ser independiente del módulo comercial.

14.6. Reglas de cumplimiento

El sistema debe distinguir entre factura electrónica de venta y documento equivalente electrónico POS.

La selección depende de la operación y de las obligaciones tributarias del establecimiento.

No se deben emitir documentos duplicados para una misma operación.

Las anulaciones, devoluciones y notas crédito deben seguir el procedimiento legal aplicable.

15. CUENTAS POR COBRAR

Funciones:

- Registrar ventas a crédito.
- Registrar abonos.
- Consultar saldos.
- Identificar vencimientos.
- Consultar historial de pagos.
- Generar estados de cuenta.

16. CUENTAS POR PAGAR

Funciones:

- Registrar obligaciones con proveedores.
- Registrar vencimientos.
- Registrar pagos parciales.
- Consultar saldos.
- Identificar obligaciones vencidas.
- Generar informes.

17. REPORTES E INDICADORES

El sistema debe generar:

Ventas

- Ventas diarias.
- Ventas mensuales.
- Ventas por cliente.
- Ventas por producto.
- Ventas por categoría.
- Ventas por medio de pago.

Rentabilidad

- Costo de ventas.
- Margen bruto.
- Utilidad estimada.
- Margen por producto.
- Productos con pérdidas.

Inventarios

- Existencias.
- Inventario valorizado.
- Rotación.
- Productos agotados.
- Productos de baja rotación.

Administración

- Cuentas por cobrar.
- Cuentas por pagar.
- Compras.
- Gastos.
- Cierres de caja.

Todos los reportes deben permitir exportación a Excel y PDF.

18. DISEÑO DE BASE DE DATOS

Se propone la siguiente estructura:

Tabla| Finalidad
businesses| Datos del establecimiento
users| Usuarios
roles| Roles
permissions| Permisos
products| Productos
categories| Categorías
taxes| Impuestos
price_lists| Listas de precios
customers| Clientes
suppliers| Proveedores
quotes| Cotizaciones
quote_items| Detalle de cotizaciones
sales| Ventas
sale_items| Detalle de ventas
purchases| Compras
purchase_items| Detalle de compras
inventory| Existencias
stock_movements| Movimientos
cash_sessions| Sesiones de caja
cash_movements| Movimientos de caja
payments| Pagos
accounts_receivable| Cuentas por cobrar
accounts_payable| Cuentas por pagar
electronic_documents| Documentos electrónicos
document_events| Historial de documentos
audit_logs| Auditoría
backups| Registro de respaldos

Reglas de integridad

- Llaves primarias.
- Llaves foráneas.
- Índices para búsquedas.
- Restricciones de unicidad.
- Transacciones.
- Validación de cantidades.
- Registro histórico.
- Control de concurrencia.

Las operaciones de venta e inventario deben ejecutarse dentro de transacciones para evitar inconsistencias.

19. SEGURIDAD

Implementar:

- Inicio de sesión.
- Contraseñas con hash seguro.
- Roles.
- Permisos.
- Bloqueo de operaciones sensibles.
- Registro de modificaciones.
- Registro de anulaciones.
- Control de acceso a configuración.
- Copias de seguridad.

No guardar contraseñas de la DIAN en texto plano ni automatizar el ingreso de credenciales al portal oficial.

20. COPIAS DE SEGURIDAD

El sistema debe disponer de:

- Respaldo manual.
- Respaldo automático.
- Selección de ubicación.
- Restauración.
- Verificación de integridad.
- Historial de respaldos.

Las copias deben realizarse de manera segura, sin copiar una base de datos activa de forma que quede inconsistente.

Se recomienda mantener una copia local y otra externa.

21. RENDIMIENTO

Objetivos técnicos:

- Carga inicial rápida.
- Búsqueda por código y nombre.
- Paginación en listados extensos.
- Índices de base de datos.
- Consultas optimizadas.
- Procesos de importación por lotes.
- Generación de reportes sin bloquear la interfaz.

El diseño debe permitir administrar decenas de miles de productos y crecer en cantidad de transacciones.

22. PLAN DE DESARROLLO

Fase| Actividad| Resultado
1| Arquitectura y configuración| Proyecto base
2| Base de datos| Modelo relacional
3| Productos y clientes| Catálogos funcionales
4| Inventarios| Kardex y movimientos
5| Cotizaciones| Cotizaciones PDF
6| Ventas POS| Registro comercial
7| Compras| Recepción e inventario
8| Caja| Control financiero
9| Facturación DIAN| Flujo asistido
10| Cuentas por cobrar/pagar| Gestión de cartera
11| Reportes| Indicadores
12| Seguridad y pruebas| Versión candidata
13| Instalador| Aplicación Windows

Duración estimada: 8 a 12 semanas, dependiendo de la profundidad de las pruebas y de la disponibilidad de los requisitos tributarios.

23. PRUEBAS Y CRITERIOS DE ACEPTACIÓN

El sistema no se considerará terminado hasta superar pruebas como:

Cotizaciones

- Crear cotización.
- Modificar cotización.
- Calcular impuestos.
- Exportar PDF.
- Convertir en venta.
- Evitar conversiones duplicadas.

Inventarios

- Registrar entrada.
- Registrar salida.
- Verificar saldo.
- Consultar Kardex.
- Validar ajustes.

Ventas

- Registrar venta.
- Calcular descuentos.
- Validar pagos.
- Descontar inventario.
- Consultar historial.

DIAN

- Registrar documentos.
- Asociar documentos a ventas.
- Guardar identificadores.
- Registrar validación.
- Consultar trazabilidad.

Seguridad

- Validar usuarios.
- Validar permisos.
- Verificar respaldos.
- Restaurar información.

24. ENTREGABLES

El proyecto debe entregar:

1. Código fuente completo.
2. Solución Visual Studio.
3. Base de datos SQLite.
4. Scripts de inicialización.
5. Manual de instalación.
6. Manual de usuario.
7. Manual técnico.
8. Plantillas de importación.
9. Formatos PDF.
10. Instalador Windows.
11. Mecanismo de respaldo.
12. Documentación de integración DIAN.

25. CRITERIO FINAL DEL PROYECTO

El POS Comercial debe ser una aplicación de escritorio estable, configurable, modular y escalable.

La prioridad será garantizar que los módulos comerciales funcionen correctamente y compartan una única fuente de información.

La integración tributaria debe respetar los mecanismos oficiales de la DIAN, sin simular validaciones ni presentar documentos internos como facturas electrónicas autorizadas.

Resultado esperado: un sistema integral que permita administrar un negocio desde un único computador, desde la elaboración de una cotización hasta la venta, actualización de inventario, control de caja y trazabilidad de la facturación electrónica.