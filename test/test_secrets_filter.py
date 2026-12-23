"""Paso 4 de la fase G: secretos en lo que sale hacia un proveedor externo."""
import pytest

from config.settings_manager import read_json
from core.paths import DEFAULTS_FILE
from core.provenance import USUARIO, Fragment, request_sources
from core.secrets_filter import redact, safe_error
from test_confidential_policy import make_router, sent_to_gemini

pytestmark = pytest.mark.usefixtures("con_si_por_sesion")


GOOGLE_KEY = "AIza" + "S" * 35


@pytest.mark.parametrize(
    "text, kind",
    [
        (f"mi clave es {GOOGLE_KEY}", "clave de Google/Gemini"),
        ("usa sk-proj-" + "a1B2" * 8, "clave de OpenAI"),
        ("sk-ant-api03-" + "x" * 30, "clave de Anthropic"),
        ("token ghp_" + "A" * 36, "token de GitHub"),
        ("AKIA" + "ABCDEFGHIJKLMNOP" + " es de AWS", "clave de AWS"),
        ("xoxb-1234567890-abcdef", "token de Slack"),
        ("Authorization: Bearer abcdefghijklmnopqrstuvwxyz123", "token Bearer"),
        ("DATABASE_PASSWORD=hunter2hunter2", "variable secreta (.env)"),
        ("contraseña: hunter2hunter2", "contraseña"),
        ("-----BEGIN RSA PRIVATE KEY-----\nMIIEpAIBAAKCAQEA\n-----END RSA PRIVATE KEY-----", "llave privada"),
    ],
)
def test_detecta_y_redacta(text, kind):
    redacted, found = redact(text)

    assert found and found[0] == kind
    assert f"[SECRETO REDACTADO: {kind}]" in redacted


def test_texto_normal_no_cambia():
    text = "explica la función promedio de moda.py y por qué falla con listas vacías"

    assert redact(text) == (text, [])


def test_la_clave_de_gemini_del_entorno_se_busca_tal_cual(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "clave-rara-sin-formato-123")

    redacted, found = redact("la clave es clave-rara-sin-formato-123, ¿sirve?")

    assert "clave-rara-sin-formato-123" not in redacted
    assert "clave de Gemini del entorno" in found
    assert "clave-rara" not in safe_error(RuntimeError("401 clave-rara-sin-formato-123 inválida"))


def test_politica_por_defecto_redactar():
    assert read_json(DEFAULTS_FILE)["external_secret_policy"] == "redact"


def test_router_redacta_aunque_el_envio_sea_exportable():
    router = make_router()

    with request_sources(Fragment(USUARIO, "x")):
        answer = router.ask(f"¿por qué falla con {GOOGLE_KEY}?")

    assert GOOGLE_KEY not in sent_to_gemini(router)
    assert "[SECRETO REDACTADO: clave de Google/Gemini]" in sent_to_gemini(router)
    assert answer.startswith("[Modo confidencial] Redacté antes de enviar a gemini: clave de Google/Gemini.")


def test_router_bloquea_con_politica_block():
    router = make_router(external_secret_policy="block")

    with request_sources(Fragment(USUARIO, "x")):
        answer = router.ask(f"¿por qué falla con {GOOGLE_KEY}?")

    assert router.providers["gemini"].received == []
    assert "No envié esto a gemini: contiene secretos (clave de Google/Gemini)" in answer
    assert answer.endswith("respuesta de ollama")


def test_tambien_con_autorizacion_de_una_vez():
    router = make_router()

    with request_sources(Fragment(USUARIO, "x"), Fragment("adjunto", "TOKEN=abcdefghijk")):
        router.ask("revisa\nTOKEN=abcdefghijk")

    router.prepare_authorization()
    router.send_authorized()

    assert "abcdefghijk" not in sent_to_gemini(router)


def test_el_error_de_gemini_no_muestra_la_clave(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "clave-rara-sin-formato-123")
    router = make_router(fallback=None)
    router.providers["gemini"].fail = RuntimeError("API key clave-rara-sin-formato-123 not valid")

    with request_sources(Fragment(USUARIO, "hola")):
        answer = router.ask("hola")

    assert "clave-rara-sin-formato-123" not in answer
    assert answer.startswith("Error usando provider gemini:")


# --- Códigos de verificación, PIN, tarjetas y tokens (datos inventados; tarjetas de prueba públicas) -----------

TELEGRAM = "123456789:" + "AAE" + "x" * 32
NVIDIA = "nvapi-" + "a1B2" * 10


