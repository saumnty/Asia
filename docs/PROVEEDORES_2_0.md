# Configuración de la capa de proveedores (2.0)

Vive en `config/settings.json`, bajo la clave `proveedores_2_0`. Es opcional: sin ella se usan los valores por
defecto de `providers/capa.py` (`CONFIG_BASE`). La capa solo existe con `"asia_2_0": true` (apagado por defecto).

Este archivo no se toca solo: lo editas tú. El ejemplo de abajo lleva comentarios para explicarse, pero el JSON
real **no admite comentarios**: quítalos al copiarlo.

```jsonc
{
  "asia_2_0": true,
  "proveedores_2_0": {
    // Orden en que se prueban los proveedores, por dominio (modo normal).
    "cadenas": {
      "general": ["ollama", "gemini"],
      "codigo": ["ollama", "gemini"],
      "matematicas": ["ollama", "gemini"]
    },

    // Orden con calidad alta: nube primero.
    "cadenas_calidad": {
      "general": ["gemini", "openrouter", "ollama"],
      "codigo": ["openrouter", "gemini", "ollama"],
      "matematicas": ["openrouter", "gemini", "ollama"]
    },

    // USD por 1 millón de tokens. Sin tarifa, el costo es 0 y el control de gastos no corta nada.
    // Siguen en 0 hasta que pongas las reales; estos números son solo de ejemplo.
    "tarifas": {
      "gemini": { "entrada": 0.30, "salida": 2.50 }
    },

    // Topes en USD. Por defecto: 5 USD al mes, sin tope diario.
    // Aviso desde el 80 % (4 USD); al llegar al 100 % salta a un proveedor local o falla.
    // Poner solo "dia" NO quita el tope mensual; para quitarlo, "mes": null.
    "presupuesto": { "dia": null, "mes": 5.0 },

    // Segundos máximos por proveedor antes de pasar al siguiente.
    "timeout": 120,

    // OpenRouter: modelo (obligatorio para activarlo). La clave va SOLO en la variable de entorno
    // OPENROUTER_API_KEY; nunca en este archivo. La tarifa va en "tarifas": {"openrouter": {...}}.
    "openrouter": { "modelo": "proveedor/modelo" }
  }
}
```

Notas:
- Los tokens son una estimación (~4 caracteres por token), no los de la factura.
- Un proveedor externo con costo mayor que 0 pregunta siempre; si nadie responde, se salta al siguiente.
- Sin tarifa conocida, un proveedor externo pregunta siempre como dinero (se muestra 0,01 USD como importe mínimo; el USD registrado sigue en 0 hasta que pongas tarifas reales), y cada llamada se cuenta con sus tokens. Opcional: `"limites_uso": {"llamadas_mes": 100, "tokens_mes": 500000}` corta los externos al llegar al tope (por defecto sin tope).
- `max_tokens` negativo, NaN, infinito o no numérico se descarta y se estima con 500 tokens de salida.
- Una llamada que sale y falla (timeout, excepción, respuesta vacía) se registra con el costo estimado de la entrada.
- Ollama cuenta como local solo si `ollama_host` es loopback (`localhost`, `127.0.0.1`, `::1`); si no, es externo.
- Líneas de `gastos.jsonl` con USD NaN, infinito o negativo se ignoran al sumar.
- `logs/gastos.jsonl` guarda fecha, proveedor, tokens, USD y un hash del prompt; nunca el texto ni claves.

## Libro de gastos y OpenRouter (fase F2)

- `core/gastos/libro.py` (`LibroGastos`) lleva `logs/gastos.jsonl`: una línea por gasto (fecha, tipo, concepto corto, USD, unidades, hash), nunca texto ni claves. La capa lo usa por dentro (`RegistroGastos` es un envoltorio fino y el archivo conserva su formato).
- Límites por defecto en `config/defaults.json`, clave `gastos`: `{"usd_dia": 0.5, "usd_mes": 5, "busquedas_dia": 30, "aviso": 0.8}`. Al llegar a cualquier tope se niega (nivel dinero); sin límites o con uno en 0, se niega todo lo que cuesta. Aviso al 80 %, una vez por día/mes. `/gastos` (en `core/gastos/comandos.py`, aún sin conectar a Brain) muestra el resumen.
- La capa conserva su `presupuesto` (`dia`/`mes`); si el libro no trae límites propios, usa ese.
- `providers/openrouter_provider.py`: cliente HTTP mínimo (urllib, API compatible con OpenAI) con transporte inyectable. Clave en `OPENROUTER_API_KEY`; no se guarda ni sale en repr, errores, logs ni bitácoras. Errores HTTP, de conexión o timeout hacen que la capa salte al respaldo.
- Camino de un envío a OpenRouter: motor de permisos (dinero con importe estimado: pregunta siempre; en modo local o sin nadie, se niega) → filtro de secretos → envío → bitácora de envíos externos (`logs/external_audit.jsonl`) → libro con el `usage` real de la respuesta (su `cost` en USD, o la tarifa con los tokens reales).
- `tools/run_command.py` (comandos con permiso del motor) no aísla archivos ni red en Windows; ver su cabecera.
