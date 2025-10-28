# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a Facebook Page post deletion tool written in Python. The script connects to the Facebook Graph API to delete posts from a Facebook Page based on configurable criteria.

## Architecture

The codebase follows a modular architecture with clear separation of concerns:

**Core Components:**
- `delete_page_posts.py`: Main orchestration script that handles command-line arguments, signal handling, and coordinates the deletion workflow
- `helper.py`: Contains all core business logic including API client, date filtering, and utility functions
- `logger.py`: Custom logging system with configurable output types (console, file, both, none)

**Key Classes:**
- `FacebookAPIClient` (helper.py): Central API client that handles all Facebook Graph API interactions
  - Manages HTTP sessions, authentication, and request/response handling
  - Implements adaptive rate limiting and exponential backoff retry logic
  - Provides methods for post listing, individual deletion, and batch operations
  - Handles Facebook's X-App-Usage and X-Page-Usage headers for intelligent throttling
  - Supports rate limit error codes (4, 17, 32, 613) with appropriate backoff strategies
- `DateFilter` (helper.py): Handles date parsing, filtering, and post collection logic
  - Manages CUTOFF_BEFORE and SINCE date parameters
  - Converts between different date formats for API compatibility
  - Collects post IDs matching deletion criteria
  - Implements API-level date filtering for efficiency
- `ContentTypeManager` (helper.py): Manages different content types for deletion operations
  - Parses DELETE_TYPE environment variable into actionable content type lists
  - Supports individual types, "all"/"real" for everything, or comma-separated combinations
- `FacebookLogger` (logger.py): Custom logging system with configurable output types
  - Supports console, file, both, or none output modes
  - Provides specialized logging methods for API requests, batch progress, and operation summaries
  - Includes caller information tracking for debugging

**Core API Integration:**
- Uses Facebook Graph API v19.0 (configurable via `GRAPH_VERSION` environment variable)
- Operates in two deletion modes: sequential (individual) and bulk (batch)
- Handles API-level date filtering for efficiency (uses `since` and `until` parameters)
- Implements comprehensive error handling for HTTP 500+ errors and Facebook API error codes

**Key Workflows:**
1. **Sequential Mode**: Fetches posts page by page, processes individually with `delete_post()`. Better for smaller operations or when you want immediate feedback on each deletion.
2. **Bulk Mode**: Collects all post IDs first, then deletes in batches using `bulk_delete()`. Significantly faster for large operations (up to 50 items per batch).
3. **Find Latest Mode**: Scans all posts to find the most recent creation date. Helps users determine appropriate CUTOFF_BEFORE values.
4. **Video Content Workflow**: Separate workflows for videos and reels using dedicated API endpoints (`/{page_id}/videos` and `/{page_id}/video_reels`).

**Content Type Processing:**
- **Posts**: Standard feed posts processed via `/{page_id}/posts` endpoint
- **Videos**: Long-form video content via `/{page_id}/videos` endpoint
- **Reels**: Short-form video content via `/{page_id}/video_reels` endpoint
- **Mixed Operations**: DELETE_TYPE can specify combinations (e.g., "posts,videos") or "all" for comprehensive cleanup

**Rate Limiting Strategy:**
- Monitors X-App-Usage and X-Page-Usage headers from Facebook API responses
- Implements exponential backoff when usage exceeds configurable threshold (default: 80%)
- Handles specific rate limit error codes with different backoff strategies:
  - Error 4 (Too many calls): 2s base delay
  - Error 17 (User request limit): 5s base delay
  - Error 32 (Temporarily blocked): 10s base delay
  - Error 613 (Method rate limit): 3s base delay

## Environment Configuration

Required environment variables:
- `PAGE_ID`: Facebook Page ID to operate on
- `PAGE_ACCESS_TOKEN`: Facebook Page access token with `pages_read_engagement` and `pages_manage_posts` permissions

