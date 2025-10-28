import os
import time
import signal
import sys
from datetime import datetime
from dotenv import load_dotenv
import requests
from helper import FacebookAPIClient, DateFilter, ContentTypeManager, get_videos_list, get_video_reels_list, get_all_video_content
from logger import logger

load_dotenv()

# Configuration
DRY_RUN = os.getenv("DRY_RUN", "false").lower() == "true"
BULK_DELETE = os.getenv("BULK_DELETE", "true").lower() == "true"
BATCH_SIZE = min(50, max(1, int(os.getenv("BATCH_SIZE", "50"))))  # Graph max 50
CUTOFF_BEFORE = os.getenv("CUTOFF_BEFORE")  # For display purposes only
SINCE = os.getenv("SINCE")  # For display purposes only
FIND_LATEST = os.getenv("FIND_LATEST", "false").lower() == "true"  # New mode to find latest post date

# Content type configuration
DELETE_TYPE = ContentTypeManager.get_deletion_type()
CONTENT_TYPES = ContentTypeManager.get_content_types()

# Initialize API client
api_client = FacebookAPIClient()

# Global flag for graceful shutdown
shutdown_requested = False

def signal_handler(signum, frame):
    """Handle Ctrl+C gracefully"""
    global shutdown_requested
    if shutdown_requested:
        if logger:
            logger.critical("Force exit requested")
        else:
            print("\n[FATAL] Force exit requested")
        sys.exit(1)

    if logger:
        logger.shutdown_info("user_request")
    else:
        print("\n[INFO] Shutdown requested. Press Ctrl+C again to force exit.")
    shutdown_requested = True

def log_elapsed_time(start_time, operation: str):
    """Log elapsed time using logger if available, otherwise print"""
    elapsed = datetime.now() - start_time
    seconds = elapsed.total_seconds()

    if logger:
        logger.timer_end(operation, seconds)
    else:
        if seconds < 60:
            print(f"⏱️  Total time: {seconds:.1f} seconds")
        elif seconds < 3600:
            minutes = seconds / 60
            print(f"⏱️  Total time: {minutes:.1f} minutes")
        else:
            hours = seconds / 3600
            minutes = (seconds % 3600) / 60
            print(f"⏱️  Total time: {hours:.1f} hours, {minutes:.1f} minutes")

def collect_videos(check_shutdown=None):
    """Collect all videos from the page with date filtering"""
    if logger:
        logger.info("Starting video collection phase")
    else:
        print("[INFO] Starting video collection phase")

    # Get date parameters for API-level filtering
    since_param = DateFilter.get_since_param()
    until_param = DateFilter.get_until_param()

    if logger and (since_param or until_param):
        logger.info(f"Video collection with date filtering (since={since_param}, until={until_param})")
    elif since_param or until_param:
        print(f"[INFO] Video collection with date filtering (since={since_param}, until={until_param})")

    videos = get_videos_list(api_client, check_shutdown=check_shutdown, since=since_param, until=until_param)
    return videos

def collect_video_reels(check_shutdown=None):
    """Collect all video reels from the page with date filtering"""
    if logger:
        logger.info("Starting video reels collection phase")
    else:
        print("[INFO] Starting video reels collection phase")

    # Get date parameters for API-level filtering
    since_param = DateFilter.get_since_param()
    until_param = DateFilter.get_until_param()

    if logger and (since_param or until_param):
        logger.info(f"Video reels collection with date filtering (since={since_param}, until={until_param})")
    elif since_param or until_param:
        print(f"[INFO] Video reels collection with date filtering (since={since_param}, until={until_param})")

    reels = get_video_reels_list(api_client, check_shutdown=check_shutdown, since=since_param, until=until_param)
    return reels

def collect_all_video_content(check_shutdown=None):
    """Collect all video content (videos and reels) from the page with date filtering"""
    if logger:
        logger.info("Starting all video content collection phase")
    else:
        print("[INFO] Starting all video content collection phase")

    # Get date parameters for API-level filtering
    since_param = DateFilter.get_since_param()
    until_param = DateFilter.get_until_param()

    if logger and (since_param or until_param):
        logger.info(f"All video content collection with date filtering (since={since_param}, until={until_param})")
    elif since_param or until_param:
        print(f"[INFO] All video content collection with date filtering (since={since_param}, until={until_param})")

    all_content = get_all_video_content(api_client, check_shutdown=check_shutdown, since=since_param, until=until_param)
    return all_content

