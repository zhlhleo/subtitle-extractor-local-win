from __future__ import annotations


class ResolverRouter:
    def __init__(self, rules):
        self.rules = list(rules)

    def resolve(self, url: str):
        for matcher, resolver in self.rules:
            if matcher(url):
                return resolver.resolve(url)
        raise RuntimeError("This platform URL is not supported yet")
