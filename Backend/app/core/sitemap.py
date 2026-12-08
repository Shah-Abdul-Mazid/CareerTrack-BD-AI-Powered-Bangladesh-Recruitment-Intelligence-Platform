"""
sitemap.py — Dynamic XML & HTML Sitemap generator for CareerTrack BD.
Serves HTML to human browsers (Accept: text/html) and Sitemaps 0.9 XML
to search crawlers or ?format=xml requests.
"""

from __future__ import annotations

import html
import os
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

DEFAULT_PROJECT_NAME = "CareerTrack BD"
DEFAULT_SITE_URL = "https://bd-niyog-chakri-ledger-jobplanner-schedule.vercel.app"
CACHE_CONTROL = "public, max-age=3600, s-maxage=3600, stale-while-revalidate=86400"


def get_default_site_url() -> str:
    raw = os.getenv("PROJECT_URL") or os.getenv("VITE_PROJECT_URL") or DEFAULT_SITE_URL
    return raw.strip().rstrip("/")


def get_default_project_name() -> str:
    raw = os.getenv("PROJECT_NAME") or os.getenv("VITE_PROJECT_NAME") or DEFAULT_PROJECT_NAME
    return raw.strip()


def get_display_host(site_url: str) -> str:
    if not site_url:
        return ""
    try:
        parsed = urlparse(site_url)
        if parsed.netloc:
            return parsed.netloc
    except Exception:
        pass
    return re.sub(r"^https?://", "", site_url, flags=re.IGNORECASE).rstrip("/")


def _escape_text(value: str) -> str:
    return html.escape(value, quote=True).replace("&#x27;", "&apos;")


def _sanitize_comment(comment: str) -> str:
    # XML 1.0 forbids "--" inside comment bodies
    return re.sub(r"--+", "-", comment)


def get_public_routes(
    build_timestamp: str | None = None,
    site_url: str | None = None,
    project_name: str | None = None,
) -> list[dict[str, Any]]:
    timestamp = build_timestamp or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    clean_site_url = (site_url if site_url is not None else get_default_site_url()).strip().rstrip("/")
    title_prefix = (project_name if project_name is not None else get_default_project_name()).strip()

    # Publicly accessible canonical routes only; private dashboard and internal APIs are excluded.
    routes: list[dict[str, Any]] = [
        {
            "path": "/",
            "lastmod": timestamp,
            "changefreq": "weekly",
            "priority": "1.0",
            "images": [
                {
                    "loc": f"{clean_site_url}/favicon.svg",
                    "title": f"{title_prefix} - AI-Powered Bangladesh Recruitment Intelligence Platform",
                    "caption": (
                        "Track Bangladesh Bank, BSCS, BPSC, and Teletalk job applications, "
                        "admit cards, seat plans, and exam schedules."
                    ),
                }
            ],
        }
    ]

    filtered: list[dict[str, Any]] = []
    for entry in routes:
        path = entry["path"]
        clean_path = path if path.startswith("/") else f"/{path}"
        if (
            not clean_path.startswith("/dashboard")
            and not clean_path.startswith("/api")
            and not clean_path.startswith("/edge-api")
        ):
            filtered.append(entry)
    return filtered


def build_sitemap_xml(
    routes: list[dict[str, Any]],
    site_url: str | None = None,
    project_name: str | None = None,
) -> str:
    clean_site_url = (site_url if site_url is not None else get_default_site_url()).strip().rstrip("/")
    clean_project_name = (project_name if project_name is not None else get_default_project_name()).strip()
    has_images = any(route.get("images") for route in routes)
    namespaces = (
        'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1"'
        if has_images
        else 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
    )

    header_lines = "\n".join(
        f"<!-- {_sanitize_comment(line)} -->"
        for line in [
            "=========================================================================",
            f"{clean_project_name} - Dynamic XML Sitemap",
            f"Public Canonical URLs: {len(routes)} | Standard: sitemaps.org 0.9",
            "Engineer  : Shah Abdul Mazid (AI & ML Engineer)",
            "Portfolio : https://shahabdulmazidezan.me",
            "GitHub    : https://github.com/Shah-Abdul-Mazid",
            "LinkedIn  : https://linkedin.com/in/shahabdulmazid",
            "=========================================================================",
        ]
    )

    url_nodes: list[str] = []
    for route in routes:
        normalized_path = "" if route["path"] == "/" else route["path"].rstrip("/")
        loc = f"{clean_site_url}{normalized_path}"

        image_blocks: list[str] = []
        for img in route.get("images") or []:
            title_tag = f"\n      <image:title>{_escape_text(img['title'])}</image:title>" if img.get("title") else ""
            caption_tag = (
                f"\n      <image:caption>{_escape_text(img['caption'])}</image:caption>"
                if img.get("caption")
                else ""
            )
            image_blocks.append(
                "\n".join([
                    "    <image:image>",
                    f"      <image:loc>{_escape_text(img['loc'])}</image:loc>{title_tag}{caption_tag}",
                    "    </image:image>",
                ])
            )

        parts = [
            "  <url>",
            f"    <loc>{_escape_text(loc)}</loc>",
            f"    <lastmod>{_escape_text(route['lastmod'])}</lastmod>",
            f"    <changefreq>{route['changefreq']}</changefreq>",
            f"    <priority>{route['priority']}</priority>",
        ]
        if image_blocks:
            parts.append("\n".join(image_blocks))
        parts.append("  </url>")
        url_nodes.append("\n".join(parts))

    return "\n".join([
        '<?xml version="1.0" encoding="UTF-8"?>',
        header_lines,
        f"<urlset {namespaces}>",
        "\n".join(url_nodes),
        "</urlset>",
        "",
    ])


