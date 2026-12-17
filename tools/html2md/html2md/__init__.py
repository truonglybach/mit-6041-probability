"""Convert web pages to markdown for LLM use, keeping what markdown gets wrong.

Pipeline: extract main content -> protect math, code, complex tables and other
fragile parts -> markdownify the rest -> put the protected parts back -> check
the result against the HTML -> keep failing blocks as raw HTML. No LLM calls.
"""

__version__ = "0.2.0"

from .model import Profile, Result  # noqa: E402
from .pipeline import convert_html  # noqa: E402

__all__ = ["Profile", "Result", "convert_html", "__version__"]
