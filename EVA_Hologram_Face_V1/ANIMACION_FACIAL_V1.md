# Animación facial holográfica V1

Implementada únicamente en esta demo, el 28 de noviembre de 2026.
El retrato aprobado, logo, paneles, tamaños y posiciones no se sustituyeron.
La intro cinematográfica no fue modificada. No hay audio, labios ni backend.

## Comportamiento

- Parpadeo de 276 ms: cierre 92 ms, pausa 32 ms y apertura 152 ms, con curvas
  sinusoidales. Descansos de 3,2–6,8 s y un segundo parpadeo ocasional (12 %).
  El primer parpadeo espera 2,8–4,2 s tras activar el rostro.
- Solo dos regiones pequeñas de ojos usan el recurso auxiliar. Máscara ovalada
  difuminada y avance curvo del párpado; ningún escalado o deformación del retrato.
- Reflexión cian suave en los iris y diez partículas discretas alrededor del
  rostro, con deriva de 2–2,5 píxeles y pulsación de luminosidad cada 9,2 s.
  En calidad reducida se usan cinco partículas repartidas en todo el contorno.
- Aparición de las microanimaciones durante 1,2 s después de finalizar u omitir
  la intro. Ningún parpadeo durante la materialización ni cambio de encuadre.
- Minimizar congela los movimientos. Al restaurar continúa el parpadeo pausado
  o programa una nueva espera; no se acumulan parpadeos atrasados.
- Movimiento reducido detiene temporizadores y animaciones, abre los ojos y
  oculta los efectos auxiliares. Volver a activarlo no repite la intro.

## Archivos y arquitectura

- `qml/components/FacialAnimation.qml`: componente independiente, con `active`,
  `paused`, `reducedMotion`, `lowQuality`, `intensity`, `requestBlink()` y señales
  `blinkStarted`/`blinkCompleted`. Solo soporta expresión neutral. Los futuros
  eventos se podrán conectar a este contrato desde el hilo GUI; no se ha
  conectado ningún evento real ni implementado sincronización labial.
- `qml/components/HologramStage.qml`: incorpora la capa sin mover la imagen.
- `qml/Main.qml`: únicamente tres bindings de activación, calidad y movimiento
  reducido. Sin cambios de layout, controles ni contenido.
- `qml/shaders/eyelid.frag` y `.qsb`: un muestreo por fragmento en cada recorte,
  sin blur ni renderizado adicional del rostro completo.
- `assets/facial/closed-eyes-source.png` y `GENERACION.md`: recurso auxiliar y
  prompt/procedencia. Original preservado; solo se consumen los ojos.
- `tools/verify_facial.py`: pruebas funcionales, capturas y rendimiento real.
- `tools/verify_portable.py`: incluye los recursos faciales en la verificación.
- `tools/record_startup_native.py`: permite mantener la grabación tras la intro
  y registra los momentos de parpadeo. Captura solo la ventana EVA, sin audio.
- Este informe y la referencia del README.

Los controles de calidad existentes se conservan. La calidad facial hereda
la selección baja/alta y las bajadas del modo automático durante la intro;
no se añadió otro controlador de calidad. No se instalaron dependencias.

