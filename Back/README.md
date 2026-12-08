# NutriSalud — Backend V3

Sistema de Gestión y Monitoreo de Evaluaciones de Salud Ocupacional y Nutricional. Proyecto Integrador del **Grupo 05 de Cibertec**.

El backend conserva 13 modelos y una Base SQLAlchemy, DDL V3 manual, 14 repositories y los servicios de dominio existentes. La API implementa **55 operaciones de negocio nuevas: 57 operaciones OpenAPI en 49 rutas**, con Bearer/JWT y permisos provisionales explícitos. Dashboard general/clínico, seguimiento y reportes JSON provisionales están implementados. Notificaciones y worker independiente conservan MAIL_ENABLED=False; SMTP real, datos iniciales autorizados, PDF/Excel y carga productiva siguen pendientes. No se presenta como despliegue de producción.

NutriSalud busca reemplazar registros dispersos en documentos y hojas de cálculo por gestión de trabajadores, evaluaciones, historiales y comunicación automática. El alcance académico es la validación en un ambiente de pruebas, sin puesta en producción definitiva.

## Objetivos

- Reducir un 50 % el tiempo promedio de registro y procesamiento de resultados al cabo de seis semanas de implementación.
- Notificar al menos el 95 % de las **evaluaciones únicas** dentro de los cinco minutos posteriores al registro durante las primeras seis semanas de uso. Correcciones y reintentos no deben duplicar el denominador.
- Consultar evolución de peso, IMC, salto y potencia estimada, variaciones, tiempo transcurrido y estadísticas por empresa.

Son objetivos del proyecto; no se afirma que se hayan alcanzado.

## Stack y arquitectura

Python 3.14; SQLAlchemy ORM síncrono 2.1.9; Pydantic 2.14.4; MySQL 8.0.16 o superior con InnoDB/utf8mb4 y base `nutrisalud_db`. El entorno Windows existente ejecuta Python 3.14.7 y Pytest 9.2.0.

`requirements.txt` (UTF-16 con BOM) conserva FastAPI, Uvicorn, PyMySQL, Pydantic Settings, PyJWT, Pwdlib/bcrypt, FastAPI-Mail, Jinja2 y herramientas de pruebas, además de dependencias de soporte. No se instalaron ni modificaron dependencias durante esta actualización. Están integrados FastAPI/Uvicorn, Pydantic Settings, SQLAlchemy/PyMySQL, pwdlib/bcrypt, PyJWT y las herramientas de pruebas, además de modelos y contratos.

Arquitectura: `Router → Service → Repository → SQLAlchemy ORM → MySQL`. El frontend Angular/Angular Material/Chart.js es un proyecto independiente. Los routers no contendrán lógica de negocio ni consultas directas a la base.

| Directorio | Estado y responsabilidad |
| --- | --- |
| `app/models/` | 13 entidades, enumeraciones y relaciones bidireccionales implementadas |
| `app/schemas/` | Contratos previos, 18 estadísticos y contratos API separados para dashboard, consultas y resumen seguro de notificaciones |
| `app/core/database.py` | Una Base compartida; engine y sesiones síncronos diferidos, comprobación de conexión y cierre del pool |
| `app/core/config.py` | Settings centralizado con validación, secretos protegidos y URL estructurada |
| `app/core/security.py` | Hash/verificación bcrypt y JWT; autenticación/RBAC aplicados por dependencies y servicios |
| `app/core/exceptions.py` | AppError independiente de HTTP/BD |
| `app/utils/paginacion.py` | Offset, total de páginas y construcción de resultados con DTO públicos |
| `app/utils/respuestas.py` | Sobres JSON satisfactorios y de error, sin serializadores propios |
| `app/utils/calculos.py` | IMC, altura y estimación de potencia Sayers con Decimal y ROUND_HALF_UP |
| `app/main.py` | FastAPI, lifespan, CORS, endpoints y cuatro manejadores globales seguros |
| `app/repositories/` | 14 repositories ORM síncronos; dashboard con 11 funciones de lectura |
| `app/services/` | 16 módulos implementados: 12 de dominio previos y dashboard, reportes JSON, catálogos y consulta segura de notificaciones |
| `app/dependencies/` | Usuario actual desde Bearer/JWT y MySQL; exigencia parametrizada de roles oficiales |
| `app/routers/` | 15 routers registrados en main.api; validación Query/body, roles y DTO públicos |
| `app/templates/emails/` | OTP y resultados/correcciones con autoescape Jinja2; SMTP real pendiente |
| `tests/unit/` | Pruebas de dominio, infraestructura, seguridad, respuestas y 13 repositories; sin MySQL |
| `tests/integration/` | 421 casos en la última referencia global de repository; no ejecutados durante la implementación HTTP |

## Datos mínimos de desarrollo

Desde Back, con `.venv` y configuración existentes:

```powershell
.\.venv\Scripts\python.exe -B scripts/seed.py
```

Carga expresamente autorizada para nutrisalud_db: roles ADMINISTRADOR/MEDICO_OCUPACIONAL/EVALUADOR, tipos IMC/SALTO_VERTICAL, seis categorías IMC documentadas y administrador inicial. Verifica configuración de desarrollo y nombre real de base mediante SELECT DATABASE(); exige MAIL_ENABLED=False. Contraseña solicitada dos veces mediante getpass, sin literal ni logs; bcrypt existente. Consulta antes de insertar, no asume IDs ni actualiza usuarios/passwords/catálogos; ante conflictos aborta. Commit único, rollback y cierre seguro. No DDL ni datos ficticios de negocio. El script está probado con mocks (13/13); la carga real y la creación del administrador todavía no se han ejecutado. Luego usar POST /api/v1/auth/login en Swagger y Authorize con el token devuelto.

## API REST y Swagger — 04/12/2026

Con el entorno y `.env` existentes, ejecutar manualmente desde Back:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Abrir http://127.0.0.1:8000/docs. Usar `POST /api/v1/auth/login` con una cuenta existente y activa; introducir el access_token en **Authorize**. No existe registro público ni se creó administrador/catálogo inicial. OpenAPI: http://127.0.0.1:8000/openapi.json; 57 operaciones, 49 rutas, IDs únicos. `API_PREFIX` puede cambiar el prefijo.

| Rutas bajo `/api/v1` | Operaciones y acceso provisional |
| --- | --- |
| `/auth/login`, `/auth/me`, `/auth/password` | Login público; perfil y contraseña propios autenticados |
| `/usuarios`, `/usuarios/{id_usuario}` y `/activar`, `/desactivar` | Listado/consulta/alta/actualización/estado: administrador |
| `/roles`, `/roles/{id_rol}` | Consulta: administrador |
| `/empresas`, `/empresas/por-ruc/{ruc}`, `/empresas/{id_empresa}` y estados | Lectura autenticada; escritura: administrador |
| `/trabajadores`, `/trabajadores/por-documento`, `/trabajadores/{id_trabajador}` y estados | Lectura autenticada; alta/actualización: administrador/evaluador; estado: administrador |
| `/verificaciones-correo/solicitar`, `/reenviar`, `/confirmar` | Administrador/evaluador; SMTP real sigue deshabilitado |
| `/autorizaciones-salto-vertical` y `/trabajador/{id_trabajador}/estado`, `/historial` | Decisión/historial: médico; estado autenticado, reducido para no médicos |
| `/evaluaciones` y `/trabajador/{id_trabajador}/historial`, `/{id_evaluacion}` | Médico/evaluador; evaluador solo propias, sin observaciones |
| `/evaluaciones/imc`, `/evaluaciones/imc/{id_evaluacion}` | Registro/consulta/corrección: médico/evaluador con restricciones del servicio |
| `/evaluaciones/salto-vertical`, `/evaluaciones/salto-vertical/{id_evaluacion}` | Registro/consulta/corrección: médico/evaluador con autorización aplicable |
| `/auditorias`, `/auditorias/{id_auditoria}` | Administrador; detalle siempre null |
| `/notificaciones-correo`, `/notificaciones-correo/{id_notificacion}` | Administrador/médico; solo resumen sin destinatario, tokens ni contenido |
| `/catalogos/tipos-evaluacion`, `/catalogos/clasificaciones-imc` y `/{id}` correspondiente | Consulta autenticada |
| `/dashboard/general` | Administrador/médico; administrador sin filtros individuales ni sexo |
| `/dashboard/imc`, `/salto-vertical`, `/trabajadores/{id_trabajador}/seguimiento` | Solo médico |
| `/reportes/general`, `/imc`, `/salto-vertical` | Descargas JSON; mismos permisos que dashboard; no PDF/Excel |

Filtros y paginación por Query; altas201, consultas/actualizaciones200; éxito success/message/data y errores success/message/code. Reportes sin envoltorio, Content-Disposition y Cache-Control:no-store; CORS expone Content-Disposition. No publicar reservas/SMTP ni reenvío manual de resultados.

Dashboard: HISTORIAL por defecto; clínica admite últimas en período/hasta corte. Rango por defecto90 días, máximo366 con desde; máximo50000 observaciones y367 intervalos; rechazos422 sin truncar. NumPy/Pandas calculan tras materializar y rollback, sin cerrar la sesión ajena. Cohorte por registro/maduración300s; evidencia REGISTRAR_EVALUACION vinculada a evaluación/registrador/fechas. Si falta evidencia, notificaciones=null y se informa solo cohorte demostrada y evaluaciones_sin_evidencia; no se infiere elegibilidad desde flags actuales. Auditorías importadas que imiten ese evento requieren validación de procedencia independiente.

Prueba final específica: `.pytest_cache/nutri-endpoints-focused.xml` (432/432). Modelos, repositories, servicios previos, worker, cálculos, OTP, .env y dependencias conservados. Sin suite global, cobertura nueva, DDL, escrituras principales ni correos reales.

## Modelo de datos: 13 tablas

| Tabla | Responsabilidad |
| --- | --- |
| rol | Roles de acceso |
| usuario | Cuentas del sistema y médicos responsables de decisiones |
| auditoria | Registro atribuible de accesos y cambios |
| empresa | Empresas de los trabajadores |
| trabajador | Datos personales, correo y estado de verificación; historial 1:N |
| verificacion_correo | Código hash, estado, intentos y vencimiento de cada verificación |
| autorizacion_salto_vertical | Historial de decisiones médicas previas a la prueba |
| tipo_evaluacion | Catálogo IMC/SALTO_VERTICAL |
| clasificacion_imc | Rangos de referencia del catálogo |
| evaluacion | Cabecera e historial de evaluaciones |
| evaluacion_imc | Mediciones y resultados de IMC |
| evaluacion_salto_vertical | Mediciones/resultados y autorización médica específica |
| notificacion_correo | Seguimiento de resultados y correcciones por correo |

Una autorización puede respaldar varias pruebas de salto; cada prueba referencia una autorización. Se preservan las ocho definiciones de tablas no modificadas. Las 13 tablas físicas de MySQL 8.0.44 se contrastaron con el ORM y el DDL aprobado mediante inspección de solo lectura, sin diferencias estructurales detectadas.

El esquema se administra manualmente y el ORM utilizará tablas existentes. El DDL oficial se mantiene en la documentación interna autorizada; no se necesita ni se genera un archivo SQL en este repositorio. No usar Alembic, migraciones, creación/eliminación automática de tablas, triggers, vistas, procedimientos ni columnas generadas para cálculos.

## Validaciones implementadas

- Entradas con `extra="forbid"`; IDs enteros estrictos dentro de UNSIGNED. Los opcionales solo admiten `NULL` si el contrato lo permite.
- Textos de negocio: strip exterior, rechazo de vacío y cualquier combinación de espacios, tabulaciones o saltos de línea sin contenido; conservar espacios internos y español. No se agregaron regex nuevas para nombres, teléfonos, CE, pasaporte o usuario.
- Contraseñas `SecretStr`: mínimo 6 caracteres, máximo 72 bytes UTF-8 y contenido distinto de whitespace; sin modificación, truncamiento ni requisitos de composición. Las utilidades bcrypt están implementadas; los esquemas no generan hashes y el login se implementa en auth_service, sin endpoint todavía.
- Edad mínima: **18 años cumplidos**, considerando año/mes/día con la fecha peruana; sin edad máxima nueva ni columna edad. El 29 de febrero cumple años el 1 de marzo en años no bisiestos. El servicio verificará también la edad a la fecha de evaluaciones históricas.
- Correo `EmailStr`, máximo 120, sin restringir proveedores ni realizar consultas DNS/red. El formato no comprueba acceso a la dirección.
- DNI de 8 y RUC de 11 dígitos ASCII; se mantienen los validadores previos de documentos y rangos.

| Medición | Mínimo | Máximo | Decimales |
| --- | ---: | ---: | ---: |
| peso_kg | 20.00 | 300.00 | 2 |
| talla_m | 1.00 | 2.50 | 2 |
| alcance_pie_cm | 100.0 | 350.0 | 1 |
| alcance_salto_cm | 100.0 | 500.0 | 1 |
| altura_salto_cm | 0.1 | 150.0 | 1 |

Se usa Decimal, sin NaN/Infinity, booleanos ni redondeo silencioso; se rechaza escala excesiva incluso si los decimales excedentes son ceros. El salto debe superar el alcance de pie, con diferencia positiva de hasta 150 cm. Un alcance parcial requiere fusión con lo persistido y revalidación completa en el futuro servicio.

Son límites técnicos preliminares de API que deben validarse con el área médica antes del uso real. No se agregan como CHECK nuevos donde no figuran en el DDL. Los contratos/columnas conservan su capacidad con signo. La utilidad de Sayers ahora rechaza una potencia final menor o igual a cero con 422/ERROR_VALIDACION, según la regla aprobada para esta etapa; no cambia modelos ni schemas.

Fórmulas implementadas en `app/utils/calculos.py`: `IMC = peso_kg / talla_m²`; `altura_cm = alcance_salto_cm - alcance_pie_cm`; `potencia_W = 60.7 × altura_cm + 45.3 × peso_kg - 2055`. Decimal con precisión local 28, sin float ni cuantización intermedia; ROUND_HALF_UP al resultado con dos, uno y dos decimales respectivamente. El caller entrega mediciones previamente validadas por los schemas existentes. La clasificación consulta MySQL usando el IMC ya redondeado que se almacenará y mostrará.

### Zona horaria

Oficial: **America/Lima**. Las validaciones actuales usan `ZoneInfo` cuando está disponible. El entorno Windows inspeccionado carece de datos IANA y usa una alternativa local UTC−5 para fechas actuales; no sustituye reglas históricas IANA. No se instaló `tzdata`.

