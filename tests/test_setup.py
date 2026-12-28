import http.server
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from threading import Thread
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import packages  # noqa: E402
import setup  # noqa: E402
import setup_word  # noqa: E402
import start  # noqa: E402

GB = 1024**3
windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Tests a Windows file")


def versions(name):
    lines = (ROOT / name).read_text(encoding="utf-8").splitlines()
    return dict(line.lower().split("==") for line in lines if line and line[0] not in "#-")


def test_exact_versions_cover_every_library():
    exact = versions("requirements-lock.txt")

    assert versions("requirements.txt").items() <= exact.items()
    assert {name: importlib.metadata.version(name) for name in exact} == exact


# --- Opening setup.cmd and start.cmd ---------------------------------------


def open_file(name, folder, **environment):
    """Run a .cmd file as Windows does, with N as the answer to every question."""
    return subprocess.run(
        f'"{os.environ["COMSPEC"]}" /c ""{folder / name}""',
        cwd=os.environ["SYSTEMROOT"],
        env={**os.environ, **environment},
        input="N\n" * 5,
        capture_output=True,
        text=True,
        timeout=60,
    )


@pytest.fixture
def folder(tmp_path):
    """A folder with a difficult name and a setup.py that only says hello."""
    folder = tmp_path / "CV & Scorer (1) é"
    (folder / "scripts").mkdir(parents=True)
    for name in ("setup.cmd", "start.cmd"):
        shutil.copy(ROOT / name, folder)
    (folder / "scripts" / "setup.py").write_text("print('Hello from setup'); raise SystemExit(3)")
    return folder


@pytest.mark.parametrize("name", ["setup.cmd", "start.cmd"])
def test_windows_can_read_the_files(name):
    data = (ROOT / name).read_bytes()

    assert data.isascii()
    assert data.count(b"\n") == data.count(b"\r\n")
    assert "*.cmd text eol=crlf" in (ROOT / ".gitattributes").read_text()


@windows_only
def test_setup_finds_python(folder):
    # Python can be missing from PATH, so make sure that it is there.
    path = f"{Path(sys.base_prefix)}{os.pathsep}{os.environ['PATH']}"
    result = open_file("setup.cmd", folder, PATH=path)

    assert "Hello from setup" in result.stdout
    assert result.returncode == 3


@windows_only
def test_setup_explains_that_python_is_missing(folder, tmp_path):
    system = str(Path(os.environ["SYSTEMROOT"]) / "System32")
    result = open_file("setup.cmd", folder, PATH=system, LOCALAPPDATA=str(tmp_path))

    assert "needs Python 3.12" in result.stdout
    assert "https://www.python.org/downloads/" in result.stdout
    assert "Hello" not in result.stdout
    assert result.returncode == 1


@windows_only
def test_python_is_never_installed_without_a_yes(folder, tmp_path):
    fake = tmp_path / "fake"
    fake.mkdir()
    (fake / "winget.cmd").write_text(f"@echo installed> \"{tmp_path / 'installed'}\"\r\n")
    path = f"{fake};{Path(os.environ['SYSTEMROOT']) / 'System32'}"
    result = open_file("setup.cmd", folder, PATH=path, LOCALAPPDATA=str(tmp_path))

    assert "Install Python 3.13 [Y,N]?" in result.stdout
    assert not (tmp_path / "installed").exists()


@windows_only
def test_setup_opened_inside_the_zip_file(tmp_path):
    shutil.copy(ROOT / "setup.cmd", tmp_path)

    assert "Extract All" in open_file("setup.cmd", tmp_path).stdout


@windows_only
def test_start_before_setup(folder):
    assert "Open setup.cmd first" in open_file("start.cmd", folder).stdout


# --- Setting up ------------------------------------------------------------


