"""Background worker for metadata preview and apply operations.

Key fix: metadata is now embedded directly into the output image files using:
  - EXIF tags (XPTitle, XPKeywords, ImageDescription, XPComment, XPSubject)
    via piexif — readable by Windows Explorer, macOS Preview, Adobe Bridge
  - IPTC APP13 / Photoshop IRB block injected into JPEG —
    readable by Lightroom, Photoshop, stock-site upload validators
  - PNG iTXt + XMP chunks for PNG files
"""
from __future__ import annotations

import csv
import json
import shutil
import struct
import io
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QThread, pyqtSignal

from gemini_client import GeminiClient, generate_metadata


# ---------------------------------------------------------------------------
# EXIF helpers (shared across formats)
# ---------------------------------------------------------------------------

def _build_exif_bytes(meta: dict[str, Any]) -> bytes:
    """
    Build a piexif EXIF blob from the metadata dict.
    Tags written:
      ImageIFD.ImageDescription  — description (ASCII)
      0x9C9B  XPTitle            — title (UTF-16LE)
      0x9C9C  XPComment          — description (UTF-16LE)
      0x9C9E  XPKeywords         — keywords joined with "; " (UTF-16LE)
      0x9C9F  XPSubject          — title (UTF-16LE)
    """
    import piexif

    def utf16le(text: str) -> bytes:
        return text.encode("utf-16-le") + b"\x00\x00"

    title   = meta.get("title", "")
    desc    = meta.get("description", "")
    kw_str  = "; ".join(meta.get("keywords", []))

    exif_dict: dict = {"0th": {}, "Exif": {}, "GPS": {}, "1st": {}}
    zeroth = exif_dict["0th"]
    zeroth[piexif.ImageIFD.ImageDescription] = desc.encode("ascii", errors="replace")
    zeroth[0x9C9B] = utf16le(title)    # XPTitle
    zeroth[0x9C9C] = utf16le(desc)     # XPComment
    zeroth[0x9C9E] = utf16le(kw_str)   # XPKeywords
    zeroth[0x9C9F] = utf16le(title)    # XPSubject

    return piexif.dump(exif_dict)


# ---------------------------------------------------------------------------
# IPTC / APP13 helpers (JPEG only)
# ---------------------------------------------------------------------------

def _build_iptc_app13(meta: dict[str, Any]) -> bytes:
    """
    Build an APP13 segment payload containing a Photoshop IRB block with
    IPTC-NAA dataset records.

    IPTC datasets:
      2:05  Object Name  (title, ≤64 chars)
      2:15  Category     (≤64 chars — non-standard length but widely accepted)
      2:25  Keywords     (one record per keyword, ≤64 chars each)
      2:120 Caption      (description, ≤2000 chars)
    """
    title       = meta.get("title", "")
    description = meta.get("description", "")
    keywords    = meta.get("keywords", [])
    category    = meta.get("category", "")

    def iptc_record(dataset_id: int, value: str) -> bytes:
        encoded = value.encode("utf-8")
        length  = len(encoded)
        if length > 32767:
            # Extended length marker
            return (
                struct.pack(">BBBI", 0x1C, 2, dataset_id, 0x80000004)
                + struct.pack(">I", length)
                + encoded
            )
        return struct.pack(">BBBH", 0x1C, 2, dataset_id, length) + encoded

    iptc_data = b""
    iptc_data += iptc_record(5,   title[:64])
    iptc_data += iptc_record(120, description[:2000])
    iptc_data += iptc_record(15,  category[:64])
    for kw in keywords:
        iptc_data += iptc_record(25, kw[:64])

    # Wrap in Photoshop Image Resource Block (IRB)
    irb = (
        b"8BIM"                           # resource type
        + struct.pack(">H", 0x0404)       # IPTC-NAA resource ID
        + b"\x00\x00"                     # Pascal string (empty, even-padded)
        + struct.pack(">I", len(iptc_data))
        + iptc_data
    )
    if len(irb) % 2:
        irb += b"\x00"

    return b"Photoshop 3.0\x00" + irb


