#!/bin/bash
# Abre o ArqSynth BIM (depois de instalado com ./instalar.sh). Erros ficam em ~/ArqSynth BIM/arqbim.log
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
if [ ! -x "$HERE/.venv/bin/python" ]; then
    echo "O ArqSynth BIM ainda não está instalado nesta pasta: corra ./instalar.sh"
    exit 1
fi
# dentro do Linux do Windows (WSL): a placa gráfica por OpenGL sobre Direct3D 12 (o WSL não tem Vulkan)
if grep -qi microsoft /proc/version 2>/dev/null; then
    export LD_LIBRARY_PATH="/usr/lib/wsl/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    export GALLIUM_DRIVER="${GALLIUM_DRIVER:-d3d12}"
    export WGPU_BACKEND_TYPE="${WGPU_BACKEND_TYPE:-OpenGL}"
fi
# a tela 3D precisa de uma janela X11 (no Wayland, pelo XWayland)
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-xcb}"
cd "$HERE" || exit 1
exec "$HERE/.venv/bin/python" -m arqbim "$@"
