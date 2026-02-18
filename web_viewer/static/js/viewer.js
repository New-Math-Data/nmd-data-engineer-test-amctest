/**
 * AD/SI Report Viewer - PDF Highlighting Application
 */

// Global state
let state = {
    pdf: null,
    pdfUrl: null,
    currentPage: 1,
    totalPages: 0,
    scale: 1.5,
    extractionData: null,
    locationsData: null,  // Separate locations data (optional)
    allEntries: [],
    selectedEntry: null,
    canvas: null,
    ctx: null,
    overlayCanvas: null,
    overlayCtx: null,
};

// Field type colors for highlights
const FIELD_COLORS = {
    'ad_number': { stroke: '#FF0000', fill: 'rgba(255, 0, 0, 0.15)' },
    'sb_number': { stroke: '#FF0000', fill: 'rgba(255, 0, 0, 0.15)' },
    'description': { stroke: '#0066CC', fill: 'rgba(0, 102, 204, 0.15)' },
    'compliance_status': { stroke: '#00AA00', fill: 'rgba(0, 170, 0, 0.15)' },
    'compliance_date': { stroke: '#9933FF', fill: 'rgba(153, 51, 255, 0.15)' },
    'effective_date': { stroke: '#9933FF', fill: 'rgba(153, 51, 255, 0.15)' },
    'next_due_date': { stroke: '#FF6600', fill: 'rgba(255, 102, 0, 0.15)' },
    'default': { stroke: '#666666', fill: 'rgba(102, 102, 102, 0.15)' }
};

/**
 * Initialize the application
 */
function init() {
    state.canvas = document.getElementById('pdfCanvas');
    state.ctx = state.canvas.getContext('2d');
    state.overlayCanvas = document.getElementById('overlayCanvas');
    state.overlayCtx = state.overlayCanvas.getContext('2d');

    // Set up event listeners
    document.getElementById('uploadForm').addEventListener('submit', handleUpload);
    document.getElementById('prevPage').addEventListener('click', () => changePage(-1));
    document.getElementById('nextPage').addEventListener('click', () => changePage(1));
    document.getElementById('zoomIn').addEventListener('click', () => changeZoom(0.1));
    document.getElementById('zoomOut').addEventListener('click', () => changeZoom(-0.1));
    document.getElementById('clearHighlights').addEventListener('click', clearHighlights);
    document.getElementById('searchInput').addEventListener('input', filterEntries);
    document.getElementById('statusFilter').addEventListener('change', filterEntries);

    // Overlay canvas mouse events for tooltips
    state.overlayCanvas.addEventListener('mousemove', handleMouseMove);
}

/**
 * Handle file upload
 */
async function handleUpload(e) {
    e.preventDefault();

    const formData = new FormData(e.target);
    const statusDiv = document.getElementById('uploadStatus');

    statusDiv.innerHTML = '<p class="loading">⏳ Uploading files...</p>';

    try {
        const response = await fetch('/upload', {
            method: 'POST',
            body: formData
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || 'Upload failed');
        }

        statusDiv.innerHTML = '<p class="success">✅ Files loaded successfully!</p>';

        // Load the data (with optional locations)
        await loadPdfAndData(result.pdf_url, result.data, result.locations);

    } catch (error) {
        statusDiv.innerHTML = `<p class="error">❌ Error: ${error.message}</p>`;
        console.error('Upload error:', error);
    }
}

/**
 * Load PDF and extraction data
 */
async function loadPdfAndData(pdfUrl, data, locations = null) {
    state.pdfUrl = pdfUrl;
    state.extractionData = data;
    state.locationsData = locations;  // Optional separate locations

    // Debug logging for locations data
    console.log('=== Loading PDF and Data ===');
    console.log('Locations data received:', !!locations);
    if (locations) {
        const locationKeys = Object.keys(locations);
        console.log('Number of entries in locations:', locationKeys.length);
        console.log('Sample location entry IDs:', locationKeys.slice(0, 5));
    }

    // Parse all entries from all pages
    state.allEntries = [];
    if (data.pages && Array.isArray(data.pages)) {
        data.pages.forEach((pageData, idx) => {
            if (pageData.success && pageData.result) {
                const result = pageData.result;

                // Add ADs
                if (result.ads) {
                    result.ads.forEach(ad => {
                        state.allEntries.push({
                            type: 'AD',
                            id: ad.ad_number,
                            data: ad,
                            page: result.page_num,
                            section: result.section
                        });
                    });
                }

                // Add SBs
                if (result.sbs) {
                    result.sbs.forEach(sb => {
                        state.allEntries.push({
                            type: 'SB',
                            id: sb.sb_number,
                            data: sb,
                            page: result.page_num,
                            section: result.section
                        });
                    });
                }
            }
        });
    }

    // Load PDF
    await loadPdf(pdfUrl);

    // Display entries
    displayEntries(state.allEntries);

    // Show viewer UI
    document.querySelector('.filter-section').style.display = 'block';
    document.querySelector('.entries-section').style.display = 'block';
    document.getElementById('welcomeScreen').style.display = 'none';
    document.getElementById('pdfViewer').style.display = 'block';
}

