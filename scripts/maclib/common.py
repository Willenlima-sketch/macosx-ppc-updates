"""Constantes, caminhos, leitura/escrita e validação dos catálogos YAML."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "raw_downloads"
CATALOG = ROOT / "catalog"
INVENTORY = ROOT / "inventory"
WORK = ROOT / "work"
OUTPUT = ROOT / "output"

INVENTORY_JSON = INVENTORY / "local_inventory.json"
CROSSCHECK_JSON = INVENTORY / "crosscheck.json"

# Rótulos fechados -------------------------------------------------------
DECISOES = [
    "INSTALAR",
    "PULAR — COMBO",
    "PULAR — SUBSTITUÍDO",
    "CONDICIONAL",
    "HISTÓRICO",
    "EXCLUIR — SERVER",
]
CATEGORIAS = ["Sistema", "Security Update", "Runtime", "Aplicativo", "Driver", "Firmware"]
STATUS_AUDITORIA = ["CONFIRMADO_ARQUIVO", "CONFIRMADO_DOC", "PENDENTE"]
LINK_STATUS = ["OK_200", "ARQUIVO_PRESERVACAO", "PENDENTE_BUSCA"]

VERSOES = [
    ("10.0", "Cheetah"),
    ("10.1", "Puma"),
    ("10.2", "Jaguar"),
    ("10.3", "Panther"),
    ("10.4", "Tiger"),
    ("10.5", "Leopard"),
]

# Campos do esquema, na ordem em que aparecem em catalog/10.x_*.yaml e na planilha.
CAMPOS = [
    "id",
    "os_version",
    "categoria",
    "nome_oficial",
    "arquivo_esperado",
    "arquivo_local",
    "sha256",
    "tamanho_bytes",
    "build_ou_versao",
    "pre_requisitos",
    "substituido_por",
    "decisao",
    "ordem_rota_limpa",
    "fonte_url",
    "status_link",
    "status_auditoria",
    "notas",
]
CAMPOS_OBRIGATORIOS = [c for c in CAMPOS if c != "status_link"]

# Heurística de pacote Server: "Srvr", "Server", "ServerVersion" ou builds
# Server conhecidos. Serve para *sinalizar*; a decisão final é humana.
SERVER_RE = re.compile(r"srvr|server", re.I)
SERVER_BUILDS = {"7B86"}  # 10.3 Server GM (Client = 7B85)

# Hosts considerados espelhos de preservação (não oficiais Apple).
PRESERVATION_HOSTS = (
    "archive.org",
    "web.archive.org",
)

# Sufixos de nome de arquivo que a Apple usou para identificar a geração.
CODENAME_SUFFIX = {
    "jag": "10.2",
    "pan": "10.3",
    "tig": "10.4",
    "leo": "10.5",
}


def catalog_path(ver: str, codename: str) -> Path:
    return CATALOG / f"{ver}_{codename.lower()}.yaml"


def _blocos_originais(texto: str) -> dict[str, tuple[str, dict]]:
    """{id: (texto do pacote, pacote lido)} de um YAML em formato de lista, para regravar
    sem mexer no que não mudou (o PyYAML quebra as linhas longas de outro jeito)."""
    blocos, atual = [], []
    for linha in texto.splitlines(keepends=True):
        if linha.startswith("- ") and atual:
            blocos.append("".join(atual))
            atual = []
        atual.append(linha)
    if atual:
        blocos.append("".join(atual))
    achados = {}
    for bloco in blocos:
        lido = yaml.safe_load(bloco)
        if isinstance(lido, list) and len(lido) == 1 and isinstance(lido[0], dict) \
                and lido[0].get("id"):
            achados[lido[0]["id"]] = (bloco, copy.deepcopy(lido[0]))
    return achados


def load_yaml(path: Path) -> dict:
    """Lê um catálogo. Os YAMLs atuais são uma lista de pacotes; o formato antigo
    {meta, pacotes} continua aceito. Devolve sempre {"meta", "pacotes", ...}."""
    texto = path.read_text(encoding="utf-8")
    data = yaml.safe_load(texto)
    if isinstance(data, list) or data is None:
        pacotes = data or []
        versao = next((p.get("os_version") for p in pacotes if p.get("os_version")), None)
        return {"meta": {"os_version": versao} if versao else {}, "pacotes": pacotes,
                "_lista": True, "_originais": _blocos_originais(texto)}
    data.setdefault("meta", {})
    if data.get("pacotes") is None:
        data["pacotes"] = []
    data["_lista"] = False
    return data


def _remendar(bloco: str, antes: dict, depois: dict) -> str | None:
    """Troca só as linhas dos campos simples que mudaram (ex.: status_link), sem reescrever o
    resto do pacote. Devolve None quando não dá (campo novo, lista, texto de várias linhas)."""
    if list(antes) != list(depois):
        return None
    linhas = bloco.splitlines(keepends=True)
    for chave in depois:
        if antes[chave] == depois[chave]:
            continue
        valor = depois[chave]
        if isinstance(valor, (list, dict)):
            return None
        prefixo = ("- " if chave == next(iter(depois)) else "  ") + f"{chave}:"
        idx = [i for i, l in enumerate(linhas) if l.startswith(prefixo + " ") or l.rstrip("\n") == prefixo]
        if len(idx) != 1:
            return None
        i = idx[0]
        if i + 1 < len(linhas) and linhas[i + 1].startswith("    "):
            return None  # valor antigo ocupa várias linhas
        novo = yaml.safe_dump({chave: valor}, allow_unicode=True, sort_keys=False, width=10**6)
        if novo.count("\n") != 1:
            return None
        linhas[i] = prefixo[:-len(chave) - 1] + novo
    texto = "".join(linhas)
    if not texto.endswith("\n"):
        texto += "\n"
    relido = yaml.safe_load(texto)
    return texto if relido == [depois] else None


def save_yaml(path: Path, data: dict) -> None:
    """Grava no mesmo formato em que o catálogo foi lido. Num YAML em lista, o pacote que não
    mudou é copiado como estava; só o que mudou é reescrito. Nenhum campo é acrescentado."""
    pacotes = data.get("pacotes", [])
    if not data.get("_lista", True):
        texto = yaml.safe_dump({"meta": data.get("meta", {}), "pacotes": pacotes},
                               allow_unicode=True, sort_keys=False, width=100)
    else:
        originais = data.get("_originais", {})
        partes = []
        for p in pacotes:
            bloco, lido = originais.get(p.get("id"), (None, None))
            if bloco is not None and lido == p:
                partes.append(bloco if bloco.endswith("\n") else bloco + "\n")
            elif bloco is not None and (remendado := _remendar(bloco, lido, p)) is not None:
                partes.append(remendado)
            else:
                partes.append(yaml.safe_dump([p], allow_unicode=True, sort_keys=False,
                                             width=100))
        texto = "".join(partes)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(texto)


def load_all_catalogs() -> dict[str, dict]:
    """Retorna {versão: dados} para todas as versões; versões sem arquivo vêm vazias."""
    result = {}
    for ver, codename in VERSOES:
        path = catalog_path(ver, codename)
        if path.exists():
            data = load_yaml(path)
        else:
            data = {"meta": {"os_version": f"{ver} {codename}"}, "pacotes": []}
        data["_path"] = path
        result[ver] = data
    return result


def load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def looks_server(*texts: str | None) -> list[str]:
    """Lista os motivos pelos quais algum dos textos parece ser de Mac OS X Server."""
    reasons = []
    for t in texts:
        if not t:
            continue
        if SERVER_RE.search(t):
            reasons.append(f"nome contém Srvr/Server: {t}")
        for b in SERVER_BUILDS:
            if re.search(rf"\b{b}\b", t):
                reasons.append(f"build Server {b}: {t}")
    return reasons


def validate_all(catalogs: dict[str, dict]) -> list[dict]:
    """Valida todos os catálogos contra as regras inegociáveis.

    Retorna uma lista de problemas: {nivel: ERRO|AVISO, versao, id, mensagem}.
    """
    problems: list[dict] = []
    all_ids: dict[str, str] = {}

    def add(nivel, ver, pid, msg):
        problems.append({"nivel": nivel, "versao": ver, "id": pid, "mensagem": msg})

    for ver, data in catalogs.items():
        meta_os = (data.get("meta") or {}).get("os_version")
        for p in data["pacotes"]:
            pid = p.get("id") or "<sem id>"
            if pid in all_ids:
                add("ERRO", ver, pid, f"id duplicado (também em {all_ids[pid]})")
            all_ids[pid] = ver

    for ver, data in catalogs.items():
        meta_os = (data.get("meta") or {}).get("os_version")
        ordens = {}
        for p in data["pacotes"]:
            pid = p.get("id") or "<sem id>"
            for campo in CAMPOS_OBRIGATORIOS:
                if campo not in p:
                    add("ERRO", ver, pid, f"campo ausente: {campo}")
            if not str(pid).startswith(f"{ver}-"):
                add("AVISO", ver, pid, f"id não começa com '{ver}-'")
            if meta_os and p.get("os_version") != meta_os:
                add("ERRO", ver, pid,
                    f"os_version '{p.get('os_version')}' ≠ '{meta_os}' (mistura de gerações)")
            if p.get("categoria") not in CATEGORIAS:
                add("ERRO", ver, pid, f"categoria inválida: {p.get('categoria')!r}")
            dec = p.get("decisao")
            if dec not in DECISOES:
                add("ERRO", ver, pid, f"decisao fora dos rótulos fechados: {dec!r}")
            st = p.get("status_auditoria")
            if st not in STATUS_AUDITORIA:
                add("ERRO", ver, pid, f"status_auditoria inválido: {st!r}")
            ordem = p.get("ordem_rota_limpa")
            if dec == "INSTALAR" and ordem is None:
                add("ERRO", ver, pid, "INSTALAR sem ordem_rota_limpa")
            if dec in ("PULAR — COMBO", "PULAR — SUBSTITUÍDO", "HISTÓRICO", "EXCLUIR — SERVER") \
                    and ordem is not None:
                add("ERRO", ver, pid, f"{dec} não pode ter ordem_rota_limpa")
            if ordem is not None:
                if ordem in ordens:
                    add("ERRO", ver, pid, f"ordem_rota_limpa {ordem} repetida ({ordens[ordem]})")
                ordens[ordem] = pid
            sub = p.get("substituido_por")
            if dec in ("PULAR — COMBO", "PULAR — SUBSTITUÍDO") and not sub:
                add("AVISO", ver, pid, f"{dec} sem substituido_por")
            if sub and sub not in all_ids:
                add("ERRO", ver, pid, f"substituido_por aponta para id inexistente: {sub}")
            if sub and sub in all_ids and all_ids[sub] != ver:
                add("ERRO", ver, pid, f"substituido_por aponta para outra geração ({all_ids[sub]})")
            # Regra Client apenas
            reasons = looks_server(p.get("arquivo_esperado"), p.get("arquivo_local"),
                                   p.get("nome_oficial"), str(p.get("build_ou_versao") or ""))
            if reasons and dec != "EXCLUIR — SERVER":
                add("ERRO", ver, pid, "parece pacote Server mas decisao ≠ EXCLUIR — SERVER: "
                    + "; ".join(reasons))
            # Evidência
            if st == "CONFIRMADO_ARQUIVO" and not (p.get("arquivo_local") and p.get("sha256")):
                add("ERRO", ver, pid, "CONFIRMADO_ARQUIVO exige arquivo_local e sha256")
            if p.get("arquivo_local") and not p.get("sha256"):
                add("AVISO", ver, pid, "arquivo_local sem sha256 (rode crosscheck.py --write)")
            # Links
            url, ls = p.get("fonte_url"), p.get("status_link")
            if url and ls not in LINK_STATUS:
                add("ERRO", ver, pid, "fonte_url sem status_link validado (rode check_links.py)")
            if ls in ("OK_200", "ARQUIVO_PRESERVACAO") and not url:
                add("ERRO", ver, pid, f"status_link {ls} sem fonte_url")
            if ls is not None and ls not in LINK_STATUS:
                add("ERRO", ver, pid, f"status_link inválido: {ls!r}")
            pre = p.get("pre_requisitos")
            if pre is not None and not isinstance(pre, list):
                add("ERRO", ver, pid, "pre_requisitos deve ser uma lista")
    return problems
