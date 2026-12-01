"""(0.659) The GitHub releases: dist/ArqSynth_BIM_<version>_windows.zip and dist/ArqSynth_BIM_<version>_linux.tar.gz,
made from what is committed (git HEAD, not the working folder), with each system's installer and LEIA-ME
(instalar/), the Windows shortcut's icon drawn from the logo, and dist/SHA256SUMS.txt.

    python scripts/fazer_releases.py

Run where git is (the WSL) with the program's environment (PySide6 draws the icon; without it the shortcut has the
Python icon). Left out of both: the tests, the developer's launchers (the .bat files of the root: WSL, benchmark,
checks) and the repository's own files."""

import hashlib
import io
import os
import re
import subprocess
import sys
import tarfile
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
LEFT_OUT = ("tests/", "instalar/", ".gitattributes", ".gitignore", "TESTAR.md", "captura-arqsynth-ui.png")


def version():
    with open(os.path.join(ROOT, "arqbim", "__init__.py"), encoding="utf-8") as fh:
        return re.search(r'__version__ = "([^"]+)"', fh.read()).group(1)


def committed():
    """{path: (bytes, mode)} of every file in git HEAD; and the commit's time."""
    data = subprocess.run(["git", "archive", "--format=tar", "HEAD"], cwd=ROOT, capture_output=True,
                          check=True).stdout
    when = int(subprocess.run(["git", "log", "-1", "--format=%ct"], cwd=ROOT, capture_output=True, text=True,
                              check=True).stdout.strip())
    out = {}
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        for member in tar.getmembers():
            if member.isfile():
                out[member.name] = (tar.extractfile(member).read(), member.mode)
    return out, when


def program(files):
    """The program's own files: all but the tests, the root's .bat files and the repository's."""
    return {p: v for p, v in files.items()
            if not p.startswith(LEFT_OUT) and not ("/" not in p and p.lower().endswith(".bat"))}


def crlf(data):
    return data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")


def lf(data):
    return data.replace(b"\r\n", b"\n")


def readme(files, name, ver):
    return files["instalar/" + name][0].decode("utf-8").replace("{version}", ver).encode("utf-8")


def icon():
    """The logo as a Windows .ico (256 px), or None (no PySide6 here)."""
    try:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6 import QtCore, QtGui, QtSvg
    except ImportError:
        return None
    app = QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])     # noqa: F841 (Qt needs it)
    renderer = QtSvg.QSvgRenderer(os.path.join(ROOT, "arqbim", "assets", "arqsynth-bim-icone.svg"))
    if not renderer.isValid():
        return None
    image = QtGui.QImage(256, 256, QtGui.QImage.Format.Format_ARGB32)
    image.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(image)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.end()
    buffer = QtCore.QBuffer()
    buffer.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "ICO"):
        return None
    return bytes(buffer.data())


def windows(files, ver, when):
    top = "ArqSynth_BIM_{}/".format(ver)
    entries = {}
    for path, (data, _mode) in program(files).items():
        entries[path] = crlf(data) if path.lower().endswith((".bat", ".cmd")) else data
    entries["Instalar ArqSynth BIM.bat"] = crlf(files["instalar/windows/Instalar ArqSynth BIM.bat"][0])
    entries["ArqSynth BIM.bat"] = crlf(files["instalar/windows/ArqSynth BIM.bat"][0])
    script = lf(files["instalar/windows/instalar.ps1"][0])
    if not script.startswith(b"\xef\xbb\xbf"):
        script = b"\xef\xbb\xbf" + script          # (Windows PowerShell 5.1 reads its accents only with this mark)
    entries["instalar/instalar.ps1"] = crlf(script)
    drawn = icon()
    if drawn:
        entries["instalar/arqsynth-bim.ico"] = drawn
    entries["LEIA-ME.txt"] = crlf(readme(files, "LEIA-ME-windows.txt", ver))
    out = os.path.join(DIST, "ArqSynth_BIM_{}_windows.zip".format(ver))
    stamp = time.localtime(when)[:6]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path in sorted(entries):
            info = zipfile.ZipInfo(top + path, date_time=stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, entries[path])
    return out, len(entries), bool(drawn)


def linux(files, ver, when):
    top = "ArqSynth_BIM_{}/".format(ver)
    entries = {p: (d, m) for p, (d, m) in program(files).items()}
    for name in ("instalar.sh", "arqsynth-bim.sh"):
        entries[name] = (lf(files["instalar/linux/" + name][0]), 0o755)
    entries["LEIA-ME.txt"] = (lf(readme(files, "LEIA-ME-linux.txt", ver)), 0o644)
    out = os.path.join(DIST, "ArqSynth_BIM_{}_linux.tar.gz".format(ver))
    with tarfile.open(out, "w:gz", compresslevel=9, format=tarfile.PAX_FORMAT) as tar:
        folder = tarfile.TarInfo(top.rstrip("/"))
        folder.type, folder.mode, folder.mtime = tarfile.DIRTYPE, 0o755, when
        tar.addfile(folder)
        for path in sorted(entries):
            data, mode = entries[path]
            info = tarfile.TarInfo(top + path)
            info.size, info.mtime = len(data), when
            info.mode = 0o755 if mode & 0o111 else 0o644
            tar.addfile(info, io.BytesIO(data))
    return out, len(entries)


def main():
    status = subprocess.run(["git", "status", "--porcelain", "--", "arqbim", "instalar", "requirements-lock.txt"],
                            cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if status:
        print("Atenção: há alterações por gravar (os pacotes levam só o que está no git):\n" + status)
    ver = version()
    files, when = committed()
    os.makedirs(DIST, exist_ok=True)
    win, n_win, drawn = windows(files, ver, when)
    lin, n_lin = linux(files, ver, when)
    sums = []
    for path in (win, lin):
        with open(path, "rb") as fh:
            sums.append("{}  {}".format(hashlib.sha256(fh.read()).hexdigest(), os.path.basename(path)))
    with open(os.path.join(DIST, "SHA256SUMS.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(sums) + "\n")
    for path, n in ((win, n_win), (lin, n_lin)):
        print("{}  {} ficheiros  {:.1f} MB".format(os.path.basename(path), n, os.path.getsize(path) / 1e6))
    print("ícone do Windows:", "sim" if drawn else "não (sem PySide6)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
