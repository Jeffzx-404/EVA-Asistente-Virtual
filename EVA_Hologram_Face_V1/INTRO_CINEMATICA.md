# Pulido de la aparición — 28 de noviembre de 2026

Continuación de los cambios existentes, sin reiniciar el diseño. La duración
nominal sigue siendo 5,6 s y la interfaz definitiva termina en LISTA.

## Materialización

`tools/prepare_intro_assets.py` prepara 320 destinos a partir de píxeles del
PNG original con alpha ≥170. Aplica el mismo recorte y transformación que
`HologramStage.qml`. El prefijo de 112 puntos usado en calidad baja también
cubre la silueta completa; los puntos no se regeneran durante la animación.
Las trayectorias convergen desde los laterales y abajo, con llegadas escalonadas
y un destello breve al alcanzar cada destino. No hay rotación facial ni labios.

La máscara vertical se sustituyó por un mapa de alpha con zonas amplias
superpuestas. La transparencia progresa sin línea horizontal de barrido y se
añade un borde luminoso tenue; la calidad baja omite esa segunda capa luminosa.
El final del logo se solapa con las partículas, y estas con la revelación.
La entrada final de paneles, sus tamaños y sus posiciones no se cambiaron.

Las partículas se dibujan en un Canvas pequeño compartido, sin sombras por
partícula y con **una sola tarea de dibujo pendiente**. Si el pintor está ocupado
se descarta la solicitud intermedia y se pinta el tiempo vigente en la siguiente;
no se acumulan fotogramas atrasados. La textura de partículas se reduce al 80 %;
esto no reduce la nitidez del retrato final. No se añadieron dependencias ni
shaders personalizados. Véase [Canvas de Qt](https://doc.qt.io/qt-6/qml-qtquick-canvas.html).

## Recursos y alcance

Archivos de este pulido, incluyendo los avances conservados:

- `qml/components/StartupSequence.qml`.
- `assets/intro/FaceParticles.js`, `materialization-mask.png`, `provenance.json`.
- `tools/prepare_intro_assets.py`, con `--check` para verificar la regeneración
  en una carpeta temporal sin reemplazar los recursos.
- `startup_metrics.py`: contadores de intervalos lentos.
- `tools/verify_startup.py`, `tools/verify_portable.py`, `tools/record_startup.py`
  y `tools/record_startup_native.py`:
  comparación visual completa, copia independiente y captura con FPS declarados.
- Este informe y la referencia añadida al README; evidencia en `previews/`.

Los hashes de `qml/Main.qml`, `run_demo.py`, `HologramStage.qml`, `EvaMark.qml`,
`assets/face-hologram.png` y `main.py` permanecen iguales a los del inicio del
pulido. Se conservan sus modificaciones anteriores. No se modificó el backend,
Neural Brain V5.3, otras versiones ni la rama. No se ejecutó Git de escritura.

## Rendimiento de la versión final

Windows, pantalla 60 Hz. `frameSwapped` encolado al hilo GUI durante la secuencia
completa, sin captura ni repintados forzados durante la medición. Son muestras
cortas, no una garantía para otros equipos. El código de captura tiene su propio
coste y se ejecuta por separado.

| Calidad / ventana | FPS | Duración animada | p95 | Máximo | Intervalos >25 ms / >33,3 ms |
| --- | --- | --- | --- | --- | --- |
| Auto, 1338×753 lógico, DPI 125 % | 60,03 | 5,61 s | 23,14 ms | 27,14 ms | 7 / 0 |
| Baja, 900×600 lógico, DPI 125 % | 59,96 | 5,62 s | 21,33 ms | 30,81 ms | 3 / 0 |
| Alta, Full HD nativo, DPI efectivo 100 % | 59,83 | 5,63 s | 22,49 ms | 30,51 ms | 8 / 0 |

Informes finales: [auto](previews/validation-cinematic-bounded-auto.json),
[baja](previews/validation-cinematic-bounded-low.json),
[Full HD](previews/validation-cinematic-bounded-fullhd.json).
No se observaron intervalos >50 ms en estas tres muestras. Los intervalos se
miden al recibir notificaciones Qt, no con timestamps de GPU. La preparación
previa añadió 1,58–1,79 s, fuera de los 5,6 s animados.

Memoria residente máxima muestreada: 287 / 260 / 484 MiB, respectivamente.
CPU media: 0,78 / 0,70 / 0,74 núcleos equivalentes, no porcentaje total del equipo.
El pico de Full HD sigue siendo mayor que el normal; se redujo frente al ensayo
sin límite de tareas (~950 MiB). Se conservan los informes exploratorios para
trazabilidad; los resultados vigentes son los tres enlazados arriba.

## Pruebas

- Regeneración determinista de los tres recursos: coincide byte por byte.
- Inicio y fin único, estados y una sola ventana; modo alto, bajo y automático.
- Botón Omitir, parámetros `--skip-intro` y `--reduced-motion`, minimización,
  restauración, redimensionamiento y cierre durante la intro.
- Bajada de calidad automática con muestras controladas, sin presentarla como
  una caída real de FPS del equipo.
- Comparación de la ventana final completa, incluida LISTA, con la captura
  aprobada: tolerancia máxima de 1/255 por canal por rasterización.
- Copia independiente sin caché QML, con recursos verificados y fin de la intro.

Los ensayos funcionales, de rendimiento y de copia independiente terminaron
sin errores ni advertencias Qt/QML. La grabadora multimedia sí imprime un
diagnóstico al buscar un codificador AV1 no disponible; utiliza H.264 con éxito.
Esto no aparece al ejecutar la demo normal.

## Evidencia visual

Capturas nativas en Windows, tomadas en las mismas etapas nominales que las
anteriores. Guardar las imágenes introduce carga, por lo que estos ensayos no
se utilizan como medición de rendimiento:

| Etapa | Antes | Después |
| --- | --- | --- |
| Logo | [Antes](previews/intro-stages-final-01-logo.png) | [Después](previews/cinematic-review-01-logo.png) |
| Partículas | [Antes](previews/intro-stages-final-02-particles.png) | [Después](previews/cinematic-review-02-particles.png) |
| Revelación | [Antes](previews/intro-stages-final-03-reveal.png) | [Después](previews/cinematic-review-03-reveal.png) |
| Estabilización | [Antes](previews/intro-stages-final-04-pulse.png) | [Después](previews/cinematic-review-04-pulse.png) |
| Paneles | [Antes](previews/intro-stages-final-05-panels.png) | [Después](previews/cinematic-review-05-panels.png) |
| Interfaz final | [Antes](previews/intro-stages-final-06-final.png) | [Después](previews/cinematic-review-06-final.png) |

La revisión muestra que desapareció el borde horizontal que cortaba la cabeza.
En el [fotograma intermedio](previews/cinematic-native-frame-2000.png) se distingue
la silueta de cabello, rostro, cuello y hombros antes de completar el retrato.
El rostro final conserva su nitidez y sus proporciones. La comparación completa
de la interfaz final pasó con tolerancia máxima de 1/255 por canal.

[Video demostrativo nuevo, sin audio](previews/cinematic-native-demo.mp4):
1280×720, H.264, 228 fotogramas, 5,55 s. Solo captura la propia ventana EVA.
Se solicitó codificación a 60 FPS, pero la captura entregó **41,23 FPS** y la
reproducción decodificada verificó **41,16 FPS efectivos**. No es un video de
60 fotogramas distintos por segundo ni una medición del render sin grabación.
Se verificaron la decodificación sin errores y el último fotograma en LISTA.
El flujo nativo deja de generar imágenes cuando la ventana queda estática.
La captura alternativa por `grabToImage` quedó en 18,48 FPS y se conserva en
`previews/cinematic-demo.mp4`; para revisión se recomienda el video nativo.

Informes: [capturas y comparación](previews/validation-cinematic-review.json),
[copia independiente](previews/portability-cinematic.json),
[grabación](previews/cinematic-native-demo.json),
[decodificación](previews/cinematic-native-decode.json).

## Ejecutar

Desde la raíz del proyecto:

```powershell
.\.venv-prototipos\Scripts\python.exe -B .\EVA_Hologram_Face_V1\run_demo.py
.\.venv-prototipos\Scripts\python.exe -B .\EVA_Hologram_Face_V1\run_demo.py --intro-quality low
.\.venv-prototipos\Scripts\python.exe -B .\EVA_Hologram_Face_V1\tools\prepare_intro_assets.py --check
```

Los recursos preparados ya están incluidos: no es necesario ejecutar el
generador para abrir una copia. El rostro sigue siendo una ilustración 2D;
este pulido no introduce reconstrucción 3D, expresiones ni voz real.