Optional environment variables:
- `GRAPH_VERSION`: Facebook API version (default: v19.0)
- `PAGE_LIST_LIMIT`: Number of posts to fetch per request (default: 100)
- `MAX_FETCH_RETRIES`: Maximum retry attempts for API calls (default: 5)
- `MAX_BATCH_RETRIES`: Maximum retry attempts for failed batch operations (default: 3)
- `BATCH_BASE_TIMEOUT`: Base timeout for batch requests in seconds (default: 120)
- `BATCH_TIMEOUT_PER_ITEM`: Additional timeout per item in batch in seconds (default: 2)
- `RATE_LIMIT_THRESHOLD`: Rate limit threshold for automatic delays (default: 0.8 = 80%)
- `RATE_LIMIT_BACKOFF_BASE`: Base backoff time for rate limiting (default: 1.0)
- `RATE_LIMIT_MAX_BACKOFF`: Maximum backoff time for rate limiting (default: 300.0)
- `BATCH_DELAY`: Delay between batch requests in seconds (default: 1.0)
- `DELETE_TYPE`: Content types to delete - "posts", "videos", "reels", "all", "real", or comma-separated (default: "posts")
- `DRY_RUN`: Set to "true" to simulate deletion without actually deleting (default: false)
- `CUTOFF_BEFORE`: ISO8601 timestamp - only delete posts created before this date (uses `until` parameter at API level)
- `SINCE`: ISO8601 timestamp - only delete posts created after this date (uses `since` parameter at API level)
- `BULK_DELETE`: Set to "true" to use batch deletion mode (default: false)
- `BATCH_SIZE`: Number of posts to delete per batch request (max 50, default: 50)
- `FIND_LATEST`: Set to "true" to find the most recent post date instead of deleting (default: false)
- `LOGGER_TYPE`: Logging output type - "console", "file", "both", or "none" (default: "console")
- `LOG_LEVEL`: Logging level - "DEBUG", "INFO", "WARNING", "ERROR", or "CRITICAL" (default: "INFO")
- `LOG_FILE`: Custom log file path (default: auto-generated timestamp filename)

## Development Commands

### Setup and Installation
```bash
# Set up virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Copy environment template
cp .env.example .env
# Edit .env with your Facebook Page credentials
```

### Testing and Development
```bash
# Run with dry run (recommended for testing)
DRY_RUN=true python delete_page_posts.py

# Run actual deletion
DRY_RUN=false python delete_page_posts.py

# Use bulk deletion mode for better performance
BULK_DELETE=true DRY_RUN=false python delete_page_posts.py

# Debug mode with verbose logging
LOG_LEVEL=DEBUG DRY_RUN=true python delete_page_posts.py

# File logging for analysis
LOGGER_TYPE=file LOG_LEVEL=INFO LOG_FILE=deletion.log python delete_page_posts.py
```

### Content Type Operations
```bash
# Delete only videos
DELETE_TYPE=videos DRY_RUN=false python delete_page_posts.py

# Delete only reels
DELETE_TYPE=reels DRY_RUN=false python delete_page_posts.py

# Delete all content types (posts, videos, reels)
DELETE_TYPE=all DRY_RUN=false python delete_page_posts.py

# Delete multiple specific types
DELETE_TYPE=posts,videos DRY_RUN=false python delete_page_posts.py
```

### Date Filtering Operations
```bash
# Delete posts before a specific date
CUTOFF_BEFORE="2023-01-01T00:00:00+00:00" python delete_page_posts.py

# Delete posts after a specific date
SINCE="2023-01-01T00:00:00+00:00" python delete_page_posts.py

# Delete posts in a date range
CUTOFF_BEFORE="2024-01-01T00:00:00+00:00" SINCE="2023-01-01T00:00:00+00:00" python delete_page_posts.py
```

### Discovery and Analysis
```bash
# Find the latest post date (helps set CUTOFF_BEFORE)
FIND_LATEST=true python delete_page_posts.py
```