@pytest.mark.parametrize("texto, secreto", [
    ("tu código es 123456", "123456"),
    ("Tu codigo es: 4821.", "4821"),
    ("su clave es 908172", "908172"),
    ("Código de verificación: 1234", "1234"),
    ("código de un solo uso 55667788", "55667788"),
    ("your verification code is 123 456", "123 456"),
    ("security code: 123-456, expira pronto", "123-456"),
    ("OTP 246810", "246810"),
    ("G-135790 is your Google verification code", "135790"),
    ("864209 es tu código de Facebook", "864209"),
])
def test_codigos_de_verificacion_solo_tapan_las_cifras(texto, secreto):
    tapado, hallados = redact(texto)

    assert hallados == ["código de verificación"]
    assert tapado == texto.replace(secreto, "[SECRETO REDACTADO: código de verificación]")


@pytest.mark.parametrize("texto, secreto", [
    ("PIN: 1234", "1234"),
    ("mi NIP es 4821", "4821"),
    ("el pin de la tarjeta es 9087", "9087"),
    ("CVV 123", "123"),
    ("cvc=4567", "4567"),
])
def test_pin_cvv_y_nip(texto, secreto):
    tapado, hallados = redact(texto)

    assert hallados == ["PIN/CVV/NIP"]
    assert secreto not in tapado


@pytest.mark.parametrize("numero", [
    "4111111111111111", "4111 1111 1111 1111", "4111-1111-1111-1111", "5555555555554444",
    "378282246310005", "3782 822463 10005", "6011111111111117", "30569309025904", "4222222222222",
])
def test_tarjetas_que_pasan_luhn(numero):
    tapado, hallados = redact(f"mi tarjeta {numero}.")

    assert hallados == ["número de tarjeta"]
    assert tapado == "mi tarjeta [SECRETO REDACTADO: número de tarjeta]."


@pytest.mark.parametrize("texto, tipo", [
    (f"el bot usa {TELEGRAM}", "token de Telegram"),
    (f"https://api.telegram.org/bot{TELEGRAM}/getMe", "token de Telegram"),
    (f"clave {NVIDIA}", "token de NVIDIA"),
])
def test_tokens_de_telegram_y_nvidia(texto, tipo):
    tapado, hallados = redact(texto)

    assert hallados == [tipo] and TELEGRAM not in tapado and NVIDIA not in tapado


@pytest.mark.parametrize("texto", [
    # teléfonos
    "llámame al 55 1234 5678", "+52 55 1234 5678", "+52 1 55 1234 5678", "tel. 5512345678",
    # años, códigos que no son de un solo uso, pines de una placa
    "el código es de 2024", "tu código postal es 05300", "código de error 404", "en 1969 llegamos a la Luna",
    "conecta el pin 13 al LED", "PIN = 5", "la clave del éxito en 2025", "el pingüino 1234",
    # IDs, fechas, decimales y números que no son tarjetas
    "pedido 4111111111111112",                      # no pasa Luhn
    "marca de tiempo 1700000000000",                # pasa o no Luhn, no empieza como tarjeta
    "ID 9999999999999995", "0000000000000000",
    "550e8400-e29b-41d4-a716-446655440000", "0.4111111111111111", "ref-4111111111111111",
    "41111111111111111111",                         # 20 cifras
    "4111 1111-1111 1111",                          # separadores mezclados
    "commit 4111111111111111abc",
    "hora 12:34:56, puerto 11434",
    "nvapi-corta y 123456:corto",
])
def test_no_hay_falsos_positivos(texto):
    assert redact(texto) == (texto, [])


def test_redactar_dos_veces_los_tipos_nuevos_no_cambia_nada():
    texto = f"tu código es 123456, PIN 9087, 4111 1111 1111 1111, {TELEGRAM}"
    una, hallados = redact(texto)

    assert len(hallados) == 4
    assert redact(una) == (una, [])


def test_el_laboratorio_no_busca_datos_personales_en_el_codigo():
    from core.laboratorio import exposicion

    tipos = {tipo for tipo, _ in exposicion.PATRONES}

    assert not tipos & {"código de verificación", "PIN/CVV/NIP", "número de tarjeta"}
    assert {"token de Telegram", "token de NVIDIA"} <= tipos


# --- Variables de entorno con nombre de secreto (valores inventados) ------------------------------------------


@pytest.mark.parametrize("nombre", [
    "OPENROUTER_API_KEY", "TELEGRAM_BOT_TOKEN", "CLIENT_SECRET", "DB_PASSWORD", "mi_token_local",
])
def test_se_oculta_el_valor_de_cualquier_variable_con_nombre_de_secreto(monkeypatch, nombre):
    monkeypatch.setenv(nombre, "valor-inventado-ZZ91")

    tapado, hallados = redact("falló con valor-inventado-ZZ91 al entrar")

    assert tapado == "falló con [SECRETO REDACTADO: variable de entorno secreta] al entrar"
    assert hallados == ["variable de entorno secreta"]
    assert "inventado" not in safe_error(RuntimeError("401: valor-inventado-ZZ91"))