def build_sitemap_html(
    routes: list[dict[str, Any]],
    site_url: str | None = None,
    project_name: str | None = None,
) -> str:
    clean_site_url = (site_url if site_url is not None else get_default_site_url()).strip().rstrip("/")
    clean_project_name = (project_name if project_name is not None else get_default_project_name()).strip()
    safe_site_url = _escape_text(clean_site_url)
    safe_project_name = _escape_text(clean_project_name)
    safe_host = _escape_text(get_display_host(clean_site_url))

    rows_html: list[str] = []
    for route in routes:
        normalized_path = "" if route["path"] == "/" else route["path"].rstrip("/")
        loc = f"{clean_site_url}{normalized_path}"
        safe_loc = _escape_text(loc)
        rows_html.append(f"""
        <tr>
          <td><a class="url-link" href="{safe_loc}">{safe_loc}</a></td>
          <td><span class="priority-pill">{_escape_text(route['priority'])}</span></td>
          <td class="freq-text">{_escape_text(route['changefreq'])}</td>
          <td>{_escape_text(route['lastmod'])}</td>
        </tr>""")

    url_count_label = (
        "1 Canonical Public URL" if len(routes) == 1 else f"{len(routes)} Canonical Public URLs"
    )

    return f"""<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>XML Sitemap - {safe_project_name}</title>
    <style>
      :root {{ color-scheme: dark; }}
      * {{ box-sizing: border-box; }}
      body {{
        margin: 0;
        padding: 32px 20px 48px;
        background: #08090d;
        color: #e2e8f0;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
        line-height: 1.5;
      }}
      .container {{ max-width: 980px; margin: 0 auto; }}
      .header-card {{
        background: #101218;
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 12px;
        padding: 24px 28px;
        margin-bottom: 24px;
        box-shadow: 0 20px 45px rgba(0, 0, 0, 0.35);
      }}
      .badge-row {{
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
        margin-bottom: 12px;
      }}
      .badge {{
        display: inline-block;
        padding: 4px 10px;
        border-radius: 6px;
        font-size: 12px;
        font-weight: 600;
        background: rgba(56, 189, 248, 0.12);
        color: #7dd3fc;
        border: 1px solid rgba(56, 189, 248, 0.25);
      }}
      .count-badge {{
        display: inline-block;
        padding: 4px 10px;
        border-radius: 6px;
        font-size: 12px;
        font-weight: 600;
        background: rgba(16, 185, 129, 0.12);
        color: #6ee7b7;
        border: 1px solid rgba(16, 185, 129, 0.25);
      }}
      h1 {{ margin: 0 0 6px; font-size: 24px; font-weight: 600; color: #ffffff; }}
      .subtitle {{ margin: 0 0 18px; font-size: 14px; color: #94a3b8; }}
      .credits {{
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 10px 18px;
        padding-top: 14px;
        border-top: 1px solid rgba(255, 255, 255, 0.08);
        font-size: 13px;
        color: #cbd5e1;
      }}
      .credits strong {{ color: #ffffff; }}
      .credit-links {{ display: flex; flex-wrap: wrap; gap: 10px; }}
      .pill-link {{
        display: inline-block;
        padding: 5px 12px;
        border-radius: 6px;
        background: rgba(255, 255, 255, 0.04);
        border: 1px solid rgba(255, 255, 255, 0.12);
        color: #38bdf8;
        text-decoration: none;
        font-size: 12px;
        font-weight: 500;
      }}
      .pill-link:hover {{
        background: rgba(56, 189, 248, 0.14);
        border-color: rgba(56, 189, 248, 0.4);
      }}
      .table-card {{
        background: #101218;
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 12px;
        overflow-x: auto;
      }}
      table {{ width: 100%; border-collapse: collapse; text-align: left; font-size: 13px; }}
      thead th {{
        padding: 13px 18px;
        font-size: 11px;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #94a3b8;
        background: rgba(255, 255, 255, 0.03);
        border-bottom: 1px solid rgba(255, 255, 255, 0.08);
      }}
      tbody td {{
        padding: 14px 18px;
        border-bottom: 1px solid rgba(255, 255, 255, 0.05);
        color: #cbd5e1;
      }}
      tbody tr:last-child td {{ border-bottom: none; }}
      tbody tr:hover {{ background: rgba(255, 255, 255, 0.025); }}
      .url-link {{
        color: #7dd3fc;
        text-decoration: none;
        font-weight: 500;
        word-break: break-all;
      }}
      .url-link:hover {{ text-decoration: underline; color: #bae6fd; }}
      .priority-pill {{
        display: inline-block;
        padding: 2px 8px;
        border-radius: 999px;
        font-size: 12px;
        font-weight: 600;
        background: rgba(14, 165, 233, 0.14);
        color: #7dd3fc;
      }}
      .freq-text {{ text-transform: capitalize; color: #94a3b8; }}
      .footer {{
        margin-top: 16px;
        display: flex;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 8px;
        font-size: 12px;
        color: #64748b;
      }}
      .footer a {{ color: #38bdf8; text-decoration: none; }}
      .footer a:hover {{ text-decoration: underline; }}
    </style>
  </head>
  <body>
    <div class="container">
      <div class="header-card">
        <div class="badge-row">
          <span class="badge">Sitemaps 0.9 Standard</span>
          <span class="count-badge">{url_count_label}</span>
        </div>
        <h1>{safe_project_name} - XML Sitemap</h1>
        <p class="subtitle">
          Public crawler index for
          <a class="url-link" href="{safe_site_url}" target="_blank" rel="noopener noreferrer">
            {safe_host}
          </a>.
          Private dashboard and internal API endpoints are excluded.
        </p>
        <div class="credits">
          <span>Engineered by <strong>Shah Abdul Mazid</strong> (AI &amp; ML Engineer)</span>
          <div class="credit-links">
            <a class="pill-link" href="https://shahabdulmazidezan.me" target="_blank" rel="noopener noreferrer">Portfolio</a>
            <a class="pill-link" href="https://github.com/Shah-Abdul-Mazid" target="_blank" rel="noopener noreferrer">GitHub</a>
            <a class="pill-link" href="https://linkedin.com/in/shahabdulmazid" target="_blank" rel="noopener noreferrer">LinkedIn</a>
            <a class="pill-link" href="/sitemap.xml?format=xml">Raw XML</a>
          </div>
        </div>
      </div>

      <div class="table-card">
        <table>
          <thead>
            <tr>
              <th>URL</th>
              <th>Priority</th>
              <th>Change Freq</th>
              <th>Last Modified</th>
            </tr>
          </thead>
          <tbody>{"".join(rows_html)}
          </tbody>
        </table>
      </div>

      <div class="footer">
        <span>Generated for <a href="{safe_site_url}">{safe_project_name}</a></span>
        <span>Search crawlers automatically receive <code>application/xml</code></span>
      </div>
    </div>
  </body>
</html>"""


def render_sitemap_payload(
    format_param: str | None = None,
    accept: str = "",
    user_agent: str = "",
    build_timestamp: str | None = None,
    site_url: str | None = None,
    project_name: str | None = None,
) -> tuple[str, dict[str, str]]:
    resolved_site_url = (site_url if site_url is not None else get_default_site_url()).strip().rstrip("/")
    resolved_project_name = (project_name if project_name is not None else get_default_project_name()).strip()
    routes = get_public_routes(build_timestamp, resolved_site_url, resolved_project_name)
    is_crawler = bool(re.search(r"bot|crawler|spider|slurp|bingpreview|google", user_agent, re.IGNORECASE))

    if format_param != "xml" and not is_crawler and "text/html" in accept:
        return (
            build_sitemap_html(routes, resolved_site_url, resolved_project_name),
            {
                "Content-Type": "text/html; charset=utf-8",
                "Cache-Control": CACHE_CONTROL,
                "Vary": "Accept",
            },
        )

    return (
        build_sitemap_xml(routes, resolved_site_url, resolved_project_name),
        {
            "Content-Type": "application/xml; charset=utf-8",
            "Cache-Control": CACHE_CONTROL,
            "Vary": "Accept",
        },
    )