@pytest.fixture
def new_computer(monkeypatch, tmp_path):
    """Nothing is set up yet. Lists the scripts that would run."""
    ran = []
    monkeypatch.setattr(setup, "ROOT", tmp_path)
    monkeypatch.setattr(setup, "check_computer", lambda: None)
    monkeypatch.setattr(setup, "has_rewrites", lambda: False)
    monkeypatch.setattr(setup, "has_word", lambda: True)
    monkeypatch.setattr(setup, "make_environment", lambda: True)
    monkeypatch.setattr(setup, "run", lambda script: ran.append(script) or True)
    monkeypatch.setattr(setup.config, "LANGUAGETOOL_PATH", tmp_path / "missing")
    monkeypatch.setattr(setup.shutil, "disk_usage", lambda path: SimpleNamespace(free=50 * GB))
    for name in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        monkeypatch.delenv(name, raising=False)
    return ran


def answer(monkeypatch, *answers):
    answers = iter(answers)
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))


def test_optional_parts_need_a_yes(new_computer, monkeypatch):
    answer(monkeypatch, "", "n", "no")
    setup.main()

    assert new_computer == ["download_model.py", "download_languagetool.py"]


def test_everything_is_set_up(new_computer, monkeypatch, capsys):
    answer(monkeypatch, "Y", "yes")
    setup.main()

    assert new_computer[2:] == ["download_ollama.py", "setup_word.py"]
    assert "NOT READY" not in capsys.readouterr().out


def test_word_is_not_offered_without_word(new_computer, monkeypatch):
    monkeypatch.setattr(setup, "has_word", lambda: False)
    answer(monkeypatch, "n")
    setup.main()

    assert "setup_word.py" not in new_computer


def test_failed_part_is_reported(new_computer, monkeypatch, capsys):
    monkeypatch.setattr(setup, "run", lambda script: script != "download_languagetool.py")
    answer(monkeypatch, "n", "n")
    setup.main()
    output = capsys.readouterr().out

    assert "NOT READY  Grammar" in output
    assert "Ready      Scoring" in output
    assert "open setup.cmd again" in output


def test_missing_libraries_stop_setup(new_computer, monkeypatch):
    monkeypatch.setattr(setup, "make_environment", lambda: False)
    answer(monkeypatch, "n", "n")

    with pytest.raises(SystemExit, match="cannot run yet"):
        setup.main()
    assert new_computer == []


@pytest.mark.parametrize(("free", "rewrites", "enough"), [(2, "n", 0), (4, "n", 1), (4, "y", 0), (11, "y", 1)])
def test_free_space(new_computer, monkeypatch, free, rewrites, enough):
    monkeypatch.setattr(setup.shutil, "disk_usage", lambda path: SimpleNamespace(free=free * GB))
    answer(monkeypatch, rewrites, "n")
    if enough:
        setup.main()
    else:
        with pytest.raises(SystemExit, match="free space"):
            setup.main()
    assert bool(new_computer) == bool(enough)


def test_folder_that_will_not_work(new_computer, monkeypatch, tmp_path):
    monkeypatch.setenv("OneDrive", str(tmp_path.parent))
    with pytest.raises(SystemExit, match="OneDrive"):
        setup.main()

    monkeypatch.setattr(setup, "ROOT", tmp_path / ("long" * 30))
    with pytest.raises(SystemExit, match="too long"):
        setup.main()
    assert new_computer == []


def test_damaged_download_is_not_kept(monkeypatch, tmp_path):
    monkeypatch.setattr(packages, "download", lambda url, file: bool(file.write_bytes(b"wrong")))

    with pytest.raises(SystemExit, match="did not download correctly"):
        packages.install("Test", "https://example.com/a.zip", "0" * 64, tmp_path / "test")
    assert list(tmp_path.iterdir()) == []


# --- The Word add-in -------------------------------------------------------