@pytest.mark.parametrize("nombre, valor", [
    ("MONITOR_DE_PRUEBA", "valor-inventado-ZZ91"),     # el nombre no dice que sea secreto
    ("MAX_TOKENS_PRUEBA", "4096"),                      # demasiado corto para ser un secreto
    ("SSH_KEY_PRUEBA", r"C:\Users\nadie\.ssh\id_prueba"),  # una ruta, no la clave
])
def test_lo_que_no_es_un_secreto_del_entorno_no_se_tapa(monkeypatch, nombre, valor):
    monkeypatch.setenv(nombre, valor)
    texto = f"mira {valor} por favor"

    assert redact(texto) == (texto, [])


def test_un_valor_contenido_en_otro_no_deja_el_resto_a_la_vista(monkeypatch):
    monkeypatch.setenv("CORTO_TOKEN", "abcd1234efgh")
    monkeypatch.setenv("LARGO_TOKEN", "abcd1234efgh-y-la-cola-secreta")

    tapado, _ = redact("uso abcd1234efgh-y-la-cola-secreta")

    assert "cola" not in tapado


# --- Revisión de Opus (14-dic): tiempo, fugas, falsos positivos y doble redacción ------------------------------


@pytest.mark.parametrize("inicio", ["OTP", "tu código", "PIN", "mi NIP es", "your code", "código de verificación"])
def test_muchos_espacios_no_cuelgan_el_filtro(inicio):
    import time

    texto = inicio + " " * 20_000 + "x"
    empieza = time.perf_counter()

    assert redact(texto) == (texto, [])
    assert time.perf_counter() - empieza < 2


@pytest.mark.parametrize("texto, secreto", [
    ("Tu código de verificación de Google es 123456", "123456"),
    ("Tu código de WhatsApp: 123-456", "123-456"),
    ("482913 es el código de verificación", "482913"),
    ("Tu token es 482913", "482913"),
    ("Your one-time password is 482913", "482913"),
    ("2FA code: 482913", "482913"),
    ("mi PIN es el 1234", "1234"),
    ("el pin es 1234", "1234"),
    ("el PIN de la tarjeta de débito es 9087", "9087"),
    ("código de seguridad (CVV): 123", "123"),
    ("el código de seguridad de mi tarjeta es 123", "123"),
])
def test_formas_reales_que_se_escapaban(texto, secreto):
    tapado, hallados = redact(texto)

    assert len(hallados) == 1 and secreto not in tapado


@pytest.mark.parametrize("texto", [
    "Your code is 2024 compliant", "your code: 1234 lines changed", "tu código es 1234 veces mejor",
    "su clave es 1234 de 5000 pasos", "pin 100 del chip", "el pin de datos 4500", "CVV del lote 2024",
    "Ticks : 639012345678901232",
])
def test_falsos_positivos_de_codigo_y_salida_de_comandos(texto):
    assert redact(texto) == (texto, [])


@pytest.mark.parametrize("texto", [
    "Tu clave: 482913",
    "NVIDIA_API_KEY=" + NVIDIA,
    "token=" + TELEGRAM,
    "password: 4111111111111111",
    "API_KEY=" + GOOGLE_KEY,
])
def test_lo_ya_tapado_no_se_vuelve_a_tapar(texto):
    una, hallados = redact(texto)

    assert len(hallados) == 1
    assert una.count("REDACTADO") == 1
    assert redact(una) == (una, [])


def test_dos_tokens_de_telegram_pegados_se_tapan_a_la_primera():
    tapado, hallados = redact(TELEGRAM + TELEGRAM)

    assert len(hallados) == 2 and "AAE" not in tapado


def test_con_politica_block_un_codigo_no_sale():
    router = make_router(external_secret_policy="block")

    with request_sources(Fragment(USUARIO, "x")):
        router.ask("tu código es 123456, ¿qué hago?")

    assert router.providers["gemini"].received == []


def test_la_variable_secreta_no_es_cuadratica():
    import time

    from core.secrets_filter import redact

    inicio = time.monotonic()
    redact("aKEY" * 250_000)                                     # 1 MB en una sola línea
    assert time.monotonic() - inicio < 5


def test_json_y_lenguaje_natural_tapan_la_contrasena():
    from core.secrets_filter import redact

    for texto in ('"api_key": "abcdefghijkl"', "mi contraseña es hunter2hunter2", "my password is hunter2hunter2"):
        limpio, found = redact(texto)
        assert found and "abcdefghijkl" not in limpio and "hunter2" not in limpio, texto

    assert redact("la clave es importante y el token es nuevo")[1] == []


