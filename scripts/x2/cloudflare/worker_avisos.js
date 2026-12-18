// Asia · Cloudflare (T) · Worker de avisos y webhooks. Lo escribió Asia; NO lo despliega ella (lo haces tú con wrangler).
// Principio: Asia NUNCA recibe conexiones entrantes por aquí. Los webhooks se guardan en una cola (KV) y Asia los RECOGE con una
// petición firmada saliente. Los avisos salientes son texto corto sin datos privados.
// Secretos (wrangler secret put): ASIA_AVISO_SECRETO, WEBHOOK_SECRETO. Variable: DESTINO_AVISO (URL de tu servicio de notificaciones).
// Nada de esto se probó contra Cloudflare real.
const VENTANA_S = 60, MAX_CUERPO = 4000, MAX_AVISO = 140, MAX_COLA = 50;

async function hmacHex(secreto, bytes) {
  const llave = await crypto.subtle.importKey('raw', new TextEncoder().encode(secreto), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  const firma = new Uint8Array(await crypto.subtle.sign('HMAC', llave, bytes));
  return Array.from(firma, (b) => b.toString(16).padStart(2, '0')).join('');
}

function iguales(a, b) {                         // comparación de tiempo constante
  if (a.length !== b.length) { return false; }
  let r = 0;
  for (let i = 0; i < a.length; i++) { r |= a.charCodeAt(i) ^ b.charCodeAt(i); }
  return r === 0;
}

async function leerFirmado(request, secreto, cabecera) {
  const cuerpo = new Uint8Array(await request.arrayBuffer());
  if (!secreto || cuerpo.length > MAX_CUERPO) { return null; }
  const firma = request.headers.get(cabecera) || '';
  if (!iguales(firma, await hmacHex(secreto, cuerpo))) { return null; }
  try {
    const datos = JSON.parse(new TextDecoder().decode(cuerpo));
    if (typeof datos.ts !== 'number' || Math.abs(Date.now() / 1000 - datos.ts) > VENTANA_S * 5) { return null; }
    return datos;
  } catch (e) { return null; }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === 'POST' && url.pathname === '/aviso') {            // Asia -> celular
      const d = await leerFirmado(request, env.ASIA_AVISO_SECRETO, 'x-asia-firma');
      if (!d || typeof d.texto !== 'string' || d.texto.length > MAX_AVISO || !env.DESTINO_AVISO) { return new Response('no', { status: 400 }); }
      await fetch(env.DESTINO_AVISO, { method: 'POST', body: d.texto });
      return new Response('ok');
    }
    if (request.method === 'POST' && url.pathname === '/webhook') {         // un servicio -> cola (Asia la recoge)
      const d = await leerFirmado(request, env.WEBHOOK_SECRETO, 'x-firma');
      if (!d || typeof d.texto !== 'string' || typeof d.id !== 'string') { return new Response('no', { status: 400 }); }
      const cola = JSON.parse((await env.COLA.get('cola')) || '[]');
      cola.push({ texto: d.texto.slice(0, 500), id: d.id, ts: d.ts });
      await env.COLA.put('cola', JSON.stringify(cola.slice(-MAX_COLA)));
      return new Response('ok');
    }
    if (request.method === 'POST' && url.pathname === '/recoger') {         // Asia (saliente) vacía la cola
      const d = await leerFirmado(request, env.ASIA_AVISO_SECRETO, 'x-asia-firma');
      if (!d) { return new Response('no', { status: 400 }); }
      const cola = (await env.COLA.get('cola')) || '[]';
      await env.COLA.put('cola', '[]');
      return new Response(cola, { headers: { 'content-type': 'application/json' } });
    }
    return new Response('no existe', { status: 404 });
  },
};
