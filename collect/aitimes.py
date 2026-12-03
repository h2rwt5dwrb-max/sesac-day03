#!/usr/bin/env python3
"""Collect the first ten pages of AI Times article listings."""

from __future__ import annotations

import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urljoin


ROOT = Path(__file__).resolve().parents[1]
LIST_URL = "https://www.aitimes.com/news/articleList.html?view_type=sm"
API_URL = "https://www.aitimes.com/news/ajaxArticlePaging.php"
OUTPUT_PATH = ROOT / "collect" / "news_aitimes.csv"
CHECKPOINT_PATH = ROOT / "collect" / "news_aitimes.checkpoint.json"
CSV_FIELDS = ["title", "date", "reporter", "link"]
ARTICLES_PER_PAGE = 20
MAX_PAGES = 10
REQUEST_INTERVAL = 1.0
USER_AGENT = "Mozilla/5.0 (compatible; AITimesArticleCollector/1.0)"


class CollectionError(RuntimeError):
    """Raised when a page or article response cannot be safely collected."""


class TextExtractor(HTMLParser):
    """Collect visible text from the article-list HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


class RequestPacer:
    """Enforce a minimum delay between outgoing HTTP requests."""

    def __init__(self) -> None:
        self.last_request_finished_at: float | None = None

    def wait(self) -> None:
        if self.last_request_finished_at is not None:
            elapsed = time.monotonic() - self.last_request_finished_at
            if elapsed < REQUEST_INTERVAL:
                time.sleep(REQUEST_INTERVAL - elapsed)

    def mark_finished(self) -> None:
        self.last_request_finished_at = time.monotonic()


def get_bytes(
    url: str,
    referer: str,
    timeout: float,
    pacer: RequestPacer,
    *,
    ajax: bool = False,
) -> bytes:
    pacer.wait()
    headers = {
        "User-Agent": USER_AGENT,
        "Referer": referer,
        "Accept": (
            "application/json, text/javascript, */*; q=0.01"
            if ajax
            else "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
        ),
    }
    if ajax:
        headers["X-Requested-With"] = "XMLHttpRequest"
    request = urllib.request.Request(
        url,
        headers=headers,
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        raise CollectionError(f"HTTP {exc.code}: {exc.reason} ({url})") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise CollectionError(f"요청 실패 ({url}): {exc}") from exc
    finally:
        pacer.mark_finished()


def get_total_articles(timeout: float, pacer: RequestPacer) -> int:
    raw = get_bytes(LIST_URL, LIST_URL, timeout, pacer)
    try:
        html = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CollectionError("목록 페이지를 UTF-8로 읽을 수 없습니다.") from exc

    extractor = TextExtractor()
    extractor.feed(html)
    text = " ".join(extractor.parts)
    match = re.search(r"총\s*([\d,]+)\s*건의\s*기사가\s*있습니다", text)
    if not match:
        raise CollectionError("목록 페이지에서 전체 기사 수를 찾지 못했습니다.")
    return int(match.group(1).replace(",", ""))


def load_checkpoint(path: Path, total: int) -> set[int]:
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()

    if not isinstance(state, dict) or state.get("total") != total:
        return set()
    pages = state.get("completed_pages")
    if not isinstance(pages, list):
        return set()
    return {
        page
        for page in pages
        if isinstance(page, int) and not isinstance(page, bool) and 1 <= page <= MAX_PAGES
    }


def save_checkpoint(path: Path, total: int, completed_pages: set[int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    state = {"total": total, "completed_pages": sorted(completed_pages)}
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as output:
            json.dump(state, output, ensure_ascii=False, indent=2)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def load_existing_rows(path: Path) -> dict[str, dict[str, str]]:
    if not path.exists() or path.stat().st_size == 0:
        return {}
    rows: dict[str, dict[str, str]] = {}
    try:
        with path.open("r", newline="", encoding="utf-8-sig") as source:
            reader = csv.DictReader(source)
            if reader.fieldnames != CSV_FIELDS:
                raise CollectionError(
                    f"기존 CSV 열 구성이 예상과 다릅니다. 예상: {CSV_FIELDS}, 실제: {reader.fieldnames}"
                )
            for row in reader:
                link = (row.get("link") or "").strip()
                if link:
                    rows.setdefault(link, {field: row.get(field, "") or "" for field in CSV_FIELDS})
    except (OSError, csv.Error) as exc:
        raise CollectionError(f"기존 CSV를 읽을 수 없습니다: {exc}") from exc
    return rows


def write_csv_atomically(path: Path, rows: dict[str, dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    try:
        with temporary.open("w", newline="", encoding="utf-8-sig") as output:
            writer = csv.DictWriter(output, fieldnames=CSV_FIELDS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows.values())
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def article_date(article: dict[str, Any]) -> str:
    date_value = str(article.get("pub_date") or article.get("recognition_date") or "").strip()
    time_value = str(article.get("viewTime") or article.get("recognition_time") or "").strip()
    if not time_value:
        registered = str(article.get("reg_date") or "")
        if len(registered) >= 16:
            time_value = registered[11:16]
    time_value = time_value[:5]
    try:
        parsed = datetime.strptime(f"{date_value} {time_value}", "%Y-%m-%d %H:%M")
    except ValueError as exc:
        raise CollectionError(
            f"게시 일시 형식이 올바르지 않습니다: date={date_value!r}, time={time_value!r}"
        ) from exc
    return parsed.strftime("%Y-%m-%d %H:%M")


def to_csv_row(article: dict[str, Any]) -> dict[str, str]:
    title = str(article.get("title") or "").strip()
    raw_link = str(article.get("link_url") or "").strip()
    if not title or not raw_link:
        raise CollectionError("기사 응답에 제목 또는 링크가 없습니다.")
    link = urljoin("https://www.aitimes.com", raw_link)
    if not link.startswith("https://www.aitimes.com/news/articleView.html?"):
        raise CollectionError(f"예상하지 못한 기사 링크입니다: {link}")
    return {
        "title": title,
        "date": article_date(article),
        "reporter": str(article.get("user_name") or "").strip(),
        "link": link,
    }


def fetch_page(page: int, total: int, timeout: float, pacer: RequestPacer) -> list[dict[str, Any]]:
    params = {
        "total": str(total),
        "list_per_page": str(ARTICLES_PER_PAGE),
        "page_per_page": "10",
        "page": str(page),
        "view_type": "sm",
        "box_idxno": "0",
    }
    url = f"{API_URL}?{urllib.parse.urlencode(params)}"
    raw = get_bytes(url, LIST_URL, timeout, pacer, ajax=True)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CollectionError(f"{page}페이지 응답 JSON을 읽을 수 없습니다: {exc}") from exc

    if not isinstance(payload, dict) or payload.get("result") != "success":
        detail = payload.get("msg", "알 수 없는 응답") if isinstance(payload, dict) else "JSON 객체가 아닙니다"
        raise CollectionError(f"{page}페이지 API 오류: {detail}")
    articles = payload.get("data")
    if not isinstance(articles, list) or any(not isinstance(item, dict) for item in articles):
        raise CollectionError(f"{page}페이지 응답에 기사 data 목록이 없습니다.")
    return articles


def collect(output: Path = OUTPUT_PATH, checkpoint: Path = CHECKPOINT_PATH, timeout: float = 30) -> int:
    pacer = RequestPacer()
    total = get_total_articles(timeout, pacer)
    rows = load_existing_rows(output)
    completed_pages = load_checkpoint(checkpoint, total)
    if not output.exists() or output.stat().st_size == 0:
        completed_pages.clear()
    pages_to_collect = min(MAX_PAGES, (total + ARTICLES_PER_PAGE - 1) // ARTICLES_PER_PAGE)
    new_count = 0

    print(f"전체 기사 수: {total:,}건")
    if completed_pages:
        print(f"이전 실행에서 완료한 페이지 {len(completed_pages)}개를 건너뜁니다.")

    for page in range(1, pages_to_collect + 1):
        if page in completed_pages:
            continue
        print(f"수집 중: {page}/{pages_to_collect}페이지")
        articles = fetch_page(page, total, timeout, pacer)
        expected_count = min(ARTICLES_PER_PAGE, total - (page - 1) * ARTICLES_PER_PAGE)
        if len(articles) != expected_count:
            raise CollectionError(
                f"{page}페이지 기사 수가 예상과 다릅니다: 예상 {expected_count}개, 응답 {len(articles)}개"
            )
        page_links: set[str] = set()
        page_new = 0
        for article in articles:
            row = to_csv_row(article)
            page_links.add(row["link"])
            if row["link"] not in rows:
                rows[row["link"]] = row
                new_count += 1
                page_new += 1

        # Save page data first so a restart can safely deduplicate if it happens
        # before the checkpoint is atomically replaced.
        write_csv_atomically(output, rows)
        completed_pages.add(page)
        save_checkpoint(checkpoint, total, completed_pages)
        print(f"  페이지 기사 {len(page_links)}개, 새로 저장 {page_new}개")

    if not output.exists() or output.stat().st_size == 0:
        write_csv_atomically(output, rows)

    print(f"수집 완료: 새 기사 {new_count}개, CSV 고유 기사 {len(rows)}개")
    print(f"전체 기사 수: {total:,}건")
    print(f"CSV 저장 위치: {output}")
    return 0


def main() -> int:
    try:
        return collect()
    except (CollectionError, OSError) as exc:
        print(f"수집 실패: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
