from __future__ import annotations

from dataclasses import dataclass

import browser_cookie3
from requests.cookies import RequestsCookieJar


@dataclass(slots=True)
class CookieLoader:
    browser_name: str = "chrome"

    def load(self, domains: list[str]) -> RequestsCookieJar:
        jar = RequestsCookieJar()
        loader = self._get_loader()
        for domain in domains:
            source_jar = loader(domain_name=domain)
            for cookie in source_jar:
                if any(needle in cookie.domain for needle in domains):
                    jar.set(cookie.name, cookie.value, domain=cookie.domain, path=cookie.path)
        return jar

    def _get_loader(self):
        if self.browser_name != "chrome":
            raise ValueError(f"Unsupported browser for cookies: {self.browser_name}")
        return browser_cookie3.chrome
