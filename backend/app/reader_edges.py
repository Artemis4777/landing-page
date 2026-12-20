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
        origins = (alias["Url"].rstrip("/"), *self.custom_origins)
        if not all(origin.startswith("https://") for origin in origins):
            return False
        pages = {"/": directory / "index.html", "/site.css": directory / "site.css"}
        # Keep previous release directories so withdrawn paths remain in the probe set.
        for file in directory.parent.glob("release-*/blog/**/index.html"):
            name = Path(*file.relative_to(directory.parent).parts[1:])
            for suffix in ("", "/", "/index.html"):
                pages[f"/{name.parent}{suffix}"] = directory / name
        for route, path in pages.items():
            for origin in origins:
                status, body = self.fetch(origin + route)
                if path.is_file():
                    if status != 200 or body != path.read_bytes():
                        return False
                elif status not in (404, 410) or body:
                    return False
        for old in history:
            if (
                old["DeploymentId"] == deployment["DeploymentId"]
                or old["Status"] != "SUCCEEDED"
            ):
                continue
            if not old.get("DomainName") or not all(
                self.challenged("https://" + old["DomainName"] + route) is True
                for route in pages
            ):
                return False
        return True
