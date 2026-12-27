"""Scripts de auditoria (scripts/): leem os YAMLs de hoje e regravam sem estragar nada."""
from __future__ import annotations

import importlib.util
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

try:
    import yaml  # noqa: F401
    from maclib import common
except ImportError as e:  # PyYAML não vem com o Python
    common = None
    MOTIVO = f"precisa do PyYAML: {e}"
else:
    MOTIVO = ""


@unittest.skipIf(common is None, MOTIVO)
class TestMaclib(unittest.TestCase):
    def test_le_os_yamls_em_lista(self):
        catalogos = common.load_all_catalogs()
        total = sum(len(c["pacotes"]) for c in catalogos.values())
        self.assertGreater(total, 400)
        for ver, c in catalogos.items():
            for p in c["pacotes"]:
                self.assertIn("status_link", p, p["id"])
                self.assertNotIn("link_status", p, p["id"])

    def test_regravar_sem_mudar_nada_e_identico(self):
        with tempfile.TemporaryDirectory() as tmp:
            for origem in sorted((REPO / "catalog").glob("10.*.yaml")):
                copia = Path(tmp) / origem.name
                shutil.copyfile(origem, copia)
                dados = common.load_yaml(copia)
                common.save_yaml(copia, dados)
                self.assertEqual(copia.read_bytes().replace(b"\r\n", b"\n"),
                                 origem.read_bytes().replace(b"\r\n", b"\n"), origem.name)

    def test_regravar_muda_so_o_pacote_alterado(self):
        with tempfile.TemporaryDirectory() as tmp:
            origem = REPO / "catalog" / "10.3_panther.yaml"
            copia = Path(tmp) / origem.name
            shutil.copyfile(origem, copia)
            dados = common.load_yaml(copia)
            alvo = dados["pacotes"][3]
            alvo["status_link"] = "PENDENTE_BUSCA" if alvo["status_link"] == "OK_200" else "OK_200"
            common.save_yaml(copia, dados)
            antes = origem.read_text(encoding="utf-8").splitlines()
            depois = copia.read_text(encoding="utf-8").splitlines()
            mudadas = [a for a, b in zip(antes, depois) if a != b]
            self.assertEqual(len(antes), len(depois))
            self.assertEqual(len(mudadas), 1, mudadas)
            self.assertIn("status_link", mudadas[0])
            relido = common.load_yaml(copia)
            self.assertEqual(relido["pacotes"][3]["status_link"], alvo["status_link"])
            self.assertIsInstance(yaml.safe_load(copia.read_text(encoding="utf-8")), list)

    def test_planilha_dos_yamls_nao_sobrescreve_a_master(self):
        def saida(nome, var):
            spec = importlib.util.spec_from_file_location(nome, REPO / "scripts" / f"{nome}.py")
            mod = importlib.util.module_from_spec(spec)
            try:
                spec.loader.exec_module(mod)
            except ImportError as e:  # openpyxl também é opcional
                self.skipTest(f"precisa de {e.name}")
            return getattr(mod, var)
        self.assertNotEqual(saida("build_excel", "OUT_FILE"),
                            saida("build_master_excel_unificado", "OUT_XLSX"))


if __name__ == "__main__":
    unittest.main()
