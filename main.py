"""Tải website tĩnh và chuyển tài nguyên sang đường dẫn chạy ngoại tuyến."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import posixpath
import queue
import re
import sys
import subprocess
import threading
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Callable
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


def configure_console_encoding() -> None:
    """Giữ đầu ra tiếng Việt dùng được trong terminal Windows không bật UTF-8."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass

APP_NAME = "Tải Website Offline"
VERSION = "1.0.0"
USER_AGENT = f"WebsiteOfflineDownloader/{VERSION} (student project)"
ASSET_EXTENSIONS = {
    ".7z", ".aac", ".avif", ".bmp", ".css", ".csv", ".doc", ".docx",
    ".eot", ".gif", ".gz", ".ico", ".jpeg", ".jpg", ".js", ".json",
    ".m4a", ".map", ".mjs", ".mov", ".mp3", ".mp4", ".ogg", ".otf",
    ".pdf", ".png", ".ppt", ".pptx", ".rar", ".svg", ".tar", ".tif",
    ".tiff", ".ttf", ".txt", ".wav", ".webm", ".webp", ".woff", ".woff2",
    ".xls", ".xlsx", ".xml", ".zip",
}
RESOURCE_TAGS = {
    "audio": ("src",), "body": ("background",), "embed": ("src",), "img": ("src",),
    "input": ("src",), "script": ("src",), "source": ("src",),
    "table": ("background",), "td": ("background",), "th": ("background",),
    "track": ("src",), "video": ("src", "poster"), "object": ("data",),
}
CSS_URL_RE = re.compile(r"url\(\s*(?P<q>['\"]?)(?P<url>.*?)(?P=q)\s*\)", re.I)
CSS_IMPORT_RE = re.compile(r"(?P<prefix>@import\s+)(?P<q>['\"])(?P<url>[^'\"]+)(?P=q)", re.I)
JS_IMPORT_RE = re.compile(
    r"(?P<prefix>\b(?:import|export)\s+(?:[^'\";]*?\s+from\s*)?|\bimport\s*\(\s*)"
    r"(?P<q>['\"])(?P<url>[^'\"]+)(?P=q)", re.M
)
META_REFRESH_RE = re.compile(r"(?i)(\burl\s*=\s*)(['\"]?)([^'\";]+)")


class CrawlCancelled(Exception):
    """Báo hiệu người dùng đã yêu cầu dừng tải."""


@dataclass
class CrawlReport:
    start_url: str
    output_dir: str
    max_depth: int
    started_at: str
    finished_at: str = ""
    pages_downloaded: int = 0
    assets_downloaded: int = 0
    failed_urls: list[dict[str, str]] = field(default_factory=list)
    pages_skipped_by_limit: int = 0
    cancelled: bool = False


ProgressCallback = Callable[[dict], None]


