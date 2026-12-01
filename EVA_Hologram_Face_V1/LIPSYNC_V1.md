# Boca animable y voz real — 30 de noviembre de 2026

Demo independiente terminada para revisión visual y auditiva. No importa el
backend ni conecta Whisper, comandos, Spotify, alarmas o servicios. Conserva
los cambios pendientes anteriores y la rama `interfaz-neural-orb`.

## Ejecutar y repetir

Desde la raíz de Proyecto_EVA, utilizar el entorno existente que contiene
**PySide6 y pyttsx3**:

```powershell
.\.venv\Scripts\python.exe -B .\EVA_Hologram_Face_V1\run_demo.py --demo-lipsync
```

1. Esperar a que termine la intro. EVA queda en LISTA y parpadea.
2. Pulsar **F8** o el botón existente con icono de micrófono. No se activa ningún
   micrófono: en este modo el botón reproduce o detiene el saludo.
3. EVA dice: «Hola, soy EVA, tu asistente virtual. Estoy lista para ayudarte.»
4. Al terminar vuelve a LISTA y a la boca original. F8 permite repetir.
5. **Esc** detiene la voz. No se permiten reproducciones simultáneas.

Se conservan `--skip-intro`, `--intro-quality low` y `--reduced-motion`. Este
último mantiene el audio y desactiva los movimientos de boca y ojos.
Minimizar pausa el audio; restaurar reanuda desde la posición PCM conservada.
Sin `--demo-lipsync`, la demo mantiene los controles simulados anteriores y no
carga el controlador de voz. No es necesario instalar nada en el equipo actual.
Para una instalación independiente, las dependencias opcionales se declaran en
`requirements-lipsync.txt`. No copiar entornos virtuales como recursos.

## Posiciones labiales y preservación del rostro

| Identificador | Posición | Recurso |
| --- | --- | --- |
| 0 | Reposo | PNG original, ninguna superposición |
| 1 | Labios juntos, M/B/P | `assets/mouth/mbp.png` |
| 2 | Apertura moderada | `assets/mouth/medium.png` |
| 3 | Abierta, A | `assets/mouth/a.png` |
| 4 | Estrecha, E/I | `assets/mouth/ei.png` |
| 5 | Redondeada, O/U | `assets/mouth/ou.png` |

Las cinco imágenes auxiliares se generaron con la herramienta integrada
**image_gen**, usando el retrato aprobado como referencia de edición.
Los prompts exactos están en `assets/mouth/generation.json`.
Se muestrea únicamente `(578,634,200,146)` de cada imagen: las variaciones que
la generación haya introducido en otras regiones quedan excluidas.
Una máscara ovalada con borde suave evita rectángulos y separaciones visibles.
El shader interpola los pesos en 50 ms y la energía controla su intensidad.
No comprime el rostro completo ni mueve ojos, nariz, cabeza o encuadre.
El reposo y el retorno coinciden con la captura aprobada (máximo 1/255 por canal).

Es una aproximación 2D con texturas, no deformación anatómica 3D. Los cambios
intermedios son mezclas de imágenes, no una reconstrucción de la articulación.
`FacialAnimation.qml`, sus ojos, el PNG original y `StartupSequence.qml` conservan
sus hashes del inicio de esta tarea. No se cambiaron logo ni paneles.

## Audio auténtico

Se inspeccionó `main.py:hablar`: el backend selecciona `voices[0]`, velocidad
170 y volumen 1.0. La demo reproduce esa selección sin importar `main.py`.
En este equipo corresponde a **Microsoft Sabina Desktop — Spanish (Mexico)**.

