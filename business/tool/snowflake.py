"""雪花 ID 生成器 — 简化版 Snowflake 算法，64 位整数。"""
import time
import threading


class SnowflakeGenerator:
    """简化版雪花算法，生成 64 位整数 ID。

    结构: timestamp(42bit) | datacenter(5bit) | worker(5bit) | sequence(12bit)
    """

    EPOCH = 1577836800000  # 2020-01-01T00:00:00Z (ms)

    def __init__(self, worker_id: int = 1, datacenter_id: int = 1):
        self.worker_id = worker_id & 0x1F
        self.datacenter_id = datacenter_id & 0x1F
        self.sequence = 0
        self.last_timestamp = -1
        self._lock = threading.Lock()

    def next_id(self) -> int:
        with self._lock:
            timestamp = int(time.time() * 1000)
            if timestamp < self.last_timestamp:
                timestamp = self.last_timestamp

            if timestamp == self.last_timestamp:
                self.sequence = (self.sequence + 1) & 0xFFF
                if self.sequence == 0:
                    while timestamp <= self.last_timestamp:
                        timestamp = int(time.time() * 1000)
            else:
                self.sequence = 0

            self.last_timestamp = timestamp
            return (
                ((timestamp - self.EPOCH) << 22)
                | (self.datacenter_id << 17)
                | (self.worker_id << 12)
                | self.sequence
            )


def new_snowflake_id() -> int:
    """生成单个雪花 ID。"""
    return SnowflakeGenerator(worker_id=1, datacenter_id=1).next_id()


def generate_snowflake_ids(count: int) -> list[int]:
    """生成 N 个雪花 ID，返回列表。"""
    sf = SnowflakeGenerator(worker_id=1, datacenter_id=1)
    return [sf.next_id() for _ in range(count)]


# 模块级单例 generator：sequence 全局递增，避免「每次新建 generator → sequence 归零」
# 导致的同一毫秒内 ID 重复（多实例裂变、批量克隆场景尤为致命）。
_singleton_generator = SnowflakeGenerator(worker_id=1, datacenter_id=1)


def next_snowflake_id() -> int:
    """生成单个雪花 ID（全局单例，保证唯一）。"""
    return _singleton_generator.next_id()
