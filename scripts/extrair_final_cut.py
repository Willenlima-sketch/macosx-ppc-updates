"""Extrai TARs do Final Cut de cinco capturas WARC conhecidas, sem instalar nada.
Uso: python extrair_final_cut.py ARQUIVO.warc.gz [OUTRO.warc.gz ...]
Salva na pasta atual, sem sobrescrever. Somente Python 3 e biblioteca padrão."""
import gzip
import hashlib
import sys
from pathlib import Path

CAPTURAS = {'FinalCutExpressUpdate3.0.1-20180621020221-00000.warc.gz': ('97e6ce649aca1a750017ba4571f12d69e4350326688390155c158006d6490795', 'http://swcdn.apple.com/content/downloads/52/41/061-2006/RFjs39KkTcQ2MvwSGn6rT66kFCRC8bNYq7/FinalCutExpressUpdate3.0.1.tar', 993280, 'af73ddd8bc6a3eb57081e3a67a71cc9d054892f3183bf4f16c6b692235f411db'), 'FinalCutExpressUpdate2.0.3-20180621023441-00000.warc.gz': ('6d669a208c64169de602ba6f0ab09a231e54f1735922d454566cf79877e746c8', 'http://swcdn.apple.com/content/downloads/43/45/061-1688/zFyrbnB9yzG9SdDpqjVLpgfL92rSLsML7K/FinalCutExpressUpdate2.0.3.tar', 8652800, 'ad0b2d0f38df7648beb4549c31b8da4d30b010483f10aa9fe704ab0e0569a8b8'), 'FinalCutPro5.0.4Update-20180621022934-00000.warc.gz': ('1da5b1b56b9c3747f3f462f7e1e59c439f9fed476128fac4d04b174b7dc426e6', 'http://swcdn.apple.com/content/downloads/12/05/061-2193/2FGbCTdDjxD8YLRBv7wfjpzs6ryMNcbNrs/FinalCutPro5.0.4Update.tar', 15104000, 'bb803cafe0422e29983de5d2df3111a2830330770a7d09079b267ad4b7d90ec1'), 'FCExpressHD3.5.1-20180621023254-00000.warc.gz': ('10a2cbbc8e195d4ef44e2927812bb921b94e95ccc2f4857a2940d9dc2aae8f61', 'http://swcdn.apple.com/content/downloads/41/19/061-2736/xjzBVPXvXwkBFxXGTMmt5xQDpTqJBNG86F/FCExpressHD3.5.1.tar', 15790080, 'e35d6f1b221e5d789a4b083852bf3a1c24f2fa7e552601455c645f89aaccd9d1'), 'FinalCutProHDUpdate4.5-20180621023155-00000.warc.gz': ('bfcf3b455677171c2356f35784b41268f8d4b1d019698fbb6dfe031a2f051494', 'http://swcdn.apple.com/content/downloads/36/53/061-1720/myh9qsgSFcDHxtmhYm6ZVg4jNd6Ws6gd5N/FinalCutProHDUpdate4.5.tar', 28436480, '68e5419b911613737df9224862f2c4f1f3e5f02f6e066aa9d5498571501da94a')}

def extrair(caminho):
    digest, url, tamanho, sha = CAPTURAS[caminho.name]
    if caminho.stat().st_size > 40_000_000:
        raise ValueError("arquivo grande demais")
    if hashlib.sha256(caminho.read_bytes()).hexdigest() != digest:
        raise ValueError("a captura não corresponde ao SHA-256 verificado")
    with gzip.open(caminho, "rb") as fluxo:
        for linha in fluxo:
            if not linha.startswith(b"WARC/"):
                continue
            campos = {}
            for cabecalho in fluxo:
                if not cabecalho.strip():
                    break
                chave, valor = cabecalho.split(b":", 1)
                campos[chave.lower()] = valor.strip()
            n = int(campos[b"content-length"])
            if not 0 <= n <= 40_000_000:
                raise ValueError("tamanho inválido")
            corpo = fluxo.read(n)
            if campos[b"warc-type"] != b"response" or campos[b"warc-target-uri"].strip(b"<>").decode() != url:
                continue
            cab, dados = corpo.split(b"\r\n\r\n", 1)
            if cab.splitlines()[0].split()[1] != b"200" or len(dados) != tamanho or hashlib.sha256(dados).hexdigest() != sha:
                raise ValueError("resposta histórica inválida")
            destino = Path(url.rsplit("/", 1)[-1])
            with destino.open("xb") as saida:
                saida.write(dados)
            print(f"{destino}: {tamanho} bytes, SHA-256 {sha}")
            return
    raise ValueError("resposta não encontrada")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for argumento in sys.argv[1:]:
        try:
            extrair(Path(argumento))
        except (KeyError, OSError, ValueError) as erro:
            sys.exit(f"{argumento}: {erro}")