DATETIME representa hora operacional peruana sin zona ni microsegundos. Se rechazan valores de entrada con zona explícita para evitar pérdida silenciosa. El engine configura cada conexión física con `time_zone = '-05:00'` mediante la inicialización de PyMySQL. La zona efectiva se verificó como `-05:00`; no se cambia la configuración global de MySQL. Vencimientos JWT internamente UTC; presentación operacional en Perú.

## Verificación del correo mediante código

Contratos separados para solicitar, confirmar, reenviar, crear internamente, actualizar estado y responder. Código de **seis dígitos ASCII en texto**, permite `012345`, protegido con SecretStr. Hash interno hexadecimal de 64 caracteres, protegido, persistido como CHAR(64) ascii/ascii_bin; no exponer código/hash en respuestas ni auditoría/logs. Generación mediante `secrets.randbelow`, HMAC-SHA256 y comparación con `hmac.compare_digest` implementados; el HMAC vincula trabajador, correo e ID único de solicitud.

Estados persistidos: `PENDIENTE → VERIFICADO / EXPIRADO / CANCELADO / BLOQUEADO`. Los cuatro destinos son terminales para un código; reenviar genera otro registro. Pydantic valida fechas y coherencia; el service comprueba las transiciones, persiste expiración e intentos fallidos y coordina el consumo único con MySQL.

Políticas implementadas y configurables: 10 minutos, 5 intentos por código, 60 segundos entre solicitudes y 5 solicitudes/hora; clave HMAC independiente de JWT. La cuota se persiste por trabajador e incluye estados terminales y correos anteriores; cambiar correo no la reinicia. Solicitar o reenviar cancela los pendientes sustituidos, sin reactivar estados terminales. La dirección debe coincidir con el correo actual del trabajador. Verificar acceso no sustituye su identificación.

Trabajador puede existir sin correo verificado. Las entradas públicas no pueden fijar `correo_verificado`, su fecha ni identificadores internos. trabajador_service.actualizar ya invalida la verificación y cancela las solicitudes pendientes del correo anterior en una transacción; se exigirá confirmación antes de registrar evaluaciones con envío automático y antes de enviar información de salud.

## Autorización médica para salto vertical

Solo se almacenan `AUTORIZADO` y `NO_AUTORIZADO`. Las consultas pueden representar `PENDIENTE` (sin decisión), `AUTORIZADO` (última decisión vigente), `NO_AUTORIZADO` (última decisión desfavorable) y `VENCIDO` (alcanzó vencimiento). El service calcula los estados derivados, sin agregarlos al ENUM MySQL.

Cada decisión crea un registro independiente; no se sobrescribe el historial. Observación obligatoria de 1 a 500 caracteres, no blanca. NO_AUTORIZADO no admite vencimiento; AUTORIZADO puede omitirlo o vencer después de la decisión. El cliente no fija médico, PK ni fecha de decisión. No existe actualización pública de decisiones anteriores.

Implementado: actor médico activo obtenido del contexto autenticado, empresa/trabajador activos para registrar, última decisión por fecha_decision e id_autorizacion hasta el instante consultado y auditoría atómica sin observación. La fecha de decisión procede exclusivamente del servidor; cada decisión crea una fila nueva. El helper operativo exige autorización favorable vigente tanto actualmente como a la fecha evaluada y devuelve la entidad aplicable del mismo trabajador, sin commit independiente. Una fecha antigua no elude restricciones o vencimientos actuales. El service de salto integra este helper con las validaciones restantes y la transacción completa; el historial conserva su autorización vinculada. **Esta autorización no condiciona IMC.**

## Historial y corrección de evaluaciones

Mediciones nuevas crean evaluaciones nuevas y conservan las anteriores. Una corrección corresponde a un error de registro y exige `motivo_correccion` de 1 a 500 caracteres y al menos un campo permitido suministrado. No permite alterar trabajador, tipo, responsable original, autorización histórica ni resultados calculados.

Los services ya comparan cambios efectivos, comprueban propiedad del registro, fusionan parciales, recalculan y crean auditoría/notificación `CORRECCION` en una transacción. Sin cambios reales devuelven EVALUACION_SIN_CAMBIOS sin eventos nuevos. El motivo no es columna de evaluación. El envío de la corrección sigue pendiente, siempre después del commit.

## Notificaciones automáticas

Aprobado enviar automáticamente resultados de IMC y salto tras registro satisfactorio; no requieren aprobación médica individual posterior. La autorización previa del salto es distinta de validación, cálculo e interpretación médica posterior. No hay estados de revisión médica en evaluacion.

Flujo previsto: trabajador → correo verificado → autorización si salto → mediciones → validación → cálculos → evaluación/detalle/auditoría/notificación pendiente → commit → envío → actualización de notificación → historial/dashboard.

Tipos: `RESULTADO` y `CORRECCION`. Estados: `PENDIENTE → ENVIADO / ERROR`; `ERROR → PENDIENTE`. ENVIADO es terminal por registro y requiere fecha_envio; los demás estados la excluyen. Correcciones/nuevos envíos autorizados crean registros propios cuando corresponda; no alterar una notificación enviada para aparentar que no se envió.

Pendientes: tres intentos automáticos **totales incluido el inicial**, intervalo 60 segundos, errores saneados, no reintentar errores permanentes, recuperación tras reinicios, evitar duplicados en lo posible y comprobar destinatario actual verificado. SMTP aceptado significa ENVIADO, sin garantizar entrega o lectura.

Las futuras plantillas de resultados y correcciones incluirán siempre:

> Los resultados de esta evaluación tienen carácter informativo y preventivo, y no constituyen un diagnóstico médico. Si tienes dudas, identificas resultados fuera de los rangos de referencia o presentas alguna molestia, te recomendamos consultar con un profesional médico de NutriSalud para recibir una orientación personalizada.

No hay diagnósticos ni tratamientos automáticos. Las plantillas de resultados/correcciones y su ejecutor siguen pendientes; la función reutilizable de correo y la plantilla OTP están implementadas.

## Configuración del entorno y seguridad

[.env.example](.env.example) conserva aplicación, servidor, MySQL/pool, JWT, CORS, SMTP, notificaciones, paginación, logs y base de pruebas. Agrega zona horaria y parámetros de verificación con secretos vacíos. `MAIL_MAX_RETRIES=3` conserva su nombre y documenta tres intentos totales. STARTTLS y SSL/TLS no deben activarse simultáneamente.

`Settings` lee `.env` en UTF-8 mediante una ruta absoluta relativa a la raíz del backend. Las variables del sistema tienen prioridad; `get_settings()` conserva la configuración con `lru_cache`, sin releerla por solicitud. Se añadieron únicamente las ocho variables V2 faltantes al `.env` local, conservando todas las configuraciones y credenciales existentes. `.env` permanece ignorado por Git. No publicar credenciales, secretos ni datos médicos reales. El login interno y las dependencias de autenticación/RBAC están implementados; routers y permisos restantes propuestos permanecen pendientes.

SecretStr enmascara representaciones y serialización de secretos; no protege un acceso deliberado a get_secret_value(). Los errores textuales ocultan entradas, pero `ValidationError.errors()` puede contenerlas: sanear futuras respuestas y logs. La auditoría valida JSON y rechaza claves sensibles conocidas y marcadores, pero requiere una futura lista de datos permitidos.

Activación/desactivación de usuario, empresa y trabajador se representa con `activo`; verificar permisos y efectos sobre operaciones corresponde al servicio. No equivale a eliminar sus historiales.

## Seguridad implementada

`app/core/security.py` contiene 71 líneas y cuatro funciones públicas, sin FastAPI ni acceso a MySQL:

| Función | Contrato |
| --- | --- |
| `hash_password(password)` | Hash bcrypt; entrada inválida produce ValueError saneado |
| `verify_password(password, hashed_password)` | True si coincide; False para contraseña incompatible, hash desconocido o inválido |
| `create_access_token(id_usuario)` | JWT firmado; ID inválido o configuración insegura produce ValueError saneado |
| `decode_access_token(token)` | Diccionario de claims verificados; None para token inválido; ValueError ante configuración insegura |

Se reutilizan Password e IdInt con TypeAdapter de Pydantic; no se duplican sus políticas. Las contraseñas admiten texto o SecretStr, mínimo seis caracteres, máximo 72 bytes UTF-8, contenido no exclusivamente blanco y conservación exacta de espacios/Unicode. pwdlib PasswordHash usa BcryptHasher con coste predeterminado 12, prefijo 2b y salt aleatorio de la biblioteca. No hay truncamiento, SHA256 de contraseñas, cifrado reversible ni logs de secretos.

JWT utiliza únicamente HS256. Claims: sub como texto decimal canónico de ID positivo INT UNSIGNED (1–4294967295), iat y exp creados con UTC consciente de zona, iss y aud desde Settings. Duración local configurada: 60 minutos. PyJWT serializa fechas a NumericDate y verifica firma, vencimiento, emisor, destinatario y los cinco claims obligatorios. Se rechazan algoritmos de token distintos, firmas incorrectas, datos incompletos/malformados e IDs no válidos. No se incorpora rol, correo, contraseña, hash ni datos médicos. Los tests usan 17 minutos para comprobar que el plazo procede de Settings.

Un auxiliar corto compartido valida HS256, mínimo 32 bytes UTF-8 de clave no blanca y emisor/destinatario no vacíos. El mínimo de longitud no estima la entropía de una clave elegida manualmente: la clave local fue generada mediante secrets.token_urlsafe(32), con 256 bits de entropía, y guardada únicamente en JWT_SECRET_KEY de .env. No se modificó otra variable ni EMAIL_VERIFICATION_SECRET_KEY. .env continúa ignorado. No imprimir claves, contraseñas, hashes o tokens completos.

Estas son utilidades, no login funcional ni protección de rutas. No se consulta si el usuario existe, está activo o tiene un rol; corresponderá al flujo posterior. JWT es stateless, sin refresh ni revocación antes de exp. Los futuros servicios/dependencias traducirán token inválido a HTTP 401; esta capa no lanza HTTPException ni añade endpoints.

## Infraestructura y ejecución local

Desde la raíz `Back`, con el entorno Windows existente y `.env` configurado:

```powershell
.\.venv\Scripts\python.exe -B -c "import uvicorn; from app.core.config import get_settings; s = get_settings(); uvicorn.run('app.main:app', host=s.APP_HOST, port=s.APP_PORT)"
```

Este comando utiliza `APP_HOST` y `APP_PORT` de Settings. Para los valores locales actuales, es equivalente a:

```powershell
.\.venv\Scripts\python.exe -B -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

| URL local actual | Resultado |
| --- | --- |
| http://127.0.0.1:8000/ | HTTP 200: nombre, versión, entorno y estado de la API |
| http://127.0.0.1:8000/api/v1/health | HTTP 200 con MySQL disponible; HTTP 503 si falla |
| http://127.0.0.1:8000/docs | Swagger |
| http://127.0.0.1:8000/redoc | ReDoc |
| http://127.0.0.1:8000/openapi.json | Especificación OpenAPI |

`API_PREFIX` determina las rutas de negocio y health. El endpoint raíz y el inicio de la aplicación funcionan aunque MySQL esté apagado. Health es síncrono y FastAPI lo ejecuta en su pool de hilos; no bloquea directamente el event loop. No expone excepciones, usuario MySQL, contraseñas ni URL de conexión. Raíz, health y errores JSON adoptan el estándar success/message/data o success/message/code descrito abajo. Los errores 422 mantienen un mensaje general, sin entradas, claves, contextos ni mensajes del cliente. Angular deberá leer data para respuestas satisfactorias y message/code para errores; ya no se utiliza detail ni se obtiene una lista de campos. FastAPI mantiene desactivadas las trazas HTTP incluso si DEBUG está activo.

CORS usa los orígenes configurados: actualmente solo `http://localhost:4200`, con credenciales. `CORS_ORIGINS` se lee exclusivamente como lista JSON mediante Pydantic Settings; desde Python se proporciona una lista. No se interpretan cadenas separadas por comas ni se validan manualmente las URLs de esta configuración interna. Se rechazan comodines con credenciales y CORSMiddleware aplica su comparación de orígenes. El usuario debe configurar orígenes exactos autorizados; no se agregan orígenes automáticamente. Se habilitan GET, POST, PUT, PATCH, DELETE y OPTIONS y headers Authorization, Content-Type y Accept. CORS controla acceso desde navegadores; la autenticación sigue pendiente.

Settings valida textos obligatorios, entorno, puertos, pool, prefijo API, paginación, logs, zonas oficiales y límites temporales/verificación de seis dígitos. Los tipos/restricciones nativos sustituyen validadores manuales. API_PREFIX conserva su valor, requiere barra inicial y excluye espacios/query/fragmentos mediante Field; no se normalizan espacios ni se rechazan dobles barras internas. La ruta health elimina únicamente las barras finales del prefijo al construirse. SMTP exige servidor/remitente al habilitarse y credenciales si MAIL_USE_CREDENTIALS=True; STARTTLS y SSL/TLS son excluyentes. `MAIL_ENABLED=False` permite credenciales SMTP vacías y no se envía correo. La clave JWT local se generó una sola vez con secrets al encontrarla vacía; no se regenera al iniciar. Las operaciones JWT exigen HS256 y una clave no blanca de al menos 32 bytes UTF-8. La clave OTP existente es válida e independiente de JWT y se conserva exclusivamente en .env, sin regeneración al iniciar; las operaciones OTP rechazan una clave vacía, corta o igual a JWT. Las credenciales TEST_DB_* son obligatorias para integración y permanecen configuradas localmente, sin fallback a credenciales principales.

`URL.create` construye la URL mysql+pymysql sin concatenar credenciales, admitiendo caracteres especiales. Contraseñas y claves se representan con SecretStr y se excluyen de repr. No imprimir objetos de configuración ni URL completas.

El engine usa pool_size, max_overflow, pool_timeout y pool_recycle configurados; pool_pre_ping=True, echo=False y hide_parameters=True. Los tiempos de conexión, lectura y escritura de PyMySQL son de 5 segundos cada uno; no constituyen un plazo total estricto para health. El engine se inicializa al primer uso. SessionLocal es directamente una fábrica sessionmaker sin engine; get_db() crea la sesión con SessionLocal(bind=get_engine()), sin conexión durante imports de modelos. Lifespan registra inicio/cierre sin datos privados y libera el engine existente al terminar; no crea tablas ni inicia correo.

