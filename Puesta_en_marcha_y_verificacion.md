# PUESTA EN MARCHA Y VERIFICACIÓN EN PANTALLA

**Sistema Integral de Facturación, Ventas e Inventario**

_Qué revisar en la rama mejoras-prompt-maestro y cómo reportar cualquier fallo para que se pueda corregir sin adivinar._

## 1. DE QUÉ VA ESTE DOCUMENTO

Durante el desarrollo se hicieron cambios que compilan y pasan pruebas automáticas contra el código real, pero que nadie ha visto funcionar en pantalla. El entorno donde se programan no tiene pantalla ni PySide6, así que la comprobación visual queda de tu lado. Ese es el propósito de esta guía: que abras el sistema y verifiques, en un orden concreto, lo que se cambió.

Regla del proyecto, que sigue vigente: nada se marca como terminado sin haberlo visto funcionar en pantalla. Por eso aquí no se afirma que algo funcione; se dice qué debería verse y cómo avisar si no se ve.

### Qué contiene la rama

| Commit | Qué cambió |
| --- | --- |
| `af2d7e8` | Columna `es_demo` en productos, migración y limpiador del catálogo de ejemplo |
| `22dc024` | Panel de inventario reparado, con el botón de vaciar el catálogo |
| `d562eece` | Marcado del catálogo de ejemplo al arrancar el sistema |
| `706d7c63` | Servicios de consulta de inventario y de ventas |
| `675afd05` | Códigos reales del catálogo de ejemplo (los 17 del sistema) |
| `eefcd42a` | Servicio de reportes y tablero migrado al contenedor |
| `fcb66ec1` | Ventana principal conectada al contenedor |
| `c97a9d2a` | Fachada de inventario para la interfaz |
| `dea33227` | Panel de inventario conectado a la fachada (quedó roto) |
| `062189f7` | Reparación del panel: compila y está completo |

## 2. CÓMO ABRIR EL SISTEMA

Trabaja sobre la rama de los cambios, no sobre `main`. En una terminal, dentro de la carpeta del proyecto:

```bash
git checkout mejoras-prompt-maestro
git pull
pip install -r requisitos.txt
python main.py
```

También puedes abrirlo con el archivo `Ejecutar_Sistema.bat` que ya trae el proyecto, que evita abrir la consola.

### Antes de empezar

- Haz una copia de la carpeta `datos` antes de probar. Los cambios incluyen migraciones de la base y conviene poder volver atrás.
- Entra con el usuario administrador. Si la base es nueva, el sistema lo crea solo.
- Ten a mano un producto real de prueba. Varias comprobaciones piden distinguir un producto propio de uno de ejemplo.

## 3. QUÉ PROBAR, EN ESTE ORDEN

El orden va de lo más simple a lo más complejo. Si algo falla en el primer bloque, tiene poco sentido seguir: los siguientes se apoyan en él.

### 3.1. Que el sistema abra

- La ventana principal aparece con el menú lateral a la izquierda.
- El módulo que se abre de entrada es Facturación o el Tablero, según el perfil.
- Arriba a la derecha se ve la fecha y hora del sistema.
- Si aparece un recuadro de error al arrancar, apunta el texto completo.

### 3.2. El tablero (panel migrado al contenedor)

- Entra al módulo Tablero desde el menú lateral.
- Deberían verse ocho tarjetas: ventas de hoy, ventas del mes, utilidad del mes, productos registrados, valor del inventario, existencias bajas, productos agotados y clientes registrados.
- Debajo, cuatro tablas: últimas facturas, productos por agotarse, ventas de los últimos 7 días y últimos movimientos de inventario.
- Haz clic en cualquier tarjeta: debe llevar al módulo correspondiente.
- El saludo de arriba debe nombrarte y mostrar la fecha de hoy.

Aviso importante: este es el panel que pasó a usar el contenedor de dependencias. Si el tablero se queda vacío, muestra ceros o revienta, es aquí donde primero hay que mirar, porque el resto de paneles todavía usan la capa anterior y no dependen de este cambio.

### 3.3. El botón de vaciar el catálogo de ejemplo

- Entra al módulo Inventario.
- En la fila de botones, junto a Exportar inventario, debe estar **Vaciar catálogo de ejemplo**.
- Púlsalo. Si el sistema trae su catálogo de ejemplo, debe mostrarte cuántos productos están marcados, cuántos se borrarán y cuántos se conservarán desactivados por tener historial.
- Si te dice que no hay productos marcados, significa que el catálogo de ejemplo ya no está o que los códigos no coinciden: anótalo y repórtalo.
- Al confirmar, los productos de ejemplo deben desaparecer de la lista y los productos reales deben seguir ahí, intactos.

