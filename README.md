# ArqSynth_BIM
ArqSynth BIM — an open-source, IFC-native BIM modeler for architects and engineers: fast direct modeling, drawings and sheets, building regulation checks, Eurocode-based structural analysis, and export to IFC, DWG, PDF, SKP, 3DM, GLB, and USDZ. Built with Python, Qt, and wgpu.

The interface is in Portuguese. These are early releases: try them out and keep copies of your projects.

## Download and install

Get the package for your system from [Releases](https://github.com/arqomes/ArqSynth_BIM/releases). Each package has a `LEIA-ME.txt` (Portuguese and English) with the full steps.

**Windows 10/11 (64-bit)**

1. Extract `ArqSynth_BIM_<version>_windows.zip` to a folder of yours (no administrator rights needed).
2. Double-click `Instalar ArqSynth BIM.bat`. It installs Python 3.13 with winget if you have none (it asks first), downloads the libraries from PyPI (about 400 MB) and adds an «ArqSynth BIM» shortcut to the desktop and the Start menu.

On Windows 11 with Smart App Control on, the unsigned IfcOpenShell libraries may be blocked. In that case, use the Linux package inside WSL (Ubuntu 24.04).

**Linux (64-bit; made and tested on Ubuntu 24.04, also inside WSL)**

```bash
tar -xzf ArqSynth_BIM_<version>_linux.tar.gz
cd ArqSynth_BIM_<version>
./instalar.sh          # asks before installing missing system libraries with apt
./arqsynth-bim.sh      # or «ArqSynth BIM» in the applications menu
```

## From the source

Python 3.13 (3.12 on Linux), 64-bit:

```bash
python -m venv .venv
.venv/bin/pip install --no-deps -r requirements-lock.txt     # Windows: .venv\Scripts\pip
.venv/bin/python -m arqbim
```

What changed in each version: [CHANGELOG.md](CHANGELOG.md). License: [MPL 2.0](LICENSE).
