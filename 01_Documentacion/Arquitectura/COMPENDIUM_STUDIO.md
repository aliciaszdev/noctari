# Arquitectura de Compendium Studio

El esquema privado actual es 003. El historial de trabajo añade `effective_version` mediante una migración aditiva. Cada versión se vincula a la revisión documental, referencia estable y edición. Studio valida la versión actual dentro de una transacción de escritura, compone los valores de trabajo para lectura y conserva la procedencia original. Una variante personal puede resolver la base de trabajo actual y fija su versión al guardar. El historial de la variante sigue consultando ese punto fijado. El SQLite del compendio se abre en lectura.

Studio usa un servidor HTTP local de Python, formularios web y SQLite. Se inicia desde Windows y se opera en un navegador de escritorio. Los scripts, estilos, iconos, archivos y datos se sirven desde la máquina local. La futura interfaz de dirección de partidas tendrá su propia entrada.

| Capa | Responsabilidad |
|---|---|
| Interfaz web | Panel general, catálogo, expedientes, formularios, relaciones, auditorías y preparación |
| Servicio de aplicación | Operaciones HTTP cerradas, control de sesión, validación y coordinación de lectura y escritura |
| Catálogo | Conexiones SQLite en modo lectura con consultas parametrizadas, paginación y proyecciones canónicas |
| Revisión y edición | SQLite privado para propuestas, decisiones e historial de borradores y vínculos |
| Auditoría | Resultados locales del Auditor, ejecución en segundo plano y verificación de conservación |
| Fuentes | Render de la página local con PyMuPDF tras comprobar el directorio, la huella y la página |

El catálogo lee las vistas canónicas y la revisión PDF elegida. SQLite se abre con modo de solo lectura y activa la protección de consultas. La interfaz recibe proyecciones paginadas. Cada petición de evidencia se acota al candidato y al campo. La caché conserva un número reducido de páginas renderizadas, bajo la huella del ejemplar. Un PDF cambiado exige seleccionar o reconstruir su revisión.

El esquema 001 inició el SQLite privado de Studio. Las migraciones 001–006 del compendio pertenecen a su propio archivo. Los borradores tienen un ID estable y una secuencia de versiones con fecha, motivo y estado. Una restauración crea una versión nueva con los valores anteriores. La eliminación definitiva se restringe a un borrador de Studio ya descartado, sin referencias históricas, con una confirmación específica. Se conserva un evento de retirada.

Las decisiones son apéndices vinculados a revisión, candidato, huella, campo y referencia. El editor verifica la última decisión o versión al guardar. Una operación interrumpida retrocede dentro de SQLite. La gravedad original y la aptitud de una auditoría histórica conservan sus propios valores. El servidor escucha en loopback y exige origen y token de la sesión local para las escrituras. La API ofrece acciones de aplicación y carece de una ruta de SQL o de publicación.

## Relaciones y requisitos

Los vínculos de Studio apuntan a identidades canónicas, candidatos de una revisión o IDs de borrador. Cada tipo valida las categorías de ambos extremos. La dirección inversa es una consulta a la misma relación. La vista canónica conserva el tipo y localizador de los enlaces existentes y pagina también las listas amplias. Los modos de acceso distinguen lista de aprendizaje, conocimiento, preparación, acceso permanente, concesión, opción, uso de objeto, lanzamiento sin espacios y recursos. Los niveles, usos, restricciones y procedencia se guardan como condiciones documentales.

La separación se apoya en identificar el compendio, la revisión documental y la versión de su registro sin depender del nombre. Un futuro catálogo de ejecución puede resolver los mismos IDs mediante un manifiesto de publicación aprobado. Una futura campaña debe registrar la versión concreta del compendio que usa, de manera independiente de borradores y cotejos.

## Auditoría y límites

En 01C.3B.1A, la biblioteca muestra fichas del compendio, expedientes y borradores privados en vistas paginadas. `editor.py` coordina las operaciones de ficha, los cotejos y el flujo de glosario. `profiles.py` valida el perfil privado. Los valores tipados se guardan bajo `fields.studio_profile` en la versión y los campos originales de una proyección documental conservan su propio valor. Un efecto usa un ID estable, tipo, modo, grupo alternativo y términos de dados, modificador fijo o característica. El texto que documenta una condición conserva su función de referencia para el futuro motor.

La migración privada 002 añade una tabla de glosario versionada y dos índices. Pasa por el mismo bloqueo de escritura que el resto de las operaciones. Una edición puede guardar la ficha y las relaciones nuevas en la misma transacción. Las decisiones vuelven a validar la versión base, el candidato, el campo y la huella. Una resolución privada no modifica el estado de la incidencia publicada en la revisión documental. Los datos de traducción y sus huellas se guardan junto a la versión que los originó.

El Auditor comunica cada control concluido. Studio muestra su estado y puede cancelar el proceso. Los informes publicados permanecen disponibles y las ejecuciones sin informe completo quedan fuera del selector. La auditoría desde Studio trabaja sin red. La verificación de entrega usa el repositorio oficial y genera un informe local separado.

El catálogo histórico y los índices de manual son fuentes distintas. Los conteos de la matriz de clases no acreditan listas completas o acceso reglamentario. La preparación editorial muestra la última evidencia de aptitud identificable para la revisión. Los borradores permanecen pendientes aunque una propuesta haga referencia a un expediente apto.

## Reconciliación de lectura y variantes

01C.3B.1B resuelve perfiles en lectura mediante `canonical_entity`, `canonical_record`, `canonical_label`, `canonical_relation`, `progression` y la revisión PDF elegida. Los adaptadores leen las formas originales y los deltas de Open5e. Cada campo conserva las versiones, las huellas, la página, el método y las alternativas. Un expediente puede aportar un valor propuesto cuando coincide la categoría y está enlazado a una versión activa de origen. Los encabezados vacíos solo aportan prosa o atributos cuando existe un ancla en la misma publicación. Las versiones retiradas tienen perfiles históricos separados.

Las reglas básicas compatibles comparten grupo de consulta. Las razas y criaturas separan las publicaciones locales y los expedientes marcados como revisión. Un cálculo o ensamblaje conserva la procedencia y el estado. Los vínculos se agrupan por extremos, dirección semántica, tipo, nivel y contexto. La presentación conserva los punteros a cada afirmación registrada y deja los destinos sin contexto en revisión.

Las configuraciones oficiales consultan `identity_configuration` y las familias registradas, además de las claves de objeto base de las variantes explícitas. Las variantes personales guardan una diferencia dispersa dentro de su versión privada. Los componentes persistentes se reconcilian por ID, lo que permite añadir, retirar y modificar uno sin copiar el resto. La consulta de trabajo resuelve la base compatible actual. La consulta histórica usa la versión de base guardada cuando existía un borrador de origen. El control de referencias acota el recorrido y detecta ciclos. La estructura vive dentro de `draft_version.data` y conserva el esquema privado 002.
