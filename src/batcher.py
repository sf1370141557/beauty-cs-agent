# -*- coding: utf-8 -*-
"""src/batcher.py —— 微批处理：把 20ms 内到达的多个编码请求合并成一次前向

为什么需要：GPU 单条编码的固定开销（kernel 启动、数据搬运）比计算本身还大，
            一次算 16 条和算 1 条耗时差不了多少 → 合并能直接提高吞吐。

用法：
    batcher = MicroBatcher(lambda texts: model.encode(texts, normalize_embeddings=True).tolist())
    vec = batcher.submit("适合敏感肌的化妆水")     # 同步调用，内部等一批
"""
import queue
import threading
import time


class MicroBatcher:
    def __init__(self, fn, max_batch: int = 16, window: float = 0.02):
        """
        fn:      callable(list[str]) -> list[list[float]]
        max_batch: 一批最多几条
        window:  攒批窗口（秒），越小延迟越低、合并机会越少
        """
        self.fn = fn
        self.max_batch = max_batch
        self.window = window
        self._q: queue.Queue = queue.Queue()
        self._t = threading.Thread(target=self._loop, daemon=True)
        self._t.start()
        self.stats = {"batches": 0, "items": 0, "max_seen": 0}

    def submit(self, text: str):
        ev = threading.Event()
        box = {}
        self._q.put((text, box, ev))
        ev.wait(timeout=30)
        if "err" in box:
            raise box["err"]
        return box["vec"]

    def _loop(self):
        while True:
            item = self._q.get()
            batch = [item]
            deadline = time.time() + self.window
            while len(batch) < self.max_batch:
                timeout = deadline - time.time()
                if timeout <= 0:
                    break
                try:
                    batch.append(self._q.get(timeout=timeout))
                except queue.Empty:
                    break

            texts = [b[0] for b in batch]
            try:
                vecs = self.fn(texts)
                for (_, box, ev), v in zip(batch, vecs):
                    box["vec"] = v
                    ev.set()
            except Exception as e:                     # noqa: BLE001
                for _, box, ev in batch:
                    box["err"] = e
                    ev.set()

            self.stats["batches"] += 1
            self.stats["items"] += len(batch)
            self.stats["max_seen"] = max(self.stats["max_seen"], len(batch))