def canonical_url(url: str) -> str:
    """Chuẩn hóa URL để loại fragment và phát hiện tài nguyên trùng."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        pass
    port = parts.port
    rendered_host = f"[{host}]" if ":" in host else host
    netloc = rendered_host if port is None or (parts.scheme == "http" and port == 80) or (parts.scheme == "https" and port == 443) else f"{rendered_host}:{port}"
    path = parts.path or "/"
    return urlunsplit((parts.scheme.lower(), netloc, path, parts.query, ""))


def prepare_start_url(raw_url: str) -> str:
    value = raw_url.strip()
    if not value:
        raise ValueError("Vui lòng nhập địa chỉ website.")
    if "://" not in value:
        value = "https://" + value
    parts = urlsplit(value)
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        raise ValueError("Địa chỉ phải bắt đầu bằng http:// hoặc https:// và có tên miền hợp lệ.")
    try:
        _ = parts.port
    except ValueError as exc:
        raise ValueError("Số cổng trong địa chỉ không hợp lệ.") from exc
    return urlunsplit((parts.scheme.lower(), parts.netloc, parts.path or "/", parts.query, ""))


def is_http_url(url: str) -> bool:
    return urlsplit(url).scheme.lower() in {"http", "https"}


def safe_component(component: str) -> str:
    value = unquote(component).strip().rstrip(" .")
    value = re.sub(r'[<>:"|?*\x00-\x1f\\/]', "_", value)
    if value in {"", ".", ".."}:
        return "_"
    if value.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}:
        value = "_" + value
    if len(value) > 120:
        suffix = hashlib.sha1(value.encode("utf-8")).hexdigest()[:10]
        value = value[:100] + "_" + suffix
    return value


class WebsiteCrawler:
    """Crawler BFS: trang HTML trong cùng tên miền đến độ sâu giới hạn, tài nguyên đệ quy."""

    def __init__(
        self,
        start_url: str,
        output_dir: str | Path,
        max_depth: int = 2,
        timeout: int = 20,
        max_pages: int = 1000,
        callback: ProgressCallback | None = None,
        cancel_event: threading.Event | None = None,
    ) -> None:
        if not 0 <= max_depth <= 2:
            raise ValueError("Độ sâu phải nằm trong khoảng từ 0 đến 2.")
        if max_pages < 1:
            raise ValueError("Giới hạn trang phải lớn hơn 0.")
        self.start_url = prepare_start_url(start_url)
        self.output_dir = Path(output_dir).expanduser().resolve()
        self.max_depth = max_depth
        self.timeout = timeout
        self.max_pages = max_pages
        self.callback = callback or (lambda event: None)
        self.cancel_event = cancel_event or threading.Event()
        self.start_host = (urlsplit(self.start_url).hostname or "").lower().removeprefix("www.")
        self.session = requests.Session()
        retry = Retry(total=2, connect=2, read=2, status=2, backoff_factor=0.35,
                      status_forcelist=(429, 500, 502, 503, 504), allowed_methods=("GET",))
        adapter = HTTPAdapter(max_retries=retry)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        self.session.headers.update({"User-Agent": USER_AGENT})
        self.page_paths: dict[str, str] = {}
        self.asset_paths: dict[str, str] = {}
        self.asset_seen: set[str] = set()
        self.page_seen: set[str] = set()
        self.report = CrawlReport(self.start_url, str(self.output_dir), max_depth, datetime.now().astimezone().isoformat(timespec="seconds"))

    def _emit(self, kind: str, **values: object) -> None:
        self.callback({"kind": kind, **values})

    def _check_cancel(self) -> None:
        if self.cancel_event.is_set():
            raise CrawlCancelled()

    def _same_site(self, url: str) -> bool:
        host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
        return host == self.start_host

    def _local_path(self, url: str, *, page: bool, external: bool = False) -> str:
        parts = urlsplit(url)
        raw_path = parts.path or "/"
        pieces = [safe_component(bit) for bit in raw_path.split("/") if bit not in {"", ".", ".."}]
        if not pieces:
            pieces = ["index.html"]
        suffix = PurePosixPath(pieces[-1]).suffix.lower()
        if page:
            if suffix not in {".html", ".htm", ".xhtml"}:
                if raw_path == "/":
                    pieces = ["index.html"]
                elif raw_path.endswith("/"):
                    pieces.append("index.html")
                else:
                    route_hash = hashlib.sha256(raw_path.encode("utf-8")).hexdigest()[:8]
                    stem = pieces[-1][:-len(suffix)] if suffix else pieces[-1]
                    pieces[-1] = f"{stem}__route_{route_hash}.html"
            elif suffix in {".htm", ".xhtml"}:
                pieces[-1] = pieces[-1][:-len(suffix)] + ".html"
        elif raw_path.endswith("/"):
            pieces.append("index")
        if parts.query:
            digest = hashlib.sha256(parts.query.encode("utf-8")).hexdigest()[:10]
            filename = pieces[-1]
            stem, ext = posixpath.splitext(filename)
            pieces[-1] = f"{stem}__q_{digest}{ext}"
        prefix: list[str] = []
        if external:
            host = (parts.hostname or "external").lower()
            if parts.port:
                host += f"_{parts.port}"
            prefix = ["assets", "external", safe_component(host), parts.scheme.lower()]
        else:
            if parts.scheme.lower() != urlsplit(self.start_url).scheme.lower():
                prefix.append("_" + parts.scheme.lower())
            if parts.port and not ((parts.scheme == "http" and parts.port == 80) or (parts.scheme == "https" and parts.port == 443)):
                prefix.append(f"_port_{parts.port}")
        return "/".join(prefix + pieces)

    def _absolute(self, reference: str, base_url: str) -> str | None:
        value = reference.strip()
        if not value or value.startswith("#"):
            return None
        try:
            absolute = urljoin(base_url, value)
            if not is_http_url(absolute):
                return None
            parts = urlsplit(absolute)
            if not parts.hostname:
                return None
            _ = parts.port
        except ValueError:
            return None
        return absolute

    def _relative_link(self, source_path: str, target_path: str, fragment: str = "") -> str:
        source_parent = posixpath.dirname(source_path) or "."
        rel = posixpath.relpath(target_path, start=source_parent)
        rel = quote(rel, safe="/._~-!$&'()*+,;=:@%")
        if not rel.startswith("."):
            rel = "./" + rel
        return rel + ("#" + fragment if fragment else "")

    def _path_for_page(self, url: str) -> str:
        key = canonical_url(url)
        if key not in self.page_paths:
            self.page_paths[key] = self._local_path(url, page=True)
        return self.page_paths[key]

    def _write_bytes(self, local_path: str, content: bytes) -> None:
        target = self.output_dir.joinpath(*PurePosixPath(local_path).parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

    def _download_asset(self, reference: str, base_url: str) -> tuple[str, str] | None:
        absolute = self._absolute(reference, base_url)
        if not absolute:
            return None
        key = canonical_url(absolute)
        if key in self.asset_paths:
            return absolute, self.asset_paths[key]
        if key in self.asset_seen:
            return None
        local_path = self._local_path(absolute, page=False, external=not self._same_site(absolute))
        self.asset_paths[key] = local_path
        self.asset_seen.add(key)
        self._check_cancel()
        try:
            response = self.session.get(absolute, timeout=self.timeout, allow_redirects=True)
            response.raise_for_status()
        except requests.RequestException as exc:
            self.report.failed_urls.append({"url": absolute, "error": str(exc)})
            self._emit("log", message=f"Không tải được tài nguyên: {absolute} ({exc})")
            self.asset_paths.pop(key, None)
            return None

        final_url = response.url
        final_key = canonical_url(final_url)
        self.asset_paths[final_key] = local_path
        content_type = response.headers.get("Content-Type", "").lower()
        suffix = PurePosixPath(urlsplit(final_url).path).suffix.lower()
        is_css = "text/css" in content_type or suffix == ".css"
        is_js = "javascript" in content_type or suffix in {".js", ".mjs"}
        if is_css:
            text_value = self._decode_response(response)
            text_value = self._rewrite_css(text_value, final_url, local_path)
            text_value = re.sub(r"(?i)@charset\s+['\"][^'\"]+['\"]", '@charset "UTF-8"', text_value)
            self._write_bytes(local_path, text_value.encode("utf-8"))
        elif is_js:
            text_value = self._decode_response(response)
            text_value = self._rewrite_js_imports(text_value, final_url, local_path)
            self._write_bytes(local_path, text_value.encode("utf-8"))
        else:
            self._write_bytes(local_path, response.content)
        self.report.assets_downloaded += 1
        self._emit("asset", url=absolute, count=self.report.assets_downloaded)
        return absolute, local_path

    @staticmethod
    def _decode_response(response: requests.Response) -> str:
        encoding = response.apparent_encoding or response.encoding or "utf-8"
        try:
            return response.content.decode(encoding, errors="replace")
        except LookupError:
            return response.content.decode("utf-8", errors="replace")

    def _rewrite_css(self, text_value: str, base_url: str, source_path: str) -> str:
        def localize(url: str) -> str:
            absolute = self._absolute(url, base_url)
            if not absolute:
                return url
            downloaded = self._download_asset(url, base_url)
            if not downloaded:
                return url
            _, local_path = downloaded
            fragment = urlsplit(absolute).fragment
            return self._relative_link(source_path, local_path, fragment)

        text_value = CSS_IMPORT_RE.sub(lambda m: m.group("prefix") + m.group("q") + localize(m.group("url")) + m.group("q"), text_value)
        return CSS_URL_RE.sub(lambda m: f"url({m.group('q')}{localize(m.group('url'))}{m.group('q')})", text_value)

    def _rewrite_js_imports(self, text_value: str, base_url: str, source_path: str) -> str:
        def replace(match: re.Match[str]) -> str:
            ref = match.group("url")
            # Các tên gói như react hoặc lodash được trình duyệt resolver xử lý, không phải URL.
            if not ref.startswith((".", "/", "http://", "https://", "//")):
                return match.group(0)
            downloaded = self._download_asset(ref, base_url)
            if not downloaded:
                return match.group(0)
            absolute, local_path = downloaded
            local = self._relative_link(source_path, local_path, urlsplit(absolute).fragment)
            return match.group("prefix") + match.group("q") + local + match.group("q")
        return JS_IMPORT_RE.sub(replace, text_value)

    def _asset_reference(self, node, attribute: str, base_url: str, source_path: str) -> None:
        raw = node.get(attribute)
        if not isinstance(raw, str):
            return
        absolute = self._absolute(raw, base_url)
        if not absolute:
            return
        downloaded = self._download_asset(raw, base_url)
        if not downloaded:
            return
        _, local_path = downloaded
        node[attribute] = self._relative_link(source_path, local_path, urlsplit(absolute).fragment)

    def _rewrite_srcset(self, value: str, base_url: str, source_path: str) -> str:
        # Dấu phẩy thuộc data URI không phải dấu phân cách candidate của srcset.
        if "data:" in value.lower():
            return value
        candidates = []
        for candidate in value.split(","):
            bits = candidate.strip().split()
            if not bits:
                continue
            downloaded = self._download_asset(bits[0], base_url)
            if downloaded:
                absolute, local_path = downloaded
                bits[0] = self._relative_link(source_path, local_path, urlsplit(absolute).fragment)
            candidates.append(" ".join(bits))
        return ", ".join(candidates)

    def _rewrite_html(self, soup: BeautifulSoup, page_url: str, source_path: str) -> list[tuple[str, object, str]]:
        base_url = page_url
        meta_redirects: list[tuple[str, object]] = []
        base_tag = soup.find("base", href=True)
        if base_tag:
            possible = self._absolute(str(base_tag.get("href")), page_url)
            if possible:
                base_url = possible
            base_tag.decompose()

        for tag in soup.find_all(True):
            tag_name = tag.name.lower()
            for attr in RESOURCE_TAGS.get(tag_name, ()):
                self._asset_reference(tag, attr, base_url, source_path)
            if tag_name == "link" and tag.get("href"):
                rel_values = [str(value).lower() for value in (tag.get("rel") or [])]
                if any(value in rel_values for value in ("stylesheet", "icon", "shortcut", "preload", "modulepreload", "manifest")):
                    self._asset_reference(tag, "href", base_url, source_path)
            if tag_name == "img" and tag.get("srcset"):
                tag["srcset"] = self._rewrite_srcset(str(tag["srcset"]), base_url, source_path)
            if tag_name == "source" and tag.get("srcset"):
                tag["srcset"] = self._rewrite_srcset(str(tag["srcset"]), base_url, source_path)
            for attr_name in ("href", "xlink:href"):
                if tag_name == "a" and attr_name == "href" and tag.get(attr_name):
                    continue
                if tag_name in {"use", "image", "feimage"} and tag.get(attr_name):
                    self._asset_reference(tag, attr_name, base_url, source_path)
            if tag.get("style"):
                tag["style"] = self._rewrite_css(str(tag["style"]), base_url, source_path)
            if tag_name == "style" and tag.string:
                tag.string.replace_with(self._rewrite_css(str(tag.string), base_url, source_path))
            if tag_name == "meta" and str(tag.get("http-equiv", "")).lower() == "refresh" and tag.get("content"):
                content = str(tag["content"])
                match = META_REFRESH_RE.search(content)
                if match:
                    target = self._absolute(match.group(3), base_url)
                    if target and self._same_site(target) and PurePosixPath(urlsplit(target).path).suffix.lower() not in ASSET_EXTENSIONS:
                        meta_redirects.append((target, tag))

        discovered: list[tuple[str, object, str]] = []
        for node in soup.find_all(["a", "area", "iframe", "frame"]):
            raw = node.get("href") if node.name in {"a", "area"} else node.get("src")
            if not isinstance(raw, str):
                continue
            absolute = self._absolute(raw, base_url)
            if not absolute or not self._same_site(absolute):
                continue
            parts = urlsplit(absolute)
            suffix = PurePosixPath(parts.path).suffix.lower()
            if suffix in ASSET_EXTENSIONS:
                downloaded = self._download_asset(raw, base_url)
                if downloaded:
                    _, local_path = downloaded
                    node["href" if node.name in {"a", "area"} else "src"] = self._relative_link(source_path, local_path, parts.fragment)
                continue
            discovered.append((absolute, node, "href" if node.name in {"a", "area"} else "src"))

        discovered.extend((target, node, "meta-refresh") for target, node in meta_redirects)

        charset = soup.find("meta", attrs={"charset": True})
        if charset:
            charset["charset"] = "utf-8"
        else:
            head = soup.find("head")
            if head:
                head.insert(0, soup.new_tag("meta", charset="utf-8"))
        return discovered

    def _enqueue_page(self, url: str, depth: int, pending: deque[tuple[str, int]]) -> None:
        key = canonical_url(url)
        if key in self.page_seen:
            return
        if len(self.page_seen) >= self.max_pages:
            self.report.pages_skipped_by_limit += 1
            return
        self.page_seen.add(key)
        self._path_for_page(url)
        pending.append((url, depth))

    def run(self) -> CrawlReport:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        pending: deque[tuple[str, int]] = deque()
        self._enqueue_page(self.start_url, 0, pending)
        self._emit("log", message=f"Bắt đầu tải {self.start_url} (tối đa {self.max_depth} cấp liên kết).")
        try:
            while pending:
                self._check_cancel()
                url, depth = pending.popleft()
                self._emit("page_start", url=url, depth=depth, current=self.report.pages_downloaded + 1, total=len(pending) + 1)
                try:
                    response = self.session.get(url, timeout=self.timeout, allow_redirects=True)
                    response.raise_for_status()
                    content_type = response.headers.get("Content-Type", "").lower()
                    if "html" not in content_type and not response.content.lstrip().lower().startswith((b"<!doctype html", b"<html")):
                        self._emit("log", message=f"Bỏ qua vì phản hồi không phải HTML: {url}")
                        reason = "Máy chủ không trả về tài liệu HTML."
                        self.report.failed_urls.append({"url": url, "error": reason})
                        self._write_unavailable_page(self._path_for_page(url), url, reason)
                        continue
                except requests.RequestException as exc:
                    self.report.failed_urls.append({"url": url, "error": str(exc)})
                    self._emit("log", message=f"Không tải được trang: {url} ({exc})")
                    self._write_unavailable_page(self._path_for_page(url), url, str(exc))
                    continue

                final_url = response.url
                requested_key = canonical_url(url)
                final_key = canonical_url(final_url)
                local_path = self.page_paths.get(requested_key) or self._local_path(url, page=True)
                if final_key in self.page_paths:
                    local_path = self.page_paths[final_key]
                self.page_paths[requested_key] = local_path
                self.page_paths[final_key] = local_path
                soup = BeautifulSoup(self._decode_response(response), "html.parser")
                discovered = self._rewrite_html(soup, final_url, local_path)
                if depth < self.max_depth:
                    for target, node, attribute in discovered:
                        target_key = canonical_url(target)
                        self._enqueue_page(target, depth + 1, pending)
                        if target_key in self.page_seen:
                            local_target = self._path_for_page(target)
                            local_link = self._relative_link(local_path, local_target, urlsplit(target).fragment)
                            if attribute == "meta-refresh":
                                content = str(node.get("content", ""))
                                match = META_REFRESH_RE.search(content)
                                if match:
                                    node["content"] = content[:match.start(3)] + local_link + content[match.end(3):]
                            else:
                                node[attribute] = local_link
                self._write_bytes(local_path, str(soup).encode("utf-8"))
                self.report.pages_downloaded += 1
                self._emit("page_done", url=url, depth=depth, count=self.report.pages_downloaded, total=len(pending))

            if self.report.pages_skipped_by_limit:
                self._emit("log", message=f"Đã chạm giới hạn {self.max_pages} trang; còn {self.report.pages_skipped_by_limit} liên kết chưa đưa vào hàng đợi.")
        except CrawlCancelled:
            self.report.cancelled = True
            self._emit("log", message="Đã dừng theo yêu cầu. Các tệp tải xong vẫn được giữ lại.")
        finally:
            self.report.finished_at = datetime.now().astimezone().isoformat(timespec="seconds")
            self._make_start_page()
            self._write_report()
            self.session.close()
            self._emit("done", report=asdict(self.report))
        return self.report

    def _make_start_page(self) -> None:
        target = self.page_paths.get(canonical_url(self.start_url), self._local_path(self.start_url, page=True))
        link = self._relative_link("START_HERE.html", target)
        markup = f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mở website đã tải</title><meta http-equiv="refresh" content="0; url={html.escape(link, quote=True)}">
<style>body{{font:16px system-ui,sans-serif;max-width:680px;margin:12vh auto;padding:24px;color:#172033}}a{{color:#1769aa}}</style></head>
<body><h1>Website đã sẵn sàng</h1><p>Nếu trình duyệt không tự mở trang chủ, hãy nhấn liên kết bên dưới.</p>
<p><a href="{html.escape(link, quote=True)}">Mở trang chủ đã tải</a></p><p>Địa chỉ gốc: {html.escape(self.start_url)}</p></body></html>"""
        self._write_bytes("START_HERE.html", markup.encode("utf-8"))

    def _write_unavailable_page(self, local_path: str, url: str, reason: str) -> None:
        markup = (
            "<!doctype html><html lang=\"vi\"><meta charset=\"utf-8\"><title>Không tải được trang</title>"
            "<body><h1>Không tải được trang này</h1><p>URL: " + html.escape(url) + "</p><p>Lý do: "
            + html.escape(reason) + "</p></body></html>"
        )
        self._write_bytes(local_path, markup.encode("utf-8"))

    def _write_report(self) -> None:
        report_path = self.output_dir / "crawl_report.json"
        report_path.write_text(json.dumps(asdict(self.report), ensure_ascii=False, indent=2), encoding="utf-8")


