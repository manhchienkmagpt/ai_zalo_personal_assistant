import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from app.memory.pii_guard import clean


def article(url):
    with httpx.Client(timeout=10, trust_env=False) as client:
        for _ in range(4):
            u = urlsplit(url)
            if (
                u.scheme not in ("http", "https")
                or not u.hostname
                or u.username is not None
                or u.port not in (None, 80, 443)
            ):
                raise ValueError("URL không hợp lệ.")
            host = u.hostname.encode("idna").decode()
            answers = socket.getaddrinfo(
                host, u.port or (443 if u.scheme == "https" else 80), type=socket.SOCK_STREAM
            )
            ips = [ipaddress.ip_address(a[4][0]) for a in answers]
            if not ips or any(not ip.is_global or ip.is_multicast or ip.is_reserved for ip in ips):
                raise ValueError("Chỉ nhận URL Internet công khai.")
            # Pin the checked address and keep the original TLS name and Host.
            target = httpx.URL(url).copy_with(host=str(ips[0]))
            with client.stream(
                "GET",
                target,
                headers={"Host": host, "Accept-Encoding": "identity", "Connection": "close"},
                extensions={"sni_hostname": host},
            ) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers["location"])
                    continue
                response.raise_for_status()
                if not response.headers.get("content-type", "").startswith(
                    ("text/html", "text/plain")
                ):
                    raise ValueError("URL phải là bài viết HTML hoặc văn bản.")
                raw = bytearray()
                for chunk in response.iter_bytes():
                    raw.extend(chunk)
                    if len(raw) > 3000000:
                        raise ValueError("Trang quá lớn.")
                soup = BeautifulSoup(bytes(raw), "html.parser")
                for tag in soup.select("script,style,header,footer,nav,aside,form,noscript"):
                    tag.decompose()
                text = clean(
                    (soup.find("article") or soup.find("main") or soup).get_text("\n", strip=True)
                )
                if not text:
                    raise ValueError("Trang không có nội dung.")
                return host + u.path[:100], text[:120000]
    raise ValueError("Quá nhiều lần chuyển hướng.")
