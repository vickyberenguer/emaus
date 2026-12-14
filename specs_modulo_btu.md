# Módulo BTU — Relevamiento de planillas y propuesta

> Estado: **propuesta para revisar** (13/12/2026). Nada implementado todavía.
> Fuente relevada: carpeta Drive `BTU` (`1bkPsSs7HIweYDoI3DAL0dZGyRVtzR8_A`).

---

## 1. Qué hay hoy en Drive

### 1.1 Estructura de carpetas

```
BTU/
├── CONTROL INFO BTU            ← planilla de control central (una hoja por año)
├── Consolidado BTUs            ← unión de todas las planillas (2025, ~1.160 filas)
├── Modelo BTU                  ← plantilla vacía para crear planillas nuevas
├── INDICACIONES PARA CERRAR SOLAPA 2024 Y ABRIR SOLAPA 2025   (instructivo de cierre de año)
├── Indicaciones para cambios para REP                         (instructivo de migración 2023→2024)
├── Mail auditoría BTU / MAIL BTUS 2025 / MAIL POR CERTIFICADOS (modelos de mail a las diócesis)
└── <EMAÚS>/  × ~50 carpetas (Añatuya, Esquel, Jujuy, …)
    ├── 0 - <EMAÚS> BTU 2024 - 2026     ← planilla del Emaús
    ├── Certificados 2024/   (un PDF/JPG por becado, nombrado "Cert Apellido Nombre")
    ├── Certificados 2025/
    └── Certificados 2026/
```

Ejemplo Esquel: 45 becados en 2026, 53 certificados en 2026, 54 en 2025, 45 en 2024.

### 1.2 Planilla de cada Emaús (`0 - <EMAÚS> BTU 2024 - 2026`)

Hojas: `2023` (formato viejo), `2024`, `2025`, `2026` y `Opciones` (listas desplegables).
En cada hoja anual el encabezado está en la fila 8 y hay un becado por fila desde la 9.

| Grupo | Columnas |
|---|---|
| Control interno | Nº, Observaciones (`ok`, `BAJA`, texto libre), Certificado del año (link o nombre del archivo) |
| Persona | Apellido y nombres, DNI, Sexo (F/M con "X"), Fecha de nacimiento, Edad (fórmula), ¿Percibe PROGRESAR? |
| Estudio | Institución, Nivel (Terciario/Universitario con "X"), Ámbito (Público/Privado con "X"), Carrera (lista de 261), Duración, Año en que empezó la carrera, Año de la carrera que cursa |
| Beca | Año en que empezó a cobrar, Mes en que empezó a cobrar (si no es febrero), Mes en que dejó de cobrar, Motivo de baja (lista de 18), ¿Sigue cobrando el año siguiente? |
| **Nuevo en 2026** | ¿A qué Espacio Educativo pertenece?, ¿Con qué componente del Plan Emaús está vinculado? (ROL, Mochilero, Proyecto de Vida, Itinerancia, Promotor, Capacitador, Apoyo Escolar, ninguno) |
| Pagos | Febrero a diciembre: monto cobrado en cada mes (20.000 en 2024, 30.000 en 2025, 40.000 en 2026); **celda roja = no cobró ese mes** |

### 1.3 Planillas centrales

- **CONTROL INFO BTU**: una fila por diócesis y año con cantidad de BTU (cupo), certificados adeudados, estado de los certificados, estado del Excel ("COMPLETO", "falta información"), hasta qué mes se pagó y observaciones. En 2024 también registraba quién hizo el control de pagos y el traspaso de año (Moni, Mati, Yani).
- **Consolidado BTUs**: une todas las planillas en una sola tabla normalizada (Emaús, sexo y nivel como texto, columna *Rama* calculada y *Activo* Sí/No). Hoy se arma a mano o con script.

### 1.4 Procesos manuales que reemplazaría el módulo