def run_cli(args: argparse.Namespace) -> int:
    try:
        crawler = WebsiteCrawler(args.url, args.output, args.max_depth, args.timeout, args.max_pages,
                                 callback=lambda event: print(event["message"]) if event["kind"] == "log" else None)
        report = crawler.run()
    except (ValueError, OSError) as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 2
    print(f"\nHoàn tất: {report.pages_downloaded} trang HTML, {report.assets_downloaded} tài nguyên.")
    print(f"Thư mục kết quả: {Path(report.output_dir)}")
    print(f"Mở tệp: {Path(report.output_dir) / 'START_HERE.html'}")
    if report.failed_urls:
        print(f"Có {len(report.failed_urls)} URL tải lỗi; xem crawl_report.json để biết chi tiết.")
    return 0 if not report.cancelled else 130


def launch_gui() -> None:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title(f"{APP_NAME} — {VERSION}")
    root.configure(bg="#f3f6fb")

    style = ttk.Style(root)
    try:
        style.theme_use("vista" if sys.platform == "win32" else "clam")
    except tk.TclError:
        pass
    style.configure("TFrame", background="#f3f6fb")
    style.configure("Card.TFrame", background="#ffffff")
    style.configure("Title.TLabel", background="#f3f6fb", foreground="#14233b", font=("Segoe UI", 20, "bold"))
    style.configure("Sub.TLabel", background="#f3f6fb", foreground="#58677e", font=("Segoe UI", 10))
    style.configure("Card.TLabel", background="#ffffff", foreground="#27364d", font=("Segoe UI", 10))
    style.configure("Primary.TButton", font=("Segoe UI", 10, "bold"), padding=(15, 8))
    style.configure("TButton", padding=(10, 7))

    events: queue.Queue[dict] = queue.Queue()
    cancel = threading.Event()
    worker: threading.Thread | None = None
    is_running = False
    page_count = 0
    asset_count = 0

    outer = ttk.Frame(root, padding=(20, 16))
    outer.pack(fill="both", expand=True)
    ttk.Label(outer, text="Tải website để xem offline", style="Title.TLabel").pack(side="top", anchor="w")
    sub_label = ttk.Label(
        outer,
        text="Lưu trang chủ, tối đa hai cấp trang con và các tài nguyên cần thiết vào máy tính.",
        style="Sub.TLabel",
        wraplength=600,
    )
    sub_label.pack(side="top", anchor="w", fill="x", pady=(2, 12))

    card = ttk.Frame(outer, style="Card.TFrame", padding=(16, 14))
    card.pack(side="top", fill="x")
    ttk.Label(card, text="Địa chỉ website", style="Card.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 4))
    url_var = tk.StringVar()
    url_entry = ttk.Entry(card, textvariable=url_var, font=("Segoe UI", 11))
    url_entry.grid(row=1, column=0, columnspan=3, sticky="ew", ipady=5)
    url_entry.insert(0, "https://")
    ttk.Label(card, text="Thư mục lưu", style="Card.TLabel").grid(row=2, column=0, sticky="w", pady=(12, 4))
    output_var = tk.StringVar(value=str(Path.cwd() / "website_offline_output"))
    output_entry = ttk.Entry(card, textvariable=output_var, font=("Segoe UI", 10))
    output_entry.grid(row=3, column=0, columnspan=2, sticky="ew", ipady=4)
    def browse() -> None:
        selected = filedialog.askdirectory(title="Chọn thư mục lưu website")
        if selected:
            output_var.set(selected)
    browse_button = ttk.Button(card, text="Chọn thư mục…", command=browse)
    browse_button.grid(row=3, column=2, sticky="ew", padx=(8, 0))
    ttk.Label(card, text="Độ sâu trang con (0–2)", style="Card.TLabel").grid(row=4, column=0, sticky="w", pady=(12, 4))
    depth_row = ttk.Frame(card, style="Card.TFrame")
    depth_row.grid(row=5, column=0, columnspan=3, sticky="ew")
    depth_var = tk.IntVar(value=2)
    depth_spin = ttk.Spinbox(depth_row, from_=0, to=2, width=8, textvariable=depth_var)
    depth_spin.pack(side="left")
    note_label = ttk.Label(
        depth_row,
        text="Mặc định tối đa 1.000 trang HTML; tài nguyên từ CDN cũng được lưu nếu tải được.",
        style="Card.TLabel",
        wraplength=460,
    )
    note_label.pack(side="left", fill="x", expand=True, padx=(12, 0))
    card.columnconfigure(0, weight=1)
    card.columnconfigure(1, weight=1)

    status_var = tk.StringVar(value="Sẵn sàng")
    status_label = ttk.Label(outer, textvariable=status_var, style="Sub.TLabel", wraplength=600)
    status_label.pack(side="top", anchor="w", fill="x", pady=(12, 4))
    progress = ttk.Progressbar(outer, mode="indeterminate", length=300)
    progress.pack(side="top", fill="x")
    stats_var = tk.StringVar(value="0 trang  •  0 tài nguyên")
    ttk.Label(outer, textvariable=stats_var, style="Sub.TLabel").pack(side="top", anchor="w", pady=(4, 8))

    # Đóng gói hàng nút ở đáy trước vùng log để nút không bị đẩy khuất khi thu nhỏ cửa sổ.
    button_row = ttk.Frame(outer, style="TFrame")
    button_row.pack(side="bottom", fill="x", pady=(12, 0))

    log_frame = ttk.Frame(outer, style="Card.TFrame", padding=8)
    log_frame.pack(side="top", fill="both", expand=True)
    log_box = tk.Text(log_frame, height=5, wrap="word", relief="flat", bg="#ffffff", fg="#334155", font=("Consolas", 9), padx=8, pady=6)
    log_box.pack(side="left", fill="both", expand=True)
    scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=log_box.yview)
    scrollbar.pack(side="right", fill="y")
    log_box.configure(yscrollcommand=scrollbar.set, state="disabled")
    def append_log(message: str) -> None:
        log_box.configure(state="normal")
        log_box.insert("end", message + "\n")
        log_box.see("end")
        log_box.configure(state="disabled")

    def set_running(value: bool) -> None:
        nonlocal is_running
        is_running = value
        state = "disabled" if value else "normal"
        url_entry.configure(state=state)
        output_entry.configure(state=state)
        browse_button.configure(state=state)
        depth_spin.configure(state=state)
        start_button.configure(state=state)
        cancel_button.configure(state="normal" if value else "disabled")
        if value:
            progress.start(12)
        else:
            progress.stop()

    def start_download() -> None:
        nonlocal worker, page_count, asset_count
        try:
            start_url = prepare_start_url(url_var.get())
            output_text = output_var.get().strip()
            if not output_text:
                raise ValueError("Vui lòng chọn thư mục lưu.")
            target = Path(output_text).expanduser()
            depth = int(depth_var.get())
            if depth not in {0, 1, 2}:
                raise ValueError("Độ sâu chỉ nhận giá trị 0, 1 hoặc 2.")
        except (ValueError, OSError) as exc:
            messagebox.showerror("Thông tin chưa hợp lệ", str(exc), parent=root)
            return
        page_count = asset_count = 0
        stats_var.set("0 trang  •  0 tài nguyên")
        status_var.set("Đang chuẩn bị…")
        log_box.configure(state="normal")
        log_box.delete("1.0", "end")
        log_box.configure(state="disabled")
        cancel.clear()
        set_running(True)
        def work() -> None:
            try:
                WebsiteCrawler(start_url, target, depth, callback=events.put, cancel_event=cancel).run()
            except Exception as exc:  # Đưa lỗi bất ngờ về giao diện thay vì làm mất tiến trình.
                events.put({"kind": "fatal", "message": str(exc)})
        worker = threading.Thread(target=work, daemon=True)
        worker.start()

    def cancel_download() -> None:
        if is_running:
            cancel.set()
            status_var.set("Đang dừng sau yêu cầu hiện tại…")
            cancel_button.configure(state="disabled")

    def open_output() -> None:
        value = output_var.get().strip()
        if not value:
            messagebox.showinfo("Chưa có thư mục", "Hãy chọn thư mục lưu kết quả.", parent=root)
            return
        path = Path(value).expanduser()
        if path.exists():
            if sys.platform == "win32":
                os.startfile(path)
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])
        else:
            messagebox.showinfo("Chưa có kết quả", "Hãy tải website trước.", parent=root)

    start_button = ttk.Button(button_row, text="Bắt đầu tải", style="Primary.TButton", command=start_download)
    start_button.pack(side="left")
    cancel_button = ttk.Button(button_row, text="Dừng", command=cancel_download, state="disabled")
    cancel_button.pack(side="left", padx=(8, 0))
    ttk.Button(button_row, text="Mở thư mục kết quả", command=open_output).pack(side="right")

    def poll_events() -> None:
        nonlocal page_count, asset_count
        try:
            while True:
                event = events.get_nowait()
                kind = event.get("kind")
                if kind == "log":
                    append_log(str(event.get("message", "")))
                elif kind == "page_start":
                    status_var.set(f"Đang tải trang cấp {event.get('depth')}: {event.get('url')}")
                elif kind == "page_done":
                    page_count = int(event.get("count", page_count))
                    stats_var.set(f"{page_count} trang  •  {asset_count} tài nguyên")
                elif kind == "asset":
                    asset_count = int(event.get("count", asset_count))
                    stats_var.set(f"{page_count} trang  •  {asset_count} tài nguyên")
                elif kind == "done":
                    data = event.get("report", {})
                    set_running(False)
                    if data.get("cancelled"):
                        status_var.set("Đã dừng; các tệp tải xong đã được lưu.")
                    else:
                        status_var.set("Hoàn tất tải website.")
                    append_log(f"Mở {Path(str(data.get('output_dir', ''))) / 'START_HERE.html'} để xem offline.")
                    append_log(f"Báo cáo: {Path(str(data.get('output_dir', ''))) / 'crawl_report.json'}")
                elif kind == "fatal":
                    set_running(False)
                    status_var.set("Có lỗi trong quá trình tải.")
                    append_log("Lỗi: " + str(event.get("message", "")))
        except queue.Empty:
            pass
        root.after(120, poll_events)

    last_wrap_width = 0

    def update_wraplength(event: tk.Event) -> None:
        nonlocal last_wrap_width
        if event.widget is not outer or event.width == last_wrap_width:
            return
        last_wrap_width = event.width
        available = max(260, event.width - 48)
        sub_label.configure(wraplength=available)
        status_label.configure(wraplength=available)
        note_label.configure(wraplength=max(180, available - 140))

    outer.bind("<Configure>", update_wraplength)

    root.update_idletasks()
    req_w = root.winfo_reqwidth()
    req_h = root.winfo_reqheight()
    screen_w = root.winfo_screenwidth()
    screen_h = root.winfo_screenheight()
    min_w = min(max(620, req_w), max(480, screen_w - 40))
    min_h = min(req_h + 24, max(420, screen_h - 60))
    root.minsize(min_w, min_h)
    init_w = min(max(840, min_w + 80), max(620, screen_w - 60))
    init_h = min(max(660, min_h + 90), max(500, screen_h - 80))
    root.geometry(f"{init_w}x{init_h}")

    root.protocol("WM_DELETE_WINDOW", lambda: (cancel.set() if is_running else None, root.destroy()))
    root.after(120, poll_events)
    root.mainloop()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Tải trang chủ, trang con cùng tên miền đến cấp 2 và tài nguyên để xem offline.")
    parser.add_argument("url", nargs="?", help="Địa chỉ trang chủ (bỏ trống để mở giao diện đồ họa).")
    parser.add_argument("-o", "--output", default="website_offline_output", help="Thư mục lưu kết quả (mặc định: website_offline_output).")
    parser.add_argument("--max-depth", type=int, choices=(0, 1, 2), default=2, help="Độ sâu liên kết HTML, từ 0 đến 2 (mặc định: 2).")
    parser.add_argument("--max-pages", type=int, default=1000, help="Số trang HTML tối đa (mặc định: 1000).")
    parser.add_argument("--timeout", type=int, default=20, help="Thời gian chờ mỗi yêu cầu tính bằng giây (mặc định: 20).")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {VERSION}")
    return parser


def main() -> int:
    configure_console_encoding()
    parser = build_parser()
    args = parser.parse_args()
    if args.timeout < 1 or args.max_pages < 1:
        parser.error("--timeout và --max-pages phải lớn hơn 0.")
    if args.url:
        return run_cli(args)
    launch_gui()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
