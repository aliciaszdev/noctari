# Compendium Studio · gestión de fichas

## Inicio desde Windows

Desde la raíz de Noctari, con el entorno de Python 3.11 instalado, ejecuta:

~~~powershell
& .\.venv\Scripts\python.exe -X utf8 .\06_Aplicacion\studio.py
~~~

Abre [Compendium Studio](http://127.0.0.1:8765/). Detén la sesión con **Ctrl+C**. Si otro Studio sigue usando el puerto, detén esa instancia o usa `--port 8766`. El comando abre el espacio privado habitual. `--workspace 'ruta\a\una-copia.sqlite'` permite trabajar sobre otra base.

## Primeros pasos

1. Abre un grupo del menú y elige una categoría. **Buscar fichas** busca por nombre en español o en inglés. Usa **Compendio**, **En revisión documental** y **Borradores locales** para elegir la procedencia.
2. Desde una ficha, pulsa **Editar**. Puedes guardar cambios incompletos y consultar los avisos al volver a la ficha. Para crear contenido personal, pulsa **Nueva ficha** o el botón de la categoría.
3. En **Daño y efectos**, añade un componente por cada tipo de daño. Cada componente admite varios términos. Para un arma versátil, marca la segunda fórmula como **Alternativo** y ponle un grupo como «Empuñadura». La ficha muestra las alternativas por separado.
4. En **Acceso y requisitos** o **Requisitos y relaciones**, selecciona el tipo de vínculo y busca la otra ficha. Vincula y guarda. La misma relación aparece en las dos fichas.
5. Usa **Traducciones** para editar nombres alternativos y descripciones. El centro de traducciones calcula cobertura de nombres por separado y permite aplicar propuestas exactas del glosario local. Los estados de traducción y sus fuentes se guardan en la versión privada.
6. Desde **Cotejar ficha**, abre el PDF y elige la acción. Confirmar una lectura conserva abierta una contradicción. En discrepancias de puntuación y modificador, una corrección con referencia crea o actualiza una propuesta privada. **Deshacer decisión** recupera el valor previo si el campo admite la restauración.
7. El historial conserva versiones. **Archivar** retira una ficha de trabajo y **Restaurar** crea una versión nueva con contenido anterior. La eliminación definitiva exige haber descartado contenido personal, carecer de referencias y confirmar la operación.

La Alabarda muestra la proyección cotejada con el Manual del Jugador, página física 151, impresa 149. Coraza y Breastplate se buscan desde Armaduras. Sus referencias de competencia se conservan como identidades separadas. La normalización de nombres mantiene el original, la página y el tipo de registro. Un encabezado corregido sigue siendo un encabezado.

## Copia y reversión del esquema privado

La migración 002 se ejecuta en una transacción. Conserva las cinco tablas anteriores y añade versiones de glosario e índices. Las copias iniciales están en `05_Datos/Backups/01c3b1a/`. El manifiesto de esa carpeta registra tamaños, huellas y controles.

Para abrir el espacio privado con la versión anterior de Studio, usa una copia nueva de la base migrada. Ejecuta sobre esa copia `migrations/002_editor_down.sql` dentro de una transacción mediante SQLite y pásala a la versión anterior con `--workspace`. La reversión conserva la tabla de glosario y los campos de las versiones. Al abrir la copia de nuevo con 01C.3B.1A, la migración recompone la vista y los índices.

## Pruebas y auditoría

~~~powershell
& .\.venv\Scripts\python.exe -X utf8 -m unittest discover -s 07_Pruebas
& .\.venv\Scripts\python.exe -X utf8 07_Pruebas\studio_browser_01c3b1a.py
~~~

La segunda prueba usa Chrome instalado, una base temporal a partir del respaldo y un perfil de navegador aislado. Puedes indicar otro ejecutable con `--chrome`. Las capturas y resultados quedan en `05_Datos/Informes/Privados/01c3b1a/navegador/`.

El informe de auditoría se genera desde `06_Aplicacion` con `& ..\.venv\Scripts\python.exe -X utf8 -m CompendiumStudio.verify_editor`. Pasa el JSON de Noctari Auditor completo con `--documentary`, el JSON documental anterior con `--previous` y el SHA comprobado en GitHub con `--remote-sha`. La [matriz de requisitos](MATRIZ_01C3B1A.md) recoge el estado de cada función y el [registro de reanudación](PROGRESO_01C3B1A.md) delimita el siguiente trabajo.
