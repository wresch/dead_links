#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.8"
# dependencies = [
#     "aiohttp",
#     "beautifulsoup4",
#     "lxml",
# ]
# ///

from typing import Set, Dict, List, Tuple
import argparse
import asyncio
import logging
import sys
import aiohttp
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse, urldefrag
from collections import defaultdict

# Set up logger
logger = logging.getLogger(__name__)

# Set to store pages that have been crawled
pages_crawled: Set[str] = set()

# Store link -> list of pages where it appears
link_sources: Dict[str, List[str]] = defaultdict(list)

# Store all links found (both internal and external)
all_links: Set[str] = set()

# Store results of link checks
broken_links: Dict[str, Tuple[int, str]] = {}  # url -> (status_code, error_msg)
working_links: Set[str] = set()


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


async def check_link(session: aiohttp.ClientSession, url: str) -> Tuple[str, bool, int, str]:
    """Check if a link is accessible. Returns (url, is_working, status_code, error_msg)."""
    try:
        # Use GET request directly - some servers (like Hugo dev server) don't support HEAD properly
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10), allow_redirects=True) as response:
            is_working = response.status < 400
            return url, is_working, response.status, ""
    except asyncio.TimeoutError:
        return url, False, 0, "Timeout"
    except aiohttp.ClientError as e:
        return url, False, 0, str(e)
    except Exception as e:
        return url, False, 0, str(e)


def extract_all_links(html: str, base_url: str, base_netloc: str) -> Tuple[Set[str], Set[str]]:
    """Extract internal and external links from HTML. Returns (internal_links, all_links)."""
    if not html:
        return set(), set()

    soup = BeautifulSoup(html, 'lxml')
    internal_links = set()
    all_found_links = set()

    for link in soup.find_all('a', href=True):
        href = link['href']

        # Skip special protocols and fragments
        if not href or href.startswith(('javascript:', 'mailto:', 'tel:', '#')) or "previewDocsWorkflow" in href:
            continue

        # Convert to absolute URL
        full_url = urljoin(base_url, href)
        full_url_without_fragment, _ = urldefrag(full_url)

        # Add to all links
        all_found_links.add(full_url_without_fragment)

        # Check if internal
        parsed_url = urlparse(full_url_without_fragment)
        if parsed_url.netloc == base_netloc:
            internal_links.add(full_url_without_fragment)

    return internal_links, all_found_links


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
    for source_url, html in results:
        if html:
            internal_links, page_links = extract_all_links(html, source_url, base_netloc)
            all_next_urls.update(internal_links)

            # Record where each link was found
            for link in page_links:
                all_links.add(link)
                link_sources[link].append(source_url)

    # Recursively crawl next level
    if all_next_urls:
        await crawl_pages(session, all_next_urls, base_netloc)


async def check_all_links(session: aiohttp.ClientSession, links: Set[str], batch_size: int = 50) -> None:
    """Check all links in batches."""
    links_list = list(links)
    total = len(links_list)

    for i in range(0, total, batch_size):
        batch = links_list[i:i + batch_size]
        logger.info(f"Checking links {i+1}-{min(i+batch_size, total)} of {total}...")

        results = await asyncio.gather(*[check_link(session, url) for url in batch])

        for url, is_working, status_code, error_msg in results:
            if is_working:
                working_links.add(url)
            else:
                broken_links[url] = (status_code, error_msg)


async def find_broken_links_async(base_url: str, concurrency: int = 20) -> None:
    """Crawl website and check all links."""
    # Normalize URL
    base_url_without_fragment, _ = urldefrag(base_url)
    parsed = urlparse(base_url_without_fragment)
    base_netloc = parsed.netloc

    # Create aiohttp session with custom settings
    connector = aiohttp.TCPConnector(limit=concurrency, limit_per_host=concurrency)
    timeout = aiohttp.ClientTimeout(total=10)
    headers = {
        'User-Agent': 'DeadLinkChecker/1.0 (Link validation tool)'
    }

    async with aiohttp.ClientSession(connector=connector, timeout=timeout, headers=headers) as session:
        # Start crawling from base URL
        logger.info("Crawling internal pages...")
        await crawl_pages(session, {base_url_without_fragment}, base_netloc)

        logger.info(f"Found {len(pages_crawled)} internal pages")
        logger.info(f"Found {len(all_links)} unique links to check")

        # Check all links
        logger.info("Checking all links...")
        await check_all_links(session, all_links)


def print_results() -> None:
    """Print formatted results."""
    print("\n" + "="*80)
    print("BROKEN LINKS REPORT")
    print("="*80)

    if not broken_links:
        print("\nNo broken links found!")
    else:
        print(f"\nFound {len(broken_links)} broken link(s):\n")

        for broken_url in sorted(broken_links.keys()):
            status_code, error_msg = broken_links[broken_url]
            sources = link_sources[broken_url]

            print(f"\n{broken_url}")
            if status_code > 0:
                print(f"  Status: {status_code}")
            else:
                print(f"  Error: {error_msg}")
            print(f"  Found on {len(sources)} page(s):")
            for source in sorted(sources):
                print(f"    - {source}")

    print("\n" + "="*80)
    print("SUMMARY")
    print("="*80)
    print(f"Internal pages crawled: {len(pages_crawled)}")
    print(f"Total unique links found: {len(all_links)}")
    print(f"Working links: {len(working_links)}")
    print(f"Broken links: {len(broken_links)}")
    print("="*80)


def main() -> None:
    """Main CLI interface."""
    parser = argparse.ArgumentParser(
        description="Crawl a website and find all broken links.",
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
    print(f"Starting crawl of {args.url}...")
    print(f"Concurrency: {args.concurrency}")

    # Run async function
    asyncio.run(find_broken_links_async(args.url, concurrency=args.concurrency))

    # Print results
    print_results()


if __name__ == '__main__':
    main()