def delete_video_content(items, batch_size=25):
    """Delete video content items (videos or reels) using bulk deletion"""
    total = len(items)
    deleted = 0
    failed = 0

    if logger:
        logger.info(f"Starting video content bulk deletion: {total} items (DRY_RUN: {DRY_RUN})")
    else:
        print(f"[INFO] Starting video content bulk deletion: {total} items (DRY_RUN: {DRY_RUN})")

    # Convert video items to the format expected by bulk_delete
    video_tuples = []
    for item in items:
        # Format: (id, created_time, message, link)
        video_id = item['id']
        created_time = item.get('created_time', '')
        message = item.get('title', 'No title') + f" (Length: {item.get('length', 0)}s)"
        link = item.get('permalink_url', '')
        video_tuples.append((video_id, created_time, message, link))

    if logger:
        logger.info(f"Converted {len(video_tuples)} video items for bulk processing")
    else:
        print(f"[INFO] Converted {len(video_tuples)} video items for bulk processing")

    # Use the existing bulk_delete function
    deleted, total = api_client.bulk_delete(video_tuples, batch_size, DRY_RUN, check_shutdown=lambda: shutdown_requested)

    if shutdown_requested:
        if logger:
            logger.warning("Video bulk deletion interrupted by user")
        else:
            print("\n[INFO] Video bulk deletion interrupted by user")
        return deleted, total - deleted, total

    return deleted, total - deleted, total

