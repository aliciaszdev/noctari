# Cobertura funcional · 01C.3B.1A

El encargo cita ST-001 a ST-053 sin incluir un índice que asocie cada ID con una descripción. Esta matriz asigna los IDs por orden temático del encargo para seguir la revisión. «Parcial» indica que solo funciona el alcance de la última columna. «Pendiente» indica que la función indicada carece de una implementación operativa.

| Requisito | Función | Estado | Alcance comprobable |
|---|---|---|---|
| ST-001 | Navegación por grupos | Implementado | Menú desplegable persistente y enlaces de categoría. |
| ST-002 | Consulta de ficha | Implementado | Consulta con datos rotulados, procedencia y relaciones. |
| ST-003 | Edición directa | Implementado | Editar abre el formulario y guarda una copia versionada. |
| ST-004 | Revisión avanzada | Implementado | Expediente y visor siguen disponibles aparte. |
| ST-005 | Catálogos especializados | Parcial | Columnas por categoría principal, tres procedencias, búsqueda y página configurable. Quedan filtros reglamentarios por categoría y más proyecciones canónicas. |
| ST-006 | Contadores | Implementado | Totales de la misma consulta que genera la página. |
| ST-007 | Clasificación documental | Parcial | Encabezados y restos de espacios de conjuro se separan de los rasgos navegables. Queda reconciliar todas las progresiones y fragmentos. |
| ST-008 | Agrupación de identidad | Parcial | Fichas con expedientes vinculados. Queda resolver ambigüedades con evidencia. |
| ST-009 | Crear desde cero | Implementado | Borrador por categoría con identificador generado. |
| ST-010 | Guardar y cancelar | Implementado | Aviso al salir con cambios y conservación de borradores. |
| ST-011 | Reutilizar estructuras reglamentarias | Parcial | Fórmula, medida, daño, requisitos y progresión tipados. Faltan áreas complejas, recargas y escalados declarativos completos. |
| ST-012 | Componentes múltiples | Implementado | Elementos con ID, término, tipo y modo de aplicación. |
| ST-013 | Editor visual de efectos | Parcial | Alta, edición, orden, duplicación y previsualización. Los efectos especiales quedan documentados. |
| ST-014 | Normalización de dados y unidades | Implementado | Coincidencia de gramática específica y cotejos puntuales con página. |
| ST-015 | OCR de nombres y guiones | Parcial | Cinco rótulos cotejados con sus páginas. Falta cobertura general de alteraciones y guiones. |
| ST-016 | Correcciones por lotes | Parcial | Previsualización, confianza y transacción privada repetible. El deshacer se realiza por borrador. |
| ST-017 | Armas | Parcial | Tipología, economía, propiedades, daños y vínculos. Quedan restricciones estructuradas de munición, condiciones y magia avanzada. |
| ST-018 | Armaduras y escudos | Parcial | CA, Destreza, Fuerza, Sigilo, peso y precio. Cobertura documental de CA y competencias por verificar. |
| ST-019 | Conjuros | Parcial | Pestañas de lanzamiento, objetivos, efectos, escalado y acceso. Parte de las condiciones y efectos queda como documentación. |
| ST-020 | Criaturas | Parcial | Estadísticas, rasgos, acciones, reacciones, defensas y equipamiento. Faltan velocidades estructuradas y mecánicas avanzadas. |
| ST-021 | Clases y subclases | Parcial | Formulario, vínculos y progresión del 1 al 20 con usos ilimitados. Quedan las reconstrucciones y opciones específicas por clase. |
| ST-022 | Formularios progresivos | Parcial | Campos comunes y especializaciones de tablas y objetos mágicos. Las demás categorías conservan un formulario básico. |
| ST-023 | Biblioteca de términos tipados | Parcial | Dados, características, tipos de daño, monedas, medidas, propiedades y selecciones canónicas. Faltan más repertorios y su extensión local. |
| ST-024 | Competencias | Parcial | Vínculos por categoría y tipo. La deducción completa de competencias heredadas y elecciones sigue pendiente. |
| ST-025 | Relaciones desde fichas | Implementado | Vínculo versionado desde el formulario, visible desde ambos lados. |
| ST-026 | Edición avanzada de vínculos | Parcial | Altas, requisitos básicos, archivo, restauración e historial. Quedan restricciones complejas y más filtros. |
| ST-027 | Requisitos | Parcial | Selección de entidad, operadores, grupo y mínimos. Faltan grupos anidados y evaluación. |
| ST-028 | Acceso a conjuros | Parcial | Modos, nivel, usos, procedencia y recurso. Queda completar listas contrastadas y reglas específicas de multiclase. |
| ST-029 | Identidad bilingüe | Implementado | Nombres ES/EN y búsqueda sin duplicar la ficha privada. |
| ST-030 | Textos traducidos | Parcial | Descripciones, resúmenes, aliases y estado para la ficha. Quedan traducciones por componente. |
| ST-031 | Procedencia, estado y caducidad | Parcial | Fuente y huella de descripción vinculada para detectar cambios. Queda comparación editorial completa de propuestas. |
| ST-032 | Lotes de traducción | Parcial | Coincidencias exactas de glosario, con revisión y protección de estados. |
| ST-033 | Traducción automática de prosa | Pendiente | El lote actual reutiliza equivalencias locales. No hay un modelo de traducción de descripciones. |
| ST-034 | Glosario contextual | Parcial | Equivalencias editables y versionadas. Queda el análisis de impacto de un cambio de término. |
| ST-035 | Centro de traducciones | Parcial | Denominadores separados y propuestas de glosario. Queda el inventario de descripciones canónicas y conflictos. |
| ST-036 | Preferencias de idiomas | Parcial | Interfaz española y consulta bilingüe. Quedan ajustes separados para interfaz, máster y pantalla pública. |
| ST-037 | PDF opcional y evidencia | Parcial | Panel opcional con ancho, zoom, página y resaltado. Faltan recortes y comparación visual simultánea. |
| ST-038 | Fidelidad frente a coherencia | Implementado | Confirmar lectura deja abierta la incompatibilidad de característica. |
| ST-039 | Acciones de resolución | Parcial | Corrección directa de característica, estados, reapertura y deshacer. Otros campos necesitan flujos propios. |
| ST-040 | Modificadores derivados | Implementado | Cálculo de característica visible, conserva la observación y evita extrapolar otras estadísticas. |
| ST-041 | Validación después de guardar | Parcial | Perfil y relaciones validados localmente. Falta propagación por todos los tipos de dependencia. |
| ST-042 | Aprobación local | Parcial | Aprobación y rechazo personal con controles. Quedan aprobación documental general y aprobación de lotes. |
| ST-043 | Preparación editorial | Parcial | Puerta de calidad y auditoría documental expuestas. Falta manifiesto transaccional de futura publicación. |
| ST-044 | Versiones y restauración | Implementado | Historial de ficha y decisión, comparación y nueva versión al restaurar. |
| ST-045 | Dependencias y retirada | Parcial | Bloqueos de vínculos y requisitos, archivo y eliminación personal confirmada. Quedan referencias de todos los modelos futuros. |
| ST-046 | Dashboard | Parcial | Accesos funcionales, bloqueos y últimos cambios. Queda denominador independiente por categoría. |
| ST-047 | Ayuda y accesibilidad | Parcial | Guía opcional, foco y navegador móvil verificados; queda revisión completa con lector de pantalla. |
| ST-048 | Auditoría integrada | Parcial | Rápida y completa documental, progreso y cancelación heredados. La verificación de entrega de Studio se ejecuta aparte. |
| ST-049 | Rendimiento | Implementado | Resultados paginados y mediciones reales de operaciones del editor. |
| ST-050 | Regresiones | Parcial | Pruebas de API, SQLite y navegador. Quedan escenarios de criatura, clase y efectos avanzados con cobertura integral. |
| ST-051 | Conservación y migración | Implementado | Copias, migración privada transaccional, reversión en copia y cotejo de filas. |
| ST-052 | Entregables y estado | Implementado | Guía, informes, capturas locales, pruebas y esta matriz. |
| ST-053 | Protección de fase y datos | Implementado | El catálogo sigue consultándose en solo lectura. La incorporación requiere su propia autorización. |
