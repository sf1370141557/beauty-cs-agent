# -*- coding: utf-8 -*-
"""src/logging_setup.py —— 结构化日志（一行一个 JSON），带请求号"""
import json
import logging
import sys
import time
import uuid
from contextvars import ContextVar

RID: ContextVar[str] = ContextVar("rid", default="-")
UID: ContextVar[str] = ContextVar("uid", default="-")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        """
        自定义日志格式化类，将日志记录格式化为JSON格式
        参数:
            record: 日志记录对象，包含日志的所有信息
        返回:
            str: 格式化后的JSON字符串
        """
        # 创建日志负载字典，包含基本字段
        payload = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(record.created)),  # 时间戳
            "level": record.levelname,  # 日志级别
            "rid": RID.get(),  # 请求ID
            "uid": UID.get(),  # 用户ID
            "msg": record.getMessage(),  # 日志消息
        }
        # 如果存在异常信息，添加到负载中，限制长度为800字符
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)[:800]
        # 获取额外的字段，如果存在则添加到负载中
        extra = getattr(record, "extra_fields", None)
        if extra:
            payload.update(extra)
        # 将负载字典转换为JSON字符串并返回，确保非ASCII字符正确显示
        return json.dumps(payload, ensure_ascii=False)


def setup(level: int = logging.INFO, logfile: str = "app.log") -> logging.Logger:
    """
    设置并配置日志记录器
    参数:
        level (int): 日志级别，默认为logging.INFO
        logfile (str): 日志文件名，默认为"app.log"
    返回:
        logging.Logger: 配置好的日志记录器实例
    """
    # 创建名为"app"的日志记录器
    logger = logging.getLogger("app")
    # 设置日志级别
    logger.setLevel(level)
    # 清除所有已存在的处理器，避免重复添加
    logger.handlers.clear()

    # 创建JSON格式的格式化器
    fmt = JsonFormatter()

    # 创建文件处理器，用于将日志写入文件
    fh = logging.FileHandler(logfile, encoding="utf-8")
    # 为文件处理器设置JSON格式化器
    fh.setFormatter(fmt)
    # 将文件处理器添加到日志记录器
    logger.addHandler(fh)

    # 创建控制台处理器，用于将日志输出到标准输出
    sh = logging.StreamHandler(sys.stdout)
    # 为控制台处理器设置JSON格式化器
    sh.setFormatter(fmt)
    # 将控制台处理器添加到日志记录器
    logger.addHandler(sh)
    return logger


def new_rid() -> str:

    """
    生成一个新的资源ID(RID)并将其设置到RID上下文中
    使用UUID生成一个唯一的8位十六进制字符串作为RID
    """
    rid = uuid.uuid4().hex[:8]  # 生成UUID并取前8位十六进制字符作为RID
    RID.set(rid)  # 将生成的RID设置到RID上下文中
    return rid  # 返回生成的RID


def log(logger: logging.Logger, msg: str, **fields):
    logger.info(msg, extra={"extra_fields": fields})
