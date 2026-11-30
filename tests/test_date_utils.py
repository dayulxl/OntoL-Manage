"""DateUtils storage formats must represent the same UTC instant."""

from datetime import datetime, timezone
from unittest.mock import patch

from business.tool.dateUtils import DateUtils


def testDateUtilsFormatsUseUtc():
    """Keep database and API timestamps independent of the host timezone."""
    instant = datetime(2026, 10, 13, 2, 3, 4, 567000, tzinfo=timezone.utc)

    with patch.object(DateUtils, "_utcNow", return_value=instant):
        assert DateUtils.now() == "2026-10-13 02:03:04"
        assert DateUtils.compact() == "20261013020304"
        assert DateUtils.isoFormat() == "2026-10-13T02:03:04Z"
        assert DateUtils.timestamp() == int(instant.timestamp())
        assert DateUtils.timestampMs() == int(instant.timestamp() * 1000)
        assert DateUtils.utcNow() == instant
