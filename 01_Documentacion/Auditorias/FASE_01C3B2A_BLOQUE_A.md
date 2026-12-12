# 01C.3B.2A · Bloque A

La rama `fase/01c3b2a` parte de `f6014b2e1d5318f8a9ed7810f3983bbf53b3eada`, verificado en GitHub. Usa la revisión documental `5ba97ce8758d`. Pasaron las 110 pruebas de partida. Las copias consistentes y su manifiesto de tamaños, SHA-256, integridad, claves y recuentos están en `05_Datos/Backups/01c3b2a/`.

## Probar Studio

Desde la raíz del proyecto, en PowerShell.

```powershell
& .\.venv\Scripts\python.exe -X utf8 .\06_Aplicacion\studio.py
```

Abre [Studio local](http://127.0.0.1:8765/). En **Bestiario → Criaturas**, busca «Águila gigante» y abre el perfil del Manual del Jugador. **Editar → Movimiento y sentidos** abre su formulario. **Historial** permite comparar, consultar o restaurar una versión. Desde **Personajes → Clases → Guerrero**, abre **Progresión** y **Subclases → Caballero Rúnico**. En **Equipamiento → Armas → Alabarda**, **Variantes y reglas opcionales** abre las configuraciones y la comparación.

El esquema privado **003** añade el historial de cambios de trabajo para criaturas, clases, subclases y armas. **Guardar cambios** actualiza la misma identidad y edición. **Duplicar** y **Crear variante** conservan referencias propias. Los borradores anteriores siguen accesibles.

Para repetir las comprobaciones en la copia desechable del respaldo.

```powershell
& .\.venv\Scripts\python.exe -X utf8 -m unittest discover -s 07_Pruebas
& .\.venv\Scripts\python.exe -X utf8 .\07_Pruebas\studio_browser_01c3b2a.py
```

## Alcance y evidencias

| ID | Entrega | Evidencia y límites |
|---|---|---|
| A-01 | Navegación, catálogo de criaturas y sistema de diseño | Búsqueda, filtro de desafío, tabla con tipo y tamaño y acciones. [Sistema de diseño](../../03_Diseno/COMPENDIUM_STUDIO_BLOQUE_A.md) |
| A-02 | Ficha y editor de criatura | Cotejo del perfil del PHB y prueba en Chrome. Los movimientos se editan por separado y las acciones admiten componentes. Las condiciones sin estructura quedan como lectura de origen. |
| A-03 | Clase y subclase | Guerrero con progresión por nivel. Caballero Rúnico con clase principal enlazada, adquisiciones y runas recuperadas de las páginas 55–57 físicas de Tasha. Las elecciones del personaje corresponden al bloque E. |
| A-04 | Arma y variantes | Alabarda y comparaciones de sus configuraciones. Las variantes personales resuelven la versión de trabajo compatible y conservan sus excepciones. |
| A-05 | Guardado, historial e integridad | Persistencia tras recargar y reiniciar la capa SQLite, conflictos entre ediciones concurrentes, historial, restauración y verificación de los registros anteriores. |
| A-06 | Fuentes y aceptación funcional | Procedencia separada, cotejo local, seis capturas y recorridos en Chrome. La aceptación funcional requiere la revisión del propietario. |

La corrección del espaciado usa una etiqueta corroborada por una identidad registrada y conserva el rótulo de origen. El perfil del PHB mantiene su identidad y publicación. La lectura de rasgos por nivel se acota a tramos con cabeceras verificables. Las secciones sin límite o con evidencia insuficiente conservan sus carencias. La edición efectiva de identidades canónicas cubre las categorías del bloque A. Los expedientes documentales conservan el flujo de propuestas.

Las capturas, resultados y comprobantes del bloque se guardan en `05_Datos/Informes/Privados/01c3b2a/`.

## Registro de reanudación

- La implementación y la migración aditiva quedaron en `519e76379b20e525b841dc466d13ebc244566cd5`. La prueba de migración preservó dos borradores, tres versiones y tres decisiones ya guardadas. Se verificaron la integridad y las claves foráneas de las dos bases.
- Las 116 pruebas automatizadas y los 31 recorridos de regresión anteriores se conservaron como evidencia válida. La reanudación confirmó el ajuste de tamaño en las dos versiones consultadas del Águila gigante y comprobó el arranque en un proceso nuevo de Studio. Chrome recuperó el valor guardado desde el mismo SQLite desechable y restauró el anterior desde la ficha.
- `REVISION_BLOQUE_A.html` enlaza las seis pantallas principales, el detalle de una runa y la comparación de una variante. `REVISION_BLOQUE_A.json` registra el commit verificado y los resultados. `INTEGRIDAD_BLOQUE_A.json` contiene la comprobación de conservación.

## Reanudación tras la aceptación del bloque A

| Bloque | Trabajo pendiente | Dependencia |
|---|---|---|
| B | Extender los formularios y el guardado directo a todas las categorías. Separar la gestión documental y conservar los recorridos previos. | Aprobación de las pantallas y del flujo del bloque A |
| C | Normalización, recuperación, variantes, elecciones y progresiones globales. Revisar denominadores y la diferencia histórica de objetos mágicos. | Componentes y contratos de lectura de A y B |
| D | Localización ES y EN, fórmulas independientes del idioma, centro de traducciones y glosario. | Campos estructurados y procedencia conservada |
| E | Creador y subida de nivel a partir de las identidades y valores efectivos de Studio. | Modelos reglamentarios, requisitos y elecciones con evidencia |
| F | Pruebas globales, auditoría completa, comparación, informes y entrega final. Recuperar la lista ST original para cerrar la correspondencia numérica. | Resultados de los bloques autorizados |

Punto de parada del encargo. El próximo paso es la aceptación expresa del propietario sobre el bloque A.