# ---------------------------------------------------------------------------
# Per-format embedding
# ---------------------------------------------------------------------------

def _embed_jpeg(source: Path, dest: Path, meta: dict[str, Any]) -> None:
    """
    Embed EXIF (via piexif) and IPTC APP13 into a JPEG.
    Strategy:
      1. Copy source → dest.
      2. Insert/replace EXIF with piexif.insert  (handles APP1 correctly).
      3. Splice an APP13 block right after APP1   (keeps JPEG structure valid).
    """
    import piexif

    # Step 1 — copy
    if dest.resolve() != source.resolve():
        shutil.copy2(source, dest)

    # Step 2 — write EXIF
    exif_bytes = _build_exif_bytes(meta)
    try:
        piexif.insert(exif_bytes, str(dest))
    except Exception:
        pass   # non-fatal; IPTC still written below

    # Step 3 — inject APP13 right after the APP1 segment
    app13_payload = _build_iptc_app13(meta)
    app13_segment = b"\xff\xed" + struct.pack(">H", len(app13_payload) + 2) + app13_payload

    jpeg_bytes = dest.read_bytes()

    # Locate the end of the first segment (APP1 if EXIF was written, else SOI)
    # Walk JPEG markers to find a safe injection point
    out   = bytearray()
    i     = 0
    injected = False

    # Copy SOI
    if jpeg_bytes[:2] != b"\xff\xd8":
        raise ValueError("Not a valid JPEG")
    out += jpeg_bytes[:2]
    i    = 2

    while i < len(jpeg_bytes) - 1 and not injected:
        if jpeg_bytes[i] != 0xFF:
            break
        marker = jpeg_bytes[i + 1]
        if marker in (0x00, 0xFF):   # padding / stuffed byte
            i += 1
            continue

        if marker == 0xED:   # existing APP13 — skip it (we'll write a fresh one)
            seg_len = struct.unpack(">H", jpeg_bytes[i + 2:i + 4])[0]
            i += 2 + seg_len
            continue

        if marker in (0xE0, 0xE1):   # APP0 or APP1 — copy then inject after
            seg_len = struct.unpack(">H", jpeg_bytes[i + 2:i + 4])[0]
            out += jpeg_bytes[i:i + 2 + seg_len]
            i   += 2 + seg_len
            # Inject APP13 right after the first APPn block we see
            out += app13_segment
            injected = True
        else:
            break   # reached non-APP marker; inject here

    if not injected:
        # Fallback: insert right after SOI (index 2)
        out  = bytearray(jpeg_bytes[:2]) + bytearray(app13_segment)
        rest = jpeg_bytes[2:]
        out += rest
    else:
        # Append everything remaining
        out += jpeg_bytes[i:]

    dest.write_bytes(bytes(out))


