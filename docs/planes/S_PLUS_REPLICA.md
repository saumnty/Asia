# S+ · Informe sobre `rea` y `replica-skill`

Para Santiago. Solo lectura: páginas públicas de GitHub y los parches de `C:\archivo_repos\parches\rea\` (antes en
`docs\parches\rea\`, que ya no existe). **Nada se clonó, instaló ni ejecutó.** Lo que digo de cada repo es lo que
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
| 1 | Clonar `morluto/rea` en `C:\archivo_repos` (solo lectura) para auditarlo. Unos 286 MB (la API da 293 164 KB; un espejo puede variar). Falta tu confirmación | Sí, el original y no el fork |
| 2 | Instalar `rea-agents`, `frida`, Ghidra u otra herramienta | No hasta tener sandbox y un objetivo concreto |
| 3 | Auditar `replica-skill` con `/auditar` y cargarlo como skill (`core/x2/skills.py`) | No de momento |
| 4 | Analizar cualquier objetivo real | Solo tuyo o con permiso escrito, anotado en `reversa.objetivos` |
| 5 | Publicar algo reconstruido a partir de otra app | No |

## 5. Sin verificar

- El upstream `morluto/rea`: código, telemetría y paquete publicado en npm (la API solo confirma licencia MIT, que no
  es un fork y su tamaño).
- Del fork: `replica/server/*`, `wallets.js`, scripts de despliegue y `replica/integrations/rea`.
- De `replica-skill`: 9 de los 11 `SKILL.md`, 5 de los 6 scripts, `.claude-plugin/` y la fecha del último commit.
- Estrellas y forks: lo que mostraba la página, sin API.
- Lo legal: ningún término de servicio ni ley concreta se revisó.

Fuentes (7-dic-2026): <https://github.com/Replica-Dev-1/rea-ReplicaASI>,
<https://github.com/Jakeschincariol/replica-skill>.
