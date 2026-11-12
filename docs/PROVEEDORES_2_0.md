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
    "timeout": 120
  }
}
```

Notas:
- Los tokens son una estimación (~4 caracteres por token), no los de la factura.
- Un proveedor externo con costo mayor que 0 pregunta siempre; si nadie responde, se salta al siguiente.
- `logs/gastos.jsonl` guarda fecha, proveedor, tokens, USD y un hash del prompt; nunca el texto ni claves.