`SessionLocal` es la fábrica nativa compartida, con autoflush=False y expire_on_commit=True. Para una sesión manual es necesario pasar `bind=get_engine()`; la dependencia `get_db()` ya lo hace. Se eliminó el wrapper anterior que vinculaba automáticamente el engine al llamar sin argumentos. La expiración evita mantener atributos posiblemente obsoletos tras commit; cargar/serializar datos necesarios antes de cerrar. `get_db()` revierte ante excepciones y cierra siempre. **No hace commit automático**: los servicios futuros controlarán evaluación, detalle, auditoría y notificación dentro de una misma transacción.

## Conexión y compatibilidad verificadas

Verificación local del 29/11/2026: MySQL **8.0.44**, base **nutrisalud_db**, zona de sesión **-05:00**, conexión y base con charset **utf8mb4**. Las 13 tablas utilizan InnoDB. Se compararon columnas, tipos/UNSIGNED/ENUM/longitudes/decimales, nulabilidad, defaults/ON UPDATE, autoincrementos, PK, FK/ON DELETE, UNIQUE, CHECK e índices. Los 14 CHECK están habilitados. No se consultaron registros de salud ni se modificaron datos o estructura.

No se detectaron diferencias estructurales. Se distinguieron equivalencias de representación: INT/INTEGER, anchos de presentación, CURRENT_TIMESTAMP(), PK denominada PRIMARY, REGEXP/regexp_like y collations heredadas donde el ORM/DDL no fijan una específica. Las tablas usan utf8mb4_unicode_ci; la conexión usa utf8mb4_0900_ai_ci. El hash de verificación conserva explícitamente ascii/ascii_bin. Existen cinco índices adicionales de soporte FK, sin considerarlos errores. La comprobación acredita metadatos, no el comportamiento de las futuras operaciones de negocio.

Inicio real de Uvicorn y las cinco URLs anteriores verificados correctamente; health devolvió HTTP 200 y base conectada. El servidor temporal se detuvo mediante cierre normal con lifespan. No se detuvieron procesos ajenos.

