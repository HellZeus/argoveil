"""Managed offline llama.cpp CUDA backend for Qwen3.5 video observations."""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

from common import PROJECT_ROOT, read_json, within_project
from eventlog import event, stage

# Part of the vision cache key: any change to how the engine decodes recomputes observations.
SERVER_ARGS = ["-ngl", "99", "-fa", "on", "-c", "8192", "-np", "1", "--video-fps", "1",
               "--video-timestamp-interval", "1000", "--reasoning", "off", "--jinja"]
# Argoveil : température 0 (essai sur 3 vidéos : 90 % du texte écran confirmé contre 84 % à 0,7, même temps, lecture stable)
SAMPLING = {"temperature": 0.0, "top_p": 0.8, "top_k": 20, "repeat_penalty": 1.1}
PATH_FIELDS = ("binary", "model", "projector")


B10950_OCTETS = 43259392  # ggml-vulkan.dll de llama.cpp b10950


def vulkan(binary):
    return (Path(binary).parent / "ggml-vulkan.dll").is_file()


def engine_args(binary):
    """Argoveil, carte AMD : sans flash attention et par lots de 1024 (RX 5700 XT, 4 lectures : 13,1 s chacune contre 15,0)."""
    if not vulkan(binary):
        return SERVER_ARGS
    # --no-warmup : sans flash attention, la chauffe réserve 4,7 Go pour une image de 1472 x 1472, jamais lue ici (384 jetons au plus)
    args = [*SERVER_ARGS, "-ub", "1024", "--no-warmup"]
    args[args.index("-fa") + 1] = "off"
    return args


# Scratch folders of a crashed worker are older than this process.
PROCESS_STARTED = time.time()


class TransientVisionError(RuntimeError):
    """Engine timeout or refusal: the group is retried (after an engine restart when needed)."""


def cache_identity(lock):
    # Cache keys must not depend on where the project is checked out.
    if not lock:
        return lock
    paths = {name: Path(lock[name]).resolve().relative_to(PROJECT_ROOT).as_posix()
             if Path(lock[name]).resolve().is_relative_to(PROJECT_ROOT) else Path(lock[name]).name
             for name in PATH_FIELDS if lock.get(name)}
    return {**{key: value for key, value in lock.items() if key not in PATH_FIELDS}, **paths,
            "serverArgs": SERVER_ARGS, "sampling": SAMPLING}


