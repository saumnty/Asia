// Asia · Laboratorio S+ · traza SOLO LECTURA para Android (Frida 17, emulador sin red). Se carga con:
//   frida -U -f <paquete> -l frida_trace_android.js
// Observa y deja pasar todo: llama a la implementación original con los mismos argumentos. Líneas «ASIA|tipo|dato» (dato, no orden).
'use strict';
var MAX_EVENTOS = 2000, n = 0;

function emitir(tipo, dato) {
  if (n >= MAX_EVENTOS) { return; }
  n += 1;
  console.log('ASIA|' + tipo + '|' + String(dato).replace(/[\r\n|]/g, ' ').slice(0, 200));
  if (n === MAX_EVENTOS) { console.log('ASIA|aviso|tope de eventos alcanzado'); }
}

Java.perform(function () {
  function observar(clase, metodo, describir) {
    try {
      var C = Java.use(clase);
      C[metodo].overloads.forEach(function (sobrecarga) {
        sobrecarga.implementation = function () {
          try { emitir(describir[0], clase + '.' + metodo + describir[1](arguments)); } catch (e) {}
          return sobrecarga.apply(this, arguments);
        };
      });
    } catch (e) { emitir('aviso', 'no pude observar ' + clase + '.' + metodo); }
  }
  observar('java.net.URL', 'openConnection', ['red', function () { return ''; }]);
  observar('java.lang.Runtime', 'exec', ['proceso', function (a) { return ' ' + a[0]; }]);
  observar('javax.crypto.Cipher', 'getInstance', ['cifrado', function (a) { return ' ' + a[0]; }]);
  observar('dalvik.system.DexClassLoader', '$init', ['carga', function (a) { return ' ' + a[0]; }]);
  observar('android.telephony.SmsManager', 'sendTextMessage', ['sms', function () { return ' (no se registra destino ni texto)'; }]);
  emitir('inicio', 'traza lista en Android');
});
