#!/bin/bash
# =============================================================================
# Local Testing Script
# =============================================================================
#
# Test tasks locally using Docker Compose with real AWS services.
#
# Usage:
#   ./scripts/test_local.sh build           # Build Docker image
#   ./scripts/test_local.sh extract FILE    # Run full pipeline on a PDF
#   ./scripts/test_local.sh upload FILE     # Upload a PDF to S3
#   ./scripts/test_local.sh textract URI    # Run Textract task only
#   ./scripts/test_local.sh process URI PAGES_JSON  # Run Process Document task only
#   ./scripts/test_local.sh shell           # Open shell in container
#   ./scripts/test_local.sh down            # Stop all containers

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# S3 bucket for local testing (uses real AWS)
BUCKET="nmd-bluetail-local-testing"

[ -f .env ] && export $(grep -v '^#' .env | xargs)

print_usage() {
    echo "Usage: $0 <command> [args]"
    echo ""
    echo "Commands:"
    echo "  build              Build Docker image"
    echo "  extract <file>     Run full pipeline: upload → textract → process"
    echo "  upload <file>      Upload a PDF file to S3"
    echo "  textract <s3_uri>  Run Textract task only"
    echo "  process <s3_uri> <pages_json>   Run Process Document task only"
    echo "  shell              Open an interactive shell in the container"
    echo "  down               Stop all containers"
    echo ""
    echo "Examples:"
    echo "  $0 build"
    echo "  $0 extract data/2023Camp4page.pdf"
    echo "  $0 upload data/2023Camp4page.pdf"
    echo ""
    echo "S3 Bucket: $BUCKET"
}

build() {
    echo -e "${GREEN}Building Docker image...${NC}"
    docker compose build
    echo -e "${GREEN}Build complete!${NC}"
}

upload_file() {
    local file_path=$1
    if [ -z "$file_path" ]; then
        echo -e "${RED}Error: Please specify a file to upload${NC}"
        print_usage
        exit 1
    fi

    if [ ! -f "$file_path" ]; then
        echo -e "${RED}Error: File not found: $file_path${NC}"
        exit 1
    fi

    local filename=$(basename "$file_path")
    local s3_uri="s3://$BUCKET/input/$filename"

    echo -e "${GREEN}Uploading $file_path to $s3_uri...${NC}"
    aws s3 cp "$file_path" "$s3_uri"

    echo -e "${GREEN}Upload complete!${NC}"
    echo "S3 URI: $s3_uri"
}

run_textract() {
    local s3_uri=$1
    if [ -z "$s3_uri" ]; then
        echo -e "${RED}Error: Please specify an S3 URI${NC}"
        print_usage
        exit 1
    fi

    local output_prefix="s3://$BUCKET/output/textract-$(date +%Y%m%d-%H%M%S)"

    echo -e "${GREEN}Running Textract task...${NC}"
    echo "Input: $s3_uri"
    echo "Output: $output_prefix"

    docker compose run --rm app python -m src.tasks.run_textract \
        "{\"pdf_s3_uri\": \"$s3_uri\", \"output_s3_prefix\": \"$output_prefix\"}"
}

run_process() {
    local s3_uri=$1
    local pages_json=$2
    if [ -z "$s3_uri" ] || [ -z "$pages_json" ]; then
        echo -e "${RED}Error: Please specify an S3 URI and pages JSON list${NC}"
        echo "Example: ./scripts/test_local.sh process s3://bucket/input/report.pdf \"[1,2,3]\""
        print_usage
        exit 1
    fi

    local output_prefix="s3://$BUCKET/output/results-$(date +%Y%m%d-%H%M%S)"
    local batch_id="local_batch"
    local output_uri="${output_prefix}/batches/${batch_id}.json"

    echo -e "${GREEN}Running Process Document task...${NC}"
    echo "Input: $s3_uri"
    echo "Output: $output_uri"
    echo "Pages: $pages_json"

    docker compose run --rm app python -m src.tasks.process_document \
        "{\"pdf_s3_uri\": \"$s3_uri\", \"output_s3_uri\": \"$output_uri\", \"page_numbers\": $pages_json, \"batch_id\": \"$batch_id\"}"
}

open_shell() {
    echo -e "${GREEN}Opening shell in container...${NC}"
    docker compose run --rm app /bin/bash
}

stop_all() {
    echo -e "${GREEN}Stopping all containers...${NC}"
    docker compose down
}

extract_full() {
    local file_path=$1
    if [ -z "$file_path" ]; then
        echo -e "${RED}Error: Please specify a PDF file${NC}"
        echo "Usage: $0 extract <file.pdf>"
        exit 1
    fi

    if [ ! -f "$file_path" ]; then
        echo -e "${RED}Error: File not found: $file_path${NC}"
        exit 1
    fi

    local filename=$(basename "$file_path")
    local timestamp=$(date +%Y%m%d-%H%M%S)
    local client_id="local"
    local job_id="$timestamp"
    local s3_uri="s3://$BUCKET/$client_id/$job_id/input/$filename"
    local output_prefix="s3://$BUCKET/$client_id/$job_id/output"
    local cached_results_prefix="s3://$BUCKET/$client_id/$job_id/cached-results"
    local textract_cache_uri="$cached_results_prefix/textract_results/raw.json"

    echo -e "${GREEN}=== Full Extraction Pipeline ===${NC}"
    echo "Input: $file_path"
    echo "Output: $output_prefix"
    echo ""

    # Step 1: Upload
    echo -e "${YELLOW}[1/3] Uploading to S3...${NC}"
    if ! aws s3 cp "$file_path" "$s3_uri"; then
        echo -e "${RED}Error: Upload failed${NC}"
        exit 1
    fi
    echo "  ✓ Uploaded to $s3_uri"
    echo ""

    # Step 2: Textract
    echo -e "${YELLOW}[2/3] Running Textract...${NC}"
    if ! docker compose run --rm app python -m src.tasks.run_textract \
        "{\"pdf_s3_uri\": \"$s3_uri\", \"output_s3_prefix\": \"$output_prefix\"}"; then
        echo -e "${RED}Error: Textract failed${NC}"
        exit 1
    fi
    echo ""

    # Step 3: Process (with textract cache - same as Step Functions)
    echo -e "${YELLOW}[3/3] Processing document...${NC}"

    # Build explicit page list from local PDF (used for parallel-mode input contract)
    pages_json=$(docker compose run --rm app python - <<PY
import json
from pypdf import PdfReader

with open("$file_path", "rb") as f:
    reader = PdfReader(f)
    pages = list(range(1, len(reader.pages) + 1))
print(json.dumps(pages))
PY
)

    if ! docker compose run --rm app python -m src.tasks.process_document \
        "{\"pdf_s3_uri\": \"$s3_uri\", \"output_s3_uri\": \"$output_prefix/batches/local_full.json\", \"page_numbers\": $pages_json, \"batch_id\": \"local_full\", \"textract_cache_s3_uri\": \"$textract_cache_uri\"}"; then
        echo -e "${RED}Error: Process failed${NC}"
        exit 1
    fi
    echo ""

    echo -e "${GREEN}=== Extraction Complete ===${NC}"
    echo "Results: $output_prefix/batches/local_full.json"
}

# Main command handler
case "${1:-}" in
    build)
        build
        ;;
    extract)
        extract_full "$2"
        ;;
    upload)
        upload_file "$2"
        ;;
    textract)
        run_textract "$2"
        ;;
    process)
        run_process "$2"
        ;;
    shell)
        open_shell
        ;;
    down)
        stop_all
        ;;
    *)
        print_usage
        exit 1
        ;;
esac
