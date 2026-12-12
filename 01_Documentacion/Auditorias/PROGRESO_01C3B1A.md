# Reanudación de Compendium Studio · 01C.3B.1A

La rama `fase/01c3b1a` parte de `4dc628aafb6acd61add3419205619b062f4f1b96`, comprobado contra GitHub. La revisión documental de partida es `5ba97ce8758d2d9265837ae96ab48184caadac8f686919e3b8ab2130f54102b1`.

| Bloque | Estado y evidencia | Próximo paso |
|---|---|---|
| Línea de partida | 81 pruebas superadas. Las copias consistentes y el manifiesto están en `05_Datos/Backups/01c3b1a/`. Ambas pasaron `integrity_check` y `foreign_key_check`. | Comparar el compendio y la copia privada con la línea de partida al entregar. |
| Cotejo inicial | Manual del Jugador, física 151, confirma los dados y el peso de la Alabarda. Monstruos del Multiverso, física 194, confirma Constitución 15 (+3). | Mantener la lectura impresa junto a la propuesta y diferenciar el ámbito de cada corrección. |
| A · Navegación | `web/index.html`, `web/app.js`, `web/editor.js`, `web/style.css`. Menú persistente y vistas separadas de consulta, edición y cotejo. | Ampliar la revisión de accesibilidad y preferencias de idioma. |
| B · Modelo | `profiles.py` y `workspace.py`. Términos de fórmula, medidas, componentes, modos y progresión. | Completar los esquemas de áreas, acciones y escalados declarativos. |
| C · Catálogos | `catalog.py` y `editor.py`. Búsqueda, procedencia, paginación y altas. Pruebas con Alabarda y Coraza. | Ampliar los filtros y contrastar más proyecciones canónicas. |
| D · Editores | `web/editor.js` y `test_studio_editor.py`. Formularios de arma, armadura, escudo, conjuro, criatura, clase, subclase, progresión y tabla. | Completar los campos de categorías y los escenarios integrales de criatura y clase. |
| E · Relaciones | `model.py`, `workspace.py` y `editor.py`. Vínculo único en ambas direcciones, controles de dependencias y acceso a conjuros probado en Chrome. | Modelar la deducción completa de competencias y prerrequisitos compuestos. |
| F · Traducciones | `migrations/002_editor.sql`, `editor.py` y `web/editor.js`. Glosario, cobertura y lote por coincidencia exacta. | Evaluar un modelo local de traducción de prosa y un inventario bilingüe de descripciones. |
| G · Cotejo | `profiles.py` y `editor.py`. Distinción de lectura y corrección, corrección privada del Mirmidón y deshacer comprobados. | Generalizar resoluciones de otros campos y preparar reversión de lotes. |
| H · Seguridad | `server.py`, `workspace.py` y migraciones privadas 002. Borradores y relaciones versionados. Reversión del esquema probada en copia. | Extender los bloqueos a los nuevos tipos de dependencia que se incorporen. |
| I · Evidencia | `verify_editor.py`, `studio_browser_01c3b1a.py` y matriz funcional. Chrome aislado, auditoría completa y comprobación de conservación separada. | Revisión del propietario, con la matriz de pendientes como punto de reanudación. |

Las pruebas con escrituras se ejecutan en una copia desechable del espacio privado. El compendio se abre en solo lectura.

La auditoría documental repite `SEM-002`, `B-CMP-003` y `01C3A-REG-02` del informe anterior. Los dos primeros recogen los bloqueos documentales y su historia. El control de Catapulta sigue señalando el orden de «línea recta» en la extracción.
