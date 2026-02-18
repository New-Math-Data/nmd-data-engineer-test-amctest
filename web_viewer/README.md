# AD/SI Report Viewer

A web-based PDF viewer for visualizing airworthiness directive (AD) and service bulletin (SB) extraction results with field-level highlighting.

You spin up the web server using `docker-compose up` while in this derectory

Note: I have this running on port `localhost:5002` in the docker-compose.yml file. If you want another port like `5000` make that change.

Once the container is up navigate to `localhost:5002`

You should see something like this:

![HomePage](./demo/app_home.png)

Then we need to upload the pdf report, and two json files.

Three example files are provided inside the `web_viewer/demo/` folder.

Once those are uploaded you can click on the entries in the left tab and start to highlight what you matched on
in the pdf.

Note: This is just a prototype and isn't perfect. The `src/validator` module contains the code for matching and we
have provided a couple matching strategies to start.

![Matching](./demo/matching_entries.png)

## Quick Start

### Prerequisites

Note: the `demo/` folder in this module has the three files you need to see this in action

- Docker and Docker Compose installed
- Original PDF report
- Some extraction results and extraction location results in json

### Running the Viewer

1. **Start the application:**

   ```bash
   cd web-viewer
   docker-compose up --build
   ```

2. **Open in browser:**

   ```
   http://localhost:5002
   ```

3. **Upload files:**

   - Click "Choose File" for PDF Report (e.g., `2023 Camp ADSI Report.pdf`)
   - Click "Choose File" for Results JSON (e.g., `full_report_results.json`)
   - Lick "Choose File" for Locations JSON (e.g. `full_report_locations.json`)
   - Click "Load Files"

4. **View results:**
   - Browse extracted entries in the left sidebar
   - Click any entry to highlight its fields in the PDF
   - Hover over highlights to see field details

### Stopping the Application

```bash
docker-compose down
```

## Usage Tips

### Color Coding

Field highlights are color-coded for easy identification:

- 🔴 **Red**: AD/SB numbers
- 🔵 **Blue**: Descriptions
- 🟢 **Green**: Compliance status
- 🟣 **Purple**: Dates (compliance, effective)
- 🟠 **Orange**: Next due dates
- ⚫ **Gray**: Other fields

### Confidence Indicators

Each entry shows a confidence badge:

- 🟢 **High** (≥95%): High confidence, auto-import ready
- 🟡 **Medium** (80-94%): Good confidence, spot-check recommended
- 🔴 **Low** (<80%): Low confidence, requires verification

### Search & Filter

- **Search box**: Filter entries by AD/SB number
- **Status filter**: Filter by compliance status
  - All Statuses
  - Complied With
  - Not Complied With
  - N/A

### Keyboard Shortcuts

Currently not implemented, but planned:

- `←` / `→`: Previous/Next page
- `+` / `-`: Zoom in/out
- `Esc`: Clear highlights

## File Locations

### Input Files

Place your test results here for easy access:

```
../data/2023 Camp ADSI Report.pdf
../data/test_results/full_report_results.json
```

### Uploaded Files

Files are temporarily stored in:

```
web-viewer/static/uploads/
```

## Development

### Without Docker (Local Development)

If you prefer to run without Docker:

```bash
# Install dependencies
pip install -r requirements.txt

# Run Flask app
python app.py

# Open http://localhost:5000
```

### Project Structure

```
web-viewer/
├── app.py                    # Flask backend
├── Dockerfile                # Container config
├── docker-compose.yml        # Docker Compose config
├── requirements.txt          # Python dependencies
├── static/
│   ├── css/
│   │   └── styles.css       # UI styling
│   ├── js/
│   │   └── viewer.js        # PDF highlighting logic
│   └── uploads/             # Temporary file storage
└── templates/
    └── index.html           # Main HTML page
```

## Troubleshooting

### Port 5000 Already in Use

Change the port in `docker-compose.yml`:

```yaml
ports:
  - "5001:5000" # Change to different port
```

### Files Not Uploading

- Check file size (max 50MB)
- Ensure PDF and JSON files are valid
- Check Docker logs: `docker-compose logs`

### Highlights Not Showing

- Verify JSON contains `pdf_locations` for each entry
- Check browser console for JavaScript errors
- Ensure you're on the correct page for the selected entry

### PDF Not Rendering

- Verify PDF is not password-protected
- Check PDF is not corrupted
- Try a different browser (Chrome/Firefox recommended)

## Technical Details

### Technology Stack

- **Backend**: Flask 3.0 (Python web framework)
- **Frontend**: Vanilla JavaScript (no framework dependencies)
- **PDF Rendering**: PDF.js 3.11 (Mozilla's PDF renderer)
- **Containerization**: Docker + Docker Compose

### PDF.js Integration

The viewer uses PDF.js loaded from CDN:

- `pdf.min.js`: Core PDF rendering library
- `pdf.worker.min.js`: Web worker for async rendering

No local PDF.js files needed - automatically loaded from CDN.

### Coordinate Mapping

PDF locations from Textract use normalized coordinates (0.0-1.0):

```javascript
// Convert to pixel coordinates
const x = normalized_left * canvas_width;
const y = normalized_top * canvas_height;
const w = normalized_width * canvas_width;
const h = normalized_height * canvas_height;
```

## Integration with Main Project

This viewer is completely isolated in the `web-viewer/` directory and does not modify any existing code in the parent project.

To use with your extraction results:

1. Run extraction: `python scrap/test_full_report.py`
2. Results saved to: `data/test_results/full_report_results.json`
3. Open viewer: `cd web-viewer && docker-compose up`
4. Upload both the PDF and JSON