1. **Alta, baja y reemplazo**: cuando alguien se da de baja en el mes N, otro tiene que empezar en el mes N para no perder el cupo. Hoy se revisa a ojo que haya la misma cantidad de "meses de fin" que de "meses de inicio".
2. **Registro de pagos**: se carga el monto mes por mes y se pinta de rojo lo no cobrado.
3. **Pedido de certificados**: se manda un mail a cada diócesis, que sube un archivo por becado y pega el link en la planilla. Después se cuentan los faltantes.
4. **Cierre de año**: hay un instructivo de unos 15 pasos (pintar de celeste a quienes cobraron en diciembre, copiar la hoja, borrar a los que no siguen, limpiar pagos y certificados, sumar 1 al año de cursada, pintar de verde lo que hay que actualizar, numerar y anotar el cupo en CONTROL INFO).
5. **Control y consolidado**: se cruzan el control y el consolidado y aparecen diferencias.

### 1.5 Problemas de calidad detectados

- **Diferencias entre el control y el consolidado 2025**: Concordia tiene 5 becados de más, Jujuy 2 de más, La Quiaca 30 de menos (no estaba en el consolidado), La Rioja 14 de menos, etc. Casi siempre falta cargar un motivo de baja.
- **Datos contradictorios en la misma fila**: Observaciones dice "BAJA" pero "Continúa" dice "Sí", o hay pagos completos sin motivo de baja (ej. Esquel 2026, fila 19).
- **Nombres que no coinciden**: el mismo Emaús aparece escrito de varias formas ("Iguazú" / "Puerto Iguazú", "Concepción (Gchú)" / "Concepción del Uruguay", "La Quiaca (Hca)"). Los Espacios Educativos se escriben a mano en la hoja Opciones y hay errores de tipeo ("San Cateyano").
- **Formatos mezclados**: DNI guardado como número decimal, a veces vacío. Fechas, sexo y nivel marcados con "X" o "x". En la columna de certificado hay a veces un link y a veces solo el nombre del archivo.
- **Becados con dos carreras o que cambiaron de carrera**: hoy se resuelve con texto libre (Corrientes 2024).
- **Se pierden datos**: cada año empieza en una hoja nueva y lo que no se copia queda solo en la hoja anterior.

### 1.6 Lo que ya existe en la plataforma

- Las tablas `btu_becario` y `btu_becario_mes` (migración 020) se llenan con `scripts/scraper_btu_becarios.py`, que se corre a mano y lee estas mismas planillas. Guardan una fila por DNI y año, y los meses como texto.
- `control_relevamiento.btu_actual` se llena desde la planilla de control con `sync_btu_bf.py` y se compara con el BTU relevado en Control y Tablero.
- La solapa BTU del Tablero muestra datos agregados.
- Los roles actuales son `atl`, `responsable`, `admin` y `tablero`. El botón Admin se oculta por rol en `frontend/js/session.js`.

---

## 2. Propuesta

### 2.1 Idea central

La plataforma pasa a ser **la fuente de verdad** de las BTU: las planillas por Emaús y CONTROL INFO BTU dejan de usarse después de una importación inicial. Lo que hoy es una hoja por año pasa a ser **una beca por becado y por año**, con su historial. Así el cierre de año, el control de cupos y el consolidado se calculan solos.

### 2.2 Modelo de datos

```
btu_becario            (la persona; se carga una sola vez)
  id, dni (único), apellido, nombres, sexo, fecha_nacimiento, telefono?, email?

btu_beca               (una por becado, Emaús y año; reemplaza la "fila de la hoja anual")
  id, becario_id, emaus_id, anio,
  institucion, nivel (terciario/universitario), ambito (publico/privado),
  carrera_id, duracion_carrera, anio_inicio_carrera, anio_cursada,
  anio_inicio_beca, percibe_progresar,
  espacio_educativo_id (FK a la tabla de EE existente), componente_plan,
  mes_inicio (2..12), mes_fin (2..12, null si sigue activa),
  estado: activa | baja | egresada | finalizada_anio,
  motivo_baja_id, continua_anio_siguiente, observaciones,
  reemplaza_a_beca_id (para registrar el reemplazo dentro del cupo)

btu_pago               (un registro por beca y mes)
  beca_id, mes (2..12), monto, pagado (sí/no), fecha_registro, usuario_id

btu_certificado
  beca_id, tipo (alumno regular / otro), archivo (link Drive o S3),
  estado: pendiente | presentado | aprobado | rechazado, fecha, observacion

btu_cupo               (reemplaza la columna "CANT. BTU" de CONTROL INFO)
  emaus_id, anio, cupo, monto_mensual

btu_control_emaus      (lo que no se puede calcular solo)
  emaus_id, anio, pagos_hasta_mes, observaciones, actualizado_por, actualizado_en

Catálogos: btu_motivo_baja (18), btu_carrera (261 + rama), componentes del Plan.
btu_historial: quién cambió qué y cuándo (alta, baja, edición, pago, certificado).
```

