from core.x2 import auditoria_cli


def test_el_token_de_una_url_no_sale_en_el_informe(tmp_path):
    archivo = tmp_path / "requirements.txt"
    token = "ghp_" + "a1B2" * 9
    archivo.write_text(f"git+https://usuario:{token}@github.com/x/y\n", encoding="utf-8")

    deps, avisos = auditoria_cli.dependencias_de(archivo, archivo.read_text(encoding="utf-8"))

    assert avisos and token not in " ".join(deps + avisos) and "usuario" not in " ".join(deps + avisos)
