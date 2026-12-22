"""Restartable per-page text/OCR and rendering. Cache contains no API credentials."""
from __future__ import annotations

import hashlib
import importlib.metadata
import os
import shutil
import tempfile
from pathlib import Path

try:
    from .case_memory import checkpoint, identity
    from .court_systems import strip_court_stamps
except ImportError:
    from case_memory import checkpoint, identity
    from court_systems import strip_court_stamps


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
    texts, warnings, ocr_pages = [], [], []
    for number, page in enumerate(reader.pages, 1):
        key = identity(source_digest, number, dependencies)
        try:
            text = checkpoint(cache, "native", key, lambda page=page: page.extract_text() or "")
        except Exception as exc:
            text = ""
            warnings.append(f"PDF p. {number}: extração falhou ({type(exc).__name__}); nova tentativa necessária.")
        if use_ocr and len(strip_court_stamps(text).strip()) < 30:
            def recognise() -> str:
                from pdf2image import convert_from_path
                import pytesseract
                images = convert_from_path(str(path), dpi=dpi, first_page=number, last_page=number)
                result = pytesseract.image_to_string(images[0], lang=language) if images else ""
                if not result.strip():
                    raise ValueError("OCR vazio")
                return result
            try:
                ocr_text = checkpoint(cache, "ocr", identity(key, language, dpi), recognise)
                text = text + "\n\n[Camada OCR complementar]\n" + ocr_text if text.strip() and text.strip() != ocr_text.strip() else ocr_text
                ocr_pages.append(number)
            except Exception as exc:
                warnings.append(f"PDF p. {number}: OCR pendente ({type(exc).__name__}).")
        texts.append(text)
    return texts, warnings, ocr_pages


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
    records, warnings = {}, []
    for number in range(1, count + 1):
        cached = cache / f"{identity(source_digest, number, dpi, dependencies)}.png"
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
            records[number] = {"created": True, "validated": True, "path": str(target),
                               "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                               "relative_path": f"rendered_pages/{target.name}", "provider": "pdf2image/Poppler", "dpi": dpi}
        except Exception as exc:
            warnings.append(f"PDF p. {number}: renderização pendente ({type(exc).__name__}).")
    return records, warnings