/**
 * Load PDF with PDF.js
 */
async function loadPdf(url) {
    console.log('Loading PDF from:', url);

    try {
        const loadingTask = pdfjsLib.getDocument(url);
        state.pdf = await loadingTask.promise;
        state.totalPages = state.pdf.numPages;
        state.currentPage = 1;

        console.log('PDF loaded successfully:', state.totalPages, 'pages');
        document.getElementById('totalPages').textContent = state.totalPages;

        await renderPage(state.currentPage);
    } catch (error) {
        console.error('Failed to load PDF:', error);
        alert('Failed to load PDF: ' + error.message);
    }
}

/**
 * Render a specific page
 */
async function renderPage(pageNum) {
    const page = await state.pdf.getPage(pageNum);
    const viewport = page.getViewport({ scale: state.scale });

    // Set canvas dimensions
    state.canvas.width = viewport.width;
    state.canvas.height = viewport.height;
    state.overlayCanvas.width = viewport.width;
    state.overlayCanvas.height = viewport.height;

    // Clear both canvases first
    state.ctx.clearRect(0, 0, state.canvas.width, state.canvas.height);
    state.overlayCtx.clearRect(0, 0, state.overlayCanvas.width, state.overlayCanvas.height);

    // Render PDF page
    const renderContext = {
        canvasContext: state.ctx,
        viewport: viewport
    };

    await page.render(renderContext).promise;

    console.log('PDF page rendered:', pageNum, 'dimensions:', viewport.width, 'x', viewport.height);

    // Update page info
    document.getElementById('currentPage').textContent = pageNum;
    state.currentPage = pageNum;

    // Re-render highlights if an entry is selected
    if (state.selectedEntry) {
        renderHighlights(state.selectedEntry);
    }
}

/**
 * Display entries in the sidebar
 */
function displayEntries(entries) {
    const listDiv = document.getElementById('entriesList');
    document.getElementById('entryCount').textContent = `(${entries.length})`;

    if (entries.length === 0) {
        listDiv.innerHTML = '<p class="no-results">No entries found</p>';
        return;
    }

    listDiv.innerHTML = entries.map(entry => {
        const metadata = entry.data.extraction_metadata || {};
        const verified = metadata.verified;
        const confidence = (metadata.textract_match_confidence || 0) * 100;

        // Confidence badge
        let badge = '';
        if (confidence >= 95) {
            badge = '<span class="badge badge-high">High</span>';
        } else if (confidence >= 80) {
            badge = '<span class="badge badge-medium">Medium</span>';
        } else {
            badge = '<span class="badge badge-low">Low</span>';
        }

        const status = entry.data.compliance_status || 'Unknown';

        // Get field count from either new format (count field) or old format (locations object)
        let fieldCount = entry.data.pdf_location_count;
        if (fieldCount === undefined) {
            // Fallback to old format: check embedded locations or separate locations file
            if (state.locationsData && state.locationsData[entry.id]) {
                fieldCount = Object.keys(state.locationsData[entry.id]).length;
            } else {
                fieldCount = Object.keys(entry.data.pdf_locations || {}).length;
            }
        }

        return `
            <div class="entry-card" data-entry-id="${entry.id}" onclick="selectEntry('${entry.id}')">
                <div class="entry-header">
                    <span class="entry-type">${entry.type}</span>
                    <span class="entry-id">${entry.id}</span>
                    ${badge}
                </div>
                <div class="entry-details">
                    <p class="entry-description">${(entry.data.description || '').substring(0, 100)}...</p>
                    <div class="entry-meta">
                        <span>📄 Page ${entry.page}</span>
                        <span>✓ Status: ${status}</span>
                        <span>📍 ${fieldCount} fields</span>
                    </div>
                </div>
            </div>
        `;
    }).join('');
}

/**
 * Select an entry and highlight its fields
 */
function selectEntry(entryId) {
    const entry = state.allEntries.find(e => e.id === entryId);
    if (!entry) return;

    state.selectedEntry = entry;

    // Highlight selected card
    document.querySelectorAll('.entry-card').forEach(card => {
        card.classList.remove('selected');
    });
    document.querySelector(`[data-entry-id="${entryId}"]`).classList.add('selected');

    // Navigate to the entry's page
    if (entry.page !== state.currentPage) {
        renderPage(entry.page);
    } else {
        renderHighlights(entry);
    }
}

/**
 * Render highlights for an entry
 */
