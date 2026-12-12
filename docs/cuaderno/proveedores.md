# Cuaderno: modelos y proveedores (ProviderRouter, capa de 2.0, gastos)

> **Borrador, revisar tras v2.0.** Describe el código del 12-dic. Las tablas salen de los comentarios del propio código. Si no coincide, manda el código.

## Qué hace

Elige qué modelo responde (local o externo), descarga el que sobra para que solo haya uno en memoria y apunta lo que cuesta dinero contra un tope.

## Archivo por archivo

| Archivo | Para qué |
|---|---|
| `providers/provider_router.py` | Arma el prompt, pasa la barrera de confidencialidad y elige modelo por dominio |
| `providers/ollama_provider.py` | Las llamadas a Ollama: opciones, contexto, corte por frases |
| `providers/ollama_models.py` | Un solo modelo de Ollama en memoria a la vez (ollama_one_model_at_a_time). |
| `providers/gemini_provider.py` | Cliente de Gemini (la clave sale solo del entorno) |
| `providers/openrouter_provider.py` | Cliente mínimo de OpenRouter por HTTP (API compatible con OpenAI), solo con la biblioteca estándar. |
| `providers/capa.py` | Capa común de proveedores de modelos (2.0, bloque 3). |
| `core/gastos/libro.py` | Libro de gastos: lo que cuesta dinero o cuota (proveedores externos, búsquedas de pago). |

## Funciones clave

- **`provider_router.ProviderRouter`** (`providers/provider_router.py:130`): La puerta única hacia los modelos.
- **`ollama_models.unload_others`** (`providers/ollama_models.py:27`): Descarga de memoria los demás modelos antes de cargar otro.
- **`capa.Capa`** (`providers/capa.py:251`): Un solo punto para pedir una respuesta a varios proveedores, en orden y con respaldo, apuntando el gasto.
- **`libro.LibroGastos`** (`core/gastos/libro.py:51`): Anota lo que cuesta dinero o cuota y niega al pasar el tope del día o del mes.

## Cómo se conecta

Brain y las acciones hablan con `ProviderRouter`; la barrera de confidencialidad está en [confidencial.md](confidencial.md). La capa de 2.0 todavía no la usa Brain salvo por el respaldo opcional de aprender (2.x).