Este botón es el único sitio del sistema que borra en bloque. Antes de usarlo, comprueba que tienes copia de la carpeta `datos`.

### 3.4. El panel de inventario

- La pestaña Existencias debe listar los productos con existencia, mínimo, costo, precio y utilidad.
- Las existencias por debajo del mínimo deben salir resaltadas, y las de cero en rojo.
- Los filtros de búsqueda, categoría y orden deben funcionar al cambiar.
- Registrar un producto nuevo con su código de barras: al guardar, aparece en la lista con la existencia que indicaste.
- Editar ese producto y cambiarle el precio.
- Ajustar existencia y comprobar que el cambio queda registrado con su motivo.
- Ver el historial del producto: deben verse los movimientos, incluido el ingreso inicial.

El panel de inventario también se conectó a la fachada nueva. Si algo de esta lista se comporta raro, es la otra zona a revisar con prioridad.

### 3.5. Una venta completa

- Entra a Facturación y escanea un producto por su código de barras.
- Al escanear debe aparecer el nombre, la descripción y el precio.
- Agrega cantidad: el sistema multiplica por el precio y actualiza el total.
- Elige forma de pago y comprueba el aviso de cambio o faltante.
- Confirma la venta y verifica que la existencia del producto bajó.
- Intenta vender más unidades de las que hay: debe impedirlo.

### 3.6. Que no se pierda lo que ya funcionaba

- Anular una factura y comprobar que la mercancía vuelve al inventario.
- Consultar Facturas emitidas, reimprimir una y probar la vista previa.
- Exportar un reporte a Excel y a PDF.
- Registrar una entrada de mercancía escaneando.
- Cerrar sesión y volver a entrar.

## 4. CÓMO REPORTAR UN FALLO

Un informe que sirva tiene cuatro datos. Sin ellos, corregir es adivinar, y adivinar añade errores nuevos encima de los que ya había.

| Dato | Ejemplo |
| --- | --- |
| Qué hacías | Escaneé el código 7702001000011 en Facturación |
| Qué esperabas | Que agregara el producto a la factura |
| Qué pasó | No pasó nada y quedó el campo vacío |
| Mensaje de error, completo | Y la línea que nombra, si la nombra |

La ventana del error suele poder copiarse. Si no, una foto de la pantalla con el texto entero sirve.

Un ejemplo de informe útil:

> Entré a Inventario, pulsé Ajustar existencia, elegí un producto y al confirmar salió este texto: `TypeError: 'NoneType' object is not subscriptable`, y menciona la línea 845 de `inventario_ui.py`. Antes de eso había vaciado el catálogo de ejemplo.

Ahora mismo no sirve como informe: «el inventario no funciona». No dice dónde, ni qué decía el error, ni qué se hizo antes.

## 5. LO QUE FALTA Y LO QUE NO ESTÁ PROBADO

### Pendientes del Prompt Maestro

- Migrar al contenedor los paneles que faltan: facturación, entradas, facturas emitidas, compras, clientes, proveedores, reportes, usuarios, historial, respaldo y configuración. Solo están hechos el tablero y inventario.
- Corregir la rama `migracion-ui`, que tiene archivos de interfaz con texto de relleno por un fallo al subirlos.
- Evaluar la facturación electrónica según el país y sus requisitos legales.

### Lo que no está visto en pantalla

Todo lo listado en el punto 3 está sin abrir. Los cambios compilan y tienen pruebas automáticas sobre base de datos real, pero eso no es lo mismo que verlos funcionar. Los dos sitios con más riesgo son el tablero, por el cambio a los servicios de consulta, y el botón de vaciar el catálogo, porque borra.

### Un aviso sobre el borrado

El marcado del catálogo de ejemplo usa los 17 códigos de barras que el sistema crea solo. Si más adelante cambias ese catálogo en `servicios.py`, hay que actualizar la misma lista en `esquema.py`, o el botón dejará de reconocer los productos de ejemplo.

## 6. ORDEN SUGERIDO PARA LA PRÓXIMA TANDA

Con lo que devuelvas de la prueba en pantalla se decide el siguiente paso. Si el tablero y el panel de inventario funcionan, el camino natural es seguir con los paneles que faltan, empezando por los más pequeños, y abrir el PR para revisar todo junto.

1. Primero: probar y reportar. Sin eso, seguir programando es escribir sobre código que nadie ha visto correr.
2. Segundo: corregir lo que aparezca, con los informes del punto 4.
3. Tercero: migrar los paneles restantes, uno por uno, verificando cada uno.
4. Cuarto: abrir el PR de la rama completa para revisión.
