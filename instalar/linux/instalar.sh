#!/bin/bash
# Instala o ArqSynth BIM nesta pasta (Linux de 64 bits; feito e testado no Ubuntu 24.04): o Python do programa na
# pasta .venv, as bibliotecas nas versões exatas de requirements-lock.txt e um lançador no menu de aplicações.
# Fora desta pasta só cria ~/.local/share/applications/arqsynth-bim.desktop e, se o utilizador disser que sim,
# instala pelo apt as bibliotecas do sistema que faltarem (Qt, OpenGL / Vulkan).
# Correr outra vez repara uma instalação.
set -u
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
cd "$HERE" || exit 1
echo
echo "ArqSynth BIM - instalação em $HERE"
echo

# 1. o Python 3.12 ou 3.13
PY=""
for c in python3.13 python3.12 python3; do
    if command -v "$c" >/dev/null 2>&1; then
        v="$("$c" -c 'import sys, struct; print("%d.%d-%d" % (sys.version_info[0], sys.version_info[1], struct.calcsize("P") * 8))' 2>/dev/null)"
        case "$v" in
            3.12-64|3.13-64) PY="$(command -v "$c")"; break ;;
        esac
    fi
done
if [ -z "$PY" ]; then
    echo "Não encontrei o Python 3.12 ou 3.13 de 64 bits. No Ubuntu 24.04: sudo apt install python3 python3-venv"
    exit 1
fi
echo "Python: $PY"

# 2. as bibliotecas do sistema (Debian / Ubuntu, pelo apt)
PKGS="python3-venv libgl1 libegl1 libxkbcommon0 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1
libxcb-render-util0 libxcb-shape0 libxcb-xinerama0 libxcb-randr0 libxcb-image0 libxcb-xfixes0 libxcb-sync1
libxcb-shm0 libxcb-util1 libxcb-xkb1 libx11-xcb1 libxrender1 libxi6 libsm6 libice6 libfontconfig1 libfreetype6
libdbus-1-3 libatomic1 mesa-vulkan-drivers"
if command -v dpkg-query >/dev/null 2>&1 && command -v apt-get >/dev/null 2>&1; then
    missing=""
    for p in $PKGS; do
        dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "install ok installed" || missing="$missing $p"
    done
    # (the GLib: libglib2.0-0t64 in Ubuntu 24.04, libglib2.0-0 before)
    if ! dpkg-query -W -f='${Status}' libglib2.0-0t64 2>/dev/null | grep -q "install ok installed" && \
       ! dpkg-query -W -f='${Status}' libglib2.0-0 2>/dev/null | grep -q "install ok installed"; then
        if apt-cache show libglib2.0-0t64 >/dev/null 2>&1; then missing="$missing libglib2.0-0t64"; else missing="$missing libglib2.0-0"; fi
    fi
    if [ -n "$missing" ]; then
        echo
        echo "Faltam estas bibliotecas do sistema:$missing"
        read -r -p "Instalar agora com o apt (pede a sua senha)? [s/N] " answer
        case "$answer" in
            [sSyY]*) sudo apt-get update && sudo apt-get install -y --no-install-recommends $missing || {
                         echo "O apt não as instalou: veja as mensagens acima."; exit 1; } ;;
            *) echo "Sem elas o programa pode não abrir. Para as instalar depois:"
               echo "    sudo apt-get install$missing" ;;
        esac
    fi
else
    echo "(Sistema sem apt: confirme que tem o Qt para X11 (xcb), OpenGL ou Vulkan, fontconfig e libatomic.)"
fi

# 3. o Python do programa, nesta pasta
if [ ! -x "$HERE/.venv/bin/python" ]; then
    echo "A criar o Python do programa (pasta .venv)..."
    "$PY" -m venv "$HERE/.venv" || { echo "Não consegui criar a pasta .venv (falta o pacote python3-venv?)."; exit 1; }
fi

# 4. as bibliotecas do programa
echo
echo "A instalar as bibliotecas do programa: cerca de 400 MB descarregados do PyPI (o repositório oficial do"
echo "Python). Pode demorar alguns minutos."
echo
"$HERE/.venv/bin/python" -m pip install --disable-pip-version-check --upgrade pip
"$HERE/.venv/bin/python" -m pip install --disable-pip-version-check --no-deps -r "$HERE/requirements-lock.txt" || {
    echo; echo "A instalação das bibliotecas falhou (veja as mensagens acima: falta de internet?). Volte a tentar."; exit 1; }

echo
echo "A verificar..."
if ! "$HERE/.venv/bin/python" -c "import ifcopenshell.geom, manifold3d, PySide6.QtWidgets, wgpu, pygfx" 2>/dev/null; then
    echo "As bibliotecas foram instaladas mas não carregam: veja LEIA-ME.txt."
    exit 1
fi

# 5. o lançador no menu de aplicações
chmod +x "$HERE/arqsynth-bim.sh"
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$apps"
cat > "$apps/arqsynth-bim.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=ArqSynth BIM
Comment=Modelador BIM nativo IFC
Exec="$HERE/arqsynth-bim.sh" %f
Icon=$HERE/arqbim/assets/arqsynth-bim-icone.svg
Terminal=false
Categories=Graphics;Engineering;
EOF
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$apps" >/dev/null 2>&1

echo
echo "Pronto. O ArqSynth BIM abre pelo menu de aplicações (ArqSynth BIM) ou com:"
echo "    \"$HERE/arqsynth-bim.sh\""
echo