def main():
    start_time = datetime.now()

    if logger:
        logger.timer_start("Facebook Post Deletion Operation")

    # Special mode: Find latest post date
    if FIND_LATEST:
        if logger:
            logger.info(f"Finding latest post date for page {api_client.page_id}")
            logger.info(f"Mode: FIND_LATEST | PAGE_LIST_LIMIT={api_client.list_limit}")
            logger.info("Press Ctrl+C to stop gracefully")
        else:
            print(f"Finding latest post date for page {api_client.page_id}")
            print(f"Mode: FIND_LATEST | PAGE_LIST_LIMIT={api_client.list_limit}")
            print("Press Ctrl+C to stop gracefully")

        latest_date = DateFilter.find_latest_post_date(api_client, check_shutdown=lambda: shutdown_requested)

        if shutdown_requested:
            if logger:
                logger.warning("Latest post search interrupted by user")
            else:
                print("\n[INFO] Latest post search interrupted by user")
            log_elapsed_time(start_time, "Find Latest Post")
            return

        if latest_date:
            if logger:
                logger.info("Latest post date found successfully")
                logger.info(f"Latest post created: {latest_date}")
                logger.info(f"Latest post (ISO format): {latest_date.isoformat()}")
            else:
                print(f"\n------ Latest Post Date ------")
                print(f"Latest post created: {latest_date}")
                print(f"Latest post (ISO format): {latest_date.isoformat()}")

            # Show what CUTOFF_BEFORE would be to exclude this post
            cutoff_suggestion = latest_date.strftime("%Y-%m-%dT%H:%M:%S+00:00")
            if logger:
                logger.info(f"Suggested CUTOFF_BEFORE to exclude this post: {cutoff_suggestion}")
            else:
                print(f"Suggested CUTOFF_BEFORE to exclude this post: {cutoff_suggestion}")
        else:
            if logger:
                logger.info("No posts found on this page")
            else:
                print("No posts found on this page.")

        log_elapsed_time(start_time, "Find Latest Post")
        return

    operation_type = f"{'DRY RUN' if DRY_RUN else 'DELETE RUN'}"

    # Determine content type description
    content_desc = ", ".join(CONTENT_TYPES).upper()
    if len(CONTENT_TYPES) > 1:
        content_desc = f"MULTIPLE TYPES ({content_desc})"

    if logger:
        logger.info(f"Starting {operation_type} on page {api_client.page_id}")
        logger.info(f"Content types: {content_desc}")
        logger.info(f"DELETE_TYPE setting: {DELETE_TYPE}")
        if CUTOFF_BEFORE:
            logger.info(f"Only deleting content created BEFORE {CUTOFF_BEFORE}")
        if SINCE:
            logger.info(f"Only deleting content created AFTER {SINCE}")
        if not CUTOFF_BEFORE and not SINCE:
            logger.info("Deleting ALL content (no date filters set)")
        logger.info(f"Mode: {'BULK' if BULK_DELETE else 'SEQUENTIAL'} | PAGE_LIST_LIMIT={api_client.list_limit} | BATCH_SIZE={BATCH_SIZE}")
        logger.info("Press Ctrl+C to stop gracefully")
    else:
        print(f"Starting {operation_type} on page {api_client.page_id}")
        print(f"Content types: {content_desc}")
        print(f"DELETE_TYPE setting: {DELETE_TYPE}")
        if CUTOFF_BEFORE:
            print(f"Only deleting content created BEFORE {CUTOFF_BEFORE}")
        if SINCE:
            print(f"Only deleting content created AFTER {SINCE}")
        if not CUTOFF_BEFORE and not SINCE:
            print("Deleting ALL content (no date filters set)")
        print(f"Mode: {'BULK' if BULK_DELETE else 'SEQUENTIAL'} | PAGE_LIST_LIMIT={api_client.list_limit} | BATCH_SIZE={BATCH_SIZE}")
        print("Press Ctrl+C to stop gracefully")

    # Handle different content types
    total_deleted = 0
    total_failed = 0
    total_items = 0

    # Collect and delete posts
    if "posts" in CONTENT_TYPES:
        if logger:
            logger.info("Processing POSTS content")
        else:
            print("[INFO] Processing POSTS content")

        if BULK_DELETE:
            if logger:
                logger.info("Starting bulk post collection phase")
            ids_with_meta = DateFilter.collect_post_ids(api_client, check_shutdown=lambda: shutdown_requested)

            if shutdown_requested:
                if logger:
                    logger.warning("Post collection interrupted by user")
                else:
                    print("\n[INFO] Post collection interrupted by user")
                log_elapsed_time(start_time, f"{operation_type} (BULK - interrupted)")
                return

            if logger:
                logger.info("Starting bulk post deletion phase")
            deleted, total = api_client.bulk_delete(ids_with_meta, BATCH_SIZE, DRY_RUN, check_shutdown=lambda: shutdown_requested)

            if shutdown_requested:
                if logger:
                    logger.warning("Bulk post deletion interrupted by user")
                else:
                    print("\n[INFO] Bulk post deletion interrupted by user")
                log_elapsed_time(start_time, f"{operation_type} (BULK - interrupted)")
                return

            total_deleted += deleted if not DRY_RUN else 0
            total_items += total
        else:
            # Sequential mode for posts
            sequential_total = 0
            sequential_deleted = 0
            next_url = None

            # Get date parameters for API-level filtering
            since_param = DateFilter.get_since_param()
            until_param = DateFilter.get_until_param()

            if logger:
                logger.info(f"Starting sequential post deletion (since={since_param}, until={until_param})")
            else:
                print(f"[INFO] Starting sequential post deletion (since={since_param}, until={until_param})")

            while True:
                if shutdown_requested:
                    if logger:
                        logger.warning("Sequential post deletion interrupted by user")
                    else:
                        print("\n[INFO] Sequential post deletion interrupted by user")
                    break

                posts, next_url = api_client.list_posts_page(next_url, since=since_param, until=until_param)
                if not posts:
                    break

                for p in posts:
                    if shutdown_requested:
                        if logger:
                            logger.warning("Sequential post deletion interrupted by user")
                        else:
                            print("\n[INFO] Sequential post deletion interrupted by user")
                        break

                    pid = p["id"]
                    msg = (p.get("message", "")).replace("\n", " ")
                    ctime = p.get("created_time")
                    sequential_total += 1

                    if DRY_RUN:
                        if logger:
                            logger.debug(f"[DRY] | {ctime} | {msg[:80]}")
                        else:
                            print(f"[DRY]  | {ctime} | {msg[:80]}")
                        continue

                    ok = api_client.delete_post(pid)
                    if ok:
                        sequential_deleted += 1
                        if logger:
                            logger.post_processed(pid, f"deleted (created {ctime})", True)
                        else:
                            print(f"[OK]   {pid} deleted (created {ctime})")
                    else:
                        if logger:
                            logger.post_processed(pid, f"deletion failed (created {ctime})", False)

                if shutdown_requested or not next_url:
                    break
                time.sleep(0.5)

            total_deleted += sequential_deleted
            total_items += sequential_total

    # Collect and delete videos
    if "videos" in CONTENT_TYPES:
        if logger:
            logger.info("Processing VIDEOS content")
        else:
            print("[INFO] Processing VIDEOS content")

        videos = collect_videos(check_shutdown=lambda: shutdown_requested)
        if shutdown_requested:
            if logger:
                logger.warning("Video collection interrupted by user")
            else:
                print("\n[INFO] Video collection interrupted by user")
            log_elapsed_time(start_time, f"{operation_type} (interrupted)")
            return

        deleted, failed, total = delete_video_content(videos, batch_size=BATCH_SIZE)
        total_deleted += deleted
        total_failed += failed
        total_items += total

    # Collect and delete video reels
    if "reels" in CONTENT_TYPES:
        if logger:
            logger.info("Processing REELS content")
        else:
            print("[INFO] Processing REELS content")

        reels = collect_video_reels(check_shutdown=lambda: shutdown_requested)
        if shutdown_requested:
            if logger:
                logger.warning("Video reels collection interrupted by user")
            else:
                print("\n[INFO] Video reels collection interrupted by user")
            log_elapsed_time(start_time, f"{operation_type} (interrupted)")
            return

        deleted, failed, total = delete_video_content(reels, batch_size=BATCH_SIZE)
        total_deleted += deleted
        total_failed += failed
        total_items += total

    # Check if we handled any content
    if total_items == 0:
        if logger:
            logger.info("No content found matching the specified criteria")
        else:
            print("No content found matching the specified criteria")
        return

    # Log final summary
    if logger:
        logger.summary(
            operation=f"{operation_type} ({content_desc})",
            total=total_items,
            success=total_deleted if not DRY_RUN else None,
            elapsed_seconds=(datetime.now() - start_time).total_seconds(),
            failed=total_failed if not DRY_RUN else None
        )
        if DRY_RUN:
            logger.info("DRY RUN complete. Set DRY_RUN=false to actually delete.")
    else:
        print(f"\n------ Summary ({content_desc}) ------")
        print(f"Total items: {total_items}")
        if shutdown_requested:
            print("Operation interrupted by user")
        if DRY_RUN:
            print("DRY RUN complete. Set DRY_RUN=false to actually delete.")
        else:
            print(f"Deleted:  {total_deleted}")
            if total_failed > 0:
                print(f"Failed:  {total_failed}")
        log_elapsed_time(start_time, f"{operation_type} ({content_desc})")

if __name__ == "__main__":
    # Register signal handler for Ctrl+C
    signal.signal(signal.SIGINT, signal_handler)

    try:
        main()
    except requests.HTTPError as e:
        resp = e.response
        try:
            error_data = resp.json()
            if logger:
                logger.critical(f"HTTP Error {resp.status_code}: {error_data}")
            else:
                print("[FATAL]", resp.status_code, error_data)
        except Exception:
            if logger:
                logger.critical(f"HTTP Error {resp.status_code}: {resp.text}")
            else:
                print("[FATAL]", resp.status_code, resp.text)
        raise
    except KeyboardInterrupt:
        if logger:
            logger.warning("Operation cancelled by user")
        else:
            print("\n[INFO] Operation cancelled by user")
        sys.exit(0)
    except Exception as e:
        if logger:
            logger.critical(f"Unexpected error: {str(e)}", show_caller=True)
        else:
            print(f"[FATAL] Unexpected error: {str(e)}")
        raise
