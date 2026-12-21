SAMPLES = {
    "S-2024-0101": {"sample_code": "S-2024-0101", "lab_name": "检测一室", "item": "混凝土抗压强度", "range_min": 20.0, "range_max": 80.0},  # 演示数据
    "S-2024-0201": {"sample_code": "S-2024-0201", "lab_name": "检测二室", "item": "钢筋拉伸强度", "range_min": 300.0, "range_max": 600.0},  # 演示数据
    "S-2024-0301": {"sample_code": "S-2024-0301", "lab_name": "环境实验室", "item": "室内空气甲醛浓度", "range_min": 0.0, "range_max": 0.1},  # 演示数据
}


def error_payload(error_code: str, message: str, retryable: bool, hint: str, **extra: object) -> str:
    """把结构化错误负载序列成 JSON 文本塞进 ToolError。

    为什么负载走 message 文本而不是别的通道：2.3.0 实测 isError=true
    的结果不带 structuredContent（server.py:455 实锚），content 文本是
    模型唯一能读到的失败说明——负载 JSON 化后模型仍可解析出
    error_code/retryable/hint 据此自恢复，字段名保持业务侧 snake_case
    口径（W2 双轨：结构性字段归协议 camelCase，业务字段归数据 snake_case）。
    """
    body = {"error_code": error_code, "message": message, "retryable": retryable, "hint": hint, **extra}
    return json.dumps(body, ensure_ascii=False)