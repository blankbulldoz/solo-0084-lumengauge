from .values import integer


def bounds(value, label, low=-1000, high=1000):
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"{label}必须包含两个边界")
    a, b = (integer(x, label, low, high) for x in value)
    if a > b:
        raise ValueError(f"{label}下界大于上界")
    return [a, b]


def add(a, b):
    return [a[0] + b[0], a[1] + b[1]]


def subtract(a, b):
    return [a[0] - b[1], a[1] - b[0]]


def intersect(a, b):
    left, right = max(a[0], b[0]), min(a[1], b[1])
    return [left, right] if left <= right else None


def containment(outer, inner):
    if inner[0] >= outer[0] and inner[1] <= outer[1]:
        return 'inside'
    return 'overlap' if intersect(outer, inner) is not None else 'outside'
