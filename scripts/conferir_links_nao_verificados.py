#!/usr/bin/env python3
"""Confere os links de catalog/links_nao_verificados.json baixando cada arquivo inteiro.

Feito para rodar no Mac (ou em qualquer computador que alcance a Apple e o Archive.org).
Só usa a biblioteca padrão do Python 3, e nada é instalado.

Para cada link ainda NAO_VERIFICADO ele:
  1. baixa o arquivo inteiro (segue redirecionamentos, recusa página HTML);
  2. calcula tamanho, SHA-1 e SHA-256;
  3. confere o formato pelos primeiros e últimos bytes (DMG/UDIF, MacBinary, tar, zip, StuffIt,
     gzip, BinHex); num MacBinary, confere também o nome de arquivo guardado no cabeçalho;
  4. compara com o tamanho e o hash anunciados na pesquisa, quando havia.

Passou em tudo: VERIFICADO, com tamanho_bytes, sha1 e sha256. Qualquer falha: FALHOU, com o
motivo. Depois, para levar um link VERIFICADO ao catálogo, alguém ainda confere no pacote o nome
e a versão e cria a entrada no catalog/10.x_*.yaml correspondente.

Uso (na pasta do projeto):
  python3 scripts/conferir_links_nao_verificados.py                 # só mostra e grava o relatório
  python3 scripts/conferir_links_nao_verificados.py --gravar        # também atualiza o JSON
  python3 scripts/conferir_links_nao_verificados.py --limite-mb 50  # pula os arquivos maiores
  python3 scripts/conferir_links_nao_verificados.py --refazer --gravar   # testa de novo os já testados

O relatório (RELATORIO_LINKS_AAAA-MM-DD.md) fica na pasta de trabalho, por padrão
~/Downloads/conferencia_links. Os arquivos baixados são apagados depois de conferidos; use
--manter para guardá-los.
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import ssl
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import baixador_macosx_ppc as app  # noqa: E402  (contexto SSL com os certificados do macOS)

PADRAO_JSON = RAIZ / "catalog" / "links_nao_verificados.json"
BLOCO = 1 << 20
TIMEOUT = 60


class Falha(Exception):
    pass


def formato(inicio: bytes, fim: bytes) -> str | None:
    """Reconhece o formato pelos bytes do começo e do fim. None = desconhecido."""
    if len(fim) >= 512 and fim[-512:-508] == b"koly":
        return "DMG (UDIF)"
    if inicio[:4] == b"PK\x03\x04":
        return "zip"
    if inicio[:2] == b"\x1f\x8b":
        return "gzip"
    if inicio[257:262] == b"ustar":
        return "tar"
    if inicio[:4] == b"SIT!" or inicio[:8] == b"StuffIt " or inicio[10:14] == b"rLau":
        return "StuffIt"
    if b"(This file must be converted with BinHex" in inicio[:200]:
        return "BinHex"
    if len(inicio) >= 128 and inicio[0] == 0 and 1 <= inicio[1] <= 63 and inicio[74] == 0 \
            and inicio[82] == 0:
        return "MacBinary"
    if inicio[1024:1026] in (b"H+", b"HX", b"BD"):
        return "imagem HFS"
    if inicio[0x8001:0x8006] == b"CD001":
        return "ISO 9660"
    if len(inicio) >= 512 and inicio[:2] == b"ER":
        return "imagem de disco (Apple Partition Map)"
    return None


def nome_macbinary(inicio: bytes) -> str:
    n = inicio[1]
    return inicio[2:2 + n].decode("mac_roman", "replace")


def baixar(url: str, destino: Path, ctx: ssl.SSLContext) -> tuple[int, str, str, bytes, bytes]:
    """Baixa url -> destino. Devolve (tamanho, sha1, sha256, primeiros 64 KB, últimos 512 B)."""
    req = urllib.request.Request(url, headers={"User-Agent": app.USER_AGENT, "Accept": "*/*",
                                               "Accept-Encoding": "identity"})
    try:
        resp = urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx)
    except urllib.error.HTTPError as e:
        raise Falha(f"HTTP {e.code}")
    except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
        raise Falha(f"erro de rede: {getattr(e, 'reason', e)}")
    h1, h256, total = hashlib.sha1(), hashlib.sha256(), 0
    inicio, fim = b"", b""
    with resp, destino.open("wb") as saida:
        tipo = (resp.headers.get("Content-Type") or "").lower()
        if "text/html" in tipo:
            raise Falha(f"o servidor devolveu uma página HTML ({tipo})")
        while True:
            try:
                bloco = resp.read(BLOCO)
            except (OSError, http.client.HTTPException) as e:
                raise Falha(f"conexão interrompida depois de {total} bytes: {e}")
            if not bloco:
                break
            if total == 0 and app.parece_html(bloco):
                raise Falha("o conteúdo recebido é uma página HTML")
            if len(inicio) < 65536:
                inicio += bloco[:65536 - len(inicio)]
            fim = (fim + bloco)[-512:]
            h1.update(bloco)
            h256.update(bloco)
            saida.write(bloco)
            total += len(bloco)
    esperado = resp.headers.get("Content-Length")
    if esperado and esperado.isdigit() and int(esperado) != total:
        raise Falha(f"download incompleto: {total} de {esperado} bytes")
    return total, h1.hexdigest(), h256.hexdigest(), inicio, fim


def conferir(link: dict, pasta: Path, ctx: ssl.SSLContext, limite: int | None,
             manter: bool = False) -> dict:
    """Testa um link e devolve os campos novos (status, motivo, tamanho, hashes...)."""
    hoje = date.today().isoformat()
    anunciado = link.get("tamanho_anunciado")
    if limite and anunciado and anunciado > limite:
        return {"status": "NAO_VERIFICADO",
                "motivo": f"pulado: {anunciado} bytes passa do limite de {limite} bytes"}
    nome = link.get("arquivo") or "arquivo"
    destino = pasta / f"{abs(hash(link['url'])) % 10**8:08d}_{os.path.basename(nome)}"
    try:
        tam, sha1, sha256, inicio, fim = baixar(link["url"], destino, ctx)
        achado = formato(inicio, fim)
        problemas = []
        if achado is None:
            problemas.append("formato de arquivo não reconhecido")
        if achado == "MacBinary":
            interno = nome_macbinary(inicio)
            base = urllib.parse.unquote(nome)
            for sufixo in (".bin", ".hqx"):
                base = base[:-len(sufixo)] if base.lower().endswith(sufixo) else base
            if interno.lower() != base.lower() and not base.lower().startswith(interno.lower()) \
                    and not interno.lower().startswith(base.lower()[:20]):
                problemas.append(f"o MacBinary guarda o nome '{interno}', não '{base}'")
        if anunciado and tam != anunciado:
            problemas.append(f"tamanho {tam} difere do anunciado {anunciado}")
        if link.get("sha1_anunciado") and sha1 != link["sha1_anunciado"].lower():
            problemas.append(f"SHA-1 {sha1} difere do anunciado")
        if link.get("sha256_anunciado") and sha256 != link["sha256_anunciado"].lower():
            problemas.append(f"SHA-256 {sha256} difere do anunciado")
        novo = {"tamanho_bytes": tam, "sha1": sha1, "sha256": sha256,
                "formato": achado, "verificado_em": hoje}
        if problemas:
            novo.update(status="FALHOU", motivo="; ".join(problemas))
        else:
            novo.update(status="VERIFICADO", motivo=None)
        return novo
    except Falha as e:
        return {"status": "FALHOU", "motivo": str(e), "verificado_em": hoje}
    finally:
        if not manter and destino.exists():
            destino.unlink()


def relatorio(links: list[dict], testados: list[dict]) -> str:
    ok = [l for l in testados if l["status"] == "VERIFICADO"]
    ruins = [l for l in testados if l["status"] == "FALHOU"]
    pulados = [l for l in testados if l["status"] == "NAO_VERIFICADO"]
    linhas = [f"# Conferência dos links não verificados — {date.today().isoformat()}", "",
              f"Testados: {len(testados)} de {len(links)}. Verificados: {len(ok)}. "
              f"Falharam: {len(ruins)}. Pulados: {len(pulados)}.", ""]
    if ok:
        linhas += ["## Verificados (falta conferir nome e versão no pacote antes de ir ao YAML)",
                   "", "| Nome | Versão provável | Arquivo | Tamanho | SHA-1 | SHA-256 | Link |",
                   "| :--- | :--- | :--- | ---: | :--- | :--- | :--- |"]
        linhas += [f"| {l['nome']} | {l.get('versao_provavel') or '?'} | {l['arquivo']} | "
                   f"{l['tamanho_bytes']} | `{l['sha1']}` | `{l['sha256']}` | {l['url']} |" for l in ok]
        linhas.append("")
    if ruins:
        linhas += ["## Falharam", "", "| Nome | Motivo | Link |", "| :--- | :--- | :--- |"]
        linhas += [f"| {l['nome']} | {l['motivo']} | {l['url']} |" for l in ruins]
        linhas.append("")
    if pulados:
        linhas += ["## Pulados", ""] + [f"- {l['nome']}: {l['motivo']}" for l in pulados] + [""]
    return "\n".join(linhas)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--arquivo", default=str(PADRAO_JSON), help="JSON com os links")
    ap.add_argument("--pasta", default=str(Path.home() / "Downloads" / "conferencia_links"),
                    help="pasta de trabalho (downloads temporários e relatório)")
    ap.add_argument("--gravar", action="store_true", help="atualiza o JSON com os resultados")
    ap.add_argument("--refazer", action="store_true", help="testa também os já VERIFICADO/FALHOU")
    ap.add_argument("--limite-mb", type=float, default=1000,
                    help="pula arquivos anunciados maiores que isso (padrão: 1000 MB; 0 = sem limite)")
    ap.add_argument("--manter", action="store_true", help="não apaga os arquivos baixados")
    args = ap.parse_args(argv)

    caminho = Path(args.arquivo)
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    links = dados["links"]
    pasta = Path(args.pasta).expanduser()
    pasta.mkdir(parents=True, exist_ok=True)
    limite = int(args.limite_mb * 1_000_000) or None
    ctx = app.CONTEXTO_SSL
    testados = []
    pendentes = [l for l in links if args.refazer or l.get("status") == "NAO_VERIFICADO"]
    for n, link in enumerate(pendentes, 1):
        print(f"[{n}/{len(pendentes)}] {link['nome']} — {link['url']}", flush=True)
        inicio = time.monotonic()
        link.update(conferir(link, pasta, ctx, limite, args.manter))
        print(f"    {link['status']}" + (f": {link['motivo']}" if link.get("motivo") else "")
              + f" ({time.monotonic() - inicio:.0f}s)", flush=True)
        testados.append(link)
        if args.gravar:  # grava a cada link: se parar no meio, não perde o que já fez
            texto = json.dumps(dados, ensure_ascii=False, indent=2) + "\n"
            tmp = caminho.with_name(caminho.name + ".tmp")
            tmp.write_text(texto, encoding="utf-8", newline="\n")
            os.replace(tmp, caminho)
    rel = pasta / f"RELATORIO_LINKS_{date.today().isoformat()}.md"
    rel.write_text(relatorio(links, testados), encoding="utf-8")
    print(f"\nRelatório: {rel}")
    if not args.gravar:
        print("(o JSON não foi alterado; rode com --gravar para guardar os resultados)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
