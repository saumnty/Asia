# 2.x · Resultado verificado al abrir apps (6-dic-2026)

Flag **`asia_2_x`** (el mismo de `2x_ESTADO_VENTANA.md`; apagado, sin clave en `defaults.json`). Sin red, sin instalar,
sin tocar permisos: el permiso de abrir sigue siendo el de siempre (la pregunta, las reglas «prohibido», la lista de apps).

1. **Problema.** `open_app` dice «Abriendo X.» al lanzar el proceso, aunque la ventana nunca salga (app colgada, UAC,
   proceso que muere).
2. **Qué hace.** Con el flag y en Windows, `AppTool.start` mira las ventanas de esa app antes y después de lanzarla
   (`core/apps_verificadas.py`, con `hide_windows.list_windows`: solo existencia y dueño, sin títulos ni contenido) y
   espera hasta 6 s, parando en cuanto aparece una.
3. **Tres resultados.** «Abrí X: su ventana ya está a la vista.»; «Lancé X; ya tenía ventanas abiertas y no vi una nueva»
   (no afirma que abrió); «Lancé X, pero no vi su ventana en 6 s» (no afirma que falló).
4. **Cómo identifica la app.** Por el `.exe` del comando, o por el nombre del paquete en `shell:AppsFolder\<Paquete>_…!App`
   (Spotify, WhatsApp). Si no puede (direcciones como `spotify:`, terminales, el Explorador, `calc.exe`, que Windows abre en
   otro proceso), dice «Abriendo X.» como siempre y no espera.
5. **Fallos.** Un error al mirar nunca cambia que se abrió ni impide abrir: se vuelve a «Abriendo X.».
6. **Costo.** Hasta 6 s de espera cuando la ventana no sale; con la mayoría de las apps, 1–3 s. Se bloquea ese mensaje
   (también por voz): es el precio de poder decir algo cierto.
7. **Límites.** Una app que abre en una ventana ya existente (Chrome con otra ventana, VS Code) puede salir como «ya tenía
   ventanas…»; una de administrador no se ve (UIPI); el criterio de ventana es el de Z4, que deja fuera ventanas con dueño.
   Las apps de la tienda se reconocen por el nombre del paquete en su ruta, sin probar con Spotify o WhatsApp reales.
8. **Prueba a mano.** `"asia_2_x": true`, «abre chrome», «abre el bloc de notas», «abre spotify» con la app cerrada y con
   ella abierta; mirar qué dice. Luego quitar la clave.
9. **Vuelta atrás.** Quitar la clave. **Pruebas:** `test/test_apps_verificadas.py` (13), con ventanas falsas.
10. **No hace.** No cierra apps, no enfoca ventanas, no lee títulos y no cambia ninguna decisión de permisos.
