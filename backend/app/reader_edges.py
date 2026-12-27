"""Anonymous probes supplied by an approved runner with a complete URL inventory."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class EdgeChecks:
    production_arn: str
    # Known inactive production and preview canaries with existing content.
    inactive: str
    preview: str
    # True only for a verified auth challenge without disclosed content.
    challenged: Callable[[str], bool]
    # Anonymous final status and body, including normal CDN/browser cache paths.
    fetch: Callable[[str], tuple[int, bytes]]
    custom_origins: tuple[str, ...] = ()

    historical_slugs: tuple[str, ...] = ()
    known_domains: tuple[str, ...] = ()

    def gates_effective(self, environment_arn: str) -> bool:
        return (
            self.production_arn == environment_arn
            and self.inactive != self.preview
            and all(
                origin.startswith("https://") and self.challenged(origin) is True
                for origin in (self.inactive, self.preview)
            )
        )

    def serving(
        self, alias: dict, deployment: dict, directory: Path, history: list
    ) -> bool:
        if not any(
            item["DeploymentId"] == deployment["DeploymentId"] for item in history
        ):
            return False
        origins = [alias["Url"].rstrip("/"), *self.custom_origins]
        if deployment.get("DomainName"):
            origins.append("https://" + deployment["DomainName"])
        if not all(origin.startswith("https://") for origin in origins):
            return False
        pages = self.pages(directory)
        for route, path in pages.items():
            for origin in origins:
                status, body = self.fetch(origin + route)
                if path.is_file():
                    if status != 200 or body != path.read_bytes():
                        return False
                elif status not in (404, 410) or body:
                    return False
        inactive = set(self.known_domains) - {deployment.get("DomainName")}
        for old in history:
            if (
                old["DeploymentId"] == deployment["DeploymentId"]
                or old["Status"] != "SUCCEEDED"
            ):
                continue
            if not old.get("DomainName") or old["DomainName"] == deployment.get(
                "DomainName"
            ):
                return False
            inactive.add(old["DomainName"])
        return all(
            self.challenged("https://" + domain + route) is True
            for domain in inactive
            for route in pages
        )

    def pages(self, directory):
        pages = {
            "/": directory / "index.html",
            "/index.html": directory / "index.html",
            "/resume.pdf": directory / "resume.pdf",
            "/site.css": directory / "site.css",
        }
        names = {Path("blog") / slug / "index.html" for slug in self.historical_slugs}
        for file in directory.parent.glob("release-*/blog/**/index.html"):
            names.add(Path(*file.relative_to(directory.parent).parts[1:]))
        for name in names:
            for suffix in ("", "/", "/index.html"):
                pages[f"/{name.parent}{suffix}"] = directory / name
        return pages
