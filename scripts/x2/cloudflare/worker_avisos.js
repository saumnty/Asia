// Asia · Cloudflare (T) · Worker de avisos y webhooks. Lo escribió Asia; NO lo despliega ella (lo haces tú con wrangler).
// Principio: Asia NUNCA recibe conexiones entrantes por aquí. Los webhooks se guardan en una cola (KV) y Asia los RECOGE con una
// petición firmada saliente. Los avisos salientes son texto corto sin datos privados.
// Secretos (wrangler secret put): ASIA_AVISO_SECRETO, WEBHOOK_SECRETO. Variable: DESTINO_AVISO (URL de tu servicio de notificaciones).
// Nada de esto se probó contra Cloudflare real.
const VENTANA_S = 60, NONCE_TTL_S = 120, MAX_CUERPO = 4000, MAX_AVISO = 140, MAX_COLA = 50;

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

// La ruta va DENTRO de lo firmado (un cuerpo de /aviso no vale en /recoger) y cada nonce se acepta una sola vez (KV con TTL).
async function leerFirmado(request, env, secreto, cabecera, ruta) {
  const cuerpo = new Uint8Array(await request.arrayBuffer());
  if (!secreto || cuerpo.length > MAX_CUERPO) { return null; }
  const firma = request.headers.get(cabecera) || '';
  if (!iguales(firma, await hmacHex(secreto, cuerpo))) { return null; }
  try {
    const datos = JSON.parse(new TextDecoder().decode(cuerpo));
    if (datos.ruta !== ruta || typeof datos.nonce !== 'string' || !/^[A-Za-z0-9_-]{16,64}$/.test(datos.nonce)) { return null; }
    if (typeof datos.ts !== 'number' || !Number.isFinite(datos.ts) || Math.abs(Date.now() / 1000 - datos.ts) > VENTANA_S) { return null; }
    const clave = 'n:' + datos.nonce;
    if (await env.COLA.get(clave)) { return null; }
    await env.COLA.put(clave, '1', { expirationTtl: NONCE_TTL_S });
    return datos;
  } catch (e) { return null; }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === 'POST' && url.pathname === '/aviso') {            // Asia -> celular
      const d = await leerFirmado(request, env, env.ASIA_AVISO_SECRETO, 'x-asia-firma', '/aviso');
      if (!d || typeof d.texto !== 'string' || d.texto.length > MAX_AVISO || !env.DESTINO_AVISO) { return new Response('no', { status: 400 }); }
      await fetch(env.DESTINO_AVISO, { method: 'POST', body: d.texto });
      return new Response('ok');
    }
    if (request.method === 'POST' && url.pathname === '/webhook') {         // un servicio -> cola (Asia la recoge)
      const d = await leerFirmado(request, env, env.WEBHOOK_SECRETO, 'x-firma', '/webhook');
      if (!d || typeof d.texto !== 'string' || typeof d.id !== 'string') { return new Response('no', { status: 400 }); }
      const cola = JSON.parse((await env.COLA.get('cola')) || '[]');
      cola.push({ texto: d.texto.slice(0, 500), id: d.id, ts: d.ts });
      await env.COLA.put('cola', JSON.stringify(cola.slice(-MAX_COLA)));
      return new Response('ok');
    }
    if (request.method === 'POST' && url.pathname === '/recoger') {         // Asia (saliente) vacía la cola
      const d = await leerFirmado(request, env, env.ASIA_AVISO_SECRETO, 'x-asia-firma', '/recoger');
      if (!d) { return new Response('no', { status: 400 }); }
      const cola = (await env.COLA.get('cola')) || '[]';
      await env.COLA.put('cola', '[]');
      // La respuesta va firmada: lo que Asia recoge se verifica antes de tratarlo como dato (y sigue siendo dato ajeno).
      return new Response(cola, { headers: { 'content-type': 'application/json', 'x-respuesta-firma': await hmacHex(env.ASIA_AVISO_SECRETO, new TextEncoder().encode(cola)) } });
    }
    return new Response('no existe', { status: 404 });
  },
};
