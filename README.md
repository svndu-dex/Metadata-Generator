# Metadata Generator

A desktop application that uses Google Gemini Vision AI to automatically generate
SEO-optimized metadata for stock images (Adobe Stock, Shutterstock, Getty Images).

## Features

- **AI-powered metadata** — generates title, description, keywords, and category for each image
- **Bulk processing** — drag and drop images or entire folders
- **Embedded metadata** — writes EXIF/IPTC directly into JPEG/PNG/TIFF files (readable by Windows Explorer, Lightroom, Adobe Bridge, stock sites)
- **CSV export** — saves a metadata manifest for easy bulk uploading
- **Preview before applying** — review all generated metadata before writing to files

## Supported Formats

| Format | Metadata Written |
|--------|-----------------|
| JPEG   | EXIF (XPTitle, XPKeywords) + IPTC APP13 |
| PNG    | iTXt chunks + Adobe XMP |
| TIFF   | EXIF via piexif |
| WebP   | Sidecar JSON only |

## Requirements

- Python 3.10+
- A [Google Gemini API key](https://aistudio.google.com/app/apikey) (free)

## Installation

```bash
# Clone the repo
git clone https://github.com/yourname/Metadata-Generator.git
cd Metadata-Generator

# Install dependencies
pip install PyQt6 google-generativeai Pillow piexif
```

## Usage

```bash
python metadata_app.py
```

1. Paste your Gemini API key and click **Save API key**
2. Drag and drop images or click **Add files / Add folder**
3. Click **Preview metadata** to review AI-generated metadata
4. Click **Apply metadata** to embed it into the image files and export a CSV

## Output

When you apply metadata, a `metadata_output/` folder is created next to your
source images containing:
- Image copies with metadata embedded inside the file
- `.meta.json` sidecar files for each image
- `metadata_manifest.csv` with all titles, descriptions, and keywords

## Project Structure
metadata_app.py      # Main application window

metadata_tab.py      # UI tab for metadata generation

workers.py           # Background thread for AI processing + file writing

gemini_client.py     # Google Gemini Vision API client

config.py            # Config loader/saver

styles.py            # Qt stylesheet

## Notes

- Your Gemini API key is saved locally in `config.json` (not synced to GitHub)
- Keyword count defaults to 50 (Adobe Stock maximum)
- The app auto-applies metadata when images are added (can be unchecked)

## License

MIT
