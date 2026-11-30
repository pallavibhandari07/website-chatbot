"""Website content extraction and cleaning utilities.

Fetches web pages safely using ``requests``, respects ``robots.txt`` rules,
enforces size and content-type limits, and extracts clean readable text using
``BeautifulSoup``.
"""

from dataclasses import dataclass
import ipaddress
import re
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup, Comment
import requests

USER_AGENT = "AIWebsiteChatbot/1.0 (+https://localhost; educational-tool)"
DEFAULT_TIMEOUT_SECONDS = 15
MAX_DOWNLOAD_BYTES = 2 * 1024 * 1024  # 2 MB raw HTML limit
MAX_EXTRACTED_CHARS = 50_000  # ~12k tokens max extracted text
MIN_EXTRACTED_CHARS = 50

IGNORED_TAGS = (
    "script",
    "style",
    "noscript",
    "svg",
    "iframe",
    "template",
    "canvas",
    "meta",
    "link",
)

ALLOWED_CONTENT_TYPES = (
    "text/html",
    "application/xhtml+xml",
    "text/plain",
)


class WebsiteLoaderError(Exception):
    """Base exception for website loading and extraction failures."""


class InvalidURLError(WebsiteLoaderError):
    """Raised when the provided URL is malformed or uses an unsupported scheme."""


class RobotsBlockedError(WebsiteLoaderError):
    """Raised when ``robots.txt`` disallows access to the target URL."""


@dataclass(frozen=True)
class WebsiteContent:
    """Structured representation of cleaned website content."""

    url: str
    final_url: str
    title: str
    description: str
    text: str
    char_count: int
    was_truncated: bool = False


def normalize_and_validate_url(raw_url: str) -> str:
    """Validate a user-supplied URL and normalize missing HTTP schemes.

    Args:
        raw_url: The URL string entered by the user.

    Returns:
        A normalized URL string with an ``http`` or ``https`` scheme.

    Raises:
        InvalidURLError: If the URL is empty, malformed, uses a disallowed
            scheme, or points to a local/private network address.
    """
    cleaned = (raw_url or "").strip()
    if not cleaned:
        raise InvalidURLError("Please enter a website URL.")

    if "://" not in cleaned:
        cleaned = f"https://{cleaned}"

    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https"):
        raise InvalidURLError(
            f"Unsupported URL scheme '{parsed.scheme}'. Only http and https are supported."
        )

    hostname = parsed.hostname
    if not hostname:
        raise InvalidURLError("The URL is missing a valid domain name.")

    if hostname.lower() in ("localhost", "127.0.0.1", "::1") or hostname.endswith(".local"):
        raise InvalidURLError("Local or private network URLs are not permitted.")

    try:
        ip = ipaddress.ip_address(hostname)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise InvalidURLError("Private or reserved IP addresses are not permitted.")
    except ValueError:
        # Hostname is a domain name rather than an IP literal; verify it has a dot.
        if "." not in hostname:
            raise InvalidURLError("Please enter a valid public domain (e.g., https://example.com).")

    return parsed.geturl()


def check_robots_txt(
    url: str,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    session: requests.Session | None = None,
) -> None:
    """Check whether ``robots.txt`` permits fetching ``url``.

    Args:
        url: The normalized target URL.
        timeout: Request timeout in seconds when fetching ``robots.txt``.
        session: Optional ``requests.Session`` for HTTP requests.

    Raises:
        RobotsBlockedError: If ``robots.txt`` explicitly disallows fetching
            the target URL for our user agent.
    """
    parsed = urlparse(url)
    robots_url = urljoin(f"{parsed.scheme}://{parsed.netloc}", "/robots.txt")
    http = session or requests

    try:
        response = http.get(
            robots_url,
            headers={"User-Agent": USER_AGENT},
            timeout=min(timeout, 8),
            allow_redirects=True,
        )
    except requests.RequestException:
        # If robots.txt cannot be reached, proceed cautiously rather than failing hard.
        return

    if response.status_code in (401, 403):
        raise RobotsBlockedError(
            "Access to this website is restricted (robots.txt returned HTTP "
            f"{response.status_code})."
        )

    if response.status_code >= 400:
        # Missing robots.txt (e.g., 404) implies no robots.txt restrictions.
        return

    parser = RobotFileParser()
    parser.set_url(robots_url)
    parser.parse(response.text.splitlines())

    if not parser.can_fetch(USER_AGENT, url):
        raise RobotsBlockedError(
            "This website's robots.txt does not allow automated reading of this URL."
        )


