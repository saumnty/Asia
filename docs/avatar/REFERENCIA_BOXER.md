# Avatar de Asia · ficha de referencia de la boxer

Descripción física de la perra real (**es hembra**), para que el modelo 3D la imite. Sirve de fuente única:
`core/x2/avatar/boxer_forma.py` toma de aquí sus colores y proporciones. Rasgos y paleta **revisados contra las fotos**
de Santiago (1-ene-2027; las fotos están fuera del repo y no se copian). Las medidas siguen siendo aproximadas.

## 1. Rasgos

| Zona | Descripción |
|---|---|
| Raza y cuerpo | Boxer adulta/senior, robusta y rellenita, pecho ancho y profundo, cuello corto y grueso. |
| Pelaje | Leonado rojizo, corto y liso; lomo más oscuro; atigrado apenas en lomo y coronilla. |
| Máscara | Casi negra en el hocico y alrededor de los ojos. |
| Hocico | Corto, ancho y arrugado; belfos colgantes; mentón que adelanta. |
| Encanecido | Muy marcado: hocico, belfos, mentón y sobre los ojos. |
| Marcas blancas | Mentón, garganta y pechera ancha; dedos de las cuatro patas. Sin franja en la frente. |
| Orejas | Naturales, caídas, castaño muy oscuro, triangulares. |
| Cola | Larga, fina, sin cortar. |
| Ojos | Grandes, café oscuro; párpado superior algo caído; mirada tierna. |
| Frente | Arrugada: surco central, entrecejo y pliegues hacia el hocico. |

## 2. Paleta (hex)

| Uso | Hex | Notas |
|---|---|---|
| Pelaje (leonado rojizo) | `#A9632F` | Cuerpo, cuello, cabeza. |
| Lomo | `#87461F` | Más oscuro por arriba. |
| Pelaje claro | `#C4864C` | Vientre y parte baja de las patas. |
| Atigrado y arrugas | `#5E3418` | Sutil. |
| Máscara | `#2B211E` | Hocico y contorno de ojos. |
| Canas | `#B4ACA2` | Mezcladas en grano fino sobre la máscara. |
| Blanco | `#EFEAE0` | Mentón, pechera y dedos. |
| Orejas | `#3B2620` | |
| Ojos (iris) | `#3A2012` | Con dos brillos. |
| Nariz | `#1C1718` | |
| Labio · lengua · boca | `#3A2626` · `#C9707A` · `#3B1518` | |

## 3. Proporciones para el boceto (unidades relativas, el largo del cuerpo = 1.0)

| Parte | Medida | Notas |
|---|---|---|
| Largo del cuerpo (pecho a grupa) | 1.00 | Referencia. |
| Alto a la cruz | 0.70 | Boxer: casi cuadrado. |
| Ancho del pecho | 0.38 | Ancho y profundo. |
| Cabeza (largo) | 0.30 | Cuadrada y grande para el cuerpo. |
| Hocico (largo) | 0.10 | Corto: aprox. un tercio del largo de la cabeza. |
| Oreja (largo) | 0.14 | Caída, pegada a las mejillas. |
| Cola (largo) | 0.45 | Larga, sin cortar; sale algo alta y baja en curva. |

## 4. Lo que falta comparar

Es un modelo generado por código, no una escultura: conviene que lo mires junto a ella y digas qué cambiar (peso, largo
del cuerpo, forma de las manchas, cuánto cana). Casi todo son números en `PARAMETROS`, `PALETA` y `color()`.