def _embed_png(source: Path, dest: Path, meta: dict[str, Any]) -> None:
    """
    Embed metadata into a PNG using iTXt chunks (UTF-8 international text)
    plus an Adobe XMP packet embedded as XML:com.adobe.xmp iTXt.
    Existing tEXt / iTXt / zTXt chunks are replaced to avoid duplication.
    """
    import zlib

    title       = meta.get("title", "")
    description = meta.get("description", "")
    keywords    = meta.get("keywords", [])
    category    = meta.get("category", "")
    kw_str      = ", ".join(keywords)

    def itxt_chunk(keyword: str, text: str) -> bytes:
        """iTXt chunk: keyword + compression=off + lang='' + translated_kw='' + text."""
        kw_b   = keyword.encode("utf-8") + b"\x00"
        # compression flag=0, method=0, empty lang tag, empty translated kw
        body   = kw_b + b"\x00\x00\x00\x00" + text.encode("utf-8")
        crc    = zlib.crc32(b"iTXt" + body) & 0xFFFFFFFF
        return struct.pack(">I", len(body)) + b"iTXt" + body + struct.pack(">I", crc)

    xmp = (
        '<?xpacket begin="\xef\xbb\xbf" id="W5M0MpCehiHzreSzNTczkc9d"?>'
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about="" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/">'
        f'<dc:title><rdf:Alt><rdf:li xml:lang="x-default">{title}</rdf:li></rdf:Alt></dc:title>'
        f'<dc:description><rdf:Alt><rdf:li xml:lang="x-default">{description}</rdf:li>'
        f'</rdf:Alt></dc:description>'
        f'<photoshop:Category>{category}</photoshop:Category>'
        '<dc:subject><rdf:Bag>'
        + "".join(f"<rdf:li>{kw}</rdf:li>" for kw in keywords)
        + "</rdf:Bag></dc:subject>"
        "</rdf:Description></rdf:RDF></x:xmpmeta>"
        '<?xpacket end="w"?>'
    )

    PNG_SIG = b"\x89PNG\r\n\x1a\n"
    src_bytes = source.read_bytes()
    if src_bytes[:8] != PNG_SIG:
        if dest.resolve() != source.resolve():
            shutil.copy2(source, dest)
        return

    out = bytearray(PNG_SIG)
    i   = 8
    ihdr_done = False

    while i < len(src_bytes):
        length     = struct.unpack(">I", src_bytes[i:i+4])[0]
        chunk_type = src_bytes[i+4:i+8].decode("ascii", errors="replace")
        i_next     = i + 12 + length

        if chunk_type in ("tEXt", "iTXt", "zTXt"):
            i = i_next
            continue

        out += src_bytes[i:i_next]
        i = i_next

        if chunk_type == "IHDR" and not ihdr_done:
            ihdr_done = True
            out += itxt_chunk("Title",                title)
            out += itxt_chunk("Description",          description)
            out += itxt_chunk("Keywords",             kw_str)
            out += itxt_chunk("Category",             category)
            out += itxt_chunk("XML:com.adobe.xmp",   xmp)

    dest.write_bytes(bytes(out))


def _embed_tiff(source: Path, dest: Path, meta: dict[str, Any]) -> None:
    """
    Embed EXIF metadata into a TIFF via piexif.insert.
    TIFF EXIF embedding is less reliable than JPEG; we fall back to
    plain copy if it fails and still write the sidecar JSON.
    """
    import piexif

    if dest.resolve() != source.resolve():
        shutil.copy2(source, dest)

    exif_bytes = _build_exif_bytes(meta)
    try:
        piexif.insert(exif_bytes, str(dest))
    except Exception:
        pass   # sidecar JSON still provides the metadata


def embed_metadata_into_image(source: Path, dest: Path, meta: dict[str, Any]) -> None:
    """
    Dispatch to the correct format handler.
    Falls back to plain copy for unsupported formats (e.g. WebP).
    """
    ext = source.suffix.lower()
    if ext in (".jpg", ".jpeg"):
        _embed_jpeg(source, dest, meta)
    elif ext == ".png":
        _embed_png(source, dest, meta)
    elif ext in (".tiff", ".tif"):
        _embed_tiff(source, dest, meta)
    else:
        # WebP, etc. — copy file only; sidecar JSON still written
        if dest.resolve() != source.resolve():
            shutil.copy2(source, dest)


# ---------------------------------------------------------------------------
# Background worker
# ---------------------------------------------------------------------------