function renderHighlights(entry) {
    clearHighlights();

    console.log('=== Rendering Highlights ===');
    console.log('Entry ID:', entry.id);
    console.log('Entry type:', entry.type);
    console.log('Current page:', state.currentPage);
    console.log('Locations data available:', !!state.locationsData);

    // Get PDF locations - check both new format (separate file) and old format (embedded)
    let pdfLocations = {};

    if (state.locationsData && state.locationsData[entry.id]) {
        // New format: separate locations file
        pdfLocations = state.locationsData[entry.id];
        console.log('Using separate locations file');
    } else if (entry.data.pdf_locations) {
        // Old format: embedded in entry data (backwards compatible)
        pdfLocations = entry.data.pdf_locations;
        console.log('Using embedded locations');
    } else {
        console.warn('No PDF locations found for entry:', entry.id);
        if (state.locationsData) {
            console.log('Available location keys:', Object.keys(state.locationsData).slice(0, 10));
        }
    }

    console.log('Total PDF locations for this entry:', Object.keys(pdfLocations).length);

    const canvasWidth = state.overlayCanvas.width;
    const canvasHeight = state.overlayCanvas.height;

    let drawnCount = 0;
    // Only show locations for the current page
    Object.entries(pdfLocations).forEach(([fieldName, location]) => {
        if (location.page !== state.currentPage) {
            console.log(`Skipping ${fieldName} - on page ${location.page}, not current page ${state.currentPage}`);
            return;
        }

        const bbox = location.bounding_box;

        // Convert normalized coords to pixel coords
        const x = bbox.left * canvasWidth;
        const y = bbox.top * canvasHeight;
        const w = bbox.width * canvasWidth;
        const h = bbox.height * canvasHeight;

        console.log(`Drawing ${fieldName} at (${x.toFixed(1)}, ${y.toFixed(1)}) size ${w.toFixed(1)}x${h.toFixed(1)}`);
        drawnCount++;

        // Get color for this field type
        const colors = FIELD_COLORS[fieldName] || FIELD_COLORS.default;

        // Draw filled rectangle
        state.overlayCtx.fillStyle = colors.fill;
        state.overlayCtx.fillRect(x, y, w, h);

        // Draw border
        state.overlayCtx.strokeStyle = colors.stroke;
        state.overlayCtx.lineWidth = 2;
        state.overlayCtx.strokeRect(x, y, w, h);

        // Draw field label
        state.overlayCtx.fillStyle = colors.stroke;
        state.overlayCtx.font = '10px Arial';
        state.overlayCtx.fillText(fieldName, x, y - 3);

        // Store location for tooltip (attach to canvas for later retrieval)
        if (!state.overlayCanvas.highlights) {
            state.overlayCanvas.highlights = [];
        }
        state.overlayCanvas.highlights.push({
            fieldName,
            location,
            x, y, w, h
        });
    });

    console.log(`Highlights drawn: ${drawnCount} fields on page ${state.currentPage}`);
    if (drawnCount === 0 && Object.keys(pdfLocations).length > 0) {
        console.warn('No highlights drawn - all locations are on different pages');
    }
}

/**
 * Clear all highlights
 */
function clearHighlights() {
    state.overlayCtx.clearRect(0, 0, state.overlayCanvas.width, state.overlayCanvas.height);
    state.overlayCanvas.highlights = [];
    state.selectedEntry = null;

    // Remove selection from cards
    document.querySelectorAll('.entry-card').forEach(card => {
        card.classList.remove('selected');
    });
}

/**
 * Handle mouse move for tooltips
 */
function handleMouseMove(e) {
    const tooltip = document.getElementById('tooltip');
    const rect = state.overlayCanvas.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;

    const highlights = state.overlayCanvas.highlights || [];

    // Find if mouse is over any highlight
    const hovered = highlights.find(h =>
        x >= h.x && x <= h.x + h.w && y >= h.y && y <= h.y + h.h
    );

    if (hovered) {
        tooltip.style.display = 'block';
        tooltip.style.left = `${e.clientX + 15}px`;
        tooltip.style.top = `${e.clientY + 15}px`;
        tooltip.innerHTML = `
            <strong>${hovered.fieldName}</strong><br>
            ${hovered.location.matched_text}
        `;
    } else {
        tooltip.style.display = 'none';
    }
}

/**
 * Change page
 */
function changePage(delta) {
    const newPage = state.currentPage + delta;
    if (newPage >= 1 && newPage <= state.totalPages) {
        renderPage(newPage);
    }
}

/**
 * Change zoom
 */
function changeZoom(delta) {
    state.scale = Math.max(0.5, Math.min(3.0, state.scale + delta));
    document.getElementById('zoomLevel').textContent = `${Math.round(state.scale * 100)}%`;
    renderPage(state.currentPage);
}

/**
 * Filter entries based on search and status
 */
function filterEntries() {
    const searchTerm = document.getElementById('searchInput').value.toLowerCase();
    const statusFilter = document.getElementById('statusFilter').value;

    const filtered = state.allEntries.filter(entry => {
        const matchesSearch = entry.id.toLowerCase().includes(searchTerm);
        const matchesStatus = !statusFilter || entry.data.compliance_status === statusFilter;
        return matchesSearch && matchesStatus;
    });

    displayEntries(filtered);
}

// Initialize on page load
window.addEventListener('DOMContentLoaded', init);