@pytest.fixture
def word(monkeypatch, tmp_path):
    """Word's settings, in a part of the registry that is only for this test."""
    import winreg

    base = rf"SOFTWARE\CV Scorer test {os.getpid()}"
    monkeypatch.setattr(setup_word, "REGISTRY_KEY", rf"{base}\Developer")
    monkeypatch.setattr(setup_word, "CATALOGS_KEY", rf"{base}\TrustedCatalogs")
    monkeypatch.setattr(setup_word, "SHARE_URL", str(setup_word.MANIFEST.parent))
    monkeypatch.setattr(setup_word, "certificate_tool", lambda *arguments: None)
    state = SimpleNamespace(shared=None, allowed=True, asked=0)

    def run_as_administrator(script, name, path=None, user=None):
        state.asked += 1
        if state.allowed:
            state.shared = path
        return state.allowed

    def developer_copy():
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, setup_word.REGISTRY_KEY) as key:
                return winreg.QueryValueEx(key, setup_word.addin_id())[0]
        except FileNotFoundError:
            return None

    state.developer_copy = developer_copy
    monkeypatch.setattr(setup_word, "run_as_administrator", run_as_administrator)
    monkeypatch.setattr(setup_word, "shared_path", lambda: state.shared)
    yield state
    for key in (rf"TrustedCatalogs\{setup_word.CATALOG_ID}", "TrustedCatalogs", "Developer", ""):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, rf"{base}\{key}".rstrip("\\"))
        except FileNotFoundError:
            pass


@windows_only
def test_shared_folder_replaces_the_other_way(word):
    setup_word.set_up()
    assert word.developer_copy() == str(setup_word.MANIFEST)

    setup_word.use_shared_folder()
    assert setup_word.has_catalog() and word.developer_copy() is None

    # Renewing the certificate must not add a second copy, and nothing asks twice.
    setup_word.set_up()
    setup_word.use_shared_folder()
    assert word.developer_copy() is None and word.asked == 1


@windows_only
def test_nothing_changes_if_the_user_says_no(word):
    setup_word.set_up()
    word.allowed = False

    with pytest.raises(SystemExit, match="nothing was changed"):
        setup_word.use_shared_folder()
    assert not setup_word.has_catalog() and word.developer_copy()


@windows_only
def test_remove_undoes_the_shared_folder(word):
    setup_word.use_shared_folder()
    setup_word.remove()

    assert not setup_word.has_catalog() and word.shared is None


def test_shared_folder_holds_nothing_private():
    folder = setup_word.MANIFEST.parent

    names = {path.name for path in folder.iterdir()} - {".gitkeep"}
    assert names == {"icons", "index.html", "manifest.xml"}


# --- Starting --------------------------------------------------------------


@pytest.fixture
def other_server(monkeypatch):
    """A server at CV Scorer's address. Change `answer` to change what it says."""
    state = SimpleNamespace(answer=b"", opened=[])

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(state.answer)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(start.config, "PORT", server.server_port)
    monkeypatch.setattr(start, "PANEL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setattr(start.webbrowser, "open", state.opened.append)
    yield state
    server.shutdown()


def test_start_opens_a_server_that_is_running(other_server):
    other_server.answer = json.dumps({"server": "running", "version": start.config.VERSION}).encode()
    start.main()

    assert other_server.opened == [start.PANEL]


@pytest.mark.parametrize("old", [{}, {"version": "1"}])
def test_start_notices_a_server_from_before_an_update(other_server, old):
    other_server.answer = json.dumps({"server": "running", **old}).encode()

    with pytest.raises(SystemExit, match="old version is still running"):
        start.main()
    assert other_server.opened == []


@pytest.mark.parametrize("reply", [b"<html>", b"[]", b"{}", b'{"server": "nginx"}'])
def test_start_leaves_another_program_alone(other_server, reply):
    other_server.answer = reply

    with pytest.raises(SystemExit, match="Another program is using port"):
        start.main()
    assert other_server.opened == []


def test_panel_says_how_to_start_the_server():
    for name in ("panel/panel.js", "chrome-extension/background.js"):
        messages = re.findall(r"The local server is not running[^\"]*", (ROOT / name).read_text("utf-8"))
        assert messages and all("start.cmd" in message for message in messages)
