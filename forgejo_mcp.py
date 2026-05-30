"""
Forgejo MCP Server — interact with Forgejo Gitea instance.
Runs as a stdio MCP server via FastMCP.
"""

import json
import os
from typing import Optional

import requests
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("forgejo")

# ── Configuration ──────────────────────────────────────────────────────────────

FORGEJO_URL = os.environ.get("FORGEJO_URL", "http://192.168.0.33:3200")
FORGEJO_TOKEN = os.environ.get("FORGEJO_TOKEN", "")

HEADERS = {
    "Authorization": f"token {FORGEJO_TOKEN}",
    "Content-Type": "application/json",
}


def _api(method: str, path: str, data: dict = None, params: dict = None) -> dict:
    """Make an API request to Forgejo."""
    url = f"{FORGEJO_URL}/api/v1{path}"
    try:
        resp = requests.request(method, url, headers=HEADERS, json=data,
                                params=params, timeout=15)
        if resp.status_code == 204:
            return {"status": "ok"}
        try:
            return resp.json()
        except Exception:
            return {"error": f"non-JSON response: {resp.text[:300]}"}
    except requests.RequestException as e:
        return {"error": str(e)}


def _paginated(path: str, params: dict = None) -> list:
    """Fetch all pages of a paginated endpoint."""
    items = []
    page = 1
    while True:
        p = params or {}
        p["page"] = page
        p["limit"] = 50
        result = _api("GET", path, params=p)
        if isinstance(result, dict) and "error" in result:
            return items
        if not isinstance(result, list):
            return items
        if not result:
            break
        items.extend(result)
        if len(result) < 50:
            break
        page += 1
    return items


# ── Tools ──────────────────────────────────────────────────────────────────────

@mcp.tool()
def forgejo_repos(owner: Optional[str] = None, filter_type: str = "own") -> str:
    """List repositories.
    Args:
        owner: Username to list repos for (omit for current user).
        filter_type: "own", "starred", or "all" (for user orgs). Default: "own".
    """
    try:
        if owner:
            items = _paginated(f"/users/{owner}/repos")
        else:
            path = {
                "own": "/user/repos",
                "starred": "/user/starred",
                "all": "/repos/search",
            }.get(filter_type, "/user/repos")
            if filter_type == "all":
                result = _api("GET", path, params={"uid": 0, "limit": 50})
                items = result.get("data", []) if isinstance(result, dict) else []
            else:
                items = _paginated(path)
        out = []
        for r in items[:50]:
            out.append({
                "name": r.get("full_name", r.get("name")),
                "description": (r.get("description") or "")[:100],
                "private": r.get("private"),
                "stars": r.get("stars_count", 0),
                "forks": r.get("forks_count", 0),
                "updated": r.get("updated_at", "")[:10],
                "url": r.get("html_url"),
            })
        return json.dumps(out, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})


@mcp.tool()
def forgejo_create_repo(name: str, description: str = "", private: bool = False,
                        auto_init: bool = True, default_branch: str = "main") -> str:
    """Create a new repository.
    Args:
        name: Repository name (e.g. "my-project").
        description: Repository description.
        private: Create as private repo.
        auto_init: Initialize with README.
        default_branch: Default branch name (default: "main").
    """
    try:
        data = {
            "name": name,
            "description": description,
            "private": private,
            "auto_init": auto_init,
            "default_branch": default_branch,
        }
        result = _api("POST", "/user/repos", data=data)
        return json.dumps(result, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})


@mcp.tool()
def forgejo_repo_info(owner: str, repo: str) -> str:
    """Get details of a specific repository.
    Args:
        owner: Repository owner (username).
        repo: Repository name.
    """
    try:
        result = _api("GET", f"/repos/{owner}/{repo}")
        return json.dumps(result, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})


@mcp.tool()
def forgejo_issues(owner: str, repo: str, state: str = "open", labels: str = "",
                   page: int = 1) -> str:
    """List issues for a repository.
    Args:
        owner: Repository owner.
        repo: Repository name.
        state: "open", "closed", or "all".
        labels: Comma-separated label names to filter.
        page: Page number (default 1, 50 per page).
    """
    try:
        params = {"state": state, "page": page, "limit": 50}
        if labels:
            params["labels"] = labels
        result = _api("GET", f"/repos/{owner}/{repo}/issues", params=params)
        if isinstance(result, list):
            out = []
            for i in result[:50]:
                out.append({
                    "number": i.get("number"),
                    "title": i.get("title"),
                    "state": i.get("state"),
                    "labels": [l["name"] for l in i.get("labels", [])],
                    "author": i.get("user", {}).get("login"),
                    "created": i.get("created_at", "")[:10],
                    "url": i.get("html_url"),
                })
            return json.dumps(out, indent=2)
        return json.dumps(result, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})