## Pruebas y continuación

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/ -q
.\.venv\Scripts\python.exe -m pytest tests/integration/ -q
.\.venv\Scripts\python.exe -m pytest tests/ -q --cov=app --cov-branch --cov-report=term-missing --cov-report=html --cov-report=json:.pytest_cache/nutri-evaluaciones-coverage.json
```

Resultado histórico de la etapa de services de evaluaciones (03/12/2026): **2039 unitarias + 307 de integración = 2346 satisfactorias; 0 fallidas, errores, omitidas o xfail finales**. Las 2188 identidades anteriores se conservaron; se añadieron 101 unitarias y 57 de integración. Duraciones: 16.81 s unitarias, 32.61 s integración y 51.95 s conjuntas con cobertura.

Cobertura histórica de esa etapa de `app`: **2560/2562 líneas (99.92 %) y 517/518 ramas (99.81 %)**; combinada 99.90 %. Los tres services nuevos: **274/274 líneas y 54/54 ramas, 100 %**. Sus tres repositories: **98/98 líneas y 28/28 ramas, 100 %**. Persisten las dos líneas/una rama históricas de `_common.py`/`auditoria.py` y 54 exclusiones predeterminadas. Sin nuevos skips, xfails o exclusiones. HTML: `htmlcov/index.html`; JSON: `.pytest_cache/nutri-evaluaciones-coverage.json`; XML: `nutri-evaluaciones-unit.xml`, `nutri-evaluaciones-integration.xml` y `nutri-evaluaciones-all.xml` en `.pytest_cache/`. Los módulos vacíos no representan funcionalidades implementadas.

El marcador tests/unit/schemas/__init__.py continúa distinguiendo los módulos homónimos de schemas y utils. No hacen falta nuevas opciones de importación ni cambios de configuración de Pytest.

La suite emite una advertencia de deprecación de Starlette por el TestClient con HTTPX instalado. No es un fallo; no se instalaron dependencias ni se ocultó la advertencia. Se conservan requirements.txt y el entorno virtual.

Estado HTTP al 04/12/2026: 432/432 pruebas específicas aprobadas (19 nuevas y 413 previas), 1 advertencia Starlette/HTTPX, 11.93 s. No se ejecutó la suite global ni integración ni se recalculó cobertura. La cobertura de repository posterior (99.42 % líneas/98.64 % ramas globales) es histórica y no mide los endpoints nuevos. Pendientes: datos iniciales autorizados, SMTP real, carga productiva y reportes PDF/Excel.


## Respuestas JSON y excepciones

Archivos: AppError (6 líneas), respuestas.py (6 líneas) y main.py (113 líneas). Una excepción de negocio reutilizable, dos helpers puros y cuatro manejadores; sin clases por error, middleware de envoltura ni serialización propia.

Respuesta satisfactoria JSON:

```json
{"success": true, "message": "Operación realizada correctamente", "data": null}
```

Respuesta de error JSON:

```json
{"success": false, "message": "El recurso solicitado no fue encontrado", "code": "RECURSO_NO_ENCONTRADO"}
```

success es booleano, message es español y code es un identificador estable en mayúsculas con guiones bajos. data siempre está en éxitos JSON (objeto, lista, paginación, resultado o null); code siempre está en errores JSON. No duplicar HTTP en el cuerpo ni usar 200 para errores. Los routers definirán los estados satisfactorios y usarán contratos Pydantic públicos para data, nunca ORM sin proyectar ni secretos. HTTP 204 utiliza Response sin cuerpo. Swagger, ReDoc, OpenAPI, archivos y respuestas no JSON se conservan nativos; no hay envoltura automática.

Cambio intencional de contratos:

| Ruta/estado | Antes | Ahora |
|---|---|---|
| GET /, 200 | nombre/version/entorno/estado en la raíz | success/message y esos campos dentro de data |
| GET /api/v1/health, 200 | estado/api/base_de_datos en la raíz | success/message y esos campos dentro de data |
| Health, 503 | estado degradado/api/base desconectada | success=false, message y code=BD_NO_DISPONIBLE |
| Validación, 422 | detail con mensaje general | success=false, message español y code=ERROR_VALIDACION |

Root funciona sin MySQL; health sigue síncrono. Health 200 dice El sistema se encuentra disponible; health 503 dice La base de datos no se encuentra disponible. Validación 422 dice Los datos de la solicitud no son válidos. Angular deberá actualizar la lectura de estas respuestas; no se modificó frontend ni se implementó negocio.

Manejadores: AppError conserva estado/mensaje/código definidos por el backend; RequestValidationError ignora todo el contenido sensible; HTTPException de Starlette cubre también FastAPI y no devuelve detail; Exception produce 500/ERROR_INTERNO. debug=False. Los fallos inesperados se registran solo con nombre del tipo, sin mensaje ni traza. Un filtro nativo de logging omite el segundo registro con exc_info que Uvicorn haría después de que Starlette relance el error. Esto reduce el diagnóstico disponible a cambio de no registrar datos sensibles. No se registran ruta/query/cuerpo ni parámetros SQL desde estos manejadores.

Ejemplos observados por HTTP en esta verificación:

```json
{
  "success": true,
  "message": "NutriSalud API disponible",
  "data": {
    "nombre": "NutriSalud API",
    "version": "0.1.0",
    "entorno": "development",
    "estado": "activo"
  }
}
```

```json
{
  "success": false,
  "message": "El recurso solicitado no fue encontrado",
  "code": "RECURSO_NO_ENCONTRADO"
}
```

La comprobación utilizó el puerto temporal 20630 porque el configurado estaba ocupado. Raíz, health/MySQL, Swagger, ReDoc y OpenAPI devolvieron 200; la ruta inexistente 404 y POST / 405 con Allow: GET. CORS aceptó Angular y el servidor propio cerró correctamente. No se cambió .env ni se detuvieron procesos ajenos.

Límites: AppError y headers son datos controlados por el backend, no un mecanismo de saneamiento de mensajes arbitrarios. El helper satisfactorio no filtra datos: el router debe utilizar contratos públicos. Los fallos posteriores al envío de headers/cuerpo no pueden sustituir una respuesta ya iniciada. Los preflights CORS y respuestas ajenas al JSON de negocio mantienen el comportamiento nativo. El único CORSMiddleware nativo rodea FastAPI para conservar CORS incluso en errores 500; no transforma cuerpos. La entrada ASGI sigue siendo app.main:app y la instancia FastAPI interna se llama api; los futuros decoradores y registros usarán api. Se conserva el ciclo de vida sin otra capa personalizada.

### Mensajes genéricos de HTTPException

| HTTP | Código | Mensaje |
|---|---|---|
| 400 | SOLICITUD_INVALIDA | La solicitud no es válida |
| 401 | NO_AUTENTICADO | Se requiere autenticación |
| 403 | ACCESO_DENEGADO | No tiene permisos para realizar esta operación |
| 404 | RECURSO_NO_ENCONTRADO | El recurso solicitado no fue encontrado |
| 405 | METODO_NO_PERMITIDO | El método HTTP no está permitido |
| 409 | CONFLICTO | La operación genera un conflicto |
| 422 | ERROR_VALIDACION | Los datos de la solicitud no son válidos |
| 429 | LIMITE_SOLICITUDES | Demasiadas solicitudes. Inténtelo más tarde |
| 500 | ERROR_INTERNO | Ocurrió un error interno. Inténtelo más tarde |
| 503 | SERVICIO_NO_DISPONIBLE | El servicio no se encuentra disponible temporalmente |

Otros códigos conservan su HTTP original y usan ERROR_HTTP / La solicitud no pudo procesarse. No se devuelve exc.detail. Se preservan los headers proporcionados, incluidos WWW-Authenticate, Allow y Retry-After. Los estados 1xx, 204, 205 y 304 no llevan cuerpo, conforme a la comprobación nativa de FastAPI.

### Códigos HTTP oficiales

| HTTP | Uso |
|---|---|
| 200 | Consultas, autenticación, actualizaciones y correcciones |
| 201 | Creación de nuevos registros |
| 202 | Solicitudes aceptadas para procesamiento posterior |
| 204 | Operación satisfactoria sin contenido |
| 400 | Solicitudes que incumplen reglas de negocio |
| 401 | Autenticación ausente o inválida |
| 403 | Permisos insuficientes |
| 404 | Recurso inexistente |
| 405 | Método HTTP no permitido |
| 409 | Duplicidad o conflicto con el estado actual |
| 422 | Validaciones de datos |
| 429 | Límites de solicitudes o intentos |
| 500 | Error interno inesperado |
| 503 | Servicio indispensable temporalmente no disponible |

Las listas vacías devuelven HTTP 200, no 404. HTTP 202 exige que exista realmente un mecanismo que haya aceptado el procesamiento posterior; no se implementa uno en esta etapa. HTTP 204 no contiene cuerpo.

### Catálogo oficial de mensajes de negocio — uso futuro

Estos mensajes documentan decisiones aprobadas; no representan services, reglas ni endpoints implementados. Se escribirán directamente al implementar cada flujo, sin cientos de constantes o clases. Un mismo identificador puede tener mensaje o HTTP contextual conforme a estas tablas; no es un catálogo global de traducción automática.

#### Autenticación

| HTTP | Código | Mensaje |
|---|---|---|
| 401 | CREDENCIALES_INVALIDAS | Usuario o contraseña incorrectos |
| 401 | NO_AUTENTICADO | Se requiere autenticación |
| 401 | TOKEN_INVALIDO | La sesión no es válida o ha expirado |
| 403 | ACCESO_DENEGADO | No tiene permisos para realizar esta operación |
| 400 | PASSWORD_ACTUAL_INCORRECTA | La contraseña actual es incorrecta |
| 400 | PASSWORD_IGUAL | La nueva contraseña debe ser diferente de la actual |

Satisfactorios:

- 200: Inicio de sesión satisfactorio.
- 200: Contraseña actualizada correctamente.

Usar el mismo mensaje CREDENCIALES_INVALIDAS para usuario inexistente, desactivado o contraseña incorrecta. decode_access_token conserva None para tokens inválidos o expirados; no se modifica security.py para distinguirlos.

#### Usuarios

| HTTP | Código | Mensaje |
|---|---|---|
| 404 | USUARIO_NO_ENCONTRADO | El usuario no fue encontrado |
| 404 | ROL_NO_ENCONTRADO | El rol seleccionado no existe |
| 409 | USUARIO_DUPLICADO | El nombre de usuario ya está registrado |
| 409 | CORREO_DUPLICADO | El correo electrónico ya está registrado |
| 409 | USUARIO_INACTIVO | El usuario se encuentra desactivado |
| 409 | USUARIO_YA_ACTIVO | El usuario ya se encuentra activo |

Satisfactorios:

- 200: Usuarios obtenidos correctamente.
- 200: Usuario encontrado correctamente.
- 200: Usuario actualizado correctamente.
- 200: Usuario desactivado correctamente.
- 200: Usuario activado correctamente.
- 201: Usuario registrado correctamente.

#### Empresas

| HTTP | Código | Mensaje |
|---|---|---|
| 404 | EMPRESA_NO_ENCONTRADA | La empresa no fue encontrada |
| 409 | RUC_DUPLICADO | El RUC ya está registrado |
| 409 | EMPRESA_INACTIVA | La empresa se encuentra desactivada |
| 409 | EMPRESA_YA_ACTIVA | La empresa ya se encuentra activa |

Satisfactorios:

- 200: Empresas obtenidas correctamente.
- 200: Empresa encontrada correctamente.
- 200: Empresa actualizada correctamente.
- 200: Empresa desactivada correctamente.
- 200: Empresa activada correctamente.
- 201: Empresa registrada correctamente.

#### Trabajadores

| HTTP | Código | Mensaje |
|---|---|---|
| 404 | TRABAJADOR_NO_ENCONTRADO | El trabajador no fue encontrado |
| 404 | EMPRESA_NO_ENCONTRADA | La empresa seleccionada no existe |
| 409 | EMPRESA_INACTIVA | La empresa seleccionada se encuentra desactivada |
| 409 | DOCUMENTO_DUPLICADO | El documento de identidad ya está registrado |
| 409 | TRABAJADOR_INACTIVO | El trabajador se encuentra desactivado |
| 409 | TRABAJADOR_YA_ACTIVO | El trabajador ya se encuentra activo |

Satisfactorios:

- 200: Trabajadores obtenidos correctamente.
- 200: Trabajador encontrado correctamente.
- 200: Trabajador actualizado correctamente.
- 200: Trabajador desactivado correctamente.
- 200: Trabajador activado correctamente.
- 201: Trabajador registrado correctamente.

Edad mínima, formatos de documento, longitudes y demás restricciones Pydantic continúan con HTTP 422.

#### Verificación de correo

| HTTP | Código | Mensaje |
|---|---|---|
| 400 | CODIGO_INCORRECTO | El código de verificación es incorrecto |
| 400 | CODIGO_EXPIRADO | El código de verificación ha expirado |
| 404 | VERIFICACION_NO_ENCONTRADA | No existe una solicitud de verificación |
| 409 | CORREO_YA_VERIFICADO | El correo electrónico ya está verificado |
| 409 | CODIGO_UTILIZADO | El código de verificación ya fue utilizado |
| 409 | CODIGO_CANCELADO | El código de verificación fue cancelado |
| 409 | CORREO_MODIFICADO | El correo electrónico del trabajador ha cambiado |
| 429 | LIMITE_INTENTOS | Ha alcanzado el límite de intentos permitidos |
| 429 | REENVIO_PREMATURO | Debe esperar antes de solicitar otro código |
| 429 | LIMITE_SOLICITUDES | Ha alcanzado el límite de solicitudes por hora |
| 503 | CORREO_NO_DISPONIBLE | El servicio de correo no está disponible temporalmente |

Satisfactorios:

- 202: La solicitud de envío del código fue aceptada.
- 202: La solicitud de reenvío del código fue aceptada.
- 200: Correo electrónico verificado correctamente.

Usar estos mensajes solo en flujos autorizados, sin revelar información de trabajadores a terceros.

#### Autorización médica

| HTTP | Código | Mensaje |
|---|---|---|
| 403 | PERMISO_MEDICO_REQUERIDO | Solo el personal médico autorizado puede realizar esta operación |
| 404 | AUTORIZACION_NO_ENCONTRADA | La autorización médica no fue encontrada |
| 404 | TRABAJADOR_NO_ENCONTRADO | El trabajador no fue encontrado |
| 409 | AUTORIZACION_PENDIENTE | El trabajador no cuenta con autorización médica |
| 409 | SALTO_NO_AUTORIZADO | El trabajador no está autorizado para realizar el salto vertical |
| 409 | AUTORIZACION_VENCIDA | La autorización médica ha vencido |

Satisfactorios:

- 200: Estado de autorización obtenido correctamente.
- 200: Historial de autorizaciones obtenido correctamente.
- 201: Autorización médica registrada correctamente.
- 201: Restricción médica registrada correctamente.

#### Evaluaciones

| HTTP | Código | Mensaje |
|---|---|---|
| 400 | CORREO_NO_VERIFICADO | El trabajador debe verificar su correo electrónico |
| 400 | EVALUACION_SIN_CAMBIOS | No se detectaron cambios en la evaluación |
| 404 | EVALUACION_NO_ENCONTRADA | La evaluación no fue encontrada |
| 404 | TRABAJADOR_NO_ENCONTRADO | El trabajador no fue encontrado |
| 409 | TRABAJADOR_INACTIVO | El trabajador se encuentra desactivado |
| 409 | EMPRESA_INACTIVA | La empresa del trabajador se encuentra desactivada |
| 409 | CLASIFICACION_NO_DISPONIBLE | No existe una clasificación IMC aplicable al resultado |
| 409 | AUTORIZACION_NO_VIGENTE | No existe una autorización médica vigente para realizar el salto |

Satisfactorios:

- 200: Evaluaciones obtenidas correctamente.
- 200: Evaluación encontrada correctamente.
- 200: Historial de evaluaciones obtenido correctamente.
- 200: Evaluación corregida correctamente.
- 201: Evaluación IMC registrada correctamente.
- 201: Evaluación de salto vertical registrada correctamente.

Una medición nueva crea un registro y devuelve 201; una corrección modifica la evaluación existente y devuelve 200.

#### Notificaciones

| HTTP | Código | Mensaje |
|---|---|---|
| 404 | NOTIFICACION_NO_ENCONTRADA | La notificación no fue encontrada |
| 409 | NOTIFICACION_YA_ENVIADA | La notificación ya fue enviada |
| 409 | CORREO_NO_VERIFICADO | El correo destinatario ya no se encuentra verificado |
| 429 | LIMITE_REENVIOS | Se ha alcanzado el límite de solicitudes de reenvío |
| 503 | CORREO_NO_DISPONIBLE | El servicio de correo no está disponible temporalmente |

Satisfactorios:

- 200: Notificaciones obtenidas correctamente.
- 200: Estado de notificación obtenido correctamente.
- 202: El envío del correo ha sido programado.
- 202: La solicitud de reenvío fue aceptada.

Si se registra una evaluación y luego falla el envío, no devolver un error de registro. Conservar la evaluación y reflejar el estado real de la notificación.

#### Dashboard, reportes y auditoría

| HTTP | Código | Mensaje |
|---|---|---|
| 400 | RANGO_FECHAS_INVALIDO | El rango de fechas seleccionado no es válido |
| 403 | ACCESO_DENEGADO | No tiene permisos para consultar esta información |
| 404 | RECURSO_NO_ENCONTRADO | El recurso solicitado no fue encontrado |

Satisfactorios:

- 200: Estadísticas obtenidas correctamente.
- 200: Reporte generado correctamente.
- 200: Historial de auditoría obtenido correctamente.

### Responsabilidades futuras por capa

| Capa | Responsabilidad |
|---|---|
| Repository | Persistencia SQLAlchemy ORM; sin respuestas HTTP ni commit automático; no convertir indiscriminadamente errores MySQL en conflictos |
| Service | Reglas de negocio y transacciones; puede lanzar AppError; trata errores conocidos de integridad; no devuelve JSONResponse |
| Router | Recibe HTTP, utiliza contratos Pydantic y servicios; define estados satisfactorios y llama a respuesta_exitosa |
| Manejadores globales | Transforman excepciones en JSON uniforme y protegen datos sensibles |

Solo las violaciones de unicidad de restricciones identificadas se traducirán a 409. No se implementa esa traducción todavía. AppError, sus mensajes/códigos y headers deben construirse con valores controlados por el backend, no con entradas arbitrarias del cliente. Los datos satisfactorios usarán contratos Pydantic públicos antes de envolverlos; no enviar ORM directamente ni secretos. Este catálogo es documentación, no lógica de negocio implementada.


## Repositories implementados

Se implementaron los 13 archivos existentes de entidades en app/repositories/, con **487 líneas físicas, 57 funciones públicas y 7 auxiliares privados de filtros**. repositories/__init__.py permanece como marcador; dashboard_repository.py ya implementa 11 funciones de lectura (cierre posterior del 03/12/2026). La implementación original incorporó 13 módulos de pruebas y una fixture sencilla de sesión dentro de tests/unit/repositories/. Este cierre adapta únicamente los dos módulos de pruebas autorizados, conservando sus casos y añadiendo dos regresiones; modelos, esquemas, infraestructura, seguridad y credenciales permanecen intactos.

Las funciones reciben Session y devuelven entidades ORM/None, listas o cantidades; no respuestas HTTP. registrar usa add y flush. actualizar persiste entidades vinculadas a la misma sesión: usuario/empresa/trabajador llegan modificados por el service; cabecera, detalles, verificación y notificación aceptan atributos explícitos. No hay commit, rollback, cierre de sesión, SQL manual ni captura/traducción indiscriminada de errores. Los services controlarán transacciones y validaciones; con autoflush=False deberán hacer flush antes de consultas que necesiten cambios pendientes. flush afecta a todos los cambios pendientes de la sesión. No se hace refresh innecesario ni se adjuntan objetos detached automáticamente.

Los listados grandes reciben offset=0/limit=10; el service validará y pasará el tamaño configurado. Listado y conteo comparten filtros; catálogos pequeños se listan completos. Orden determinista con ID como desempate. Búsquedas parciales parametrizadas con contains(autoescape=True), tratando comodines como texto literal; collation depende de MySQL. Fechas de auditoría/evaluaciones y conteos de verificaciones usan [desde, hasta), inicio inclusivo y fin exclusivo; los límites se proporcionan desde el service. La última decisión médica hasta una fecha usa <=, inclusivo.

| Repository | Funciones públicas | Filtros/operaciones | Pruebas | Cobertura líneas/ramas |
|---|---:|---|---:|---|
| auditoria | 4 | Registro/ID; historial por usuario, acción, entidad, identificador y fechas; conteo | 8 | 100 % / 100 % |
| autorizacion_salto_vertical | 4 | Registro/ID, última con hasta opcional e historial; incluye decisiones negativas | 13 | 100 % / 100 % |
| clasificacion_imc | 3 | ID, listado y resolución por IMC redondeado con detección de solapamiento | 10 | 100 % / sin ramas |
| empresa | 6 | ID/RUC, búsqueda razón social/RUC y activo; listado, conteo y persistencia | 19 | 100 % / 100 % |
| evaluacion_imc | 3 | Detalle por evaluación, registro y corrección con clasificación ORM ya resuelta | 9 | 100 % / sin ramas |
| evaluacion | 5 | Registro/ID, trabajador/tipo/empresa/fechas, historial/conteo y correcciones de cabecera | 10 | 100 % / 100 % |
| evaluacion_salto_vertical | 3 | Detalle por evaluación, registro y corrección; conserva autorización histórica | 8 | 100 % / sin ramas |
| notificacion_correo | 5 | ID/registro; evaluación/estado/tipo, pendientes, conteo y actualización | 14 | 100 % / 100 % |
| rol | 3 | ID/nombre y listado del catálogo | 7 | 100 % / sin ramas |
| tipo_evaluacion | 3 | ID/código y catálogo IMC/SALTO_VERTICAL | 7 | 100 % / sin ramas |
| trabajador | 6 | Documento compuesto; nombres/apellidos/documento, empresa, activo y correo_verificado; persistencia | 17 | 100 % / 100 % |
| usuario | 7 | ID, nombre_usuario de login, correo; listado sin hash, conteo, registro y actualización | 16 | 100 % / 100 % |
| verificacion_correo | 6 | Registro/ID, última, pendientes y conteo temporal por trabajador/correo; actualización | 17 | 100 % / 100 % |

No se duplican consultas con wrappers: buscar_por_nombre_usuario es el identificador aprobado de login; listar(id_trabajador=...) obtiene historial de evaluaciones; listar(id_evaluacion=...) consulta notificaciones de una evaluación y listar(estado=PENDIENTE) obtiene pendientes. Solo los detalles cargan las relaciones escalares necesarias para sus respuestas mediante joinedload; no se cargan todos los historiales.

El bloqueo opcional buscar_por_id(..., bloquear=True) de verificación usa FOR UPDATE/populate_existing para preparar el control de intentos/consumo dentro de una futura transacción. No resuelve creación/reenvío concurrente ni reemplaza las reglas del service; debe usarse antes de modificar o después de flush. No hay generación/comparación de códigos ni envío. El service construirá entidades ORM con hashes internos ya extraídos de SecretStr; el repository no recibe DTOs. El correo del trabajador no se considera único ni se invalida automáticamente.

Pendientes no implementados: límites inclusivos/exclusivos de clasificación IMC, coordinación del ejecutor persistente de notificaciones e indicadores del dashboard. Las decisiones médicas y auditorías no tienen actualización/eliminación. No se implementó negocio ni endpoints nuevos.

Verificación real de esta etapa: FastAPI inició temporalmente en 127.0.0.1:52184 porque 8000 estaba ocupado; raíz, health/MySQL, Swagger, ReDoc y OpenAPI respondieron 200, CORS autorizó Angular y el servidor propio cerró correctamente. Solo health realizó la lectura mínima existente; MySQL no se modificó.

Los mocks y la compilación de consultas **no prueban persistencia real, restricciones MySQL, defaults, bloqueos ni atomicidad**. Esas pruebas requieren una base separada y autorización posterior. No se utilizó SQLite, no se creó nutrisalud_test_db y no se ejecutaron escrituras/DDL. Reportes: htmlcov/index.html, .pytest_cache/nutri-repositories-coverage.json y .pytest_cache/nutri-repositories-tests.xml.


## Cierre de auditoría de repositories

Se cerró la auditoría después de aplicar únicamente dos correcciones:

- evaluacion_imc_repository.actualizar recibe **clasificacion: ClasificacionIMC**, sustituyendo el argumento id_clasificacion: int. El futuro service entregará la entidad existente ya resuelta y vinculada a la misma Session. El repository asigna FK y relación antes del único flush, conservando la coherencia del DTO incluso con la clasificación anterior cargada; no consulta el catálogo otra vez ni implementa sus reglas pendientes.
- usuario_repository.listar usa **defer(Usuario.password_hash)**. Conserva las columnas de UsuarioResponse, filtros, orden y paginación. Las búsquedas por ID, username y correo quedan intactas para autenticación/cambio de contraseña. El diferimiento es local al SELECT: no elimina hashes ya cargados del identity map y permite carga diferida posterior cuando una operación interna legítima lo necesite. Los contratos públicos continúan excluyendo el hash.

No cambian índices, contains/autoescape, OFFSET/LIMIT, aislamiento, expire_on_commit, pool, estrategia general de flush ni cargas de relaciones existentes. Modelos, 58 contratos e infraestructura permanecen intactos. Los módulos IMC y usuario tienen respectivamente 30 y 47 líneas físicas; se mantienen las mismas 57 funciones públicas y 7 auxiliares del conjunto. Los tests de repositories ahora son 150, incluidos en las 1400 pruebas totales.

La regresión IMC utiliza objetos ORM instrumentados y flush simulado; el listado se comprueba con SQL compilado para MySQL y datos ficticios. No hubo conexión ni escrituras MySQL en esta tarea. Estas comprobaciones no sustituyen integración sobre una base separada para persistencia, defaults, concurrencia, bloqueos y atomicidad. Tampoco justifican aún índices nuevos, caché, FULLTEXT o cursor.

Los futuros services deberán utilizar entidades de la misma sesión, controlar commit/rollback y agrupar negocio/auditoría/notificación en una transacción corta; garantizar valores generados y DTO completos con sesión válida, devolviendo éxito de escritura solo después de commit. Evitar consultas en bucles, N+1, explosiones cartesianas y refresh innecesarios. SMTP y análisis pesado van fuera de la transacción de escritura; bloqueos/actualizaciones atómicas y procesamiento seguro de notificaciones se definirán según el flujo. Mantener SQLAlchemy/MySQL para filtros/agregaciones, Decimal individual y Pandas/NumPy solo donde aporten valor justificado. No se implementa ninguna de esas etapas ahora.


## DTO complementarios, filtros y paginación

Se añaden diez contratos, sin duplicar ni modificar los 58 contratos de dominio. Se importan desde sus módulos; app/schemas/__init__.py conserva sus exportaciones anteriores.

| Contrato | Campos |
| --- | --- |
| PaginacionParams | page, size |
| RespuestaPaginada[T] | items: list[T], page, size, total, total_pages |
| UsuarioFiltros | id_rol, activo |
| EmpresaFiltros | busqueda, activo |
| TrabajadorFiltros | busqueda, id_empresa, activo, correo_verificado |
| EvaluacionFiltros | id_trabajador, id_tipo_evaluacion, id_empresa, desde, hasta |
| AuditoriaFiltros | id_usuario, accion, entidad, id_entidad, desde, hasta |
| NotificacionFiltros | id_evaluacion, estado, tipo |
| RespuestaExitosa[T] | success: Literal[True], message: str, data: T |
| RespuestaError | success: Literal[False], message: str, code: str |

Los filtros son opcionales (None), coinciden con listar/contar y rechazan parámetros desconocidos. Aceptan enteros y booleanos HTTP, conservando False. IDs positivos según TINYINT/INT/BIGINT UNSIGNED, sin booleanos ni fracciones como IDs. Búsqueda parcial de hasta 150 caracteres, sin exigir DNI/RUC completo; se recortan espacios exteriores conforme a la política textual existente y se conservan %, _ y / para el autoescape del repository. Acción/entidad conservan límites de 30/50 caracteres. Estado/tipo usan los enums actuales.

Fechas según Fecha existente: DATETIME peruano sin tzinfo, años 1000–9999 y sin microsegundos. El intervalo es [desde, hasta): desde > hasta se rechaza; límites iguales representan un intervalo vacío, como en el repository. Un límite puede omitirse. No se convierten silenciosamente fechas con zona.

page comienza en 1; size se obtiene de DEFAULT_PAGE_SIZE y se limita por MAX_PAGE_SIZE de Settings (valores predeterminados actuales 10/100), sin copiarlos en el DTO. Los límites se aplican en ejecución; MAX_PAGE_SIZE no se congela como maximum en JSON Schema. Se aceptan enteros textuales HTTP y se rechazan booleanos, cero, negativos y fracciones. La utilidad calcula offset=(page-1)*size y total_pages=(total+size-1)//size; construir_paginacion(items, total, params) conserva la página solicitada incluso si está fuera de rango. No consulta ni recorta listas: el service entregará los items ya paginados por el repository y el conteo con idénticos filtros.

```json
{"success":true,"message":"Empresas obtenidas correctamente","data":{"items":[],"page":1,"size":10,"total":0,"total_pages":0}}
```

```json
{"success":false,"message":"La empresa no fue encontrada","code":"EMPRESA_NO_ENCONTRADA"}
```

Los sobres son compatibles con respuesta_exitosa/respuesta_error y se parametrizarán con DTO públicos mediante response_model en futuros routers. No modifican los endpoints existentes ni HTTP 204 sin cuerpo. No contienen consultas, sesiones o serializadores propios. El service materializará los DTO públicos completos con sesión válida; la utilidad recibe esos DTO, no entidades ORM crudas. Así la serialización posterior no necesita lazy loading ni accede al hash diferido de usuario. Los schemas no sustituyen la planificación de cargas que deberán probar los futuros services; no se afirma haber verificado N+1 contra MySQL con estos tests.

Se conservan las correcciones IMC/usuario, los repositories, índices, pool, REPEATABLE-READ y expire_on_commit=True. No se instalaron dependencias ni se modificó MySQL. SQLAlchemy/MySQL resuelven filtros, paginación, conteos y agregaciones simples; Decimal conserva precisión individual. NumPy y Pandas se reservan para cálculo masivo/estadística y análisis tabular complejos cuando se justifiquen; antes de incorporarlos habrá que comprobar compatibilidad con Python 3.14.7 y registrar sus versiones autorizadas en requirements.txt. No se instalan en esta etapa.

Código minimalista, directo y profesional: capacidades nativas, sin sobreingeniería ni anticipar services o routers. Las pruebas fundamentales de integración ya están implementadas. La integración de las utilidades y clasificación en los futuros services de evaluaciones sigue pendiente según el contexto.


## Integración de repositories con MySQL — etapa previa

Se utilizan las variables TEST_DB_HOST, TEST_DB_PORT, TEST_DB_NAME, TEST_DB_USER y TEST_DB_PASSWORD mediante URL.create. TEST_DB_NAME debe ser exactamente nutrisalud_test_db y diferente de DB_NAME. No se crean bases, tablas, migraciones ni índices; tampoco se modifica .env.

Antes de la primera escritura se comprueban la base seleccionada en cada conexión, las 13 tablas, columnas/tipos/UNSIGNED/ENUM/decimales, nulabilidad, defaults/autoincrementos, PK, UNIQUE, FK/ON DELETE, índices y los 14 CHECK habilitados. Se distinguen collations heredadas, anchos de presentación y representaciones MySQL equivalentes. Los CHECK físicos se contrastan también con la base principal ya validada contra el DDL oficial. Un fallo detiene las fixtures antes de insertar.

El engine de integración solo recibe TEST_DB_*; el engine principal se usa exclusivamente para diagnóstico con transacciones READ ONLY y un filtro que rechaza sentencias distintas de SELECT/SHOW/DESCRIBE. Nunca se entrega a una prueba o fixture de datos. Antes y después se comparan conteos, hashes de contenido y metadatos de las 13 tablas de ambas bases, sin registrar filas ni credenciales. La lectura de contenido utiliza lotes de 500 con cierre explícito del resultado.

Las sesiones conservan autoflush=False, expire_on_commit=True, utf8mb4, UTC-5 y REPEATABLE-READ. La mayoría de pruebas termina con rollback. Commit real/concurrencia usan filas sintéticas registradas por eventos ORM; la limpieza final elimina exclusivamente sus claves, en orden de dependencias, y compara el contenido previo. Los catálogos preexistentes se reutilizan sin alterarlos ni eliminarlos. Para catálogos TINYINT nuevos se eligen IDs libres: ejecutar repetidamente la suite no consume innecesariamente ese rango pequeño. Los AUTO_INCREMENT normales pueden avanzar por inserciones/rollback; no se restablecen con DDL.

Los workers tienen sesiones independientes, sincronización Barrier/Event y esperas acotadas. Solo en conexiones de pruebas se fija innodb_lock_wait_timeout=2; no se modifica ningún parámetro global ni la configuración de producción. Las pruebas de bloqueo verifican el error 1205 mientras otra transacción retiene la fila y la adquisición posterior a commit/rollback. Las carreras UNIQUE confirman una operación y rechazan la duplicada; la prueba RR verifica ausencia de lectura sucia y renovación del snapshot tras finalizar la transacción.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/ -q
.\.venv\Scripts\python.exe -m pytest tests/integration/ -q
.\.venv\Scripts\python.exe -m pytest tests/ -q
.\.venv\Scripts\python.exe -m pytest tests/ --cov=app.models --cov=app.schemas --cov=app.repositories --cov=app.core.config --cov=app.core.database --cov=app.core.security --cov=app.core.exceptions --cov=app.utils.respuestas --cov=app.utils.paginacion --cov=app.main --cov-branch --cov-report=term-missing --cov-report=html
```

