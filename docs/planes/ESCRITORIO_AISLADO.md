# X1 · Escritorio aislado (diseño; módulo simulado en `core/x2/escritorio_aislado.py`)

Asia trabaja en un Linux en contenedor (Xvfb + noVNC + navegador), sin tocar tu escritorio ni verse en tu pantalla. Tú lo
miras o lo tomas desde el navegador, en 127.0.0.1. Completa la sección 9 de `2x_DISENO.md`. **X3 no aplica**: tu Windows es
Home. X2 (nube) sigue sin diseñar.

## Forma

    tu navegador ── 127.0.0.1:6080 ──> [relevo] ──(red interna)──> [escritorio: Xvfb + x11vnc + noVNC]

- El escritorio está en una red `--internal`: no sale a internet ni publica puertos.
- Docker no publica puertos de una red interna, por eso hace falta el **relevo** (un reenviador mínimo), unido a las dos
  redes. Es lo único publicado, y solo en 127.0.0.1.
- Sin root, `--cap-drop ALL`, `no-new-privileges`, raíz de solo lectura, sin `--privileged` ni socket de Docker.
- Montajes: `data/aislado/entrada` (solo lectura) y `data/aislado/salida`. Nada más del disco.
- Topes: 1 GB de RAM, 2 CPU, 256 procesos (medir antes: con ~1,7 GB libres no convive con el 7B).
- Imágenes fijadas por `sha256` en tus ajustes; con backend real no hay valor por defecto.

## Permisos

| Acción | Cuándo pregunta |
|---|---|
| arrancar | cada vez, enseñando las órdenes |
| apagar | no (solo quita lo que creó) |
| meter o sacar un archivo | cada vez (pendiente: hoy no hay comando) |
| dar red | pendiente; por defecto ninguna |

## Interfaz

`Backend.correr(argv: list) -> bool`. Hoy solo `BackendSimulado`. Un backend real correría cada lista con `subprocess` sin
shell. Para servir de sandbox a `/skills correr`, `/cli correr` y `/reversa` falta un `runner` (`sandbox = True`,
`red = False`) que copie la carpeta dentro, compruebe el hash allí y devuelva el texto.

## Lo que no está comprobado

Ninguna orden se ha ejecutado contra Docker. Falta verificar: `--internal` con el relevo en Docker Desktop para Windows,
que la imagen soporte raíz de solo lectura, cómo se entrega la contraseña de VNC, y la RAM real.

## Pide tu «sí»

WSL2 (administrador y reinicio), Docker o Podman (tamaño y licencia antes), las dos imágenes (nombre, `sha256`, peso),
lo que se instale dentro y la primera corrida delante de ti.
