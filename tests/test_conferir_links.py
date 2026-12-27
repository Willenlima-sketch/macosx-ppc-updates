"""scripts/conferir_links_nao_verificados.py, contra um servidor HTTP local."""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import conferir_links_nao_verificados as cl  # noqa: E402

# Um "DMG" mínimo: conteúdo qualquer com o trailer koly nos últimos 512 bytes.
DMG = b"\x00" * 4096 + b"koly" + b"\x00" * 508
MACBIN = bytes([0, 11]) + b"Update.smi\x00"[:11] + b"\x00" * (128 - 13) + b"dados" * 100
HTML = b"<!DOCTYPE html><html><body>Not Found</body></html>"


class Servidor(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        rotas = {"/ok.dmg": (DMG, "application/octet-stream"),
                 "/Update.smi.bin": (MACBIN, "application/octet-stream"),
                 "/Outro.smi.bin": (MACBIN, "application/octet-stream"),
                 "/pagina.dmg": (HTML, "text/html"),
                 "/disfarce.dmg": (HTML, "application/octet-stream"),
                 "/texto.dmg": (b"nada que preste" * 100, "application/octet-stream")}
        if self.path not in rotas:
            self.send_error(404)
            return
        corpo, tipo = rotas[self.path]
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)


class TestConferirLinks(unittest.TestCase):
    def setUp(self):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Servidor)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.url = f"http://127.0.0.1:{srv.server_address[1]}"
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)

    def link(self, caminho, **extra):
        return {"url": self.url + caminho, "arquivo": caminho.strip("/"), "nome": caminho,
                "status": "NAO_VERIFICADO", **extra}

    def conferir(self, link, limite=None):
        return cl.conferir(link, self.pasta, None, limite)

    def test_promove_o_que_bate(self):
        import hashlib
        r = self.conferir(self.link("/ok.dmg", tamanho_anunciado=len(DMG),
                                    sha1_anunciado=hashlib.sha1(DMG).hexdigest()))
        self.assertEqual(r["status"], "VERIFICADO", r)
        self.assertEqual(r["tamanho_bytes"], len(DMG))
        self.assertEqual(r["sha256"], hashlib.sha256(DMG).hexdigest())
        self.assertEqual(r["formato"], "DMG (UDIF)")
        self.assertEqual(list(self.pasta.iterdir()), [], "o arquivo baixado tem de ser apagado")

    def test_recusa_o_que_nao_bate(self):
        casos = {
            "tamanho": (self.link("/ok.dmg", tamanho_anunciado=123), "tamanho"),
            "sha-1": (self.link("/ok.dmg", sha1_anunciado="0" * 40), "SHA-1"),
            "html declarado": (self.link("/pagina.dmg"), "HTML"),
            "html disfarçado": (self.link("/disfarce.dmg"), "HTML"),
            "formato": (self.link("/texto.dmg"), "formato"),
            "404": (self.link("/sumiu.dmg"), "HTTP 404"),
            "nome no MacBinary": (self.link("/Outro.smi.bin"), "MacBinary"),
        }
        for caso, (link, trecho) in casos.items():
            with self.subTest(caso):
                r = self.conferir(link)
                self.assertEqual(r["status"], "FALHOU", r)
                self.assertIn(trecho, r["motivo"])

    def test_macbinary_com_o_nome_certo(self):
        self.assertEqual(self.conferir(self.link("/Update.smi.bin"))["status"], "VERIFICADO")

    def test_pula_o_que_passa_do_limite(self):
        r = self.conferir(self.link("/ok.dmg", tamanho_anunciado=10**9), limite=10**6)
        self.assertEqual(r["status"], "NAO_VERIFICADO")
        self.assertIn("pulado", r["motivo"])

    def test_gravar_atualiza_o_json_e_faz_relatorio(self):
        arq = self.pasta / "links.json"
        arq.write_text(json.dumps({"links": [self.link("/ok.dmg"), self.link("/sumiu.dmg"),
                                             dict(self.link("/ok.dmg"), status="FALHOU")]}),
                       encoding="utf-8")
        trabalho = self.pasta / "trabalho"
        cl.main(["--arquivo", str(arq), "--pasta", str(trabalho), "--gravar"])
        links = json.loads(arq.read_text(encoding="utf-8"))["links"]
        self.assertEqual([l["status"] for l in links], ["VERIFICADO", "FALHOU", "FALHOU"])
        self.assertNotIn("verificado_em", links[2], "sem --refazer, o já testado fica como está")
        rel = next(trabalho.glob("RELATORIO_LINKS_*.md")).read_text(encoding="utf-8")
        self.assertIn("Verificados", rel)
        self.assertIn("HTTP 404", rel)


class TestArquivoDeLinks(unittest.TestCase):
    def test_links_nao_verificados_validos_e_fora_do_catalogo(self):
        dados = json.loads((RAIZ / "catalog" / "links_nao_verificados.json")
                           .read_text(encoding="utf-8"))
        cat = json.loads((RAIZ / "output" / "catalogo_unificado.json")
                         .read_text(encoding="utf-8"))["itens"]
        no_catalogo = {i[k] for i in cat for k in ("url_download", "fonte_url") if i.get(k)}
        urls = [l["url"] for l in dados["links"]]
        self.assertEqual(len(urls), len(set(urls)), "link repetido")
        for l in dados["links"]:
            with self.subTest(l["url"]):
                self.assertIn(l["status"], ("NAO_VERIFICADO", "VERIFICADO", "FALHOU"))
                self.assertTrue(l["url"].startswith(("http://", "https://")))
                self.assertNotIn(l["url"], no_catalogo)
                self.assertTrue(l["nome"])


if __name__ == "__main__":
    unittest.main()
