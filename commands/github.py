"""GitHub repository status queries for the check command."""

import asyncio
import re

import aiohttp

from astrbot.api import logger


async def fetch_repo_status(
    session: aiohttp.ClientSession,
    name: str,
    url: str,
) -> str:
    """Fetch the latest commit and total commit count for one repository.

    Args:
        session: Shared HTTP session used for the GitHub API request.
        name: User-configured display name for the repository.
        url: Full GitHub repository URL or ``owner/repo`` shorthand.

    Returns:
        A formatted repository status block or an error description.
    """
    match = re.search(r"github\.com/([^/\s]+)/([^/\s#?]+)", url)
    if match:
        owner, repo = match.group(1), match.group(2)
    else:
        shorthand = re.match(r"^\s*([^/\s]+)/([^/\s]+)\s*$", url)
        if not shorthand:
            return f"📦 {name}\n  ⚠️ 无法解析仓库地址：{url}"
        owner, repo = shorthand.group(1), shorthand.group(2)

    if repo.endswith(".git"):
        repo = repo[:-4]

    display_name = name or f"{owner}/{repo}"
    api_url = f"https://api.github.com/repos/{owner}/{repo}/commits?per_page=1"
    try:
        async with session.get(api_url) as response:
            if response.status == 403:
                remaining = response.headers.get("X-RateLimit-Remaining")
                if remaining == "0":
                    return (
                        f"📦 {display_name} ({owner}/{repo})\n"
                        "  ⚠️ GitHub API 速率限制已用尽，请稍后再试或配置 Token"
                    )
                return f"📦 {display_name} ({owner}/{repo})\n  ⚠️ 访问被拒绝 (403)"
            if response.status == 404:
                return (
                    f"📦 {display_name} ({owner}/{repo})\n  ⚠️ 仓库不存在或为私有 (404)"
                )
            if response.status != 200:
                return (
                    f"📦 {display_name} ({owner}/{repo})\n"
                    f"  ⚠️ 请求失败，状态码：{response.status}"
                )

            commits = await response.json(content_type=None)
            if not commits:
                return f"📦 {display_name} ({owner}/{repo})\n  🕳️ 该仓库还没有任何提交"

            total = "?"
            link_header = response.headers.get("Link", "")
            last_match = re.search(r'[?&]page=(\d+)>;\s*rel="last"', link_header)
            if last_match:
                total = last_match.group(1)

            commit = commits[0].get("commit", {})
            message = (commit.get("message") or "").strip()
            first_line = message.split("\n", 1)[0] if message else "(无提交信息)"
            return "\n".join(
                [
                    f"📦 {display_name} ({owner}/{repo})",
                    f"  📝 LATEST: {first_line}",
                    f"  🔢 TOTAL: {total}",
                ]
            )
    except asyncio.TimeoutError:
        return f"📦 {display_name} ({owner}/{repo})\n  ⚠️ 请求超时"
    except aiohttp.ClientError as exc:
        logger.error(f"检查仓库 {owner}/{repo} 时网络异常：{exc}")
        return f"📦 {display_name} ({owner}/{repo})\n  ⚠️ 网络请求异常"
    except Exception as exc:
        logger.error(f"检查仓库 {owner}/{repo} 时出现异常：{exc}")
        return f"📦 {display_name} ({owner}/{repo})\n  ⚠️ 检查失败：{exc}"


async def check_repositories(repos: list[dict], token: str = "") -> str:
    """Check all configured GitHub repositories concurrently.

    Args:
        repos: Repository configurations containing ``name`` and ``url``.
        token: Optional GitHub API bearer token.

    Returns:
        A formatted summary containing the status of every valid repository.
    """
    api_headers = {
        "User-Agent": "astrbot-plugin-meower",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token.strip():
        api_headers["Authorization"] = f"Bearer {token.strip()}"

    timeout = aiohttp.ClientTimeout(total=20)
    async with aiohttp.ClientSession(headers=api_headers, timeout=timeout) as session:
        results = await asyncio.gather(
            *(
                fetch_repo_status(
                    session,
                    repo.get("name", ""),
                    repo.get("url", ""),
                )
                for repo in repos
                if isinstance(repo, dict)
            )
        )

    header = f"🔍 滑稽水怪检查了 {len(results)} 个仓库喵：\n"
    return header + "\n\n".join(results)
