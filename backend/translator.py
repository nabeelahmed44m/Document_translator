"""
Zero-cost, torch-free translation using CTranslate2 directly with
pre-converted Argos Translate model files (already on disk under
~/.local/share/argos-translate/packages/).
Falls back to downloading via argostranslate.package if not found.
"""
import re
from pathlib import Path

import ctranslate2
import sentencepiece as spm

ARGOS_BASE = Path.home() / ".local/share/argos-translate/packages"

PACKAGE_DIRS = {
    ("de", "en"): ARGOS_BASE / "translate-de_en-1_3",
    ("en", "de"): ARGOS_BASE / "translate-en_de-1_3",
}


def _ensure_package(src: str, tgt: str) -> Path:
    pkg_dir = PACKAGE_DIRS.get((src, tgt))
    if pkg_dir and pkg_dir.exists():
        return pkg_dir
    # Download via argostranslate.package (torch not needed for this)
    import argostranslate.package
    argostranslate.package.update_package_index()
    available = argostranslate.package.get_available_packages()
    pkg = next((p for p in available if p.from_code == src and p.to_code == tgt), None)
    if pkg is None:
        raise ValueError(f"No translation package found for {src}→{tgt}")
    argostranslate.package.install_from_path(pkg.download())
    # Refresh the package dir mapping after install
    installed = argostranslate.package.get_installed_packages()
    for p in installed:
        if p.from_code == src and p.to_code == tgt:
            return Path(p.package_path)
    raise RuntimeError(f"Package installed but path not found for {src}→{tgt}")


class Translator:
    def __init__(self):
        self._translators: dict = {}
        self._sp_src: dict = {}
        self._sp_tgt: dict = {}

    def _get(self, src: str, tgt: str):
        key = f"{src}-{tgt}"
        if key not in self._translators:
            pkg_dir = _ensure_package(src, tgt)
            model_dir = pkg_dir / "model"
            sp_path = pkg_dir / "sentencepiece.model"

            self._translators[key] = ctranslate2.Translator(
                str(model_dir), device="cpu"
            )
            sp = spm.SentencePieceProcessor()
            sp.Load(str(sp_path))
            self._sp_src[key] = sp
            self._sp_tgt[key] = sp  # argostranslate uses shared sp model

        return self._translators[key], self._sp_src[key], self._sp_tgt[key]

    def translate(self, text: str, src: str = "de", tgt: str = "en") -> str:
        text = text.strip()
        if not text or len(text) < 2:
            return text
        translator, sp_src, sp_tgt = self._get(src, tgt)
        chunks = self._chunk_text(text)
        parts = []
        for chunk in chunks:
            tokens = sp_src.EncodeAsPieces(chunk)
            results = translator.translate_batch(
                [tokens], beam_size=4, max_decoding_length=512
            )
            out_tokens = results[0].hypotheses[0]
            decoded = sp_tgt.DecodePieces(out_tokens)
            parts.append(decoded)
        return " ".join(parts)

    def _chunk_text(self, text: str, max_chars: int = 500) -> list:
        if len(text) <= max_chars:
            return [text]
        sentences = re.split(r"(?<=[.!?])\s+", text)
        chunks, current, current_len = [], [], 0
        for sent in sentences:
            if current_len + len(sent) > max_chars and current:
                chunks.append(" ".join(current))
                current, current_len = [sent], len(sent)
            else:
                current.append(sent)
                current_len += len(sent) + 1
        if current:
            chunks.append(" ".join(current))
        return chunks
