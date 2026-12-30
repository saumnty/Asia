"""La parte de Windows de core/plataforma. Se importa solo en Windows, desde core/plataforma/__init__.py."""
import os
import subprocess

APP_PATHS_KEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
ZONA_KEY = r"SYSTEM\CurrentControlSet\Control\TimeZoneInformation"
# El texto va por variables de entorno, nunca dentro del guion.
GUION_AVISO = (
    "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]"
    " | Out-Null;"
    "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null;"
    "$x = New-Object Windows.Data.Xml.Dom.XmlDocument;"
    "$x.LoadXml('<toast><visual><binding template=\"ToastGeneric\"><text></text><text></text></binding></visual>"
    "</toast>');"
    "$t = $x.GetElementsByTagName('text');"
    "$t.Item(0).AppendChild($x.CreateTextNode($env:ASIA_AVISO_TITULO)) | Out-Null;"
    "$t.Item(1).AppendChild($x.CreateTextNode($env:ASIA_AVISO_TEXTO)) | Out-Null;"
    "$n = [Windows.UI.Notifications.ToastNotification]::new($x);"
    "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Asia').Show($n)")


def _system32(*partes) -> str:
    # Con la ruta del sistema: un nombre a secas se buscaría primero en la carpeta de trabajo.
    return os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "System32", *partes)


def zona_horaria() -> str:
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, ZONA_KEY) as key:
            return str(winreg.QueryValueEx(key, "TimeZoneKeyName")[0]).split("\0")[0]
    except (ImportError, OSError):
        return ""


def app_paths(nombre: str) -> list:
    """La tuya y luego la del equipo."""
    import winreg

    valores = []

    for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            valores.append(winreg.QueryValue(raiz, f"{APP_PATHS_KEY}\\{nombre}"))
        except OSError:
            continue

    return valores


def abrir(programa: str, carpeta: str) -> None:
    os.startfile(programa, cwd=carpeta)


def notificar(titulo: str, texto: str) -> bool:
    entorno = dict(os.environ, ASIA_AVISO_TITULO=titulo, ASIA_AVISO_TEXTO=texto)

    try:
        hecho = subprocess.run([_system32("WindowsPowerShell", "v1.0", "powershell.exe"), "-NoProfile", "-NonInteractive",
                                "-Command", GUION_AVISO], env=entorno, capture_output=True, timeout=15,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return hecho.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def tabla_arp(tope_segundos: float) -> bytes:
    try:
        return subprocess.run([_system32("ARP.EXE"), "-a"], capture_output=True, timeout=tope_segundos, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return b""
