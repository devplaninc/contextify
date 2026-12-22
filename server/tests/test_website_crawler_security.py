"""Exercise the real crawler against bounded and oversized local responses."""

import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def test_crawler_follows_links_and_rejects_oversized_stream(tmp_path):
    requested = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requested.append(self.path)
            pages = {
                "/": b'<html><body><a href="/small">Small</a><a href="/large">Large</a></body></html>',
                "/small": b"<html><body><p>Small page content</p></body></html>",
                "/large": b"<html><body>" + b"x" * 32768 + b"</body></html>",
                "/robots.txt": b"User-agent: *\nAllow: /\n",
            }
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            # No Content-Length: the downloader must enforce the limit as data arrives.
            self.end_headers()
            try:
                self.wfile.write(pages[self.path])
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, format, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}/"
    output = tmp_path / "pages"
    script = f"""
from scrapy.crawler import CrawlerProcess
from dev_observer.website.scrapy.main import WebsiteCrawlSpider

process = CrawlerProcess(settings={{
    'TELNETCONSOLE_ENABLED': False,
    'ROBOTSTXT_OBEY': True,
    'DOWNLOAD_MAXSIZE': 1024,
    'DOWNLOAD_TIMEOUT': 5,
    'RETRY_ENABLED': False,
    'CLOSESPIDER_TIMEOUT': 10,
    'LOG_LEVEL': 'ERROR',
}})
process.crawl(
    WebsiteCrawlSpider,
    url={json.dumps(url)},
    output_dir={json.dumps(str(output))},
    allowed_domains=['127.0.0.1'],
)
process.start()
"""
    try:
        result = subprocess.run(
            [sys.executable, "-c", script], capture_output=True, text=True, timeout=30
        )
        assert result.returncode == 0, result.stderr
        assert (output / "index.html").is_file(), result.stderr
        assert (output / "small.html").is_file(), result.stderr
        assert "Small page content" in (output / "small.html").read_text()
        assert "/robots.txt" in requested
        assert "/large" in requested
        assert not (output / "large.html").exists(), result.stderr
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
