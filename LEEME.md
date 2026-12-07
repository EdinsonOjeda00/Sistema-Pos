# Sistema Integral de Facturacion, Ventas y Control de Inventario

Aplicacion de **escritorio nativa** (no es una pagina web) para pequenas empresas
de comercializacion de aires acondicionados, refrigeracion, repuestos,
herramientas, accesorios y articulos de ferreteria. Funciona sin internet y sin
servidor: todo corre en el computador del negocio.

---

## 1. Como ejecutarla

**Paso 1.** Instale Python 3.9 o superior (marque la casilla
*"Add Python to PATH"* durante la instalacion en Windows).

**Paso 2.** Abra una terminal (CMD o PowerShell en Windows) en la carpeta del
programa y ejecute una sola vez:

```
pip install -r requisitos.txt
```

**Paso 3.** Cada vez que quiera usar el sistema:

```
python main.py
```

En Windows tambien puede hacer doble clic en **`Ejecutar_Sistema.bat`**.

**Acceso inicial**

| Usuario | Contrasena | Perfil |
|---|---|---|
| `admin` | `admin123` | Administrador |

Cambie esa contrasena la primera vez desde **Usuarios → Cambiar contrasena**.

---

## 2. Que hace el sistema

### Tablero (panel principal)
Ventas del dia y del mes, utilidad del mes, productos registrados, valor del
inventario al costo y a la venta, productos por agotarse, productos agotados,
clientes registrados, ultimas facturas, ventas de los ultimos 7 dias y ultimos
movimientos de inventario. Los indicadores son botones: al pulsarlos abren su
modulo.

### Facturacion (venta rapida por codigo de barras)
1. Escanee el codigo de barras: el producto aparece con nombre, descripcion y
   precio.
2. Si vuelve a escanear el mismo producto, la cantidad sube sola.
3. El sistema multiplica, suma, aplica descuento por linea y global, calcula el
   impuesto configurable y muestra el total.
4. Seleccione el cliente, la forma de pago (efectivo, transferencia, tarjeta,
   credito u otro) y el efectivo recibido para calcular el cambio.
5. Pulse **COBRAR Y GUARDAR (F12)**: la factura se guarda con numero consecutivo
   y el inventario se descuenta automaticamente. No permite facturar mas
   unidades que las existentes ni repetir un numero de factura.
6. Se abre la vista previa para imprimir o guardar en PDF.

Atajos: `F3` cantidad/descuento · `F4` vaciar · `F6`/`F9` buscar · `F7` cliente
nuevo · `F8` imprimir ultima · `F12` cobrar · `Supr` quitar linea.

### Entrada de mercancia (por escaner)
Herramienta pensada para trabajar **solo con el lector**: escanee y el sistema
identifica el producto; si el codigo no existe, ofrece registrarlo nuevo con ese
mismo codigo. Pide cantidad y costo, acumula lineas, permite editarlas o
quitarlas y al confirmar actualiza las existencias y deja el movimiento en el
historial con su referencia y observaciones.

### Inventario
Catalogo completo con busqueda y filtros, alertas de existencias bajas y
agotados, movimientos por producto, ajustes con motivo, cambio de precio,
historial de entradas y salidas, y exportacion a Excel o PDF.

### Compras
Recepcion de mercancia de proveedores escaneando codigos, con factura del
proveedor, fecha, forma de pago y actualizacion del ultimo costo de compra.
Historial y detalle de cada compra.

### Clientes y proveedores
Base de datos con historial de ventas, facturas asociadas, saldos por cobrar de
las ventas a credito y, en proveedores, que productos suministra y cuanto se le
ha comprado.

### Facturas emitidas
Consulta por periodo o texto, vista previa, **reimpresion** de cualquier factura
anterior, anulacion (devuelve la mercancia al inventario) y exportacion.

### Reportes
Ventas diarias, semanales, mensuales, por rango de fechas, por forma de pago,
por categoria y por cliente; productos mas vendidos; productos con mayor
rentabilidad y margen; inventario disponible; agotados; existencias bajas;
compras realizadas y por proveedor; movimientos de inventario; ganancias
estimadas. Todos exportables a **Excel** y **PDF**.