Qt requiere shaders precompilados QSB; los binarios están incluidos para abrir
una copia sin herramientas de compilación. [Documentación de ShaderEffect](https://doc.qt.io/qt-6/qml-qtquick-shadereffect.html).

## Validación en Windows

- Ejecución nativa PySide6/Qt, una sola ventana y estado final LISTA.
- Ninguna actividad facial durante la intro; activación gradual posterior y
  omisión sin duplicaciones. Cierre durante un parpadeo sin errores.
- Minimización/restauración, redimensionamiento dentro del área disponible y
  alternancia de movimiento reducido. El tamaño local del retrato sigue 490×600.
- Capturas abiertas, intermedias, cerradas y reabiertas. Con los reflejos
  desactivados para aislar el parpadeo, solo cambiaron 3360 píxeles dentro de las
  dos regiones de ojos. La captura reabierta es idéntica a la abierta.
- Con movimiento reducido, toda la ventana coincide con la captura aprobada,
  con tolerancia máxima de 1/255 por canal. No se exige igualdad en los ojos
  mientras están cerrados ni en los pequeños destellos animados.
- Copia independiente fuera del proyecto, sin caché QML: recursos incluidos,
  intro completa, captura generada y salida 0.
- Ningún error o advertencia Qt/QML en los ensayos funcionales y de rendimiento.

## Rendimiento observado

Ventana 1338×753 lógica, DPI 125 %, pantalla 60 Hz. Muestras de 12 s después
de 2 s de preparación, con parpadeos naturales activos. `frameSwapped` encolado
al hilo GUI; sin repintados forzados ni capturas PNG durante la medición.

| Calidad | FPS | p95 | Intervalo máximo | >33,3 ms / >50 ms | RAM máxima muestreada |
| --- | --- | --- | --- | --- | --- |
| Alta | 59,70 | 21,92 ms | 35,19 ms | 1 / 0 | 256,87 MiB |
| Reducida | 59,52 | 22,47 ms | 34,58 ms | 1 / 0 | 254,15 MiB |
| Automática | 59,74 | 21,39 ms | 30,67 ms | 0 / 0 | 257,86 MiB |

CPU media: 0,49–0,50 núcleos equivalentes; no es porcentaje total del equipo.
Los pequeños cambios entre modos están dentro de la variación de estas muestras.
Son mediciones locales, no una garantía de 60 FPS en otros equipos. Qt mide
presentación notificada al hilo GUI, no duración de trabajo de GPU.

Informes: [alta](previews/validation-facial-high.json),
[reducida](previews/validation-facial-low.json),
[automática](previews/validation-facial-auto.json),
[píxeles](previews/validation-facial-v1.json),
[minimización](previews/validation-facial-lifecycle.json),
[copia independiente](previews/portability-facial.json).

## Revisión visual y límites

[Ojos abiertos](previews/facial-v1-open.png) ·
[Fase intermedia](previews/facial-v1-half.png) ·
[Ojos cerrados](previews/facial-v1-closed.png) ·
[Ojos reabiertos](previews/facial-v1-reopened.png).

[Video de la intro y los parpadeos](previews/facial-v1-demo.mp4): 19,45 s,
1280×720, H.264, sin sonido, 869 fotogramas y tres parpadeos naturales. Se solicitó
60 FPS de codificación; la captura entregó 44,70 FPS y la decodificación verificó
44,67 FPS efectivos. No se presenta como una grabación de 60 FPS. La captura y
codificación tienen carga adicional y no sustituyen la medición de rendimiento.
Se comprobó la reproducción completa sin errores, un fotograma de cierre y
la interfaz final. [Informe de grabación](previews/facial-v1-demo.json) ·
[Informe de decodificación](previews/facial-video-decode.json).

Qt Multimedia imprime un diagnóstico al buscar un codificador AV1 no disponible;
la grabadora usa H.264 correctamente. Ese diagnóstico no aparece en la demo.

El parpadeo es una composición 2D localizada, no una simulación muscular. Las
microanimaciones son deliberadamente muy suaves. No se han creado expresiones,
movimiento de cabeza, labios ni voz. La implementación gráfica requiere el
backend acelerado de Qt; el backend `software` no soporta ShaderEffect.
La aprobación estética del parpadeo queda pendiente del usuario.

## Ejecutar

Desde la raíz del proyecto:

```powershell
.\.venv-prototipos\Scripts\python.exe -B .\EVA_Hologram_Face_V1\run_demo.py
.\.venv-prototipos\Scripts\python.exe -B .\EVA_Hologram_Face_V1\run_demo.py --skip-intro
.\.venv-prototipos\Scripts\python.exe -B .\EVA_Hologram_Face_V1\run_demo.py --intro-quality low
.\.venv-prototipos\Scripts\python.exe -B .\EVA_Hologram_Face_V1\run_demo.py --reduced-motion
```

Si se modifica el shader, regenerarlo desde la raíz con:

```powershell
.\.venv-prototipos\Scripts\pyside6-qsb.exe --glsl "100 es,120,150" --hlsl 50 --msl 12 -o EVA_Hologram_Face_V1/qml/shaders/eyelid.frag.qsb EVA_Hologram_Face_V1/qml/shaders/eyelid.frag
```
