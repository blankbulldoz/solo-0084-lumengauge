def integer(value, label, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label}必须为 {low} 至 {high} 的整数")
    return value


def text(value, label):
    if not isinstance(value, str) or not value.strip() or len(value) > 80:
        raise ValueError(f"{label}必须为非空短文本")
    return value.strip()


def records(value, label, limit=1000):
    if not isinstance(value, list) or len(value) > limit or any(not isinstance(x, dict) for x in value):
        raise ValueError(f"{label}必须为对象数组，最多 {limit} 条")
    return value


def unique(rows, key, label):
    result = {}
    for row in rows:
        identity = row[key]
        if identity in result:
            raise ValueError(f"{label}重复：{identity}")
        result[identity] = row
    return result
