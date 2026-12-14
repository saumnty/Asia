from google import genai
import sys

# La consola de Windows (cp1252) no tiene emojis ni "≤": que imprimirlos no tumbe el check.
for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")

client = genai.Client()

response = client.models.generate_content(
    model="gemini-2.5-flash",
    contents="Responde exactamente: Gemini funcionando"
)

print(response.text)