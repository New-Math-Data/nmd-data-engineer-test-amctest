"""Textract utilities for batch processing and block indexing."""

from typing import Any


def index_blocks_by_page(blocks: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    """Index Textract blocks by page number.

    Groups blocks from a full document Textract response by their page number,
    enabling efficient page-by-page processing without repeated Textract calls.

    This utility is designed for batch Textract workflows where the entire document
    is processed once, and then individual pages are processed with LLM extraction
    using pre-fetched Textract blocks.

    Args:
        blocks: List of Textract blocks from full document response.
                Each block should have a "Page" field (1-indexed).

    Returns:
        Dictionary mapping page number (1-indexed) to list of blocks on that page.
        Only includes pages that have blocks.

    Example:
        >>> # Process entire document with Textract
        >>> textract_service = TextractService()
        >>> result = textract_service.process_local_pdf("full_report.pdf")
        >>> blocks = result.raw_response["Blocks"]
        >>>
        >>> # Index blocks by page
        >>> blocks_by_page = index_blocks_by_page(blocks)
        >>>
        >>> # Process page 4 with cached blocks
        >>> page_4_blocks = blocks_by_page[4]
        >>> processor = PageProcessor()
        >>> processor.set_textract_cache({4: page_4_blocks})
    """
    indexed: dict[int, list[dict[str, Any]]] = {}

    for block in blocks:
        page_num = block.get("Page")
        if page_num is None:
            # Skip blocks without page number (shouldn't happen with PDF input)
            continue

        if page_num not in indexed:
            indexed[page_num] = []

        indexed[page_num].append(block)

    return indexed