Resultados: unitarias **1500 en 13.21 s**; integración final **69 en 7.28 s**; conjunto **1569 en 23.02 s**, y ejecución final con cobertura **1569 en 22.58 s**. Sin fallos, omisiones o xfail finales. Cobertura de aplicación: **1369/1371 líneas (99.85 %) y 201/202 ramas (99.50 %)**; repositories 100 %. Reportes: htmlcov/index.html y .pytest_cache/nutri-integration-coverage.json; resultados por caso en .pytest_cache/nutri-integration-tests.xml y nutri-all-tests.xml.

Consultas medidas con sesiones nuevas: listados de usuario, empresa, trabajador y evaluación con tamaños 1/10/50 ejecutan **2 SELECT** (listado+conteo), con **0 adicionales** al materializar/serializar sus DTO actuales. Cada detalle IMC/salto ejecuta **1 SELECT**, sin adicionales para su Response. Búsquedas de autenticación: **1 SELECT** con hash; el listado excluye la columna y la deja diferida. Tras commit, materializar un usuario expirado exige una recarga (2 SELECT acumulados contando la búsqueda inicial); serializar el DTO completo después de cerrar la sesión no consulta. El contador cubre sentencias SELECT de SQLAlchemy de cada escenario, no pings/configuración DBAPI ni diagnósticos de la suite.

Se verificaron los 14 CHECK, UNIQUE, PK, FK, NOT NULL, ENUM, DECIMAL/UNSIGNED y CASCADE/RESTRICT/SET NULL mediante rechazos/efectos reales. En esta versión PyMySQL mapea CHECK 3819 a OperationalError; no se debe asumir que todo rechazo de integridad llega como IntegrityError. La regresión IMC confirmó FK/relación/Response coherentes y relectura MySQL dentro de la transacción de prueba; atomicidad confirmó persistencia conjunta o rollback completo de evaluación, detalle, auditoría y notificación.

Limpieza y conservación de datos previos verificadas, incluido el diagnóstico de nutrisalud_db intacta; conexiones prestadas al cierre: 0. No se modificó código de producción ni las 1500 pruebas unitarias. La advertencia preexistente Starlette/HTTPX sigue visible.

La suite debe ejecutarse sin otras ejecuciones simultáneas que modifiquen las mismas bases. El finally limpia errores normales, no garantiza recuperación tras terminar forzosamente el proceso o perder la conexión durante limpieza. No se probaron carga representativa, deadlocks ni concurrencia de reglas de negocio/SMTP; no hay servicios ni workers implementados. En aquella etapa no se instalaron dependencias ni se implementaron services o routers. La etapa de services se documenta a continuación. Se conserva SQLAlchemy/MySQL para persistencia y agregaciones simples, Decimal para precisión individual y NumPy/Pandas para análisis futuro justificado.


## Services internos de autenticación, roles, usuarios y auditoría — antecedente

Cuatro archivos implementados, **256 líneas físicas**, sin alterar modelos, 68 DTO, repositories, infraestructura o credenciales:

| Service | Operaciones |
| --- | --- |
| auth_service | iniciar_sesion(Session, LoginRequest) → AuthResponse; cambiar_password(Session, Usuario autenticado, CambioPasswordRequest) → None |
| rol_service | listar → list[RolResponse]; buscar_por_id → RolResponse |
| usuario_service | buscar_por_id, listar con UsuarioFiltros/PaginacionParams, registrar con UsuarioCreate, actualizar con UsuarioUpdate, activar y desactivar; escrituras administrativas requieren actor: Usuario como argumento interno de auditoría |
| auditoria_service | registrar(AuditoriaCreateInterna) → None, sin commit independiente; buscar_por_id y listar con AuditoriaFiltros/PaginacionParams → DTO públicos |

Login exclusivamente por nombre_usuario, conforme a LoginRequest. Inexistente, inactivo y contraseña incorrecta devuelven AppError 401/CREDENCIALES_INVALIDAS con el mismo mensaje. Se verifica bcrypt también para cuentas ausentes mediante un hash público ficticio de coste 12 ya calculado, sin generar hashes por solicitud para ese propósito. Se reutiliza security.py para bcrypt/JWT; AuthResponse hereda TokenResponse. Último acceso usa hora peruana sin tzinfo/microsegundos; se registra INICIAR_SESION y se confirma antes de devolver el token/DTO.

Cambio de contraseña requiere el Usuario persistente de la misma sesión, obtenido por la futura dependencia autenticada; un ID del cliente no acredita identidad. Comprueba activo, contraseña actual y diferencia exacta de la nueva, genera el hash existente y audita CAMBIAR_PASSWORD sin valores secretos. Usuario inactivo: 401/NO_AUTENTICADO; contraseña actual incorrecta o igual: 400/PASSWORD_ACTUAL_INCORRECTA o PASSWORD_IGUAL. **Cambiar contraseña no revoca los JWT previos**; no hay refresh tokens/listas negras.

Las escrituras usan una transacción de negocio y un solo commit, con rollback ante errores. Login, cambio de contraseña, actualización y cambios de estado releen la fila actual mediante Session.refresh(with_for_update=True); los bloqueos coordinan comprobaciones contra modificaciones concurrentes del mismo usuario. Bcrypt se ejecuta dentro de esa sección crítica donde se compara el hash vigente; no se ejecuta SMTP/análisis pesado. No se cambian repositories ni aislamiento. Cada escritura que devuelve DTO lo materializa con sesión válida antes del commit, incluyendo defaults MySQL mediante la carga nativa de atributos pendientes; después retorna el DTO completo, sin consultas por expiración.

Registro verifica rol, username y correo, transforma explícitamente password a hash y usa UNIQUE como respaldo definitivo. Actualización aplica únicamente campos proporcionados, excluye al propio usuario en duplicidades y asigna FK/relación de rol coherentemente. Una actualización vacía devuelve el DTO actual sin escritura, auditoría ni commit; las solicitudes con campos registran los nombres de campos suministrados. Activar/desactivar verifican el estado previo. No existe eliminación física.

Los errores conocidos son ROL_NO_ENCONTRADO y USUARIO_NO_ENCONTRADO (404), USUARIO_DUPLICADO/CORREO_DUPLICADO y conflictos de estado (409). Solo se traduce MySQL 1062 para las dos restricciones UNIQUE de usuario identificadas en el sufijo del mensaje; datos del valor duplicado no determinan la clasificación. Otros IntegrityError/OperationalError se propagan tras rollback, sin convertirlos indiscriminadamente a 409.

La auditoría participa en la transacción del invocante. Guarda actor, acción, entidad/ID y, en administración, solo nombres de campos seleccionados por el backend; no password, hashes, tokens, correo/username completos ni entidades serializadas. Su registro retorna None para evitar recuperar una fecha/DTO que el service de negocio no necesita. Las lecturas sí devuelven AuditoriaResponse y el paginado existente. No hay commits/rollback independientes en ese comando interno.

