# Compendium Studio · 01C.3B.1

Punto de partida `3a0aa2538d074e1a32ccff2d0fc0457758aa1308` y revisión documental `5ba97ce8758d`. El respaldo `antes-fase-01c3b1.sqlite` ocupa 819.912.704 bytes. Su huella es `053f4ef24dc40021f74fdc5afc88eaef0f79f2182cb36322badcc1afea6baee5`.

## Iniciar en Windows

Desde la raíz del proyecto con el entorno de Noctari y las dependencias de `requirements.txt`:

    & .venv/Scripts/python.exe -X utf8 06_Aplicacion/studio.py

La aplicación abre `http://127.0.0.1:8765/`. `--no-browser` inicia solamente el servidor y `--port 0` elige un puerto libre. La consola indica cómo abrirlo. `Ctrl+C` detiene Studio. `--workspace` permite usar un SQLite de trabajo separado, por ejemplo para una demostración desechable.

## Flujo de trabajo

1. Selecciona una revisión y abre el catálogo o la cola de incidencias desde el panel. `Ctrl+K` lleva al buscador. Los filtros y la revisión quedan en este navegador.
2. Abre un expediente y pulsa un campo para ir a su localizador. Puedes cambiar de evidencia, página, escala o anchura del visor. La fuente original, el valor extraído y la propuesta aparecen por separado.
3. En **Incidencias** registra lectura, error, errata, propuesta, confirmación, rechazo, bloqueo o reapertura con su referencia y justificación. La confirmación recupera una propuesta guardada. En **Identidad** localiza y compara destinos canónicos. Ambas operaciones escriben en el historial privado de Studio.
4. Desde el expediente, crea una propuesta o variante. Desde **Borradores**, crea contenido homebrew. Los formularios de conjuros, criaturas, clases, subclases, objetos, equipo y tablas se complementan con controles para estructuras existentes. `Ctrl+S` activa Guardar en el formulario. La opción de gestionar permite duplicar, archivar, ocultar, desactivar o retirar un borrador. El historial permite restaurar una versión.
5. **Relaciones** muestra vínculos entrantes y salientes. La pestaña **Acceso y requisitos** enlaza conjuros, clases y subclases. Usa el modo de acceso, los niveles, la procedencia y las restricciones para distinguir el acceso documental del poder lanzar un conjuro.
6. Ejecuta el Auditor en segundo plano o abre un informe local. **Preparación editorial** muestra Paso brumoso, Silencio y Guiverno en la revisión y el informe que acredita su preparación. Pasaron el cotejo de campos requeridos, la identidad y la confirmación de dependencias de origen. Sus versiones en el compendio se mantienen intactas.

## Verificar la entrega

    & .venv/Scripts/python.exe -X utf8 -m unittest discover -s 07_Pruebas
    & .venv/Scripts/python.exe -X utf8 06_Aplicacion/studio.py --verify

La verificación genera `AUDIT_REVIEW_01C3B1.md`, `audit.json`, `audit.html`, la matriz de clases y conjuros y el informe de rendimiento. Usa `--verify --offline` para dejar constancia de una ejecución sin consulta al remoto. Capturas y punto de reanudación en `05_Datos/Informes/Privados/01c3b1/`. [Arquitectura](../Arquitectura/COMPENDIUM_STUDIO.md)