class MetadataWorker(QThread):
    progress = pyqtSignal(int, int, str)
    result   = pyqtSignal(str, dict)

    def __init__(
        self,
        image_paths: list[str],
        model: GeminiClient,
        batch_size: int = 50,
        *,
        apply_metadata: bool = False,
        preview_results: dict[str, dict] | None = None,
        output_folder: str = "",
    ):
        super().__init__()
        self.image_paths      = image_paths
        self.model            = model
        self.batch_size       = batch_size
        self.apply_metadata   = apply_metadata
        self.preview_results  = preview_results or {}
        self.output_folder    = output_folder.strip()
        self._cancelled       = False
        self.csv_path_written = ""
        self.csv_error        = ""

    def cancel(self) -> None:
        self._cancelled = True

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _resolve_output_folder(self, source: Path) -> Path:
        if self.output_folder:
            return Path(self.output_folder)
        return source.parent / "metadata_output"

    def _write_metadata_files(self, path: str, meta: dict[str, Any]) -> str:
        """
        Copy the image to the output folder with metadata embedded directly
        into the image file (EXIF/IPTC for JPEG/TIFF, iTXt/XMP for PNG).
        Also writes a .meta.json sidecar for reference.
        Returns the destination image path string.
        """
        source      = Path(path)
        dest_folder = self._resolve_output_folder(source)
        dest_folder.mkdir(parents=True, exist_ok=True)
        dest_image  = dest_folder / source.name

        embed_metadata_into_image(source, dest_image, meta)

        # Sidecar JSON for human reference / batch reconstruction
        sidecar = dest_image.with_suffix(dest_image.suffix + ".meta.json")
        sidecar.write_text(
            json.dumps(
                {
                    "title":        meta.get("title", ""),
                    "description":  meta.get("description", ""),
                    "keywords":     meta.get("keywords", []),
                    "category":     meta.get("category", ""),
                    "source_image": str(source),
                    "output_image": str(dest_image),
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        return str(dest_image)

    def _write_csv_manifest(self, rows: list[dict[str, Any]], output_folder: Path) -> str:
        output_folder.mkdir(parents=True, exist_ok=True)
        csv_path   = output_folder / "metadata_manifest.csv"
        fieldnames = [
            "source_image",
            "output_image",
            "title",
            "description",
            "category",
            "keywords",
            "error",
            "write_error",
        ]
        with csv_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for row in rows:
                writer.writerow({
                    "source_image": row.get("source_image", ""),
                    "output_image": row.get("output_image", ""),
                    "title":        row.get("title", ""),
                    "description":  row.get("description", ""),
                    "category":     row.get("category", ""),
                    "keywords":     ", ".join(row.get("keywords", [])),
                    "error":        row.get("error", ""),
                    "write_error":  row.get("write_error", ""),
                })
        return str(csv_path)

    # ------------------------------------------------------------------
    # Thread entry point
    # ------------------------------------------------------------------

    def run(self) -> None:
        rows:  list[dict[str, Any]] = []
        total: int = len(self.image_paths)

        for index, path in enumerate(self.image_paths, start=1):
            if self._cancelled:
                break

            filename = Path(path).name
            self.progress.emit(index, total, filename)

            meta = self.preview_results.get(path, {})
            if not meta or meta.get("error"):
                meta = generate_metadata(self.model, path, 50)

            if self.apply_metadata and not meta.get("error"):
                try:
                    output_path = self._write_metadata_files(path, meta)
                    meta["applied"]     = True
                    meta["output_path"] = output_path
                except Exception as exc:
                    meta["write_error"] = str(exc)
                    meta["applied"]     = False
            else:
                meta["applied"] = False

            rows.append({
                "source_image": path,
                "output_image": meta.get("output_path", ""),
                "title":        meta.get("title", ""),
                "description":  meta.get("description", ""),
                "category":     meta.get("category", ""),
                "keywords":     meta.get("keywords", []),
                "error":        meta.get("error", ""),
                "write_error":  meta.get("write_error", ""),
            })
            self.result.emit(path, meta)

        if self.apply_metadata and rows:
            first_path    = Path(self.image_paths[0]) if self.image_paths else Path(".")
            output_folder = (
                Path(self.output_folder)
                if self.output_folder
                else first_path.parent / "metadata_output"
            )
            try:
                self.csv_path_written = self._write_csv_manifest(rows, output_folder)
            except Exception as exc:
                self.csv_error = str(exc)

        # QThread emits finished() automatically when run() returns.