**Autorización administrativa pendiente:** actor solo atribuye auditoría; no constituye una comprobación de permisos. No están aprobadas la matriz de administración, autodesactivación, último administrador ni cambio del propio rol. Estos flujos internos no se consideran autorizados/seguros para exponer por HTTP hasta definir esas políticas y las dependencies. No se han creado endpoints ni se han supuesto permisos por pertenecer a un rol. Las comprobaciones de identidad activa/rol actual al consumir JWT y los conflictos de ediciones basadas en formularios antiguos también requieren su integración futura.

Pruebas: referencia **1569 satisfactorias en 18.50 s**; nuevas unitarias focalizadas **64 en 0.70 s**; unitarias completas **1564 en 12.32 s**; integración completa **88 en 13.25 s**; conjunto con cobertura **1652 en 28.16 s**. Fallos, omisiones y xfail finales: **0**. Permanecen las 1569 identidades de casos previas, verificadas contra el XML anterior, y la advertencia Starlette/HTTPX.

Services al **100 % de líneas/ramas**, repositories continúan al 100 %, cobertura global **99.87 %/99.61 %** (combinada 99.84 %). Persisten las dos líneas/una rama históricas y las 54 exclusiones predeterminadas. Reportes: htmlcov/index.html, .pytest_cache/nutri-services-coverage.json, nutri-services-unit.xml, nutri-services-integration-all.xml y nutri-services-all.xml.

Se midieron listados de usuarios y auditoría con tamaños 1/10/50: **2 SELECT** (listado+conteo), **0 adicionales** para materializar/serializar los DTO, conservando el hash diferido en el listado. Se verificó atomicidad usuario/auditoría con un fallo MySQL real de NOT NULL; carreras UNIQUE llegan a AppError 409 y una sola auditoría; dos cambios de contraseña simultáneos con la misma contraseña anterior confirman uno y rechazan el otro tras releer el hash bajo bloqueo. Las sesiones de los workers son independientes y se reutilizan las protecciones/limpieza existentes sin modificar fixtures previas.

FastAPI inició y cerró normalmente en 127.0.0.1:8000: raíz, health, Swagger, ReDoc, OpenAPI y CORS HTTP 200; 404/405 conservados. Diagnóstico de solo lectura de nutrisalud_db: **0 roles y 0 usuarios**. No se prepararon datos de producción; todavía no puede realizarse login real allí. Los snapshots de integración confirmaron base principal intacta, conservación de datos previos, limpieza sintética y cero conexiones prestadas.

Para reproducir la cobertura, añadir a los módulos existentes: --cov=app.services.auth_service --cov=app.services.rol_service --cov=app.services.usuario_service --cov=app.services.auditoria_service. Se mantienen los comandos habituales de pytest para tests/unit/, tests/integration/ y tests/.

No se instalaron dependencias ni se implementaron services de empresas/trabajadores, routers o dependencies. Se conserva código minimalista y la preferencia SQLAlchemy/MySQL para persistencia/agregaciones simples, Decimal para precisión individual y Pandas/NumPy solo para trabajo analítico futuro justificado.


## Autenticación, RBAC y protección administrativa actuales

Etapa del 30/11/2026. Esta sección actualiza las políticas que figuraban pendientes en el antecedente de services. Se utilizan exclusivamente ADMINISTRADOR, MEDICO_OCUPACIONAL y EVALUADOR, identificados por su nombre oficial; no por IDs fijos ni claims de rol del JWT.

Reglas aprobadas:

1. Solo el administrador activo gestiona cuentas (registro, actualización, roles y activación/desactivación).
2. No puede desactivar su propia cuenta.
3. Debe conservarse al menos un administrador activo, también ante operaciones concurrentes.
4. No puede cambiar su propio rol; enviar el mismo rol actual no es un cambio efectivo.
5. El rol actual procede de MySQL, sin confiar en Angular ni en el JWT para permisos.
6. Una cuenta desactivada pierde acceso desde las siguientes solicitudes, aunque el token no haya expirado.
7. Cada usuario cambia únicamente su propia contraseña, verificando la actual.
8. Solo el médico ocupacional autoriza/restringe salto vertical (regla documentada; service médico pendiente).
9. El evaluador corrige solo evaluaciones registradas por él, según evaluacion.id_usuario_registro; el médico actúa dentro del alcance autorizado (regla documentada; services de evaluación pendientes).

obtener_usuario_actual(request, credenciales, db) usa HTTPBearer(auto_error=False), decode_access_token y una consulta con rol precargado y password_hash diferido. Devuelve Usuario vinculado a la misma Session de la solicitud. requerir_roles(*roles: RolNombre | str) valida nombres mediante el enum y devuelve la dependencia parametrizada; sin roles permitidos deniega por defecto. No acepta IDs como permisos ni concede un permiso universal al administrador. Los usuarios no se cachean entre solicitudes.

Sin credenciales: 401/NO_AUTENTICADO. Cabecera malformada, JWT inválido/expirado o cuenta inexistente/inactiva: 401/TOKEN_INVALIDO. Todos incluyen WWW-Authenticate: Bearer. Configuración criptográfica inválida es error interno, no token inválido del cliente. AppError admite headers opcionales compatibles con sus tres argumentos anteriores y main los conserva, sin cambiar el JSON.

Las escrituras de usuario comprueban también permisos dentro del service: entidad actor persistente de la misma sesión, bloqueo de la fila del rol ADMINISTRADOR por nombre, relectura bloqueante del actor actual, obtención bloqueante del objetivo (si es distinto) y comprobación bloqueante de otro administrador activo cuando disminuya el conjunto. El último paso selecciona como máximo un ID, sin COUNT consistente antiguo ni hashes. Todas las rutas administrativas, incluido UsuarioUpdate con activo/id_rol y las actualizaciones vacías, pasan por el mismo mecanismo. Un no-op libera los locks mediante rollback después de materializar el DTO.

Orden: rol común → actor → objetivo → otro administrador necesario → modificación/auditoría → commit o rollback. Los invocantes no deben adquirir antes locks de usuario y luego entrar en administración. Login y contraseña solo bloquean su usuario y no solicitan después el rol coordinador; dos pruebas intercaladas verificaron que terminan sin ciclos nuevos. La coordinación es de MySQL y funciona entre procesos; no hay mutex Python, tablas nuevas, Redis o cambios de aislamiento.

Errores añadidos: 403/AUTODESACTIVACION_NO_PERMITIDA, 403/CAMBIO_ROL_PROPIO_NO_PERMITIDO y 409/ULTIMO_ADMINISTRADOR. Se añade al catálogo 403/EVALUACION_AJENA para el futuro service de evaluación. La denegación administrativa usa 403/ACCESO_DENEGADO y conserva los conflictos/ausencias previos. La prioridad de los errores propios es 403; la guardia 409 es defensiva y se comprueba con unitarias, sin afirmar que se haya provocado en MySQL un estado imposible con un actor activo distinto y ya bloqueado.

La matriz de módulos restantes es **propuesta**, no aprobación automática. Su versión completa está en la sección 35 de context-proyect.md.

| Funcionalidad | Administrador | Médico | Evaluador |
| --- | --- | --- | --- |
| Login | Sí | Sí | Sí |
| Consultar perfil propio | Sí | Sí | Sí |
| Cambiar contraseña propia | Sí | Sí | Sí |
| Gestionar usuarios | Sí | No | No |
| Consultar roles | Sí | No | No |
| Consultar auditoría | Sí | No | No |
| Gestionar empresas | Sí | No | No |
| Consultar empresas | Sí | Sí | Sí |
| Registrar trabajadores | Sí | No | Sí |
| Actualizar trabajadores | Sí | No | Sí |
| Consultar trabajadores | Sí | Sí | Sí |
| Activar/desactivar trabajadores | Sí | No | No |
| Gestionar verificación de correo | Sí | No | Sí |
| Registrar IMC | No | Sí | Sí |
| Registrar salto vertical | No | Sí | Sí |
| Autorizar/restringir salto vertical | No | Sí | No |
| Corregir evaluaciones | No | Según permisos | Solo propias |
| Consultar evaluaciones | Alcance pendiente | Según permisos | Alcance pendiente |
| Consultar historial médico detallado | No | Sí | No |
| Eliminar evaluaciones | No | No | No |
| Consultar dashboard | Sí | Sí | Alcance pendiente |
| Consultar notificaciones | Alcance pendiente | Sí | Alcance pendiente |
| Solicitar reenvíos | Sí | No | Alcance pendiente |
| Generar reportes | Alcance pendiente | Sí | Alcance pendiente |
 Consultas de auditoría/roles, empresas, trabajadores, evaluaciones, dashboard, notificaciones y reportes necesitan completar los alcances y routers correspondientes. No se implementaron servicios médicos, evaluaciones o endpoints de negocio.

Verificación final: **1621 unitarias en 12.92 s; 100 de integración en 17.10 s; 1721 conjuntas con cobertura en 35.27 s**, sin fallos/omisiones. Las 1652 identidades previas de casos se conservaron. Se mantiene la advertencia Starlette/HTTPX.

Autenticación + rol requieren **1 SELECT**, sin hash y sin segunda consulta para RBAC, incluso al solicitar la autenticación directamente y a través del gate en la misma petición. Los listados internos de usuario/auditoría mantienen **2 SELECT**; autenticar el endpoint es un coste separado. Se comprobaron cambios de rol/desactivación posteriores al token y rechazo de un ID arbitrario en el body de contraseña con 422 saneado.

Tres carreras aisladas con exactamente dos administradores activos —desactivación cruzada, cambio de rol cruzado y combinación— dejaron **uno activo y una sola auditoría**. El perdedor releyó su estado/rol y recibió 403. Los datos de prueba comprueban antes que no haya otros administradores activos; si los hubiera, el escenario falla de forma explícita sin tocar esos datos, en lugar de aparentar una prueba aislada.

FastAPI inició/cerró correctamente en 127.0.0.1:8000; raíz, health, Swagger, ReDoc, OpenAPI y CORS respondieron correctamente. nutrisalud_db permanece intacta y con 0 roles/usuarios: bootstrap inicial pendiente, sin cuentas predeterminadas. La limpieza conservó datos previos y dejó 0 conexiones prestadas. JWT previos a un cambio de contraseña siguen válidos hasta expirar, siempre sujetos al usuario activo y a sus permisos actuales. No hay revocación inmediata implementada.

No se modificaron los 13 modelos, 68 contratos, DDL, índices, configuración, credenciales o dependencias. Se mantiene código minimalista y las decisiones de SQLAlchemy/MySQL, Decimal y uso futuro justificado de Pandas/NumPy.


## Services de empresas y trabajadores — antecedente del 30/11/2026

Implementados empresa_service.py (145 líneas físicas, siete funciones públicas y cinco auxiliares) y trabajador_service.py (175 líneas, siete públicas y seis auxiliares). Reutilizan los 68 DTO, paginación, auditoría y verificador de roles existentes. Sin nuevos routers ni servicios OTP, HMAC, correo o evaluaciones.

### Política provisional de permisos

Pendiente de confirmación definitiva antes de exponer routers. No amplía los permisos anteriores de otros módulos.

| Operación | ADMINISTRADOR | MEDICO_OCUPACIONAL | EVALUADOR |
| --- | --- | --- | --- |
| Consultar empresas/trabajadores | Sí | Sí | Sí |
| Registrar/actualizar empresas | Sí | No | No |
| Activar/desactivar empresas | Sí | No | No |
| Registrar/actualizar trabajadores | Sí | No | Sí |
| Activar/desactivar trabajadores | Sí | No | No |
| Eliminar físicamente | No | No | No |

Las escrituras exigen actor persistente de la misma Session, obtenido de un contexto autenticado. Se relee con FOR UPDATE/populate_existing, hash diferido y rol recargado. Se reutiliza requerir_roles sin modificar dependencies. El helper compartido de ambos módulos evita duplicar esa comprobación; no toma el bloqueo global del rol administrador. Las consultas internas siguen el estilo de los services previos: los futuros routers deberán exigir identidad autenticada y el alcance permitido.

| Funciones | Entradas además de db | Retorno |
| --- | --- | --- |
| empresa.buscar_por_id / buscar_por_ruc | ID / RUC exacto | EmpresaResponse |
| trabajador.buscar_por_id / buscar_por_documento | ID / tipo_documento y numero_documento | TrabajadorResponse |
| listar en ambos | Filtros específicos, PaginacionParams | RespuestaPaginada del DTO público |
| registrar en ambos | Schema Create; actor keyword-only | DTO público |
| actualizar en ambos | ID, schema Update; actor keyword-only | DTO público |
| activar / desactivar en ambos | ID; actor keyword-only | DTO público |

Las asignaciones de actualización son explícitas, respetan NULL y omisiones y auditan solo nombres de campos efectivamente cambiados. Un no-op devuelve el DTO y hace rollback para liberar locks sin auditoría ficticia. Las escrituras confirman datos y auditoría conjuntamente, materializan el DTO antes del commit y lo devuelven solo tras éxito. Un fallo revierte la unidad completa. Únicamente 1062 de uq_empresa_ruc/uq_trabajador_documento se convierte en la duplicidad correspondiente; otros errores se propagan tras rollback.

Desactivar una empresa conserva trabajadores y sus estados individuales/historiales. Reactivarla no activa trabajadores. Registrar un trabajador y activar uno existente requieren empresa activa; la edición de sus datos personales y su desactivación no producen cascadas ni requieren activar la empresa. El evaluador no puede cambiar activo por actualización general. Documento usa la UNIQUE compuesta, correo del trabajador no es único y la fusión de un documento parcial reutiliza la validación existente; si el par completo es inválido produce 422/ERROR_VALIDACION seguro.

**Transferencias pendientes:** se rechaza con 403/ACCESO_DENEGADO un id_empresa diferente mediante TrabajadorUpdate; el mismo ID no constituye cambio. No hay política histórica aprobada suficiente: evaluacion solo referencia trabajador y sus filtros por empresa usan la asociación actual. Una transferencia reinterpretaría reportes anteriores. No se modificaron schema/DDL ni se inventó empresa histórica.

Cambiar realmente el correo normalizado por el contrato existente pone correo_verificado=False y fecha_verificacion_correo=None y cancela solo PENDIENTE del trabajador/correo anterior. Los estados terminales, intentos, hashes, fechas y otros correos permanecen intactos. Reenviar el mismo correo normalizado no reinicia verificación. No se normaliza adicionalmente la parte local ni se genera/envía código. La cancelación ORM usa synchronize_session="fetch" para mantener coherentes las instancias precargadas, sin recuperar todo el historial.