### Advanced Configuration
```bash
# Custom batch settings for safer processing
BULK_DELETE=true BATCH_SIZE=25 BATCH_DELAY=2.0 DRY_RUN=false python delete_page_posts.py

# Aggressive retry settings for unreliable connections
MAX_BATCH_RETRIES=5 BATCH_BASE_TIMEOUT=180 python delete_page_posts.py

# Conservative rate limiting
RATE_LIMIT_THRESHOLD=0.6 BATCH_DELAY=3.0 python delete_page_posts.py
```

## Individual Post Deletion

For deleting individual posts immediately without any batch processing or dry-run checks, you can use the `delete_real` function:

**Using the standalone function:**
```python
from helper import delete_real

# Delete a single post using environment variables
result = delete_real("123456789_987654321")
if result['success']:
    print(f"Post deleted successfully!")
else:
    print(f"Deletion failed: {result['message']}")

# Delete with explicit parameters
result = delete_real(
    post_id="123456789_987654321",
    page_access_token="your_token",
    page_id="your_page_id",
    retry_count=5
)
```

**Using the class method:**
```python
from helper import FacebookAPIClient

client = FacebookAPIClient()
result = client.delete_real("123456789_987654321")
```

The `delete_real` function provides:
- **Immediate deletion**: No dry-run checks or batch processing
- **Enhanced error handling**: Detailed error messages and retry logic
- **Flexible configuration**: Supports both environment variables and explicit parameters
- **Comprehensive logging**: Detailed progress reporting through the logger system
- **Return value**: Structured response with success status, message, and attempt count

## Video Content Functions

The helper module now includes specialized functions for fetching video content:

**FacebookAPIClient Methods:**
- `get_videos(limit=100, next_url=None)`: Fetch videos from `/{page_id}/videos` endpoint
- `get_video_reels(limit=100, next_url=None)`: Fetch reels from `/{page_id}/video_reels` endpoint

**Utility Functions:**
- `get_videos_list(api_client, limit=100, check_shutdown=None)`: Get complete list of videos
- `get_video_reels_list(api_client, limit=100, check_shutdown=None)`: Get complete list of reels
- `get_all_video_content(api_client, limit=100, check_shutdown=None)`: Get all video content (videos + reels)

**Usage Examples:**
```python
from helper import FacebookAPIClient, get_videos_list, get_video_reels_list, get_all_video_content

# Initialize client
client = FacebookAPIClient()

# Get only videos
videos = get_videos_list(client, limit=50)
print(f"Found {len(videos)} videos")

# Get only reels
reels = get_video_reels_list(client, limit=50)
print(f"Found {len(reels)} reels")

# Get all video content sorted by date (newest first)
all_content = get_all_video_content(client, limit=100)
print(f"Found {len(all_content)} total video items")
```

## Content Type Management

The `ContentTypeManager` class handles different deletion types:

**DELETE_TYPE Environment Variable Options:**
- `posts`: Delete regular posts only (default)
- `videos`: Delete videos only
- `reels`: Delete video reels only
- `all`: Delete posts, videos, and reels
- `real`: Same as "all" (all content types)
- Comma-separated: `posts,videos,reels` for multiple types

**ContentTypeManager Methods:**
- `get_deletion_type()`: Get deletion type from environment
- `parse_deletion_types(deletion_type_str)`: Parse type string into list
- `get_content_types()`: Get list of content types to delete
- `is_real_deletion()`: Check if this is real deletion (not dry run)

**Usage Examples:**
```python
from helper import ContentTypeManager

# Get current content types
content_types = ContentTypeManager.get_content_types()
print(f"Will delete: {content_types}")

# Check if real deletion
if ContentTypeManager.is_real_deletion():
    print("This will actually delete content!")
else:
    print("This is a dry run")
```

## Logging Configuration

The script supports flexible logging configuration through environment variables:

**Console logging (default):**
```bash
LOGGER_TYPE=console python delete_page_posts.py
```

