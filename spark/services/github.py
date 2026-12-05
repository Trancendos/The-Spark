import httpx
from spark.core.config import settings


class GitHubEstateClient:
    def __init__(self):
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if settings.github_token:
            headers["Authorization"] = f"Bearer {settings.github_token}"
        self.client = httpx.AsyncClient(base_url="https://api.github.com", headers=headers, timeout=30)

    async def list_org_repositories(self, org: str | None = None) -> list[dict]:
        org = org or settings.github_org
        repos, page = [], 1
        while True:
            response = await self.client.get(f"/orgs/{org}/repos", params={"per_page": 100, "page": page, "type": "all"})
            response.raise_for_status()
            batch = response.json()
            repos.extend(batch)
            if len(batch) < 100:
                break
            page += 1
        return repos
