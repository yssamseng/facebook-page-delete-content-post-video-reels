# Facebook Page Post Deletion Tool

[![Python Version](https://img.shields.io/badge/python-3.8+-blue.svg)](https://python.org)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Facebook API](https://img.shields.io/badge/Facebook%20API-Graph%20v19.0-blue.svg)](https://developers.facebook.com/docs/graph-api)

A powerful Python tool for deleting Facebook Page posts, videos, and reels with advanced filtering, intelligent rate limiting, and batch processing capabilities.

## ✨ Features

- **🎯 Multi-Content Support**: Delete posts, videos, and reels individually or in any combination
- **📅 Advanced Date Filtering**: Delete content within specific date ranges with API-level efficiency
- **⚡ High Performance**: Bulk deletion mode processing up to 50 items per batch request
- **🔄 Intelligent Retry Logic**: Automatic retry with exponential backoff for failed requests
- **📊 Adaptive Rate Limiting**: Monitors Facebook API usage headers to prevent throttling
- **📝 Comprehensive Logging**: Flexible logging system (console, file, both, none) with detailed debugging
- **⏹️ Graceful Shutdown**: Safe interruption with Ctrl+C support and batch completion
- **🔍 Discovery Mode**: Find latest post dates to help set deletion criteria
- **🧪 Dry Run Mode**: Test operations without actually deleting content
- **🛡️ Error Recovery**: Handles Facebook API error codes (1, 4, 17, 32, 613, 960) with specialized strategies

## 🚀 Quick Start

### Prerequisites

- Python 3.8 or higher
- Facebook Page with admin access
- Facebook Developer account

### Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/yourusername/facebook-page-post-deletion.git
   cd facebook-page-post-deletion
   ```

2. **Set up virtual environment**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment**
   ```bash
   cp .env.example .env
   # Edit .env with your Facebook Page credentials
   ```

### Configuration

Edit `.env` file with your credentials:

```env
# Required Configuration
PAGE_ID=your_page_id_here
PAGE_ACCESS_TOKEN=your_page_access_token_here

# Optional Configuration (safe defaults)
DRY_RUN=true                    # Start with dry run for safety
DELETE_TYPE=posts               # Content type to delete
BULK_DELETE=true                # Use bulk deletion for performance
LOGGER_TYPE=console             # Logging output type
```

### Getting Facebook API Credentials

1. Go to [Facebook Graph API Explorer](https://developers.facebook.com/tools/explorer/)
2. Select your app and Facebook Page
3. Request these permissions:
   - `pages_read_engagement` - Read posts from the page
   - `pages_manage_posts` - Delete posts from the page
4. Generate and copy your Page Access Token

## 📖 Usage

### Basic Operations

**🧪 Test with Dry Run (Recommended First Step)**
```bash
python delete_page_posts.py
```

**🗑️ Delete All Posts**
```bash
DRY_RUN=false python delete_page_posts.py
```

**⚡ Bulk Delete for Better Performance**
```bash
BULK_DELETE=true DRY_RUN=false python delete_page_posts.py
```

### Content Type Selection

**📹 Delete Only Videos**
```bash
DELETE_TYPE=videos DRY_RUN=false python delete_page_posts.py
```

**🎬 Delete Only Reels**
```bash
DELETE_TYPE=reels DRY_RUN=false python delete_page_posts.py
```

**🔄 Delete All Content Types**
```bash
DELETE_TYPE=all DRY_RUN=false python delete_page_posts.py
```

**📦 Multiple Content Types**
```bash
DELETE_TYPE=posts,videos DRY_RUN=false python delete_page_posts.py
```

### Date Filtering

**📅 Delete Posts Before a Date**
```bash
CUTOFF_BEFORE="2023-12-31T23:59:59+00:00" python delete_page_posts.py
```

**📅 Delete Posts After a Date**
```bash
SINCE="2023-01-01T00:00:00+00:00" python delete_page_posts.py
```

**📅 Delete Posts in Date Range**
```bash
CUTOFF_BEFORE="2024-01-01T00:00:00+00:00" SINCE="2023-01-01T00:00:00+00:00" python delete_page_posts.py
```

### Discovery and Analysis

**🔍 Find Latest Post Date**
```bash
FIND_LATEST=true python delete_page_posts.py
```

This helps you determine what `CUTOFF_BEFORE` value to use to exclude recent posts.

### Advanced Configuration

**📝 File Logging**
```bash
LOGGER_TYPE=file LOG_LEVEL=DEBUG python delete_page_posts.py
```

**⚙️ Custom Batch Settings**
```bash
BULK_DELETE=true BATCH_SIZE=25 BATCH_DELAY=2.0 DRY_RUN=false python delete_page_posts.py
```

**🔄 Retry Configuration**
```bash
MAX_BATCH_RETRIES=5 BATCH_BASE_TIMEOUT=180 python delete_page_posts.py
```

**🛡️ Conservative Rate Limiting**
```bash
RATE_LIMIT_THRESHOLD=0.6 BATCH_DELAY=3.0 python delete_page_posts.py
```

**🔍 Debug Mode**
```bash
LOG_LEVEL=DEBUG DRY_RUN=true LOGGER_TYPE=both python delete_page_posts.py
```

## 📊 Output Examples

### Dry Run Output
```
Starting DRY RUN on page 123456789
Content types: POSTS
Mode: BULK | PAGE_LIST_LIMIT=100 | BATCH_SIZE=50
[INFO] Using date range: since=2023-01-01, until=2023-12-31
[INFO] Starting bulk post collection phase
[INFO] Collected 150 posts total
[DRY RUN] Would delete: post_123 | 2023-06-15 | Example post content...
[DRY RUN] Count: 150
⏱️ Completed: DRY RUN (BULK) (2.3s)
```

### Real Deletion Output
```
Starting DELETE RUN on page 123456789
Content types: POSTS
Mode: BULK | PAGE_LIST_LIMIT=100 | BATCH_SIZE=50
[INFO] Deleting batch 1: 50 posts...
✅ post_123 | 2023-06-15T10:30:00+0000
✅ post_124 | 2023-06-14T15:45:00+0000
...
[INFO] Batch 1 completed successfully: 50/50 posts
==================================================
SUMMARY: DELETE RUN (POSTS)
Total items: 150
Successful: 150
⏱️ Completed: DELETE RUN (POSTS) (45.2s)
==================================================
```

## 🛠️ Configuration Options

| Environment Variable | Default | Description |
|---------------------|---------|-------------|
| **Required** | | |
| `PAGE_ID` | - | Facebook Page ID (required) |
| `PAGE_ACCESS_TOKEN` | - | Page access token (required) |
| **Content Control** | | |
| `DRY_RUN` | `true` | Simulate deletion without actual deletion |
| `DELETE_TYPE` | `posts` | Content types: `posts`, `videos`, `reels`, `all`, `real`, or comma-separated |
| `BULK_DELETE` | `true` | Use batch deletion for performance |
| `BATCH_SIZE` | `50` | Items per batch (max: 50) |
| `CUTOFF_BEFORE` | - | Delete content created before this date (ISO8601) |
| `SINCE` | - | Delete content created after this date (ISO8601) |
| **Performance** | | |
| `PAGE_LIST_LIMIT` | `100` | Posts to fetch per API request |
| `BATCH_DELAY` | `1.0` | Delay between batch requests (seconds) |
| `MAX_BATCH_RETRIES` | `3` | Maximum retry attempts for batch operations |
| `BATCH_BASE_TIMEOUT` | `120` | Base timeout for batch requests (seconds) |
| **Rate Limiting** | | |
| `RATE_LIMIT_THRESHOLD` | `0.8` | Rate limit threshold for automatic delays (80%) |
| `RATE_LIMIT_BACKOFF_BASE` | `1.0` | Base backoff time for rate limiting (seconds) |
| `RATE_LIMIT_MAX_BACKOFF` | `300.0` | Maximum backoff time for rate limiting (seconds) |
| **Logging** | | |
| `LOGGER_TYPE` | `console` | Log output: `console`, `file`, `both`, `none` |
| `LOG_LEVEL` | `INFO` | Logging level: `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `LOG_FILE` | - | Custom log file path (auto-generated if not specified) |
| **API** | | |
| `GRAPH_VERSION` | `v19.0` | Facebook Graph API version |
| `MAX_FETCH_RETRIES` | `5` | Maximum retry attempts for API calls |

## 🐛 Python API Usage

You can also use the tool programmatically:

```python
from helper import FacebookAPIClient, delete_real, get_videos_list, get_video_reels_list, get_all_video_content

# Delete a single post immediately
result = delete_real("123456789_987654321")
if result['success']:
    print(f"Post deleted successfully!")
else:
    print(f"Deletion failed: {result['message']}")

# Get list of all content types
client = FacebookAPIClient()
videos = get_videos_list(client, limit=100)
reels = get_video_reels_list(client, limit=100)
all_content = get_all_video_content(client, limit=100)

print(f"Found {len(videos)} videos")
print(f"Found {len(reels)} reels")
print(f"Found {len(all_content)} total video items")

# Use the client directly for individual operations
client = FacebookAPIClient()
result = client.delete_real("123456789_987654321")
```

## 🔒 Security Considerations

- **Never commit** your `.env` file to version control
- **Use least-privilege** permissions for your access tokens
- **Consider short-lived** tokens for production environments
- **Monitor** your API usage and rate limits
- **Always test with dry run** before performing actual deletions
- **Keep backups** of important content before deletion

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature-name`
3. Commit your changes: `git commit -am 'Add feature'`
4. Push to the branch: `git push origin feature-name`
5. Submit a pull request

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## ⚠️ Important Disclaimer

**This tool permanently deletes content from your Facebook Page.**

- ⚠️ Always test with `DRY_RUN=true` first
- ⚠️ Deleted content cannot be recovered
- ⚠️ Use with caution and at your own risk
- ⚠️ Make sure you have proper backups before deletion
- ⚠️ The authors are not responsible for accidental data loss

## 🆘 Support

- **Issues**: [GitHub Issues](https://github.com/yourusername/facebook-page-post-deletion/issues)
- **Facebook API Documentation**: [Graph API Reference](https://developers.facebook.com/docs/graph-api)
- **Environment Setup**: See [`.env.example`](.env.example) for detailed configuration examples
- **Development Guide**: See [`CLAUDE.md`](CLAUDE.md) for technical documentation

## 📈 Performance Tips

1. **Use Bulk Mode**: Enable `BULK_DELETE=true` for better performance with large datasets
2. **Adjust Batch Size**: Try smaller `BATCH_SIZE` (25-30) if you encounter rate limiting
3. **Monitor Logs**: Use `LOG_LEVEL=DEBUG` to troubleshoot issues and understand API behavior
4. **Rate Limiting**: The tool automatically handles Facebook API rate limits using usage headers
5. **Network Stability**: Ensure stable internet connection for large operations
6. **Conservative Settings**: Use `RATE_LIMIT_THRESHOLD=0.6` and `BATCH_DELAY=3.0` for unreliable connections
7. **Date Filtering**: Use `CUTOFF_BEFORE` and `SINCE` to reduce API calls and improve performance

## 🔧 Advanced Troubleshooting

### Common Issues and Solutions

**Rate Limiting**
```bash
# More conservative settings
RATE_LIMIT_THRESHOLD=0.5 BATCH_DELAY=5.0 BATCH_SIZE=25 python delete_page_posts.py
```

**Network Timeouts**
```bash
# Increase timeouts and retries
BATCH_BASE_TIMEOUT=300 MAX_BATCH_RETRIES=10 python delete_page_posts.py
```

**Debugging API Issues**
```bash
# Full debug logging
LOG_LEVEL=DEBUG LOGGER_TYPE=both DRY_RUN=true python delete_page_posts.py
```

**Graceful Shutdown**
- Press `Ctrl+C` once to request graceful shutdown (completes current batch)
- Press `Ctrl+C` again to force immediate exit
- All progress is preserved and can be resumed

---

**⭐ Star this repository if it helped you manage your Facebook Page content!**