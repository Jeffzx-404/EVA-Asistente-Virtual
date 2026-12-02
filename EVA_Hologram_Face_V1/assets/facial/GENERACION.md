# Recurso auxiliar de parpadeo

`closed-eyes-source.png` fue generado con la herramienta integrada **image_gen**
(habilidad `imagegen`), a partir del retrato aprobado `../face-hologram.png`.
No se usó una API externa mediante scripts ni se añadieron dependencias.
El PNG original no se modificó. Ambos recursos tienen 1312×1199 píxeles y alpha.

El archivo generado completo **no sustituye al rostro**. QML carga únicamente
dos recortes: `(486,452,158,96)` y `(701,451,158,96)`. Un shader aplica una máscara
ovalada con bordes suaves y cierre progresivo; fuera de estos recortes siempre
se ve la imagen original. Las diferencias que la generación haya introducido
en cabello, labios u otras zonas quedan excluidas.

Es una aproximación 2D de párpados cerrados, no un rig anatómico 3D. Se revisaron
los ojos cerrados y fases intermedias en capturas del renderizado real. Los ojos
abiertos siguen siendo los originales, con una reflexión cian muy tenue cuando
las microanimaciones están activadas.

Prompt exacto utilizado:

> Use case: identity-preserve, precise-object-edit. Asset: auxiliary closed-eyes frame for a very short natural blink in a QML holographic avatar. Edit target is the provided transparent PNG. Make ONE tiny change: close both eyes naturally, relaxed upper eyelids covering the irises, delicate eyelashes meeting the lower lid. Keep blue-violet skin lighting, natural eyelid curvature, surrounding skin texture and holographic points. Absolutely preserve exact framing, scale, position of head and all facial features, nose, mouth, eyebrows, hairstyle, shoulders, expression, lighting, proportions, alpha transparency and image dimensions if possible. Do not move or redesign ANY other region. No rings or background, no text. This image will be overlaid using small feathered masks only around the two original eye openings, so registration of eyelids to original eye corners must be exact. Closed eyes should read as a brief blink, not squeezed or smiling. Preserve original transparent background.
