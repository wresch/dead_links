# Dead Links Finder

A fast, asynchronous tool to crawl websites and identify broken links.

## Features

- **Crawls internal pages only**: Only follows links within the same domain
- **Checks all links**: Validates both internal and external links found on internal pages
- **Fast async execution**: Uses aiohttp for concurrent requests
- **Detailed reporting**: Shows each broken link and all pages where it appears
- **Configurable concurrency**: Adjust the number of concurrent requests

## Installation

This tool uses `uv` for dependency management. No installation needed - just run it directly:

```bash
./find_broken_links.py <url>
```

Dependencies (automatically handled by uv):
- aiohttp
- beautifulsoup4
- lxml

## Usage

### Basic usage

```bash
./find_broken_links.py http://localhost:1313
```

For the local hugo server with the default port

### With custom concurrency

```bash
./find_broken_links.py http://localhost:1313 --concurrency 50
```

### With debug output

```bash
./find_broken_links.py http://localhost:1313 --debug
```

### Command-line options

```
positional arguments:
  url                   URL to start crawling

optional arguments:
  -h, --help            Show help message
  -c, --concurrency N   Number of concurrent requests (default: 20)
  --debug               Enable debug output
```

## How It Works

1. **Crawl Phase**: Starting from the base URL, the tool:
   - Fetches the page
   - Extracts all links from the HTML
   - Follows only internal links (same domain)
   - Recursively crawls all discovered internal pages

2. **Check Phase**: For all discovered links (internal and external):
   - Makes a GET request to verify accessibility
   - Records status code or error message for broken links
   - Tracks which pages contain each link

3. **Report Phase**: Displays:
   - Each broken link
   - HTTP status code or error type
   - List of pages where the broken link appears
   - Summary statistics

## Output Example

```
================================================================================
BROKEN LINKS REPORT
================================================================================

Found 3 broken link(s):

http://example.com/missing-page
  Status: 404
  Found on 2 page(s):
    - http://localhost:1313/about/
    - http://localhost:1313/contact/

https://external-site.com/unavailable
  Error: Cannot connect to host
  Found on 1 page(s):
    - http://localhost:1313/resources/

================================================================================
SUMMARY
================================================================================
Internal pages crawled: 45
Total unique links found: 127
Working links: 124
Broken links: 3
================================================================================
```

## Technical Details

### URL Resolution

The tool uses Python's `urllib.parse.urljoin()` to resolve relative links. This follows RFC 3986 standards:

- Relative links like `./page` are resolved against the base URL
- If the base URL lacks a trailing slash, the last path component is treated as a file
- Example: `./page` from `http://site.com/dir` resolves to `http://site.com/page` (not `http://site.com/dir/page`)

This is **correct behavior**. If you see unexpected broken links, check that your HTML uses proper relative URLs:
- Use `page/` with trailing slash for relative paths
- Use `/absolute/path` for absolute paths
- Ensure parent directories have trailing slashes

### Link Checking

- Uses GET requests (not HEAD) for maximum compatibility
- Follows redirects automatically
- 10-second timeout per request
- User-Agent header included for sites that require it (like Wikipedia)
- Links with status code < 400 are considered working

### Performance

- Concurrent requests for fast crawling
- Batched link checking (50 links per batch)
- Configurable concurrency for different server capabilities
- Lower concurrency (e.g., `--concurrency 5`) recommended for development servers

## Known Limitations

- Does not execute JavaScript (only parses HTML)
- Does not check links in CSS or JavaScript files
- Does not validate anchor targets within pages
- External links requiring authentication may be flagged as broken
- Some sites may block or rate-limit automated requests

## Troubleshooting

### False positives on localhost

Hugo's development server may not handle concurrent requests well. Try:
```bash
./find_broken_links.py http://localhost:1313 --concurrency 5
```

### Wikipedia or other sites returning 403

The tool includes a User-Agent header, but some sites have strict bot protection. These aren't false positives - the links work in browsers but block automated tools.

### Relative link issues

If `./page` is flagged as broken but works in your browser:
1. Check if the page URL has a trailing slash
2. Verify the link resolves to the correct path
3. Update the HTML to use proper relative or absolute URLs

## Related Tools

- **find_pages.py**: Crawls and lists all pages on a site (no link checking)

## License

MIT