def test_valores_de_entorno_con_espacios_rutas_y_numeros(monkeypatch):
    from core.secrets_filter import redact

    monkeypatch.setenv("MI_SECRET_X", "  abcdefgh1234  ")
    monkeypatch.setenv("OTRA_KEY_Y", "/usr/local/bin")
    monkeypatch.setenv("PASSWORD_HINT", "12345678")
    assert "abcdefgh1234" not in redact("el valor abcdefgh1234 sale")[0]
    assert redact("ruta /usr/local/bin/python")[0] == "ruta /usr/local/bin/python"
    assert redact("pedido 4111111112345678x")[0].startswith("pedido 41111111")             # el valor no se parte por dentro
    assert redact("clave 12345678.")[1]

def test_el_json_de_gitleaks_ya_tapado_no_se_estropea():
    """gitleaks --redact escribe "Secret": "REDACTED"; taparlo otra vez rompería el JSON que Asia lee."""
    texto = '[{"RuleID": "github-pat", "Secret": "REDACTED", "Match": "REDACTED"}]'

    assert redact(texto)[0] == texto


@pytest.mark.parametrize("texto", [
    "Código: 123456", "código = 482913", "tu código\u00a0es\u00a0123456", "123\u00a0456 es tu código de Google",
    "tu código\u202fes 123 456", "code: 482913",
    "tarjeta 4111.1111.1111.1111", "tarjeta 4111\u00a01111\u00a01111\u00a01111", "4111 1111 1111 1111", "3782.822463.10005",
])
def test_codigos_y_tarjetas_con_espacio_duro_dos_puntos_o_puntos_no_se_escapan(texto):
    limpio, tipos = redact(texto)

    assert tipos and not any(c in limpio for c in ("123456", "482913", "4111", "3782", "822463"))


@pytest.mark.parametrize("texto", [
    "#define PIN 1234", "#  define PIN 4821", "  #define PIN 12345678", "código de error: 5000", "código 1234",
    "4111.1111.1111.1112",                                    # no pasa Luhn
])
def test_lo_que_no_es_un_secreto_se_queda(texto):
    assert redact(texto) == (texto, [])


def test_un_pin_de_verdad_sigue_tapado_aunque_haya_un_define_antes():
    assert redact("#define LED 13\nmi PIN: 4821")[0] == "#define LED 13\nmi PIN: [SECRETO REDACTADO: PIN/CVV/NIP]"


def test_redact_messages_tapa_name_tool_calls_y_partes_pero_no_el_role():
    from core.secrets_filter import redact_messages

    mensajes = [{"role": "assistant", "content": None, "name": GOOGLE_KEY,
                 "tool_calls": [{"id": "1", "function": {"name": "f", "arguments": '{"k": "sk-ant-' + "x" * 30 + '"}'}}]},
                {"role": "user", "content": [{"type": "text", "text": f"mi clave {GOOGLE_KEY}"}, {"type": "image", "n": 3}]}]
    limpios, tipos = redact_messages(mensajes)

    assert "AIza" not in str(limpios) and "sk-ant" not in str(limpios)
    assert limpios[0]["content"] == "" and limpios[0]["role"] == "assistant" and limpios[1]["role"] == "user"
    assert limpios[0]["tool_calls"][0]["id"] == "1" and limpios[1]["content"][1] == {"type": "image", "n": 3}
    assert sorted(tipos) == ["clave de Anthropic", "clave de Google/Gemini", "clave de Google/Gemini"]
    assert mensajes[0]["name"] == GOOGLE_KEY                  # el original no se toca


def test_codigos_con_ancho_cero_y_pin_o_codigo_entre_comillas_no_se_escapan():
    for texto in ("tu código es\u200b482913", 'args {"pin":"4821"}', '{"code": "482913"}', "pin='4821'"):
        limpio, tipos = redact(texto)
        assert tipos and "4821" not in limpio and "482913" not in limpio, texto


def test_un_pin_sin_fin_de_linea_no_tarda_tiempo_cuadratico():
    import time

    inicio = time.perf_counter()
    redact("PIN: 1234 " * 40000)
    assert time.perf_counter() - inicio < 5


def test_redact_messages_deja_las_imagenes_y_limita_la_profundidad():
    from core.secrets_filter import redact_messages

    imagen = "AIza" + "S" * 35                                     # base64 que casualmente parece una clave
    limpios, _ = redact_messages([{"role": "user", "content": "x", "images": [imagen]}])
    assert limpios[0]["images"] == [imagen]

    hondo = "fin"
    for _ in range(40):
        hondo = [hondo]

    limpios, tipos = redact_messages([{"role": "user", "content": hondo}])
    assert "estructura demasiado honda" in tipos and "fin" not in str(limpios)
