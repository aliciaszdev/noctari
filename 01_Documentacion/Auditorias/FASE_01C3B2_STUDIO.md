# 01C.3B.2 · Catálogo editorial y fichas de Studio

La rama `fase/01c3b2` utiliza la revisión local `5ba97ce8758d`. La biblioteca reúne identidades activas, propuestas documentales con evidencia y trabajo privado. El selector **Estado editorial** incluye los expedientes, las incidencias, las fichas archivadas y las variantes. Las propuestas abren una ficha de trabajo con acceso al ejemplar y su identificación permanece separada de la identidad activa.

## Uso y comprobación

Desde la raíz, en PowerShell.

```powershell
& .\.venv\Scripts\python.exe -X utf8 06_Aplicacion/studio.py
& .\.venv\Scripts\python.exe -X utf8 -m unittest discover -s 07_Pruebas
& .\.venv\Scripts\python.exe -X utf8 07_Pruebas/studio_browser_01c3b2.py
& .\.venv\Scripts\python.exe -X utf8 05_Datos/Auditoria/audit.py --phase 01C3A --mode full --run-tests --offline --adjudications 05_Datos/Informes/Privados/01c3a/cotejos_demostracion.json
```

La aplicación responde en [127.0.0.1:8765](http://127.0.0.1:8765/). Abre **Personajes → Clases → Explorador** y prueba Progresión, Rasgos, Subclases y Conjuros. Cada pestaña tiene un enlace. El panel de un rasgo conserva la ficha de origen y el formulario contextual conserva los cambios al cambiar de pestaña. **Fuentes** abre el cotejo y **Historial** muestra las versiones privadas.

Los informes y las capturas se generan en `05_Datos/Informes/Privados/01c3b2/`. El módulo `CompendiumStudio.audit_editorial` recibe `--documentary <audit.json>` y `--remote-sha <SHA>`. Usa la referencia de 01C.3B.1B y las copias de `05_Datos/Backups/01c3b2/`. Guarda un punto de reanudación ligado a la huella de los datos y adaptadores.

## Cobertura e incidencias

El inventario toma observaciones de índices y listados ajenos a la extracción de perfiles. El cotejo visual del índice PHB acreditó los 12 encabezados principales de clases y los 9 de razas. Los recuentos de perfiles, propuestas y componentes se miden por separado. Los demás denominadores permanecen desconocidos cuando falta un índice exhaustivo verificable.

Catapulta conserva el orden «recta línea» observado en la página física 152 de Xanathar. La página siguiente contiene la continuación del conjuro. El fallo heredado incluye una expectativa con las palabras en orden inverso y una extracción con cláusulas intercaladas. El cotejo queda en la carpeta privada y el control congelado conserva su resultado.

El cotejo de las páginas físicas 104, 194, 248 y 272 de MPMM confirmó los cinco pares de característica y modificador del ejemplar español. El adaptador inglés publicó valores corregidos y atribuyó la comunicación a Wizards of the Coast. Sigue pendiente acreditar su aplicación al ejemplar español. Las propuestas reglamentarias conservan el bloqueo de la revisión. [Producto de Wizards](https://wpn.wizards.com/es/products/mordenkainen-presents-monsters-of-the-multiverse) · [Correcciones de la adaptación inglesa](https://www.fantasygrounds.com/forums/printthread.php?page=5&pp=40&t=72042)

## Fuentes y traducciones

Los informes registran versión, edición, licencia y cobertura de cada fuente local. Las cantidades recuperadas de tablas de 5thSRD conservan la procedencia. El catálogo distingue esas observaciones y las fuentes impresas. [Licencia de 5thSRD](https://5thsrd.org/license/) · [SRD 5.1 de Wizards](https://media.wizards.com/2023/downloads/dnd/SRD_CC_v5.1.pdf#page=1)

La interfaz muestra textos y nombres en los idiomas acreditados por la fuente. Las traducciones privadas conservan su estado, procedencia y huella del original. Se verificó una opción offline para prosa mediante Argos Translate. Su uso requiere el paquete de Python y un modelo local por cada dirección ES–EN que se vaya a usar. El equipo no tiene esos componentes instalados. Su validación queda pendiente e incluye negaciones, condiciones, fórmulas, cantidades y términos de reglas. El glosario local sigue disponible para equivalencias de nombre. [Documentación de Argos Translate](https://argos-translate.readthedocs.io/en/latest/index.html)

La [matriz de requisitos](MATRIZ_01C3B2.md) conserva los límites y la [bitácora](PROGRESO_01C3B2.md) indica dónde reanudar. Las aceptaciones técnica y funcional corresponden al propietario.
