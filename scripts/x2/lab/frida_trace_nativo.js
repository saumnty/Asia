// Asia · Laboratorio S+ · traza SOLO LECTURA para Windows/Linux (Frida 17). Se carga con: frida -f <muestra> -l frida_trace_nativo.js
// Solo observa: no cambia argumentos ni valores de retorno y no llama a nada. Cada línea sale como «ASIA|tipo|dato» (dato, no orden).
// Tope de eventos para que una muestra hostil no llene el disco.
'use strict';
var MAX_EVENTOS = 2000, n = 0;

function emitir(tipo, dato) {
  if (n >= MAX_EVENTOS) { return; }
  n += 1;
  console.log('ASIA|' + tipo + '|' + String(dato).replace(/[\r\n|]/g, ' ').slice(0, 200));
  if (n === MAX_EVENTOS) { console.log('ASIA|aviso|tope de eventos alcanzado'); }
}

function exportada(modulo, nombre) {
  try { return Process.getModuleByName(modulo).getExportByName(nombre); } catch (e) { return null; }
}

function observar(modulo, nombre, alEntrar) {
  var dir = exportada(modulo, nombre);
  if (dir === null) { return; }
  try { Interceptor.attach(dir, { onEnter: alEntrar }); } catch (e) { emitir('aviso', 'no pude observar ' + nombre); }
}

if (Process.platform === 'windows') {
  observar('kernel32.dll', 'CreateFileW', function (a) { emitir('archivo', a[0].readUtf16String()); });
  observar('kernel32.dll', 'CreateProcessW', function (a) { emitir('proceso', (a[1].isNull() ? '' : a[1].readUtf16String()) || a[0].readUtf16String()); });
  observar('advapi32.dll', 'RegSetValueExW', function (a) { emitir('registro', a[1].readUtf16String()); });
  observar('kernel32.dll', 'LoadLibraryW', function (a) { emitir('biblioteca', a[0].readUtf16String()); });
  observar('ws2_32.dll', 'connect', function (a) {
    try { emitir('red', 'connect puerto ' + ((a[1].add(2).readU8() << 8) | a[1].add(3).readU8())); } catch (e) { emitir('red', 'connect'); }
  });
  observar('winhttp.dll', 'WinHttpConnect', function (a) { emitir('red', 'WinHttpConnect ' + a[1].readUtf16String()); });
} else {
  observar('libc.so.6', 'open', function (a) { emitir('archivo', a[0].readUtf8String()); });
  observar('libc.so.6', 'execve', function (a) { emitir('proceso', a[0].readUtf8String()); });
  observar('libc.so.6', 'connect', function () { emitir('red', 'connect'); });
}
emitir('inicio', 'traza lista en ' + Process.platform);
