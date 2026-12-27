# Atualizadores Final Cut preservados

Estes cinco atualizadores da Apple foram recuperados de capturas WARC de respostas HTTP 200 do CDN de Software Update em 21/06/2018. Os links abaixo baixam as capturas. Os TARs extraídos são contêineres do Software Update com assinatura e pacote interno, não DMGs de instalação. Não fazem parte do baixador automático nem da rota limpa.

Baixe a captura desejada e rode, na raiz do projeto:

`python scripts/extrair_final_cut.py ARQUIVO.warc.gz`

No Windows, use `py` no lugar de `python` se necessário. O script confere o SHA-256 da captura e do TAR, grava o TAR na pasta atual e não o abre, instala ou executa. Não sobrescreve arquivos.

| Captura | TAR | Bytes do TAR | SHA-256 do TAR |
|---|---|---:|---|
| [WARC 061-2006](https://archive.org/download/sucatalog_061-2006/FinalCutExpressUpdate3.0.1-20180621020221-00000.warc.gz) | `FinalCutExpressUpdate3.0.1.tar` | 993280 | `af73ddd8bc6a3eb57081e3a67a71cc9d054892f3183bf4f16c6b692235f411db` |
| [WARC 061-1688](https://archive.org/download/sucatalog_061-1688/FinalCutExpressUpdate2.0.3-20180621023441-00000.warc.gz) | `FinalCutExpressUpdate2.0.3.tar` | 8652800 | `ad0b2d0f38df7648beb4549c31b8da4d30b010483f10aa9fe704ab0e0569a8b8` |
| [WARC 061-2193](https://archive.org/download/sucatalog_061-2193/FinalCutPro5.0.4Update-20180621022934-00000.warc.gz) | `FinalCutPro5.0.4Update.tar` | 15104000 | `bb803cafe0422e29983de5d2df3111a2830330770a7d09079b267ad4b7d90ec1` |
| [WARC 061-2736](https://archive.org/download/sucatalog_061-2736/FCExpressHD3.5.1-20180621023254-00000.warc.gz) | `FCExpressHD3.5.1.tar` | 15790080 | `e35d6f1b221e5d789a4b083852bf3a1c24f2fa7e552601455c645f89aaccd9d1` |
| [WARC 061-1720](https://archive.org/download/sucatalog_061-1720/FinalCutProHDUpdate4.5-20180621023155-00000.warc.gz) | `FinalCutProHDUpdate4.5.tar` | 28436480 | `68e5419b911613737df9224862f2c4f1f3e5f02f6e066aa9d5498571501da94a` |
