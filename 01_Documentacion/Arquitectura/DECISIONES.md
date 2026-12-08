# Decisiones de arquitectura

1. **SQLite local.** Reproduce instalaciones con un archivo, permite consultas desde DBeaver e incluye integridad referencial y FTS5. Se usan índices en niveles, desafíos, referencias inversas, versiones y eventos.
2. **Datos distribuidos por origen.** Los esquemas tipan los campos de consulta frecuente. Las estructuras específicas de cada fuente se preservan en JSON por versión. La evidencia apunta al campo y al localizador. Los desconocidos se conservan como nulos.
3. **Snapshots y transacciones por fuente.** Los manifiestos conservan los hashes de los originales. Las importaciones fallidas quedan en el historial y la versión previamente activa permanece consultable. Reconstruir usa una copia nueva verificada.
4. **D&D 2014 por procedencia.** 5e Bits se fija a su directorio 2014. Open5e se autoriza por documento y revisa cada entrada. El registro distingue el código, la licencia de los datos y el ámbito de uso.
5. **Información privada fuera de Git.** Los PDF y todo el SQLite compilado quedan locales con las extracciones y respaldos. Se conservan las atribuciones y el inventario bibliográfico público con el código.
6. **Extracción supervisable.** Se usa geometría de dos columnas, cabeceras, índices, páginas físicas e impresas y OCR donde la capa es escasa. Los casos compatibles se contrastan con los originales. Las discrepancias permanecen abiertas para la auditoría documental.
7. **Datos para el motor.** Los árboles declarativos, eventos y estados de implementación son distintos de la revisión. Los casos contrastados tienen alcance definido y conservan sus pendientes. El futuro motor queda fuera de esta fase.
8. **Versiones publicables.** Se trabaja en `develop`. Los cambios de publicación o integración de `main` se registrarán cuando se apruebe una versión estable.
9. **Enriquecimiento incremental.** La etapa 01B conserva los registros de la carga base. Reconcilia por identidad de origen y almacena componentes enlazados, datos históricos y localizadores. Las coincidencias de nombres ambiguas quedan pendientes.
10. **Cobertura por contraste independiente.** Los índices editoriales y las tablas de contenidos se comparan con los extractores del cuerpo del manual. Los totales no verificables permanecen desconocidos. La completitud técnica se evalúa dentro de cada versión disponible.