Orden de bloqueo: **actor → empresa → trabajador → verificaciones**. Para conocer la empresa se realiza una lectura inicial del trabajador; después de bloquear empresa se relee el trabajador con populate_existing. El cambio de asociación externo que invalide esa coordinación se rechaza. Las escrituras actuales de trabajadores se serializan por empresa; esta elección sencilla sacrifica paralelismo por empresa y no equivale a bloquear una tabla. El futuro OTP deberá coordinar primero trabajador y después sus verificaciones; si necesita empresa, adquirirla antes. No invertir este orden ni entrar con cambios/locks ajenos. No se cambian RR, pool, índices o expire_on_commit; los bloqueos no detectan formularios obsoletos sin control de versiones.

Repositories: buscar_por_id de empresa/trabajador añade bloquear=False compatible con la interfaz anterior; True fuerza lectura actual bloqueante. verificacion_correo.cancelar_pendientes(db, id_trabajador, correo_destino) retorna filas afectadas mediante UPDATE ORM acotado y sincronizado; no decide otros flujos, confirma, revierte ni cierra sesiones.

Verificación real: páginas 1/10/50 de ambos listados, dos SELECT cada una y cero adicionales al serializar; autorización interna, dos SELECT separados (usuario bloqueado sin hash + rol), sin bloqueo del catálogo. Las cinco pruebas concurrentes cubren UNIQUE de RUC/documento, ambos órdenes de empresa-desactivación/alta de trabajador y cambios de correo sobre datos precargados. Un ganador y conflicto específico en UNIQUE; registro antes de desactivación se conserva, registro posterior se rechaza; correos se aplican en orden, cancelan pendientes correspondientes y conservan campos omitidos. Fallos reales de auditoría 1048 revierten altas y cambio de correo con cancelación. Las instancias de verificación ya cargadas se sincronizan antes de commit.

134 casos nuevos: empresa 51 unitarios, trabajador 52, consultas bloqueantes/cancelación cuatro, integración funcional/consultas 22 y concurrencia cinco. Se verificaron las 1721 identidades anteriores en el XML final, sin adaptar ni eliminar casos. Integración confirma conservación de ambas bases, limpieza de filas propias y cero conexiones prestadas; AUTO_INCREMENT puede avanzar, sin DDL para restaurarlo. FastAPI inició/cerró en 127.0.0.1:8000; raíz, health real, Swagger, ReDoc, OpenAPI y CORS satisfactorios. La advertencia Starlette/HTTPX se conserva.

Pendientes: confirmación definitiva de permisos, transferencia con historial empresarial, routers y flujo OTP con bloqueos compatibles. No hay control de versiones de formularios, revocación inmediata de JWT o garantía universal de ausencia de deadlocks/estrés. MySQL/SQLAlchemy para persistencia y agregaciones simples, Decimal individual, NumPy/Pandas solo para análisis masivo justificado; sin nuevas dependencias. DDL, datos principales, credenciales, modelos y DTO se conservan.


## Verificación OTP — cierre de recuperación, 03/12/2026

La sesión interrumpida ya había implementado el servicio, criptografía, correo, plantilla, autorización compartida y pruebas OTP. Se conservaron sus fuentes de producción y se completó la verificación conjunta y documentación. Esta sesión añadió dos pruebas de transporte SMTP simulado y cinco de atomicidad/cuota; no reimplementó componentes terminados.

| Archivo / funciones | Comportamiento vigente |
| --- | --- |
| `app/services/verificacion_correo_service.py`: solicitar, reenviar, confirmar | Actor activo ADMINISTRADOR/EVALUADOR; médico denegado. Empresa/trabajador activos y correo actual. Confirmación y verificación del trabajador atómicas con auditoría; intentos incorrectos y expiración se confirman antes de devolver error. |
| `app/utils/otp.py` | Seis dígitos con ceros iniciales; HMAC-SHA256 sobre contexto inequívoco; solo hash persistido; comparación constante. |
| `app/utils/autorizacion.py`, `integridad.py` | Autorización interna independiente de FastAPI y traducción de UNIQUE compartidas por empresas/trabajadores. Lectura actual de actor/rol en un SELECT, sin hash y sin tomar el coordinador administrativo. |
| `app/repositories/verificacion_correo_repository.py` | Última solicitud bloqueante, IDs acotados de ventana horaria y cancelación por IDs actuales solo PENDIENTE. Sin commit propio. |
| `app/utils/correo.py`: configurar_correo, enviar_correo | FastAPI-Mail/Jinja2 existentes; SMTP después del commit, sin sesión ORM ni locks durante el envío. Errores saneados. |
| `app/templates/emails/verificacion_correo.html` | Identidad, nombre escapado, código destacado, vencimiento y aviso; diseño adaptable, sin documentos o datos médicos. |

Orden de bloqueo de negocio: **actor → empresa → trabajador → solicitudes**. La cuota usa lectura actual bajo REPEATABLE-READ y ventana móvil `(ahora - 1 hora, ahora]` con precisión de segundos, independiente del correo y estado. La cancelación obtiene IDs con FOR UPDATE y sincroniza solo ellos con `evaluate`, evitando actualizar en memoria filas terminales excluidas por una lectura actual aunque hubiese un snapshot anterior. Sustituye el mecanismo `fetch` del antecedente de empresas/trabajadores. La autorización administrativa conserva su coordinador y sus protecciones.

El helper de correo síncrono se llama desde un worker de AnyIO (por ejemplo un endpoint `def` de FastAPI); devuelve al event loop únicamente el envío asíncrono mediante `from_thread.run`. No pasarle la Session ni ejecutar directamente SQL síncrono dentro de un endpoint `async def`. Fuera de ese worker se rechaza el envío; no se crean loops/hilos auxiliares ni reintentos implícitos.

Si SMTP falla tras el commit, la compensación bloquea y cancela exclusivamente el ID emitido si continúa PENDIENTE, con auditoría atómica; conserva estados terminales, solicitudes posteriores, historial y cuota, y devuelve 503/CORREO_NO_DISPONIBLE. Si también falla la persistencia de compensación, hace rollback y propaga el fallo de base; no puede garantizar una cancelación sin MySQL disponible. No se reintenta automáticamente un envío de resultado ambiguo ni se garantiza entrega/lectura o recuperación ante terminación forzosa entre commit y SMTP.

Se verificaron ocho escenarios concurrentes OTP: límite simultáneo, confirmaciones correctas/incorrectas, ambos órdenes de confirmación con cambio de correo y reenvío, y cuota sobre snapshot anterior. Otras tres pruebas comprueban autorización actual tras cambio externo de rol y compatibilidad con el coordinador administrativo. Fallos MySQL 1048 de auditoría revierten solicitud, confirmación, intentos, reenvío, expiración, bloqueo y compensación según cada caso. SMTP simulado demuestra aceptación/rechazo esperado y autoescape sin enviar mensajes reales. No son pruebas de estrés ni una garantía universal contra deadlocks.

FastAPI real: raíz, health/MySQL, Swagger, ReDoc, OpenAPI y preflight Angular HTTP 200; 404/405 conservados. Servidor temporal propio cerrado con lifespan y engine liberado. Las fixtures verificaron contenido/metadatos previos de ambas bases, limpieza de sintéticos y cero conexiones prestadas. Se conservan modelos, 68 DTO, DDL, índices, infraestructura, dependencias, configuración privada y pruebas anteriores. Clave OTP existente preservada; **MAIL_ENABLED=False**. Activar SMTP real y exponer routers quedan fuera de esta etapa. No hubo migraciones, instalaciones, commits o push.


## Autorización médica para salto — cierre de su etapa, 03/12/2026

`app/services/autorizacion_salto_vertical_service.py` contiene 158 líneas físicas, cuatro funciones principales y cuatro auxiliares pequeños. Reutiliza autorización compartida, schemas, repositories, auditoría y offset existentes. El repository pasa de 30 a 38 líneas con flags compatibles de lectura actual y diferimiento de observación. El usuario autorizó expresamente añadir seis líneas del DTO `AutorizacionSaltoVerticalEstadoResumen`; los cinco contratos médicos anteriores se conservan intactos y el nuevo se importa directamente de su módulo.

| Función | Contrato y permisos |
| --- | --- |
| `registrar(db, datos, *, actor)` | Solo médico activo; crea decisión AUTORIZADO/NO_AUTORIZADO con médico del actor y fecha peruana del servidor. Empresa/trabajador activos; no exige correo verificado. DTO completo solo tras commit de decisión/auditoría. |
| `consultar_estado(db, id_trabajador, *, actor, hasta=None)` | Consulta histórica o actual con una sola decisión aplicable. Médico recibe estado y última decisión completa; administrador/evaluador únicamente id_trabajador y estado. Sin observación en la proyección SQL no médica. |
| `historial(db, id_trabajador, params, *, actor)` | Solo médico; AutorizacionSaltoVerticalHistorial, página ordenada en SQL. Vacío satisfactorio. El contrato no contiene totales: no se añade COUNT ni paginación de listas en Python. |
| `exigir_vigente(db, id_trabajador, fecha_evaluacion, *, actor)` | Médico/evaluador según matriz clínica previa; empresa/trabajador activos. Devuelve ORM de la misma sesión y conserva locks para la futura evaluación. No confirma, revierte, audita ni cierra por separado. El invocante debe confirmar su unidad completa o hacer rollback ante todo rechazo/error. |

Orden: **actor → empresa → trabajador → decisiones**; última decisión e historial del service usan FOR UPDATE/populate_existing para lecturas actuales bajo RR después de coordinar. Las consultas de estado/historial materializan DTO y hacen rollback de lectura para liberar locks, sin commit ficticio; se invocan como unidades independientes, sin cambios ajenos pendientes. Para componer una futura escritura se utiliza el helper, no esas consultas públicas. No se toman tablas completas, cambia aislamiento o añade otro coordinador. La protección administrativa existente se conserva.

Estados: sin decisión hasta la referencia → PENDIENTE; última NO_AUTORIZADO → NO_AUTORIZADO; última AUTORIZADO con vencimiento alcanzado → VENCIDO; restante → AUTORIZADO. El desempate es por ID descendente; nunca se rescata una autorización antigua al vencer la última. PENDIENTE/VENCIDO se devuelven satisfactoriamente en consultas y no se persisten.

El helper exige autorización actualmente y a la fecha evaluada. Una restricción o vencimiento actual bloquea la operación aunque se elija una fecha antigua. A esa fecha también debe existir autorización favorable vigente. Una renovación favorable posterior no introduce un rechazo adicional por cambio de ID: se devuelve la decisión aplicable a la fecha evaluada del mismo trabajador. Durante esa etapa no se añadió una prohibición general de fechas futuras de evaluación; el helper comprueba vigencia también a esa fecha. La nueva etapa matemática aprueba expresamente que el futuro service de evaluación rechace fechas futuras antes de utilizarlo. Esto no permite decisiones médicas futuras/retroactivas desde el service: registrar siempre fija ahora.

| Operación con sesión nueva | SELECT de aplicación | Serialización adicional |
| --- | ---: | ---: |
| Registrar decisión | 4 | 0 |
| Consultar estado (cualquier rol) | 5 | 0 |
| Historial, tamaños de datos 0/1/10 con página limitada | 5 | 0 |
| Exigir vigente al instante actual | 5 | No devuelve DTO; ORM vinculado |
| Exigir vigente a otra fecha | 6 | Dos consultas temporales necesarias |

Las cifras excluyen carga inicial del actor, fixtures, configuración DBAPI y diagnóstico. No hay N+1 ni refresh posterior al commit. El helper difiere observación con raiseload; su entidad no debe reutilizarse como respuesta detallada.

Nuevos tests: `tests/unit/services/test_autorizacion_salto_vertical_service.py` (64), `tests/unit/repositories/test_autorizacion_actual.py` (6), `tests/integration/test_autorizacion_medica_service.py` (44), `tests/integration/test_concurrencia_autorizacion_medica.py` (9), con fixture nueva `tests/integration/medica_datos.py` que reutiliza las protecciones existentes. No se modificaron pruebas anteriores ni fixtures generales.

Nueve escenarios concurrentes acotados verifican dos decisiones simultáneas y ambos órdenes de decisión frente a desactivación de trabajador/empresa o cambio de rol/activo del médico usando usuario_service real. Los resultados respetan un orden transaccional válido, con historial y auditorías correspondientes. Un fallo MySQL real 1048 en auditoría revierte únicamente la decisión nueva; los fallos de commit se comprueban unitariamente. No son pruebas de estrés ni de concurrencia con registro real de salto: ese escenario queda pendiente para el siguiente módulo.

FastAPI real: raíz, health con MySQL, Swagger, ReDoc, OpenAPI y CORS HTTP 200; 404/405 conservados y servidor propio cerrado con engine liberado. Las suites verificaron datos/metadatos previos de ambas bases, limpieza de sintéticos y cero conexiones prestadas. DDL, modelos, índices, infraestructura, entorno, dependencias, otros services, routers y plantillas permanecen intactos. MAIL_ENABLED=False. Sin migraciones, tablas nuevas, correos reales, commits o push. La matriz de consultas sigue siendo provisional antes de exponer routers; no queda bloqueado trabajo de este alcance. La próxima etapa será cálculos y services de evaluaciones, con la carrera de autorización/registro real todavía por comprobar allí.


## Utilidades matemáticas y clasificación IMC — cierre de su etapa, 03/12/2026

`app/utils/calculos.py` tiene 31 líneas físicas, tres funciones matemáticas y un guard pequeño de tipo/finitud. `calcular_imc`, `calcular_altura_salto` y `calcular_potencia` reciben y devuelven Decimal. No repiten límites/escala/reglas cruzadas ya validados por los schemas; rechazan directamente bool, float y valores no finitos. No son endpoints para entradas sin validar. El contexto de precisión 28 es local y no cambia el del invocante. La potencia es una estimación: la compatibilidad del protocolo físico con Sayers debe validarse antes del uso clínico. No hay clasificación de rendimiento de salto.

Resultados verificados: IMC para 50/75/85/100/115/130 kg con 1.75 m → 16.33/24.49/27.76/32.65/37.55/42.45. Extremos físicos → 3.20 y 300.00. Altura 260.0−220.0 → 40.0 cm, con 0.1 y 150.0 como extremos. Potencias 75 kg/40 cm → 3770.50 W; 80/50 → 4604.00 W; 90/60 → 5664.00 W; máximo físico 300/150 → 20640.00 W. **Corrección aritmética del ejemplo inicial: 60 kg/30 cm produce 2484.00 W, no 1773.00 W**, al aplicar la fórmula indicada. Salidas no positivas se rechazan sin abs ni truncamiento a cero.