@mcp.tool()
def forgejo_create_issue(owner: str, repo: str, title: str, body: str = "",
                          labels: Optional[list] = None) -> str:
    """Create an issue in a repository.
    Args:
        owner: Repository owner.
        repo: Repository name.
        title: Issue title.
        body: Issue body/description (Markdown).
        labels: Optional list of label names (e.g. ["bug", "enhancement"]).
    """
    try:
        data = {"title": title, "body": body}
        if labels:
            data["labels"] = labels
        result = _api("POST", f"/repos/{owner}/{repo}/issues", data=data)
        return json.dumps(result, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})


@mcp.tool()
def forgejo_pulls(owner: str, repo: str, state: str = "open", page: int = 1) -> str:
    """List pull requests for a repository.
    Args:
        owner: Repository owner.
        repo: Repository name.
        state: "open", "closed", or "all".
        page: Page number.
    """
    try:
        params = {"state": state, "page": page, "limit": 50}
        result = _api("GET", f"/repos/{owner}/{repo}/pulls", params=params)
        if isinstance(result, list):
            out = []
            for pr in result[:50]:
                out.append({
                    "number": pr.get("number"),
                    "title": pr.get("title"),
                    "state": pr.get("state"),
                    "author": pr.get("user", {}).get("login"),
                    "head": pr.get("head", {}).get("label"),
                    "base": pr.get("base", {}).get("label"),
                    "mergeable": pr.get("mergeable"),
                    "created": pr.get("created_at", "")[:10],
                    "url": pr.get("html_url"),
                })
            return json.dumps(out, indent=2)
        return json.dumps(result, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})


@mcp.tool()
def forgejo_create_pr(owner: str, repo: str, title: str, head: str, base: str = "main",
                      body: str = "") -> str:
    """Create a pull request.
    Args:
        owner: Repository owner.
        repo: Repository name.
        title: PR title.
        head: Source branch (e.g. "feature/my-branch" or "other-user:branch").
        base: Target branch (default: "main").
        body: PR description (Markdown).
    """
    try:
        data = {"title": title, "head": head, "base": base, "body": body}
        result = _api("POST", f"/repos/{owner}/{repo}/pulls", data=data)
        return json.dumps(result, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})


@mcp.tool()
def forgejo_branches(owner: str, repo: str) -> str:
    """List branches for a repository.
    Args:
        owner: Repository owner.
        repo: Repository name.
    """
    try:
        result = _api("GET", f"/repos/{owner}/{repo}/branches")
        if isinstance(result, list):
            out = []
            for b in result[:50]:
                commit = b.get("commit", {})
                out.append({
                    "name": b.get("name"),
                    "protected": b.get("protected"),
                    "latest_commit": commit.get("id", "")[:8],
                    "author": commit.get("author", {}).get("name", ""),
                    "date": commit.get("timestamp", "")[:10],
                })
            return json.dumps(out, indent=2)
        return json.dumps(result, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})


@mcp.tool()
def forgejo_commits(owner: str, repo: str, ref: str = "", page: int = 1) -> str:
    """List recent commits for a repository.
    Args:
        owner: Repository owner.
        repo: Repository name.
        ref: Branch name or SHA (default: default branch).
        page: Page number.
    """
    try:
        path = f"/repos/{owner}/{repo}/commits"
        params = {"page": page, "limit": 25}
        if ref:
            params["sha"] = ref
        result = _api("GET", path, params=params)
        if isinstance(result, list):
            out = []
            for c in result[:25]:
                out.append({
                    "sha": c.get("sha"),
                    "short_sha": c.get("sha", "")[:8],
                    "message": (c.get("commit", {}).get("message", "")).split("\n")[0][:100],
                    "author": c.get("commit", {}).get("author", {}).get("name", ""),
                    "date": c.get("commit", {}).get("author", {}).get("date", "")[:10],
                    "url": c.get("html_url"),
                })
            return json.dumps(out, indent=2)
        return json.dumps(result, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})


@mcp.tool()
def forgejo_search(query: str, search_type: str = "repos") -> str:
    """Search repos or code across the Forgejo instance.
    Args:
        query: Search term.
        search_type: "repos" to search repositories, "code" to search code content.
    """
    try:
        if search_type == "code":
            result = _api("GET", "/repos/search/code", params={"q": query})
            if isinstance(result, dict) and "data" in result:
                out = []
                for item in result["data"][:20]:
                    out.append({
                        "name": item.get("name"),
                        "path": item.get("path"),
                        "repo": item.get("repository", {}).get("full_name"),
                        "url": item.get("html_url"),
                    })
                return json.dumps(out, indent=2)
            return json.dumps(result, indent=2)
        else:
            result = _api("GET", "/repos/search", params={"q": query, "limit": 20})
            if isinstance(result, dict) and "data" in result:
                out = []
                for r in result["data"][:20]:
                    out.append({
                        "name": r.get("full_name"),
                        "description": (r.get("description") or "")[:100],
                        "private": r.get("private"),
                        "stars": r.get("stars_count", 0),
                        "url": r.get("html_url"),
                    })
                return json.dumps(out, indent=2)
            return json.dumps(result, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})


# ── Main ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    mcp.run(transport="stdio")
