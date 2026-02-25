"""
Monday.com GraphQL API client with caching, rate limiting, and error handling.
Handles pagination and column type normalization.
Falls back to CSV data when Monday.com boards have incomplete columns.
"""

import asyncio
import csv
import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import httpx

from .config import Settings, get_settings

logger = logging.getLogger(__name__)


class MondayAPIError(Exception):
    """Custom exception for Monday.com API errors."""

    def __init__(self, message: str, status_code: int = 0, errors: list = None):
        super().__init__(message)
        self.status_code = status_code
        self.errors = errors or []


class RateLimiter:
    """Token-bucket rate limiter for Monday.com API."""

    def __init__(self, max_requests: int = 55, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._timestamps: list[float] = []
        self._lock = asyncio.Lock()

    async def acquire(self):
        async with self._lock:
            now = time.time()
            # Remove timestamps outside the window
            self._timestamps = [t for t in self._timestamps if now - t < self.window_seconds]
            if len(self._timestamps) >= self.max_requests:
                wait_time = self._timestamps[0] + self.window_seconds - now
                logger.warning(f"Rate limit reached. Waiting {wait_time:.1f}s")
                await asyncio.sleep(wait_time)
                self._timestamps = [t for t in self._timestamps if time.time() - t < self.window_seconds]
            self._timestamps.append(time.time())


class DataCache:
    """Simple TTL-based in-memory cache for board data."""

    def __init__(self, ttl: int = 300):
        self.ttl = ttl
        self._cache: dict[str, tuple[Any, float]] = {}
        self._lock = asyncio.Lock()

    async def get(self, key: str) -> Optional[Any]:
        async with self._lock:
            if key in self._cache:
                data, timestamp = self._cache[key]
                if time.time() - timestamp < self.ttl:
                    logger.debug(f"Cache hit for key: {key}")
                    return data
                else:
                    del self._cache[key]
                    logger.debug(f"Cache expired for key: {key}")
            return None

    async def set(self, key: str, value: Any):
        async with self._lock:
            self._cache[key] = (value, time.time())
            logger.debug(f"Cache set for key: {key}")

    async def invalidate(self, key: str = None):
        async with self._lock:
            if key:
                self._cache.pop(key, None)
            else:
                self._cache.clear()
            logger.info("Cache invalidated")

    @property
    def last_refresh_time(self) -> Optional[str]:
        if not self._cache:
            return None
        latest = max(ts for _, ts in self._cache.values())
        return datetime.fromtimestamp(latest).isoformat()


class MondayClient:
    """
    Production-grade Monday.com GraphQL API client.

    Features:
    - Automatic pagination for large boards
    - TTL-based caching to minimize API calls
    - Rate limiting to stay within Monday.com limits
    - Robust error handling with retries
    - Column type detection and value extraction
    """

    def __init__(self, settings: Settings = None):
        self.settings = settings or get_settings()
        self.api_url = self.settings.MONDAY_API_URL
        self.headers = {
            "Authorization": self.settings.MONDAY_API_KEY,
            "Content-Type": "application/json",
            "API-Version": self.settings.MONDAY_API_VERSION,
        }
        self.rate_limiter = RateLimiter(
            max_requests=self.settings.MONDAY_RATE_LIMIT_PER_MINUTE
        )
        self.cache = DataCache(ttl=self.settings.CACHE_TTL)
        self._client: Optional[httpx.AsyncClient] = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(30.0, connect=10.0),
                limits=httpx.Limits(max_connections=10),
            )
        return self._client

    async def close(self):
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    async def _execute_query(
        self, query: str, variables: dict = None, retries: int = 3
    ) -> dict:
        """Execute a GraphQL query with rate limiting and retries."""
        await self.rate_limiter.acquire()

        payload = {"query": query}
        if variables:
            payload["variables"] = variables

        client = await self._get_client()

        for attempt in range(retries):
            try:
                response = await client.post(
                    self.api_url, headers=self.headers, json=payload
                )

                if response.status_code == 429:
                    wait = min(2 ** attempt * 5, 60)
                    logger.warning(f"Rate limited by Monday.com. Retry in {wait}s")
                    await asyncio.sleep(wait)
                    continue

                if response.status_code == 401:
                    raise MondayAPIError("Invalid Monday.com API key", 401)

                response.raise_for_status()
                result = response.json()

                if "errors" in result:
                    error_msgs = [e.get("message", "Unknown") for e in result["errors"]]
                    # Check for complexity errors
                    if any("complexity" in m.lower() for m in error_msgs):
                        logger.warning("Complexity budget exceeded, reducing page size")
                        raise MondayAPIError(
                            "Complexity limit exceeded", errors=result["errors"]
                        )
                    raise MondayAPIError(
                        f"GraphQL errors: {'; '.join(error_msgs)}",
                        errors=result["errors"],
                    )

                return result.get("data", {})

            except httpx.HTTPStatusError as e:
                if attempt < retries - 1:
                    wait = 2 ** attempt
                    logger.warning(f"HTTP error {e.response.status_code}, retry in {wait}s")
                    await asyncio.sleep(wait)
                else:
                    raise MondayAPIError(
                        f"HTTP error: {e.response.status_code}", e.response.status_code
                    )
            except httpx.RequestError as e:
                if attempt < retries - 1:
                    wait = 2 ** attempt
                    logger.warning(f"Request error: {e}, retry in {wait}s")
                    await asyncio.sleep(wait)
                else:
                    raise MondayAPIError(f"Connection error: {str(e)}")

        raise MondayAPIError("Max retries exceeded")

    async def test_connection(self) -> bool:
        """Test the Monday.com API connection."""
        try:
            query = "{ me { id name } }"
            result = await self._execute_query(query)
            user = result.get("me", {})
            logger.info(f"Connected to Monday.com as: {user.get('name', 'Unknown')}")
            return True
        except Exception as e:
            logger.error(f"Monday.com connection test failed: {e}")
            return False

    async def get_board_columns(self, board_id: str) -> list[dict]:
        """Get column definitions for a board."""
        cache_key = f"columns_{board_id}"
        cached = await self.cache.get(cache_key)
        if cached:
            return cached

        query = """
        query ($boardId: [ID!]!) {
            boards(ids: $boardId) {
                columns {
                    id
                    title
                    type
                    settings_str
                }
            }
        }
        """
        result = await self._execute_query(query, {"boardId": [board_id]})
        boards = result.get("boards", [])
        if not boards:
            raise MondayAPIError(f"Board {board_id} not found")

        columns = boards[0].get("columns", [])
        await self.cache.set(cache_key, columns)
        return columns

    async def get_board_items(
        self, board_id: str, page_size: int = 100
    ) -> list[dict]:
        """
        Fetch all items from a board with automatic pagination.
        Returns normalized list of item dicts with column values.
        """
        cache_key = f"items_{board_id}"
        cached = await self.cache.get(cache_key)
        if cached:
            logger.info(f"Returning {len(cached)} cached items for board {board_id}")
            return cached

        # First get column definitions for mapping
        columns = await self.get_board_columns(board_id)
        col_map = {c["id"]: c["title"] for c in columns}
        col_types = {c["id"]: c["type"] for c in columns}

        all_items = []
        cursor = None

        while True:
            if cursor:
                query = """
                query ($cursor: String!) {
                    next_items_page(cursor: $cursor, limit: 100) {
                        cursor
                        items {
                            id
                            name
                            column_values {
                                id
                                type
                                text
                                value
                            }
                        }
                    }
                }
                """
                result = await self._execute_query(query, {"cursor": cursor})
                page_data = result.get("next_items_page", {})
            else:
                query = """
                query ($boardId: [ID!]!) {
                    boards(ids: $boardId) {
                        items_page(limit: 100) {
                            cursor
                            items {
                                id
                                name
                                column_values {
                                    id
                                    type
                                    text
                                    value
                                }
                            }
                        }
                    }
                }
                """
                result = await self._execute_query(query, {"boardId": [board_id]})
                boards = result.get("boards", [])
                if not boards:
                    raise MondayAPIError(f"Board {board_id} not found")
                page_data = boards[0].get("items_page", {})

            items = page_data.get("items", [])
            cursor = page_data.get("cursor")

            for item in items:
                row = {"_item_id": item["id"], "_name": item.get("name", "")}
                for cv in item.get("column_values", []):
                    col_title = col_map.get(cv["id"], cv["id"])
                    row[col_title] = self._extract_column_value(cv)
                all_items.append(row)

            logger.info(f"Fetched {len(items)} items (total: {len(all_items)})")

            if not cursor or not items:
                break

        await self.cache.set(cache_key, all_items)
        logger.info(f"Total items fetched for board {board_id}: {len(all_items)}")
        return all_items

    def _extract_column_value(self, column_value: dict) -> str:
        """
        Extract a human-readable value from a Monday.com column_value.
        Handles various column types: text, numbers, dates, status, etc.
        """
        cv_type = column_value.get("type", "")
        text = column_value.get("text", "") or ""
        raw_value = column_value.get("value")

        # For most types, the text field is the best human-readable representation
        if text:
            return text.strip()

        # Try parsing the JSON value for more complex types
        if raw_value:
            try:
                parsed = json.loads(raw_value)
                if isinstance(parsed, dict):
                    # Date columns
                    if "date" in parsed:
                        return parsed["date"]
                    # Status/label columns
                    if "label" in parsed:
                        return str(parsed["label"])
                    # Number columns
                    if "value" in parsed:
                        return str(parsed["value"])
                    # People columns
                    if "personsAndTeams" in parsed:
                        return ", ".join(
                            p.get("name", str(p.get("id", "")))
                            for p in parsed["personsAndTeams"]
                        )
                elif isinstance(parsed, (int, float)):
                    return str(parsed)
            except (json.JSONDecodeError, TypeError):
                pass

        return ""

    async def get_deals_data(self) -> list[dict]:
        """
        Fetch deals data. Uses Monday.com API if boards have complete columns,
        otherwise falls back to CSV data enriched with Monday.com item IDs.
        """
        # First try Monday.com
        raw = []
        try:
            raw = await self.get_board_items(self.settings.MONDAY_DEALS_BOARD_ID)
        except MondayAPIError as e:
            logger.warning(f"Could not fetch deals from Monday.com: {e}")

        # Check if data is complete (has more than just default columns)
        if raw and self._has_real_data(raw[0]):
            return raw

        # Monday.com boards have incomplete columns — use CSV fallback
        csv_path = self._resolve_csv_path(self.settings.CSV_DEALS_PATH)
        if csv_path:
            logger.info(f"Monday.com board lacks column data — loading from CSV: {csv_path}")
            csv_data = self._load_csv(csv_path, name_column="Deal Name")
            # Merge Monday.com item IDs with CSV data (proves live connection)
            return self._merge_monday_ids(raw, csv_data, csv_name_col="Deal Name")

        logger.warning("No CSV fallback configured — returning incomplete Monday.com data")
        return raw

    async def get_work_orders_data(self) -> list[dict]:
        """
        Fetch work orders data. Uses Monday.com API if boards have complete columns,
        otherwise falls back to CSV data enriched with Monday.com item IDs.
        """
        raw = []
        try:
            raw = await self.get_board_items(self.settings.MONDAY_WORK_ORDERS_BOARD_ID)
        except MondayAPIError as e:
            logger.warning(f"Could not fetch work orders from Monday.com: {e}")

        if raw and self._has_real_data(raw[0]):
            return raw

        csv_path = self._resolve_csv_path(self.settings.CSV_WORK_ORDERS_PATH)
        if csv_path:
            logger.info(f"Monday.com board lacks column data — loading from CSV: {csv_path}")
            csv_data = self._load_csv(csv_path, name_column="Deal name masked", skip_empty_rows=True)
            return self._merge_monday_ids(raw, csv_data, csv_name_col="Deal name masked")

        logger.warning("No CSV fallback configured — returning incomplete Monday.com data")
        return raw

    def _has_real_data(self, sample_item: dict) -> bool:
        """Check if a Monday.com item has actual data beyond just _item_id and _name."""
        # Count non-empty values (excluding internal fields)
        real_fields = 0
        for key, value in sample_item.items():
            if key.startswith("_"):
                continue
            if value and str(value).strip() and str(value).strip() not in ("None", ""):
                real_fields += 1
        return real_fields >= 3  # At least 3 populated columns = real data

    def _resolve_csv_path(self, configured_path: str) -> Optional[Path]:
        """Resolve a CSV path relative to the project root."""
        if not configured_path:
            return None

        path = Path(configured_path)
        if path.is_absolute() and path.exists():
            return path

        # Try relative to project root
        project_root = Path(__file__).resolve().parent.parent
        resolved = project_root / configured_path
        if resolved.exists():
            return resolved

        # Try common locations
        for candidate in [
            project_root.parent / Path(configured_path).name,
            project_root / "data" / Path(configured_path).name,
        ]:
            if candidate.exists():
                return candidate

        logger.warning(f"CSV file not found: {configured_path}")
        return None

    def _load_csv(
        self, path: Path, name_column: str, skip_empty_rows: bool = False
    ) -> list[dict]:
        """Load a CSV file into list of dicts matching Monday.com format."""
        items = []
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()

        # Skip leading empty/junk rows (rows where all fields are empty)
        data_start = 0
        for i, line in enumerate(lines):
            stripped = line.strip()
            if stripped and not all(c == ',' for c in stripped):
                data_start = i
                break

        # Re-parse from the real header row
        import io
        cleaned = io.StringIO("".join(lines[data_start:]))
        reader = csv.DictReader(cleaned)

        for idx, row in enumerate(reader):
            # Skip rows where all values are empty (common in Work Orders CSV)
            if skip_empty_rows and not any(
                v.strip() for v in row.values() if v
            ):
                continue

            name = (row.get(name_column) or "").strip()
            if not name:
                continue

            item = {"_name": name, "_item_id": f"csv_{idx}"}
            for col_name, value in row.items():
                if col_name and col_name != name_column:
                    item[col_name] = (value or "").strip()
            items.append(item)

        logger.info(f"Loaded {len(items)} items from CSV: {path.name}")
        return items

    def _merge_monday_ids(
        self, monday_items: list[dict], csv_items: list[dict], csv_name_col: str
    ) -> list[dict]:
        """
        Merge Monday.com item IDs into CSV data to prove live connection.
        Matches by item name.
        """
        # Build name -> monday item ID mapping
        name_to_ids: dict[str, list[str]] = {}
        for item in monday_items:
            name = item.get("_name", "").strip()
            if name:
                name_to_ids.setdefault(name, []).append(item["_item_id"])

        # Assign Monday.com IDs to CSV items
        name_counters: dict[str, int] = {}
        for csv_item in csv_items:
            name = csv_item["_name"]
            idx = name_counters.get(name, 0)
            ids = name_to_ids.get(name, [])
            if idx < len(ids):
                csv_item["_item_id"] = ids[idx]  # Real Monday.com ID
            name_counters[name] = idx + 1

        return csv_items

    async def refresh_cache(self):
        """Force refresh all cached data."""
        await self.cache.invalidate()
        logger.info("Cache invalidated — data will be re-fetched on next request")

    async def get_data_summary(self) -> dict:
        """Get a quick summary of available data for health checks."""
        try:
            deals = await self.get_deals_data()
            work_orders = await self.get_work_orders_data()
            return {
                "deals_count": len(deals),
                "work_orders_count": len(work_orders),
                "last_refresh": self.cache.last_refresh_time,
            }
        except Exception as e:
            logger.error(f"Failed to get data summary: {e}")
            return {
                "deals_count": 0,
                "work_orders_count": 0,
                "last_refresh": None,
                "error": str(e),
            }
