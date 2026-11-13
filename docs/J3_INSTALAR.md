# Instalar «Oye Asia» (l32) después del tag v1.0

Sin aplicar todavía: `config/defaults.json` no se toca hasta el tag v1.0. Elegido en `docs/J3_V03_RESULTADOS.md`: modelo `oye_asia_v0.3_l32.onnx`, umbral 0,75, `wake_min_chunks` 5 (19/20 aciertos, 0 falsas en 30 min de habla nueva).

## 0. Antes

`voice.wake_min_chunks` está en la rama `wake-v03`, no en `main`. Tras el tag v1.0, súbela a `main` (merge, con el pytest completo en verde) antes de configurar nada: sin ese código la clave se ignora y se activaría con un solo tramo.

## 1. Copiar el modelo

Desde `C:\Asia`, con Asia cerrada:

```
copy C:\AsiaVoz\wake_v03\modelos\oye_asia_v0.3_l32.onnx data\models\openwakeword\oye_asia_v0.3_l32.onnx
```

`data\models\openwakeword` ya tiene `embedding_model.onnx`, `melspectrogram.onnx` y `silero_vad.onnx`, que necesita. Guarda también el modelo de repuesto: `hey_jarvis_v0.1.onnx` sigue ahí.

## 2. Cambiar `config/defaults.json`, dentro de `"voice"`

Antes:

```
"wake_word": "hey_jarvis_v0.1",
"wake_label": "Hey Jarvis",
"wake_threshold": 0.5,
```

Después (y añadir la línea nueva):

```
"wake_word": "oye_asia_v0.3_l32",
"wake_label": "Oye Asia",
"wake_threshold": 0.75,
"wake_min_chunks": 5,
```

(`wake_word` acepta el nombre del `.onnx` sin extensión, como los de `wake_models_dir`, o una ruta.) Si `config/settings.json` tiene claves `voice` propias, mandan sobre las de `defaults.json`: revisa que no repitan estas.

## 3. Validar en vivo (Asia cerrada, micrófono de la laptop)

```
.venv\Scripts\python.exe test\manual\check_wake.py --aciertos 20
.venv\Scripts\python.exe test\manual\check_wake.py --falsas 30
```

Usan la configuración instalada (modelo, umbral 0,75 y 5 tramos). Para probar antes de instalar, sin tocar nada:

```
.venv\Scripts\python.exe test\manual\check_wake.py --modelo C:\AsiaVoz\wake_v03\modelos\oye_asia_v0.3_l32.onnx --umbral 0.75 --tramos 5 --aciertos 20
.venv\Scripts\python.exe test\manual\check_wake.py --modelo C:\AsiaVoz\wake_v03\modelos\oye_asia_v0.3_l32.onnx --umbral 0.75 --tramos 5 --falsas 30
```

Criterio: ≥ 17/20 y ≤ 0,5 falsas por hora (30 min sin falsas es lo que se puede afirmar; una sola ya son 2/h). Con habla normal, no solo silencio: una llamada o una charla.

## 4. Volver atrás

- `config/defaults.json`: `git checkout -- config/defaults.json` (o restaurar a mano `hey_jarvis_v0.1`, `"Hey Jarvis"`, 0.5, y quitar `wake_min_chunks`, que por defecto es 1).
- Solo bajar el riesgo de falsas sin volver: subir `wake_threshold` a 0,90 (18/20) o `wake_min_chunks` a 6.
- Si no te oye: `wake_threshold` 0,65 (20/20; 1 falsa en 75 min de `falsas_01`–`03`).
- El `.onnx` copiado puede quedarse: sin `wake_word` apuntando a él no se carga.