def _download_html(
    url: str,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    max_bytes: int = MAX_DOWNLOAD_BYTES,
    session: requests.Session | None = None,
) -> tuple[str, str]:
    """Download page HTML while enforcing status, content-type, and byte limits."""
    http = session or requests
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    try:
        response = http.get(
            url,
            headers=headers,
            timeout=timeout,
            stream=True,
            allow_redirects=True,
        )
    except requests.Timeout as exc:
        raise WebsiteLoaderError(
            f"Timed out after {timeout} seconds while connecting to {url}."
        ) from exc
    except requests.ConnectionError as exc:
        raise WebsiteLoaderError(
            f"Could not connect to {url}. Please check the URL and your internet connection."
        ) from exc
    except requests.RequestException as exc:
        raise WebsiteLoaderError(f"Failed to fetch website: {exc}") from exc

    try:
        if response.status_code in (401, 403):
            raise WebsiteLoaderError(
                f"Access denied by the website (HTTP {response.status_code})."
            )
        if response.status_code == 404:
            raise WebsiteLoaderError("The requested page was not found (HTTP 404).")
        if response.status_code == 429:
            raise WebsiteLoaderError(
                "The website is rate-limiting requests (HTTP 429). Please try again later."
            )
        if response.status_code >= 400:
            raise WebsiteLoaderError(
                f"The website returned an error (HTTP {response.status_code})."
            )

        content_type = response.headers.get("Content-Type", "").lower()
        if content_type and not any(allowed in content_type for allowed in ALLOWED_CONTENT_TYPES):
            raise WebsiteLoaderError(
                f"Unsupported content type '{content_type.split(';')[0]}'. "
                "Please provide an HTML web page URL."
            )

        chunks: list[bytes] = []
        total_bytes = 0
        for chunk in response.iter_content(chunk_size=16_384):
            if not chunk:
                continue
            remaining = max_bytes - total_bytes
            if len(chunk) > remaining:
                chunks.append(chunk[:remaining])
                break
            chunks.append(chunk)
            total_bytes += len(chunk)

        raw_bytes = b"".join(chunks)
        encoding = response.encoding or response.apparent_encoding or "utf-8"
        html = raw_bytes.decode(encoding, errors="replace")
        return html, response.url
    finally:
        response.close()


def clean_html_to_text(
    html: str,
    max_chars: int = MAX_EXTRACTED_CHARS,
) -> tuple[str, str, str, bool]:
    """Parse HTML with BeautifulSoup and return cleaned title, description, and text.

    Args:
        html: Raw HTML string.
        max_chars: Maximum character length of extracted text.

    Returns:
        Tuple of ``(title, description, cleaned_text, was_truncated)``.
    """
    soup = BeautifulSoup(html, "html.parser")

    title = ""
    if soup.title and soup.title.string:
        title = re.sub(r"\s+", " ", soup.title.string).strip()

    description = ""
    meta_desc = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    if meta_desc and meta_desc.get("content"):
        description = re.sub(r"\s+", " ", str(meta_desc["content"])).strip()

    # Remove non-content elements and HTML comments before extracting text.
    for tag in soup.find_all(IGNORED_TAGS):
        tag.decompose()
    for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
        comment.extract()

    root = soup.body or soup
    raw_text = root.get_text(separator="\n")

    cleaned_lines: list[str] = []
    previous_line = ""
    for line in raw_text.splitlines():
        normalized_line = re.sub(r"[ \t\r\f\v]+", " ", line).strip()
        if not normalized_line:
            continue
        if normalized_line == previous_line:
            continue
        cleaned_lines.append(normalized_line)
        previous_line = normalized_line

    full_text = "\n".join(cleaned_lines)
    was_truncated = False
    if len(full_text) > max_chars:
        truncated = full_text[:max_chars]
        # Trim back to the last newline or space for cleaner truncation.
        last_break = max(truncated.rfind("\n"), truncated.rfind(" "))
        if last_break > max_chars // 2:
            truncated = truncated[:last_break]
        full_text = truncated.rstrip()
        was_truncated = True

    return title, description, full_text, was_truncated


def load_website(
    raw_url: str,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    max_chars: int = MAX_EXTRACTED_CHARS,
    respect_robots: bool = True,
) -> WebsiteContent:
    """Validate, fetch, and extract clean readable text from a website URL.

    Args:
        raw_url: The website URL provided by the user.
        timeout: HTTP timeout in seconds.
        max_chars: Maximum number of characters to retain from the page text.
        respect_robots: Whether to enforce ``robots.txt`` rules before fetching.

    Returns:
        A populated :class:`WebsiteContent` instance.

    Raises:
        WebsiteLoaderError: If validation, robots checks, network fetch, or
            text extraction fails.
    """
    normalized_url = normalize_and_validate_url(raw_url)

    with requests.Session() as session:
        if respect_robots:
            check_robots_txt(normalized_url, timeout=timeout, session=session)

        html, final_url = _download_html(
            normalized_url,
            timeout=timeout,
            session=session,
        )

    title, description, cleaned_text, was_truncated = clean_html_to_text(
        html, max_chars=max_chars
    )

    if len(cleaned_text) < MIN_EXTRACTED_CHARS:
        raise WebsiteLoaderError(
            "Not enough readable text could be extracted from this website. "
            "It may rely heavily on JavaScript to render its content."
        )

    return WebsiteContent(
        url=normalized_url,
        final_url=final_url,
        title=title or urlparse(final_url).netloc,
        description=description,
        text=cleaned_text,
        char_count=len(cleaned_text),
        was_truncated=was_truncated,
    )
