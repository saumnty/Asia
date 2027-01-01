# La ventana de la boxer

```powershell
.\scripts\escritorio\empaquetar.ps1          # crea dist\AsiaAvatar.exe (unos 19 MB; usa PyInstaller y pywebview de .venv)
```

- Sin Asia encendida muestra a la perrita con botones: Reposo, Escuchar, Correr, Saltar, Hablar. Clic en ella: salta.
- Con Asia (`/servidor encender`) pasa sola a su app en forma bóxer. La primera vez escribe el código de
  `/servidor codigo`; se recuerda en `%LOCALAPPDATA%\AsiaAvatar`.
- Escuchando: inclina la cabeza. Pensando o buscando: corre. Hablando (voz de Piper): boca y cabeza siguen el volumen.
- Solo viajan a la app el estado y el volumen de la voz: ni texto ni audio.

## Límites

- El puerto es el 8765. Si cambiaste `servidor_2x.puerto` en tus ajustes, la ventana no encuentra a Asia.
- La ventana da por buena la app que conteste en ese puerto de tu equipo. Con Asia apagada, otro programa local podría
  ocuparlo y leer el emparejado guardado. En un equipo compartido con otros usuarios, apaga la ventana cuando apagues
  Asia, o revoca el dispositivo (`/servidor revocar todos`).
- Estados desde la terminal: publican escuchar y responder, no cada orden interna.

## Rehacer el modelo

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" --background --factory-startup --python core\x2\avatar\boxer_blender.py -- --exportar
```

La forma y los colores están en `core/x2/avatar/boxer_forma.py`; las animaciones, en `boxer_anim.py`.
