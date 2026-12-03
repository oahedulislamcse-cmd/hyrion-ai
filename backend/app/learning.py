"""Free learning resources for skills a candidate is missing.

A small hand-picked list for common skills; any other skill gets a tutorial search link.
These are suggestions, not endorsements.
"""
from urllib.parse import quote_plus

CURATED = {
    "python": ("Official Python tutorial", "https://docs.python.org/3/tutorial/"),
    "sql": ("SQL tutorial (W3Schools)", "https://www.w3schools.com/sql/"),
    "java": ("Learn Java (dev.java)", "https://dev.java/learn/"),
    "javascript": ("JavaScript guide (MDN)", "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide"),
    "html": ("HTML reference and guides (MDN)", "https://developer.mozilla.org/en-US/docs/Web/HTML"),
    "css": ("CSS reference and guides (MDN)", "https://developer.mozilla.org/en-US/docs/Web/CSS"),
    "react": ("Learn React (react.dev)", "https://react.dev/learn"),
    "git": ("Pro Git book (free)", "https://git-scm.com/book/en/v2"),
    "docker": ("Docker: Get started", "https://docs.docker.com/get-started/"),
    "selenium": ("Selenium documentation", "https://www.selenium.dev/documentation/"),
    "machine learning": ("Google Machine Learning Crash Course",
                         "https://developers.google.com/machine-learning/crash-course"),
}


def _skill_name(item) -> str:
    if isinstance(item, dict):
        return str(item.get("name") or item.get("skill") or "").strip()
    return str(item or "").strip()


def learning_suggestions(skills: dict, limit: int = 8) -> list:
    """Missing required skills first, then missing preferred skills; no duplicates."""
    suggestions, seen = [], set()
    groups = [("required", skills.get("missing_required") or []),
              ("preferred", skills.get("missing_preferred") or [])]
    for priority, items in groups:
        for item in items:
            name = _skill_name(item)
            key = name.lower()
            if not key or key in seen:
                continue
            seen.add(key)
            if key in CURATED:
                title, url = CURATED[key]
                kind = "curated"
            else:
                title = f"Search free tutorials for {name}"
                url = f"https://www.youtube.com/results?search_query={quote_plus('learn ' + name)}"
                kind = "search"
            suggestions.append({"skill": name, "priority": priority, "title": title, "url": url, "kind": kind})
            if len(suggestions) >= limit:
                return suggestions
    return suggestions