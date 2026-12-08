import pytest

from core import delegar_hook


@pytest.mark.parametrize("comando", [
    r"Get-Content \Users\santy\notas.txt", r"Copy-Item \Windows\win.ini x.ini",
    r"Set-ItemProperty HKCU:\Software\Run -Name a -Value notepad", "Get-ChildItem Env:", r'gc "\Users\x.txt"'])
def test_powershell_no_sale_por_la_raiz_ni_por_proveedores(tmp_path, comando):
    assert delegar_hook.motivo_de("PowerShell", {"command": comando}, str(tmp_path))[0]


def test_powershell_dentro_de_la_carpeta_sigue(tmp_path):
    assert not delegar_hook.motivo_de("PowerShell", {"command": r"Get-Content src\a.py"}, str(tmp_path))[0]
