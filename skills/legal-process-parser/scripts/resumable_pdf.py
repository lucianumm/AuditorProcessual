"""Restartable per-page text/OCR and rendering. Cache contains no API credentials.

Pages are rendered and recognised in parallel (external Poppler/Tesseract processes); results
are always assembled in page order, so the output does not depend on the number of workers.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator

try:
    from .case_memory import checkpoint, identity
    from .court_systems import strip_court_stamps
except ImportError:
    from case_memory import checkpoint, identity
    from court_systems import strip_court_stamps


WORKERS_ENV = "AUDITOR_PROCESSUAL_WORKERS"
MAX_DEFAULT_WORKERS = 8


def worker_count() -> int:
    """Pages processed at the same time: AUDITOR_PROCESSUAL_WORKERS, or the cores of this machine (up to 8)."""
    try:
        chosen = int(os.environ.get(WORKERS_ENV, ""))
        if chosen >= 1:
            return chosen
    except ValueError:
        pass
    return max(1, min(MAX_DEFAULT_WORKERS, os.cpu_count() or 1))


@contextmanager
def _one_thread_per_tesseract(active: bool) -> Iterator[None]:
    """Several Tesseract processes, each with its own internal threads, would compete for the same cores."""
    if not active or "OMP_THREAD_LIMIT" in os.environ:
        yield
        return
    os.environ["OMP_THREAD_LIMIT"] = "1"
    try:
        yield
    finally:
        os.environ.pop("OMP_THREAD_LIMIT", None)


def parallel_map(operation: Callable[[Any], Any], items: Iterable[Any]) -> list[Any]:
    """`map` with workers: results in the order of the items; an interruption cancels what has not started."""
    items = list(items)
    workers = min(worker_count(), len(items))
    if workers <= 1:
        return [operation(item) for item in items]
    with _one_thread_per_tesseract(True):
        pool = ThreadPoolExecutor(max_workers=workers)
        try:
            return list(pool.map(operation, items))
        finally:
            pool.shutdown(wait=True, cancel_futures=True)


def extraction_fingerprint() -> str:
    """Cache generation: changes only with this module, which produces every cached value.

    Library and tool versions are part of each key. Catalogs, rules and the other scripts do
    not change what is extracted from a page, so editing them must not repeat OCR and rendering.
    """
    return identity("extraction-cache-1", hashlib.sha256(Path(__file__).read_bytes()).hexdigest())


def _tool_output(*command: str) -> str | None:
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return (result.stdout + result.stderr).strip()


def _poppler_version() -> str | None:
    return ((_tool_output("pdftoppm", "-v") or "").splitlines() or [None])[0]


def _tesseract_state(language: str) -> list:
    """Version and trained data: installing or replacing a language must repeat the OCR."""
    listing = _tool_output("tesseract", "--list-langs") or ""
    installed = listing.splitlines()
    folder = installed[0].split('"')[1] if installed and installed[0].count('"') >= 2 else ""
    data = []
    for name in language.split("+"):
        trained = Path(folder) / f"{name}.traineddata" if folder else None
        data.append([name, name in installed, trained.stat().st_size if trained and trained.is_file() else None])
    return [((_tool_output("tesseract", "--version") or "").splitlines() or [None])[0], data]


def ocr_images(paths: Iterable[Path], cache: Path | None, language: str) -> dict[Path, str]:
    """OCR of image files; identical images are recognised once and successful results are cached.

    A failure yields an empty text and is never cached, so the next run tries again.
    """
    by_content: dict[str, list[Path]] = {}
    for path in dict.fromkeys(paths):
        by_content.setdefault(_source_digest(path), []).append(path)
    if not by_content:
        return {}
    state = identity(dependency_versions(), _tesseract_state(language), language)

    def recognise(item: tuple[str, list[Path]]) -> str:
        digest, same = item

        def run() -> str:
            from PIL import Image
            import pytesseract
            with Image.open(same[0]) as image:
                return (pytesseract.image_to_string(image, lang=language) or "").strip()
        try:
            return run() if cache is None else checkpoint(cache, "image_ocr", identity(digest, state), run)
        except Exception:
            return ""
    return {path: text for (_, same), text in zip(by_content.items(), parallel_map(recognise, by_content.items()))
            for path in same}


def dependency_versions() -> dict:
    result = {}
    for name in ("pypdf", "PyPDF2", "pdf2image", "pytesseract", "Pillow"):
        try:
            result[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            result[name] = None
    return result


def _source_digest(path: Path) -> str:
    """Bind checkpoints to PDF bytes even when callers reuse a cache directory."""
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _valid_image(path: Path, image_type: type) -> bool:
    try:
        with image_type.open(path) as image:
            image.verify()
        return True
    except (OSError, ValueError, SyntaxError):
        return False


def _save_image_atomically(image: object, path: Path, image_type: type) -> None:
    fd, name = tempfile.mkstemp(prefix=".render-", suffix=".png", dir=path.parent)
    os.close(fd)
    temporary = Path(name)
    try:
        image.save(temporary, format="PNG")
        if not _valid_image(temporary, image_type):
            raise ValueError("A imagem renderizada não é um PNG válido")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _copy_atomically(source: Path, target: Path) -> None:
    fd, name = tempfile.mkstemp(prefix=".page-", suffix=".png", dir=target.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "wb") as output_file, source.open("rb") as input_file:
            shutil.copyfileobj(input_file, output_file)
            output_file.flush()
            os.fsync(output_file.fileno())
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


PROTECTED_PDF = "PROTECTED_PDF"


def open_pdf_reader(reader_cls, path: Path):
    """Open a PDF; owner-only protection opens with the empty password, a real password is a recorded refusal."""
    reader = reader_cls(str(path))
    if getattr(reader, "is_encrypted", False):
        try:
            opened = reader.decrypt("")
        except Exception:  # unsupported cipher or damaged security handler
            opened = 0
        if not opened:
            raise ValueError(f"{PROTECTED_PDF}: PDF protegido por senha; preservado no original, sem leitura. "
                             "Pedir cópia acessível ou a senha ao usuário.")
    return reader


def extract(path: Path, cache: Path, use_ocr: bool, language: str, dpi: int) -> tuple:
    try:
        from pypdf import PdfReader
    except ImportError:
        try:
            from PyPDF2 import PdfReader
        except ImportError:
            return [], ["PDF sem extrator disponível; instale pypdf."], []
    source_digest = _source_digest(path)
    dependencies = dependency_versions()
    reader = open_pdf_reader(PdfReader, path)
    texts, ocr_pages, pending = [], [], []
    notes: dict[int, list[str]] = {}
    for number, page in enumerate(reader.pages, 1):
        key = identity(source_digest, number, dependencies)
        try:
            text = checkpoint(cache, "native", key, lambda page=page: page.extract_text() or "")
        except Exception as exc:
            text = ""
            notes.setdefault(number, []).append(f"PDF p. {number}: extração falhou ({type(exc).__name__}); nova tentativa necessária.")
        texts.append(text)
        if use_ocr and len(strip_court_stamps(text).strip()) < 30:
            pending.append((number, key))
    tools = identity(_poppler_version(), _tesseract_state(language)) if pending else ""

    def recognise(item: tuple[int, str]) -> tuple[str | None, str | None]:
        number, key = item

        def run() -> str:
            from pdf2image import convert_from_path
            import pytesseract
            images = convert_from_path(str(path), dpi=dpi, first_page=number, last_page=number)
            result = pytesseract.image_to_string(images[0], lang=language) if images else ""
            if not result.strip():
                raise ValueError("OCR vazio")
            return result
        try:
            return checkpoint(cache, "ocr", identity(key, language, dpi, tools), run), None
        except Exception as exc:
            return None, f"PDF p. {number}: OCR pendente ({type(exc).__name__})."
    for (number, _), (ocr_text, failure) in zip(pending, parallel_map(recognise, pending)):
        if ocr_text is None:
            notes.setdefault(number, []).append(str(failure))
            continue
        text = texts[number - 1]
        texts[number - 1] = text + "\n\n[Camada OCR complementar]\n" + ocr_text if text.strip() and text.strip() != ocr_text.strip() else ocr_text
        ocr_pages.append(number)
    return texts, [note for number in sorted(notes) for note in notes[number]], ocr_pages


def render(path: Path, output: Path, cache: Path, dpi: int) -> tuple:
    try:
        from pdf2image import convert_from_path, pdfinfo_from_path
        from PIL import Image
    except ImportError:
        return {}, ["Renderização pendente: pdf2image/Pillow indisponíveis."]
    try:
        count = int(pdfinfo_from_path(str(path))["Pages"])
    except Exception as exc:
        return {}, [f"Renderização pendente: {type(exc).__name__}."]
    output.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    source_digest = _source_digest(path)
    dependencies = dependency_versions()
    tools = _poppler_version()

    def render_page(number: int) -> dict | str:
        cached = cache / f"{identity(source_digest, number, dpi, dependencies, tools)}.png"
        target = output / f"page-{number:06d}.png"
        try:
            if not cached.exists() or not _valid_image(cached, Image):
                images = convert_from_path(str(path), dpi=dpi, first_page=number, last_page=number, fmt="png")
                if not images:
                    raise ValueError("Sem página renderizada")
                _save_image_atomically(images[0], cached, Image)
            _copy_atomically(cached, target)
            if not _valid_image(target, Image):
                raise ValueError("Cópia da página renderizada não é válida")
            return {"created": True, "validated": True, "path": str(target),
                    "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                    "relative_path": f"rendered_pages/{target.name}", "provider": "pdf2image/Poppler", "dpi": dpi}
        except Exception as exc:
            return f"PDF p. {number}: renderização pendente ({type(exc).__name__})."
    records, warnings = {}, []
    for number, result in enumerate(parallel_map(render_page, range(1, count + 1)), 1):
        if isinstance(result, dict):
            records[number] = result
        else:
            warnings.append(result)
    return records, warnings
