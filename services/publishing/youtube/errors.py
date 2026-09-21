"""YouTube publishing errors. Network work is blocked unless publishing is enabled."""


class YouTubePublishError(RuntimeError):
    """Raised when a YouTube publish request cannot be prepared or sent."""


class YouTubePublishDisabledError(YouTubePublishError):
    """Raised when YOUTUBE_PUBLISH_ENABLED is false. No upload is allowed."""


class YouTubeCredentialsError(YouTubePublishError):
    """Raised when the OAuth client JSON or local token is missing."""


class YouTubePublishValidationError(YouTubePublishError):
    """Raised when package files or metadata fail local validation."""
