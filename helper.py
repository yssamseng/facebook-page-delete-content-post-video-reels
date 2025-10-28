import os
import time
import json
import requests
import random
from datetime import datetime, timezone
from dotenv import load_dotenv
from logger import logger

load_dotenv()

class FacebookAPIClient:
    def __init__(self):
        self.token = os.environ["PAGE_ACCESS_TOKEN"]
        self.page_id = os.environ["PAGE_ID"]
        self.graph_version = os.getenv("GRAPH_VERSION", "v19.0")
        self.base_url = f"https://graph.facebook.com/{self.graph_version}"
        self.list_limit = int(os.getenv("PAGE_LIST_LIMIT", "100"))
        self.max_fetch_retries = int(os.getenv("MAX_FETCH_RETRIES", "5"))

        # Batch retry configuration
        self.max_batch_retries = int(os.getenv("MAX_BATCH_RETRIES", "3"))
        self.batch_base_timeout = int(os.getenv("BATCH_BASE_TIMEOUT", "120"))
        self.batch_timeout_per_item = int(os.getenv("BATCH_TIMEOUT_PER_ITEM", "3"))

        # Rate limiting configuration
        self.rate_limit_threshold = float(os.getenv("RATE_LIMIT_THRESHOLD", "0.8"))  # 80% threshold
        self.rate_limit_backoff_base = float(os.getenv("RATE_LIMIT_BACKOFF_BASE", "1.0"))  # Base backoff in seconds
        self.rate_limit_max_backoff = float(os.getenv("RATE_LIMIT_MAX_BACKOFF", "300.0"))  # Max 5 minutes backoff

        # Batch delay configuration
        self.batch_delay = float(os.getenv("BATCH_DELAY", "1.0"))  # Delay between batches in seconds

        self.session = requests.Session()
        self.session.params = {"access_token": self.token}
        self.session.headers.update({"User-Agent": "fb-page-delete/1.1"})

    def to_aware_utc(self, dt: datetime) -> datetime:
        """Attach UTC if naive; otherwise convert to UTC"""
        return dt.replace(tinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)

    def parse_iso_fb(self, ts: str) -> datetime:
        """Parse Facebook timestamp format like '2024-09-18T07:12:34+0000'"""
        ts = ts.replace("+0000", "+00:00")
        return self.to_aware_utc(datetime.fromisoformat(ts))

    def parse_iso(self, ts: str) -> datetime:
        """Parse ISO timestamp format"""
        ts = ts.replace("+0000", "+00:00")
        return datetime.fromisoformat(ts)

    def check_rate_limit_headers(self, response):
        """Check X-App-Usage and X-Page-Usage headers and return delay if needed"""
        headers = response.headers

        # Check X-App-Usage header (format: "call_count,call_time,total_cputime,total_time")
        app_usage = headers.get('X-App-Usage', '')
        page_usage = headers.get('X-Page-Usage', '')

        max_usage = 0.0
        usage_source = ""

        if app_usage:
            try:
                # Parse percentage from X-App-Usage (format: "call_count,call_time,total_cputime,total_time")
                parts = app_usage.split(',')
                if len(parts) >= 2:
                    # Use call_time percentage (second value) as it's usually the limiting factor
                    call_time_pct = int(parts[1]) / 100.0
                    if call_time_pct > max_usage:
                        max_usage = call_time_pct
                        usage_source = "App-Usage (call_time)"

                # Also check total_time percentage (fourth value)
                if len(parts) >= 4:
                    total_time_pct = int(parts[3]) / 100.0
                    if total_time_pct > max_usage:
                        max_usage = total_time_pct
                        usage_source = "App-Usage (total_time)"

            except (ValueError, IndexError):
                if logger:
                    logger.warning(f"Failed to parse X-App-Usage header: {app_usage}")
                else:
                    print(f"[WARN] Failed to parse X-App-Usage header: {app_usage}")

        if page_usage:
            try:
                # Parse percentage from X-Page-Usage (format: "percentage")
                page_pct = int(page_usage) / 100.0
                if page_pct > max_usage:
                    max_usage = page_pct
                    usage_source = "Page-Usage"

            except (ValueError, IndexError):
                if logger:
                    logger.warning(f"Failed to parse X-Page-Usage header: {page_usage}")
                else:
                    print(f"[WARN] Failed to parse X-Page-Usage header: {page_usage}")

        # Calculate delay if usage exceeds threshold
        delay = 0
        if max_usage > self.rate_limit_threshold:
            # Exponential backoff based on how close we are to 100%
            excess_ratio = (max_usage - self.rate_limit_threshold) / (1.0 - self.rate_limit_threshold)
            delay = min(
                self.rate_limit_max_backoff,
                self.rate_limit_backoff_base * (2 ** min(excess_ratio * 3, 8))
            )

            if logger:
                logger.warning(f"Rate limit approaching: {usage_source}={max_usage:.1%}, "
                             f"delaying {delay:.1f}s (threshold={self.rate_limit_threshold:.1%})")
            else:
                print(f"[WARN] Rate limit approaching: {usage_source}={max_usage:.1%}, "
                      f"delaying {delay:.1f}s (threshold={self.rate_limit_threshold:.1%})")
        elif max_usage > 0.5:  # Log warning at 50% usage
            if logger:
                logger.debug(f"Rate limit monitoring: {usage_source}={max_usage:.1%}")

        return delay, max_usage, usage_source

    def handle_rate_limit_error(self, error_code, error_message=""):
        """Handle Facebook API rate limit errors with exponential backoff"""
        # Error code 4: Too many calls
        # Error code 17: User request limit reached
        # Error code 32: Temporarily blocked for making too many API calls
        # Error code 613: Calls to this method have exceeded the rate limit

        rate_limit_codes = {4, 17, 32, 613}

        if error_code not in rate_limit_codes:
            return 0  # No delay for non-rate-limit errors

        # Calculate exponential backoff delay
        # Start with base delay and increase with each occurrence
        base_delay = self.rate_limit_backoff_base
        max_delay = self.rate_limit_max_backoff

        # Use different base delays for different error codes
        if error_code == 4:  # Too many calls
            base_delay = 2.0
        elif error_code == 17:  # User request limit reached
            base_delay = 5.0
        elif error_code == 32:  # Temporarily blocked
            base_delay = 10.0
        elif error_code == 613:  # Method rate limit
            base_delay = 3.0

        # Add jitter to avoid thundering herd
        jitter = random.uniform(0.8, 1.2)
        delay = min(max_delay, base_delay * jitter)

        error_desc = {
            4: "Too many calls",
            17: "User request limit reached",
            32: "Temporarily blocked for excessive calls",
            613: "Method rate limit exceeded"
        }.get(error_code, f"Rate limit error {error_code}")

        if logger:
            logger.warning(f"Rate limit error ({error_desc}), backing off {delay:.1f}s: {error_message}")
        else:
            print(f"[WARN] Rate limit error ({error_desc}), backing off {delay:.1f}s: {error_message}")

        return delay

    def make_request_with_rate_limit(self, method, url, **kwargs):
        """Make HTTP request with rate limit handling"""
        while True:
            response = self.session.request(method, url, **kwargs)

            # Check rate limit headers
            delay, _, _ = self.check_rate_limit_headers(response)
            if delay > 0:
                time.sleep(delay)
                # Retry the request after delay
                response = self.session.request(method, url, **kwargs)

            # Check for rate limit errors in response
            if response.status_code == 400:
                try:
                    error_data = response.json().get('error', {})
                    error_code = error_data.get('code')
                    error_message = error_data.get('message', '')

                    if error_code in {4, 17, 32, 613}:
                        backoff_delay = self.handle_rate_limit_error(error_code, error_message)
                        time.sleep(backoff_delay)
                        continue  # Retry the request

                except (ValueError, KeyError):
                    pass

            return response

    def list_posts_page(self, url=None, since=None, until=None):
        """Return (posts, next_url) with adaptive limit + backoff on 500/code=1"""
        if logger:
            logger.info("Fetching posts")
        else:
            print(f"[INFO] Fetching posts")
        fields = "id,message,created_time,permalink_url"
        current_limit = max(1, self.list_limit)
        attempt = 0

        def build_request(u, limit):
            if u is None:
                base = f"{self.base_url}/{self.page_id}/posts"
                params = {"limit": limit, "fields": fields}

                # Add date range parameters if provided
                if since:
                    params["since"] = since
                if until:
                    params["until"] = until
            else:
                parts = u.split("?", 1)
                base = parts[0]
                params = {"limit": limit, "fields": fields}
                if len(parts) == 2:
                    qs = dict(x.split("=", 1) for x in parts[1].split("&") if "=" in x)
                    if "after" in qs:
                        params["after"] = qs["after"]
                    # Preserve date parameters in pagination
                    if "since" in qs:
                        params["since"] = qs["since"]
                    if "until" in qs:
                        params["until"] = qs["until"]

            if logger:
                logger.api_request(base, params)
            else:
                print(f"[DEBUG] Requesting URL: {base} with params: {params}")
            return base, params

        while True:
            base, params = build_request(url, current_limit)
            r = self.make_request_with_rate_limit('GET', base, params=params, timeout=60)

            if r.status_code == 200:
                if logger:
                    logger.api_response(r.status_code, len(r.content))
                j = r.json()
                return j.get("data", []), j.get("paging", {}).get("next")

            try:
                err = r.json().get("error", {})
            except Exception:
                err = {}

            # Check for rate limit errors first
            error_code = err.get("code")
            if error_code in {4, 17, 32, 613}:
                # Handle rate limit errors with exponential backoff
                backoff_delay = self.handle_rate_limit_error(error_code, err.get("message", ""))
                if attempt <= self.max_fetch_retries:
                    attempt += 1
                    time.sleep(backoff_delay)
                    continue

            is_throttle = (
                r.status_code >= 500
                or (error_code == 1)
                or "reduce the amount of data" in (err.get("message", "")).lower()
            )

            attempt += 1
            if is_throttle and attempt <= self.max_fetch_retries:
                current_limit = max(1, current_limit // 2)
                sleep_secs = (2 ** (attempt - 1)) * 0.5 + random.random() * 0.3
                if logger:
                    logger.warning(f"Fetch throttled ({r.status_code} / code={error_code}), "
                                 f"retrying with limit={current_limit} after {sleep_secs:.2f}s")
                else:
                    print(f"[WARN] Fetch throttled ({r.status_code} / code={error_code}), "
                          f"retrying with limit={current_limit} after {sleep_secs:.2f}s")
                time.sleep(sleep_secs)
                continue

            try:
                r.raise_for_status()
            except requests.exceptions.HTTPError:
                if logger:
                    logger.warning(f"Final fail {r.status_code}: {r.text[:200]}")
                else:
                    print(f"[WARN] Final fail {r.status_code}: {r.text[:200]}")
                return [], None

    def delete_post(self, post_id):
        """Delete a single post with retry logic"""
        r = self.make_request_with_rate_limit('DELETE', f"{self.base_url}/{post_id}", timeout=60)
        if r.status_code == 200:
            if logger:
                logger.debug(f"Post {post_id} deleted successfully")
            try:
                return r.json().get("success", True)
            except Exception:
                return True
        if r.status_code >= 500:
            if logger:
                logger.warning(f"Server error deleting {post_id}, retrying...")
            time.sleep(2)
            r2 = self.make_request_with_rate_limit('DELETE', f"{self.base_url}/{post_id}", timeout=60)
            if r2.status_code == 200:
                if logger:
                    logger.debug(f"Post {post_id} deleted successfully on retry")
                try:
                    return r2.json().get("success", True)
                except Exception:
                    return True
        try:
            body = r.json()
        except Exception:
            body = r.text
        if logger:
            logger.error(f"Failed to delete {post_id} -> {r.status_code} {body}")
        else:
            print(f"[ERROR] {post_id} -> {r.status_code} {body}")
        return False

    def bulk_delete(self, ids_with_meta, batch_size=50, dry_run=False, check_shutdown=None):
        """Batch DELETE using Graph batch API (up to 50 per request)"""
        total = len(ids_with_meta)
        deleted = 0

        if dry_run:
            if logger:
                logger.info("DRY RUN: Would delete the following posts")
            else:
                print("\n[DRY RUN] Would delete the following IDs:")
            for pid, ctime, msg, link in ids_with_meta:
                if check_shutdown and check_shutdown():
                    if logger:
                        logger.warning("Dry run interrupted by shutdown request")
                    else:
                        print("\n[INFO] Dry run interrupted by shutdown request")
                    break
                preview = (msg or "").replace("\n", " ")
                if logger:
                    logger.debug(f"Would delete: {pid} | {ctime} | {preview[:80]}")
                else:
                    print(f" - {pid} | {ctime} | {preview[:80]} | {link}")
            if logger:
                logger.info(f"DRY RUN: Total posts to delete: {total}")
            else:
                print(f"[DRY RUN] Count: {total}")
            return 0, total

        for i in range(0, total, batch_size):
            if check_shutdown and check_shutdown():
                if logger:
                    logger.warning(f"Bulk deletion interrupted after processing batch {i//batch_size}")
                else:
                    print(f"\n[INFO] Bulk deletion interrupted after processing batch {i//batch_size}")
                break

            chunk = ids_with_meta[i:i+batch_size]
            batch = [{"method": "DELETE", "relative_url": pid} for pid, _, _, _ in chunk]
            batch_num = i//batch_size + 1

            if logger:
                logger.info(f"Deleting batch {batch_num}: {len(batch)} posts...")
            else:
                print(f"\nDeleting batch {batch_num}: {len(batch)} posts...")

            # Retry logic for batch operations
            batch_retry_count = 0
            batch_success = False

            while batch_retry_count < self.max_batch_retries and not batch_success:
                try:
                    if batch_retry_count > 0:
                        sleep_time = (2 ** batch_retry_count) + random.random()  # Exponential backoff with jitter
                        if logger:
                            logger.warning(f"Retrying batch {batch_num} (attempt {batch_retry_count + 1}/{self.max_batch_retries}) after {sleep_time:.1f}s")
                        else:
                            print(f"[WARN] Retrying batch {batch_num} (attempt {batch_retry_count + 1}/{self.max_batch_retries}) after {sleep_time:.1f}s")
                        time.sleep(sleep_time)

                    # Increase timeout for larger batches
                    timeout = self.batch_base_timeout + (len(batch) * self.batch_timeout_per_item)
                    r = self.make_request_with_rate_limit('POST', f"{self.base_url}/",
                                                         data={"batch": json.dumps(batch)},
                                                         timeout=timeout)

                    if r.status_code == 200:
                        results = r.json()
                        batch_success = True
                    else:
                        # Handle HTTP errors
                        if r.status_code >= 500:
                            batch_retry_count += 1
                            if batch_retry_count >= self.max_batch_retries:
                                if logger:
                                    logger.error(f"Batch {batch_num} failed after {self.max_batch_retries} retries - HTTP {r.status_code}")
                                else:
                                    print(f"[ERROR] Batch {batch_num} failed after {self.max_batch_retries} retries - HTTP {r.status_code}")
                                # Process partial results if available
                                try:
                                    results = r.json()
                                except:
                                    results = [{"code": r.status_code, "body": "HTTP Error"}] * len(batch)
                            else:
                                continue
                        else:
                            # Check for rate limit errors in batch response
                            if r.status_code == 400:
                                try:
                                    error_data = r.json()
                                    error_info = error_data.get('error', {})
                                    error_code = error_info.get('code')

                                    if error_code in {4, 17, 32, 613}:
                                        batch_retry_count += 1
                                        if batch_retry_count >= self.max_batch_retries:
                                            if logger:
                                                logger.error(f"Batch {batch_num} failed after {self.max_batch_retries} retries - Rate limit error {error_code}")
                                            else:
                                                print(f"[ERROR] Batch {batch_num} failed after {self.max_batch_retries} retries - Rate limit error {error_code}")
                                            results = [{"code": 429, "body": f"Rate limit error {error_code}"}] * len(batch)
                                        else:
                                            self.handle_rate_limit_error(error_code, error_info.get('message', ''))
                                            continue
                                    else:
                                        r.raise_for_status()
                                        results = r.json()
                                except (ValueError, KeyError):
                                    r.raise_for_status()
                            else:
                                r.raise_for_status()
                                results = r.json()

                except requests.exceptions.Timeout:
                    batch_retry_count += 1
                    if batch_retry_count >= self.max_batch_retries:
                        if logger:
                            logger.error(f"Batch {batch_num} timed out after {self.max_batch_retries} retries")
                        else:
                            print(f"[ERROR] Batch {batch_num} timed out after {self.max_batch_retries} retries")
                        # Create timeout results for all items in batch
                        results = [{"code": 408, "body": "Request timeout"}] * len(batch)
                    else:
                        continue

                except requests.exceptions.RequestException as e:
                    batch_retry_count += 1
                    if batch_retry_count >= self.max_batch_retries:
                        if logger:
                            logger.error(f"Batch {batch_num} failed with network error after {self.max_batch_retries} retries: {str(e)}")
                        else:
                            print(f"[ERROR] Batch {batch_num} failed with network error after {self.max_batch_retries} retries: {str(e)}")
                        # Create error results for all items in batch
                        results = [{"code": 500, "body": f"Network error: {str(e)}"}] * len(batch)
                    else:
                        continue

            # Process results
            batch_success_count = 0
            batch_failed_posts = []

            for (pid, ctime, msg, link), res in zip(chunk, results):
                code = res.get("code", 0)
                body = res.get("body", "")

                # Check for specific Facebook API errors that might be retriable
                if isinstance(body, dict):
                    error_code = body.get("error", {}).get("code")
                    error_message = body.get("error", {}).get("message", "")

                    # Handle specific error codes
                    if error_code == 960:  # Request aborted/timeout
                        if logger:
                            logger.warning(f"Post {pid} failed due to timeout (error 960): {error_message}")
                        else:
                            print(f"[WARN] Post {pid} failed due to timeout (error 960): {error_message}")
                        # Could add individual retry logic here if needed
                    elif error_code == 1:  # API error
                        if logger:
                            logger.warning(f"Post {pid} failed due to API error (error 1): {error_message}")
                        else:
                            print(f"[WARN] Post {pid} failed due to API error (error 1): {error_message}")

                ok = 200 <= code < 300
                if ok:
                    deleted += 1
                    batch_success_count += 1
                    if logger:
                        logger.post_processed(pid, f"deleted in batch {batch_num}", True)
                    else:
                        print(f"✅ {pid} | {ctime}")
                else:
                    batch_failed_posts.append(pid)
                    if logger:
                        logger.error(f"Batch deletion failed for {pid}: HTTP {code} | {body}")
                    else:
                        print(f"❌ {pid} | HTTP {code} | {body}")

            # Log batch summary
            if logger:
                if batch_failed_posts:
                    logger.warning(f"Batch {batch_num} completed: {batch_success_count}/{len(batch)} successful. Failed posts: {batch_failed_posts}")
                else:
                    logger.info(f"Batch {batch_num} completed successfully: {batch_success_count}/{len(batch)} posts")

            if logger:
                logger.batch_progress(i + len(chunk), total, batch_size)

            # Add delay between batches (except for the last batch)
            if i + len(chunk) < total:
                if self.batch_delay > 0:
                    if logger:
                        logger.debug(f"Pausing {self.batch_delay}s before next batch...")
                    else:
                        print(f"[DEBUG] Pausing {self.batch_delay}s before next batch...")
                time.sleep(self.batch_delay)  # Configurable pause between batches
        return deleted, total

    def delete_real(self, post_id, retry_count=3):
        """
        Immediately delete a single post without any dry run checks.
        This is a direct deletion function with enhanced error handling.

        Args:
            post_id (str): The Facebook post ID to delete
            retry_count (int): Number of retry attempts on failure (default: 3)

        Returns:
            dict: {
                'success': bool,  # True if deletion succeeded
                'post_id': str,   # The post ID that was attempted
                'message': str,   # Success or error message
                'attempts': int   # Number of attempts made
            }
        """
        attempts = 0
        last_error = None

        if logger:
            logger.info(f"Starting real deletion of post {post_id}")
        else:
            print(f"[INFO] Starting real deletion of post {post_id}")

        for attempt in range(retry_count):
            attempts += 1
            try:
                if logger:
                    logger.debug(f"Attempt {attempt}/{retry_count} to delete post {post_id}")

                r = self.make_request_with_rate_limit('DELETE', f"{self.base_url}/{post_id}", timeout=60)

                if r.status_code == 200:
                    success_msg = f"Post {post_id} deleted successfully"
                    if logger:
                        logger.info(success_msg)
                    else:
                        print(f"[SUCCESS] {success_msg}")
                    return {
                        'success': True,
                        'post_id': post_id,
                        'message': success_msg,
                        'attempts': attempts
                    }

                # Handle server errors with retry
                if r.status_code >= 500:
                    last_error = f"Server error {r.status_code}"
                    if attempt < retry_count - 1:
                        sleep_time = (2 ** attempt) + random.random()
                        if logger:
                            logger.warning(f"Server error {r.status_code}, retrying in {sleep_time:.2f}s...")
                        else:
                            print(f"[WARN] Server error {r.status_code}, retrying in {sleep_time:.2f}s...")
                        time.sleep(sleep_time)
                        continue

                # Handle other HTTP errors
                try:
                    error_body = r.json()
                    error_info = error_body.get('error', {})
                    error_code = error_info.get('code', 'unknown')
                    error_message = error_info.get('message', 'No message')
                    last_error = f"HTTP {r.status_code} (Error {error_code}): {error_message}"

                    # Check for specific Facebook API errors that might be retryable
                    if error_code == 1 and attempt < retry_count - 1:  # General API error
                        sleep_time = (2 ** attempt) + random.random()
                        if logger:
                            logger.warning(f"API error {error_code}, retrying in {sleep_time:.2f}s: {error_message}")
                        else:
                            print(f"[WARN] API error {error_code}, retrying in {sleep_time:.2f}s: {error_message}")
                        time.sleep(sleep_time)
                        continue

                except (ValueError, KeyError):
                    last_error = f"HTTP {r.status_code}: {r.text[:200]}"

                # If we get here, it's a non-retryable error
                break

            except requests.exceptions.Timeout:
                last_error = "Request timeout"
                if attempt < retry_count - 1:
                    sleep_time = (2 ** attempt) + random.random()
                    if logger:
                        logger.warning(f"Timeout on attempt {attempt}, retrying in {sleep_time:.2f}s...")
                    else:
                        print(f"[WARN] Timeout on attempt {attempt}, retrying in {sleep_time:.2f}s...")
                    time.sleep(sleep_time)
                    continue
                break

            except requests.exceptions.RequestException as e:
                last_error = f"Network error: {str(e)}"
                if attempt < retry_count - 1:
                    sleep_time = (2 ** attempt) + random.random()
                    if logger:
                        logger.warning(f"Network error on attempt {attempt}, retrying in {sleep_time:.2f}s: {str(e)}")
                    else:
                        print(f"[WARN] Network error on attempt {attempt}, retrying in {sleep_time:.2f}s: {str(e)}")
                    time.sleep(sleep_time)
                    continue
                break

        # All attempts failed
        error_msg = f"Failed to delete post {post_id} after {attempts} attempts: {last_error}"
        if logger:
            logger.error(error_msg)
        else:
            print(f"[ERROR] {error_msg}")

        return {
            'success': False,
            'post_id': post_id,
            'message': error_msg,
            'attempts': attempts
        }

    def get_videos(self, limit=100, next_url=None, since=None, until=None):
        """Fetch videos from the Facebook Page with optional date filtering"""
        if logger:
            logger.info("Fetching videos from page")
        else:
            print("[INFO] Fetching videos from page")

        if next_url:
            # Parse next URL for pagination
            parts = next_url.split("?", 1)
            base = parts[0]
            params = {"limit": limit, "fields": "id,title,description,created_time,permalink_url,length,format"}
            if len(parts) == 2:
                qs = dict(x.split("=", 1) for x in parts[1].split("&") if "=" in x)
                if "after" in qs:
                    params["after"] = qs["after"]
        else:
            base = f"{self.base_url}/{self.page_id}/videos"
            params = {
                "limit": limit,
                "fields": "id,title,description,created_time,permalink_url,length,format"
            }
            # Add date filtering parameters
            if since:
                params["since"] = since
            if until:
                params["until"] = until

        if logger:
            logger.api_request(base, params)
        else:
            print(f"[DEBUG] Requesting videos: {base} with params: {params}")

        try:
            response = self.make_request_with_rate_limit('GET', base, params=params, timeout=60)

            if response.status_code == 200:
                if logger:
                    logger.api_response(response.status_code, len(response.content))

                data = response.json()
                videos = data.get("data", [])
                paging = data.get("paging", {})
                next_url = paging.get("next")

                if logger:
                    logger.info(f"Fetched {len(videos)} videos")
                else:
                    print(f"[INFO] Fetched {len(videos)} videos")

                return videos, next_url
            else:
                error_msg = f"Failed to fetch videos: HTTP {response.status_code}"
                try:
                    error_data = response.json()
                    error_msg += f" - {error_data.get('error', {}).get('message', 'Unknown error')}"
                except:
                    error_msg += f" - {response.text[:200]}"

                if logger:
                    logger.error(error_msg)
                else:
                    print(f"[ERROR] {error_msg}")

                return [], None

        except Exception as e:
            error_msg = f"Exception fetching videos: {str(e)}"
            if logger:
                logger.error(error_msg)
            else:
                print(f"[ERROR] {error_msg}")
            return [], None

    def get_video_reels(self, limit=100, next_url=None, since=None, until=None):
        """Fetch video reels from the Facebook Page with optional date filtering"""
        if logger:
            logger.info("Fetching video reels from page")
        else:
            print("[INFO] Fetching video reels from page")

        if next_url:
            # Parse next URL for pagination
            parts = next_url.split("?", 1)
            base = parts[0]
            params = {"limit": limit, "fields": "id,title,description,created_time,permalink_url,length"}
            if len(parts) == 2:
                qs = dict(x.split("=", 1) for x in parts[1].split("&") if "=" in x)
                if "after" in qs:
                    params["after"] = qs["after"]
        else:
            base = f"{self.base_url}/{self.page_id}/video_reels"
            params = {
                "limit": limit,
                "fields": "id,title,description,created_time,permalink_url,length"
            }
            # Add date filtering parameters
            if since:
                params["since"] = since
            if until:
                params["until"] = until

        if logger:
            logger.api_request(base, params)
        else:
            print(f"[DEBUG] Requesting video reels: {base} with params: {params}")

        try:
            response = self.make_request_with_rate_limit('GET', base, params=params, timeout=60)

            if response.status_code == 200:
                if logger:
                    logger.api_response(response.status_code, len(response.content))

                data = response.json()
                reels = data.get("data", [])
                paging = data.get("paging", {})
                next_url = paging.get("next")

                if logger:
                    logger.info(f"Fetched {len(reels)} video reels")
                else:
                    print(f"[INFO] Fetched {len(reels)} video reels")

                return reels, next_url
            else:
                error_msg = f"Failed to fetch video reels: HTTP {response.status_code}"
                try:
                    error_data = response.json()
                    error_msg += f" - {error_data.get('error', {}).get('message', 'Unknown error')}"
                except:
                    error_msg += f" - {response.text[:200]}"

                if logger:
                    logger.error(error_msg)
                else:
                    print(f"[ERROR] {error_msg}")

                return [], None

        except Exception as e:
            error_msg = f"Exception fetching video reels: {str(e)}"
            if logger:
                logger.error(error_msg)
            else:
                print(f"[ERROR] {error_msg}")
            return [], None


def delete_real(post_id, page_access_token=None, page_id=None, graph_version="v19.0", retry_count=3):
    """
    Standalone function to immediately delete a Facebook post.
    This is a convenience function that creates an API client instance and deletes the post.

    Args:
        post_id (str): The Facebook post ID to delete
        page_access_token (str, optional): Facebook Page access token. If not provided,
                                         will use PAGE_ACCESS_TOKEN environment variable
        page_id (str, optional): Facebook Page ID. If not provided, will use PAGE_ID environment variable
        graph_version (str): Facebook Graph API version (default: "v19.0")
        retry_count (int): Number of retry attempts on failure (default: 3)

    Returns:
        dict: {
            'success': bool,  # True if deletion succeeded
            'post_id': str,   # The post ID that was attempted
            'message': str,   # Success or error message
            'attempts': int   # Number of attempts made
        }

    Usage Examples:
        # Using environment variables
        result = delete_real("123456789_987654321")

        # Using explicit parameters
        result = delete_real("123456789_987654321",
                           page_access_token="your_token",
                           page_id="your_page_id")

        # With custom retry count
        result = delete_real("123456789_987654321", retry_count=5)

        if result['success']:
            print(f"Successfully deleted post: {result['post_id']}")
        else:
            print(f"Failed to delete post: {result['message']}")
    """
    # Temporarily set environment variables if provided
    original_token = os.environ.get("PAGE_ACCESS_TOKEN")
    original_page_id = os.environ.get("PAGE_ID")
    original_graph_version = os.environ.get("GRAPH_VERSION")

    try:
        if page_access_token:
            os.environ["PAGE_ACCESS_TOKEN"] = page_access_token
        if page_id:
            os.environ["PAGE_ID"] = page_id
        if graph_version:
            os.environ["GRAPH_VERSION"] = graph_version

        # Create API client and delete the post
        client = FacebookAPIClient()
        return client.delete_real(post_id, retry_count)

    finally:
        # Restore original environment variables
        if original_token is not None:
            os.environ["PAGE_ACCESS_TOKEN"] = original_token
        elif "PAGE_ACCESS_TOKEN" in os.environ:
            del os.environ["PAGE_ACCESS_TOKEN"]

        if original_page_id is not None:
            os.environ["PAGE_ID"] = original_page_id
        elif "PAGE_ID" in os.environ:
            del os.environ["PAGE_ID"]

        if original_graph_version is not None:
            os.environ["GRAPH_VERSION"] = original_graph_version
        elif "GRAPH_VERSION" in os.environ:
            del os.environ["GRAPH_VERSION"]


class ContentTypeManager:
    """Manages different content types for deletion operations"""

    @staticmethod
    def get_deletion_type():
        """Get the deletion type from environment variable"""
        return os.getenv("DELETE_TYPE", "posts").lower()

    @staticmethod
    def parse_deletion_types(deletion_type_str):
        """Parse deletion type string into list of types"""
        if not deletion_type_str:
            return ["posts"]

        types = [t.strip().lower() for t in deletion_type_str.split(",")]
        valid_types = {"posts", "videos", "reels", "all", "real"}

        # Handle "all" and "real" as special cases
        if "all" in types:
            return ["posts", "videos", "reels"]
        elif "real" in types:
            return ["posts", "videos", "reels"]

        # Filter valid types
        return [t for t in types if t in valid_types]

    @staticmethod
    def get_content_types():
        """Get the list of content types to delete based on DELETE_TYPE env var"""
        deletion_type = ContentTypeManager.get_deletion_type()
        return ContentTypeManager.parse_deletion_types(deletion_type)

    @staticmethod
    def is_real_deletion():
        """Check if this is a real deletion (not dry run)"""
        return os.getenv("DRY_RUN", "true").lower() == "false"


def get_videos_list(api_client, limit=100, check_shutdown=None, since=None, until=None):
    """
    Get a complete list of videos from the Facebook Page

    Args:
        api_client: FacebookAPIClient instance
        limit: Number of videos per request (default: 100)
        check_shutdown: Optional function to check for shutdown requests
        since: Optional date filter for videos created after this date
        until: Optional date filter for videos created before this date

    Returns:
        list: Complete list of videos with metadata
    """
    all_videos = []
    next_url = None
    page_count = 0

    if logger:
        logger.info("Starting to fetch all videos from page")
    else:
        print("[INFO] Starting to fetch all videos from page")

    while True:
        if check_shutdown and check_shutdown():
            if logger:
                logger.warning("Video fetching interrupted by shutdown request")
            else:
                print("\n[INFO] Video fetching interrupted by shutdown request")
            break

        videos, next_url = api_client.get_videos(limit=limit, next_url=next_url, since=since, until=until)
        if not videos:
            break

        page_count += 1
        for video in videos:
            video_info = {
                'id': video['id'],
                'title': video.get('title', 'No title'),
                'description': (video.get('description', '')[:100] + '...'
                              if len(video.get('description', '')) > 100
                              else video.get('description', '')),
                'created_time': video.get('created_time'),
                'permalink_url': video.get('permalink_url', ''),
                'length': video.get('length', 0),
                'type': 'video'
            }
            all_videos.append(video_info)

        if logger:
            logger.debug(f"Collected {len(videos)} videos from page {page_count}")

        if not next_url:
            break

        # Rate limiting between requests
        time.sleep(0.3)

    if logger:
        logger.info(f"Collected {len(all_videos)} videos total from {page_count} pages")
    else:
        print(f"[INFO] Collected {len(all_videos)} videos total from {page_count} pages")

    return all_videos


def get_video_reels_list(api_client, limit=100, check_shutdown=None, since=None, until=None):
    """
    Get a complete list of video reels from the Facebook Page

    Args:
        api_client: FacebookAPIClient instance
        limit: Number of reels per request (default: 100)
        check_shutdown: Optional function to check for shutdown requests
        since: Optional date filter for reels created after this date
        until: Optional date filter for reels created before this date

    Returns:
        list: Complete list of video reels with metadata
    """
    all_reels = []
    next_url = None
    page_count = 0

    if logger:
        logger.info("Starting to fetch all video reels from page")
    else:
        print("[INFO] Starting to fetch all video reels from page")

    while True:
        if check_shutdown and check_shutdown():
            if logger:
                logger.warning("Video reels fetching interrupted by shutdown request")
            else:
                print("\n[INFO] Video reels fetching interrupted by shutdown request")
            break

        reels, next_url = api_client.get_video_reels(limit=limit, next_url=next_url, since=since, until=until)
        if not reels:
            break

        page_count += 1
        for reel in reels:
            reel_info = {
                'id': reel['id'],
                'title': reel.get('title', 'No title'),
                'description': (reel.get('description', '')[:100] + '...'
                              if len(reel.get('description', '')) > 100
                              else reel.get('description', '')),
                'created_time': reel.get('created_time'),
                'permalink_url': reel.get('permalink_url', ''),
                'length': reel.get('length', 0),
                'type': 'reel'
            }
            all_reels.append(reel_info)

        if logger:
            logger.debug(f"Collected {len(reels)} video reels from page {page_count}")

        if not next_url:
            break

        # Rate limiting between requests
        time.sleep(0.3)

    if logger:
        logger.info(f"Collected {len(all_reels)} video reels total from {page_count} pages")
    else:
        print(f"[INFO] Collected {len(all_reels)} video reels total from {page_count} pages")

    return all_reels


def get_all_video_content(api_client, limit=100, check_shutdown=None, since=None, until=None):
    """
    Get a complete list of all video content (videos + reels) from the Facebook Page

    Args:
        api_client: FacebookAPIClient instance
        limit: Number of items per request (default: 100)
        check_shutdown: Optional function to check for shutdown requests
        since: Optional date filter for content created after this date
        until: Optional date filter for content created before this date

    Returns:
        list: Complete list of all video content with metadata
    """
    all_content = []

    # Get videos
    videos = get_videos_list(api_client, limit=limit, check_shutdown=check_shutdown, since=since, until=until)
    all_content.extend(videos)

    # Get video reels
    reels = get_video_reels_list(api_client, limit=limit, check_shutdown=check_shutdown, since=since, until=until)
    all_content.extend(reels)

    # Sort by creation time (newest first)
    all_content.sort(key=lambda x: x.get('created_time', ''), reverse=True)

    if logger:
        logger.info(f"Collected {len(all_content)} total video content items ({len(videos)} videos + {len(reels)} reels)")
    else:
        print(f"[INFO] Collected {len(all_content)} total video content items ({len(videos)} videos + {len(reels)} reels)")

    return all_content


class DateFilter:
    @staticmethod
    def parse_env_cutoff() -> datetime | None:
        """Parse CUTOFF_BEFORE environment variable"""
        raw = os.getenv("CUTOFF_BEFORE")
        if not raw:
            return None
        s = raw.strip()
        if len(s) == 10:  # YYYY-MM-DD
            s += "T00:00:00"
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt

    @staticmethod
    def parse_env_since() -> datetime | None:
        """Parse SINCE environment variable"""
        raw = os.getenv("SINCE")
        if not raw:
            return None
        s = raw.strip()
        if len(s) == 10:  # YYYY-MM-DD
            s += "T00:00:00"
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt

    @staticmethod
    def parse_iso_fb(ts: str) -> datetime:
        """Parse Facebook timestamp format"""
        ts = ts.replace("+0000", "+00:00")
        dt = datetime.fromisoformat(ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt

    @staticmethod
    def get_since_param() -> str | None:
        """Get SINCE parameter in Facebook API format (YYYY-MM-DD)"""
        since_dt = DateFilter.parse_env_since()
        if since_dt is None:
            return None
        return since_dt.strftime("%Y-%m-%d")

    @staticmethod
    def get_until_param() -> str | None:
        """Get CUTOFF_BEFORE parameter in Facebook API format (YYYY-MM-DD)"""
        cutoff_dt = DateFilter.parse_env_cutoff()
        if cutoff_dt is None:
            return None
        return cutoff_dt.strftime("%Y-%m-%d")

    @classmethod
    def should_delete(cls, post):
        """Determine if a post should be deleted based on date filters"""
        created = cls.parse_iso_fb(post["created_time"])

        cutoff_dt = cls.parse_env_cutoff()
        since_dt = cls.parse_env_since()

        # Check CUTOFF_BEFORE (delete posts created before this date)
        if cutoff_dt is not None and created >= cutoff_dt:
            return False

        # Check SINCE (delete posts created after this date)
        if since_dt is not None and created <= since_dt:
            return False

        # If no filters are set, delete all posts
        if cutoff_dt is None and since_dt is None:
            return True

        # Delete if it passes all filter checks
        return True

    @classmethod
    def collect_post_ids(cls, api_client, check_shutdown=None):
        """Collect IDs (and metadata for logging) across all pages"""
        ids = []
        next_url = None

        # Get date parameters from environment
        since = cls.get_since_param()
        until = cls.get_until_param()

        if logger:
            logger.info(f"Using date range: since={since}, until={until}")
        else:
            print(f"[INFO] Using date range: since={since}, until={until}")

        while True:
            if check_shutdown and check_shutdown():
                if logger:
                    logger.warning("Post collection interrupted by shutdown request")
                else:
                    print("\n[INFO] Post collection interrupted by shutdown request")
                break

            posts, next_url = api_client.list_posts_page(next_url, since=since, until=until)
            if not posts:
                break
            for p in posts:
                if check_shutdown and check_shutdown():
                    if logger:
                        logger.warning("Post collection interrupted by shutdown request")
                    else:
                        print("\n[INFO] Post collection interrupted by shutdown request")
                    break
                # Since we're using API-level filtering, we should accept all posts
                ids.append((p["id"], p.get("created_time"), (p.get("message") or "").strip(), p.get("permalink_url", "")))
                if logger:
                    logger.debug(f"Collected post: {p['id']} | {p.get('created_time')}")

            if (check_shutdown and check_shutdown()) or not next_url:
                break
            time.sleep(0.3)

        if logger:
            logger.info(f"Collected {len(ids)} posts total")
        return ids

    @classmethod
    def find_latest_post_date(cls, api_client, check_shutdown=None):
        """Find the most recent post date from the page"""
        latest_date = None
        next_url = None
        post_count = 0

        if logger:
            logger.info("Scanning posts to find latest date...")
        else:
            print("[INFO] Scanning posts to find latest date...")

        while True:
            if check_shutdown and check_shutdown():
                if logger:
                    logger.warning("Latest post search interrupted by shutdown request")
                else:
                    print("\n[INFO] Latest post search interrupted by shutdown request")
                break

            posts, next_url = api_client.list_posts_page(next_url)
            if not posts:
                break

            for p in posts:
                if check_shutdown and check_shutdown():
                    if logger:
                        logger.warning("Latest post search interrupted by shutdown request")
                    else:
                        print("\n[INFO] Latest post search interrupted by shutdown request")
                    break
                post_count += 1
                created = cls.parse_iso_fb(p["created_time"])

                if latest_date is None or created > latest_date:
                    latest_date = created
                    if logger:
                        logger.info(f"New latest date found: {created} | Post ID: {p['id']}")
                    else:
                        print(f"[INFO] New latest date found: {created} | Post ID: {p['id']}")

            if (check_shutdown and check_shutdown()) or not next_url:
                break
            time.sleep(0.3)

        if logger:
            logger.info(f"Scanned {post_count} posts total")
        else:
            print(f"[INFO] Scanned {post_count} posts total")
        return latest_date