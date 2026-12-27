#!/usr/bin/env bash
# Lançador de duplo-clique (macOS) do Baixador de Updates Oficiais — Mac OS X 10.0 a 10.5 (PPC).
# Procura um Python 3 com interface gráfica (tkinter, Tk 8.6+) e abre o app/baixador_macosx_ppc.py.
# Argumentos extras são repassados ao app (ex.: ./Baixar_Updates_MacOSX.command --dry-run).

cd "$(dirname "$0")" || exit 1
export TK_SILENCE_DEPRECATION=1

APP="app/baixador_macosx_ppc.py"
if [ ! -f "$APP" ]; then
  echo "Não encontrei $APP. Mantenha este arquivo na pasta principal do projeto."
  exit 1
fi

# Ordem de preferência: Python oficial (python.org), Homebrew e, por último, o do sistema.
CANDIDATOS=(
  "/Library/Frameworks/Python.framework/Versions/Current/bin/python3"
  "/opt/homebrew/bin/python3"
  "/usr/local/bin/python3"
  "$(command -v python3 2>/dev/null)"
)

# Serve o Python que tem tkinter com Tk 8.6 ou mais novo. O Tk 8.5 que a Apple põe no
# /usr/bin/python3 pode abrir a janela em branco ou fechar o app nos macOS atuais.
serve() {
  [ -n "$1" ] && [ -x "$1" ] || return 1
  # Sem as Command Line Tools, só chamar o /usr/bin/python3 abre o aviso para instalá-las.
  if [ "$1" = "/usr/bin/python3" ] && ! xcode-select -p >/dev/null 2>&1; then
    return 1
  fi
  "$1" -c "import sys, tkinter; sys.exit(0 if tkinter.TkVersion >= 8.6 else 1)" >/dev/null 2>&1
}

PY=""
for c in "${CANDIDATOS[@]}"; do
  if serve "$c"; then
    PY="$c"
    break
  fi
done

if [ -z "$PY" ]; then
  MSG="Não encontrei um Python 3 com interface gráfica (tkinter). Instale o Python 3 oficial em https://www.python.org/downloads/macos/ e dê dois cliques neste arquivo de novo."
  echo "$MSG"
  osascript -e "display alert \"Python 3 não encontrado\" message \"$MSG\"" >/dev/null 2>&1
  exit 1
fi

echo "Usando $PY ($("$PY" --version 2>&1))"
echo "Abrindo o Baixador de Updates do Mac OS X PPC… (deixe esta janela do Terminal aberta)"
exec "$PY" "$APP" "$@"