Las tablas `btu_becario` y `btu_becario_mes` que llena el scraper se migran a este esquema y la solapa BTU del Tablero pasa a leer de las tablas nuevas. `control_relevamiento.btu_actual` se calcula directo desde `btu_beca` y deja de depender de la planilla de control.

### 2.3 Pantallas

**Navegación**: un botón **BTU** antes de Control.

1. **Resumen** (reemplaza CONTROL INFO BTU): una fila por Emaús con cupo, activos, diferencia (cupo − activos), certificados faltantes, becas con datos incompletos, último mes pagado y observaciones. Tiene filtro por año y región, y al hacer clic en un Emaús se abre su listado. Las diferencias se marcan con un ícono, no con colores de celda (según el criterio de diseño ya acordado).
2. **Becados de un Emaús en un año** (reemplaza la hoja anual):
   - Tabla con nombre, DNI, carrera, año de cursada, estado, certificado (✓ / falta) y una grilla febrero→diciembre de pagos (✓ pagado, ✗ no cobró, vacío si todavía no corresponde).
   - Filtros por estado (activos, bajas, todos) y por datos incompletos.
   - Acciones: **Alta**, **Editar**, **Dar de baja**, **Registrar pago del mes** (en bloque para todos los activos, con la opción de destildar excepciones).
3. **Alta**: se busca primero por DNI. Si la persona ya fue becada, se traen sus datos y se crea solo la beca del año. Validaciones: el DNI no puede estar activo en otro Emaús ese año, se avisa si se supera el cupo, el año de cursada no puede superar la duración de la carrera y los campos obligatorios se marcan.
4. **Baja**: se pide motivo (lista) y mes de fin. Al confirmar, la plataforma ofrece **dar de alta un reemplazo desde ese mes**. Esto reemplaza la regla de "compensar los meses de inicio y fin".
5. **Ficha del becado**: datos personales y todas sus becas por año (historia completa), pagos, certificados e historial de cambios.
6. **Certificados**: subir un archivo por beca o importar el link de Drive, marcarlo como aprobado o rechazado y ver la lista de faltantes por Emaús.
7. **Cierre de año** (reemplaza el instructivo): un botón "Abrir año 2027" que:
   - toma a quienes cobraron en diciembre y no tienen baja,
   - crea su beca 2027 con año de cursada +1, sin pagos ni certificado,
   - marca para revisar el PROGRESAR, el año de cursada y el EE (lo que hoy se pinta de verde),
   - copia el cupo del año anterior para que se pueda ajustar,
   - muestra una vista previa antes de confirmar.
8. **Exportar a Excel**: un consolidado por año con el mismo formato que "Consolidado BTUs", para quien lo necesite fuera de la plataforma.

### 2.4 Roles y accesos

| Rol | BTU | Control | Tablero | Admin |
|---|---|---|---|---|
| `admin` (Pato, Yani, Vicky) | ✓ todo | ✓ | ✓ | ✓ |
| **`btu` (nuevo, Matías)** | ✓ todo (alta, baja, edición, pagos, certificados, cierre de año) | ✗ | ✗ | ✗ |
| `responsable`, `atl`, `tablero` | ✗ (ver pregunta 1) | sin cambios | sin cambios | ✗ |

