# Preguntas de la noche (2026-11-11)

Decisiones que necesitan tu respuesta. Cada una trae la opción recomendada, que es la que se aplicó.

1. **Negativos casi homófonos (J3).** El plan antiguo tenía 4 de 6 familias «difíciles» que suenan igual que «oye Asia»: en la práctica, cerca de un tercio de los negativos, no el 25 % que decías. J3_V02.md dice «cerca de un tercio» y menciona tu 25 %. Opción recomendada (aplicada): quitarlas todas. Alternativa: dejar un puñado (≈ 2 %) de «hoy hacia» para medir si el v0.3 aún se confunde.
2. **Positivos descartados.** Si un positivo no cabe en 3 s ni acelerando 4 veces, se descarta en lugar de cortarse, así que `sintetico.zip` puede traer menos de 5000 positivos. Opción recomendada (aplicada): aceptarlo y avisar en el log.
3. **Rama.** Todo está en `noche-2026-11-11`, sin fusionar y sin push. Opción recomendada: revisar los 4 commits y fusionar a `main` (`git merge --no-ff noche-2026-11-11`); `PLAN.md` de la raíz es solo de la noche: bórralo al fusionar.
4. **Catálogo de modelos (`model_catalog`).** Tamaños, capas y KV son datos de orientación del diseño, sin verificar contra ollama.com ni Hugging Face (no se descargó ni consultó nada). Opción recomendada: contrastarlos con `ollama show <modelo>` de los que ya tienes antes de fiarte de la tabla; el explorador lo avisa al final de su salida.
5. **psutil.** Está en el venv pero no en `requirements`; el explorador lo importa de forma opcional (sin él usa `ctypes` o `/proc/meminfo`). Opción recomendada: dejarlo opcional; si prefieres fijarlo, añadirlo a `requirements` (no instalé nada).
6. **Reserva de RAM del explorador.** `ram_reserva_gb` = 4 GB: en un equipo de 4 GB no cabe ningún modelo y con 6 GB solo el de 1,5B. Opción recomendada: dejarlo así (es lo que Windows necesita); ajustable en `defaults.json`.
7. **Regenerar `sintetico.zip` (J3).** No se regeneró esta noche: necesita las voces de Piper, tarda y sube a Colab, y eso lo decides tú. Opción recomendada: regenerar con `generar_wake.py` y subirlo antes de reentrenar v0.2.
8. **check_m.** Las 10 tareas sirven de borrador: no se han ejecutado contra ningún modelo (M no existe). Opción recomendada: revisarlas a ojo (sobre todo la 10, de 5 pasos) y, al construir M, correr primero `--modo directo` para calibrar `tope_pasos` y `tope_tokens`.