**File logging:**
```bash
LOGGER_TYPE=file python delete_page_posts.py
```

**Both console and file logging:**
```bash
LOGGER_TYPE=both python delete_page_posts.py
```

**Custom log file:**
```bash
LOGGER_TYPE=file LOG_FILE=my_deletion.log python delete_page_posts.py
```

**Debug logging:**
```bash
LOG_LEVEL=DEBUG python delete_page_posts.py
```

**No logging:**
```bash
LOGGER_TYPE=none python delete_page_posts.py
```

**Configure batch retry behavior:**
```bash
MAX_BATCH_RETRIES=5 BATCH_BASE_TIMEOUT=180 python delete_page_posts.py
```

### Log Levels and Content

- **DEBUG**: API requests/responses, individual post processing details
- **INFO**: Operation progress, batch information, summaries
- **WARNING**: Retry attempts, throttling, shutdown interruptions, batch timeouts
- **ERROR**: Failed deletions, API errors, batch failures
- **CRITICAL**: Force exit, unexpected errors

### Error Handling and Retries

The script automatically handles common Facebook API errors:

- **HTTP 500/503 errors**: Automatic retry with exponential backoff
- **Facebook API error 960** (Request aborted/timeout): Logged for visibility
- **Facebook API error 1** (General API error): Logged with details
- **Network timeouts**: Configurable timeout with retry logic
- **Batch failures**: Individual post failures don't stop the entire batch

**Retry behavior:**
- Exponential backoff: 2^n + jitter seconds between retries
- Configurable maximum retry attempts (default: 3)
- Dynamic timeout based on batch size
- Detailed logging of retry attempts

### Log Format

```
2024-10-28 14:30:15 | INFO     | Starting DRY RUN on page 103436172357948
2024-10-28 14:30:15 | INFO     | Using date range: since=2023-01-01, until=2023-05-01
2024-10-28 14:30:16 | INFO     | Fetching posts
2024-10-28 14:30:17 | DEBUG    | API Request: https://graph.facebook.com/v24.0/103436172357948/posts with params: {...}
2024-10-28 14:30:18 | INFO     | Collected 150 posts total
2024-10-28 14:30:18 | INFO     | ⏱️ Completed: DRY RUN (BULK) (2.3s)
```

## Graceful Shutdown

The script supports graceful shutdown via Ctrl+C:
- Press Ctrl+C once to request graceful shutdown
- The script will finish processing the current batch and stop
- Press Ctrl+C again to force immediate exit
- All modes (bulk, sequential, and find_latest) support graceful shutdown

During shutdown, the script will:
- Display a message indicating user interruption
- Complete any in-progress API requests
- Show a summary of work completed before interruption
- Display total execution time before exit

## Performance Tracking

The script automatically tracks and displays execution time at the end of each operation:
- **Short operations**: Shows time in seconds (e.g., "⏱️ Total time: 12.3 seconds")
- **Medium operations**: Shows time in minutes (e.g., "⏱️ Total time: 5.7 minutes")
- **Long operations**: Shows time in hours and minutes (e.g., "⏱️ Total time: 1.2 hours, 15.3 minutes")

This helps with:
- Monitoring performance for large-scale deletions
- Estimating time requirements for future operations
- Identifying potential performance bottlenecks

## File Structure

```
.
├── delete_page_posts.py  # Main orchestration script with signal handling and workflow coordination
├── helper.py             # Core business logic including FacebookAPIClient and DateFilter classes
├── logger.py             # Custom logging system with configurable output types
├── requirements.txt      # Python dependencies (requests, python-dotenv)
├── .env.example          # Environment variables template with detailed examples
├── .env                  # Environment variables configuration (PAGE_ACCESS_TOKEN, PAGE_ID, etc.) - gitignored
├── venv/                 # Python virtual environment with dependencies
├── __pycache__/          # Python bytecode cache
└── CLAUDE.md             # This documentation file
```