- Migración: `ALTER TABLE usuarios MODIFY rol ENUM('atl','responsable','admin','tablero','btu')`.
- Backend: router `/btu` con `require_rol("admin", "btu")`.
- Frontend: la página nueva `pages/btu.html` (con `env.js` antes de `api.js`). El usuario `btu` entra directo a esa página y se le ocultan Control, Tablero y Admin.
- El usuario de Matías se crea desde Admin una vez que exista el rol.

### 2.5 Importación inicial

1. Se reutiliza `scraper_btu_becarios.py`, ya adaptado, para leer las hojas 2024, 2025 y 2026 de las ~50 planillas.
2. Se normalizan los datos: DNI como texto, nombres de Emaús con los alias que ya existen, "X" convertidas a valores, celdas rojas a `pagado = no` y el EE escrito a mano asociado a la tabla de EE.
3. Se genera un **informe de inconsistencias** para corregir antes de dejar las planillas: sin DNI, DNI repetido, "BAJA" sin motivo, pagos después de la baja, diferencias con el cupo, etc.
4. Certificados: se importan los links o nombres de archivo de las carpetas `Certificados AAAA`.
5. Se carga `btu_cupo` desde CONTROL INFO BTU.
6. Las planillas quedan como archivo de solo lectura.

### 2.6 Fases sugeridas

| Fase | Contenido | Resultado |
|---|---|---|
| **1** | Rol `btu` + botón + modelo + importación + listado por Emaús/año + alta/baja/edición + ficha del becado | Matías ya puede gestionar las altas y bajas en la plataforma |
| **2** | Pagos por mes (en bloque) + certificados + Resumen (control) | Deja de usarse CONTROL INFO BTU |
| **3** | Cierre de año + exportar a Excel + historial + Tablero leyendo del módulo + baja del scraper | Desaparecen las planillas y los instructivos |

---

## 3. Decisiones tomadas (13/12/2026)

- **Quién carga los datos**: queda para más adelante. Por ahora el módulo lo usan solo los admin y Matías.
- **Pagos**: se registran cuando la diócesis rinde (llega una planilla con las firmas de beca entregada). En cada rendición se marcan los meses pagados por becado y se puede adjuntar la planilla firmada.
- **Certificados**: siguen guardándose en Drive. La plataforma guarda el link y el estado de cada certificado.
- **Usuario administrativo**: Matías Vargas, rol `btu`.
- **Prioridad**: estamos en el cierre de 2026. Algunos becados egresan y entran nuevos para 2027, así que el **cierre y la apertura de año** pasan a la fase 1.

## 4. Preguntas abiertas

1. **¿Quién carga los datos?** Hoy las diócesis completan su planilla y suben los certificados. Con el módulo, ¿lo carga todo el equipo central (admin + Matías), o más adelante los referentes de cada Emaús cargan sus becados y certificados? Esto cambia los permisos y cómo se piden los certificados.
2. **Pagos**: ¿qué se registra exactamente? ¿El monto que Cáritas Nacional transfiere a la diócesis por becado y mes, o lo que la diócesis confirma que pagó al becado? ¿El monto es único por año para todos, o puede variar por Emaús o becado? ¿"Pago hasta agosto" significa rendido o transferido?
3. **Certificados**: ¿seguimos guardándolos en Drive (la plataforma sube el archivo a la carpeta del Emaús y se mantiene la estructura actual) o pasan a guardarse en la plataforma (S3)? Recomiendo Drive, para no romper la costumbre de las diócesis ni el acceso de quienes revisan las carpetas.
4. **Cupo**: ¿el cupo de cada Emaús es la "CANT. BTU" de CONTROL INFO? ¿Se puede superar en forma transitoria (por ejemplo, en un reemplazo a mitad de mes)?
5. **Historia**: ¿importamos también 2023 (formato viejo) o empezamos desde 2024?
6. **Becados con dos carreras**: ¿cobran una sola beca? Propongo una beca con una carrera principal y una observación.
7. **Datos de Matías**: nombre, apellido y email para crear el usuario.
