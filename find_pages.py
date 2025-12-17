#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.8"
# dependencies = [
#     "aiohttp",
#     "beautifulsoup4",
#     "lxml",
# ]
# ///

from typing import Set
import argparse
import asyncio
import logging
import sys
import aiohttp
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse, urldefrag

# Set up logger
logger = logging.getLogger(__name__)

# Set to store pages that have been crawled
pages_crawled: Set[str] = set()

async def fetch_page(session: aiohttp.ClientSession, url: str) -> tuple[str, str]:
    """Fetch a page and return (url, html_content)."""
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as response:
            response.raise_for_status()
            html = await response.text()
            logger.debug(f"Fetched: {url}")
            return url, html
    except Exception as e:
        logger.debug(f"Error fetching {url}: {e}")
        return url, ""

def extract_internal_links(html: str, base_url: str) -> Set[str]:
    """Extract internal links from HTML."""
    if not html:
        return set()

    # Use lxml parser for speed
    soup = BeautifulSoup(html, 'lxml')
    parsed_base = urlparse(base_url)
    base_netloc = parsed_base.netloc
    links = set()

    for link in soup.find_all('a', href=True):
        href = link['href']

        # Skip special protocols and fragments
        if not href or href.startswith(('javascript:', 'mailto:', 'tel:', '#')):
            continue

        # Convert to absolute URL
        full_url = urljoin(base_url, href)
        full_url_without_fragment, _ = urldefrag(full_url)

        # Check if internal
        parsed_url = urlparse(full_url_without_fragment)
        if parsed_url.netloc == base_netloc:
            links.add(full_url_without_fragment)

    return links

async def crawl_pages(session: aiohttp.ClientSession, urls: Set[str], base_netloc: str) -> None:
    """Crawl multiple pages concurrently."""

    # Filter out already crawled pages
    to_crawl = urls - pages_crawled
    if not to_crawl:
        return
    pages_crawled.update(to_crawl)

    # Fetch all pages concurrently
    results = await asyncio.gather(*[fetch_page(session, url) for url in to_crawl])

    # Extract links from all pages
    all_next_urls = set()
    for url, html in results:
        if html:
            internal_links = extract_internal_links(html, url)
            all_next_urls.update(internal_links)

    # Recursively crawl next level
    if all_next_urls:
        await crawl_pages(session, all_next_urls, base_netloc)

async def find_pages_async(base_url: str, concurrency: int = 20) -> None:
    """Crawl website asynchronously to discover all pages."""
    # Normalize URL
    base_url_without_fragment, _ = urldefrag(base_url)
    parsed = urlparse(base_url_without_fragment)
    base_netloc = parsed.netloc

    # Create aiohttp session with custom settings
    connector = aiohttp.TCPConnector(limit=concurrency, limit_per_host=concurrency)
    timeout = aiohttp.ClientTimeout(total=10)

    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        # Start crawling from base URL
        await crawl_pages(session, {base_url_without_fragment}, base_netloc)



def main() -> None:
    """Main CLI interface."""
    parser = argparse.ArgumentParser(
        description="Crawl a website and discover all pages (async version for speed).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s https://example.com/docs/
  %(prog)s https://example.com --debug
  %(prog)s https://example.com --concurrency 50
        """
    )

    parser.add_argument(
        'url',
        nargs='?',
        default='https://ui.integration.fuzzball.ciq.dev/docs/',
        help='URL to start crawling (default: https://ui.integration.fuzzball.ciq.dev/docs/)'
    )
    parser.add_argument(
        '-c', '--concurrency',
        type=int,
        default=20,
        help='Number of concurrent requests (default: 20)'
    )
    parser.add_argument(
        '--debug',
        action='store_true',
        help='Enable debug output'
    )

    args = parser.parse_args()

    # Configure logging
    log_level = logging.DEBUG if args.debug else logging.INFO
    logging.basicConfig(
        level=log_level,
        format='%(levelname)s: %(message)s'
    )

    # Validate URL
    parsed = urlparse(args.url)
    if not parsed.scheme or not parsed.netloc:
        logger.error(f"Invalid URL '{args.url}'")
        logger.error("URL must include scheme (http:// or https://)")
        sys.exit(1)

    # Start crawling
    print(f"Starting async crawl of {args.url}...")
    print(f"Concurrency: {args.concurrency}")
    print()

    # Run async function
    asyncio.run(find_pages_async(args.url, concurrency=args.concurrency))

    # Print results
    print("\n" + "="*60)
    print(f"Total pages found: {len(pages_crawled)}")
    print("="*60)

if __name__ == '__main__':
    main()