### Impresion (cualquier impresora instalada)
La vista previa incluye: tamano de papel **Carta, Oficio, A4 y tirilla de 80 mm
y 58 mm** para impresoras termicas POS, papel **personalizado** (ancho y alto en
mm), orientacion vertical u horizontal, los cuatro margenes, escala de impresion
y codigo de barras de la factura. Al pulsar *Imprimir* se abre el cuadro de
dialogo del sistema operativo, donde puede elegir la impresora instalada (laser,
inyeccion o POS) y su propia configuracion. Tambien puede **guardar en PDF** y
abrir el PDF en el visor del sistema.

### Usuarios y seguridad
Acceso con usuario y contrasena, tres perfiles (Administrador, Vendedor,
Almacenista) que limitan los modulos visibles, contrasenas cifradas con SHA-256
y **bitacora** de quien hizo cada operacion.

### Configuracion de la empresa
Nombre, NIT, direccion, telefono, correo, ciudad y logotipo (se imprime en la
factura); moneda y decimales; impuesto y tarifa; descuento maximo; prefijos y
numeracion de facturas; resolucion o autorizacion; mensajes del documento;
formatos de impresion; y las reglas del sistema (permitir o no stock negativo,
exigir cliente, abrir la impresion automaticamente al cobrar).

### Respaldos
Copias de seguridad de la base de datos con un clic, restauracion de cualquier
copia anterior (guarda una copia de seguridad antes de sobrescribir) y
exportacion completa de toda la informacion a un archivo ZIP con los datos en
CSV.

---

## 3. Reglas automaticas que aplica el sistema

- Cada producto tiene un codigo de barras **unico**.
- El ingreso de mercancia y la facturacion se hacen **escaneando el codigo**.
- Al escanear aparece la informacion del producto; al escribir la cantidad se
  multiplica por el precio unitario y el total se recalcula solo.
- Al confirmar una compra o entrada, el inventario **aumenta**; al confirmar una
  venta, **disminuye**.
- No se permite inventario negativo ni facturar mas de lo disponible.
- No se puede duplicar una factura ni su numero.
- **Todos** los movimientos quedan en el historial con fecha, usuario y origen.
- Las facturas anteriores se pueden consultar, reimprimir y anular.

---

## 4. Impresoras de codigos de barras

El sistema funciona con cualquier lector USB o inalambrico que se comporte como
**teclado** (es lo habitual: no requiere instalar controladores especiales).
Configure el lector para que envie **Enter** al final de cada lectura, de modo
que el sistema capture el codigo automaticamente.

---

## 5. Estructura del proyecto

```
SistemaFacturacion/
├── main.py                  Arranque de la aplicacion
├── requisitos.txt           Dependencias (PySide6 y librerias de PDF/Excel)
├── Ejecutar_Sistema.bat     Acceso directo para Windows
├── config.py                Configuracion general y formato de moneda
├── database.py              Base de datos SQLite y esquema
├── servicios.py             Reglas de negocio (inventario, ventas, compras, reportes)
├── impresion.py             Factura en PDF y formatos de impresion
├── exportacion.py           Reportes a Excel y PDF
├── respaldo.py              Copias de seguridad
├── datos/                   Se crea sola: base de datos, configuracion y respaldos
└── interfaz/
    ├── estilo.py            Paleta y hoja de estilo
    ├── comunes.py           Tarjetas, tablas y mensajes reutilizables
    ├── login.py             Ventana de acceso
    ├── ventana.py           Ventana principal y navegacion
    ├── tablero_ui.py        Panel principal
    ├── facturacion_ui.py    Facturacion y vista previa de impresion
    ├── inventario_ui.py     Inventario, productos y entrada de mercancia
    ├── compras_ui.py        Compras y recepcion de mercancia
    ├── terceros_ui.py       Clientes y proveedores
    ├── paneles_ui.py        Usuarios, historial, respaldos y facturas
    ├── reportes_ui.py       Reportes y exportacion
    └── configuracion_ui.py  Configuracion de la empresa
```

---

## 6. Copias de seguridad recomendadas

Use **Respaldos → Crear copia de seguridad ahora** al final de cada jornada y
guarde una copia en una memoria USB o en la nube. La carpeta `datos` contiene
todo el sistema; puede copiarla completa.