## Key Implementation Details

**FacebookAPIClient Class (helper.py):**
- Manages HTTP session with authentication headers and user agent
- Implements adaptive rate limiting using X-App-Usage and X-Page-Usage headers
- Provides core methods:
  - `list_posts_page()`: Fetches posts with pagination and date filtering
  - `delete_post()`: Individual post deletion with retry logic
  - `bulk_delete()`: Batch deletion using Facebook's batch API (max 50 items)
  - `delete_real()`: Immediate deletion with enhanced error handling
  - `get_videos()`/`get_video_reels()`: Specialized methods for video content
- Uses exponential backoff with jitter for retries
- Handles specific Facebook API error codes (1, 4, 17, 32, 613, 960) with appropriate strategies
- Implements `make_request_with_rate_limit()` for automatic throttling management

**DateFilter Class (helper.py):**
- Parses and validates date parameters from environment variables
- Supports both YYYY-MM-DD and full ISO8601 timestamp formats
- Converts dates to Facebook API compatible format (YYYY-MM-DD)
- Provides `collect_post_ids()` method for gathering posts matching deletion criteria
- Includes `find_latest_post_date()` for discovering most recent post content
- Implements `should_delete()` for individual post filtering
- Handles timezone-aware date comparisons

**ContentTypeManager Class (helper.py):**
- Parses DELETE_TYPE environment variable into actionable content lists
- Supports "all", "real", individual types, or comma-separated combinations
- Provides `get_content_types()` method for workflow coordination
- Includes `is_real_deletion()` for safety checks

**Signal Handling (delete_page_posts.py):**
- Implements graceful shutdown via Ctrl+C with two-stage interruption
- Global `shutdown_requested` flag checked throughout workflows
- Completes in-progress API requests before terminating
- All deletion modes and content types support interruption
- Provides comprehensive shutdown summaries

**Error Handling Strategy:**
- HTTP 500/503 errors: Automatic retry with exponential backoff
- Facebook API error 1 (General): Retry with backoff
- Facebook API error 960 (Timeout): Logged with individual retry capability
- Rate limit errors (4, 17, 32, 613): Specialized backoff strategies
- Network timeouts: Configurable timeout values with retry logic
- Individual failures in batch operations don't stop entire batch
- Comprehensive error logging with caller information for debugging

## Virtual Environment and Dependencies

The project uses a Python virtual environment located in `venv/`. To set up:

```bash
# Create virtual environment (if not exists)
python -m venv venv

# Activate virtual environment
source venv/bin/activate  # On macOS/Linux
# or
venv\Scripts\activate     # On Windows

# Install dependencies
pip install -r requirements.txt
```

**Dependencies:**
- `requests` - HTTP client for Facebook Graph API calls
- `python-dotenv` - Environment variable management from .env files

**Environment Setup:**
1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```

2. Edit `.env` with your Facebook Page credentials:
   - `PAGE_ID`: Your Facebook Page ID
   - `PAGE_ACCESS_TOKEN`: Page access token with required permissions

3. Generate access tokens at: https://developers.facebook.com/tools/explorer/

**Required Permissions:**
- `pages_read_engagement`: Read posts from the page
- `pages_manage_posts`: Delete posts from the page

## API Behavior

The script uses Facebook Graph API's built-in date filtering for efficiency:
- `since` parameter: Filters posts created after the specified date
- `until` parameter: Filters posts created before the specified date
- API-level filtering reduces bandwidth and processing overhead
- Date parameters are automatically converted to YYYY-MM-DD format for Facebook API compatibility

The script handles Facebook API rate limiting through:
- Adaptive limit reduction on throttling (splits request size in half)
- Exponential backoff with jitter for retries
- Maximum of 5 retry attempts per request
- Proper error handling for HTTP 500+ responses and API error code 1

Bulk deletion mode uses Facebook's batch API to delete up to 50 posts per request, significantly improving performance for large-scale deletions.