`clasificacion_imc_repository.buscar_por_imc(db, imc)` añade una consulta ORM, mínimo <= IMC < máximo, LIMIT 2 y one_or_none. Devuelve entidad/None; rangos solapados producen MultipleResultsFound nativo, sin seleccionar arbitrariamente la primera fila. No confirma, revierte ni cierra sesiones. El futuro service debe mapear tanto ausencia como ambigüedad a **409/CLASIFICACION_NO_DISPONIBLE**. El repository pasa de 13 a 23 líneas; las interfaces buscar_por_id/listar se conservan. No se codifican categorías/rangos en producción ni se agrega administración del catálogo.

### Catálogo IMC autorizado para desarrollo

Carga de desarrollo autorizada el04/12/2026 mediante `scripts/seed.py`, todavía sin ejecutar. Se conservan los intervalos documentados; validación médica para uso clínico pendiente:

| nombre | imc_minimo inclusivo | imc_maximo exclusivo | orden |
| --- | ---: | ---: | ---: |
| Bajo peso | 0.00 | 18.50 | 1 |
| Peso normal | 18.50 | 25.00 | 2 |
| Sobrepeso | 25.00 | 30.00 | 3 |
| Obesidad grado I | 30.00 | 35.00 | 4 |
| Obesidad grado II | 35.00 | 40.00 | 5 |
| Obesidad grado III | 40.00 | 999.99 | 6 |

Los seis nombres son distintos y caben en VARCHAR(40); orden 1–6 cabe en TINYINT UNSIGNED. Límites compatibles con DECIMAL(5,2) y CHECK mínimo < máximo. Intervalos contiguos, sin huecos/solapamientos en [0.00,999.99) y cubren todo IMC calculable con las mediciones aprobadas [3.20,300.00]. **999.99 es capacidad técnica y extremo exclusivo, sin interpretación clínica**: no coincide; 999.98 sí pertenece al último intervalo. No se cambia el DDL para representar 1000.00. La capacidad estructural con signo de los DTO no amplía el dominio físico de estos cálculos.

Se clasifica el IMC redondeado, igual al que se almacenará/mostrará: 73.98/2.00²=18.495 → 18.50 → Peso normal; 99.98/2.00²=24.995 → 25.00 → Sobrepeso. Se probaron igualmente los cruces de 30.00, 35.00 y 40.00. No clasificar raw y mostrar otra categoría después de redondear.

Pruebas nuevas: `tests/unit/utils/test_calculos.py` (56), `tests/unit/repositories/test_clasificacion_imc_resolucion.py` (5), `tests/integration/test_calculos_clasificacion.py` (31), con `tests/calculos_datos.py` y `tests/integration/imc_calculo_datos.py`. La fixture usa transacción propia del caso e IDs/nombres sintéticos; un criterio ORM por IDs propios en esa Session aísla los rangos de las clasificaciones ficticias ajenas. Se retira siempre el listener y se hace rollback; no se eliminan/modifican filas ajenas ni se altera la consulta de producción. La prueba de solapamiento incluye la fila adicional propia y usa resultados MySQL reales.

MySQL: **un SELECT por resolución**, incluidas ausencia y ambigüedad, sin COUNT adicional ni N+1. CAST con los tipos físicos existentes conserva valores/escala Decimal de IMC/altura/potencia; los resultados construyen los Response existentes sin lecturas de serialización. No se insertaron evaluaciones, detalles ni notificaciones en estas pruebas nuevas. Las suites generales conservaron ambas bases y datos previos, limpiaron sintéticos y liberaron conexiones. FastAPI real respondió correctamente y cerró su servidor propio/engine. MAIL_ENABLED=False permanece intacto.

### Reglas aprobadas al cerrar cálculos (antecedente)

Al cerrar cálculos estas reglas estaban documentadas sin sus flujos. La sección siguiente registra su implementación en evaluaciones; las utilidades solas no la sustituían:

- FastAPI calcula los resultados definitivos; Angular solo ofrece vista previa. **No permitir evaluaciones futuras**, nueva regla expresa que sustituye la ausencia anterior de restricción de servicio; no se modifican ahora los schemas ni el helper médico.
- Empresa/trabajador activos y correo verificado; salto requiere autorización médica vigente, IMC no requiere autorización específica de salto.
- Cabecera, detalle, auditoría y notificación PENDIENTE se confirman en una misma transacción. SMTP ocurre después de commit.
- Nueva medición crea registro independiente. Una corrección exige motivo y recálculo; un evaluador solo corrige evaluaciones propias.
- Conservar la autorización histórica vinculada al salto. El futuro service controla rollback ante rechazo de exigir_vigente(), que conserva transacción/bloqueos.

La carrera de decisión médica con registro real de salto permanece pendiente hasta implementar ese service. No se anticipan evaluaciones, routers, resultados, dashboard o cargas iniciales. Pendientes externos de esta etapa: validación médica de referencias/protocolo y carga manual autorizada del catálogo. Sin cambios en modelos, 69 contratos, DDL, índices, infraestructura, entorno, otros repositories o services; sin instalaciones, migraciones, tablas nuevas, escrituras principales, correos reales, commits o push. Próxima etapa: services de evaluaciones IMC y salto vertical.


## Services de evaluaciones — estado vigente, 03/12/2026

| Archivo | Líneas físicas | Funciones públicas / auxiliares |
| --- | ---: | ---: |
| `app/services/evaluacion_service.py` | 138 | 4 / 7 |
| `app/services/evaluacion_imc_service.py` | 116 | 3 / 3 |
| `app/services/evaluacion_salto_vertical_service.py` | 121 | 3 / 2 |
| Total | 375 | 10 / 12 |

Los repositories de cabecera/IMC/salto tienen 69/37/35 líneas físicas (+29 en total), con flags compatibles para FOR UPDATE/populate_existing y proyección de observaciones. El de cabecera incorpora un criterio interno de propietario para página/conteo; no es un filtro de Angular ni cambia los 69 DTO. Las llamadas anteriores conservan defaults/comportamiento. No se añadieron modelos, índices, infraestructura o clases/frameworks de servicio.

| Interfaz | Retorno / finalidad |
| --- | --- |
| `evaluacion.buscar_por_id(db, id_evaluacion, *, actor)` | EvaluacionResponse |
| `evaluacion.listar(db, filtros, params, *, actor)` | RespuestaPaginada[EvaluacionResponse], mismos filtros en lista/conteo |
| `evaluacion.historial(db, id_trabajador, params, *, actor)` | Listado paginado del trabajador; vacío satisfactorio, sin otra consulta de existencia |
| `evaluacion.resolver_tipo(db, codigo)` | TipoEvaluacion por código oficial; uso interno, sin IDs fijos |
| `imc/salto.registrar(db, datos, *, actor)` | DTO de detalle completo, después del commit |
| `imc/salto.buscar_por_id(db, id_evaluacion, *, actor)` | DTO de detalle con cargas escalares necesarias |
| `imc/salto.corregir(db, id_evaluacion, datos, *, actor)` | Mismo ID con detalle recalculado y notificación CORRECCION |

Registro exige actor activo MEDICO_OCUPACIONAL/EVALUADOR, empresa/trabajador activos, correo verificado, fecha no futura y edad >=18 a esa fecha. IMC no exige autorización de salto. Backend calcula IMC redondeado y resuelve clasificación; ausencia o solapamiento produce 409/CLASIFICACION_NO_DISPONIBLE. Tipo ausente/no canónico produce 500/ERROR_INTERNO seguro. Salto reutiliza exigir_vigente para autorización actual e histórica; mantiene id_autorizacion original, calcula altura/potencia estimada y rechaza resultado no positivo. No acepta responsables/resultados/autorización del cliente.

La operación confirma **cabecera + detalle + auditoría + notificación RESULTADO/PENDIENTE** en un commit. Correcciones confirman cabecera permitida + detalle recalculado + auditoría de delta/motivo + notificación CORRECCION/PENDIENTE. DTO antes de commit y retorno solo después de éxito; cualquier error provoca rollback completo. No se llama SMTP ni se marca ENVIADO. Cada medición nueva es independiente. Los DTO se construyen con la cabecera conocida explícitamente: se evita una comprobación redundante del ORM sobre la relación uno-a-uno de un padre recién insertado.

Orden de escritura: actor → empresa → trabajador → autorización cuando corresponde → evaluación → detalle → nuevas notificaciones. Lecturas de escritura actuales bajo REPEATABLE-READ, reemplazando snapshot/identity map previos. El helper médico ya coordina actor/empresa/trabajador; solo retorna la autorización. Se hace una relectura bloqueante adicional del trabajador para correo/nacimiento actuales, sin repetir autorización/empresa: un get normal podría volver al snapshot anterior si el identity map perdió su referencia débil. Es un lock propio ya retenido, sin inversión con nuevos recursos. No se modifica el service médico. Vigencia se decide al instante del helper después de coordinar; no se invalida retroactivamente por restricción/vencimiento posterior a esa decisión válida.

Corrección combina únicamente campos suministrados con datos actuales bajo lock y valida el conjunto completo. Conserva trabajador/tipo/usuario original/IDs/autorización histórica. El evaluador solo corrige propias según id_usuario_registro real; administrador denegado; médico dentro del alcance clínico interno. Sin cambios efectivos → 400/EVALUACION_SIN_CAMBIOS sin auditoría/notificación. Se exigen actividad/correo verificado también para la unidad de corrección/notificación. No se pide autorización operativa nueva para corregir un salto pasado. Si cambia su fecha (permitido por DTO con motivo), debe seguir correspondiendo a la autorización original favorable/vigente y última aplicable a esa fecha, obtenida antes de bloquear evaluación/detalle. No se sustituye la FK para habilitar una fecha incompatible. Se revalida edad y no futuro.

### Privacidad y políticas pendientes antes de routers

Consultas internas conservadoras: MEDICO_OCUPACIONAL recibe información clínica; EVALUADOR solo propias y siempre observaciones=None, incluso en respuestas de escritura; ADMINISTRADOR denegado. Se difieren observaciones con raiseload en SQL no médico y no se leen para construir el DTO. No se cargan trabajadores, médicos, decisiones o notificaciones por elemento del listado. Este alcance es provisional y no aprueba acceso HTTP clínico definitivo.

La auditoría de corrección selecciona delta de mediciones/resultados/clasificación/fecha y motivo. Decimal/fechas se conservan como strings; observaciones solo registran marcador de cambio, sin texto completo. No se duplican documentos/correos/entidades. **Estos eventos contienen datos clínicos y el futuro router de auditoría debe restringirlos: la autorización administrativa general anterior no concede su exposición a ADMINISTRADOR.** No se modificó auditoria_service; sus consultas internas no equivalen a permiso HTTP. El alcance definitivo de auditoría clínica requiere definición antes de exponerla.

Las notificaciones anteriores se conservan intactas, incluso PENDIENTE, y se agrega CORRECCION con el correo actual verificado. El DDL guarda la referencia a la evaluación mutable, no una versión inmutable del contenido. **Antes de activar el procesador debe acordarse una política autorizada para RESULTADO/CORRECCION pendientes de una evaluación ya corregida.** No se puede afirmar que el pendiente anterior renderice el contenido original ni inventar sustitución/cancelación/versionado. El procesador deberá revalidar correo actual y verificación; un cambio de correo posterior no elimina este historial. No se implementan workers, reintentos, envíos o nuevos estados.

### Evidencia final y límites

| Operación, Session nueva | SELECT de aplicación |
| --- | ---: |
| Registro IMC | 7 |
| Registro salto con fecha evaluada distinta de ahora | 9 |
| Corrección IMC | 9 |
| Corrección salto sin cambiar fecha | 8 |
| Consulta de detalle | 2: autorización + lectura |
| Lista/historial, tamaños 1/10/50 | 3: autorización + lista + conteo |

Se excluyen carga inicial del actor, fixtures y diagnóstico DBAPI. Cero SELECT adicionales de serialización, sin N+1 o refresh después de commit. Las consultas de lectura son unidades independientes, materializan DTO y hacen rollback para liberar autorización; no deben invocarse con cambios ajenos pendientes. La relectura actual se exige en decisiones de escritura; las consultas ordinarias conservan la consistencia de su transacción RR.

Pruebas nuevas: `tests/unit/services/test_evaluacion_services.py` (90), `tests/unit/repositories/test_evaluacion_queries.py` (11), `tests/integration/test_evaluaciones_service.py` (41), `tests/integration/test_concurrencia_evaluaciones.py` (16), con fixture `tests/integration/evaluaciones_datos.py`. Se adaptó solo la prueba previa de firmas de filtros para excluir los parámetros internos de acceso del repository, comprobando que no pertenecen al DTO público. Catálogos sintéticos válidos, aislados por IDs en las sesiones del caso/workers, sin modificar filas ajenas; limpieza de evaluación y sus FK/CASCADE antes de autoría/clasificación/cuentas sintéticas.

Las **16 carreras** cubren ambos órdenes salto/restricción médica, vencimiento exacto mientras espera locks, ambos órdenes con desactivación de trabajador/empresa/cambio de correo, correcciones simultáneas IMC/salto que conservan campos omitidos y ambos órdenes del cambio de rol/activo del actor con el coordinador administrativo real. Se conservan saltos anteriores a una restricción y su autorización histórica. No se comparten sesiones ni se depende de sleep; eventos y límites de espera acotados. Un formulario obsoleto con valores explícitos puede sobrescribir otro: no hay versión/ETag ni garantía universal de ausencia de deadlocks/estrés.

Fallo MySQL real 1048 de auditoría o notificación revierte las cuatro partes de registro/corrección; una Session independiente confirma ausencia de parcialidades y conservación de valores/notificaciones anteriores. Commit fallido comprobado unitariamente sin devolver éxito. Ambas bases conservaron datos/metadatos previos, sintéticos limpiados y conexiones prestadas=0. FastAPI real, health/MySQL, documentación, CORS y 404/405 verificados; servidor propio cerrado con engine liberado. Modelos, 69 DTO, DDL, índices, infraestructura, seguridad, entorno, otros services y plantillas intactos. MAIL_ENABLED=False; sin instalaciones, migraciones, catálogos principales, correos reales, commits o push.

El registro real de salto frente a decisiones médicas, pendiente de la etapa anterior, queda ahora probado en estos escenarios acotados. Próximo módulo: procesamiento de notificaciones y envío automático, después de resolver política de pendientes corregidos y permisos definitivos. No se anticipó ese procesamiento.
