# Compendium Studio · Corrección de A y bloques B y D

## Inicio y edición

Desde la raíz del repositorio, ejecuta `& .\.venv\Scripts\python.exe -X utf8 .\06_Aplicacion\studio.py --no-browser` y abre [Compendium Studio](http://127.0.0.1:8765/).

En una ficha, usa **Editar** y **Guardar cambios**. Studio conserva una versión privada asociada a la identidad, revisión y edición. **Historial** permite comparar y restaurar valores. Las relaciones usan la misma identidad y las variantes personales mantienen sus campos propios al resolver la base vigente. Las configuraciones reglamentarias se consultan desde su arma o equipo base. Desde ellas puedes crear una variante personal.

El Inquisidor drow tenía una propuesta histórica de cotejo en el SQLite privado. Su candidato sí tiene un vínculo documental con la identidad publicada. **Editar** abre esa identidad y **Historial → Propuestas anteriores** permite comparar las versiones antiguas y recuperar campos seleccionados que no presentan conflicto. La ficha de origen y su contradicción en Fuerza siguen disponibles en **Fuentes**. El guardado del nombre y otros datos de trabajo conserva la incidencia crítica. El sistema continúa sin publicar cambios en el compendio.

Los candidatos con perfil documental reconocido tienen su propia referencia de trabajo. Los fragmentos y las identidades ambiguas se mantienen en el expediente. Homebrew y variantes guardan sus nuevas versiones sobre sus referencias existentes.

## ES | EN

El selector de cabecera cambia de idioma sin abandonar la ficha, desplazar al usuario a otra pestaña ni desmontar el formulario. La preferencia se guarda en el navegador. En **Traducciones** se comparan los dos idiomas, se editan los textos y se consultan los grupos de componentes documentados. Desde esa vista puedes mostrar ambos nombres y ocultar los avisos de traducción pendiente. Los textos disponibles en un solo idioma se pueden seguir leyendo y conservan la procedencia.

El glosario permite registrar equivalencias por contexto y previsualizar coincidencias de identidad y de Homebrew. Las propuestas léxicas se revisan de forma explícita. Los dados, los valores fijos y los modificadores de característica usan campos tipados y etiquetas de cada idioma. Expresiones ajenas a esa gramática conservan la lectura de la fuente.

El motor opcional para prosa usa un paquete local de Argos Translate por sentido de traducción y desactiva la segmentación que pueda requerir modelos adicionales. La vista previa se revisa antes de guardar. La instalación probada carece de Argos y de modelos de traducción. Para habilitarlo hacen falta la biblioteca compatible con el entorno Python de Studio y los paquetes ES → EN o EN → ES ya instalados localmente. La calidad depende del modelo y de la longitud del segmento. Los nombres, los términos técnicos y las reglas necesitan revisión humana. [Configuración oficial de Argos Translate](https://argos-translate.readthedocs.io/en/latest/source/settings.html)

## Matriz de requisitos

| Bloque | Comprobación | Evidencia y alcance |
|---|---|---|
| A | Inquisidor drow y recuperación histórica | Referencia canónica, conservación del caso crítico, previsualización, selección de campos y rechazo de escrituras desactualizadas. |
| B | Editor y lectura en todas las categorías | Prueba de guardado y lectura del original en las 50 categorías con fichas canónicas. Formularios tipados según los campos representables, expedientes y fuentes separados. Los formatos documentales que aún carecen de modelo conservan su lectura. |
| B | Candidatos, variantes, Homebrew y relaciones | Edición privada por referencia estable. Pruebas sobre candidato reconocido, variante que sigue la base, Homebrew y relaciones bidireccionales. |
| D | Interfaz, navegación e idiomas | Catálogo central ES/EN, selector persistente y cambio de idioma con formulario pendiente. La cobertura de cadenas literales se mide aparte de los textos dinámicos y del contenido. |
| D | Traducciones y procedencia | Comparación bilingüe, edición, filtros de tipo y estado y glosario con impacto. Los grupos de componentes se miden por campo observado. El inventario distingue falta de traducción, falta de datos y candidatos a discrepancia. |
| D | Fórmulas y relaciones | Dados, números y modificadores de característica tipados. Las relaciones conservan identificadores y presentan los nombres documentados disponibles. |
| D | Traducción automática | Vista previa opcional de nombres, descripciones y texto de acciones y rasgos estructurados con idioma de origen identificado. Sin modelo en esta instalación, la validación real de traducción automática queda pendiente. |
| Revisión | Integridad y protección | Compendio de solo lectura, historial privado conservado, respaldos locales y auditoría documental. Las capturas, textos, resultados nominales y bases quedan fuera de Git. |

## Evidencia local

Los informes se guardan en `05_Datos/Informes/Privados/01c3b2a/bd/`. El respaldo previo y sus huellas están en `05_Datos/Backups/01c3b2a-bd/`.

| Archivo | Contenido |
|---|---|
| `COBERTURA_LINGUISTICA.json` y `.html` | Denominadores por categoría, disponibilidad de los campos, licencias y ediciones registradas. |
| `DISCREPANCIAS_BILINGUES.json` | Textos ausentes, grupos sin lectura bilingüe, coincidencias de nombre candidatas a revisión y divergencias mecánicas observadas. |
| `PERFILES_INCOMPLETOS.json` y `RUTAS_EDICION.json` | Identidades parciales y comprobación de guardado por categoría. |
| `COBERTURA_INTERFAZ.json` | Cadenas literales observadas en los constructores comunes de UI y cobertura del catálogo inglés. |
| `INTEGRIDAD_01C3B2A_BD.json` | Integridad SQLite, huellas y comparación exacta de las tablas privadas previas. |
| `navegador/NAVEGADOR_01C3B2A_BD.json` | Evidencia de Chrome y capturas locales. |

Para regenerar el inventario desde la raíz en PowerShell:

```powershell
$env:PYTHONPATH = '06_Aplicacion'
& .\.venv\Scripts\python.exe -X utf8 -m CompendiumStudio.localization
& .\.venv\Scripts\python.exe -X utf8 -m unittest discover -s 07_Pruebas
& .\.venv\Scripts\python.exe -X utf8 07_Pruebas/studio_browser_01c3b2a_bd.py
```

La suite documental existente se ejecuta con `& .\.venv\Scripts\python.exe -X utf8 05_Datos/Auditoria/audit.py --phase 01C3A --mode full --offline`. El dictamen documental conserva los mismos fallos que las ejecuciones anteriores sobre esta revisión. La edición y la localización privadas no autorizan la incorporación.

## Reanudación

El propietario puede revisar esta entrega en `fase/01c3b2a`. El bloque C utilizará el informe bilingüe para priorizar recuperaciones de contenido y cotejar discrepancias. El bloque E depende de los perfiles, requisitos y elecciones acreditados. El bloque F reúne la aceptación global y la evidencia final. Todos requieren aprobación expresa antes de iniciarse. [Plan de reanudación](PROGRESO_01C3B2A_BD.md)