def bind_to_worker(child):
    """Windows: kill llama-server with this process, even on a hard crash. Best-effort, no-op elsewhere."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class Extended(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", ctypes.c_uint64 * 6),
                        ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                        ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return None
        info = Extended()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not (kernel32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
                and kernel32.AssignProcessToJobObject(job, int(child._handle))):
            kernel32.CloseHandle(job)
            return None
        return job
    except Exception:
        return None


def release_job(job):
    if job:
        try:
            import ctypes
            from ctypes import wintypes
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle(job)
        except Exception:
            pass


def remove_stale_scratch(cache: Path):
    """Remove scratch folders left by a crashed worker; folders still in use are kept."""
    for folder in cache.glob("native-vision-*"):
        try:
            if not folder.is_dir():
                continue
            if not folder.name.startswith("native-vision-stale-"):
                if max([folder.stat().st_mtime, *(item.stat().st_mtime for item in folder.iterdir())]) > PROCESS_STARTED - 60:
                    continue
                # Renaming fails on Windows while a live engine still holds a file open.
                renamed = folder.with_name("native-vision-stale-" + secrets.token_hex(4))
                folder.rename(renamed)
                folder = renamed
            target = within_project(folder)
            if target.parent == cache:
                shutil.rmtree(target)
                event("native.scratch.cleanup", "Dossier temporaire orphelin du moteur natif supprimé.", level="debug")
        except OSError:
            continue


def native_lock(config):
    # Argoveil : le modèle est celui choisi dans les réglages (config["visionGguf"]) ; ses « yeux » (mmproj) sont à côté de lui.
    directory = within_project(config["nativeVisionDir"])
    model = directory / "models" / config["visionGguf"]
    projector = next(iter(sorted(model.parent.glob("mmproj*.gguf"))), None)
    binary = directory / "bin_images/llama-server.exe"  # Argoveil, carte AMD : un moteur à part, il lit mieux les images
    if not binary.is_file() or not vulkan(directory / "bin/llama-server.exe"):  # resté là après un passage à une carte NVIDIA
        binary = directory / "bin/llama-server.exe"
    for path in (binary, model):
        if not path.is_file():
            raise RuntimeError(f"Fichier du moteur absent : {path.name}. Réinstaller le moteur vidéo depuis Argoveil.")
    if not projector:
        raise RuntimeError("Ce modèle ne lit pas les images (fichier mmproj absent).")
    # AMD : moteur reconnu à la taille de sa bibliothèque ; après une mise à jour, une vidéo à moitié lue ne mélange pas deux moteurs
    neuf = binary.parent.name == "bin_images" and vulkan(binary) and (binary.parent / "ggml-vulkan.dll").stat().st_size == B10950_OCTETS
    return {"engine": "b10950" if neuf else "b11960", "binary": str(binary), "model": str(model), "projector": str(projector),
            "bytes": model.stat().st_size, "backend": "llama_cpp", "quantization": model.stem}


def request_payload(encoded_video, frames, context, schema, limit):
    from runtime import SYSTEM_PROMPT
    metadata = {"interval": {"startMs": frames[0]["startMs"], "endMs": frames[-1]["endMs"]},
                "observedFrameTimesMs": [frame["ptsMs"] for frame in frames],
                "audioContext": context, "outputSchema": schema}
    return {"messages": [{"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": [
            {"type": "input_video", "input_video": {"url": "data:video/mp4;base64," + encoded_video}},
            {"type": "text", "text": json.dumps(metadata, ensure_ascii=False)}]}],
        "response_format": {"type": "json_schema", "json_schema": {"name": "visual", "schema": schema, "strict": True}},
        "max_tokens": limit, **SAMPLING, "cache_prompt": False, "timings": True}


class NativeVision:
    def __init__(self, config, lock):
        self.config, self.lock = config, lock
        self.child = self.log = self.job = None
        self.key = secrets.token_urlsafe(24)
        self.url = None
        cache = within_project(config["cacheDir"])
        cache.mkdir(parents=True, exist_ok=True)
        remove_stale_scratch(cache)
        self.scratch = within_project(Path(tempfile.mkdtemp(prefix="native-vision-", dir=cache)))
        self.previous_clip = None

    def server_args(self):
        return [*engine_args(self.lock["binary"]), "--image-max-tokens", str(self.config["visionMaxPixels"] // 1024), "--perf"]

    def start(self):
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        self.log = (self.scratch / "engine.log").open("w", encoding="utf-8")
        # The key never appears on a command line readable by other local processes.
        key_file = self.scratch / "api-key.txt"
        key_file.write_text(self.key + "\n", encoding="utf-8")
        # Argoveil : sans CUDA (moteur Vulkan des cartes AMD), llama.cpp prend de lui-même la carte dédiée.
        cuda = [] if vulkan(self.lock["binary"]) else ["--device", "CUDA" + self.config["device"].split(":")[-1]]
        command = [self.lock["binary"], "-m", self.lock["model"], "--mmproj", self.lock["projector"],
                   "--host", "127.0.0.1", "--port", str(port), "--api-key-file", str(key_file),
                   *cuda, *self.server_args(), "-lv", "0"]
        try:
            self.child = subprocess.Popen(command, stdout=self.log, stderr=self.log,
                                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.job = bind_to_worker(self.child)
            started = time.perf_counter()
            while True:
                if self.child.poll() is not None:
                    raise RuntimeError("Le moteur CUDA natif s’est arrêté pendant son chargement.")
                try:
                    self.request("/health", timeout=1)
                    break
                except (urllib.error.URLError, TimeoutError) as error:
                    if isinstance(error, urllib.error.HTTPError) and error.code != 503:
                        raise
                    if time.perf_counter() - started > 180:
                        raise TimeoutError("Chargement du moteur CUDA natif trop long.")
                    time.sleep(0.2)
            key_file.unlink(missing_ok=True)
            event("native.started", "Moteur vidéo CUDA natif prêt, raisonnement désactivé.",
                  pid=self.child.pid, engine=self.lock["engine"], quantization="q4_k_m")
        except Exception:
            # The scratch folder stays usable for a later restart; close() removes it.
            key_file.unlink(missing_ok=True)
            self.stop()
            raise

    def request(self, path, payload=None, timeout=180):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(self.url + path, body,
                    {"Content-Type": "application/json", "Authorization": "Bearer " + self.key})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if path == "/health":
                raise
            try:
                message = json.loads(error.read()).get("error", {}).get("message", "Requête refusée.")
            except (ValueError, AttributeError):
                message = "Requête refusée."
            raise TransientVisionError(f"Moteur vidéo natif HTTP {error.code} : {str(message)[:1000]}") from error

    def encode(self, paths, frames):
        paths = [within_project(path) for path in paths]
        signature = tuple((str(path), frame["startMs"], frame["endMs"]) for path, frame in zip(paths, frames))
        clip = self.scratch / "clip.mp4"
        if signature != self.previous_clip:
            if not paths or len(paths) != len(frames):
                raise ValueError("Captures vidéo absentes ou incohérentes.")
            listing = self.scratch / "frames.ffconcat"
            lines = ["ffconcat version 1.0"]
            for path in paths:
                escaped = path.as_posix().replace("'", "'\\''")
                lines += [f"file '{escaped}'", "duration 1"]
            listing.write_text("\n".join(lines) + "\n", encoding="utf-8")
            from media import run
            with stage("vision.clip", "Préparation de la vidéo native à une image par seconde.", inputFrames=len(frames)):
                run(self.config["ffmpegBinary"], ["-hide_banner", "-loglevel", "error", "-y",
                     "-f", "concat", "-safe", "0", "-i", str(listing), "-r", "1",
                     "-frames:v", str(len(frames)), "-c:v", "libx264rgb", "-crf", "0",
                     "-preset", "ultrafast", "-pix_fmt", "rgb24", str(clip)], 60, operation="media.native_video")
            self.previous_clip = signature
        return base64.b64encode(clip.read_bytes()).decode("ascii")

    def observe(self, paths, frames, context, attempt=0):
        from runtime import generation_schema, parse_visual_output
        encoded = self.encode(paths, frames)
        limit = min(8192, self.config["visionMaxNewTokens"] * (attempt + 1))
        if self.child is None or self.child.poll() is not None:
            event("native.restart", "Moteur vidéo natif arrêté : redémarrage.", level="warn")
            self.restart()
        with stage("vision.generate", "Analyse vidéo Qwen sur CUDA natif et génération du JSON.",
                   inputFrames=len(frames), maxNewTokens=limit, attempt=attempt + 1, backend="llama_cpp"):
            try:
                response = self.request("/v1/chat/completions", request_payload(encoded, frames, context, generation_schema(attempt), limit))
            except (TimeoutError, urllib.error.URLError) as error:
                # With -np 1 the engine keeps decoding an abandoned request and would block the next one.
                event("native.restart", "Requête native sans réponse : redémarrage du moteur.", level="warn",
                      errorType=type(error).__name__)
                self.restart()
                raise TransientVisionError("Moteur vidéo natif sans réponse : " + str(error)) from error
        usage = response["usage"]
        raw = response["choices"][0]["message"].get("content")
        if not isinstance(raw, str):
            raise ValueError("Moteur vidéo natif : réponse sans contenu texte.")
        value = parse_visual_output(raw, usage["completion_tokens"], limit)
        timings = response.get("timings", {})
        event("vision.generate.result", "Observation JSON native obtenue et validée.",
              outputTokens=usage["completion_tokens"], inputTokens=usage["prompt_tokens"],
              tokensPerSecond=round(timings.get("predicted_per_second", 0), 2),
              nativePromptMs=round(timings.get("prompt_ms", 0)), backend="llama_cpp",
              screenTextEntries=len(value["screenText"]), uncertainties=len(value["uncertainties"]))
        return {"observation": value, "inputTokens": usage["prompt_tokens"], "outputTokens": usage["completion_tokens"],
                "backend": "llama_cpp", "engine": self.lock["engine"], "quantization": "q4_k_m", "timings": timings}

    def restart(self):
        self.stop()
        self.start()

    def stop(self):
        if self.child is not None:
            if self.child.poll() is None:
                self.child.terminate()
            try:
                self.child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.child.kill()
                self.child.wait()
            self.child = None
        release_job(self.job)
        self.job = None
        if self.log:
            self.log.close()
            self.log = None

    def close(self):
        self.stop()
        target = within_project(self.scratch)
        cache = within_project(self.config["cacheDir"])
        if target != cache and target.is_relative_to(cache) and target.exists():
            shutil.rmtree(target)
        self.previous_clip = None


class NativeVoice(NativeVision):
    """Argoveil, carte AMD : Qwen3-ASR par llama.cpp au lieu de torch."""
    def server_args(self):
        return ["-ngl", "99", "-fa", "on", "-c", "4096", "-np", "1", "--jinja", "--cache-ram", "0"]  # les anciens passages ne resservent jamais

    def transcribe(self, wav: bytes, limit: int) -> tuple[str, dict, bool]:
        """(texte brut « language X<asr_text>... », compte, coupé avant la fin)."""
        if self.child is None or self.child.poll() is not None:
            self.restart()
        try:
            response = self.request("/v1/chat/completions", {"messages": [{"role": "user", "content": [
                {"type": "input_audio", "input_audio": {"data": base64.b64encode(wav).decode("ascii"), "format": "wav"}}]}],
                "temperature": 0, "max_tokens": limit})
        except (TimeoutError, urllib.error.URLError) as error:
            self.restart()  # sinon le moteur finit la demande abandonnée avant la suivante
            raise TransientVisionError("Moteur de la voix sans réponse : " + str(error)) from error
        choice = response["choices"][0]
        text, language = choice["message"].get("content") or "", (choice["message"].get("reasoning_content") or "").strip()
        if "<asr_text>" not in text and language:  # llama.cpp range la langue à part depuis le 20/11/2026
            text = language.removesuffix("<asr_text>") + "<asr_text>" + text
        return text, response["usage"], choice.get("finish_reason") == "length"


def voice_lock(directory, folder):
    """Le moteur neuf et les deux fichiers de la voix."""
    projector = next(iter(sorted(Path(folder).glob("mmproj*.gguf"))), None)
    model = next((path for path in sorted(Path(folder).glob("*.gguf")) if path != projector), None)
    if not projector or not model:
        raise RuntimeError("Modèle de la voix incomplet. Réinstaller le moteur vidéo depuis Argoveil.")
    return {"engine": "b13590", "binary": str(within_project(directory) / "bin/llama-server.exe"), "model": str(model), "projector": str(projector)}


def test():
    """Carte NVIDIA : options inchangées ; carte AMD : ses propres options ; un ancien moteur AMD ne sert pas à une NVIDIA."""
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as d, patch.dict(globals(), within_project=Path):
        for nom in ("bin/llama-server.exe", "bin_images/llama-server.exe", "bin_images/ggml-vulkan.dll", "models/m.gguf", "models/mmproj.gguf"):
            (Path(d) / nom).parent.mkdir(exist_ok=True)
            (Path(d) / nom).touch()
        choisi = lambda: Path(native_lock({"nativeVisionDir": d, "visionGguf": "m.gguf"})["binary"])  # noqa: E731
        assert choisi().parent.name == "bin" and engine_args(choisi()) is SERVER_ARGS
        (Path(d) / "bin/ggml-vulkan.dll").touch()
        args = engine_args(choisi())
        assert choisi().parent.name == "bin_images" and args[args.index("-fa") + 1] == "off" and args[args.index("-ub") + 1] == "1024" and "--no-warmup" in args and "--no-warmup" not in SERVER_ARGS
        moteur = lambda: native_lock({"nativeVisionDir": d, "visionGguf": "m.gguf"})["engine"]  # noqa: E731
        assert moteur() == "b11960"  # AMD pas encore mise à jour
        with (Path(d) / "bin_images/ggml-vulkan.dll").open("wb") as f:
            f.truncate(B10950_OCTETS)
        assert moteur() == "b10950"
        assert SERVER_ARGS[3] == "on"
    # mémoire vive : réglages posés avant torch sur une carte AMD, rien sur une NVIDIA
    from runtime import LocalRuntime
    noms = "MIMALLOC_ARENA_RESERVE", "HF_DEACTIVATE_ASYNC_LOAD"
    with patch.dict(os.environ):
        for nom in noms:
            os.environ.pop(nom, None)
        LocalRuntime({}, {"asr": {}})
        assert not any(nom in os.environ for nom in noms)
        LocalRuntime({}, {"asr": {"gguf": True}})
        assert [os.environ.get(nom) for nom in noms] == ["0", "1"]
    print("native_vision.py : test ok")


if __name__ == "__main__":
    test()
