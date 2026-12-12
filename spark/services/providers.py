from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
import httpx

from spark.core.config import settings


@dataclass(frozen=True)
class RepoDescriptor:
    provider: str
    full_name: str
    clone_url: str
    default_branch: str = "main"
    language: str | None = None
    archived: bool = False
    web_url: str | None = None


class SourceProvider(Protocol):
    async def list_repositories(self) -> list[RepoDescriptor]: ...


class GitHubProvider:
    name = "github"

    def __init__(self):
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if settings.github_token:
            headers["Authorization"] = f"Bearer {settings.github_token}"
        self.client = httpx.AsyncClient(base_url="https://api.github.com", headers=headers, timeout=30)

    async def list_repositories(self) -> list[RepoDescriptor]:
        repos: list[RepoDescriptor] = []
        page = 1
        while True:
            response = await self.client.get(
                f"/orgs/{settings.github_org}/repos",
                params={"per_page": 100, "page": page, "type": "all"},
            )
            response.raise_for_status()
            batch = response.json()
            for item in batch:
                repos.append(
                    RepoDescriptor(
                        provider=self.name,
                        full_name=item["full_name"],
                        clone_url=item.get("clone_url") or item.get("ssh_url"),
                        default_branch=item.get("default_branch") or "main",
                        language=item.get("language"),
                        archived=item.get("archived", False),
                        web_url=item.get("html_url"),
                    )
                )
            if len(batch) < 100:
                break
            page += 1
        return repos


class GitLabProvider:
    name = "gitlab"

    def __init__(self):
        headers = {"PRIVATE-TOKEN": settings.gitlab_token} if settings.gitlab_token else {}
        self.client = httpx.AsyncClient(base_url=settings.gitlab_base_url.rstrip("/"), headers=headers, timeout=30)

    async def list_repositories(self) -> list[RepoDescriptor]:
        if not settings.gitlab_group:
            return []
        repos: list[RepoDescriptor] = []
        page = 1
        while True:
            response = await self.client.get(
                f"/api/v4/groups/{settings.gitlab_group}/projects",
                params={"include_subgroups": "true", "per_page": 100, "page": page},
            )
            response.raise_for_status()
            batch = response.json()
            for item in batch:
                repos.append(
                    RepoDescriptor(
                        provider=self.name,
                        full_name=item.get("path_with_namespace") or item["name"],
                        clone_url=item.get("http_url_to_repo") or item.get("ssh_url_to_repo"),
                        default_branch=item.get("default_branch") or "main",
                        archived=item.get("archived", False),
                        web_url=item.get("web_url"),
                    )
                )
            if len(batch) < 100:
                break
            page += 1
        return repos


class BitbucketProvider:
    name = "bitbucket"

    def __init__(self):
        auth = (settings.bitbucket_username, settings.bitbucket_app_password) if settings.bitbucket_username and settings.bitbucket_app_password else None
        self.client = httpx.AsyncClient(base_url="https://api.bitbucket.org/2.0", auth=auth, timeout=30)

    async def list_repositories(self) -> list[RepoDescriptor]:
        if not settings.bitbucket_workspace:
            return []
        repos: list[RepoDescriptor] = []
        url = f"/repositories/{settings.bitbucket_workspace}"
        while url:
            response = await self.client.get(url, params={"pagelen": 100})
            response.raise_for_status()
            data = response.json()
            for item in data.get("values", []):
                clone_links = {x["name"]: x["href"] for x in item.get("links", {}).get("clone", [])}
                repos.append(
                    RepoDescriptor(
                        provider=self.name,
                        full_name=item.get("full_name") or item["name"],
                        clone_url=clone_links.get("https") or clone_links.get("ssh") or "",
                        default_branch=(item.get("mainbranch") or {}).get("name") or "main",
                        web_url=(item.get("links", {}).get("html") or {}).get("href"),
                    )
                )
            next_url = data.get("next")
            url = next_url.replace("https://api.bitbucket.org/2.0", "") if next_url else ""
        return repos


def configured_providers() -> list[SourceProvider]:
    providers: list[SourceProvider] = [GitHubProvider()]
    if settings.gitlab_group:
        providers.append(GitLabProvider())
    if settings.bitbucket_workspace:
        providers.append(BitbucketProvider())
    return providers
