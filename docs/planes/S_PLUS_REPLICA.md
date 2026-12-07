# S+ · Informe sobre `rea` y `replica-skill`

Para Santiago. Solo lectura: páginas públicas de GitHub y los parches de `C:\archivo_repos\parches\rea\` (antes en
`docs\parches\rea\`, que ya no existe). **Nada se instaló ni ejecutó.** Las secciones 1 y 2 son de antes de clonar; la 6 audita el original ya clonado. Lo que digo de cada repo es lo que
declaran sus archivos leídos, no comportamiento comprobado. No es asesoría legal.

## Resumen

| | `Replica-Dev-1/rea-ReplicaASI` | `Jakeschincariol/replica-skill` |
|---|---|---|
| Qué es | Fork de `morluto/rea` con una app añadida en `replica/` | 11 skills de Claude para reconstruir una app ajena |
| Licencia | MIT («Copyright (c) 2026 morluto»); terceros con la suya | MIT («Copyright (c) 2026 Jake Schincariol») |
| Tamaño de la señal | Fork: 2 estrellas. El original: 492 385 según la API (las 300 000 del README son de él) | 11,7k estrellas y 2,1k forks según la página; 1 commit visible |
| Recomendación | **No usar el fork.** Si algo, el original `morluto/rea` | Tomar sus reglas como ideas; no instalarlo todavía |

## 1. rea (y el fork)

**Qué hace (original).** «Reverse Engineer Anything»: servidor MCP y CLI (`rea-agents`, 6.8.0 en el `package.json` del
fork) para analizar binarios (Hopper, Ghidra, IDA), apps Electron/JS, .NET, APK, sitios web, procesos y capturas de
red. Su captura en vivo ejecuta o toca el objetivo **con tus permisos de usuario**.

**Instalación declarada.** `npx rea-agents setup` o `npm install --global rea-agents`. `install.sh` consulta la última
versión en `morluto/rea` e instala desde npm (no el código del fork). Dependencia opcional `frida` 17.23.2 con scripts
de instalación permitidos. `scripts/prepare.mjs` solo actúa en un checkout de desarrollo (parche de release-please y
ganchos de git con husky).

**Lo que añade el fork.** Un commit (`13454c3`, 26-oct-2026): 84 archivos, todos bajo `replica/`. Según su mensaje, la
app «REPLICA» (replicaasi.com): tokens de Solana en carteras, acceso condicionado a tener una moneda, un relé RPC,
endpoints públicos que reciben archivos de skills y trabajos de análisis, y scripts de despliegue por SSH como root.
Un archivo de despliegue habla de «Robinhood Chain» y el README de Solana. El README afirma que el servidor no guarda
llaves: **no comprobado** (no se leyó el código).

**Riesgos.**
- Seguridad: es un proyecto cripto ajeno montado sobre el nombre de una herramienta conocida. No conectes carteras, no
  lo clones para ejecutarlo y no corras sus scripts de despliegue.
- Seguridad (original): analizar un binario hostil o capturar en vivo es ejecutar riesgo en tu PC. El «sí» de Asia
  controla la llamada, no lo que haga la herramienta.
- Privacidad: el análisis es local según el README, pero lo que el agente lea va al proveedor del modelo que uses.
- Legal: el propio proyecto lo limita a software tuyo o autorizado y excluye saltarse licencias.

## 2. replica-skill

**Qué hace.** Cadena de skills: reconocimiento de la app (páginas públicas, ayuda, tiendas, capturas, tu propia
cuenta) → arquitectura → diseño (colores, tipografía) → reconstrucción → backend → pruebas con Playwright → puntaje de
parecido → quejas de usuarios (App Store, G2, Capterra, Reddit) → cambio de marca → lanzamiento → despliegue.

**Lo que promete no hacer.** «Clean room»: no copiar código, imágenes, logos, textos ni APIs privadas; sin crawlers ni
descargas masivas; no leer los bundles de JavaScript, no descompilar y no registrar el tráfico; no saltar muros de pago
ni entrar en cuentas ajenas; `sweep.py` busca el nombre original antes de desplegar. Son instrucciones a un modelo,
**no controles**: nada impide que se incumplan.

**Riesgos.**
- Legal: reescribir el código no cubre todo. La apariencia, los textos, la marca y la base de datos pueden estar
  protegidos; los términos de muchos servicios prohíben copiarlos o la ingeniería inversa, y usar «tu propia cuenta»
  te ata a esos términos. Publicar o vender un clon es lo que más expone. El README pide revisar marcas y hablar con un
  abogado si hay dinero.
- Seguridad: controla tu navegador con tu sesión; una página puede intentar inyectar instrucciones; el despliegue
  publica en tu dominio. El README dice que sus scripts son Python estándar sin red; solo se leyó `sweep.py`, que
  cumple.
- Cambios sin control: se instala desde la rama principal; lo auditado hoy puede ser otro mañana.

## 3. Qué conviene adaptar para S+ (ideas, escritas por nosotros)

1. **Ya hecho o preparado:** estados expuesto/limpio/desconocido y auditoría de lo que git sigue (parches de rea,
   portados a `core/laboratorio`); objetivos autorizados por ruta o sha256 y análisis dinámico con un «sí» aparte
   (`core/x2/reversa.py`).
2. **Distinguir «observado» de «derivado»** en cada hallazgo (campo `confidence` del parche 1). `Hallazgo`, en
   `core/laboratorio/adaptadores.py`, no lo tiene.
3. **Reglas de sala limpia** como política del Laboratorio: referencias que nunca se publican, sin tocar bundles ni
   APIs privadas, y un barrido del nombre original antes de entregar. En Asia deben ser negativas del motor o
   comprobaciones de código, no texto en el prompt.
4. **Solo apps propias o con permiso escrito**, la misma regla que ARTEX. Clonar una app ajena para publicarla queda
   fuera de S+.

No aplicar los 4 parches tal cual (motivo en `2_0_PLAN.md`, B7: el ejecutor corre fuera del motor).

## 4. Qué pediría tu «sí»

| # | Cosa | Recomendación |
|---|---|---|
| 1 | Clonar `morluto/rea` para auditarlo | **Hecho** con tu confirmación (554 MB; ver sección 6) |
| 2 | Instalar `rea-agents`, `frida`, Ghidra u otra herramienta | No hasta tener sandbox y un objetivo concreto |
| 3 | Auditar `replica-skill` con `/auditar` y cargarlo como skill (`core/x2/skills.py`) | No de momento |
| 4 | Analizar cualquier objetivo real | Solo tuyo o con permiso escrito, anotado en `reversa.objetivos` |
| 5 | Publicar algo reconstruido a partir de otra app | No |

## 5. Sin verificar

- Del original: el paquete publicado en npm, el binario de Windows, los 5 submódulos, el código de las 192
  dependencias y la mayor parte de `src/`.
- Del fork: `replica/server/*`, `wallets.js`, scripts de despliegue y `replica/integrations/rea`.
- De `replica-skill`: 9 de los 11 `SKILL.md`, 5 de los 6 scripts, `.claude-plugin/` y la fecha del último commit.
- Estrellas y forks: lo que mostraba la página, sin API.
- Lo legal: ningún término de servicio ni ley concreta se revisó.

## 6. Auditoría de `morluto/rea` (7-dic, clon espejo, solo lectura)

Copia: `C:\archivo_repos\morluto__rea.git` · HEAD `f72b5d6660a4217ac4abe9f803f188465adb8553` (main) · `rea-agents`
7.0.0 · MIT · 554 MB. Leído con `git show`, `ls-tree` y `grep`, sin checkout. Son búsquedas y lectura de partes de
unos 10 400 archivos: **no es una revisión línea por línea** y no encontrar algo no demuestra que no exista.

**Qué hace.** CLI y servidor MCP para ingeniería inversa: binarios nativos (Ghidra, Hopper, IDA, JEB, Rizin/Cutter),
APK, .NET, Java, JS/Electron, firmware, capturas de red, navegador (CDP, Playwright), procesos en vivo (GDB, Frida) y
apps de escritorio. Corre con los permisos de tu usuario; su `SECURITY.md` dice que **no es un sandbox** y que los
permisos los debe imponer el agente que lo llama.

**Dependencias e instalación.**
- 44 directas más `frida` opcional; 192 paquetes de producción en el lock (934 con desarrollo), todos del registro npm.
- Único script de instalación en producción: **`frida`** (permitido en `allowScripts`).
- `prepare` solo actúa en un checkout de desarrollo (parche de release-please y ganchos husky, que corren npm al
  hacer commit y push).
- `install.sh`: macOS y Linux, no Windows. Instala desde npm la última release; no usa sudo.
- 5 submódulos de terceros (binwalk, unblob, wakaru, ghidra-nativeaot, jadx-headless-mcp): **no están en el espejo**.
- El paquete npm lleva un binario para Windows (`rea-windows-x64.node`) que **no está en git**: solo está su código
  C++, así que desde el repo no se puede comprobar que coincidan.

**Red.**

| Cuándo | A dónde |
|---|---|
| Comandos en terminal, como mucho una vez al día | Registro npm, para avisar de versión nueva (proceso aparte). Se apaga con `NO_UPDATE_NOTIFIER=1` |
| `setup` si pides Hopper, y `update` | hopperapp.com; npm |
| Análisis web | El sitio objetivo (source maps, escenarios de navegador) |
| Escritorio remoto (AgentEnv) | El servicio que configures |
| MCP por HTTP (opcional) | Abre un puerto **sin TLS ni autenticación** |
| Ghidra, Cutter | Conexiones locales con token |

No encontré telemetría (busqué telemetry, analytics, posthog, sentry, opentelemetry en `src/`, `bridge/`, `native/`).

**¿Ejecuta código descargado?** Sí, por varias vías previstas:
- `mcp.json` de la raíz registra `npx -y rea-agents@7.0.0 mcp`: descarga y ejecuta sin preguntar si no está en caché.
  La versión va fijada, no sus bytes.
- `rea update` y `npx rea-agents@latest setup` instalan lo último publicado.
- `setup` puede bajar e instalar Hopper tras aprobarlo (verifica firma PGP; en Linux usa `apt-get`).
- Los `exec(compile(...))` de `bridge/` cargan archivos del propio paquete, no de la red.
- Los análisis dinámicos **ejecutan el objetivo**, y hay una orden de consola GDB sin restricciones.

**Legal.** El `DISCLAIMER.md` excluye saltarse DRM, licencias o anti-cheat, copiar software propietario y probar
sistemas sin autorización. Recuperar código no da derechos sobre él.

**En tu PC (Windows).** El soporte de Windows se declara experimental y limitado a Ghidra x64; Hopper no aplica. Pide
Node 22.23.4+, 24.22.1+ o 26.12.1+. No comprobé qué Node tienes.

**Valoración.** No vi señales de código malicioso en lo revisado. El riesgo está en su alcance: da a un agente poder
para ejecutar y tocar programas. Conectado a Claude Code o Asia sin límites, sería demasiado.

### Qué pediría tu «sí» para usarlo en S+

| # | «Sí» | Condición propuesta |
|---|---|---|
| 1 | Instalar Node (si falta) | Versión compatible |
| 2 | Instalar `rea-agents` desde npm, con tamaño antes | Versión fija 7.0.0, `--ignore-scripts --omit=optional` (sin frida; no probado que funcione así) |
| 3 | Instalar Ghidra y un JDK, con tamaños antes | Solo análisis estático al principio |
| 4 | Dónde corre | VM o contenedor sin red; el «sí» de Asia no limita lo que haga la herramienta |
| 5 | Cómo se conecta | Por el motor de permisos, nunca con su `setup` (escribe en la configuración de tus agentes) ni por HTTP; `NO_UPDATE_NOTIFIER=1` |
| 6 | Cada objetivo | Tuyo o con permiso escrito, anotado en `reversa.objetivos` |
| 7 | Análisis dinámico (frida, GDB, navegador, capturas) | Otro «sí» aparte; fuera al principio |

Recomendación: **no instalarlo todavía**. Primero define un objetivo propio concreto y el sandbox; sin eso no hay
qué probar.

Fuentes (7-dic-2026): <https://github.com/Replica-Dev-1/rea-ReplicaASI>,
<https://github.com/Jakeschincariol/replica-skill>.
