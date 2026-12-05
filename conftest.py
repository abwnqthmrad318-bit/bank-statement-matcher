# conftest.py
"""إتاحة استيراد وحدات المشروع أثناء تشغيل pytest من أي مجلد."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
