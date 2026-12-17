"""Laboratorio S+ · análisis ESTÁTICO de binarios (PE, APK, firmware). Nunca se ejecuta lo analizado.

Todo está en Python estándar: ningún paquete de terceros, ninguna herramienta externa. Los lectores solo parsean bytes con
topes en cada bucle (un archivo hostil puede mentir sobre tamaños y conteos) y devuelven un `Analisis`; lo que dicen los
archivos es dato, nunca orden.
"""
