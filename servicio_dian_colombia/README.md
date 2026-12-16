# Servicio Independiente de Facturacion Electronica DIAN Colombia (`dian_colombia`)

Complemento y servicio HTTP REST autonomo para **Facturacion Electronica de Venta** y **Documento Equivalente Electronico POS** en Colombia, completamente desacoplado de cualquier POS o ERP (conforme a `Plan.MD` Secciones 14, 18, 19, 23, 24 y 25).

No tiene dependencias del proyecto comercial principal ni dependencias externas obligatorias (usa biblioteca estandar de Python; `cryptography` es opcional unicamente para firma XAdES-EPES real con certificado `.p12`/`.pfx`).

## 1. Normativa DIAN Colombia implementada

- **Resolucion DIAN 000165 de 2023** y **Anexo Tecnico FE v1.9**:
  - Generacion de **XML UBL 2.1** (`Invoice` `01`, Documento Equivalente POS `20`, `CreditNote` `91`, `DebitNote` `92`, Nota de Ajuste POS `95`).
  - Calculo exacto de **CUFE** / **CUDE** (`SHA-384`, 96 caracteres hexadecimales), **DV NIT** modulo 11, `SoftwareSecurityCode` y codigo **QR** oficial (`catalogo-vpfe.dian.gov.co` / `catalogo-vpfe-hab.dian.gov.co`).
  - Analisis y verificacion de XML oficiales DIAN (`Invoice`, `AttachedDocument`, `ApplicationResponse`).
  - Catalogos normativos oficiales (Tabla 13.2.1 incluyendo PPT `48`, Tributos Tabla 13.2.2, Medios de pago Tabla 13.3.4.2, Conceptos Nota Credito `1`–`6` y Nota Debito `1`–`4`).
- **Politica de Firma DIAN v2**: firma **XAdES-EPES** con certificado PKCS#12 (`.p12`/`.pfx`) y empaquetado `.zip` con nomenclatura oficial DIAN.
- **Web Services SOAP 1.2 DIAN (`WcfDianCustomerServices`)**:
  - Habilitacion (`ambiente="2"`): `https://vpfe-hab.dian.gov.co/WcfDianCustomerServices.svc`
  - Produccion (`ambiente="1"`): `https://vpfe.dian.gov.co/WcfDianCustomerServices.svc`
  - Operaciones: `SendBillSync`, `SendBillAsync`, `SendTestSetAsync`, `GetStatus`, `GetStatusZip`, `GetNumberingRange`.

## 2. Tres modalidades diferenciadas

1. `servicio_gratuito` (defecto): operacion asistida. Bloquea transmision directa y automatizacion del portal DIAN; concilia documentos emitidos en el portal oficial verificando evidencia (CUFE/XML/`ApplicationResponse`).
2. `software_propio`: genera UBL 2.1, firma XAdES-EPES con `.p12`, empaqueta ZIP y transmite via SOAP 1.2 a DIAN.
3. `proveedor_tecnologico`: delega via HTTP REST con token Bearer desde variable de entorno.

### Reglas estrictas de seguridad e integridad

- Nunca guarda claves, PIN ni contrasenas DIAN en disco (`dian_config.json` bloquea claves sensibles).
- Nunca marca un documento o nota como `Validado` sin evidencia oficial.
- Impide duplicacion de documentos por `referencia_externa` o por `(tipo_documento, prefijo, numero_documento)`.
- Impide anular directamente un documento `Validado` sin emitir primero Nota Credito Electronica o Nota de Ajuste POS.

## 3. Dos formas de integracion

### A. Como servicio HTTP REST independiente

```powershell
cd servicio_dian_colombia
$env:DIAN_API_KEY = "su-token-local"
py -m dian_colombia --host 127.0.0.1 --port 8787 --datos .\datos_dian
```

O con doble clic en `Ejecutar_Servicio_DIAN.bat`.

Desde cualquier POS/ERP en Python usando el cliente incluido:

```python
from dian_colombia import ClienteHttpDian

cliente = ClienteHttpDian("http://127.0.0.1:8787", api_key="su-token-local")
print(cliente.health())
```

### B. Como complemento/libreria Python instalable

```powershell
py -m pip install -e .\servicio_dian_colombia
# Opcional para firma XAdES-EPES real con certificado .p12:
py -m pip install -e .\servicio_dian_colombia[firma]
```

```python
from dian_colombia import ServicioFacturacionDian

svc = ServicioFacturacionDian("./datos_dian")
svc.actualizar_configuracion({
    "razon_social": "MI EMPRESA S.A.S.",
    "nit": "800197268",
    "dv": "4",
    "correo": "facturacion@miempresa.co",
})
```

## 4. Variables de entorno (secretos)

| Variable | Uso |
| --- | --- |
| `DIAN_API_KEY` | Token requerido en cabecera `X-API-Key` o `Authorization: Bearer` |
| `DIAN_CLAVE_TECNICA` | Clave tecnica de resolucion DIAN para calculo de CUFE (`01`) |
| `DIAN_SOFTWARE_PIN` | PIN del software para `SoftwareSecurityCode` y CUDE (`20`, `91`, `92`, `95`) |
| `DIAN_CERT_PASSWORD` | Contrasena del certificado digital `.p12` / `.pfx` |
| `DIAN_PT_TOKEN` | Token Bearer del Proveedor Tecnologico autorizado |

## 5. Endpoints REST v1 (`GET /openapi.json`)

- `GET /openapi.json` — especificacion OpenAPI 3.0.3
- `GET /api/v1/dian/health` — estado del servicio y modalidad activa (sin secretos)
- `GET /api/v1/dian/catalogos` — catalogos oficiales DIAN Colombia
- `GET / PUT /api/v1/dian/configuracion` — configuracion no sensible del emisor
- `GET /api/v1/dian/resumen` — contadores de documentos y notas
- `POST /api/v1/dian/utilidades/dv` — calculo/validacion DV NIT Colombia
- `POST /api/v1/dian/utilidades/cufe` — calculo SHA-384 de CUFE/CUDE y QR
- `POST /api/v1/dian/prevalidar` — prevalidacion Anexo Tecnico 1.9
- `GET /api/v1/dian/documentos` y `GET /api/v1/dian/documentos/{referencia}`
- `POST /api/v1/dian/documentos/xml` — generacion XML UBL 2.1 + CUFE/CUDE
- `POST /api/v1/dian/documentos/verificar-xml` — analisis XML oficial DIAN
- `POST /api/v1/dian/documentos/asistido` — registro asistido (Servicio Gratuito)
- `POST /api/v1/dian/documentos/transmitir` — transmision oficial (`software_propio` / `proveedor_tecnologico`)
- `POST /api/v1/dian/documentos/consultar-estado` — consulta `GetStatus` / `GetStatusZip`
- `GET / POST /api/v1/dian/notas` — gestion de Notas Credito (`91`), Debito (`92`) y Ajuste POS (`95`)

## 6. Pruebas del complemento

```powershell
cd servicio_dian_colombia
py -m unittest discover -s tests -v
```