`speech_prepare.py` se ejecuta en un proceso hijo con el mismo intérprete.
Llama a `pyttsx3.init('sapi5')`, configura la voz y ejecuta `save_to_file` seguido
de `runAndWait`. Nunca llama a `say` ni reproduce el audio durante la síntesis.
Se comprobó el mecanismo real de SAPI5 en Windows; no se asumió que bastaba con
crear un archivo. [Controlador SAPI5 de pyttsx3](https://github.com/nateshmbhat/pyttsx3/blob/master/pyttsx3/drivers/sapi5.py).

El resultado validado es WAV PCM16 mono, **22050 Hz**, **130502 muestras**,
**5918,46 ms**, con energía audible. Se verifican cabecera, tamaño, muestras,
RMS y SHA-256 del PCM. El hash de los bytes reproducidos coincide con el de los
bytes analizados. No fue necesaria una voz alternativa ni conversión de audio.

La preparación y el análisis se realizan fuera del hilo gráfico. Un único WAV
y su análisis se reutilizan durante la sesión; al cerrar se libera el reproductor,
se termina el proceso hijo si sigue preparando y se elimina la carpeta temporal.
Un límite de 30 s cancela una preparación que no termine. Los WAV guardados en
`previews/` son evidencia de pruebas y grabación, no caché del funcionamiento normal.

## Sincronización y límites de precisión

- El análisis calcula RMS en bloques de aproximadamente 10 ms, una puerta de
  silencio y apertura con ataque de 20 ms/decaimiento de 35 ms. Una anticipación
  de hasta 20 ms hacia el siguiente silencio suaviza el cierre antes de la pausa.
- `QAudioSink` envía exactamente ese PCM a la salida real **Speaker (Realtek(R)
  Audio)**. El búfer solicitado es de 40 ms. No hay una segunda reproducción.
- Un QTimer de 16 ms consulta `QAudioSink.processedUSecs()`. El temporizador solo
  lee el reloj del audio: no avanza la boca con una duración de lectura estimada.
  Si el audio todavía no ha avanzado, la boca permanece en reposo. Al detener,
  pausar, finalizar o fallar la reproducción, se vuelve a reposo.
- El estado HABLANDO empieza al observar avance real del procesamiento PCM y
  termina al drenarse/detenerse la salida. Puede incluir los silencios contenidos
  en el WAV; durante esos silencios la boca queda en reposo.
- Las posiciones se orientan con pistas **aproximadas del texto** distribuidas
  sobre los bloques de voz detectados. No se reconocen fonemas del audio, no hay
  alineación forzada y no se afirma sincronización fonética precisa.

Qt define `processedUSecs` como audio procesado: es un reloj de salida, no una
medición del instante acústico en los altavoces. [Documentación QAudioSink](https://doc.qt.io/qt-6/qaudiosink.html#processedUSecs).
El dispositivo y su controlador pueden añadir latencia. No se realizó captura
acústica ni loopback del sistema; no se garantiza sincronía al milisegundo.

## Archivos de esta fase

Nuevos:

- `speech_prepare.py`, `lip_sync_controller.py`.
- `qml/components/MouthAnimation.qml`.
- `qml/shaders/mouth.frag` y `mouth.frag.qsb` compilado.
- `assets/mouth/{mbp,medium,a,ei,ou}.png` y `generation.json`.
- `requirements-lipsync.txt`, este informe.
- `tools/verify_lipsync.py`, `tools/record_lipsync.py`.

Modificados conservando los avances anteriores:

- `qml/components/HologramStage.qml`: incorpora la capa de boca.
- `qml/Main.qml`: conexiones de voz, estado y controles solo en modo lipsync;
  no cambia el layout ni el aspecto de los controles.
- `run_demo.py`: argumento opcional, controlador y cierre.
- `tools/verify_portable.py`: comprueba también los nuevos recursos y voz.
- `README.md`: instrucciones y enlace a este informe.

`main.py`, el backend, Neural Brain y las versiones anteriores no se modificaron.
No se ejecutaron operaciones Git de escritura ni se cambió la rama.

## Pruebas y rendimiento

Ejecutadas nativamente en Windows, Python 3.13 / PySide6 6.12 / pyttsx3 2.99:

- Seis posiciones, ojos simultáneos, reposo original y retorno sin salto.
- Audio real, silencios, retorno a LISTA, repetición del mismo PCM y rechazo
  de solicitudes simultáneas.
- Minimización/restauración, interrupción y cierre durante audio o síntesis.
- Movimiento reducido con voz y sin animación facial.
- Copia en una carpeta temporal fuera del proyecto, sin caché QML ni rutas del
  proyecto: intro, síntesis, reproducción, repetición y captura final.
- Sin errores ni advertencias Qt/QML en los ensayos finales. El mensaje de versión
  FFmpeg es informativo; se conserva separado en los informes.

Medición de `frameSwapped` durante la reproducción, sin repintados forzados ni
capturas concurrentes, ventana 1338×753 lógica, DPI 125 %, pantalla 60 Hz:

| Modo | FPS | p95 | Intervalo máximo | >33 ms / >50 ms | RAM muestreada |
| --- | --- | --- | --- | --- | --- |
| Automático, calidad alta | 59,84 | 19,65 ms | 38,19 ms | 1 / 0 | 267,88 MiB |
| Calidad baja | 60,04 | 18,91 ms | 24,45 ms | 0 / 0 | 303,24 MiB |
| Copia independiente tras intro | 60,00 | 19,08 ms | 21,25 ms | 0 / 0 | 319,01 MiB |

Son muestras cortas del saludo, no una garantía en otros equipos. Las diferencias
de memoria incluyen carga y caché, no implican que baja consuma siempre más.
CPU media: 0,36–0,49 núcleos equivalentes. Preparación observada aproximadamente
0,67–1,39 s; repetir el saludo utiliza el PCM ya preparado.

En una reproducción se verificaron 367 muestras del controlador, con 171
muestras de silencio en reposo. La diferencia entre posición consultada y el
inicio de su bloque RMS fue menor de 9,98 ms; esto **no** equivale al desfase
acústico total. La comparación del cambio visual de la boca en el video contra
la apertura guiada por audio estimó **80 ms de retraso visual**, correlación
0,866, con incertidumbre de al menos un fotograma de captura (~23 ms).
Es una estimación digital que incluye mezcla de visemas/captura, no una medida
de sincronía fonética ni de altavoces.

Informes: [voz](previews/validation-lipsync-play.json),
[baja](previews/validation-lipsync-low.json),
[minimización](previews/validation-lipsync-lifecycle.json),
[movimiento reducido](previews/validation-lipsync-reduced.json),
[copia independiente](previews/portability-lipsync.json).

## Video con voz y capturas

[Video demostrativo con la voz de EVA](previews/lipsync-demo-with-voice.mp4).

La grabación captura exclusivamente la ventana EVA. La pista de voz procede del
mismo PCM enviado a la salida, alineado con los relojes medidos de audio y video;
no es otra síntesis ni audio generado a partir de la duración del video. Se añadió
mediante PyAV, ya instalado en `.venv`; PyAV no es dependencia de la demo.
No se capturó el micrófono ni el sonido de otras aplicaciones.

H.264 1280×720 con AAC, **43,47 FPS efectivos de captura**, aunque se solicitaron
60 FPS. No confundirlos con los FPS de la aplicación sin grabación. Se decodificó
la pista de audio, se verificó energía audible y una correlación de **0,9771** con
el WAV original tras compresión AAC. Se revisaron fotogramas hablando y en LISTA.
El sondeo del codificador multimedia imprime un diagnóstico AV1 no disponible;
H.264 funciona y ese mensaje no aparece en el uso normal de la demo.

[Validación del video](previews/lipsync-video-validation.json) ·
[Captura hablando](previews/lipsync-video-speaking.png) ·
[Captura final](previews/lipsync-video-final.png).

Posiciones: [reposo](previews/lipsync-poses-rest.png),
[M/B/P](previews/lipsync-poses-mbp.png),
[moderada](previews/lipsync-poses-medium.png), [A](previews/lipsync-poses-a.png),
[E/I](previews/lipsync-poses-ei.png), [O/U](previews/lipsync-poses-ou.png).

## Límites pendientes

La revisión estética y auditiva queda pendiente del usuario. Los visemas son
aproximados y los intermedios usan mezcla 2D; una articulación fonética precisa
necesitará marcas temporales de un sintetizador o un alineador. La selección de
voz sigue el orden de voces de Windows como el backend actual: en otro equipo
`voices[0]` puede ser otra voz. Se requiere una salida compatible con el PCM.
No se amplió el alcance al backend ni a comandos o conversación real.
